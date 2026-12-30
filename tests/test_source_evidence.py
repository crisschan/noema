"""Domain Tests (§28.3): Source / Evidence behaviour."""

from __future__ import annotations



import tools
from runtime import validity as v
from tests.conftest import commit_knowledge, create_evidence, create_source, make_file, proposal


# --- Source -------------------------------------------------------------------------
def test_three_input_modes_are_mutually_exclusive(call, tmp_path):
    file = make_file(tmp_path)
    call("create_source", {"source_type": "text", "title": "t", "text": {"content": "a"}, "file": file}, "INVALID_ARGUMENT")
    call("create_source", {"source_type": "file", "title": "t", "file": file, "text": {"content": "a"}}, "INVALID_ARGUMENT")
    call("create_source", {"source_type": "file", "title": "t", "text": {"content": "a"}}, "INVALID_ARGUMENT")
    r = call("create_source", {"source_type": "text", "title": "t", "text": {"content": "hello"}})
    assert r["data"]["source"]["media_type"] == "text/plain" and r["data"]["source"]["original_filename"] is None


def test_system_generated_fields_are_rejected(call):
    call("create_source", {"source_type": "text", "title": "t", "text": {"content": "a"}, "id": "S-000001"}, "INVALID_ARGUMENT")


def test_file_source_hash_and_extraction(call, tmp_path):
    r = call("create_source", {"source_type": "file", "title": "Doc", "file": make_file(tmp_path)})
    src = r["data"]["source"]
    assert src["content_hash"].startswith("sha256:") and src["status"] == "ACTIVE"
    assert r["data"]["extraction"]["status"] == "SUCCEEDED" and r["data"]["extraction"]["derived_file"] == "extracted.md"
    assert r["warnings"] == []
    assert (tmp_path / "data" / "sources" / src["id"] / "extracted.md").exists()
    assert (tmp_path / "data" / "sources" / src["id"] / "original.md").exists()


def test_extraction_failure_does_not_fail_creation(call, tmp_path):
    pdf = tmp_path / "scan.pdf"
    pdf.write_bytes(b"%PDF-1.4 not really parsed")
    r = call("create_source", {"source_type": "file", "title": "Scan", "file": {"path": str(pdf), "original_filename": "scan.pdf", "media_type": "application/pdf"}})
    assert r["data"]["source"]["status"] == "ACTIVE"
    assert r["data"]["extraction"]["status"] == "UNSUPPORTED"
    assert r["warnings"][0]["code"] == "SOURCE_EXTRACTION_UNSUPPORTED"


def test_unsupported_media_type_rejected(call, tmp_path):
    call("create_source", {"source_type": "file", "title": "x", "file": make_file(tmp_path, media="application/x-unknown")}, "SOURCE_TYPE_UNSUPPORTED")


def test_web_source_requires_http_uri(call, tmp_path):
    block = make_file(tmp_path)
    call("create_source", {"source_type": "web", "title": "w", "web": block}, "INVALID_ARGUMENT")
    call("create_source", {"source_type": "web", "title": "w", "web": {**block, "source_uri": "ftp://x/a"}}, "INVALID_ARGUMENT")
    r = call("create_source", {"source_type": "web", "title": "w", "web": {**block, "source_uri": "https://example.com/a"}})
    assert r["data"]["source"]["source_uri"] == "https://example.com/a"


def test_input_path_inside_repository_rejected(call, ctx, tmp_path):
    create_source(call, tmp_path)  # creates the registry file used below
    call("create_source", {"source_type": "file", "title": "x", "file": {"path": str(ctx.repo.root / "system" / "id_registry.json"), "original_filename": "r.json", "media_type": "application/json"}}, "INVALID_ARGUMENT")
    call("create_source", {"source_type": "file", "title": "x", "file": {"path": str(ctx.repo.root / "missing.bin"), "original_filename": "r.bin", "media_type": "text/plain"}}, "SOURCE_FILE_NOT_FOUND")


