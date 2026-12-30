"""Schema and domain-object validation (deterministic; never semantic)."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from jsonschema import Draft202012Validator

from runtime import error_codes as ec
from runtime import schemas
from runtime.errors import ToolError


def check(condition: bool, code: str, message: str, **details: Any) -> None:
    if not condition:
        raise ToolError(code, message, details)


@lru_cache(maxsize=512)
def _validator(schema_json: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads(schema_json), format_checker=schemas.checker())


def validator_for(schema: dict[str, Any]) -> Draft202012Validator:
    return _validator(json.dumps(schema, sort_keys=True))


def schema_errors(instance: Any, schema: dict[str, Any]) -> list[dict[str, str]]:
    return [{"path": "/" + "/".join(str(p) for p in err.absolute_path), "message": err.message}
            for err in sorted(validator_for(schema).iter_errors(instance), key=lambda e: list(e.absolute_path))]


def validate(instance: Any, schema: dict[str, Any], code: str = ec.INVALID_ARGUMENT) -> None:
    errs = schema_errors(instance, schema)
    if errs:
        raise ToolError(code, "Input failed schema validation.", {"errors": errs})


# --- domain rules ---------------------------------------------------------------------
# Locator schemes allowed per source media type. `text` sources allow MD_SECTION / TEXT_RANGE.
SCHEMES_BY_MEDIA_TYPE: dict[str, frozenset[str]] = {
    "text/plain": frozenset({"TEXT_RANGE"}),
    "text/markdown": frozenset({"MD_SECTION", "TEXT_RANGE"}),
    "text/csv": frozenset({"TEXT_RANGE"}),
    "application/json": frozenset({"TEXT_RANGE"}),
    "text/html": frozenset({"HTML_ELEMENT", "TEXT_RANGE"}),
    "application/pdf": frozenset({"PDF_PAGE"}),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": frozenset({"DOCX_SECTION"}),
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": frozenset({"PPTX_SLIDE"}),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": frozenset({"XLSX_RANGE"}),
}
TEXT_SOURCE_SCHEMES = frozenset({"MD_SECTION", "TEXT_RANGE"})


def allowed_locator_schemes(source: dict[str, Any]) -> frozenset[str]:
    if source["source_type"] == "text":
        return TEXT_SOURCE_SCHEMES
    return SCHEMES_BY_MEDIA_TYPE.get(source["media_type"], frozenset())


def validate_proposal(proposal: dict[str, Any]) -> None:
    """Structural validation of a Knowledge Proposal (CREATE / UPDATE)."""
    validate(proposal, schemas.PROPOSAL, ec.VALIDATION_FAILED)
    if not proposal["title"].strip():
        raise ToolError(ec.VALIDATION_FAILED, "Knowledge title must not be blank.", {})
    if not proposal["content"].strip():
        raise ToolError(ec.VALIDATION_FAILED, "Knowledge body must not be blank.", {})
    lowered = [t.lower() for t in proposal["tags"]]
    dups = sorted({t for t in lowered if lowered.count(t) > 1})
    if dups:
        raise ToolError(ec.VALIDATION_FAILED, "Duplicate tags are not allowed.", {"duplicates": dups})
    refs = proposal["evidence_refs"]
    if len(set(refs)) != len(refs):
        raise ToolError(ec.VALIDATION_FAILED, "Duplicate evidence references are not allowed.", {})
