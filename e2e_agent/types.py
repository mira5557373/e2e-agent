"""Shared types: ToolResult, subagent contracts, component types.

Internal contracts are dataclasses (no runtime validation needed; built by code).
User-facing config types (ProjectConfig) live in config.py and use pydantic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from e2e_agent.enums import ErrorKind

T = TypeVar("T")


@dataclass
class ToolResult(Generic[T]):
    """Uniform envelope returned by every @tool (spec §6.1)."""

    ok: bool
    value: T | None = None
    error: str | None = None
    error_kind: ErrorKind | None = None
    warnings: list[str] = field(default_factory=list)
    duration_ms: int = 0
    correlation_id: str = ""
    tool_version: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)
