"""JSON Schema Draft 2020-12 contracts for every Tool and domain object.

This module is the single source of truth; `scripts/export_schemas.py` writes the same
schemas to `domain/schemas/` as formal deliverable assets and a test keeps both in sync.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from jsonschema import FormatChecker

from runtime import config, error_codes as ec

# --- builders ---------------------------------------------------------------------
def obj(props: dict[str, Any], *, required: list[str] | None = None, **kw: Any) -> dict[str, Any]:
    return {
        "type": "object", "properties": props,
        "required": sorted(props) if required is None else sorted(required),
        "additionalProperties": False, **kw,
    }


def s(**kw: Any) -> dict[str, Any]:
    return {"type": "string", **kw}


def n(**kw: Any) -> dict[str, Any]:
    return {"type": "integer", **kw}


def en(*values: str) -> dict[str, Any]:
    return {"type": "string", "enum": list(values)}


def arr(items: dict[str, Any], **kw: Any) -> dict[str, Any]:
    return {"type": "array", "items": items, **kw}


def nullable(x: dict[str, Any]) -> dict[str, Any]:
    return {"anyOf": [x, {"type": "null"}]}


def const(v: Any) -> dict[str, Any]:
    return {"const": v}


POS = n(minimum=1)
NON_NEG = n(minimum=0)
ISO = s(format="date-time")
HASH = s(pattern="^sha256:[0-9a-f]{64}$")
ANY_ID = s(pattern="^[SEKCW]-[0-9]{6,}$")


def idp(prefix: str) -> dict[str, Any]:
    return s(pattern=f"^{prefix}-[0-9]{{6,}}$")


def text(**kw: Any) -> dict[str, Any]:
    return s(minLength=1, **kw)


# --- common -----------------------------------------------------------------------
WARNING = obj({"code": s(pattern="^[A-Z][A-Z0-9_]*$"), "message": s(minLength=1), "details": {"type": "object"}}, required=["code", "message"])
ERROR = obj({"code": s(minLength=1), "message": s(minLength=1), "details": {"type": "object"}})
SUCCESS_ENVELOPE = obj({"success": const(True), "data": {"type": "object"}, "warnings": arr(WARNING)})
FAILURE_ENVELOPE = obj({"success": const(False), "error": ERROR})

DIAGNOSTIC = obj({
    "severity": en("ERROR", "WARNING", "INFO"), "code": s(minLength=1),
    "message": s(minLength=1), "details": {"type": "object"},
})
SUMMARY = obj({"errors": NON_NEG, "warnings": NON_NEG, "valid": {"type": "boolean"}})
DIAGNOSTICS_OUT = obj({"id": ANY_ID, "status": en("ACTIVE", "DELETABLE", "DELETED"), "diagnostics": arr(DIAGNOSTIC), "summary": SUMMARY})

DEP = obj({"object_type": en("SOURCE", "EVIDENCE", "KNOWLEDGE"), "object_id": ANY_ID, "status": s(minLength=1)})
DELETION_CHECK = obj({
    "checked_at": ISO, "eligible": {"type": "boolean"},
    "blocking_dependencies": arr(DEP), "invalid_dependencies": arr(DEP),
})

BATCH_DATA = obj({
    "items": arr(obj({
        "id": ANY_ID, "success": {"type": "boolean"},
        "item": {"type": "object"}, "error": ERROR,
    }, required=["id", "success"])),
    "total": NON_NEG, "succeeded": NON_NEG, "failed": NON_NEG,
})


def ok(data: dict[str, Any]) -> dict[str, Any]:
    return obj({"success": const(True), "data": data, "warnings": arr(WARNING)})


def paged(item_schema: dict[str, Any]) -> dict[str, Any]:
    return obj({
        "items": arr(item_schema), "total": NON_NEG, "limit": POS,
        "offset": NON_NEG, "has_more": {"type": "boolean"},
    })


def batch_input(prefix: str) -> dict[str, Any]:
    return obj({"ids": arr(idp(prefix), minItems=1, maxItems=config.MAX_BATCH_SIZE, uniqueItems=True)})


# --- domain objects ----------------------------------------------------------------
EXTRACTION = obj({
    "status": en("NOT_STARTED", "SUCCEEDED", "FAILED", "UNSUPPORTED"),
    "extracted_at": nullable(ISO), "derived_file": nullable(en("extracted.md")),
    "failure_code": nullable(s()),
})
SOURCE = obj({
    "id": idp("S"), "title": s(), "source_type": en("file", "web", "text"),
    "original_filename": nullable(s()), "media_type": s(), "source_uri": nullable(s()),
    "content_hash": HASH, "created_at": ISO, "status": en("ACTIVE", "DELETABLE", "DELETED"),
    "author": nullable(s()), "published_at": nullable(ISO), "description": nullable(s()),
    "deletion_check": nullable(DELETION_CHECK), "extraction": EXTRACTION,
})

LOCATOR_VALUE_SCHEMES: dict[str, dict[str, Any]] = {
    "PDF_PAGE": obj({"page": POS}),
    "DOCX_SECTION": obj({"heading_path": arr(text(), minItems=1)}),
    "PPTX_SLIDE": obj({"slide": POS}),
    "XLSX_RANGE": obj({"sheet": text(), "range": s(pattern="^[A-Z]{1,3}[1-9][0-9]*(:[A-Z]{1,3}[1-9][0-9]*)?$")}),
    "HTML_ELEMENT": obj({"selector": text()}),
    "MD_SECTION": obj({"heading_path": arr(text(), minItems=1)}),
    "TEXT_RANGE": obj({"start": NON_NEG, "end": NON_NEG}),
}
LOCATOR = obj({
    "scheme": en(*LOCATOR_VALUE_SCHEMES),
    "value": {"type": "object"},
}, oneOf=[
    {"properties": {"scheme": const(scheme), "value": value}}
    for scheme, value in LOCATOR_VALUE_SCHEMES.items()
])
PROVENANCE = obj({
    "content_type": en("TEXT", "TABLE", "FIGURE"), "locator": LOCATOR,
    "content": nullable(s(minLength=1)),
})
EVIDENCE = obj({
    "id": idp("E"), "source_ref": idp("S"),
    "evidence_type": en("TEXT", "TABLE", "FIGURE", "MIXED"),
    "extraction_method": en("EXTRACTED", "SYNTHESIZED"),
    "created_at": ISO, "status": en("ACTIVE", "DELETABLE", "DELETED"),
    "provenance": arr(PROVENANCE, minItems=1), "content": text(),
})

KNOWLEDGE_TYPES = ("FACT", "SYNTHESIS", "METHOD", "RULE")
KNOWLEDGE = obj({
    "id": idp("K"), "type": en(*KNOWLEDGE_TYPES), "title": text(),
    "created_at": ISO, "updated_at": ISO, "tags": arr(s()), "evidence_refs": arr(idp("E")),
    "content": text(),
})
VALIDITY = obj({
    "valid": {"type": "boolean"}, "errors": arr(ERROR), "warnings": arr(WARNING),
    "dependencies": arr(DEP),
})

CANDIDATE_STATUSES = ("DRAFT", "PENDING_REVIEW", "APPROVED", "REJECTED", "COMMITTED", "COMMIT_FAILED")
COMMIT_PHASES = ("PREPARING", "WRITING", "VERIFYING", "SUCCEEDED", "FAILED")
PROPOSAL = obj({
    "type": en(*KNOWLEDGE_TYPES), "title": text(), "tags": arr(s()),
    "evidence_refs": arr(idp("E")), "content": text(),
})
COMMIT_RESULT = obj({
    "operation": en("CREATE", "UPDATE", "DELETE"), "knowledge_id": idp("K"),
    "committed_at": ISO, "content_hash": nullable(HASH),
})
COMMIT_RECORD = obj({
    "attempt": POS, "started_at": ISO, "completed_at": nullable(ISO),
    "phase": en(*COMMIT_PHASES), "target_knowledge_id": nullable(idp("K")),
    "expected_target_hash": nullable(HASH), "result": nullable(COMMIT_RESULT),
    "failure": nullable(ERROR), "original_created_at": nullable(ISO),
})
REVIEW_RECORD = obj({"decision": en("APPROVE", "REJECT"), "comment": nullable(s()), "reviewed_at": ISO})
CANDIDATE = obj({
    "id": idp("C"), "operation": en("CREATE", "UPDATE", "DELETE"),
    "target_knowledge_id": nullable(idp("K")), "status": en(*CANDIDATE_STATUSES),
    "workflow_id": nullable(idp("W")), "created_at": ISO, "updated_at": ISO,
    "proposed_knowledge": nullable(PROPOSAL), "result": nullable(COMMIT_RESULT),
    "commit": nullable(COMMIT_RECORD), "review": nullable(REVIEW_RECORD),
    "target_version_hash": nullable(HASH),
})

WORKFLOW_STATUSES = ("PENDING", "RUNNING", "WAITING", "COMPLETED", "FAILED", "ABORTED")
WORKFLOW_RESULT = obj({"summary": text(), "candidate_ids": arr(idp("C"))})
WORKFLOW_FAILURE = obj({"code": s(minLength=1), "message": s(minLength=1), "details": {"type": "object"}})
WORKFLOW_TYPE_SCHEMA_PATH = ("domain", "schemas", "workflow-types.json")

DELETION_RECORD = obj({
    "record_id": s(pattern="^DR-[SEK]-[0-9]{6,}$"),
    "object_type": en("SOURCE", "EVIDENCE", "KNOWLEDGE"), "object_id": ANY_ID,
    "deleted_at": ISO, "deletion_reason": nullable(s()),
    "candidate_id": nullable(idp("C")), "content_hash": HASH,
    "metadata_snapshot": {"type": "object"},
})

DELETED_OUT = obj({
    "id": ANY_ID, "status": const("DELETED"), "deleted_at": ISO,
    "deletion_record_id": s(pattern="^DR-[SEK]-[0-9]{6,}$"),
})

# --- tool input schemas --------------------------------------------------------------
def _only(block: str, others: tuple[str, ...]) -> dict[str, Any]:
    return {"required": [block], "not": {"anyOf": [{"required": [o]} for o in others]}}


FILE_IN = obj({"path": text(), "original_filename": text(), "media_type": text()})
WEB_IN = obj({"path": text(), "original_filename": text(), "media_type": text(), "source_uri": s(format="http-uri")})

INPUTS: dict[str, dict[str, Any]] = {
    # Source
    "create_source": obj({
        "source_type": en("file", "web", "text"), "title": text(),
        "file": FILE_IN, "web": WEB_IN, "text": obj({"content": text()}),
        "author": nullable(s()), "published_at": nullable(ISO), "description": nullable(s()),
    }, required=["source_type", "title"], oneOf=[
        _only("file", ("web", "text")), _only("web", ("file", "text")), _only("text", ("file", "web")),
    ]),
    "get_source": obj({"id": idp("S")}),
    "get_source_batch": batch_input("S"),
    "request_source_deletable": obj({"id": idp("S")}),
    "delete_source": obj({"id": idp("S"), "deletion_reason": nullable(s())}),
    "get_source_diagnostics": obj({"id": idp("S")}),
    # Evidence
    "create_evidence": obj({
        "source_ref": idp("S"), "evidence_type": en("TEXT", "TABLE", "FIGURE", "MIXED"),
        "extraction_method": en("EXTRACTED", "SYNTHESIZED"),
        "provenance": arr(PROVENANCE, minItems=1), "content": text(),
    }),
    "get_evidence": obj({"id": idp("E")}),
    "get_evidence_batch": batch_input("E"),
    "request_evidence_deletable": obj({"id": idp("E")}),
    "delete_evidence": obj({"id": idp("E"), "deletion_reason": nullable(s())}),
    "get_evidence_diagnostics": obj({"id": idp("E")}),
    # Knowledge
    "get_knowledge": obj({"id": idp("K")}),
    "get_knowledge_batch": batch_input("K"),
    "search_knowledge": obj({
        "keywords": arr(text(), minItems=1, maxItems=config.MAX_LIST_LIMIT),
        "types": arr(en(*KNOWLEDGE_TYPES), minItems=1, maxItems=4, uniqueItems=True),
        "tags": arr(text(), minItems=1, maxItems=config.MAX_LIST_LIMIT, uniqueItems=True),
        "tag_match": en("ANY", "ALL"), "limit": n(default=10, minimum=1, maximum=config.MAX_SEARCH_LIMIT),
        "offset": n(default=0, minimum=0),
    }, required=["keywords"]),
    "get_knowledge_diagnostics": obj({"id": idp("K")}),
    # Candidate
    "create_candidate": obj({
        "operation": en("CREATE", "UPDATE", "DELETE"),
        "target_knowledge_id": nullable(idp("K")), "workflow_id": nullable(idp("W")),
        "proposed_knowledge": nullable(PROPOSAL),
    }, required=["operation"], oneOf=[
        {"required": ["proposed_knowledge"], "properties": {"operation": const("CREATE"), "target_knowledge_id": const(None), "proposed_knowledge": PROPOSAL}},
        {"required": ["proposed_knowledge", "target_knowledge_id"], "properties": {"operation": const("UPDATE"), "target_knowledge_id": idp("K"), "proposed_knowledge": PROPOSAL}},
        {"required": ["target_knowledge_id"], "properties": {"operation": const("DELETE"), "target_knowledge_id": idp("K"), "proposed_knowledge": const(None)}},
    ]),
    "update_candidate": obj({"id": idp("C"), "proposed_knowledge": PROPOSAL}),
    "get_candidate": obj({"id": idp("C")}),
    "get_candidate_batch": batch_input("C"),
    "list_candidates": obj({
        "status": arr(en(*CANDIDATE_STATUSES), minItems=1, maxItems=6, uniqueItems=True),
        "operation": arr(en("CREATE", "UPDATE", "DELETE"), minItems=1, maxItems=3, uniqueItems=True),
        "workflow_id": nullable(idp("W")), "target_knowledge_id": nullable(idp("K")),
        "limit": n(default=20, minimum=1, maximum=config.MAX_LIST_LIMIT),
        "offset": n(default=0, minimum=0),
    }, required=[]),
    "submit_candidate_for_review": obj({"id": idp("C")}),
    "review_candidate": obj({"id": idp("C"), "decision": en("APPROVE", "REJECT"), "comment": nullable(s())}),
    "commit_candidate": obj({"id": idp("C")}),
    # Workflow
    "create_workflow": obj({
        "type": text(), "title": text(), "description": nullable(s()), "input": {"type": "object"},
    }),
    "start_workflow": obj({"id": idp("W")}),
    "wait_workflow": obj({"id": idp("W")}),
    "resume_workflow": obj({"id": idp("W")}),
    "complete_workflow": obj({"id": idp("W"), "result": WORKFLOW_RESULT}),
    "fail_workflow": obj({"id": idp("W"), "failure": WORKFLOW_FAILURE}),
    "abort_workflow": obj({"id": idp("W")}),
    "get_workflow": obj({"id": idp("W")}),
    "get_workflow_batch": batch_input("W"),
}

# --- tool output `data` schemas --------------------------------------------------------
MATCH = obj({"best_match_field_rank": {"enum": [1, 2, 3]}, "matched_keyword_count": NON_NEG})
STATE_ONLY = obj({"id": ANY_ID, "status": en(*WORKFLOW_STATUSES)})

WORKFLOW = obj({
    "id": idp("W"), "type": text(), "title": text(), "description": nullable(s()),
    "input": {"type": "object"}, "status": en(*WORKFLOW_STATUSES),
    "result": nullable(WORKFLOW_RESULT), "failure": nullable(WORKFLOW_FAILURE),
    "created_at": ISO, "updated_at": ISO, "started_at": nullable(ISO), "completed_at": nullable(ISO),
})
OUTPUTS: dict[str, dict[str, Any]] = {
    "create_source": obj({"source": SOURCE, "extraction": EXTRACTION}),
    "get_source": obj({"source": SOURCE}),
    "get_source_batch": BATCH_DATA,
    "request_source_deletable": obj({"id": idp("S"), "status": en("ACTIVE", "DELETABLE", "DELETED"), "deletion_check": DELETION_CHECK}),
    "delete_source": DELETED_OUT,
    "get_source_diagnostics": DIAGNOSTICS_OUT,
    "create_evidence": obj({"evidence": EVIDENCE}),
    "get_evidence": obj({"evidence": EVIDENCE}),
    "get_evidence_batch": BATCH_DATA,
    "request_evidence_deletable": obj({"id": idp("E"), "status": en("ACTIVE", "DELETABLE", "DELETED"), "deletion_check": DELETION_CHECK}),
    "delete_evidence": DELETED_OUT,
    "get_evidence_diagnostics": DIAGNOSTICS_OUT,
    "get_knowledge": obj({"knowledge": KNOWLEDGE, "validity": VALIDITY}),
    "get_knowledge_batch": BATCH_DATA,
    "search_knowledge": obj({
        "items": arr(obj({"knowledge": KNOWLEDGE, "validity": VALIDITY, "match": MATCH})),
        "total": NON_NEG, "limit": POS, "offset": NON_NEG, "has_more": {"type": "boolean"},
    }),
    "get_knowledge_diagnostics": obj({"id": idp("K"), "validity": VALIDITY, "diagnostics": arr(DIAGNOSTIC), "summary": SUMMARY}),
    "create_candidate": obj({"candidate": CANDIDATE}),
    "update_candidate": obj({"candidate": CANDIDATE}),
    "get_candidate": obj({"candidate": CANDIDATE}),
    "get_candidate_batch": BATCH_DATA,
    "list_candidates": paged(CANDIDATE),
    "submit_candidate_for_review": obj({"candidate": CANDIDATE}),
    "review_candidate": obj({"candidate": CANDIDATE}),
    "commit_candidate": obj({"candidate": CANDIDATE, "result": COMMIT_RESULT}),
    "create_workflow": obj({"workflow": WORKFLOW}),
    "start_workflow": obj({"workflow": WORKFLOW}),
    "wait_workflow": obj({"workflow": WORKFLOW}),
    "resume_workflow": obj({"workflow": WORKFLOW}),
    "complete_workflow": obj({"workflow": WORKFLOW}),
    "fail_workflow": obj({"workflow": WORKFLOW}),
    "abort_workflow": obj({"workflow": WORKFLOW}),
    "get_workflow": obj({"workflow": WORKFLOW}),
    "get_workflow_batch": BATCH_DATA,
}

TOOL_NAMES: tuple[str, ...] = tuple(INPUTS)
assert set(INPUTS) == set(OUTPUTS) and len(TOOL_NAMES) == 33

# --- format checks ------------------------------------------------------------------
def _is_iso(value: str) -> bool:
    try:
        return datetime.fromisoformat(value).tzinfo is not None
    except (ValueError, TypeError):
        return False


def _is_http_uri(value: str) -> bool:
    from urllib.parse import urlsplit
    try:
        parts = urlsplit(value)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc) and " " not in value


def checker() -> FormatChecker:
    fc = FormatChecker()
    fc.checkers["date-time"] = (_is_iso, ())
    fc.checkers["http-uri"] = (_is_http_uri, ())
    return fc


# --- export ------------------------------------------------------------------------------
def exported_documents() -> dict[str, Any]:
    """Formal schema files for `domain/schemas/` (relative path -> document)."""
    docs: dict[str, Any] = {}
    for name in TOOL_NAMES:
        docs[f"tools/{name}.input.schema.json"] = _doc(INPUTS[name], f"{name} input")
        docs[f"tools/{name}.output.schema.json"] = _doc(ok(OUTPUTS[name]), f"{name} success output")
    common = {
        "envelope/success": SUCCESS_ENVELOPE, "envelope/failure": FAILURE_ENVELOPE,
        "warning": WARNING, "error": ERROR, "batch": BATCH_DATA, "diagnostic": DIAGNOSTIC,
        "summary": SUMMARY, "deletion_check": DELETION_CHECK, "dependency": DEP,
        "objects/source": SOURCE, "objects/evidence": EVIDENCE, "objects/knowledge": KNOWLEDGE,
        "objects/validity": VALIDITY, "objects/candidate": CANDIDATE, "objects/workflow": WORKFLOW,
        "objects/deletion_record": DELETION_RECORD, "objects/locator": LOCATOR,
        "objects/knowledge_proposal": PROPOSAL, "objects/commit_record": COMMIT_RECORD,
    }
    for key, schema in common.items():
        docs[f"{key}.schema.json"] = _doc(schema, key.replace("/", ": "))
    return docs


def _doc(schema: dict[str, Any], title: str) -> dict[str, Any]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"urn:noema:schema:{title}", "title": title,
        **schema,
    }


ALL_ERROR_CODES: tuple[str, ...] = tuple(sorted(ec.FAILURE_CODES | ec.WARNING_CODES))
