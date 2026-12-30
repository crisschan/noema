"""Host Conformance Tests (§28.5), Host Contract and the WorkBuddy MCP binding."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


from adapters import host_contract as hc
from adapters.host_contract.conformance import CHECKS, certify, run_conformance
from adapters.workbuddy import WorkBuddyAdapter
from adapters.workbuddy.mcp_server import handle, serve
from runtime import schemas
from runtime.repository import Repository
from tools.base import Context

ROOT = Path(__file__).resolve().parents[1]


def test_manifest_schema_and_qualification(tmp_path):
    adapter = WorkBuddyAdapter(data_dir=Repository(tmp_path / "data").root, user_confirmed=True)
    manifest = adapter.manifest()
    assert hc.validate_manifest(manifest) == []
    assert manifest["host_id"] == "workbuddy-desktop-workbench" and manifest["domain_agent_version"]
    assert hc.manifest_is_qualified(manifest) == []
    for cap, level in hc.CAPABILITY_LEVELS.items():
        if level == hc.REQUIRED:
            assert manifest["capabilities"][cap] == hc.SUPPORTED, cap
    # Every capability declaration must be backed by a probe or an explicit unsupported decision.
    probed = {p["probe"] for p in manifest["probes"]}
    assert {"mcp_stdio_roundtrip", "rules_readable", "data_dir_usable"} <= probed


def test_required_capability_missing_disqualifies(tmp_path):
    adapter = WorkBuddyAdapter(data_dir=Repository(tmp_path / "data").root)
    manifest = adapter.manifest()
    manifest["capabilities"]["tools_invocation"] = hc.UNSUPPORTED
    problems = hc.manifest_is_qualified(manifest)
    assert any("tools_invocation" in p for p in problems)


def test_conformance_covers_all_eight_areas(tmp_path):
    report = run_conformance(WorkBuddyAdapter(data_dir=Repository(tmp_path / "data").root))
    assert [c["name"] for c in report["checks"]] == list(CHECKS)
    assert all(c["passed"] for c in report["checks"]), report["checks"]
    assert report["qualified"] and report["disqualifying_problems"] == []


def test_gated_operations_refused_without_user_confirmation(tmp_path):
    adapter = WorkBuddyAdapter(data_dir=Repository(tmp_path / "data").root, user_confirmed=False)
    r = adapter.invoke_tool("delete_source", {"id": "S-000001", "deletion_reason": None})
    assert r["success"] is False and r["error"]["code"] == "INVALID_STATE"
    assert adapter.operation_allowed("search_knowledge") and not adapter.operation_allowed("commit_candidate")
    adapter.user_confirmed = True
    assert adapter.invoke_tool("delete_source", {"id": "S-000001", "deletion_reason": None})["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_adapter_has_no_repository_write_api_and_passes_tools_through(tmp_path):
    adapter = WorkBuddyAdapter(data_dir=Repository(tmp_path / "data").root)
    assert not hasattr(adapter, "write_repository")
    assert not hasattr(adapter, "write_bytes")
    ctx = Context(Repository(tmp_path / "data"))
    wid = adapter.invoke_tool("create_workflow", {"type": "KNOWLEDGE_RETRIEVAL", "title": "t", "description": None, "input": {}}, ctx)["data"]["workflow"]["id"]
    assert adapter.invoke_tool("get_workflow", {"id": wid}, ctx)["data"]["workflow"]["status"] == "PENDING"


def test_certify_includes_domain_acceptance(tmp_path):
    report = certify(WorkBuddyAdapter(data_dir=Repository(tmp_path / "data").root))
    assert report["domain_acceptance"] == {"passed": True, "tools": 33, "failing": []}
    assert report["certified"] is True


def test_mcp_server_handles_initialize_list_and_call(tmp_path):
    ctx = Context(Repository(tmp_path / "data"))
    init = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, ctx)
    assert init["result"]["protocolVersion"] == "2024-11-05" and init["result"]["serverInfo"]["name"] == "noema"
    assert handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, ctx) is None
    listed = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, ctx)["result"]["tools"]
    assert sorted(t["name"] for t in listed) == sorted(schemas.TOOL_NAMES)
    assert all(t["inputSchema"] == schemas.INPUTS[t["name"]] for t in listed)
    r = handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "get_source", "arguments": {"id": "S-000001"}}}, ctx)["result"]
    assert r["isError"] is True and json.loads(r["content"][0]["text"])["error"]["code"] == "RESOURCE_NOT_FOUND"
    r = handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "create_source", "arguments": {"source_type": "text", "title": "t", "text": {"content": "x"}}}}, ctx)["result"]
    assert r["isError"] is False
    assert handle({"jsonrpc": "2.0", "id": 5, "method": "bogus"}, ctx)["error"]["code"] == -32601


def test_mcp_serve_over_stdio(tmp_path):
    lines = io.StringIO(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\nnot json\n")
    out = io.StringIO()
    serve(lines, out)
    responses = [json.loads(l) for l in out.getvalue().splitlines()]
    assert responses[0]["id"] == 1 and responses[1]["error"]["code"] == -32700


def test_mcp_subprocess_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("NOEMA_DATA_DIR", str(tmp_path / "data"))
    proc = subprocess.run([sys.executable, "-m", "adapters.workbuddy.mcp_server"], cwd=str(ROOT), input=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n",
                          capture_output=True, text=True, timeout=60)
    assert len(json.loads(proc.stdout)["result"]["tools"]) == 33


def test_mcp_server_survives_unread_full_stderr(tmp_path, monkeypatch):
    """A launcher that pipes stderr but never reads it must not stall the server (regression: 30 s timeouts)."""
    monkeypatch.setenv("NOEMA_DATA_DIR", str(tmp_path / "data"))
    read_end, write_end = os.pipe()
    os.set_blocking(write_end, False)
    while True:
        try:
            os.write(write_end, b"x" * 4096)
        except BlockingIOError:
            break
    os.set_blocking(write_end, True)
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "create_source", "arguments": {
        "source_type": "text", "title": "t", "text": {"content": "x"}}}}
    proc = subprocess.Popen([sys.executable, "-m", "adapters.workbuddy.mcp_server"], cwd=str(ROOT),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=write_end, text=True)
    os.close(write_end)
    try:
        out, _ = proc.communicate(json.dumps(request) + "\n", timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
        pytest.fail("server stalled on a full stderr pipe")
    finally:
        os.close(read_end)
    result = json.loads(out)["result"]
    assert result["isError"] is False
    assert (tmp_path / "data" / "sources" / "S-000001").is_dir()  # the write reached disk


def test_mcp_server_is_utf8_even_under_gbk_default_encoding(tmp_path, monkeypatch):
    """Regression: Chinese text must not be garbled or crash when the platform default is GBK (Windows)."""
    monkeypatch.setenv("NOEMA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PYTHONIOENCODING", "gbk")
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "create_source", "arguments": {
        "source_type": "text", "title": "中文维基", "text": {"content": "知识工程"}}}}
    proc = subprocess.run([sys.executable, "-m", "adapters.workbuddy.mcp_server"], cwd=str(ROOT),
                           input=(json.dumps(request, ensure_ascii=False) + "\n").encode("utf-8"), capture_output=True, timeout=60)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")[-400:]
    result = json.loads(proc.stdout.decode("utf-8"))["result"]  # a UTF-8 reader (the Host) gets valid JSON
    assert json.loads(result["content"][0]["text"])["data"]["source"]["title"] == "中文维基"
    original = (tmp_path / "data" / "sources" / "S-000001")
    assert "知识工程" in (original / "original.txt").read_text(encoding="utf-8")
    assert (original / "extracted.md").read_text(encoding="utf-8").strip() == "知识工程"


def test_install_places_byte_identical_skill_and_rules(tmp_path):
    from adapters.workbuddy.adapter import install

    target = tmp_path / ".codebuddy"
    report = install(target, tmp_path)
    assert (target / "skills" / "knowledge-retrieval" / "SKILL.md").read_bytes() == (ROOT / "domain/skills/knowledge-retrieval/SKILL.md").read_bytes()
    installed = {p.name: p.read_bytes() for p in (target / "rules").glob("*.md")}
    assert installed == {
        "noema-constitution.md": (ROOT / "domain/constitution.md").read_bytes(),
        "noema-architecture-rules.md": (ROOT / "domain/rules/architecture-rules.md").read_bytes(),
        "noema-knowledge-rules.md": (ROOT / "domain/rules/knowledge-rules.md").read_bytes(),
    }
    assert not (target / "rules" / "noema.md").exists()  # legacy pointer file must not come back
    assert report["mcp_config_snippet"]["mcpServers"]["noema"]["type"] == "stdio"
    assert (tmp_path / ".workbuddy" / "mcp.json").exists()
    assert not (tmp_path / "data").exists()


def test_workbuddy_mcp_config_uses_project_path():
    from adapters.workbuddy.adapter import workbuddy_mcp_config

    config = workbuddy_mcp_config(Path("/srv/noema"), data_dir=Path("/srv/kb"))
    server = config["mcpServers"]["noema"]
    assert server["command"] == "uv" and server["args"][1] == "/srv/noema"
    assert server["env"] == {"NOEMA_DATA_DIR": "/srv/kb"}
    assert "env" not in workbuddy_mcp_config(Path("/srv/noema"))["mcpServers"]["noema"]


def test_domain_layer_has_no_workbuddy_specific_code():
    forbidden = ("workbuddy", "codebuddy", ".codebuddy")
    for path in list((ROOT / "runtime").glob("*.py")) + list((ROOT / "tools").glob("*.py")) + list((ROOT / "domain").rglob("*.md")):
        text = path.read_text(encoding="utf-8").lower()
        for word in forbidden:
            assert word not in text, f"{path} mentions {word}"
