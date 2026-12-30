"""Source Tools (6)."""

from __future__ import annotations

from typing import Any

from runtime import config, error_codes as ec, errors, hashing, ids, validity as v, yamlutil
from runtime.clock import iso
from runtime.extraction import extract
from runtime.repository import Repository
from tools.base import Context, tool, warning
from tools.common import Diagnostics, batch_get, dependents, ensure_deletion_record

KIND = "sources"


def _object(src: dict[str, Any]) -> dict[str, Any]:
    keys = ("id", "title", "source_type", "original_filename", "media_type", "source_uri", "content_hash",
            "created_at", "status", "author", "published_at", "description", "deletion_check", "extraction")
    return {k: src.get(k) for k in keys}


def _extraction_block(extraction: dict[str, Any]) -> dict[str, Any]:
    return {k: extraction.get(k) for k in ("status", "extracted_at", "derived_file", "failure_code")}


def _warning_for_extraction(source_id: str, extraction: dict[str, Any]) -> list[dict[str, Any]]:
    code = {"FAILED": ec.W_SOURCE_EXTRACTION_FAILED, "UNSUPPORTED": ec.W_SOURCE_EXTRACTION_UNSUPPORTED}.get(extraction["status"])
    if not code:
        return []
    msg = ("Source was created, but text extraction failed." if extraction["status"] == "FAILED"
           else "Source was created, but text extraction is not supported for this media type.")
    return [warning(code, msg, source_id=source_id, failure_code=extraction["failure_code"])]


