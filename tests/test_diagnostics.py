"""Repository-level diagnostics (read-only)."""

from __future__ import annotations

import pytest

import tools
from runtime import diagnostics, ids, indexing, validity as v
from tests.conftest import Crash, approve, commit_knowledge, create_evidence, create_source, proposal


def test_clean_repository_is_valid(call):
    report = diagnostics.repository_diagnostics(call.ctx.repo)
    assert report["valid"] and report["diagnostics"] == [] and report["id_registry_ok"]


def test_reports_registry_below_objects(call, ctx):
    commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal())
    with ctx.repo.write():
        ids.write_registry(ctx.repo, {"S": 0, "E": 0, "K": 0, "C": 0, "W": 0})
    report = diagnostics.repository_diagnostics(ctx.repo)
    assert not report["valid"] and report["diagnostics"][0]["code"] == "ID_REGISTRY_CORRUPTED"
    with ctx.repo.write():
        ids.rebuild(ctx.repo)
    assert diagnostics.repository_diagnostics(ctx.repo)["id_registry_ok"]


def test_reports_unfinished_commit_without_resuming(call, crash_at):
    cid = approve(call, {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal()})
    crash_at("create:after_write")
    with pytest.raises(Crash):
        tools.REGISTRY["commit_candidate"].handler(call.ctx, {"id": cid})
    crash_at.clear()
    report = diagnostics.repository_diagnostics(call.ctx.repo)
    assert report["unfinished_commits"] == 1 and report["diagnostics"][0]["code"] == "RECOVERY_REQUIRED"
    assert call("get_knowledge", {"id": "K-000001"})["success"]  # diagnostics did not touch state
    assert call("get_candidate", {"id": cid})["data"]["candidate"]["status"] == "APPROVED"


def test_reports_invalid_knowledge_and_stale_index_as_warnings(call, ctx, tmp_path):
    s = create_source(call, tmp_path)
    e = create_evidence(call, s)
    _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal([e]))
    with ctx.repo.write():
        indexing.rebuild(ctx.repo)
        ctx.repo.remove_file(*v.evidence_path(e))  # Evidence vanished out-of-band -> Knowledge chain broken
        v.save_knowledge(ctx.repo, {**v.load_knowledge(ctx.repo, k), "content": "edited"})  # makes the index stale
    report = diagnostics.repository_diagnostics(ctx.repo)
    codes = {d["code"] for d in report["diagnostics"]}
    assert "KNOWLEDGE_INVALID" in codes and "INDEX_UNAVAILABLE" in codes and report["invalid_knowledge"] == 1
    assert report["valid"] is True  # these are warnings, not errors
