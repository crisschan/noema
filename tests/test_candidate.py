"""Domain Tests (§28.3) and Commit/Recovery Tests (§28.4) for Candidates."""

from __future__ import annotations

import json

import pytest

import tools
from runtime import ids, validity as v
from tests.conftest import Crash, approve, commit_knowledge, create_evidence, create_source, proposal


def test_candidate_lifecycle_and_state_guards(call, tmp_path):
    cid = call("create_candidate", {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal()})["data"]["candidate"]["id"]
    assert call("get_candidate", {"id": cid})["data"]["candidate"]["status"] == "DRAFT"
    call("commit_candidate", {"id": cid}, "CANDIDATE_NOT_APPROVED")
    call("review_candidate", {"id": cid, "decision": "APPROVE", "comment": None}, "CANDIDATE_NOT_PENDING_REVIEW")
    call("update_candidate", {"id": cid, "proposed_knowledge": proposal(title="Changed")})
    call("submit_candidate_for_review", {"id": cid})
    call("update_candidate", {"id": cid, "proposed_knowledge": proposal()}, "CANDIDATE_NOT_DRAFT")
    call("submit_candidate_for_review", {"id": cid}, "CANDIDATE_NOT_DRAFT")
    call("review_candidate", {"id": cid, "decision": "APPROVE", "comment": "looks right"})
    call("review_candidate", {"id": cid, "decision": "REJECT", "comment": None}, "CANDIDATE_NOT_PENDING_REVIEW")  # single review
    r = call("commit_candidate", {"id": cid})["data"]
    assert r["candidate"]["status"] == "COMMITTED" and r["result"]["operation"] == "CREATE"
    assert call("update_candidate", {"id": cid, "proposed_knowledge": proposal()}, "CANDIDATE_NOT_DRAFT")


def test_rejected_is_terminal(call):
    cid = approve(call, {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal()}, decision="REJECT")
    assert call("get_candidate", {"id": cid})["data"]["candidate"]["status"] == "REJECTED"
    call("commit_candidate", {"id": cid}, "CANDIDATE_NOT_APPROVED")


def test_one_candidate_one_change_and_proposal_validation(call, tmp_path):
    call("create_candidate", {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal(tags=["a", "A"])}, "VALIDATION_FAILED")
    call("create_candidate", {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal(title="  ")}, "VALIDATION_FAILED")
    call("create_candidate", {"operation": "UPDATE", "target_knowledge_id": "K-999999", "proposed_knowledge": proposal()}, "RESOURCE_NOT_FOUND")
    call("create_candidate", {"operation": "CREATE", "target_knowledge_id": None, "workflow_id": "W-999999", "proposed_knowledge": proposal()}, "RESOURCE_NOT_FOUND")
    wid = call("create_workflow", {"type": "KNOWLEDGE_RETRIEVAL", "title": "w", "description": None, "input": {}})["data"]["workflow"]["id"]
    c = call("create_candidate", {"operation": "CREATE", "target_knowledge_id": None, "workflow_id": wid, "proposed_knowledge": proposal()})["data"]["candidate"]
    assert c["workflow_id"] == wid and c["target_version_hash"] is None


def test_update_is_full_replacement_and_keeps_created_at(call, tmp_path):
    _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal(title="v1"))
    before = call("get_knowledge", {"id": k})["data"]["knowledge"]
    cid = approve(call, {"operation": "UPDATE", "target_knowledge_id": k, "proposed_knowledge": proposal(title="v2", tags=["new"])})
    r = call("commit_candidate", {"id": cid})["data"]
    after = call("get_knowledge", {"id": k})["data"]["knowledge"]
    assert after["title"] == "v2" and after["tags"] == ["new"] and after["content"] == "Knowledge uses atomic replace"
    assert after["created_at"] == before["created_at"] and after["updated_at"] != before["updated_at"]
    assert r["candidate"]["target_version_hash"].startswith("sha256:")
    assert r["result"]["content_hash"].startswith("sha256:")


def test_hash_compare_blocks_update_and_delete_on_changed_target(call, tmp_path, ctx):
    _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal(title="v1"))
    cid = approve(call, {"operation": "UPDATE", "target_knowledge_id": k, "proposed_knowledge": proposal(title="v2")})
    did = approve(call, {"operation": "DELETE", "target_knowledge_id": k, "proposed_knowledge": None})
    with ctx.repo.write():  # out-of-band change after the Candidates were created
        v.save_knowledge(ctx.repo, {**v.load_knowledge(ctx.repo, k), "content": "edited"})
    for c in (cid, did):
        call("commit_candidate", {"id": c}, "TARGET_VERSION_CONFLICT")
        assert call("get_candidate", {"id": c})["data"]["candidate"]["status"] == "COMMIT_FAILED"
    assert call("get_knowledge", {"id": k})["data"]["knowledge"]["content"] == "edited"


