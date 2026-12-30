"""Host-neutral Host Contract (neoma-spec 1.1.0 §4).

Seven contract areas: Capability, Asset Binding, Tool Binding, Context, Execution,
File Access, Interaction. Nothing here may contain Host-specific semantics.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


HOST_ID = "workbuddy-desktop-workbench"

REQUIRED = "REQUIRED"
OPTIONAL = "OPTIONAL"
CONDITIONAL = "CONDITIONAL"
SUPPORTED = "SUPPORTED"
UNSUPPORTED = "UNSUPPORTED"
UNVERIFIED = "UNVERIFIED"  # declared but not probed in this environment

# capability id -> level (V1 initial capability table, §4.2)
CAPABILITY_LEVELS: dict[str, str] = {
    "rules_loading": REQUIRED,
    "skills_loading_execution": REQUIRED,
    "tools_invocation": REQUIRED,
    "task_input_result_passing": REQUIRED,
    "repository_file_access": REQUIRED,
    "agent_planning_orchestration": REQUIRED,
    "repository_write_protection": REQUIRED,
    "cross_session_memory": OPTIONAL,
    "sub_agent_multi_agent": OPTIONAL,
    "native_skill_discovery": OPTIONAL,
    "native_approval_ui": OPTIONAL,
    "user_confirmation_authorization": CONDITIONAL,
    "multi_file_batch_input": CONDITIONAL,
    "background_async_execution": CONDITIONAL,
}

# Which contract area each capability belongs to.
CAPABILITY_AREA: dict[str, str] = {
    "rules_loading": "asset_binding", "skills_loading_execution": "asset_binding",
    "tools_invocation": "tool_binding", "task_input_result_passing": "context",
    "repository_file_access": "file_access", "agent_planning_orchestration": "execution",
    "repository_write_protection": "file_access", "cross_session_memory": "context",
    "sub_agent_multi_agent": "execution", "native_skill_discovery": "asset_binding",
    "native_approval_ui": "interaction", "user_confirmation_authorization": "interaction",
    "multi_file_batch_input": "context", "background_async_execution": "execution",
}

# Conditional capabilities that gate specific operations.
CONDITIONAL_GATES: dict[str, tuple[str, ...]] = {
    "user_confirmation_authorization": ("delete_source", "delete_evidence", "review_candidate", "commit_candidate"),
    "multi_file_batch_input": ("create_source", "create_evidence"),
    "background_async_execution": (),
}

MANIFEST_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object", "additionalProperties": False,
    "required": ["host_id", "adapter_version", "domain_agent_version", "capabilities", "asset_binding",
                 "tool_binding", "context", "execution", "file_access", "interaction",
                 "unsupported_capabilities", "limitations"],
    "properties": {
        "host_id": {"type": "string", "minLength": 1},
        "adapter_version": {"type": "string", "minLength": 1},
        "domain_agent_version": {"type": "string", "minLength": 1},
        "capabilities": {
            "type": "object", "additionalProperties": False,
            "required": list(CAPABILITY_LEVELS),
            "properties": {k: {"type": "string", "enum": [SUPPORTED, UNSUPPORTED, UNVERIFIED]} for k in CAPABILITY_LEVELS},
        },
        "asset_binding": {"type": "string", "minLength": 1},
        "tool_binding": {"type": "string", "minLength": 1},
        "context": {"type": "string", "minLength": 1},
        "execution": {"type": "string", "minLength": 1},
        "file_access": {"type": "string", "minLength": 1},
        "repository_write_protection": {"type": "string", "minLength": 1},
        "interaction": {"type": "string", "minLength": 1},
        "unsupported_capabilities": {"type": "array", "items": {"type": "string"}},
        "limitations": {"type": "array", "items": {"type": "string"}},
        "probes": {"type": "array", "items": {"type": "object"}},
    },
}


def validate_manifest(manifest: dict[str, Any]) -> list[dict[str, str]]:
    from runtime.validation import schema_errors
    return schema_errors(manifest, MANIFEST_SCHEMA)


class ConformanceError(Exception):
    pass


def manifest_is_qualified(manifest: dict[str, Any]) -> list[str]:
    """Return the list of disqualifying problems (empty = qualified)."""
    problems = validate_manifest(manifest)
    if problems:
        return [f"manifest schema: {p['message']}" for p in problems]
    for cap, level in CAPABILITY_LEVELS.items():
        status = manifest["capabilities"][cap]
        if level == REQUIRED and status != SUPPORTED:
            problems.append(f"required capability {cap} is {status}")
        if status == UNSUPPORTED:
            continue  # conditional gaps are handled by gating; optional gaps are reported
        if status == UNVERIFIED and level == REQUIRED:
            problems.append(f"required capability {cap} is only UNVERIFIED")
    return problems


class Adapter(ABC):
    """Minimal Host-neutral adapter interface. Adapters map mechanisms only, never business logic."""

    host_id: str = "unknown"
    adapter_version: str = "0.0.0"

    @abstractmethod
    def manifest(self) -> dict[str, Any]: ...

    @abstractmethod
    def load_asset(self, relpath: str) -> bytes: ...

    @abstractmethod
    def asset_names(self) -> list[str]: ...

    @abstractmethod
    def tool_descriptors(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    def invoke_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]: ...

    def operation_allowed(self, tool: str) -> bool:
        """Gated (Conditional) operations must be refused until the Host confirms the capability."""
        return True

    # Note: adapters MUST NOT define any repository write method (checked by conformance via hasattr).

