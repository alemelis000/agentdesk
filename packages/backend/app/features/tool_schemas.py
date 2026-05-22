"""
Pydantic v2 input validation for MCP tool arguments.

Usage:
    from app.features.tool_schemas import validate_tool_input, ToolInputError

    try:
        args = validate_tool_input("execute_command", raw_arguments)
    except ToolInputError as e:
        return [TextContent(type="text", text=json.dumps({"error": str(e)}))]

All models use ``extra='allow'`` so unknown fields are forwarded to the
handler unchanged — only the explicitly declared fields are validated.
"""

from __future__ import annotations

import logging
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

logger = logging.getLogger(__name__)


# ── Exception ─────────────────────────────────────────────────────────────────


class ToolInputError(ValueError):
    """Raised when MCP tool arguments fail Pydantic validation."""


# ── Shared model config ───────────────────────────────────────────────────────

_extra_allow = ConfigDict(extra="allow")


# ── Input models ──────────────────────────────────────────────────────────────


class ExecuteCommandInput(BaseModel):
    model_config = _extra_allow

    command: str
    timeout: int = 30
    workdir: str | None = None
    auto_screenshot: bool = True


class ReadWriteFileInput(BaseModel):
    model_config = _extra_allow

    path: str
    action: Literal["read", "write", "list", "delete", "exists"]
    content: str | None = None


class ViewBrowserInput(BaseModel):
    model_config = _extra_allow

    action: str = "screenshot"
    url: str | None = None
    selector: str | None = None
    text: str | None = None
    key: str | None = None
    value: str | None = None
    x: float | None = None
    y: float | None = None
    scroll_y: int = 600
    timeout_ms: int = 10000
    full_page: bool = True
    record_observation: bool = True


class AssertGoalInput(BaseModel):
    model_config = _extra_allow

    goal: str
    url: str | None = None
    selector: str | None = None
    contains_text: str | None = None
    js_expression: str | None = None
    url_contains: str | None = None


class AgentMemoryInput(BaseModel):
    model_config = _extra_allow

    action: Literal["set", "get", "delete", "list", "append", "clear"]
    key: str | None = None
    value: Any = None
    ttl: int | None = None
    prefix: str | None = None
    max_length: int = 100


class RunTestsInput(BaseModel):
    model_config = _extra_allow

    framework: str = "auto"
    pattern: str | None = None
    timeout: int = 120


class DiffWorkspaceInput(BaseModel):
    model_config = _extra_allow

    base: str = "HEAD"
    staged: bool = False
    path_filter: str | None = None


class ManageCassettesInput(BaseModel):
    model_config = _extra_allow

    action: Literal[
        "list",
        "delete",
        "clear",
        "stats",
        "enable_record",
        "disable_record",
        "enable_replay",
        "disable_replay",
    ]
    cassette_id: str | None = None
    service: str | None = None


class WaitForEventInput(BaseModel):
    model_config = _extra_allow

    name: str
    timeout: float = 30.0


class ConfigureMockScenarioInput(BaseModel):
    model_config = _extra_allow

    action: Literal["enable", "disable", "set_scenario", "status"]
    scenario: str | None = None
    custom_bodies: dict | None = None


# ── Registry ──────────────────────────────────────────────────────────────────

_REGISTRY: dict[str, type[BaseModel]] = {
    "execute_command": ExecuteCommandInput,
    "read_write_file": ReadWriteFileInput,
    "view_browser_state": ViewBrowserInput,
    "assert_goal": AssertGoalInput,
    "agent_memory": AgentMemoryInput,
    "run_tests": RunTestsInput,
    "diff_workspace": DiffWorkspaceInput,
    "manage_cassettes": ManageCassettesInput,
    "wait_for_event": WaitForEventInput,
    "configure_mock_scenario": ConfigureMockScenarioInput,
}


# ── Public helper ─────────────────────────────────────────────────────────────


def validate_tool_input(tool_name: str, arguments: dict) -> dict:
    """Validate *arguments* against the registered schema for *tool_name*.

    - If no schema is registered for *tool_name*, the arguments are returned
      unchanged (passthrough).
    - On success, returns ``model.model_dump(exclude_none=True)`` so that
      handler code always receives a clean, typed dict.
    - On failure, raises :class:`ToolInputError` with a human-readable
      message that lists every invalid field and why it was rejected.
    """
    model_cls = _REGISTRY.get(tool_name)
    if model_cls is None:
        logger.debug("tool_schema_passthrough tool=%s", tool_name)
        return arguments

    try:
        validated = model_cls(**arguments)
        return validated.model_dump(exclude_none=True)
    except ValidationError as exc:
        parts: list[str] = []
        for error in exc.errors():
            loc = ".".join(str(segment) for segment in error["loc"]) or "(root)"
            msg = error["msg"]
            parts.append(f"  - {loc}: {msg}")
        human_msg = (
            f"Invalid arguments for tool '{tool_name}':\n" + "\n".join(parts)
        )
        logger.debug("tool_schema_error tool=%s errors=%d", tool_name, len(parts))
        raise ToolInputError(human_msg) from exc