def test_get_and_batch_keep_order_and_report_items_independently(call, tmp_path):
    s1 = create_source(call, tmp_path)
    s2 = create_source(call, tmp_path)
    r = call("get_source_batch", {"ids": [s2, "S-999999", s1]})
    assert [i["id"] for i in r["data"]["items"]] == [s2, "S-999999", s1]
    assert r["data"]["succeeded"] == 2 and r["data"]["failed"] == 1
    assert r["data"]["items"][1]["error"]["code"] == "RESOURCE_NOT_FOUND"
    call("get_source_batch", {"ids": [s1, s1]}, "INVALID_ARGUMENT")
    call("get_source_batch", {"ids": []}, "INVALID_ARGUMENT")


def test_source_deletable_blocked_then_allowed_with_warning(call, tmp_path):
    s = create_source(call, tmp_path)
    e = create_evidence(call, s)
    r = call("request_source_deletable", {"id": s}, "DEPENDENCY_CONFLICT")
    assert r["error"]["details"]["blocking_dependencies"] == [{"object_type": "EVIDENCE", "object_id": e, "status": "ACTIVE"}]
    assert call("get_source", {"id": s})["data"]["source"]["status"] == "ACTIVE"
    call("request_evidence_deletable", {"id": e})
    call("delete_evidence", {"id": e, "deletion_reason": None})
    r = call("request_source_deletable", {"id": s})
    assert r["data"]["status"] == "DELETABLE"
    assert r["warnings"][0]["code"] == "INVALID_DEPENDENCIES_REMAIN"
    d = call("delete_source", {"id": s, "deletion_reason": "cleanup"})
    assert d["data"]["status"] == "DELETED" and d["warnings"][0]["code"] == "INVALID_DEPENDENCIES_REMAIN"
    assert call("delete_source", {"id": s, "deletion_reason": None})["data"] == d["data"]  # idempotent
    assert call("get_source", {"id": s})["data"]["source"]["status"] == "DELETED"
    assert call("request_source_deletable", {"id": s})["data"]["status"] == "DELETED"
    assert (tmp_path / "data" / "system" / "deletion_records" / "sources" / f"{s}.json").exists()
    assert (tmp_path / "data" / "sources" / s / "original.md").exists()  # logical delete keeps the file


def test_active_source_cannot_be_deleted_directly(call, tmp_path):
    s = create_source(call, tmp_path)
    call("delete_source", {"id": s, "deletion_reason": None}, "INVALID_STATE")


def test_delete_source_rechecks_and_restores_active_on_new_dependency(call, tmp_path, ctx):
    s = create_source(call, tmp_path)
    call("request_source_deletable", {"id": s})
    # Simulate a dependency that became valid after the admission check (out-of-band state).
    ev = {"id": "E-000001", "source_ref": s, "evidence_type": "TEXT", "extraction_method": "EXTRACTED", "created_at": "2026-12-30T10:00:00+08:00",
          "status": "ACTIVE", "provenance": [{"content_type": "TEXT", "locator": {"scheme": "MD_SECTION", "value": {"heading_path": ["H"]}}, "content": "q"}],
          "content": "body", "deletion_check": None}
    with ctx.repo.write():
        v.save_evidence(ctx.repo, ev)
    r = call("delete_source", {"id": s, "deletion_reason": None}, "DEPENDENCY_CONFLICT")
    assert call("get_source", {"id": s})["data"]["source"]["status"] == "ACTIVE"
    assert r["error"]["details"]["blocking_dependencies"][0]["object_id"] == "E-000001"


def test_source_diagnostics_report_hash_mismatch_and_missing_file(call, tmp_path):
    s = create_source(call, tmp_path)
    assert call("get_source_diagnostics", {"id": s})["data"]["summary"]["valid"] is True
    (tmp_path / "data" / "sources" / s / "original.md").write_text("tampered")
    d = call("get_source_diagnostics", {"id": s})["data"]
    assert d["summary"]["valid"] is False and any(x["code"] == "SOURCE_HASH_MISMATCH" for x in d["diagnostics"])
    (tmp_path / "data" / "sources" / s / "original.md").unlink()
    assert any(x["code"] == "SOURCE_FILE_NOT_FOUND" for x in call("get_source_diagnostics", {"id": s})["data"]["diagnostics"])


