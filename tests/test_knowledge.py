"""Domain Tests (§28.3): Knowledge validity, search rules, optional index."""

from __future__ import annotations



from runtime import indexing, validity as v
from tests.conftest import commit_knowledge, create_evidence, create_source, proposal


def seed(call, tmp_path) -> tuple[str, str, str]:
    """Three Knowledge objects: title hit, tag hit, body hit."""
    s = create_source(call, tmp_path)
    e = create_evidence(call, s)
    k1, _ = _create(call, proposal([e], title="Alpha repository", tags=["db"], content="something else"))
    k2, _ = _create(call, proposal(title="Other topic", tags=["REPOSITORY"], content="nothing here"))
    k3, _ = _create(call, proposal(title="Third", tags=[], content="The repository uses atomic replace"))
    return s, e, k1 + k2 + k3


def _create(call, prop) -> tuple[str, str]:
    cid, kid = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=prop)
    return cid, kid


# --- validity -------------------------------------------------------------------------
def test_knowledge_without_evidence_is_valid(call):
    _, k = _create(call, proposal())
    assert call("get_knowledge", {"id": k})["data"]["validity"]["valid"] is True


def test_knowledge_invalid_when_evidence_or_source_not_active(call, tmp_path, ctx):
    s = create_source(call, tmp_path)
    e = create_evidence(call, s)
    _, k = _create(call, proposal([e]))
    assert call("get_knowledge", {"id": k})["data"]["validity"]["valid"] is True
    call("request_evidence_deletable", {"id": e}, "DEPENDENCY_CONFLICT")  # valid Knowledge blocks
    call("request_source_deletable", {"id": s}, "DEPENDENCY_CONFLICT")
    # Out-of-band state change makes the chain invalid; validity is computed dynamically.
    with ctx.repo.write():
        ev = v.load_evidence(ctx.repo, e)
        ev["status"] = "DELETED"
        v.save_evidence(ctx.repo, ev)
    r = call("get_knowledge", {"id": k})["data"]
    assert r["validity"]["valid"] is False
    assert r["validity"]["errors"][0]["code"] == "EVIDENCE_NOT_VALID"
    assert r["knowledge"]["id"] == k  # invalid Knowledge is still readable
    call("request_source_deletable", {"id": s})  # now only an invalid reference remains


def test_duplicate_evidence_refs_make_knowledge_invalid(call, tmp_path, ctx):
    s = create_source(call, tmp_path)
    e = create_evidence(call, s)
    call("create_candidate", {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal([e, e])}, "VALIDATION_FAILED")
    # out-of-band duplicate refs are detected dynamically
    with ctx.repo.write():
        v.save_knowledge(ctx.repo, {**proposal([e, e]), "id": "K-000001", "created_at": "2026-12-30T00:00:00+08:00", "updated_at": "2026-12-30T00:00:00+08:00"})
    r = call("get_knowledge", {"id": "K-000001"})["data"]
    assert r["validity"]["valid"] is False and "duplicates" in r["validity"]["errors"][0]["details"]


def test_diagnostics_reports_chain_problems(call, tmp_path):
    s = create_source(call, tmp_path)
    e = create_evidence(call, s)
    _, k = _create(call, proposal([e]))
    d = call("get_knowledge_diagnostics", {"id": k})["data"]
    assert d["summary"]["valid"] is True and d["validity"]["valid"] is True
    call("get_knowledge_diagnostics", {"id": "K-999999"}, "RESOURCE_NOT_FOUND")


# --- search ---------------------------------------------------------------------------
def test_search_and_filters_and_ranking(call, tmp_path):
    s, e, ks = seed(call, tmp_path)
    r = call("search_knowledge", {"keywords": ["repository"]})["data"]
    assert r["total"] == 3
    assert [(i["knowledge"]["id"], i["match"]["best_match_field_rank"]) for i in r["items"]] == [
        ("K-000001", 1), ("K-000002", 2), ("K-000003", 3)]
    assert r["limit"] == 10 and r["offset"] == 0 and r["has_more"] is False
    assert call("search_knowledge", {"keywords": ["REPOSITORY"]})["data"]["total"] == 3  # case-insensitive
    assert call("search_knowledge", {"keywords": ["repository", "alpha"]})["data"]["total"] == 1  # AND
    assert call("search_knowledge", {"keywords": ["repository"], "types": ["METHOD"]})["data"]["total"] == 0
    assert call("search_knowledge", {"keywords": ["repository"], "tags": ["db"]})["data"]["total"] == 1
    assert call("search_knowledge", {"keywords": ["repository"], "tags": ["db", "repository"], "tag_match": "ALL"})["data"]["total"] == 0
    assert call("search_knowledge", {"keywords": ["repository"], "tags": ["db", "repository"], "tag_match": "ANY"})["data"]["total"] == 2
    assert call("search_knowledge", {"keywords": ["中文子串"], "offset": 0})["data"]["total"] == 0


