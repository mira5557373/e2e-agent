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


class ToolRegistry:
    """Central registry of tool definitions (spec section 6.4)."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDef] = {}

    def register(self, tool_def: ToolDef) -> None:
        qn = tool_def.qualified_name
        if qn in self._tools:
            raise ValueError(f"tool already registered: {qn}")
        self._tools[qn] = tool_def

    def get(self, qualified_name: str) -> ToolDef:
        try:
            return self._tools[qualified_name]
        except KeyError:
            raise KeyError(f"tool not found: {qualified_name}") from None

    def list_group(self, group: ToolGroup) -> list[ToolDef]:
        return [t for t in self._tools.values() if t.group == group]

    def list_all(self) -> list[ToolDef]:
        return list(self._tools.values())


def tool_def(
    name: str,
    group: ToolGroup,
    *,
    version: int = 1,
    timeout_s: float = 5.0,
    description: str = "",
    read_only: bool = False,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator that attaches ToolDef metadata to a function."""

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        fn._tool_def = ToolDef(  # type: ignore[attr-defined]
            name=name,
            group=group,
            handler=fn,
            version=version,
            timeout_s=timeout_s,
            description=description,
            read_only=read_only,
        )
        return fn

    return decorator
