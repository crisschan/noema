"""Envelope, Warning, timeout, logging and output-safety tests."""

from __future__ import annotations

import json
import time
from pathlib import Path


from runtime import error_codes as ec
from runtime.logging import LogConfig
from runtime.repository import Repository
from tools.base import Context, Tool, invoke, run_with_timeout


def test_success_and_failure_envelope_shapes(call, tmp_path):
    r = call("get_source", {"id": "S-999999"}, "RESOURCE_NOT_FOUND")
    assert set(r) == {"success", "error"} and set(r["error"]) == {"code", "message", "details"} and r["success"] is False
    r = call("create_source", {"source_type": "text", "title": "t", "text": {"content": "x"}})
    assert set(r) == {"success", "data", "warnings"} and r["warnings"] == [] and r["success"] is True
    call("create_source", {"source_type": "text", "title": "  ", "text": {"content": "x"}}, "INVALID_ARGUMENT")


def test_schema_violations_are_invalid_argument_with_paths(call):
    r = call("create_source", {"source_type": "text", "title": "t", "text": {"content": 1}, "extra": 1}, "INVALID_ARGUMENT")
    paths = {e["path"] for e in r["error"]["details"]["errors"]}
    assert "/text/content" in paths and "/" in paths  # unknown top-level field is reported at the root
    r = call("get_source", {"id": "K-000001"}, "INVALID_ARGUMENT")  # wrong prefix
    assert any("id" in e["path"] for e in r["error"]["details"]["errors"])


def test_unknown_tool_and_bad_arguments(call):
    r = invoke("not_a_tool", {}, Context(Repository(Path("."))))
    assert r["error"]["code"] == "INVALID_ARGUMENT"


def test_errors_never_leak_stack_or_absolute_paths(call, ctx, tmp_path):
    secret = str(tmp_path / "very" / "private" / "file.txt")
    r = call("create_source", {"source_type": "file", "title": "t", "file": {"path": secret, "original_filename": "f", "media_type": "text/plain"}}, "SOURCE_FILE_NOT_FOUND")
    assert secret not in json.dumps(r)
    assert "Traceback" not in json.dumps(r)
    (ctx.repo.root / "sources" / "S-000001").mkdir()
    (ctx.repo.root / "sources" / "S-000001" / "source.yaml").write_text("id: S-999999")
    r = call("get_source", {"id": "S-000001"}, "REPOSITORY_INCONSISTENT")
    assert str(ctx.repo.root) not in json.dumps(r)


def test_tool_timeout_returns_operation_timeout(call, ctx):
    def slow_handler(c, p):
        time.sleep(0.5)
        return {"ok": True}

    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False}
    slow = Tool("slow_tool", slow_handler, {"type": "object"}, schema, 0.05)
    r = run_with_timeout(slow, ctx, {})
    assert r["success"] is False and r["error"]["code"] == ec.OPERATION_TIMEOUT
    assert "verified" in r["error"]["message"]


def test_logs_default_on_independent_off_and_all_off(tmp_path):
    class Sink:
        def __init__(self) -> None:
            self.events = []

        def __call__(self, e) -> None:
            self.events.append(e)

    def run(cfg: LogConfig) -> list[dict]:
        sink = Sink()
        ctx = Context(Repository(tmp_path / "data"), LogConfig(execution=cfg.execution, audit=cfg.audit, sink=sink))
        invoke("get_source", {"id": "S-999999"}, ctx)
        invoke("create_source", {"source_type": "text", "title": "t", "text": {"content": "x"}}, ctx)
        return sink.events

    both = run(LogConfig())
    assert {e["log_type"] for e in both} == {"EXECUTION", "AUDIT"}
    assert both[0]["log_type"] == "EXECUTION" and both[0]["success"] is False
    assert {e["log_type"] for e in run(LogConfig(execution=True, audit=False))} == {"EXECUTION"}
    writes = run(LogConfig(execution=False, audit=True))
    assert {e["log_type"] for e in writes} == {"AUDIT"}
    assert all("conversation" not in e and "reasoning" not in e for e in writes)
    assert run(LogConfig(execution=False, audit=False)) == []
    assert not list((tmp_path / "data").rglob("*.log"))  # no log files in the repository


def test_default_sink_is_stderr_not_a_file(tmp_path, capsys):
    ctx = Context(Repository(tmp_path / "data"), LogConfig())
    invoke("get_source", {"id": "S-999999"}, ctx)
    assert '"log_type": "EXECUTION"' in capsys.readouterr().err
    assert not list((tmp_path / "data").rglob("*.log"))


def test_audit_events_for_state_changes(call, sink):
    call("create_source", {"source_type": "text", "title": "t", "text": {"content": "x"}})
    audits = sink.of_type("AUDIT")
    assert audits[-1]["object_type"] == "SOURCE" and audits[-1]["after_status"] == "ACTIVE"
    execs = sink.of_type("EXECUTION")
    assert execs[-1]["tool"] == "create_source" and "duration_ms" in execs[-1]


def test_broken_logger_never_blocks_business(tmp_path):
    def boom(e):
        raise RuntimeError("logger down")
    ctx = Context(Repository(tmp_path / "data"), LogConfig(sink=boom))
    assert invoke("create_source", {"source_type": "text", "title": "t", "text": {"content": "x"}}, ctx)["success"]


def test_no_llm_or_database_dependencies():
    import tomllib
    data = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text())
    deps = " ".join(data["project"]["dependencies"]).lower()
    for forbidden in ("openai", "anthropic", "sqlite", "faiss", "jieba", "langchain", "transformers", "requests", "httpx"):
        assert forbidden not in deps, forbidden
    assert "pyyaml" in deps and "jsonschema" in deps
