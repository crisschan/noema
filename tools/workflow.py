"""Workflow Tools (9). A Workflow is a task execution record, not a workflow engine.

Tools only manage state; the Host Agent decides stages and transitions following the
Workflow Guidance. WAITING carries no reason enumeration — the reason lives with the Host.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from runtime import error_codes as ec, errors, ids
from runtime.clock import iso
from tools.base import Context, tool
from tools.common import batch_get

TERMINAL = ("COMPLETED", "FAILED", "ABORTED")
WORKFLOW_TYPES_FILE = Path(__file__).resolve().parent.parent / "domain" / "schemas" / "workflow-types.json"


def workflow_types() -> frozenset[str]:
    return frozenset(json.loads(WORKFLOW_TYPES_FILE.read_text(encoding="utf-8"))["types"])


def path_of(wid: str) -> tuple[str, ...]:
    return ("workflows", f"{wid}.json")


def load_workflow(ctx: Context, wid: str) -> dict[str, Any]:
    if not ctx.repo.exists(*path_of(wid)):
        raise errors.fail(ec.RESOURCE_NOT_FOUND, "Workflow not found.", id=wid)
    try:
        data = ctx.repo.read_json(*path_of(wid))
    except ValueError:
        raise errors.fail(ec.REPOSITORY_INCONSISTENT, "Workflow record is unreadable.", id=wid)
    if data.get("id") != wid:
        raise errors.fail(ec.REPOSITORY_INCONSISTENT, "Workflow id does not match its path.", id=wid)
    return data


def save_workflow(ctx: Context, w: dict[str, Any]) -> None:
    ctx.repo.write_json(*path_of(w["id"]), data=w)


KEYS = ("id", "type", "title", "description", "input", "status", "result", "failure",
        "created_at", "updated_at", "started_at", "completed_at")


def _object(w: dict[str, Any]) -> dict[str, Any]:
    return {k: w.get(k) for k in KEYS}


def _terminal_error(w: dict[str, Any]) -> errors.ToolError:
    return errors.fail(ec.WORKFLOW_TERMINAL_STATE, "Workflow is in an unrecoverable terminal state.", id=w["id"], status=w["status"])


def _transition(ctx: Context, wid: str, *, allowed: tuple[str, ...], idempotent: str,
                apply: Any = None) -> dict[str, Any]:
    """Shared state transition: idempotent on `idempotent`, allowed from `allowed`."""
    with ctx.repo.write():
        w = load_workflow(ctx, wid)
        if w["status"] == idempotent:
            return w
        if w["status"] in TERMINAL:
            raise _terminal_error(w)
        if w["status"] not in allowed:
            raise errors.fail(ec.INVALID_STATE, f"Workflow in state {w['status']} does not allow this operation.", id=wid, status=w["status"])
        before = w["status"]
        if apply:
            apply(w)
        else:
            w["status"] = idempotent
        w["updated_at"] = iso()
        if w["status"] in TERMINAL:
            w["completed_at"] = w["updated_at"]
        save_workflow(ctx, w)
        ctx.audit("WORKFLOW", wid, "transition", before, w["status"], at=w["updated_at"])
    return w


@tool("create_workflow")
def create_workflow(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Create a PENDING Workflow record of a V1-supported type."""
    if p["type"] not in workflow_types():
        raise errors.fail(ec.WORKFLOW_TYPE_UNSUPPORTED, "Workflow type is not supported.", type=p["type"], supported=sorted(workflow_types()))
    now = iso()
    with ctx.repo.write():
        w = {"id": ids.allocate(ctx.repo, "W"), "type": p["type"], "title": p["title"], "description": p.get("description"),
             "input": p["input"], "status": "PENDING", "result": None, "failure": None,
             "created_at": now, "updated_at": now, "started_at": None, "completed_at": None}
        save_workflow(ctx, w)
    ctx.audit("WORKFLOW", w["id"], "create_workflow", None, "PENDING", w["type"], at=now)
    return {"workflow": _object(w)}


def _start(w: dict[str, Any]) -> None:
    w["status"] = "RUNNING"
    if w["started_at"] is None:
        w["started_at"] = w["updated_at"]


@tool("start_workflow")
def start_workflow(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Move a PENDING Workflow to RUNNING (sets started_at once)."""
    return {"workflow": _object(_transition(ctx, p["id"], allowed=("PENDING",), idempotent="RUNNING", apply=_start))}


@tool("wait_workflow")
def wait_workflow(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Move a RUNNING Workflow to WAITING. The wait reason is managed by the Host."""
    return {"workflow": _object(_transition(ctx, p["id"], allowed=("RUNNING",), idempotent="WAITING"))}


@tool("resume_workflow")
def resume_workflow(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Move a WAITING Workflow back to RUNNING without resetting started_at."""
    return {"workflow": _object(_transition(ctx, p["id"], allowed=("WAITING",), idempotent="RUNNING"))}


@tool("complete_workflow")
def complete_workflow(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Move a RUNNING Workflow to COMPLETED with a result summary and candidate ids."""
    w = _transition(ctx, p["id"], allowed=("RUNNING",), idempotent="COMPLETED",
                    apply=lambda w: w.update(status="COMPLETED", result=p["result"]))
    return {"workflow": _object(w)}


@tool("fail_workflow")
def fail_workflow(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Move a RUNNING or WAITING Workflow to FAILED with a structured failure."""
    w = _transition(ctx, p["id"], allowed=("RUNNING", "WAITING"), idempotent="FAILED",
                    apply=lambda w: w.update(status="FAILED", failure=p["failure"], result=None))
    return {"workflow": _object(w)}


@tool("abort_workflow")
def abort_workflow(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Abort a PENDING, RUNNING or WAITING Workflow. Candidates already created are kept."""
    w = _transition(ctx, p["id"], allowed=("PENDING", "RUNNING", "WAITING"), idempotent="ABORTED")
    return {"workflow": _object(w)}


@tool("get_workflow")
def get_workflow(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Return a Workflow record."""
    return {"workflow": _object(load_workflow(ctx, p["id"]))}


@tool("get_workflow_batch")
def get_workflow_batch(ctx: Context, p: dict[str, Any]) -> dict[str, Any]:
    """Return up to 50 Workflows in input order; each item succeeds or fails independently."""
    return batch_get(p["ids"], lambda wid: _object(load_workflow(ctx, wid)))
