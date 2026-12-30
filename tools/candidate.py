"""Candidate Tools (8): the only write path for Knowledge.

Commit runs synchronously as Validate → Commit → Verify inside one single-writer section and
records its phase. Retrying is always safe: each step inspects the actual persisted state first
and only performs what is provably still missing; anything ambiguous yields RECOVERY_REQUIRED.
"""

from __future__ import annotations

from typing import Any, Callable

from runtime import error_codes as ec, errors, hashing, ids, indexing, validity as v
from runtime.clock import iso
from runtime.validation import validate_proposal
from tools.base import Context, tool, warning
from tools.common import batch_get

FAULT_INJECTOR: Callable[[str], None] | None = None  # test hook: fault injection by stage name


def fault(stage: str) -> None:
    if FAULT_INJECTOR is not None:
        FAULT_INJECTOR(stage)


def candidate_path(cid: str) -> tuple[str, ...]:
    return ("candidates", f"{cid}.json")


def load_candidate(ctx: Context, cid: str) -> dict[str, Any]:
    if not ctx.repo.exists(*candidate_path(cid)):
        raise errors.fail(ec.RESOURCE_NOT_FOUND, "Candidate not found.", id=cid)
    try:
        data = ctx.repo.read_json(*candidate_path(cid))
    except ValueError:
        raise errors.fail(ec.REPOSITORY_INCONSISTENT, "Candidate record is unreadable.", id=cid)
    if data.get("id") != cid:
        raise errors.fail(ec.REPOSITORY_INCONSISTENT, "Candidate id does not match its path.", id=cid)
    return data


def save_candidate(ctx: Context, c: dict[str, Any]) -> None:
    ctx.repo.write_json(*candidate_path(c["id"]), data=c)


def _object(c: dict[str, Any]) -> dict[str, Any]:
    keys = ("id", "operation", "target_knowledge_id", "status", "workflow_id", "created_at", "updated_at",
            "proposed_knowledge", "result", "commit", "review", "target_version_hash")
    return {k: c.get(k) for k in keys}


def _content_fields(k: dict[str, Any]) -> tuple[Any, ...]:
    return (k["id"], k["type"], k["title"], tuple(k.get("tags") or []), tuple(k.get("evidence_refs") or []), k["content"])