# --- Evidence ------------------------------------------------------------------------
def test_evidence_validation_rules(call, tmp_path):
    s = create_source(call, tmp_path)
    loc = {"scheme": "MD_SECTION", "value": {"heading_path": ["H"]}}
    base = {"source_ref": s, "evidence_type": "TEXT", "extraction_method": "EXTRACTED", "provenance": [{"content_type": "TEXT", "locator": loc, "content": "q"}], "content": "body"}
    call("create_evidence", {**base, "provenance": []}, "INVALID_ARGUMENT")
    call("create_evidence", {**base, "provenance": [{"content_type": "TEXT", "locator": {"scheme": "PDF_PAGE", "value": {"page": 1}}, "content": "q"}]}, "EVIDENCE_SOURCE_MISMATCH")
    call("create_evidence", {**base, "provenance": [{"content_type": "TABLE", "locator": {"scheme": "TEXT_RANGE", "value": {"start": 0, "end": 2}}, "content": " "}]}, "EVIDENCE_INVALID")
    call("create_evidence", {**base, "content": "   "}, "EVIDENCE_INVALID")
    call("create_evidence", {**base, "source_ref": "S-999999"}, "RESOURCE_NOT_FOUND")
    r = call("create_evidence", {**base, "provenance": [{"content_type": "FIGURE", "locator": loc, "content": None}]})
    assert r["data"]["evidence"]["provenance"][0]["content"] is None  # FIGURE content optional
    s2 = create_source(call, tmp_path)
    call("request_source_deletable", {"id": s2})
    call("create_evidence", {**base, "source_ref": s2}, "SOURCE_NOT_ACTIVE")


def test_evidence_immutable_and_deletable_rules(call, tmp_path):
    s = create_source(call, tmp_path)
    e = create_evidence(call, s)
    assert not {"update_evidence", "delete_evidence_batch"} & set(tools.tool_names()) - {"delete_evidence"}
    call("delete_evidence", {"id": e, "deletion_reason": None}, "INVALID_STATE")
    assert call("request_evidence_deletable", {"id": e})["data"]["status"] == "DELETABLE"
    d = call("delete_evidence", {"id": e, "deletion_reason": None})
    assert d["data"]["status"] == "DELETED" and d["warnings"] == []
    assert call("get_evidence", {"id": e})["data"]["evidence"]["status"] == "DELETED"
    assert call("delete_evidence", {"id": e, "deletion_reason": None})["data"] == d["data"]
    assert (tmp_path / "data" / "evidence" / f"{e}.md").exists()


def test_evidence_deletable_blocked_by_valid_knowledge(call, tmp_path):
    s = create_source(call, tmp_path)
    e = create_evidence(call, s)
    _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal([e]))
    r = call("request_evidence_deletable", {"id": e}, "DEPENDENCY_CONFLICT")
    assert r["error"]["details"]["blocking_dependencies"][0] == {"object_type": "KNOWLEDGE", "object_id": k, "status": "ACTIVE"}


def test_evidence_delete_rechecks_and_restores_active(call, tmp_path, ctx):
    s = create_source(call, tmp_path)
    e = create_evidence(call, s)
    call("request_evidence_deletable", {"id": e})  # no Knowledge yet -> DELETABLE
    _, k = commit_knowledge(call, operation="CREATE", target_knowledge_id=None, proposed_knowledge=proposal([e]))  # commit requires E ACTIVE
    assert k  # commit succeeded because the re-check below runs against persisted state
    call("delete_evidence", {"id": e, "deletion_reason": None}, "DEPENDENCY_CONFLICT")
    assert call("get_evidence", {"id": e})["data"]["evidence"]["status"] == "ACTIVE"


def test_evidence_diagnostics(call, tmp_path):
    s = create_source(call, tmp_path)
    e = create_evidence(call, s)
    d = call("get_evidence_diagnostics", {"id": e})["data"]
    assert d["summary"]["valid"] is True and d["status"] == "ACTIVE"
    call("get_evidence_diagnostics", {"id": "E-999999"}, "RESOURCE_NOT_FOUND")
    call("request_evidence_deletable", {"id": e})
    call("delete_evidence", {"id": e, "deletion_reason": None})
    d = call("get_evidence_diagnostics", {"id": e})["data"]
    assert d["status"] == "DELETED" and d["summary"]["valid"] is True
