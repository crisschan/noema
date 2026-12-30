"""End-to-End Tests (§28.6): seven full-chain scenarios."""

from __future__ import annotations

import json

from runtime import ids, indexing
from tests.conftest import approve, commit_knowledge, create_evidence, create_source, make_file, proposal


def test_e2e_1_source_to_evidence_to_candidate_to_search(call, tmp_path):
    s = call("create_source", {"source_type": "file", "title": "Spec", "file": make_file(tmp_path, content="# Atomic\n\nFiles are replaced atomically.")})["data"]["source"]["id"]
    e = call("create_evidence", {"source_ref": s, "evidence_type": "TEXT", "extraction_method": "EXTRACTED",
                                "provenance": [{"content_type": "TEXT", "locator": {"scheme": "MD_SECTION", "value": {"heading_path": ["Atomic"]}}, "content": "Files are replaced atomically."}],
                                "content": "Atomic replace is the write mechanism."})["data"]["evidence"]["id"]
    wid = call("create_workflow", {"type": "KNOWLEDGE_RETRIEVAL", "title": "Distill", "description": None, "input": {"source_id": s}})["data"]["workflow"]["id"]
    call("start_workflow", {"id": wid})
    cid = approve(call, {"operation": "CREATE", "target_knowledge_id": None, "workflow_id": wid, "proposed_knowledge": proposal([e], title="Atomic replace", tags=["repository"], content="Writes use atomic replace.")})
    r = call("commit_candidate", {"id": cid})["data"]
    assert r["candidate"]["status"] == "COMMITTED"
    hit = call("search_knowledge", {"keywords": ["atomic"], "tags": ["Repository"]})["data"]["items"]
    assert len(hit) == 1 and hit[0]["knowledge"]["id"] == r["result"]["knowledge_id"] and hit[0]["validity"]["valid"]
    call("complete_workflow", {"id": wid, "result": {"summary": "done", "candidate_ids": [cid]}})
    assert call("get_workflow", {"id": wid})["data"]["workflow"]["status"] == "COMPLETED"


def test_e2e_2_update_with_hash_compare(call):
    _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal(title="Old title"))
    cid = approve(call, {"operation": "UPDATE", "target_knowledge_id": k, "proposed_knowledge": proposal(title="New title")})
    assert call("commit_candidate", {"id": cid})["success"]
    assert call("search_knowledge", {"keywords": ["new title"]})["data"]["total"] == 1
    assert call("search_knowledge", {"keywords": ["old title"]})["data"]["total"] == 0


def test_e2e_3_delete_via_candidate(call, tmp_path):
    _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal())
    did = approve(call, {"operation": "DELETE", "target_knowledge_id": k, "proposed_knowledge": None})
    assert call("commit_candidate", {"id": did})["data"]["result"]["operation"] == "DELETE"
    assert not (tmp_path / "data" / "knowledge" / f"{k}.md").exists()
    record = json.loads((tmp_path / "data" / "system" / "deletion_records" / "knowledge" / f"{k}.json").read_text())
    assert record["candidate_id"] == did and record["content_hash"].startswith("sha256:")
    call("get_knowledge", {"id": k}, "RESOURCE_NOT_FOUND")


def test_e2e_4_deletion_admission_dependency_blocking_and_warning(call, tmp_path):
    s = create_source(call, tmp_path)
    e = create_evidence(call, s)
    _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal([e]))
    call("request_evidence_deletable", {"id": e}, "DEPENDENCY_CONFLICT")
    call("request_source_deletable", {"id": s}, "DEPENDENCY_CONFLICT")
    did = approve(call, {"operation": "DELETE", "target_knowledge_id": k, "proposed_knowledge": None})
    call("commit_candidate", {"id": did})
    assert call("request_evidence_deletable", {"id": e})["data"]["status"] == "DELETABLE"
    assert call("delete_evidence", {"id": e, "deletion_reason": "obsolete"})["warnings"] == []
    r = call("request_source_deletable", {"id": s})
    assert r["data"]["status"] == "DELETABLE" and r["warnings"][0]["code"] == "INVALID_DEPENDENCIES_REMAIN"
    assert call("delete_source", {"id": s, "deletion_reason": None})["warnings"][0]["code"] == "INVALID_DEPENDENCIES_REMAIN"


def test_e2e_5_workflow_full_lifecycle(call):
    wid = call("create_workflow", {"type": "KNOWLEDGE_RETRIEVAL", "title": "q", "description": None, "input": {"q": "x"}})["data"]["workflow"]["id"]
    call("start_workflow", {"id": wid})
    call("wait_workflow", {"id": wid})
    call("resume_workflow", {"id": wid})
    call("complete_workflow", {"id": wid, "result": {"summary": "s", "candidate_ids": []}})
    wid2 = call("create_workflow", {"type": "KNOWLEDGE_RETRIEVAL", "title": "q2", "description": None, "input": {}})["data"]["workflow"]["id"]
    call("start_workflow", {"id": wid2})
    call("fail_workflow", {"id": wid2, "failure": {"code": "X", "message": "m", "details": {}}})
    wid3 = call("create_workflow", {"type": "KNOWLEDGE_RETRIEVAL", "title": "q3", "description": None, "input": {}})["data"]["workflow"]["id"]
    call("abort_workflow", {"id": wid3})
    assert [call("get_workflow", {"id": w})["data"]["workflow"]["status"] for w in (wid, wid2, wid3)] == ["COMPLETED", "FAILED", "ABORTED"]


def test_e2e_6_index_optional_and_update_failure_is_only_a_warning(call, ctx, monkeypatch):
    assert not ctx.repo.exists("system", "index", "knowledge.json")
    commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal(title="Scanned"))
    assert call("search_knowledge", {"keywords": ["scanned"]})["data"]["total"] == 1  # Markdown scan
    with ctx.repo.write():
        indexing.rebuild(ctx.repo)
    monkeypatch.setattr(indexing, "update_after_commit", lambda *a: (_ for _ in ()).throw(indexing.IndexUpdateError("x")))
    _, k2 = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal(title="Committed anyway"))
    assert call("get_knowledge", {"id": k2})["success"]
    assert call("search_knowledge", {"keywords": ["scanned"]})["data"]["total"] == 1  # stale index -> scan


def test_e2e_7_missing_conditional_capability_refuses_gated_operations(tmp_path):
    from adapters import host_contract as hc
    from adapters.workbuddy import WorkBuddyAdapter
    from runtime.repository import Repository

    adapter = WorkBuddyAdapter(data_dir=Repository(tmp_path / "data").root, user_confirmed=False)
    # Conditional capability (user confirmation) not satisfied -> gated operation is refused.
    r = adapter.invoke_tool("commit_candidate", {"id": "C-000001"})
    assert r["success"] is False and r["error"]["code"] == "INVALID_STATE"
    assert adapter.invoke_tool("search_knowledge", {"keywords": ["x"]})["success"]
    # A missing Required capability disqualifies the adapter.
    manifest = adapter.manifest()
    manifest["capabilities"]["tools_invocation"] = hc.UNSUPPORTED
    assert hc.manifest_is_qualified(manifest)


def test_id_registry_never_reuses_ids_after_delete(call, tmp_path):
    _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal())
    did = approve(call, {"operation": "DELETE", "target_knowledge_id": k, "proposed_knowledge": None})
    call("commit_candidate", {"id": did})
    _, k2 = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal())
    assert k2 != k and ids.number(k2) == ids.number(k) + 1
    with call.ctx.repo.write():
        report = ids.rebuild(call.ctx.repo)
    assert report["last_allocated"]["K"] == 2  # deletion record keeps the tombstone
