"""Unified error type. Messages are for humans, details for agents/programs.

Never put stack traces, secrets or absolute internal paths into a ToolError.
"""

from __future__ import annotations

from typing import Any


class ToolError(Exception):
    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "details": self.details}


def fail(code: str, message: str, **details: Any) -> ToolError:
    return ToolError(code, message, details)


def internal_error(exc: BaseException) -> ToolError:
    """Wrap an unexpected exception without leaking internals."""
    return ToolError("INTERNAL_ERROR", "An unexpected internal error occurred.", {"exception_type": type(exc).__name__})


def storage_error(what: str) -> ToolError:
    return ToolError("STORAGE_ERROR", f"Storage failure while {what}.")
