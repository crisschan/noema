"""Tool framework: registry, unified Envelope, input/output validation, timeouts.

A Tool is the only unit of domain operation. Each Tool owns its input/output contract and
validates it itself; the Host and Prompts are never trusted to do so.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

from runtime import config, error_codes as ec, errors, schemas
from runtime.logging import LogConfig, Logger
from runtime.repository import Repository
from runtime.validation import schema_errors, validate, validator_for


def success(data: dict[str, Any], warnings: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"success": True, "data": data, "warnings": warnings or []}


def warning(code: str, message: str, **details: Any) -> dict[str, Any]:
    w: dict[str, Any] = {"code": code, "message": message}
    if details:
        w["details"] = details
    return w


def failure(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"success": False, "error": {"code": code, "message": message, "details": details or {}}}


class Context:
    """Execution context handed to every Tool: repository + logger."""

    def __init__(self, repo: Repository | None = None, log: LogConfig | None = None):
        self.repo = repo or Repository(config.default_data_dir())
        self.log = Logger(log)

    def audit(self, *args: Any, **kwargs: Any) -> None:
        self.log.audit(*args, **kwargs)


@dataclass(frozen=True)
class Tool:
    name: str
    handler: Callable[[Context, dict[str, Any]], dict[str, Any]]
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    timeout_seconds: float

    def invoke(self, ctx: Context, params: dict[str, Any]) -> dict[str, Any]:
        started = datetime.now()
        try:
            validate(params, self.input_schema)
            out = self.handler(ctx, params)
            data, warns = out if isinstance(out, tuple) else (out, [])
            if not schema_errors(data, self.output_schema):
                result = success(data, warns)
            else:
                raise errors.internal_error(TypeError("tool returned data that violates its output schema"))
        except errors.ToolError as exc:
            result = failure(exc.code, exc.message, exc.details)
        except Exception as exc:  # never leak internals
            result = failure(ec.INTERNAL_ERROR, "An unexpected internal error occurred.", {"exception_type": type(exc).__name__})
        try:
            _validate_envelope(result, self)
        except Exception:
            result = failure(ec.INTERNAL_ERROR, "An unexpected internal error occurred.", {"exception_type": "EnvelopeSchemaViolation"})
        ctx.log.execution(self.name, started, datetime.now(), result["success"], (result.get("error") or {}).get("code"))
        return result


REGISTRY: dict[str, Tool] = {}


def tool(name: str, timeout: float = config.TIMEOUTS["default_read"]) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def deco(fn: Callable[..., Any]) -> Callable[..., Any]:
        REGISTRY[name] = Tool(name, fn, schemas.INPUTS[name], schemas.OUTPUTS[name], timeout)
        return fn
    return deco


def run_with_timeout(tool: Tool, ctx: Context, params: dict[str, Any], timeout: float | None = None) -> dict[str, Any]:
    """Invoke a Tool; a handler exceeding its time limit yields OPERATION_TIMEOUT.

    The handler thread keeps the writer lock until it finishes, so a timed-out write
    blocks later writes instead of racing them. The result state must be verified.
    """
    limit = timeout or tool.timeout_seconds
    box: dict[str, Any] = {}

    def target() -> None:
        box["result"] = tool.invoke(ctx, params)

    worker = threading.Thread(target=target, name=f"tool-{tool.name}", daemon=True)
    worker.start()
    worker.join(limit)
    if worker.is_alive():
        return failure(ec.OPERATION_TIMEOUT, "Tool execution exceeded its time limit; the actual state must be verified before retrying.",
                       {"tool": tool.name, "timeout_seconds": limit})
    if "result" not in box:  # the worker died (e.g. process interruption); state must be verified
        return failure(ec.INTERNAL_ERROR, "Tool execution was interrupted; the actual state must be verified before retrying.", {"tool": tool.name})
    return box["result"]


def invoke(name: str, params: dict[str, Any], ctx: Context | None = None, timeout: float | None = None) -> dict[str, Any]:
    if name not in REGISTRY:
        return failure(ec.INVALID_ARGUMENT, "Unknown tool.", {"tool": name})
    return run_with_timeout(REGISTRY[name], ctx or Context(), params, timeout)


def tool_names() -> list[str]:
    return list(schemas.TOOL_NAMES)


def tool_definitions() -> list[dict[str, Any]]:
    """Host-neutral Tool binding descriptors (name, description, input schema)."""
    return [{"name": t.name, "description": (t.handler.__doc__ or "").strip(), "input_schema": t.input_schema}
            for t in (REGISTRY[n] for n in tool_names())]


def _validate_envelope(result: dict[str, Any], tool: Tool) -> None:
    if result["success"]:
        validator_for(schemas.ok(tool.output_schema)).validate(result)
    else:
        validator_for(schemas.FAILURE_ENVELOPE).validate(result)
