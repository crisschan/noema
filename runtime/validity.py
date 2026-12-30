"""Loading of authoritative objects and dynamic validity.

Knowledge validity is never persisted: it is computed on demand from the Evidence → Source chain.
"""

from __future__ import annotations

from typing import Any

from runtime import error_codes as ec, errors, ids, yamlutil
from runtime.repository import Repository

SOURCE_STATUSES = ("ACTIVE", "DELETABLE", "DELETED")
# States in which an object may be referenced by valid downstream Knowledge. DELETABLE is still
# referable: a new valid dependent that appears after the admission check blocks the delete and
# restores the object to ACTIVE (neoma-spec §13.3).
REFERABLE_STATES = ("ACTIVE", "DELETABLE")

SOURCE_TYPES = ("file", "web", "text")


def _not_found(kind: str, object_id: str) -> errors.ToolError:
    return errors.fail(ec.RESOURCE_NOT_FOUND, f"{kind} not found.", id=object_id)


# --- Source -----------------------------------------------------------------------
def source_path(source_id: str) -> tuple[str, ...]:
    return ("sources", source_id, "source.yaml")


def load_source(repo: Repository, source_id: str, *, required: bool = True) -> dict[str, Any] | None:
    if not repo.exists(*source_path(source_id)):
        if required:
            raise _not_found("Source", source_id)
        return None
    try:
        data = yamlutil.load_yaml_document(repo.read_bytes(*source_path(source_id)))
    except ValueError:
        raise errors.fail(ec.REPOSITORY_INCONSISTENT, "Source metadata is unreadable.", id=source_id)
    if data.get("id") != source_id:
        raise errors.fail(ec.REPOSITORY_INCONSISTENT, "Source metadata id does not match its path.", id=source_id)
    return data


def load_sources(repo: Repository) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for d in repo.list_dirs("sources"):
        try:
            out[d.name] = load_source(repo, d.name)  # type: ignore[assignment]
        except errors.ToolError:
            continue
    return out


def save_source(repo: Repository, source: dict[str, Any]) -> None:
    repo.write_bytes(*source_path(source["id"]), data=yamlutil.dump_yaml_document(source))


def deletion_record_path(kind_dir: str, object_id: str) -> tuple[str, ...]:
    return ("system", "deletion_records", kind_dir, f"{object_id}.json")


def load_deletion_record(repo: Repository, kind_dir: str, object_id: str) -> dict[str, Any] | None:
    if not repo.exists(*deletion_record_path(kind_dir, object_id)):
        return None
    try:
        return repo.read_json(*deletion_record_path(kind_dir, object_id))
    except ValueError:
        raise errors.fail(ec.REPOSITORY_INCONSISTENT, "A deletion record is unreadable.", id=object_id)


# --- Evidence ----------------------------------------------------------------------
def evidence_path(evidence_id: str) -> tuple[str, ...]:
    return ("evidence", f"{evidence_id}.md")


def load_evidence(repo: Repository, evidence_id: str, *, required: bool = True) -> dict[str, Any] | None:
    if not repo.exists(*evidence_path(evidence_id)):
        if required:
            raise _not_found("Evidence", evidence_id)
        return None
    try:
        fm, body = yamlutil.loads(repo.read_bytes(*evidence_path(evidence_id)))
    except (ValueError, UnicodeDecodeError):
        raise errors.fail(ec.REPOSITORY_INCONSISTENT, "Evidence file is unreadable.", id=evidence_id)
    if fm.get("id") != evidence_id:
        raise errors.fail(ec.REPOSITORY_INCONSISTENT, "Evidence id does not match its path.", id=evidence_id)
    return {
        "id": evidence_id, "source_ref": fm.get("source_ref"), "evidence_type": fm.get("evidence_type"),
        "extraction_method": fm.get("extraction_method"), "created_at": fm.get("created_at"),
        "status": fm.get("status"), "provenance": fm.get("provenance") or [], "content": body.rstrip("\n"),
        "deletion_check": fm.get("deletion_check"),
    }


def load_evidence_map(repo: Repository) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name in repo.list_names("evidence"):
        if name.endswith(".md"):
            try:
                out[name[:-3]] = load_evidence(repo, name[:-3])  # type: ignore[assignment]
            except errors.ToolError:
                continue
    return out


def evidence_frontmatter(evidence: dict[str, Any]) -> dict[str, Any]:
    fm = {k: evidence[k] for k in ("id", "source_ref", "evidence_type", "extraction_method", "created_at", "status", "provenance")}
    if evidence.get("deletion_check") is not None:
        fm["deletion_check"] = evidence["deletion_check"]
    return fm


def render_evidence_bytes(evidence: dict[str, Any]) -> bytes:
    return yamlutil.dumps(evidence_frontmatter(evidence), evidence["content"])


def save_evidence(repo: Repository, evidence: dict[str, Any]) -> None:
    repo.write_bytes(*evidence_path(evidence["id"]), data=render_evidence_bytes(evidence))


# --- Knowledge ---------------------------------------------------------------------
def knowledge_path(knowledge_id: str) -> tuple[str, ...]:
    return ("knowledge", f"{knowledge_id}.md")


