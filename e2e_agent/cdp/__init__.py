"""CDP screencast: local capture of browser frames (spec section 6.3, 12 Phase 2)."""

from e2e_agent.cdp.frames import FrameBuffer
from e2e_agent.cdp.handlers import register_cdp_screencast_tools
from e2e_agent.cdp.session import ScreencastSession
from e2e_agent.cdp.types import (
    CdpClient,
    ScreencastConfig,
    ScreencastStartResult,
    ScreencastStopResult,
)

__all__ = [
    "CdpClient",
    "FrameBuffer",
    "ScreencastConfig",
    "ScreencastSession",
    "ScreencastStartResult",
    "ScreencastStopResult",
    "register_cdp_screencast_tools",
]
