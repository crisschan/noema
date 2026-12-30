"""ID rules and the ID Registry (`data/system/id_registry.json`).

- Prefixes: S (Source), E (Evidence), K (Knowledge), C (Candidate), W (Workflow).
- Fixed prefix + decimal serial, at least 6 digits, extensible length.
- IDs are permanent and never reused, even after deletion.
- The registry is the only authority for allocation. If it cannot be trusted, allocation stops.
"""

from __future__ import annotations

import re
from typing import Any

from runtime import errors
from runtime.repository import Repository

PREFIXES = ("S", "E", "K", "C", "W")
ID_RE = re.compile(r"^([SEKCW])-([0-9]{6,})$")
ID_PATTERN = "^[SEKCW]-[0-9]{6,}$"
REGISTRY_PATH = ("system", "id_registry.json",)


def is_id(value: object, prefix: str | None = None) -> bool:
    m = ID_RE.match(value) if isinstance(value, str) else None
    return bool(m) and (prefix is None or m.group(1) == prefix)


def number(value: str) -> int:
    return int(ID_RE.match(value).group(2))  # type: ignore[union-attr]


def format_id(prefix: str, n: int) -> str:
    return f"{prefix}-{n:06d}"


def sort_key(value: str) -> tuple[str, int]:
    m = ID_RE.match(value)
    return (m.group(1), int(m.group(2))) if m else ("~", 0)


def _empty() -> dict[str, int]:
    return {p: 0 for p in PREFIXES}


def _validate(data: Any) -> dict[str, int]:
    if not isinstance(data, dict) or not isinstance(data.get("last_allocated"), dict):
        raise errors.fail("ID_REGISTRY_CORRUPTED", "ID Registry is not a valid registry document.")
    last = data["last_allocated"]
    if set(last.keys()) != set(PREFIXES):
        raise errors.fail("ID_REGISTRY_CORRUPTED", "ID Registry is missing a namespace.", namespace=list(last.keys()))
    for value in last.values():
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise errors.fail("ID_REGISTRY_CORRUPTED", "ID Registry contains an invalid counter value.")
    return dict(last)


def _any_object_exists(repo: Repository) -> bool:
    if repo.list_dirs("sources"):
        return True
    for d in ("evidence", "knowledge", "candidates", "workflows"):
        if repo.list_names(d):
            return True
    for kind in ("sources", "evidence", "knowledge"):
        if repo.list_names("system", "deletion_records", kind):
            return True
    return False


def read_registry(repo: Repository) -> dict[str, int]:
    if not repo.exists(*REGISTRY_PATH):
        if _any_object_exists(repo):
            raise errors.fail("ID_REGISTRY_CORRUPTED", "ID Registry is missing while objects exist; rebuild it explicitly before allocating.")
        return _empty()
    try:
        raw = repo.read_json(*REGISTRY_PATH)
    except ValueError:
        raise errors.fail("ID_REGISTRY_CORRUPTED", "ID Registry is not readable as JSON.")
    return _validate(raw)


def write_registry(repo: Repository, last: dict[str, int]) -> None:
    repo.write_json(*REGISTRY_PATH, data={"version": 1, "last_allocated": last})


def allocate(repo: Repository, prefix: str) -> str:
    """Allocate the next ID for `prefix`. Must be called inside `repo.write()`."""
    if prefix not in PREFIXES:
        raise ValueError(f"unknown id prefix {prefix}")
    last = read_registry(repo)
    n = last[prefix] + 1
    last[prefix] = n
    write_registry(repo, last)
    return format_id(prefix, n)


def rebuild(repo: Repository) -> dict[str, Any]:
    """Rebuild the registry from every authoritative object and deletion record.

    Returns a report. Raises REPOSITORY_INCONSISTENT when uniqueness cannot be confirmed.
    Must be called inside `repo.write()`.
    """
    found: dict[str, set[str]] = {p: set() for p in PREFIXES}
    dup: dict[str, list[str]] = {}
    issues: list[str] = []

    def note(object_id: str, where: str) -> None:
        if not is_id(object_id):
            return
        p = object_id[0]
        if object_id in found[p]:
            dup.setdefault(object_id, []).append(where)
        else:
            found[p].add(object_id)

    for d in repo.list_dirs("sources"):
        note(d.name, "sources")
    for name in repo.list_names("evidence"):
        note(name[:-3] if name.endswith(".md") else name, "evidence")
    for name in repo.list_names("knowledge"):
        note(name[:-3] if name.endswith(".md") else name, "knowledge")
    for name in repo.list_names("candidates"):
        note(name[:-5] if name.endswith(".json") else name, "candidates")
    for name in repo.list_names("workflows"):
        note(name[:-5] if name.endswith(".json") else name, "workflows")
    for kind in ("sources", "evidence", "knowledge"):
        for name in repo.list_names("system", "deletion_records", kind):
            note(name[:-5] if name.endswith(".json") else name, f"deletion_records/{kind}")

    if dup:
        raise errors.fail("REPOSITORY_INCONSISTENT", "Duplicate object IDs found; automatic recovery is stopped.", duplicates=dup)

    try:
        previous = read_registry(repo)
    except errors.ToolError:
        previous = {}
        issues.append("previous registry unreadable; rebuilt from objects only")

    last: dict[str, int] = {}
    for p in PREFIXES:
        highest = max((number(i) for i in found[p]), default=0)
        prev = previous.get(p, 0)
        if prev > highest:
            issues.append(f"{p}: previous counter {prev} kept above scanned maximum {highest}")
        last[p] = max(highest, prev)

    write_registry(repo, last)
    return {"last_allocated": last, "counts": {p: len(found[p]) for p in PREFIXES}, "issues": issues}
