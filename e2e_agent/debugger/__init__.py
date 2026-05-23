"""Debugger subagent: makes DraftSpecs reliably green or abandons with diagnostics (spec section 5.3)."""

from e2e_agent.debugger.classifier import classify, extract_signals
from e2e_agent.debugger.flake import run_flake_check
from e2e_agent.debugger.observe import observe_fix
from e2e_agent.debugger.progress import has_progressed, is_infinite_loop
from e2e_agent.debugger.proposer import propose_fix
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import (
    DebuggerConfig,
    DebuggerResult,
    FixProposal,
    FlakeResult,
    IterationRecord,
    RunResult,
)
from e2e_agent.debugger.vision import (
    VISION_CONFIDENCE_THRESHOLD,
    StubVisionClassifier,
    VisionClassifier,
    should_escalate_to_vision,
)

__all__ = [
    "VISION_CONFIDENCE_THRESHOLD",
    "DebuggerConfig",
    "DebuggerResult",
    "DebuggerSession",
    "FixProposal",
    "FlakeResult",
    "IterationRecord",
    "RunResult",
    "StubVisionClassifier",
    "VisionClassifier",
    "classify",
    "extract_signals",
    "has_progressed",
    "is_infinite_loop",
    "observe_fix",
    "propose_fix",
    "run_flake_check",
    "should_escalate_to_vision",
]
