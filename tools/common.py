"""Shared helpers for Tool implementations."""

from __future__ import annotations

from typing import Any, Callable

from runtime import error_codes as ec, errors
from tools.base import Context


def batch_get(ids: list[str], loader: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    succeeded = 0
    for object_id in ids:
        try:
            items.append({"id": object_id, "success": True, "item": loader(object_id)})
            succeeded += 1
        except errors.ToolError as exc:
            items.append({"id": object_id, "success": False, "error": exc.to_dict()})
    return {"items": items, "total": len(ids), "succeeded": succeeded, "failed": len(ids) - succeeded}


class Diagnostics:
    """Accumulates read-only diagnostic findings."""

    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def add(self, severity: str, code: str, message: str, **details: Any) -> None:
        self.items.append({"severity": severity, "code": code, "message": message, "details": details})

    def error(self, code: str, message: str, **details: Any) -> None:
        self.add("ERROR", code, message, **details)

    def warning(self, code: str, message: str, **details: Any) -> None:
        self.add("WARNING", code, message, **details)

    def info(self, code: str, message: str, **details: Any) -> None:
        self.add("INFO", code, message, **details)

    def summary(self) -> dict[str, Any]:
        errors_ = sum(1 for d in self.items if d["severity"] == "ERROR")
        warnings_ = sum(1 for d in self.items if d["severity"] == "WARNING")
        return {"errors": errors_, "warnings": warnings_, "valid": errors_ == 0}

    def result(self, **extra: Any) -> dict[str, Any]:
        return {**extra, "diagnostics": self.items, "summary": self.summary()}


def dependents(object_type: str, objects: list[dict[str, Any]], valid: Callable[[dict[str, Any]], bool]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split referencing objects into (blocking = valid dependents, invalid = non-valid references)."""
    blocking = [{"object_type": object_type, "object_id": o["id"], "status": "ACTIVE"} for o in objects if valid(o)]
    invalid = [{"object_type": object_type, "object_id": o["id"], "status": o.get("status", "INVALID")} for o in objects if not valid(o)]
    return blocking, invalid


def ensure_deletion_record(ctx: Context, kind_dir: str, record: dict[str, Any]) -> None:
    """Create the deletion record or verify an already-written one (recovery safe)."""
    from runtime import validity
    existing = validity.load_deletion_record(ctx.repo, kind_dir, record["object_id"])
    if existing is None:
        ctx.repo.write_json(*validity.deletion_record_path(kind_dir, record["object_id"]), data=record)
        return
    if existing.get("object_type") != record["object_type"] or existing.get("record_id") != record["record_id"]:
        raise errors.fail(ec.DELETION_RECORD_CONFLICT, "An inconsistent deletion record already exists.", id=record["object_id"])
