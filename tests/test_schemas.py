"""Schema Tests (§28.1): every Tool Input/Output Schema loads, has positive and negative cases."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from runtime import error_codes as ec, schemas
from runtime.validation import schema_errors
from scripts.export_schemas import export

ROOT = Path(__file__).resolve().parents[1]


def test_exported_schema_files_match_source(tmp_path: Path):
    for path in export():
        assert path.exists()
    on_disk = sorted(p.relative_to(ROOT / "domain" / "schemas").as_posix() for p in (ROOT / "domain" / "schemas").rglob("*") if p.is_file() and p.name not in ("workflow-types.json", "manifest.json"))
    assert on_disk == sorted(schemas.exported_documents())


def test_every_tool_schema_is_a_valid_draft_2020_12_document():
    for name in schemas.TOOL_NAMES:
        for doc in (schemas.INPUTS[name], schemas.ok(schemas.OUTPUTS[name])):
            Draft202012Validator.check_schema(doc)


def test_33_tools_with_named_contract():
    assert len(schemas.TOOL_NAMES) == 33
    assert schemas.TOOL_NAMES.count("search_knowledge") == 1
    assert "create_knowledge" not in schemas.TOOL_NAMES  # Knowledge writes only via Candidate


@pytest.mark.parametrize("name", schemas.TOOL_NAMES)
def test_rejects_unknown_and_missing_fields(name):
    base = _minimal_input(name)
    assert schema_errors(base, schemas.INPUTS[name]) == []
    assert schema_errors({**base, "unexpected_field": 1}, schemas.INPUTS[name]), name
    if schemas.INPUTS[name].get("required"):
        missing = {k: v for k, v in base.items() if k not in schemas.INPUTS[name]["required"]}
        assert schema_errors(missing, schemas.INPUTS[name]), name


def _minimal_input(name: str) -> dict:
    proposal = {"type": "FACT", "title": "t", "tags": [], "evidence_refs": [], "content": "c"}
    return {
        "create_source": {"source_type": "text", "title": "t", "text": {"content": "hello"}},
        "get_source": {"id": "S-000001"}, "get_source_batch": {"ids": ["S-000001"]},
        "request_source_deletable": {"id": "S-000001"}, "delete_source": {"id": "S-000001", "deletion_reason": None},
        "get_source_diagnostics": {"id": "S-000001"},
        "create_evidence": {"source_ref": "S-000001", "evidence_type": "TEXT", "extraction_method": "EXTRACTED",
                             "provenance": [{"content_type": "TEXT", "locator": {"scheme": "TEXT_RANGE", "value": {"start": 0, "end": 3}}, "content": "abc"}], "content": "body"},
        "get_evidence": {"id": "E-000001"}, "get_evidence_batch": {"ids": ["E-000001"]},
        "request_evidence_deletable": {"id": "E-000001"}, "delete_evidence": {"id": "E-000001", "deletion_reason": None},
        "get_evidence_diagnostics": {"id": "E-000001"},
        "get_knowledge": {"id": "K-000001"}, "get_knowledge_batch": {"ids": ["K-000001"]},
        "search_knowledge": {"keywords": ["a"]}, "get_knowledge_diagnostics": {"id": "K-000001"},
        "create_candidate": {"operation": "CREATE", "target_knowledge_id": None, "proposed_knowledge": proposal},
        "update_candidate": {"id": "C-000001", "proposed_knowledge": proposal},
        "get_candidate": {"id": "C-000001"}, "get_candidate_batch": {"ids": ["C-000001"]}, "list_candidates": {},
        "submit_candidate_for_review": {"id": "C-000001"},
        "review_candidate": {"id": "C-000001", "decision": "APPROVE", "comment": None},
        "commit_candidate": {"id": "C-000001"},
        "create_workflow": {"type": "KNOWLEDGE_RETRIEVAL", "title": "t", "description": None, "input": {}},
        "start_workflow": {"id": "W-000001"}, "wait_workflow": {"id": "W-000001"}, "resume_workflow": {"id": "W-000001"},
        "complete_workflow": {"id": "W-000001", "result": {"summary": "s", "candidate_ids": []}},
        "fail_workflow": {"id": "W-000001", "failure": {"code": "X", "message": "m", "details": {}}},
        "abort_workflow": {"id": "W-000001"}, "get_workflow": {"id": "W-000001"}, "get_workflow_batch": {"ids": ["W-000001"]},
    }[name]


def test_id_prefixes_enforced_per_tool():
    assert schema_errors({"id": "E-000001"}, schemas.INPUTS["get_source"])
    assert schema_errors({"id": "S-1"}, schemas.INPUTS["get_source"])
    assert schema_errors({"id": "S-000001"}, schemas.INPUTS["get_source_batch"])


def test_batch_limits():
    ids = [f"S-{i:06d}" for i in range(1, 51)]
    assert schema_errors({"ids": ids}, schemas.INPUTS["get_source_batch"]) == []
    assert schema_errors({"ids": ids + ["S-000051"]}, schemas.INPUTS["get_source_batch"])
    assert schema_errors({"ids": []}, schemas.INPUTS["get_source_batch"])
    assert schema_errors({"ids": ["S-000001", "S-000001"]}, schemas.INPUTS["get_source_batch"])


def test_pagination_limit_bounded_by_single_constant():
    from runtime import config
    assert schemas.INPUTS["list_candidates"]["properties"]["limit"]["maximum"] == config.MAX_LIST_LIMIT
    assert schemas.INPUTS["search_knowledge"]["properties"]["limit"]["maximum"] == config.MAX_LIST_LIMIT
    assert config.MAX_BATCH_SIZE == 50
    assert schema_errors({"limit": config.MAX_LIST_LIMIT + 1}, schemas.INPUTS["list_candidates"])


def test_envelope_warning_batch_pagination_schemas():
    assert schema_errors({"success": True, "data": {}, "warnings": []}, schemas.SUCCESS_ENVELOPE) == []
    assert schema_errors({"success": True, "data": {}}, schemas.SUCCESS_ENVELOPE)  # warnings mandatory
    assert schema_errors({"success": False, "error": {"code": "X", "message": "m", "details": {}}}, schemas.FAILURE_ENVELOPE) == []
    assert schema_errors({"success": False, "data": {}}, schemas.FAILURE_ENVELOPE)
    w = {"code": "INDEX_UPDATE_FAILED", "message": "x"}
    assert schema_errors(w, schemas.WARNING) == []
    assert schema_errors({**w, "details": {"k": 1}}, schemas.WARNING) == []
    assert schema_errors({"code": "lower", "message": "x"}, schemas.WARNING)
    batch = {"items": [{"id": "K-000001", "success": True, "item": {}}, {"id": "K-000002", "success": False, "error": {"code": "RESOURCE_NOT_FOUND", "message": "m", "details": {}}}], "total": 2, "succeeded": 1, "failed": 1}
    assert schema_errors(batch, schemas.BATCH_DATA) == []
    assert schema_errors({"items": [], "total": 0, "limit": 1, "offset": 0, "has_more": False}, schemas.paged(schemas.CANDIDATE)) == []


def test_error_codes_match_spec_registry():
    assert ec.FAILURE_CODES == {
        "INVALID_ARGUMENT", "RESOURCE_NOT_FOUND", "RESOURCE_CONFLICT", "INVALID_STATE", "DEPENDENCY_CONFLICT",
        "VALIDATION_FAILED", "STORAGE_ERROR", "INTERNAL_ERROR", "CONCURRENCY_CONFLICT", "OPERATION_TIMEOUT", "VERSION_CONFLICT",
        "SOURCE_NOT_ACTIVE", "SOURCE_FILE_NOT_FOUND", "SOURCE_HASH_MISMATCH", "SOURCE_TYPE_UNSUPPORTED",
        "EVIDENCE_INVALID", "EVIDENCE_SOURCE_MISMATCH", "EVIDENCE_NOT_VALID", "KNOWLEDGE_INVALID", "INDEX_UNAVAILABLE",
        "CANDIDATE_NOT_DRAFT", "CANDIDATE_NOT_PENDING_REVIEW", "CANDIDATE_NOT_APPROVED", "TARGET_VERSION_CONFLICT",
        "COMMIT_FAILED", "RECOVERY_REQUIRED", "CANDIDATE_ALREADY_COMMITTED", "WORKFLOW_TERMINAL_STATE", "WORKFLOW_TYPE_UNSUPPORTED",
        "ID_REGISTRY_CORRUPTED", "REPOSITORY_INCONSISTENT", "DELETION_RECORD_CONFLICT"}
    assert ec.WARNING_CODES == {"SOURCE_EXTRACTION_FAILED", "SOURCE_EXTRACTION_UNSUPPORTED", "INVALID_DEPENDENCIES_REMAIN",
                                "INDEX_UPDATE_FAILED", "DERIVED_CONTENT_UNAVAILABLE", "PARTIAL_DIAGNOSTIC_FINDINGS"}
    assert "INDEX_UPDATE_FAILED" in ec.WARNING_CODES and "INDEX_UPDATE_FAILED" not in ec.FAILURE_CODES


def test_locator_schemes_and_values():
    good = [{"scheme": "PDF_PAGE", "value": {"page": 1}}, {"scheme": "DOCX_SECTION", "value": {"heading_path": ["A"]}},
            {"scheme": "PPTX_SLIDE", "value": {"slide": 1}}, {"scheme": "XLSX_RANGE", "value": {"sheet": "S", "range": "A1:B2"}},
            {"scheme": "HTML_ELEMENT", "value": {"selector": "#a"}}, {"scheme": "MD_SECTION", "value": {"heading_path": ["A", "B"]}},
            {"scheme": "TEXT_RANGE", "value": {"start": 0, "end": 3}}]
    bad = [{"scheme": "PDF_PAGE", "value": {"page": 0}}, {"scheme": "MD_SECTION", "value": {"heading_path": []}},
           {"scheme": "TEXT_RANGE", "value": {"start": 0}}, {"scheme": "PAGE", "value": {"page": 1}},
           {"scheme": "XLSX_RANGE", "value": {"sheet": "S", "range": "A1", "extra": 1}}]
    for loc in good:
        assert schema_errors(loc, schemas.LOCATOR) == [], loc
    for loc in bad:
        assert schema_errors(loc, schemas.LOCATOR), loc


def test_output_objects_are_closed():
    for obj in (schemas.SOURCE, schemas.EVIDENCE, schemas.KNOWLEDGE, schemas.CANDIDATE, schemas.WORKFLOW, schemas.DELETION_RECORD):
        assert obj["additionalProperties"] is False
    assert "status" not in schemas.KNOWLEDGE["properties"] and "version" not in schemas.KNOWLEDGE["properties"]
    assert "title" not in schemas.EVIDENCE["properties"] and "updated_at" not in schemas.EVIDENCE["properties"]
    assert schemas.KNOWLEDGE["properties"].keys() == {"id", "type", "title", "created_at", "updated_at", "tags", "evidence_refs", "content"}


def test_manifest_schema_lists_33_tools():
    manifest = json.loads((ROOT / "domain" / "schemas" / "manifest.json").read_text())
    assert sorted(manifest["tools"]) == sorted(schemas.TOOL_NAMES)