def test_commit_validates_evidence_chain(call, ctx):
    s = create_source(call, ctx.repo.root.parent)
    e = create_evidence(call, s)
    cid = approve(call, {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal([e])})
    with ctx.repo.write():  # evidence becomes non-referable after approval
        ev = v.load_evidence(ctx.repo, e)
        ev["status"] = "DELETED"
        v.save_evidence(ctx.repo, ev)
    r = call("commit_candidate", {"id": cid}, "EVIDENCE_NOT_VALID")
    assert r["error"]["details"]["evidence_id"] == e
    # Submit already refuses a proposal with an unknown Evidence reference.
    cid2 = call("create_candidate", {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal(["E-999999"])})["data"]["candidate"]["id"]
    call("submit_candidate_for_review", {"id": cid2}, "EVIDENCE_NOT_VALID")


# --- recovery / fault injection ---------------------------------------------------------
def _approved_create(call, evidence: str | None = None) -> str:
    return approve(call, {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal([evidence] if evidence else [])})


def _crash_commit(call, cid: str, stage: str, crash_at) -> None:
    crash_at(stage)
    with pytest.raises(Crash):
        tools.REGISTRY["commit_candidate"].handler(call.ctx, {"id": cid})


def test_create_recovery_at_every_stage(call, crash_at):
    for stage in ("create:after_prepare", "create:after_write", "after_verify_start"):
        crash_at.clear()
        cid = _approved_create(call)
        _crash_commit(call, cid, stage, crash_at)
        crash_at.clear()
        r = call("commit_candidate", {"id": cid})
        assert r["success"] and r["data"]["candidate"]["status"] == "COMMITTED", stage
        kid = r["data"]["result"]["knowledge_id"]
        assert r["data"]["result"]["content_hash"].startswith("sha256:")
        assert call("get_knowledge", {"id": kid})["data"]["validity"]["valid"] is True


def test_create_recovers_knowledge_id_persisted_before_write(call, tmp_path, crash_at):
    cid = _approved_create(call)
    crash_at("create:after_prepare")
    with pytest.raises(Crash):
        tools.REGISTRY["commit_candidate"].handler(call.ctx, {"id": cid})
    reserved = json.loads((tmp_path / "data" / "candidates" / f"{cid}.json").read_text())["commit"]["target_knowledge_id"]
    assert reserved == "K-000001"
    crash_at.clear()
    assert call("commit_candidate", {"id": cid})["data"]["result"]["knowledge_id"] == reserved


def test_create_with_mismatching_existing_file_requires_recovery(call, tmp_path, crash_at, ctx):
    cid = _approved_create(call)
    crash_at("create:after_prepare")
    with pytest.raises(Crash):
        tools.REGISTRY["commit_candidate"].handler(call.ctx, {"id": cid})
    with ctx.repo.write():
        v.save_knowledge(ctx.repo, {**proposal(title="Something else"), "id": "K-000001", "created_at": "2026-12-30T00:00:00+08:00", "updated_at": "2026-12-30T00:00:00+08:00"})
    crash_at.clear()
    call("commit_candidate", {"id": cid}, "RECOVERY_REQUIRED")
    assert call("get_knowledge", {"id": "K-000001"})["data"]["knowledge"]["title"] == "Something else"  # never overwritten


def test_update_recovery(call, tmp_path, crash_at):
    _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal(title="v1"))
    for stage in ("update:after_write", "after_verify_start"):
        crash_at.clear()
        cid = approve(call, {"operation": "UPDATE", "target_knowledge_id": k, "proposed_knowledge": proposal(title=f"v-{stage}")})
        _crash_commit(call, cid, stage, crash_at)
        crash_at.clear()
        r = call("commit_candidate", {"id": cid})
        assert r["success"], stage
        assert call("get_knowledge", {"id": k})["data"]["knowledge"]["title"] == f"v-{stage}"


