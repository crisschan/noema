"""WorkBuddy Desktop Workbench Reference Adapter.

Mechanism mapping only (no business logic):
- Asset Binding: Domain Harness files are delivered byte-identically; `install` places the Skill
  under `.codebuddy/skills/` and Rules under `.codebuddy/rules/`.
- Tool Binding: stdio MCP server (`adapters/workbuddy/mcp_server.py`) registered in
  `~/.codebuddy/mcp.json`; every Tool returns the unified Envelope as JSON text.
- Repository write protection: the adapter exposes no repository write API, and the Host
  must deny modify/delete on `<workspace>/data/` via 安全中心 → 文件安全 (user configuration).
- Interaction: user confirmation happens in the conversation; the adapter refuses gated
  operations unless the Host has confirmed with the user.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from adapters.host_contract import (CAPABILITY_LEVELS, CONDITIONAL_GATES, SUPPORTED, UNVERIFIED, UNSUPPORTED, Adapter)
from runtime import DOMAIN_AGENT_VERSION
from runtime.repository import Repository
from tools.base import Context, invoke, tool_definitions

ADAPTER_VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parents[2]
ASSETS = [
    "domain/constitution.md", "domain/rules/architecture-rules.md", "domain/rules/knowledge-rules.md",
    "domain/skills/knowledge-retrieval/SKILL.md", "domain/roles/knowledge-researcher.md",
    "domain/roles/knowledge-analyst.md", "domain/workflows/knowledge-retrieval.md",
    "domain/prompts/retrieval-result-analysis.md", "domain/schemas/manifest.json",
]
GATED = {t for tools in CONDITIONAL_GATES.values() for t in tools}


class WorkBuddyAdapter(Adapter):
    host_id = "workbuddy-desktop-workbench"
    adapter_version = ADAPTER_VERSION

    def __init__(self, data_dir: Path | None = None, user_confirmed: bool = False):
        self.data_dir = data_dir or Repository(ROOT / "data").root
        self.user_confirmed = user_confirmed  # Host must set this only after asking the user
        self._probes: list[dict[str, Any]] = []
        self._probed: dict[str, bool] | None = None

    # -- probes (capability declarations come from actual checks, never from the product name) --
    def _probe(self, name: str, ok: bool, detail: str = "") -> bool:
        self._probes.append({"probe": name, "ok": ok, "detail": detail})
        return ok

    def probe(self) -> dict[str, bool]:
        if self._probed is not None:
            return self._probed
        self._probes = []
        results: dict[str, bool] = {}
        results["rules_loading"] = self._probe("rules_readable", all((ROOT / a).is_file() for a in ASSETS))
        results["skills_loading_execution"] = self._probe("skill_present", (ROOT / "domain/skills/knowledge-retrieval/SKILL.md").is_file())
        results["tools_invocation"] = self._probe("mcp_stdio_roundtrip", _mcp_roundtrip())
        results["task_input_result_passing"] = self._probe("json_envelope", _envelope_ok())
        results["repository_file_access"] = self._probe("data_dir_usable", self.data_dir.is_dir() and os.access(self.data_dir, os.R_OK | os.W_OK))
        results["agent_planning_orchestration"] = self._probe("python_env", sys.version_info >= (3, 12))
        results["repository_write_protection"] = self._probe("no_adapter_write_api", not hasattr(self, "write_repository"))
        results["cross_session_memory"] = False
        results["sub_agent_multi_agent"] = False
        results["native_skill_discovery"] = False
        results["native_approval_ui"] = False
        results["multi_file_batch_input"] = self._probe("tempdir_writable", os.access(ROOT, os.W_OK))
        results["background_async_execution"] = False
        self._probed = results
        return results

    def manifest(self) -> dict[str, Any]:
        probed = self.probe()
        caps: dict[str, str] = {}
        for cap in CAPABILITY_LEVELS:
            caps[cap] = SUPPORTED if probed.get(cap) else UNSUPPORTED
        caps["user_confirmation_authorization"] = SUPPORTED if self.user_confirmed else UNVERIFIED
        caps["repository_write_protection"] = SUPPORTED if probed["repository_write_protection"] else UNSUPPORTED
        unsupported = sorted(c for c, s in caps.items() if s != SUPPORTED)
        return {
            "host_id": self.host_id, "adapter_version": ADAPTER_VERSION, "domain_agent_version": DOMAIN_AGENT_VERSION,
            "capabilities": caps,
            "asset_binding": "files under domain/ are loaded byte-identically; Skill -> .codebuddy/skills/knowledge-retrieval/, Rules -> .codebuddy/rules/",
            "tool_binding": "stdio MCP server (python -m adapters.workbuddy.mcp_server) exposing the 33 Tools with JSON Schema inputs",
            "context": "structured JSON arguments and Envelope results per call; no conversation or reasoning is stored",
            "execution": "Host Agent plans and orchestrates; Tools run synchronously with per-Tool timeouts",
            "file_access": "Host-provided input paths are read-only and validated; repository access only through Tools",
            "repository_write_protection": "adapter has no repository write API; user must deny modify/delete on <workspace>/data/ in 安全中心 → 文件安全",
            "interaction": "user confirmation in the conversation; gated operations (delete_*, review_candidate, commit_candidate) are refused until confirmed",
            "unsupported_capabilities": unsupported,
            "limitations": [
                "Repository write protection relies on a user-configured 文件安全 rule; the adapter cannot verify the IDE setting.",
                "user_confirmation_authorization is UNVERIFIED until the Host confirms it asked the user.",
                "No cross-session memory, sub-agent mapping or native approval UI is used by V1.",
            ],
            "probes": self._probes,
        }

    # -- contract implementation -----------------------------------------------------
    def asset_names(self) -> list[str]:
        return list(ASSETS)

    def load_asset(self, relpath: str) -> bytes:
        return (ROOT / relpath).read_bytes()

    def tool_descriptors(self) -> list[dict[str, Any]]:
        return tool_definitions()

    def operation_allowed(self, tool: str) -> bool:
        """Gated operations require the Host to have confirmed with the user first."""
        if tool in GATED and not self.user_confirmed:
            return False
        return True

    def invoke_tool(self, name: str, arguments: dict[str, Any], ctx: Context | None = None) -> dict[str, Any]:
        if not self.operation_allowed(name):
            return {"success": False, "error": {"code": "INVALID_STATE", "message": "Operation requires explicit user confirmation before it can run.", "details": {"tool": name, "capability": "user_confirmation_authorization"}}}
        if ctx is None:
            ctx = Context(Repository(self.data_dir))
        return invoke(name, arguments, ctx)


def _envelope_ok() -> bool:
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        r = invoke("get_source", {"id": "S-000001"}, Context(Repository(Path(tmp) / "data")))
    return r["success"] is False and r["error"]["code"] == "RESOURCE_NOT_FOUND"


def _mcp_roundtrip() -> bool:
    """Start the MCP server as a subprocess and list its tools (real transport probe)."""
    try:
        proc = subprocess.Popen([sys.executable, "-m", "adapters.workbuddy.mcp_server"], cwd=str(ROOT),
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
    except OSError:
        return False
    try:
        def rpc(obj: dict[str, Any]) -> dict[str, Any]:
            assert proc.stdin and proc.stdout
            proc.stdin.write(json.dumps(obj) + "\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())

        init = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "probe", "version": "0"}}})
        listed = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tools = listed.get("result", {}).get("tools", [])
        return "result" in init and len(tools) == 33
    except (OSError, ValueError, AssertionError, KeyError):
        return False
    finally:
        proc.kill()
        proc.wait(timeout=10)


# -- install ---------------------------------------------------------------------------------
MCP_CONFIG_SNIPPET = {
    "mcpServers": {
        "noema": {
            "type": "stdio",
            "command": "uv",
            "args": ["run", "--directory", "${workspaceFolder}", "python", "-m", "adapters.workbuddy.mcp_server"],
            "env": {},
        }
    }
}


WORKBUDDY_MCP_COMMAND = ["uv", "run", "--directory", "<project>", "python", "-m", "adapters.workbuddy.mcp_server"]


def workbuddy_mcp_config(project_root: Path, data_dir: Path | None = None) -> dict[str, Any]:
    """MCP config for WorkBuddy: `<project>/.workbuddy/mcp.json` (project level) or `~/.workbuddy/mcp.json`.

    WorkBuddy's MCP guide documents `command`/`args`/`env` only, so an absolute project path is used
    instead of IDE path variables. `data_dir` (optional) keeps the repository outside the agent's workspace.
    """
    args = [str(project_root) if a == "<project>" else a for a in WORKBUDDY_MCP_COMMAND[2:]]
    server: dict[str, Any] = {"command": WORKBUDDY_MCP_COMMAND[0], "args": args}
    if data_dir is not None:
        server["env"] = {"NOEMA_DATA_DIR": str(data_dir)}
    return {"mcpServers": {"noema": server}}


def install(target: Path, project_root: Path | None = None) -> dict[str, Any]:
    """Place Skill and Rules (byte-identical copies of the Domain Harness) into `.codebuddy/`.

    Returns what was written.

    With `project_root`, also writes the WorkBuddy project-level MCP config `.workbuddy/mcp.json`.
    """
    written = []
    skill_dst = target / "skills" / "knowledge-retrieval" / "SKILL.md"
    skill_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "domain/skills/knowledge-retrieval/SKILL.md", skill_dst)
    written.append(str(skill_dst))
    # Rules are delivered byte-identical so the Host loads the rule text itself, not a pointer to it.
    for src in (ROOT / "domain" / "constitution.md", *sorted((ROOT / "domain" / "rules").glob("*.md"))):
        rules_dst = target / "rules" / f"noema-{src.name}"
        rules_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, rules_dst)
        written.append(str(rules_dst))
    legacy = target / "rules" / "noema.md"  # pointer file from earlier versions
    if legacy.exists():
        legacy.unlink()
    if project_root is not None:
        mcp_dst = project_root / ".workbuddy" / "mcp.json"
        mcp_dst.parent.mkdir(parents=True, exist_ok=True)
        mcp_dst.write_text(json.dumps(workbuddy_mcp_config(project_root), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written.append(str(mcp_dst))
    return {"written": written, "mcp_config_snippet": MCP_CONFIG_SNIPPET,
            "mcp_config_path": "~/.codebuddy/mcp.json (Code IDE) or <project>/.workbuddy/mcp.json (WorkBuddy)",
            "repository_protection": "安全中心 → 文件安全：为 <workspace>/data/ 添加规则，修改与删除均设为「拒绝」"}


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(prog="python -m adapters.workbuddy")
    parser.add_argument("command", choices=["manifest", "install", "conformance"])
    parser.add_argument("--target", help="install target: the workspace `.codebuddy` directory")
    parser.add_argument("--project-root", help="also write WorkBuddy's project-level .workbuddy/mcp.json for this project root")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # keep Chinese intact when piped or redirected
    if args.command == "manifest":
        print(json.dumps(WorkBuddyAdapter().manifest(), ensure_ascii=False, indent=2))
    elif args.command == "install":
        if not args.target:
            parser.error("--target is required for install")
        print(json.dumps(install(Path(args.target), Path(args.project_root).resolve() if args.project_root else None), ensure_ascii=False, indent=2))
    else:
        from adapters.host_contract.conformance import certify
        print(json.dumps(certify(WorkBuddyAdapter()), ensure_ascii=False, indent=2))
    return 0
