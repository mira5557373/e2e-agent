# e2e_agent/cdp/handlers.py
"""CDP tool handlers: screencast_start, screencast_stop, perf (spec section 6.3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from e2e_agent.cdp.session import ScreencastSession
from e2e_agent.cdp.types import ScreencastConfig
from e2e_agent.enums import ErrorKind, ToolGroup
from e2e_agent.tools.registry import ToolRegistry, tool_def
from e2e_agent.types import ToolResult

__all__ = ["register_cdp_screencast_tools"]


def register_cdp_screencast_tools(registry: ToolRegistry) -> dict[str, ScreencastSession]:
    """Register CDP screencast tools (P2) into a ToolRegistry."""
    sessions: dict[str, ScreencastSession] = {}

    @tool_def(
        "screencast_start",
        ToolGroup.CDP,
        timeout_s=30.0,
        description="Start CDP screencast capture for a browser page",
    )
    async def screencast_start(
        ctx: Any,
        *,
        page_id: str,
        quality: int = 60,
        max_fps: float = 2.0,
    ) -> ToolResult:
        if ctx.cdp_client is None:
            return ToolResult(
                ok=False,
                error="No CDP client available",
                error_kind=ErrorKind.INVALID,
            )
        if page_id in sessions:
            return ToolResult(
                ok=False,
                error=f"Screencast already active for {page_id}",
                error_kind=ErrorKind.INVALID,
            )

        artifact_dir = str(Path(ctx.project_root) / ".e2e-agent" / "screencast")
        config = ScreencastConfig(
            quality=quality,
            max_fps=max_fps,
            artifact_dir=artifact_dir,
        )
        session = ScreencastSession(
            client=ctx.cdp_client,
            config=config,
            bus=ctx.bus,
            page_id=page_id,
        )
        result = await session.start()
        if result.ok:
            sessions[page_id] = session
        return result

    @tool_def(
        "screencast_stop",
        ToolGroup.CDP,
        timeout_s=30.0,
        description="Stop CDP screencast capture for a browser page",
        read_only=True,
    )
    async def screencast_stop(ctx: Any, *, page_id: str) -> ToolResult:
        session = sessions.pop(page_id, None)
        if session is None:
            return ToolResult(
                ok=False,
                error=f"No active screencast for {page_id}",
                error_kind=ErrorKind.INVALID,
            )
        return await session.stop()

    @tool_def(
        "perf",
        ToolGroup.CDP,
        timeout_s=30.0,
        description="CDP performance metrics (stub)",
        read_only=True,
    )
    async def cdp_perf(ctx: Any) -> ToolResult:
        return ToolResult(
            ok=False,
            error="cdp.perf not yet implemented",
            error_kind=ErrorKind.UNKNOWN,
        )

    for fn in [screencast_start, screencast_stop, cdp_perf]:
        registry.register(fn._tool_def)
    return sessions
