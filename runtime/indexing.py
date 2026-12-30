"""Optional, derived Knowledge index (`data/system/index/knowledge.json`).

- Never created automatically; rebuilt only on explicit request (`python -m runtime.indexing rebuild`).
- Non-authoritative: stores nothing that cannot be recovered from Knowledge Markdown.
- Search falls back to a Markdown scan whenever the index is absent, stale or corrupt.
- An index update failure never rolls back a Knowledge commit.
"""

from __future__ import annotations

from typing import Any

from runtime import hashing, validity as v
from runtime.repository import Repository

INDEX_PATH = ("system", "index", "knowledge.json")
INDEX_VERSION = 1


class IndexUpdateError(Exception):
    pass


def entry_for(k: dict[str, Any]) -> dict[str, Any]:
    return {
        "content_hash": hashing.hash_bytes(v.render_knowledge(k)),
        "type": k.get("type"), "title": k.get("title") or "", "tags": list(k.get("tags") or []),
        "evidence_refs": list(k.get("evidence_refs") or []),
        "title_lower": (k.get("title") or "").lower(),
        "tags_lower": [t.lower() for t in (k.get("tags") or [])],
        "body_lower": (k.get("content") or "").lower(),
    }


def build(repo: Repository) -> dict[str, Any]:
    return {"version": INDEX_VERSION, "entries": {kid: entry_for(k) for kid, k in v.load_knowledge_map(repo).items()}}


def exists(repo: Repository) -> bool:
    return repo.exists(*INDEX_PATH)


def load(repo: Repository) -> dict[str, Any] | None:
    """Return the index when it exists, parses and exactly matches the Knowledge files."""
    if not exists(repo):
        return None
    try:
        idx = repo.read_json(*INDEX_PATH)
        entries = idx["entries"]
        if idx.get("version") != INDEX_VERSION or not isinstance(entries, dict):
            return None
        current = {kid: hashing.hash_bytes(v.render_knowledge(k)) for kid, k in v.load_knowledge_map(repo).items()}
        if set(entries) != set(current):
            return None
        for kid, digest in current.items():
            if entries[kid].get("content_hash") != digest:
                return None
        return idx
    except Exception:
        return None


def write(repo: Repository, index: dict[str, Any]) -> None:
    repo.write_json(*INDEX_PATH, data=index)


def rebuild(repo: Repository) -> dict[str, Any]:
    """Explicitly (re)build the index from Knowledge Markdown. Must run inside `repo.write()`."""
    index = build(repo)
    write(repo, index)
    return {"indexed": len(index["entries"])}


def remove(repo: Repository) -> None:
    if exists(repo):
        repo.remove_file(*INDEX_PATH)


def update_after_commit(repo: Repository, knowledge_id: str) -> None:
    """Incremental update after a Knowledge commit. Raises IndexUpdateError on any failure."""
    if not exists(repo):
        return
    try:
        idx = repo.read_json(*INDEX_PATH)
        if idx.get("version") != INDEX_VERSION or not isinstance(idx.get("entries"), dict):
            raise ValueError("unsupported index")
        k = v.load_knowledge(repo, knowledge_id, required=False)
        if k is None:
            idx["entries"].pop(knowledge_id, None)
        else:
            idx["entries"][knowledge_id] = entry_for(k)
        write(repo, idx)
    except Exception as exc:
        raise IndexUpdateError(str(type(exc).__name__)) from exc
