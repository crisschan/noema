"""Evidence Tools (6)."""

from __future__ import annotations

from typing import Any

from runtime import error_codes as ec, errors, hashing, ids, validity as v
from runtime import config
from runtime.clock import iso
from runtime.validation import allowed_locator_schemes
from tools.base import Context, tool, warning
from tools.common import Diagnostics, batch_get, dependents, ensure_deletion_record

KIND = "evidence"


def _object(ev: dict[str, Any]) -> dict[str, Any]:
    keys = ("id", "source_ref", "evidence_type", "extraction_method", "created_at", "status", "provenance", "content")
    return {k: ev.get(k) for k in keys}


@tool("create_evidence")
def create_evidence(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Create an immutable Evidence item referencing exactly one ACTIVE Source."""
    with ctx.repo.write():
        src = v.load_source(ctx.repo, p["source_ref"])  # type: ignore[assignment]
        if src["status"] != "ACTIVE":
            raise errors.fail(ec.SOURCE_NOT_ACTIVE, "Source is not ACTIVE.", id=src["id"], status=src["status"])
        allowed = allowed_locator_schemes(src)
        for i, prov in enumerate(p["provenance"]):
            if prov["locator"]["scheme"] not in allowed:
                raise errors.fail(
                    ec.EVIDENCE_SOURCE_MISMATCH, "Locator scheme does not match the Source type.",
                    index=i, scheme=prov["locator"]["scheme"], source_media_type=src["media_type"], source_type=src["source_type"])
            if prov["content_type"] in ("TEXT", "TABLE") and not (prov.get("content") or "").strip():
                raise errors.fail(ec.EVIDENCE_INVALID, "Provenance content is required for TEXT and TABLE.", index=i)
            if prov["content_type"] == "FIGURE" and prov["locator"]["scheme"] not in allowed:
                raise errors.fail(ec.EVIDENCE_SOURCE_MISMATCH, "Locator scheme does not match the Source type.", index=i)
        if not p["content"].strip():
            raise errors.fail(ec.EVIDENCE_INVALID, "Evidence body must not be blank.")
        evidence = {
            "id": ids.allocate(ctx.repo, "E"), "source_ref": src["id"],
            "evidence_type": p["evidence_type"], "extraction_method": p["extraction_method"],
            "created_at": iso(), "status": "ACTIVE", "provenance": p["provenance"], "content": p["content"],
        }
        v.save_evidence(ctx.repo, evidence)
    ctx.audit("EVIDENCE", evidence["id"], "create_evidence", None, "ACTIVE", src["id"], at=evidence["created_at"])
    return {"evidence": _object(evidence)}


def _loader(repo: Any) -> Any:
    def load(evidence_id: str) -> dict[str, Any]:
        return _object(v.load_evidence(repo, evidence_id))  # type: ignore[arg-type]
    return load


@tool("get_evidence")
def get_evidence(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Return an Evidence item by id; DELETED items are still returned."""
    return {"evidence": _loader(ctx.repo)(p["id"])}


@tool("get_evidence_batch")
def get_evidence_batch(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Return up to 50 Evidence items in input order; each item succeeds or fails independently."""
    return batch_get(p["ids"], _loader(ctx.repo))


def _check_evidence(ctx: Context, ev: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sources = v.load_sources(ctx.repo)
    evidence_map = v.load_evidence_map(ctx.repo)
    refs = [k for k in v.load_knowledge_map(ctx.repo).values() if ev["id"] in (k.get("evidence_refs") or [])]
    return dependents(
        "KNOWLEDGE", refs,
        lambda k: v.knowledge_validity(k, evidence_map, sources)["valid"],
    )


@tool("request_evidence_deletable")
def request_evidence_deletable(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Check dependencies and move ACTIVE Evidence to DELETABLE when no valid Knowledge depends on it."""
    with ctx.repo.write():
        ev = v.load_evidence(ctx.repo, p["id"])  # type: ignore[assignment]
        if ev["status"] == "DELETED":
            return {"id": ev["id"], "status": "DELETED", "deletion_check": _check_of(ev)}
        blocking, invalid = _check_evidence(ctx, ev)
        check = {"checked_at": iso(), "eligible": not blocking, "blocking_dependencies": blocking, "invalid_dependencies": invalid}
        ev["deletion_check"] = check
        if blocking:
            raise errors.fail(ec.DEPENDENCY_CONFLICT, "Valid Knowledge still depends on this Evidence.", id=ev["id"], blocking_dependencies=blocking)
        ev["status"] = "DELETABLE"
        v.save_evidence(ctx.repo, ev)
        ctx.audit("EVIDENCE", ev["id"], "request_deletable", "ACTIVE", "DELETABLE", at=check["checked_at"])
    warnings = [warning(ec.W_INVALID_DEPENDENCIES_REMAIN, "Only invalid references remain; deletion may proceed.", id=ev["id"], invalid_dependencies=invalid)] if invalid else []
    return {"id": ev["id"], "status": "DELETABLE", "deletion_check": check}, warnings


def _check_of(ev: dict[str, Any]) -> dict[str, Any] | None:
    return ev.get("deletion_check")


@tool("delete_evidence", config.TIMEOUTS["delete_evidence"])
def delete_evidence(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Logically delete DELETABLE Evidence. Idempotent for DELETED items."""
    with ctx.repo.write():
        ev = v.load_evidence(ctx.repo, p["id"])  # type: ignore[assignment]
        if ev["status"] == "DELETED":
            record = v.load_deletion_record(ctx.repo, KIND, ev["id"])
            if record is None:
                raise errors.fail(ec.RECOVERY_REQUIRED, "Evidence is DELETED but its deletion record is missing.", id=ev["id"])
            return {"id": ev["id"], "status": "DELETED", "deleted_at": record["deleted_at"], "deletion_record_id": record["record_id"]}
        if ev["status"] != "DELETABLE":
            raise errors.fail(ec.INVALID_STATE, "Only DELETABLE Evidence can be deleted.", id=ev["id"], status=ev["status"])
        blocking, invalid = _check_evidence(ctx, ev)
        if blocking:
            ev["status"] = "ACTIVE"
            ev["deletion_check"] = None
            v.save_evidence(ctx.repo, ev)
            raise errors.fail(ec.DEPENDENCY_CONFLICT, "New valid Knowledge depends on this Evidence; it was restored to ACTIVE.", id=ev["id"], blocking_dependencies=blocking)
        now = iso()
        record = {
            "record_id": f"DR-{ev['id']}", "object_type": "EVIDENCE", "object_id": ev["id"],
            "deleted_at": now, "deletion_reason": p.get("deletion_reason"), "candidate_id": None,
            "content_hash": hashing.hash_bytes(v.render_evidence_bytes(ev)),
            "metadata_snapshot": {"source_ref": ev["source_ref"], "evidence_type": ev["evidence_type"], "created_at": ev["created_at"]},
        }
        ensure_deletion_record(ctx, KIND, record)
        ev["status"] = "DELETED"
        ev["deletion_check"] = {"checked_at": now, "eligible": True, "blocking_dependencies": [], "invalid_dependencies": invalid}
        v.save_evidence(ctx.repo, ev)
        ctx.audit("EVIDENCE", ev["id"], "delete", "DELETABLE", "DELETED", at=now)
    warnings = [warning(ec.W_INVALID_DEPENDENCIES_REMAIN, "Deleted although invalid references remain.", id=ev["id"], invalid_dependencies=invalid)] if invalid else []
    return {"id": ev["id"], "status": "DELETED", "deleted_at": now, "deletion_record_id": record["record_id"]}, warnings


@tool("get_evidence_diagnostics")
def get_evidence_diagnostics(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Read-only diagnostics for Evidence: structure, provenance, source chain and lifecycle."""
    d = Diagnostics()
    ev = v.load_evidence(ctx.repo, p["id"])
    src = v.load_source(ctx.repo, ev["source_ref"], required=False)  # type: ignore[union-attr]
    if src is None:
        d.error(ec.EVIDENCE_NOT_VALID, "Referenced Source does not exist.")
    elif src["status"] != "ACTIVE" and ev["status"] == "ACTIVE":  # type: ignore[union-attr,index]
        d.warning(ec.EVIDENCE_NOT_VALID, "Evidence is ACTIVE but its Source is not.", source_id=src["id"])
    if not ev["provenance"]:  # type: ignore[index]
        d.error(ec.EVIDENCE_INVALID, "Evidence has no provenance.")
    for i, prov in enumerate(ev["provenance"]):  # type: ignore[index,union-attr]
        if src is not None and prov["locator"]["scheme"] not in allowed_locator_schemes(src):
            d.error(ec.EVIDENCE_SOURCE_MISMATCH, "Locator scheme does not match the Source type.", index=i)
    record = v.load_deletion_record(ctx.repo, KIND, ev["id"])  # type: ignore[union-attr,index]
    if ev["status"] == "DELETED" and record is None:  # type: ignore[index]
        d.error(ec.DELETION_RECORD_CONFLICT, "Evidence is DELETED but no deletion record exists.")
    if ev["status"] != "DELETED" and record is not None:
        d.error(ec.DELETION_RECORD_CONFLICT, "A deletion record exists for Evidence that is not DELETED.")
    return d.result(id=ev["id"], status=ev["status"])
