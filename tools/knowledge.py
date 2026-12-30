"""Knowledge Tools (4). Knowledge is read-only here; all writes go through Candidates."""

from __future__ import annotations

from typing import Any

from runtime import error_codes as ec, errors, indexing, validity as v, yamlutil
from tools.base import Context, tool
from tools.common import Diagnostics, batch_get

FIELD_RANK = {"title": 1, "tags": 2, "body": 3}


def _object(k: dict[str, Any]) -> dict[str, Any]:
    keys = ("id", "type", "title", "created_at", "updated_at", "tags", "evidence_refs", "content")
    return {key: k.get(key) for key in keys}


def _validity_of(repo: Any, k: dict[str, Any]) -> dict[str, Any]:
    return v.knowledge_validity(k, v.load_evidence_map(repo), v.load_sources(repo))


@tool("get_knowledge")
def get_knowledge(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Return a Knowledge object with its dynamic validity; invalid Knowledge is still returned."""
    k = v.load_knowledge(ctx.repo, p["id"])
    return {"knowledge": _object(k), "validity": _validity_of(ctx.repo, k)}


def _batch_item(repo: Any, knowledge_id: str) -> dict[str, Any]:
    k = v.load_knowledge(repo, knowledge_id)
    return {"knowledge": _object(k), "validity": _validity_of(repo, k)}


@tool("get_knowledge_batch")
def get_knowledge_batch(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Return up to 50 Knowledge objects in input order; each item succeeds or fails independently."""
    return batch_get(p["ids"], lambda kid: _batch_item(ctx.repo, kid))


def _match(entry: dict[str, Any], keywords: list[str]) -> tuple[int, int] | None:
    """Return (best_match_field_rank, matched_keyword_count) or None when a keyword misses every field."""
    best, matched = 99, 0
    for kw in keywords:
        rank = 99
        if kw in entry["title_lower"]:
            rank = FIELD_RANK["title"]
        elif any(kw in t for t in entry["tags_lower"]):
            rank = FIELD_RANK["tags"]
        elif kw in entry["body_lower"]:
            rank = FIELD_RANK["body"]
        if rank == 99:
            return None
        best = min(best, rank)
        matched += 1
    return best, matched


@tool("search_knowledge", 120)
def search_knowledge(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Keyword search over valid Knowledge only (AND over keywords, case-insensitive substring)."""
    keywords = list(dict.fromkeys(kw.lower() for kw in p["keywords"]))
    types = set(p.get("types") or [])
    tags = [t.lower() for t in (p.get("tags") or [])]
    tag_match = p.get("tag_match") or "ANY"
    limit, offset = p.get("limit", 10), p.get("offset", 0)

    knowledge_map = v.load_knowledge_map(ctx.repo)
    evidence_map = v.load_evidence_map(ctx.repo)
    sources = v.load_sources(ctx.repo)
    index = indexing.load(ctx.repo)
    entries = index["entries"] if index else {kid: indexing.entry_for(k) for kid, k in knowledge_map.items()}

    hits = []
    for kid, k in knowledge_map.items():
        if types and k.get("type") not in types:
            continue
        lower_tags = entries[kid]["tags_lower"]
        if tags and not (all(t in lower_tags for t in tags) if tag_match == "ALL" else any(t in lower_tags for t in tags)):
            continue
        if not v.knowledge_validity(k, evidence_map, sources)["valid"]:
            continue
        m = _match(entries[kid], keywords)
        if m is None:
            continue
        hits.append((m[0], -m[1], kid, k, m))

    hits.sort(key=lambda h: (h[0], h[1], h[2]))
    total = len(hits)
    page = hits[offset:offset + limit]
    items = [{"knowledge": _object(k), "validity": v.knowledge_validity(k, evidence_map, sources),
              "match": {"best_match_field_rank": m[0], "matched_keyword_count": m[1]}} for _, _, _, k, m in page]
    return {"items": items, "total": total, "limit": limit, "offset": offset, "has_more": offset + limit < total}


@tool("get_knowledge_diagnostics")
def get_knowledge_diagnostics(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Read-only diagnostics for Knowledge: schema, body, evidence chain and validity."""
    d = Diagnostics()
    kid = p["id"]
    unreadable = {"valid": False, "errors": [{"code": ec.KNOWLEDGE_INVALID, "message": "Knowledge is unreadable.", "details": {}}], "warnings": [], "dependencies": []}
    if not ctx.repo.exists(*v.knowledge_path(kid)):
        raise errors.fail(ec.RESOURCE_NOT_FOUND, "Knowledge not found.", id=kid)
    try:
        fm, body = yamlutil.loads(ctx.repo.read_bytes(*v.knowledge_path(kid)))
        k = v.load_knowledge(ctx.repo, kid)
    except (ValueError, errors.ToolError):
        return {"id": kid, "validity": unreadable, **d.result()}
    validity = _validity_of(ctx.repo, k)
    for field in ("id", "type", "title", "created_at", "updated_at"):
        if fm.get(field) in (None, ""):
            d.error(ec.KNOWLEDGE_INVALID, f"Required frontmatter field '{field}' is missing.")
    if fm.get("type") not in ("FACT", "SYNTHESIS", "METHOD", "RULE"):
        d.error(ec.KNOWLEDGE_INVALID, "Knowledge type is outside the closed enum.")
    if not body.strip():
        d.error(ec.KNOWLEDGE_INVALID, "Knowledge body is empty.")
    for err in validity["errors"]:
        d.error(err["code"], err["message"], **(err.get("details") or {}))
    if v.load_deletion_record(ctx.repo, "knowledge", kid) is not None:
        d.error(ec.DELETION_RECORD_CONFLICT, "A deletion record exists for a Knowledge that is still present.")
    return {"id": kid, "validity": validity, **d.result()}