@tool("create_source", config.TIMEOUTS["create_source"])
def create_source(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Create a Source from a Host-provided file, web snapshot or inline text."""
    kind = p["source_type"]
    block = p.get(kind)
    if block is None:
        raise errors.fail(ec.INVALID_ARGUMENT, f"source_type '{kind}' requires the '{kind}' input block.")
    extra_blocks = [b for b in ("file", "web", "text") if b != kind and p.get(b) is not None]
    if extra_blocks:
        raise errors.fail(ec.INVALID_ARGUMENT, "Only one content block is allowed.", blocks=extra_blocks)
    if not p["title"].strip():
        raise errors.fail(ec.INVALID_ARGUMENT, "title must not be blank.")
    with ctx.repo.write():
        if kind == "text":
            raw = block["content"].encode("utf-8")
            media_type, original_filename, source_uri = "text/plain", None, None
        else:
            path = ctx.repo.safe_input_path(block["path"])
            media_type = block["media_type"].strip().lower()
            if media_type not in config.ACCEPTED_MEDIA_TYPES:
                raise errors.fail(ec.SOURCE_TYPE_UNSUPPORTED, "Media type is not accepted.", media_type=media_type)
            raw = path.read_bytes()
            original_filename = block["original_filename"]
            source_uri = block.get("source_uri") if kind == "web" else None
        now = iso()
        source_id = ids.allocate(ctx.repo, "S")
        source = {
            "id": source_id, "title": p["title"].strip(), "source_type": kind,
            "original_filename": original_filename, "media_type": media_type, "source_uri": source_uri,
            "content_hash": hashing.hash_bytes(raw), "created_at": now, "status": "ACTIVE",
            "author": p.get("author"), "published_at": p.get("published_at"), "description": p.get("description"),
            "deletion_check": None,
            "extraction": {"status": "NOT_STARTED", "extracted_at": None, "derived_file": None, "failure_code": None},
        }
        tmp = ctx.repo.create_dir_atomically("sources", source_id)
        try:
            suffix = config.MEDIA_TYPE_SUFFIX.get(media_type, "bin")
            (tmp / f"original.{suffix}").write_bytes(raw)
            text, failure = extract(media_type, raw)
            if text is not None:
                (tmp / "extracted.md").write_text(text, encoding="utf-8")
                source["extraction"] = {"status": "SUCCEEDED", "extracted_at": now, "derived_file": "extracted.md", "failure_code": None}
            else:
                source["extraction"] = {
                    "status": "UNSUPPORTED" if failure == "UNSUPPORTED_MEDIA_TYPE" else "FAILED",
                    "extracted_at": now if failure != "UNSUPPORTED_MEDIA_TYPE" else None,
                    "derived_file": None, "failure_code": failure,
                }
            (tmp / "source.yaml").write_bytes(yamlutil.dump_yaml_document(source))
        except Exception:
            ctx.repo.remove_tree("sources", tmp.name)
            raise errors.storage_error("persisting a new Source")
        ctx.repo.commit_dir(tmp, "sources", source_id)
    ctx.audit("SOURCE", source_id, "create_source", None, "ACTIVE", source["title"], at=now)
    return (
        {"source": _object(source), "extraction": _extraction_block(source["extraction"])},
        _warning_for_extraction(source_id, source["extraction"]),
    )


def _loader(repo: Repository):
    def load(source_id: str) -> dict[str, Any]:
        return _object(v.load_source(repo, source_id))  # type: ignore[arg-type]
    return load


@tool("get_source")
def get_source(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Return a Source by id; DELETED Sources are still returned."""
    return {"source": _loader(ctx.repo)(p["id"])}


@tool("get_source_batch")
def get_source_batch(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Return up to 50 Sources in input order; each item succeeds or fails independently."""
    return batch_get(p["ids"], _loader(ctx.repo))


def _check_source(ctx: Context, src: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    evidence_map = v.load_evidence_map(ctx.repo)
    refs = [e for e in evidence_map.values() if e.get("source_ref") == src["id"]]
    return dependents("EVIDENCE", refs, lambda e: e.get("status") in v.REFERABLE_STATES)


@tool("request_source_deletable")
def request_source_deletable(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Check dependencies and move an ACTIVE Source to DELETABLE when nothing valid depends on it."""
    with ctx.repo.write():
        src = v.load_source(ctx.repo, p["id"])  # type: ignore[assignment]
        if src["status"] == "DELETED":
            return {"id": src["id"], "status": "DELETED", "deletion_check": src["deletion_check"]}
        blocking, invalid = _check_source(ctx, src)
        check = {"checked_at": iso(), "eligible": not blocking, "blocking_dependencies": blocking, "invalid_dependencies": invalid}
        src["deletion_check"] = check
        if blocking:
            v.save_source(ctx.repo, src)
            raise errors.fail(ec.DEPENDENCY_CONFLICT, "Active Evidence still depends on this Source.", id=src["id"], blocking_dependencies=blocking)
        src["status"] = "DELETABLE"
        v.save_source(ctx.repo, src)
        ctx.audit("SOURCE", src["id"], "request_deletable", "ACTIVE", "DELETABLE", at=check["checked_at"])
    warnings = [warning(ec.W_INVALID_DEPENDENCIES_REMAIN, "Only non-active references remain; deletion may proceed.", id=src["id"], invalid_dependencies=invalid)] if invalid else []
    return {"id": src["id"], "status": "DELETABLE", "deletion_check": check}, warnings


def _deletion_record(src: dict[str, Any], reason: str | None, now: str) -> dict[str, Any]:
    return {
        "record_id": f"DR-{src['id']}", "object_type": "SOURCE", "object_id": src["id"],
        "deleted_at": now, "deletion_reason": reason, "candidate_id": None,
        "content_hash": src["content_hash"],
        "metadata_snapshot": {k: src.get(k) for k in ("title", "source_type", "original_filename", "media_type", "source_uri", "created_at")},
    }


@tool("delete_source", config.TIMEOUTS["delete_source"])
def delete_source(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Logically delete a DELETABLE Source. Idempotent for DELETED Sources."""
    warnings: list[dict[str, Any]] = []
    with ctx.repo.write():
        src = v.load_source(ctx.repo, p["id"])  # type: ignore[assignment]
        if src["status"] == "DELETED":
            record = v.load_deletion_record(ctx.repo, KIND, src["id"])
            if record is None:
                raise errors.fail(ec.RECOVERY_REQUIRED, "Source is DELETED but its deletion record is missing.", id=src["id"])
            return {"id": src["id"], "status": "DELETED", "deleted_at": record["deleted_at"], "deletion_record_id": record["record_id"]}
        if src["status"] != "DELETABLE":
            raise errors.fail(ec.INVALID_STATE, "Only a DELETABLE Source can be deleted.", id=src["id"], status=src["status"])
        blocking, invalid = _check_source(ctx, src)
        if blocking:
            src["status"], src["deletion_check"] = "ACTIVE", None
            v.save_source(ctx.repo, src)
            raise errors.fail(ec.DEPENDENCY_CONFLICT, "New active Evidence depends on this Source; it was restored to ACTIVE.", id=src["id"], blocking_dependencies=blocking)
        now = iso()
        record = _deletion_record(src, p.get("deletion_reason"), now)
        ensure_deletion_record(ctx, KIND, record)
        src["status"] = "DELETED"
        src["deletion_check"] = {"checked_at": now, "eligible": True, "blocking_dependencies": [], "invalid_dependencies": invalid}
        v.save_source(ctx.repo, src)
        ctx.audit("SOURCE", src["id"], "delete", "DELETABLE", "DELETED", candidate_id=None, at=now)
    if invalid:
        warnings.append(warning(ec.W_INVALID_DEPENDENCIES_REMAIN, "Deleted although non-active references remain.", id=src["id"], invalid_dependencies=invalid))
    return {"id": src["id"], "status": "DELETED", "deleted_at": now, "deletion_record_id": record["record_id"]}, warnings


def _loader_diagnostics(repo: Repository, source_id: str) -> dict[str, Any]:
    d = Diagnostics()
    src = v.load_source(repo, source_id)
    suffix = config.MEDIA_TYPE_SUFFIX.get(src["media_type"], "bin")  # type: ignore[index]
    original = ("sources", source_id, f"original.{suffix}")
    if repo.exists(*original):
        if hashing.hash_bytes(repo.read_bytes(*original)) != src["content_hash"]:  # type: ignore[index]
            d.error(ec.SOURCE_HASH_MISMATCH, "Original file hash does not match the recorded content hash.")
    else:
        d.error(ec.SOURCE_FILE_NOT_FOUND, "Original file is missing.")
    ex = src["extraction"]  # type: ignore[index]
    if ex["status"] == "SUCCEEDED":
        if not repo.exists("sources", source_id, "extracted.md"):
            d.warning(ec.W_DERIVED_CONTENT_UNAVAILABLE, "Extraction succeeded but the derived file is missing.")
    elif ex["status"] == "FAILED":
        d.warning(ec.W_DERIVED_CONTENT_UNAVAILABLE, "Text extraction failed; derived text is unavailable.", failure_code=ex["failure_code"])
    elif ex["status"] == "UNSUPPORTED":
        d.info(ec.W_DERIVED_CONTENT_UNAVAILABLE, "Text extraction is not supported for this media type.")
    record = v.load_deletion_record(repo, KIND, source_id)
    if src["status"] == "DELETED" and record is None:  # type: ignore[index]
        d.error(ec.DELETION_RECORD_CONFLICT, "Source is DELETED but no deletion record exists.")
    if src["status"] != "DELETED" and record is not None:  # type: ignore[index]
        d.error(ec.DELETION_RECORD_CONFLICT, "A deletion record exists for a Source that is not DELETED.")
    refs = [e for e in v.load_evidence_map(repo).values() if e.get("source_ref") == source_id]
    for e in refs:
        if src["status"] != "ACTIVE" and e.get("status") == "ACTIVE":  # type: ignore[index]
            d.warning(ec.EVIDENCE_NOT_VALID, "Active Evidence references a Source that is not ACTIVE.", evidence_id=e["id"])
    return d.result(id=source_id, status=src["status"])  # type: ignore[index]


@tool("get_source_diagnostics")
def get_source_diagnostics(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Read-only diagnostics for a Source: files, hash, extraction, lifecycle and dependents."""
    return _loader_diagnostics(ctx.repo, p["id"])
