"""Repository-level diagnostics (read-only). Nothing here repairs, rebuilds or changes state."""

from __future__ import annotations

from typing import Any

from runtime import error_codes as ec, ids, indexing, validity as v
from runtime.repository import Repository


def repository_diagnostics(repo: Repository) -> dict[str, Any]:
    """Cover ID Registry, object files, reference chains, deletion records, index and unfinished commits."""
    findings: list[dict[str, Any]] = []

    def add(severity: str, code: str, message: str, **details: Any) -> None:
        findings.append({"severity": severity, "code": code, "message": message, "details": details})

    # ID Registry
    registry_ok = True
    try:
        last = ids.read_registry(repo)
        highest = {p: 0 for p in ids.PREFIXES}
        for d in repo.list_dirs("sources"):
            if ids.is_id(d.name):
                highest["S"] = max(highest["S"], ids.number(d.name))
        for kind, prefix in (("evidence", "E"), ("knowledge", "K"), ("candidates", "C"), ("workflows", "W")):
            for name in repo.list_names(kind):
                if ids.is_id(name.rsplit(".", 1)[0]):
                    highest[prefix] = max(highest[prefix], ids.number(name.rsplit(".", 1)[0]))
        for kind, prefix in (("sources", "S"), ("evidence", "E"), ("knowledge", "K")):
            for name in repo.list_names("system", "deletion_records", kind):
                if ids.is_id(name.rsplit(".", 1)[0]):
                    highest[prefix] = max(highest[prefix], ids.number(name.rsplit(".", 1)[0]))
        for prefix, top in highest.items():
            if last[prefix] < top:
                registry_ok = False
                add("ERROR", ec.ID_REGISTRY_CORRUPTED, "ID Registry counter is below an existing object.", namespace=prefix, counter=last[prefix], highest=top)
    except Exception:
        registry_ok = False
        add("ERROR", ec.ID_REGISTRY_CORRUPTED, "ID Registry is unreadable or invalid.")

    # Object files
    sources = v.load_sources(repo)
    evidence = v.load_evidence_map(repo)
    knowledge = v.load_knowledge_map(repo)
    counts = {"sources": len(sources), "evidence": len(evidence), "knowledge": len(knowledge)}
    for d in repo.list_dirs("sources"):
        if d.name not in sources:
            add("ERROR", ec.REPOSITORY_INCONSISTENT, "Source directory has unreadable or missing metadata.", id=d.name)
    for name in repo.list_names("evidence"):
        if name[:-3] not in evidence:
            add("ERROR", ec.REPOSITORY_INCONSISTENT, "Evidence file is unreadable.", file=name)
    for kid in v.knowledge_ids(repo):
        if kid not in knowledge:
            add("ERROR", ec.REPOSITORY_INCONSISTENT, "Knowledge file is unreadable.", id=kid)
    for kind in ("candidates", "workflows"):
        for name in repo.list_names(kind):
            try:
                repo.read_json(kind, name)
            except ValueError:
                add("ERROR", ec.REPOSITORY_INCONSISTENT, f"{kind[:-1]} record is unreadable.", file=name)

    # Reference chains
    for ev in evidence.values():
        src = sources.get(ev.get("source_ref"))
        if src is None:
            add("ERROR", ec.EVIDENCE_NOT_VALID, "Evidence references a missing Source.", id=ev["id"])
        for ref in ev.get("provenance") or []:
            if not isinstance(ref.get("locator"), dict):
                add("ERROR", ec.EVIDENCE_INVALID, "Evidence has a malformed locator.", id=ev["id"])
    invalid_knowledge = 0
    for kid, k in knowledge.items():
        if not v.knowledge_validity(k, evidence, sources)["valid"]:
            invalid_knowledge += 1
            add("WARNING", ec.KNOWLEDGE_INVALID, "Knowledge is currently invalid.", id=kid)

    # Deletion records
    for kind, objects in (("sources", sources), ("evidence", evidence)):
        for oid, obj in objects.items():
            record = v.load_deletion_record(repo, kind, oid)
            if obj.get("status") == "DELETED" and record is None:
                add("ERROR", ec.DELETION_RECORD_CONFLICT, "Object is DELETED without a deletion record.", id=oid)
            if obj.get("status") != "DELETED" and record is not None:
                add("ERROR", ec.DELETION_RECORD_CONFLICT, "Deletion record exists for a non-deleted object.", id=oid)
    for name in repo.list_names("system", "deletion_records", "knowledge"):
        kid = name.rsplit(".", 1)[0]
        if kid in knowledge:
            add("ERROR", ec.DELETION_RECORD_CONFLICT, "Deleted Knowledge still has a file.", id=kid)

    # Index
    if indexing.exists(repo):
        fresh = indexing.load(repo) is not None
        if not fresh:
            add("WARNING", ec.INDEX_UNAVAILABLE, "Index is stale or corrupt; search falls back to scanning and the index can be rebuilt.")

    # Unfinished commits (diagnosed only, never resumed automatically)
    unfinished = 0
    for name in repo.list_names("candidates"):
        try:
            c = repo.read_json("candidates", name)
        except ValueError:
            continue
        commit = c.get("commit") or {}
        if c.get("status") in ("APPROVED", "COMMIT_FAILED") and commit.get("phase") in ("PREPARING", "WRITING", "VERIFYING"):
            unfinished += 1
            add("WARNING", ec.RECOVERY_REQUIRED, "Commit was interrupted; inspect the candidate and retry commit_candidate after fixing the environment.",
                id=c.get("id"), phase=commit.get("phase"))

    errors_ = sum(1 for f in findings if f["severity"] == "ERROR")
    warnings_ = sum(1 for f in findings if f["severity"] == "WARNING")
    return {
        "valid": errors_ == 0, "summary": {"errors": errors_, "warnings": warnings_, "valid": errors_ == 0},
        "counts": counts, "invalid_knowledge": invalid_knowledge, "unfinished_commits": unfinished,
        "id_registry_ok": registry_ok, "index": {"exists": indexing.exists(repo), "fresh": indexing.load(repo) is not None} if indexing.exists(repo) else None,
        "diagnostics": findings,
    }
