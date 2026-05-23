"""Vision escalation protocol for low-confidence failure classification (spec section 4.4).

When the regex-based classifier returns low confidence (<0.5) or kind=UNKNOWN,
the Debugger escalates to a single vision classify call. This module defines the
protocol and a stub implementation. The real implementation will call Claude Sonnet 4.6
with a screenshot + candidate labels.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from e2e_agent.enums import FailureKind
from e2e_agent.types import ClassifiedFailure

VISION_CONFIDENCE_THRESHOLD = 0.5


def should_escalate_to_vision(top: ClassifiedFailure) -> bool:
    """Return True if the classification should be escalated to vision."""
    if top.kind == FailureKind.UNKNOWN:
        return True
    return top.confidence < VISION_CONFIDENCE_THRESHOLD


class VisionClassifier(ABC):
    """Protocol for vision-based failure classification."""

    @abstractmethod
    async def classify(
        self,
        screenshot: bytes,
        candidates: list[ClassifiedFailure],
    ) -> ClassifiedFailure:
        """Classify a failure using a screenshot and candidate labels."""


class StubVisionClassifier(VisionClassifier):
    """Test stub that returns UNKNOWN or a fixed response."""

    def __init__(self, fixed_response: ClassifiedFailure | None = None) -> None:
        self._fixed_response = fixed_response
        self.call_count = 0

    async def classify(
        self,
        screenshot: bytes,
        candidates: list[ClassifiedFailure],
    ) -> ClassifiedFailure:
        self.call_count += 1
        if self._fixed_response is not None:
            return self._fixed_response
        return ClassifiedFailure(
            kind=FailureKind.UNKNOWN,
            confidence=0.0,
            rationale="vision stub: no real model available",
            suggested_fix="escalate_human",
        )
