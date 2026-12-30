"""Minimal stdio MCP server exposing the Noema Tools (JSON-RPC 2.0, newline-delimited).

Methods: `initialize`, `tools/list`, `tools/call`. Every Tool result is the unified Envelope
serialised as JSON text; `isError` mirrors `success`. The server never touches `data/`
outside Tools and holds no business logic.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from runtime import DOMAIN_AGENT_VERSION
from runtime.logging import LogConfig, NonBlockingStderrSink
from runtime.repository import Repository
from runtime import config
from tools.base import Context, invoke, tool_definitions

PROTOCOL = "2024-11-05"


def handle(message: dict[str, Any], ctx: Context) -> dict[str, Any] | None:
    method = message.get("method")
    msg_id = message.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {
            "protocolVersion": PROTOCOL,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "noema", "version": DOMAIN_AGENT_VERSION},
        }}
    if method == "notifications/initialized" or method.startswith("notifications/"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": [
            {"name": d["name"], "description": d["description"], "inputSchema": d["input_schema"]} for d in tool_definitions()]}}
    if method == "tools/call":
        params = message.get("params") or {}
        result = invoke(params.get("name", ""), params.get("arguments") or {}, ctx)
        return {"jsonrpc": "2.0", "id": msg_id, "result": {
            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
            "isError": not result["success"],
        }}
    if msg_id is None:
        return None
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": "Method not found"}}


def _utf8(stream: Any) -> Any:
    """MCP stdio is UTF-8 by definition; the platform default (GBK on Windows) must not apply."""
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")
    return stream


def serve(stdin: Any = None, stdout: Any = None) -> None:
    stdin = _utf8(stdin or sys.stdin)
    stdout = _utf8(stdout or sys.stdout)
    ctx = Context(Repository(config.default_data_dir()), LogConfig(sink=NonBlockingStderrSink()))
    while True:
        try:
            line = stdin.readline()
        except UnicodeDecodeError:  # not UTF-8: answer, then let the rest of the line be rejected as JSON
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            if not line:
                return
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            else:
                response = handle(message, ctx)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()


if __name__ == "__main__":
    serve()
