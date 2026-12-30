"""Domain Tests (§28.3): Workflow state machine."""

from __future__ import annotations


from tests.conftest import proposal

W = {"type": "KNOWLEDGE_RETRIEVAL", "title": "Find architecture notes", "description": "d", "input": {"keywords": ["repository"]}}


def test_create_workflow_validates_type(call):
    call("create_workflow", {"type": "KNOWLEDGE_EVOLUTION", "title": "x", "description": None, "input": {}}, "WORKFLOW_TYPE_UNSUPPORTED")
    r = call("create_workflow", W)["data"]["workflow"]
    assert r["status"] == "PENDING" and r["started_at"] is None and r["completed_at"] is None and r["failure"] is None and r["result"] is None


def test_happy_path_lifecycle(call):
    wid = call("create_workflow", W)["data"]["workflow"]["id"]
    w = call("start_workflow", {"id": wid})["data"]["workflow"]
    assert w["status"] == "RUNNING" and w["started_at"] is not None
    started = w["started_at"]
    assert call("start_workflow", {"id": wid})["data"]["workflow"]["status"] == "RUNNING"  # idempotent
    assert call("wait_workflow", {"id": wid})["data"]["workflow"]["status"] == "WAITING"
    assert call("wait_workflow", {"id": wid})["data"]["workflow"]["status"] == "WAITING"  # idempotent
    assert call("resume_workflow", {"id": wid})["data"]["workflow"]["started_at"] == started  # not reset
    r = call("complete_workflow", {"id": wid, "result": {"summary": "found 3", "candidate_ids": []}})["data"]["workflow"]
    assert r["status"] == "COMPLETED" and r["completed_at"] and r["result"]["summary"] == "found 3"
    assert call("complete_workflow", {"id": wid, "result": {"summary": "other", "candidate_ids": []}})["data"]["workflow"]["result"]["summary"] == "found 3"


def test_illegal_transitions_and_terminal_states(call):
    wid = call("create_workflow", W)["data"]["workflow"]["id"]
    call("wait_workflow", {"id": wid}, "INVALID_STATE")
    call("resume_workflow", {"id": wid}, "INVALID_STATE")
    call("complete_workflow", {"id": wid, "result": {"summary": "s", "candidate_ids": []}}, "INVALID_STATE")
    call("fail_workflow", {"id": wid, "failure": {"code": "X", "message": "m", "details": {}}}, "INVALID_STATE")
    call("start_workflow", {"id": wid})
    assert call("abort_workflow", {"id": wid})["data"]["workflow"]["completed_at"]
    for name, params in (("start_workflow", {"id": wid}), ("wait_workflow", {"id": wid}), ("resume_workflow", {"id": wid}),
                         ("complete_workflow", {"id": wid, "result": {"summary": "s", "candidate_ids": []}}),
                         ("fail_workflow", {"id": wid, "failure": {"code": "X", "message": "m", "details": {}}})):
        call(name, params, "WORKFLOW_TERMINAL_STATE")
    assert call("abort_workflow", {"id": wid})["data"]["workflow"]["status"] == "ABORTED"  # repeat of the target state is idempotent


def test_fail_from_waiting(call):
    wid = call("create_workflow", W)["data"]["workflow"]["id"]
    call("start_workflow", {"id": wid})
    call("wait_workflow", {"id": wid})
    w = call("fail_workflow", {"id": wid, "failure": {"code": "REPO_UNAVAILABLE", "message": "m", "details": {"path": "data"}}})["data"]["workflow"]
    assert w["status"] == "FAILED" and w["failure"]["code"] == "REPO_UNAVAILABLE" and w["completed_at"]
    assert call("fail_workflow", {"id": wid, "failure": {"code": "OTHER", "message": "m", "details": {}}})["data"]["workflow"]["failure"]["code"] == "REPO_UNAVAILABLE"


def test_abort_keeps_candidates(call):
    wid = call("create_workflow", W)["data"]["workflow"]["id"]
    call("start_workflow", {"id": wid})
    cid = call("create_candidate", {"operation": "CREATE", "target_knowledge_id": None, "workflow_id": wid, "proposed_knowledge": proposal()})["data"]["candidate"]["id"]
    call("abort_workflow", {"id": wid})
    assert call("get_candidate", {"id": cid})["data"]["candidate"]["status"] == "DRAFT"
    assert call("list_candidates", {"workflow_id": wid})["data"]["total"] == 1


def test_workflow_completion_does_not_require_candidates_done(call):
    wid = call("create_workflow", W)["data"]["workflow"]["id"]
    call("start_workflow", {"id": wid})
    cid = call("create_candidate", {"operation": "CREATE", "target_knowledge_id": None, "workflow_id": wid, "proposed_knowledge": proposal()})["data"]["candidate"]["id"]
    assert call("complete_workflow", {"id": wid, "result": {"summary": "s", "candidate_ids": [cid]}})["success"]


def test_get_and_batch(call):
    wid = call("create_workflow", W)["data"]["workflow"]["id"]
    r = call("get_workflow_batch", {"ids": [wid, "W-999999"]})["data"]
    assert [i["success"] for i in r["items"]] == [True, False]
    call("get_workflow", {"id": "W-999999"}, "RESOURCE_NOT_FOUND")