# --- create / update --------------------------------------------------------------------
@tool("create_candidate")
def create_candidate(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Create a DRAFT Candidate proposing one Knowledge change (CREATE / UPDATE / DELETE)."""
    op = p["operation"]
    with ctx.repo.write():
        if p.get("workflow_id") is not None and not ctx.repo.exists("workflows", f"{p['workflow_id']}.json"):
            raise errors.fail(ec.RESOURCE_NOT_FOUND, "Workflow not found.", id=p["workflow_id"])
        proposed = p.get("proposed_knowledge")
        target_hash = None
        if op != "DELETE":
            validate_proposal(proposed)
        if op != "CREATE":
            target = v.load_knowledge(ctx.repo, p["target_knowledge_id"])
            target_hash = hashing.hash_bytes(ctx.repo.read_bytes(*v.knowledge_path(target["id"])))  # type: ignore[index]
        now = iso()
        c = {
            "id": ids.allocate(ctx.repo, "C"), "operation": op, "target_knowledge_id": p.get("target_knowledge_id"),
            "status": "DRAFT", "workflow_id": p.get("workflow_id"), "created_at": now, "updated_at": now,
            "proposed_knowledge": proposed, "result": None, "commit": None, "review": None,
            "target_version_hash": target_hash,
        }
        save_candidate(ctx, c)
    ctx.audit("CANDIDATE", c["id"], "create_candidate", None, "DRAFT", op, candidate_id=c["id"], at=now)
    return {"candidate": _object(c)}


@tool("update_candidate")
def update_candidate(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Replace the proposal of a DRAFT Candidate in full."""
    with ctx.repo.write():
        c = load_candidate(ctx, p["id"])
        if c["status"] != "DRAFT":
            raise errors.fail(ec.CANDIDATE_NOT_DRAFT, "Only a DRAFT Candidate can be modified.", id=c["id"], status=c["status"])
        if c["operation"] == "DELETE":
            raise errors.fail(ec.INVALID_ARGUMENT, "A DELETE Candidate has no proposal to update.", id=c["id"])
        validate_proposal(p["proposed_knowledge"])
        c["proposed_knowledge"] = p["proposed_knowledge"]
        c["updated_at"] = iso()
        save_candidate(ctx, c)
    return {"candidate": _object(c)}


@tool("get_candidate")
def get_candidate(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Return a Candidate with its review, commit and result records."""
    return {"candidate": _object(load_candidate(ctx, p["id"]))}


@tool("get_candidate_batch")
def get_candidate_batch(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Return up to 50 Candidates in input order; each item succeeds or fails independently."""
    return batch_get(p["ids"], lambda cid: _object(load_candidate(ctx, cid)))


def _all_candidates(ctx: Context) -> list[dict[str, Any]]:
    out = []
    for name in ctx.repo.list_names("candidates"):
        if name.endswith(".json"):
            try:
                out.append(ctx.repo.read_json("candidates", name))
            except ValueError:
                continue
    return out


@tool("list_candidates")
def list_candidates(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """List Candidates with AND filters, ordered by created_at DESC then id ASC."""
    status = set(p.get("status") or [])
    ops = set(p.get("operation") or [])
    rows = [c for c in _all_candidates(ctx)
            if (not status or c.get("status") in status)
            and (not ops or c.get("operation") in ops)
            and (p.get("workflow_id") is None or c.get("workflow_id") == p["workflow_id"])
            and (p.get("target_knowledge_id") is None or c.get("target_knowledge_id") == p["target_knowledge_id"])]
    rows = sorted(rows, key=lambda c: c["id"])
    rows.sort(key=lambda c: c.get("created_at") or "", reverse=True)  # stable: ties keep id ASC
    limit, offset = p.get("limit", 20), p.get("offset", 0)
    total = len(rows)
    return {"items": [_object(c) for c in rows[offset:offset + limit]], "total": total, "limit": limit, "offset": offset, "has_more": offset + limit < total}


@tool("submit_candidate_for_review")
def submit_candidate(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Freeze a DRAFT Candidate and move it to PENDING_REVIEW after structural checks."""
    with ctx.repo.write():
        c = load_candidate(ctx, p["id"])
        if c["status"] != "DRAFT":
            raise errors.fail(ec.CANDIDATE_NOT_DRAFT, "Only a DRAFT Candidate can be submitted.", id=c["id"], status=c["status"])
        _validate(ctx, c)
        c["status"] = "PENDING_REVIEW"
        c["updated_at"] = iso()
        save_candidate(ctx, c)
    ctx.audit("CANDIDATE", c["id"], "submit_for_review", "DRAFT", "PENDING_REVIEW", candidate_id=c["id"], at=c["updated_at"])
    return {"candidate": _object(c)}


@tool("review_candidate")
def review_candidate(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Record the single APPROVE / REJECT decision on a PENDING_REVIEW Candidate."""
    with ctx.repo.write():
        c = load_candidate(ctx, p["id"])
        if c["status"] != "PENDING_REVIEW":
            raise errors.fail(ec.CANDIDATE_NOT_PENDING_REVIEW, "Only a PENDING_REVIEW Candidate can be reviewed.", id=c["id"], status=c["status"])
        c["review"] = {"decision": p["decision"], "comment": p.get("comment"), "reviewed_at": iso()}
        c["status"] = "APPROVED" if p["decision"] == "APPROVE" else "REJECTED"
        c["updated_at"] = c["review"]["reviewed_at"]
        save_candidate(ctx, c)
    ctx.audit("CANDIDATE", c["id"], "review", "PENDING_REVIEW", c["status"], c["review"]["decision"], candidate_id=c["id"], at=c["updated_at"])
    return {"candidate": _object(c)}


# --- commit ---------------------------------------------------------------------------------
def _evidence_chain_error(ctx: Context, c: dict[str, Any]) -> None:
    proposal = c.get("proposed_knowledge") or {}
    evidence_map = v.load_evidence_map(ctx.repo)
    sources = v.load_sources(ctx.repo)
    for ref in proposal.get("evidence_refs") or []:
        ev = evidence_map.get(ref)
        if ev is None or not v.evidence_validity(ev, sources)[0]:
            raise errors.fail(ec.EVIDENCE_NOT_VALID, "Proposed Knowledge references Evidence that is not valid.", evidence_id=ref)


def _validate(ctx: Context, c: dict[str, Any]) -> None:
    """Deterministic pre-commit validation (structure, target, hash, evidence chain)."""
    if c["operation"] != "DELETE":
        validate_proposal(c["proposed_knowledge"])
        _evidence_chain_error(ctx, c)
    if c["operation"] == "CREATE":
        return
    if c["operation"] == "DELETE" and ctx.repo.exists(*v.deletion_record_path("knowledge", c["target_knowledge_id"])):
        return  # a previous attempt already wrote the deletion record; remaining steps are completed by the retry
    committed_by_attempt = (c.get("commit") or {}).get("original_created_at")
    if c["operation"] == "UPDATE" and committed_by_attempt is not None and \
            _existing_content_matches(ctx, c["target_knowledge_id"], c, committed_by_attempt) is not None:
        return  # a previous attempt already replaced the file with the proposal
    target = v.load_knowledge(ctx.repo, c["target_knowledge_id"])
    current = hashing.hash_bytes(ctx.repo.read_bytes(*v.knowledge_path(target["id"])))  # type: ignore[index]
    if current != c["target_version_hash"]:
        raise errors.fail(ec.TARGET_VERSION_CONFLICT, "Target Knowledge changed after the Candidate was created.", id=c["target_knowledge_id"])


def _render(c: dict[str, Any], kid: str, now: str, created_at: str | None) -> bytes:
    proposal = c["proposed_knowledge"]
    return v.render_knowledge({
        "id": kid, "type": proposal["type"], "title": proposal["title"], "created_at": created_at or now,
        "updated_at": now, "tags": proposal["tags"], "evidence_refs": proposal["evidence_refs"], "content": proposal["content"],
    })


def _existing_content_matches(ctx: Context, kid: str, c: dict[str, Any], created_at: str | None) -> dict[str, Any] | None:
    """Return the existing Knowledge when it equals the proposal ignoring timestamps, else None."""
    try:
        existing = v.load_knowledge(ctx.repo, kid)
    except errors.ToolError:
        return None
    proposal = c["proposed_knowledge"]
    expected = (kid, proposal["type"], proposal["title"], tuple(proposal["tags"]), tuple(proposal["evidence_refs"]), proposal["content"])
    if _content_fields(existing) != expected:  # type: ignore[arg-type]
        return None
    if created_at is not None and existing["created_at"] != created_at:  # type: ignore[index]
        return None
    return existing  # type: ignore[return-value]


def _commit_create(ctx: Context, c: dict[str, Any], commit: dict[str, Any]) -> str:
    kid = commit["target_knowledge_id"]
    if kid is None:
        kid = commit["target_knowledge_id"] = ids.allocate(ctx.repo, "K")
        commit["phase"] = "PREPARING"
        save_candidate(ctx, c)
    fault("create:after_prepare")
    path = v.knowledge_path(kid)
    if ctx.repo.exists(*path):
        existing = _existing_content_matches(ctx, kid, c, None)
        if existing is None:
            raise errors.fail(ec.RECOVERY_REQUIRED, "Target Knowledge file exists but does not match the proposal.", knowledge_id=kid)
        return existing["id"]  # already written by an interrupted attempt
    commit["phase"] = "WRITING"
    save_candidate(ctx, c)
    data = _render(c, kid, iso(), None)
    ctx.repo.write_bytes(*path, data=data)
    fault("create:after_write")
    return kid


def _commit_update(ctx: Context, c: dict[str, Any], commit: dict[str, Any]) -> str:
    kid = c["target_knowledge_id"]
    path = v.knowledge_path(kid)
    current = hashing.hash_bytes(ctx.repo.read_bytes(*path))
    if current != commit["expected_target_hash"]:
        if _existing_content_matches(ctx, kid, c, commit.get("original_created_at")) is None:
            raise errors.fail(ec.RECOVERY_REQUIRED, "Target Knowledge is neither the original nor the proposal; refusing to overwrite.", knowledge_id=kid)
        return kid  # replacement already happened
    target = v.load_knowledge(ctx.repo, kid)
    commit["original_created_at"] = target["created_at"]  # type: ignore[index]
    commit["phase"] = "WRITING"
    save_candidate(ctx, c)
    ctx.repo.write_bytes(*path, data=_render(c, kid, iso(), target["created_at"]))  # type: ignore[index]
    fault("update:after_write")
    return kid


def _commit_delete(ctx: Context, c: dict[str, Any], commit: dict[str, Any]) -> str:
    kid = c["target_knowledge_id"]
    path = v.knowledge_path(kid)
    record_path = v.deletion_record_path("knowledge", kid)
    if ctx.repo.exists(*record_path):
        record = ctx.repo.read_json(*record_path)
        if record.get("record_id") != f"DR-{kid}" or record.get("candidate_id") != c["id"]:
            raise errors.fail(ec.DELETION_RECORD_CONFLICT, "An inconsistent deletion record already exists.", knowledge_id=kid)
    else:
        if not ctx.repo.exists(*path):
            raise errors.fail(ec.RECOVERY_REQUIRED, "Knowledge file is missing and no deletion record exists.", knowledge_id=kid)
        commit["phase"] = "WRITING"
        save_candidate(ctx, c)
        target = v.load_knowledge(ctx.repo, kid)
        ctx.repo.write_json(*record_path, data={
            "record_id": f"DR-{kid}", "object_type": "KNOWLEDGE", "object_id": kid, "deleted_at": iso(),
            "deletion_reason": None, "candidate_id": c["id"], "content_hash": commit["expected_target_hash"],
            "metadata_snapshot": {"type": target["type"], "title": target["title"], "created_at": target["created_at"],  # type: ignore[index]
                                  "updated_at": target["updated_at"], "tags": target.get("tags") or []},  # type: ignore[index]
        })
    fault("delete:after_record")
    if ctx.repo.exists(*path):
        ctx.repo.remove_file(*path)
    fault("delete:after_delete")
    return kid


def _verify(ctx: Context, c: dict[str, Any], kid: str) -> str | None:
    path = v.knowledge_path(kid)
    if c["operation"] == "DELETE":
        if ctx.repo.exists(*path) or not ctx.repo.exists(*v.deletion_record_path("knowledge", kid)):
            raise errors.fail(ec.RECOVERY_REQUIRED, "Deletion state could not be verified.", knowledge_id=kid)
        return None
    if not ctx.repo.exists(*path):
        raise errors.fail(ec.RECOVERY_REQUIRED, "Knowledge file is missing after commit.", knowledge_id=kid)
    return hashing.hash_bytes(ctx.repo.read_bytes(*path))


@tool("commit_candidate", 120)
def commit_candidate(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Commit an APPROVED Candidate synchronously (Validate → Commit → Verify). Idempotent once COMMITTED."""
    warnings: list[dict[str, Any]] = []
    with ctx.repo.write():
        c = load_candidate(ctx, p["id"])
        if c["status"] == "COMMITTED":
            return {"candidate": _object(c), "result": c["result"]}
        if c["status"] not in ("APPROVED", "COMMIT_FAILED"):
            raise errors.fail(ec.CANDIDATE_NOT_APPROVED, "Only an APPROVED Candidate can be committed.", id=c["id"], status=c["status"])
        previous = c.get("commit") or {}
        now = iso()
        c["commit"] = {
            "attempt": previous.get("attempt", 0) + 1, "started_at": now, "completed_at": None, "phase": "PREPARING",
            "target_knowledge_id": previous.get("target_knowledge_id") if c["operation"] == "CREATE" else c["target_knowledge_id"],
            "expected_target_hash": c["target_version_hash"], "result": None, "failure": None,
            "original_created_at": previous.get("original_created_at"),
        }
        c["status"] = "APPROVED"
        save_candidate(ctx, c)
        try:
            _validate(ctx, c)
            commit = c["commit"]
            kid = {"CREATE": _commit_create, "UPDATE": _commit_update, "DELETE": _commit_delete}[c["operation"]](ctx, c, commit)
            commit["phase"] = "VERIFYING"
            save_candidate(ctx, c)
            fault("after_verify_start")
            content_hash = _verify(ctx, c, kid)
            committed_at = iso()
            result = {"operation": c["operation"], "knowledge_id": kid, "committed_at": committed_at, "content_hash": content_hash}
            commit.update(phase="SUCCEEDED", completed_at=committed_at, result=result)
            c["status"], c["result"], c["updated_at"] = "COMMITTED", result, committed_at
            save_candidate(ctx, c)
            try:
                indexing.update_after_commit(ctx.repo, kid)
            except indexing.IndexUpdateError:
                warnings.append(warning(ec.W_INDEX_UPDATE_FAILED, "Knowledge was committed, but index update failed.", knowledge_id=kid))
        except errors.ToolError as exc:
            c["commit"]["phase"] = "FAILED"
            c["commit"]["completed_at"] = iso()
            c["commit"]["failure"] = exc.to_dict()
            c["status"] = "COMMIT_FAILED"
            c["updated_at"] = c["commit"]["completed_at"]
            save_candidate(ctx, c)
            raise
    ctx.audit("KNOWLEDGE", kid, f"commit_{c['operation'].lower()}", None, c["operation"], None, candidate_id=c["id"], at=committed_at)
    return {"candidate": _object(c), "result": result}, warnings
