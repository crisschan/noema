"""Shared fixtures and helpers for the Noema test suite."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import tools.candidate as cand
from runtime.logging import LogConfig
from runtime.repository import Repository
from tools.base import Context, invoke


class Crash(BaseException):
    """Simulates a process crash: bypasses the Tool error handling like a real interruption."""


class Crasher:
    """Arms fault injection: `crash_at(stage)` crashes at that stage, `clear()` disarms."""

    def __init__(self) -> None:
        self.stages: set[str] = set()

    def __call__(self, stage: str) -> None:
        self.stages.add(stage)

    def clear(self) -> None:
        self.stages.clear()

    def inject(self, stage: str) -> None:
        if stage in self.stages:
            raise Crash(stage)


@pytest.fixture
def crash_at() -> Crasher:
    crasher = Crasher()
    original = cand.FAULT_INJECTOR
    cand.FAULT_INJECTOR = crasher.inject
    yield crasher
    cand.FAULT_INJECTOR = original




class EventSink:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def __call__(self, event: dict[str, Any]) -> None:
        self.events.append(event)

    def of_type(self, log_type: str) -> list[dict[str, Any]]:
        return [e for e in self.events if e["log_type"] == log_type]


@pytest.fixture
def sink() -> EventSink:
    return EventSink()


@pytest.fixture
def ctx(tmp_path: Path, sink: EventSink) -> Context:
    return Context(Repository(tmp_path / "data"), LogConfig(sink=sink))


@pytest.fixture
def call(ctx: Context):
    def _call(name: str, params: dict[str, Any], expect: str | None = "ok"):
        result = invoke(name, params, ctx)
        if expect == "ok":
            assert result["success"], result
        elif expect is not None:
            assert not result["success"], result
            assert result["error"]["code"] == expect, result
        return result
    _call.ctx = ctx  # type: ignore[attr-defined]
    return _call


def make_file(tmp_path: Path, name: str = "in.md", content: str = "# Heading\n\nhello world\n", media: str = "text/markdown") -> dict[str, Any]:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return {"path": str(path), "original_filename": name, "media_type": media}


def create_source(call, tmp_path: Path, **overrides: Any) -> str:
    block = make_file(tmp_path, **overrides)
    return call("create_source", {"source_type": "file", "title": "Doc", "file": block})["data"]["source"]["id"]


def create_evidence(call, source_id: str, locator: dict[str, Any] | None = None) -> str:
    return call("create_evidence", {
        "source_ref": source_id, "evidence_type": "TEXT", "extraction_method": "EXTRACTED",
        "provenance": [{"content_type": "TEXT", "locator": locator or {"scheme": "MD_SECTION", "value": {"heading_path": ["Heading"]}}, "content": "hello world"}],
        "content": "Evidence body",
    })["data"]["evidence"]["id"]


def proposal(evidence_refs: list[str] | None = None, **overrides: Any) -> dict[str, Any]:
    base = {"type": "FACT", "title": "Atomic replace", "tags": ["repository"], "evidence_refs": evidence_refs or [], "content": "Knowledge uses atomic replace"}
    return {**base, **overrides}


def approve(call, params: dict[str, Any], decision: str = "APPROVE", review_expect: str | None = "ok") -> str:
    cid = call("create_candidate", params)["data"]["candidate"]["id"]
    call("submit_candidate_for_review", {"id": cid}, review_expect)
    if review_expect is None or review_expect == "ok":
        call("review_candidate", {"id": cid, "decision": decision, "comment": None})
    return cid


def commit_knowledge(call, **params: Any) -> tuple[str, str]:
    cid = approve(call, params)
    result = call("commit_candidate", {"id": cid})["data"]["result"]
    return cid, result["knowledge_id"]


def write_registry(ctx: Context, data: Any) -> None:
    (ctx.repo.root / "system" / "id_registry.json").write_text(json.dumps(data))