def test_update_retry_refuses_to_overwrite_unknown_state(call, tmp_path, crash_at, ctx):
    _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal(title="v1"))
    cid = approve(call, {"operation": "UPDATE", "target_knowledge_id": k, "proposed_knowledge": proposal(title="v2")})
    crash_at("after_verify_start")
    with pytest.raises(Crash):
        tools.REGISTRY["commit_candidate"].handler(call.ctx, {"id": cid})  # replacement done, verify not recorded
    with ctx.repo.write():
        v.save_knowledge(ctx.repo, {**v.load_knowledge(ctx.repo, k), "title": "someone edited"})
    crash_at.clear()
    call("commit_candidate", {"id": cid}, "TARGET_VERSION_CONFLICT")
    assert call("get_knowledge", {"id": k})["data"]["knowledge"]["title"] == "someone edited"


def test_delete_recovery(call, tmp_path, crash_at):
    for stage in ("delete:after_record", "delete:after_delete", "after_verify_start"):
        crash_at.clear()
        _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal(title="to delete"))
        cid = approve(call, {"operation": "DELETE", "target_knowledge_id": k, "proposed_knowledge": None})
        _crash_commit(call, cid, stage, crash_at)
        crash_at.clear()
        r = call("commit_candidate", {"id": cid})
        assert r["success"] and r["data"]["result"]["operation"] == "DELETE", stage
        assert call("get_knowledge", {"id": k}, "RESOURCE_NOT_FOUND")
        record = json.loads((tmp_path / "data" / "system" / "deletion_records" / "knowledge" / f"{k}.json").read_text())
        assert record["record_id"] == f"DR-{k}" and record["candidate_id"] == cid
    assert ids.read_registry(call.ctx.repo)["K"] == 3  # IDs never reused


def test_delete_with_vanished_target_never_creates_record(call, tmp_path, ctx):
    _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal())
    cid = approve(call, {"operation": "DELETE", "target_knowledge_id": k, "proposed_knowledge": None})
    with ctx.repo.write():
        ctx.repo.remove_file(*v.knowledge_path(k))  # vanished out-of-band
    call("commit_candidate", {"id": cid}, "RESOURCE_NOT_FOUND")
    assert not (tmp_path / "data" / "system" / "deletion_records" / "knowledge" / f"{k}.json").exists()


def test_duplicate_commit_is_idempotent(call):
    cid = _approved_create(call)
    first = call("commit_candidate", {"id": cid})["data"]
    second = call("commit_candidate", {"id": cid})["data"]
    assert first == second and first["candidate"]["commit"]["phase"] == "SUCCEEDED"
    assert len(call.ctx.repo.list_names("knowledge")) == 1


def test_commit_records_phases_and_failures(call, ctx):
    s = create_source(call, ctx.repo.root.parent)
    e = create_evidence(call, s)
    cid = approve(call, {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal([e])})
    with ctx.repo.write():
        ev = v.load_evidence(ctx.repo, e)
        ev["status"] = "DELETED"
        v.save_evidence(ctx.repo, ev)
    call("commit_candidate", {"id": cid}, "EVIDENCE_NOT_VALID")
    c = call("get_candidate", {"id": cid})["data"]["candidate"]
    assert c["status"] == "COMMIT_FAILED" and c["commit"]["phase"] == "FAILED" and c["commit"]["failure"]["code"] == "EVIDENCE_NOT_VALID"
    assert c["result"] is None


def test_successful_commit_records_phase_and_attempt(call):
    cid = approve(call, {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal()})
    r = call("commit_candidate", {"id": cid})["data"]["candidate"]
    assert r["commit"]["phase"] == "SUCCEEDED" and r["commit"]["attempt"] == 1 and r["commit"]["completed_at"]
    call("commit_candidate", {"id": cid})  # idempotent: no new attempt
    assert call("get_candidate", {"id": cid})["data"]["candidate"]["commit"]["attempt"] == 1


def test_list_candidates_filters_and_orders(call, tmp_path):
    c1 = approve(call, {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal()})
    c2 = call("create_candidate", {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal()})["data"]["candidate"]["id"]
    call("commit_candidate", {"id": c1})
    r = call("list_candidates", {"status": ["DRAFT"]})["data"]
    assert [c["id"] for c in r["items"]] == [c2] and r["total"] == 1
    r = call("list_candidates", {"operation": ["CREATE"], "limit": 1})["data"]
    assert r["total"] == 2 and r["has_more"] is True and len(r["items"]) == 1
    call("list_candidates", {"limit": 10**6}, "INVALID_ARGUMENT")


def test_candidate_batch(call):
    c1 = approve(call, {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal()})
    r = call("get_candidate_batch", {"ids": [c1, "C-999999"]})["data"]
    assert r["succeeded"] == 1 and r["items"][1]["error"]["code"] == "RESOURCE_NOT_FOUND"
