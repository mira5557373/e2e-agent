"""ToolDef, ToolRegistry, tool_def decorator, and call_tool (spec section 6.1, 6.4)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from e2e_agent.enums import ToolGroup


@dataclass
class ToolDef:
    """Metadata for a single registered tool."""

    name: str
    group: ToolGroup
    handler: Callable[..., Any]
    version: int = 1
    timeout_s: float = 5.0
    description: str = ""
    read_only: bool = False

    @property
    def qualified_name(self) -> str:
        return f"{self.group}.{self.name}"
