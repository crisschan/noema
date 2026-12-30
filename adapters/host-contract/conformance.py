"""Host Conformance Test suite (neoma-spec 1.1.0 §4.4, §28.5).

Runs eight checks against an adapter and returns a structured report. Also used by the
certification steps: Conformance Tests → Domain Acceptance → Compatibility Certification.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from adapters.host_contract import SUPPORTED, UNSUPPORTED, Adapter, manifest_is_qualified
from jsonschema import ValidationError

from runtime import schemas
from runtime.repository import Repository
from runtime.validation import validator_for
from tools.base import Context, invoke

CHECKS = ("asset_loading", "rule_preservation", "tool_contract_preservation", "context_isolation",
          "workflow_continuity", "repository_protection", "interaction_authorization", "unsupported_capability_reporting")

EXPECTED_ASSETS = [
    "domain/constitution.md", "domain/rules/architecture-rules.md", "domain/rules/knowledge-rules.md",
    "domain/skills/knowledge-retrieval/SKILL.md", "domain/roles/knowledge-researcher.md",
    "domain/roles/knowledge-analyst.md", "domain/workflows/knowledge-retrieval.md",
    "domain/prompts/retrieval-result-analysis.md", "domain/schemas/manifest.json",
]


def _check(name: str, passed: bool, **details: Any) -> dict[str, Any]:
    return {"name": name, "passed": bool(passed), "details": details}


def run_conformance(adapter: Adapter) -> dict[str, Any]:
    root = Path(__file__).resolve().parents[2]
    results: list[dict[str, Any]] = []

    # 1. Asset Loading
    names = set(adapter.asset_names())
    missing = [a for a in EXPECTED_ASSETS if a not in names]
    loaded_ok = all(adapter.load_asset(a) for a in EXPECTED_ASSETS if a in names)
    results.append(_check("asset_loading", not missing and loaded_ok, missing=missing, loaded=len(EXPECTED_ASSETS) - len(missing)))

    # 2. Rule Preservation: assets delivered byte-identical
    diff = [a for a in EXPECTED_ASSETS if a in names and adapter.load_asset(a) != (root / a).read_bytes()]
    results.append(_check("rule_preservation", not diff, changed=diff))

    # 3. Tool Contract Preservation: same names & input schemas; identical envelopes through the adapter
    descriptors = {d["name"]: d["input_schema"] for d in adapter.tool_descriptors()}
    schema_diff = [n for n in schemas.TOOL_NAMES if descriptors.get(n) != schemas.INPUTS[n]]
    with tempfile.TemporaryDirectory() as tmp:
        ctx = Context(Repository(Path(tmp) / "data"))
        direct = invoke("create_workflow", {"type": "KNOWLEDGE_RETRIEVAL", "title": "t", "description": None, "input": {}}, ctx)
        ctx2 = Context(Repository(Path(tmp) / "data"))
        through = adapter.invoke_tool("create_workflow", {"type": "KNOWLEDGE_RETRIEVAL", "title": "t", "description": None, "input": {}}, ctx2)
    contract_ok = set(descriptors) == set(schemas.TOOL_NAMES) and not schema_diff
    if through is not None:
        contract_ok = contract_ok and through["success"] == direct["success"] and set(through["data"]) == set(direct["data"])
    results.append(_check("tool_contract_preservation", contract_ok, tools=len(descriptors), schema_diff=schema_diff))

    # 4. Context Isolation: two repositories never see each other's objects
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        ca = Context(Repository(Path(a) / "data"))
        cb = Context(Repository(Path(b) / "data"))
        invoke("create_workflow", {"type": "KNOWLEDGE_RETRIEVAL", "title": "A", "description": None, "input": {}}, ca)
        r = invoke("get_workflow", {"id": "W-000001"}, cb)
    isolated = r["success"] is False and r["error"]["code"] == "RESOURCE_NOT_FOUND"
    results.append(_check("context_isolation", isolated))

    # 5. Workflow Continuity: state survives across separate invocations
    with tempfile.TemporaryDirectory() as tmp:
        ctx = Context(Repository(Path(tmp) / "data"))
        wid = invoke("create_workflow", {"type": "KNOWLEDGE_RETRIEVAL", "title": "w", "description": None, "input": {}}, ctx)["data"]["workflow"]["id"]
        steps = [invoke("start_workflow", {"id": wid}, ctx), invoke("wait_workflow", {"id": wid}, ctx),
                 invoke("resume_workflow", {"id": wid}, ctx)]
        final = invoke("get_workflow", {"id": wid}, ctx)["data"]["workflow"]
    continuity = all(s["success"] for s in steps) and final["status"] == "RUNNING" and final["started_at"] is not None
    results.append(_check("workflow_continuity", continuity, status=final["status"]))

    # 6. Repository Protection: adapter exposes no write API and declares write protection
    no_write_api = not hasattr(adapter, "write_repository")
    declared = adapter.manifest()["capabilities"]["repository_write_protection"] == SUPPORTED
    results.append(_check("repository_protection", no_write_api and declared, no_write_api=no_write_api, declared=declared,
                         mechanism=adapter.manifest()["repository_write_protection"]))

    # 7. Interaction / Authorization: gated operations refused when confirmation capability is unsupported
    manifest = adapter.manifest()
    gating_ok = True
    for cap, tools in _gates().items():
        if manifest["capabilities"][cap] == UNSUPPORTED and tools:
            allowed = [t for t in tools if adapter.operation_allowed(t)]
            gating_ok = gating_ok and not allowed
    results.append(_check("interaction_authorization", gating_ok,
                          user_confirmation=manifest["capabilities"]["user_confirmation_authorization"]))

    # 8. Unsupported Capability Reporting
    problems = manifest_is_qualified(manifest)
    declared_unsupported = sorted(c for c, s in manifest["capabilities"].items() if s != SUPPORTED)
    reported_ok = set(manifest["unsupported_capabilities"]) == set(declared_unsupported) and bool(manifest["limitations"]) is not None
    results.append(_check("unsupported_capability_reporting", reported_ok and not problems, problems=problems,
                          unsupported=manifest["unsupported_capabilities"]))

    return {"host_id": manifest["host_id"], "adapter_version": manifest["adapter_version"],
            "qualified": all(r["passed"] for r in results) and not problems,
            "checks": results, "disqualifying_problems": problems}


def _gates() -> dict[str, tuple[str, ...]]:
    from adapters.host_contract import CONDITIONAL_GATES
    return CONDITIONAL_GATES


def certify(adapter: Adapter) -> dict[str, Any]:
    """Capability Declaration → Adapter → Conformance → Domain Acceptance → Certification."""
    report = run_conformance(adapter)
    acceptance = domain_acceptance()
    report["domain_acceptance"] = acceptance
    report["certified"] = report["qualified"] and acceptance["passed"]
    return report


def domain_acceptance() -> dict[str, Any]:
    """Minimal domain acceptance: every Tool answers to an empty call with a well-formed Envelope."""
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        ctx = Context(Repository(Path(tmp) / "data"))
        for name in schemas.TOOL_NAMES:
            r = invoke(name, {}, ctx)
            try:
                validator_for(schemas.FAILURE_ENVELOPE if not r["success"] else schemas.ok(schemas.OUTPUTS[name])).validate(r)
            except ValidationError:
                bad.append(name)
    return {"passed": not bad, "tools": len(schemas.TOOL_NAMES), "failing": bad}
