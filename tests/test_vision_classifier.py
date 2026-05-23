"""Tests for vision escalation protocol."""

from e2e_agent.debugger.vision import (
    StubVisionClassifier,
    VisionClassifier,
    should_escalate_to_vision,
)
from e2e_agent.enums import FailureKind
from e2e_agent.types import ClassifiedFailure


def _make_classification(kind: FailureKind, confidence: float) -> ClassifiedFailure:
    return ClassifiedFailure(
        kind=kind,
        confidence=confidence,
        rationale="test",
        suggested_fix="none",
    )


# --- should_escalate_to_vision ---


def test_escalate_when_unknown():
    top = _make_classification(FailureKind.UNKNOWN, 0.0)
    assert should_escalate_to_vision(top) is True


def test_escalate_when_low_confidence():
    top = _make_classification(FailureKind.TIMING, 0.3)
    assert should_escalate_to_vision(top) is True


def test_escalate_at_threshold():
    top = _make_classification(FailureKind.TIMING, 0.5)
    assert should_escalate_to_vision(top) is False


def test_no_escalate_when_high_confidence():
    top = _make_classification(FailureKind.SELECTOR_NOT_FOUND, 0.9)
    assert should_escalate_to_vision(top) is False


def test_escalate_unknown_even_with_confidence():
    top = _make_classification(FailureKind.UNKNOWN, 0.8)
    assert should_escalate_to_vision(top) is True


# --- VisionClassifier protocol ---


def test_stub_is_vision_classifier():
    stub = StubVisionClassifier()
    assert isinstance(stub, VisionClassifier)


async def test_stub_returns_unknown_by_default():
    stub = StubVisionClassifier()
    result = await stub.classify(b"fake-screenshot-bytes", [])
    assert result.kind == FailureKind.UNKNOWN
    assert result.confidence == 0.0


async def test_stub_with_candidates():
    stub = StubVisionClassifier()
    candidates = [
        _make_classification(FailureKind.TIMING, 0.3),
        _make_classification(FailureKind.SELECTOR_NOT_FOUND, 0.2),
    ]
    result = await stub.classify(b"screenshot", candidates)
    assert result.kind == FailureKind.UNKNOWN


async def test_stub_with_fixed_response():
    fixed = _make_classification(FailureKind.AUTH_INVALID, 0.85)
    stub = StubVisionClassifier(fixed_response=fixed)
    result = await stub.classify(b"screenshot", [])
    assert result.kind == FailureKind.AUTH_INVALID
    assert result.confidence == 0.85


async def test_stub_tracks_call_count():
    stub = StubVisionClassifier()
    assert stub.call_count == 0
    await stub.classify(b"screenshot1", [])
    assert stub.call_count == 1
    await stub.classify(b"screenshot2", [])
    assert stub.call_count == 2
