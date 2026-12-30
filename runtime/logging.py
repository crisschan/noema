"""Structured Execution / Audit log events.

- Both logs are on by default and can be switched off independently (or together).
- Noema never manages log files, rotation or retention: events are handed to an external
  `sink` callable. The default sink writes JSON lines to stderr, which the Host/deployment
  environment owns. Disabling a log never blocks a business operation.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

from runtime import config

Sink = Callable[[dict[str, Any]], None]


def stderr_sink(event: dict[str, Any]) -> None:
    try:
        sys.stderr.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
        sys.stderr.flush()
    except (OSError, ValueError):
        pass


class NonBlockingStderrSink:
    """Sink over a stderr descriptor that can never stall the process.

    `stderr_sink` is a blocking write: when the launcher connects stderr to a pipe and never
    reads it, the pipe buffer fills and every log event blocks until the launcher's read timeout
    fires, although the operation itself has already reached disk. This sink marks the
    descriptor non-blocking, so a full pipe drops the event instead. A dropped line is followed
    by a newline so that the next event is never merged into a partial one.
    """

    def __init__(self, fd: int = 2):
        self._fd = fd
        self._truncated = False
        try:
            os.set_blocking(fd, False)
        except (OSError, ValueError):
            pass  # descriptor that cannot be switched keeps blocking semantics

    def __call__(self, event: dict[str, Any]) -> None:
        line = json.dumps(event, ensure_ascii=False, default=str)
        data = (f"\n{line}\n" if self._truncated else f"{line}\n").encode()
        try:
            while data:
                data = data[os.write(self._fd, data):]
        except OSError:
            self._truncated = bool(data)
            return
        self._truncated = False


@dataclass
class LogConfig:
    execution: bool = config.LOG_EXECUTION_DEFAULT
    audit: bool = config.LOG_AUDIT_DEFAULT
    sink: Sink | None = None


class Logger:
    def __init__(self, cfg: LogConfig | None = None):
        self.cfg = cfg or LogConfig()

    @property
    def _sink(self) -> Sink:
        return self.cfg.sink or stderr_sink

    def _emit(self, log_type: str, event: dict[str, Any]) -> None:
        try:
            self._sink({"log_type": log_type, **event})
        except Exception:
            pass  # logging must never break business operations

    def execution(self, tool: str, started_at: datetime, ended_at: datetime, success: bool, error_code: str | None) -> None:
        if not self.cfg.execution:
            return
        self._emit("EXECUTION", {
            "tool": tool, "started_at": started_at.isoformat(), "ended_at": ended_at.isoformat(),
            "duration_ms": int((ended_at - started_at).total_seconds() * 1000),
            "success": success, "error_code": error_code,
        })

    def audit(self, object_type: str, object_id: str | None, operation: str,
              before: Any = None, after: Any = None, summary: str | None = None,
              candidate_id: str | None = None, at: str | None = None) -> None:
        if not self.cfg.audit:
            return
        self._emit("AUDIT", {
            "object_type": object_type, "object_id": object_id, "operation": operation,
            "before_status": before, "after_status": after, "summary": summary,
            "candidate_id": candidate_id, "at": at,
        })
