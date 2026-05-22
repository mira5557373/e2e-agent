"""ToolDef, ToolRegistry, tool_def decorator, and call_tool (spec section 6.1, 6.4)."""

from __future__ import annotations

import asyncio
import inspect
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from e2e_agent.enums import ErrorKind, ToolGroup
from e2e_agent.exceptions import PathPolicyViolation
from e2e_agent.types import ToolResult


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


async def call_tool(
    tool_def: ToolDef,
    ctx: Any,
    **kwargs: Any,
) -> ToolResult:
    """Invoke a tool with timeout enforcement and ToolResult wrapping (spec section 6.1)."""
    start = time.monotonic()
    cid = getattr(ctx, "correlation_id", "")
    try:
        raw = await asyncio.wait_for(
            _invoke(tool_def.handler, ctx, **kwargs),
            timeout=tool_def.timeout_s,
        )
        elapsed = int((time.monotonic() - start) * 1000)
        if isinstance(raw, ToolResult):
            raw.duration_ms = elapsed
            raw.correlation_id = cid
            raw.tool_version = tool_def.version
            return raw
        return ToolResult(
            ok=True,
            value=raw,
            duration_ms=elapsed,
            correlation_id=cid,
            tool_version=tool_def.version,
        )
    except TimeoutError:
        return ToolResult(
            ok=False,
            error=f"{tool_def.qualified_name} timed out after {tool_def.timeout_s}s",
            error_kind=ErrorKind.TIMEOUT,
            duration_ms=int((time.monotonic() - start) * 1000),
            correlation_id=cid,
            tool_version=tool_def.version,
        )
    except PathPolicyViolation as exc:
        return ToolResult(
            ok=False,
            error=str(exc),
            error_kind=ErrorKind.FORBIDDEN,
            duration_ms=int((time.monotonic() - start) * 1000),
            correlation_id=cid,
            tool_version=tool_def.version,
        )
    except Exception as exc:
        return ToolResult(
            ok=False,
            error=str(exc),
            error_kind=ErrorKind.UNKNOWN,
            duration_ms=int((time.monotonic() - start) * 1000),
            correlation_id=cid,
            tool_version=tool_def.version,
        )


async def _invoke(handler: Callable[..., Any], ctx: Any, **kwargs: Any) -> Any:
    # Sync handlers run on the event loop thread; wrap with run_in_executor when real I/O tools land.
    if inspect.iscoroutinefunction(handler):
        return await handler(ctx, **kwargs)
    return handler(ctx, **kwargs)