def load_knowledge(repo: Repository, knowledge_id: str, *, required: bool = True) -> dict[str, Any] | None:
    if not repo.exists(*knowledge_path(knowledge_id)):
        if required:
            raise _not_found("Knowledge", knowledge_id)
        return None
    try:
        fm, body = yamlutil.loads(repo.read_bytes(*knowledge_path(knowledge_id)))
    except (ValueError, UnicodeDecodeError):
        raise errors.fail(ec.REPOSITORY_INCONSISTENT, "Knowledge file is unreadable.", id=knowledge_id)
    if fm.get("id") != knowledge_id:
        raise errors.fail(ec.REPOSITORY_INCONSISTENT, "Knowledge id does not match its path.", id=knowledge_id)
    return {
        "id": knowledge_id, "type": fm.get("type"), "title": fm.get("title"),
        "created_at": fm.get("created_at"), "updated_at": fm.get("updated_at"),
        "tags": fm.get("tags") or [], "evidence_refs": fm.get("evidence_refs") or [],
        "content": body.rstrip("\n"),
    }


def knowledge_ids(repo: Repository) -> list[str]:
    return sorted((n[:-3] for n in repo.list_names("knowledge") if n.endswith(".md")), key=ids.sort_key)


def load_knowledge_map(repo: Repository) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for kid in knowledge_ids(repo):
        try:
            out[kid] = load_knowledge(repo, kid)  # type: ignore[assignment]
        except errors.ToolError:
            continue
    return out


def save_knowledge(repo: Repository, k: dict[str, Any]) -> None:
    fm = {"id": k["id"], "type": k["type"], "title": k["title"], "created_at": k["created_at"],
          "updated_at": k["updated_at"], "tags": k.get("tags") or [], "evidence_refs": k.get("evidence_refs") or []}
    repo.write_bytes(*knowledge_path(k["id"]), data=yamlutil.dumps(fm, k["content"]))


def render_knowledge(k: dict[str, Any]) -> bytes:
    """Canonical bytes of a Knowledge object (used to compare before writing)."""
    fm = {"id": k["id"], "type": k["type"], "title": k["title"], "created_at": k["created_at"],
          "updated_at": k["updated_at"], "tags": k.get("tags") or [], "evidence_refs": k.get("evidence_refs") or []}
    return yamlutil.dumps(fm, k["content"])


# --- validity ----------------------------------------------------------------------
def evidence_validity(evidence: dict[str, Any], sources: dict[str, dict[str, Any]]) -> tuple[bool, list[dict[str, Any]]]:
    """An Evidence is referable when it is ACTIVE, structurally valid and its Source is ACTIVE."""
    problems: list[dict[str, Any]] = []
    if evidence.get("status") not in REFERABLE_STATES:
        problems.append({"code": "EVIDENCE_NOT_VALID", "message": "Evidence is not ACTIVE.", "details": {}})
    src = sources.get(evidence.get("source_ref"))
    if src is None:
        problems.append({"code": "EVIDENCE_NOT_VALID", "message": "Referenced Source does not exist.", "details": {}})
    elif src.get("status") not in REFERABLE_STATES:
        problems.append({"code": "EVIDENCE_NOT_VALID", "message": "Referenced Source is not ACTIVE.", "details": {}})
    return not problems, problems


def knowledge_validity(k: dict[str, Any], evidence_map: dict[str, dict[str, Any]], sources: dict[str, dict[str, Any]]) -> dict[str, Any]:
    errors_: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    deps: list[dict[str, Any]] = []
    refs = k.get("evidence_refs") or []
    if len(set(refs)) != len(refs):
        dups = sorted({r for r in refs if refs.count(r) > 1})
        errors_.append({"code": "KNOWLEDGE_INVALID", "message": "Duplicate evidence references.", "details": {"duplicates": dups}})
    for ref in refs:
        ev = evidence_map.get(ref)
        if ev is None:
            errors_.append({"code": "EVIDENCE_NOT_VALID", "message": "Referenced Evidence does not exist.", "details": {"evidence_id": ref}})
            deps.append({"object_type": "EVIDENCE", "object_id": ref, "status": "MISSING"})
            continue
        ok, problems = evidence_validity(ev, sources)
        if not ok:
            errors_.extend(problems)
        deps.append({"object_type": "EVIDENCE", "object_id": ref, "status": "ACTIVE" if ok else "INVALID"})
        src = sources.get(ev.get("source_ref"))
        deps.append({"object_type": "SOURCE", "object_id": ev.get("source_ref"), "status": "ACTIVE" if src and src.get("status") in REFERABLE_STATES else "INVALID"})
    return {"valid": not errors_, "errors": errors_, "warnings": warnings, "dependencies": deps}


def evidence_dependency_on_source(source_id: str, evidence_map: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in evidence_map.values() if e.get("source_ref") == source_id and e.get("status") in REFERABLE_STATES]


def knowledge_depending_on_evidence(evidence_id: str, knowledge_map: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    return [k for k in knowledge_map.values() if evidence_id in (k.get("evidence_refs") or [])]