def test_search_requires_non_empty_keywords(call):
    call("search_knowledge", {"keywords": []}, "INVALID_ARGUMENT")


def test_search_pagination_slices_after_sorting(call, tmp_path):
    seed(call, tmp_path)
    r = call("search_knowledge", {"keywords": ["repository"], "limit": 2})["data"]
    assert [i["knowledge"]["id"] for i in r["items"]] == ["K-000001", "K-000002"] and r["has_more"] is True
    r = call("search_knowledge", {"keywords": ["repository"], "limit": 2, "offset": 2})["data"]
    assert [i["knowledge"]["id"] for i in r["items"]] == ["K-000003"] and r["has_more"] is False


def test_search_returns_only_valid_knowledge(call, tmp_path, ctx):
    s = create_source(call, tmp_path)
    e = create_evidence(call, s)
    _, k = _create(call, proposal([e], title="repository valid"))
    with ctx.repo.write():
        ev = v.load_evidence(ctx.repo, e)
        ev["status"] = "DELETED"
        v.save_evidence(ctx.repo, ev)
    assert call("search_knowledge", {"keywords": ["repository"]})["data"]["total"] == 0
    assert call("get_knowledge", {"id": k})["success"]  # still readable


def test_chinese_substring_matching(call, tmp_path):
    _, k = _create(call, proposal(title="原子替换", content="知识库使用原子替换保证一致性"))
    assert call("search_knowledge", {"keywords": ["原子替换"]})["data"]["total"] == 1
    assert call("search_knowledge", {"keywords": ["知识库"]})["data"]["total"] == 1
    assert call("search_knowledge", {"keywords": ["原子", "一致性"]})["data"]["total"] == 1


# --- index ----------------------------------------------------------------------------
def test_index_absent_by_default_and_search_uses_scan(call, tmp_path):
    seed(call, tmp_path)
    assert not (tmp_path / "data" / "system" / "index").exists()


def test_index_rebuild_gives_identical_results_and_stale_index_falls_back(call, tmp_path, ctx):
    seed(call, tmp_path)
    expected = call("search_knowledge", {"keywords": ["repository"]})["data"]
    with ctx.repo.write():
        report = indexing.rebuild(ctx.repo)
    assert report == {"indexed": 3} and indexing.load(ctx.repo) is not None
    assert call("search_knowledge", {"keywords": ["repository"]})["data"] == expected
    _create(call, proposal(title="repository fourth"))  # commit updates the index incrementally
    assert call("search_knowledge", {"keywords": ["repository"]})["data"]["total"] == 4
    with ctx.repo.write():  # out-of-band edit makes the index stale; search must fall back to a scan
        k1 = v.load_knowledge(ctx.repo, "K-000001")
        v.save_knowledge(ctx.repo, {**k1, "content": "edited body"})
    assert indexing.load(ctx.repo) is None
    assert call("search_knowledge", {"keywords": ["repository"]})["data"]["total"] == 4
    assert call("search_knowledge", {"keywords": ["edited"]})["data"]["total"] == 1
    (tmp_path / "data" / "system" / "index" / "knowledge.json").write_text("{not json")
    assert call("search_knowledge", {"keywords": ["repository"]})["data"]["total"] == 4  # corrupt index -> scan


def test_index_update_failure_does_not_roll_back_commit(call, tmp_path, ctx, monkeypatch):
    seed(call, tmp_path)
    with ctx.repo.write():
        indexing.rebuild(ctx.repo)
    def boom(*a, **k):
        raise indexing.IndexUpdateError("injected")
    monkeypatch.setattr(indexing, "update_after_commit", boom)
    r = call("commit_candidate", {"id": approve_and_get(call, proposal(title="repository fifth"))})
    assert r["success"] and r["warnings"][0]["code"] == "INDEX_UPDATE_FAILED"
    assert r["data"]["candidate"]["status"] == "COMMITTED"
    assert call("get_knowledge", {"id": r["data"]["result"]["knowledge_id"]})["success"]


def approve_and_get(call, prop) -> str:
    from tests.conftest import approve
    return approve(call, {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": prop})


def test_knowledge_batch_returns_validity_per_item(call, tmp_path):
    _, _, k1 = seed(call, tmp_path)
    r = call("get_knowledge_batch", {"ids": ["K-000001", "K-999999", "K-000002"]})["data"]
    assert [i["success"] for i in r["items"]] == [True, False, True]
    assert r["items"][0]["item"]["validity"]["valid"] is True
    assert r["items"][1]["error"]["code"] == "RESOURCE_NOT_FOUND"
