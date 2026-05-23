"""Failure classifier: regex signal extraction + confidence scoring (spec section 4.4).

Phase 1 scope: 6 classes (selector_not_found, selector_ambiguous, timing, timeout,
assertion_mismatch, app_error). No vision escalation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import FailureKind


@dataclass(frozen=True)
class Signal:
    kind: FailureKind
    pattern: str
    weight: float


SIGNALS: tuple[Signal, ...] = (
    Signal(FailureKind.SELECTOR_NOT_FOUND, r"locator resolved to 0 elements", 0.90),
    Signal(FailureKind.SELECTOR_NOT_FOUND, r"waiting for locator", 0.60),
    Signal(FailureKind.SELECTOR_NOT_FOUND, r"No element found", 0.80),
    Signal(FailureKind.SELECTOR_AMBIGUOUS, r"strict mode violation", 0.95),
    Signal(FailureKind.SELECTOR_AMBIGUOUS, r"resolved to \d+ elements", 0.85),
    Signal(FailureKind.TIMING, r"not yet attached to the DOM", 0.85),
    Signal(FailureKind.TIMING, r"element is not visible", 0.70),
    Signal(FailureKind.TIMING, r"waiting for element to be stable", 0.80),
    Signal(FailureKind.TIMING, r"element is detached from the DOM", 0.80),
    Signal(FailureKind.TIMEOUT, r"Test timeout of \d+ms exceeded", 0.95),
    Signal(FailureKind.TIMEOUT, r"Timeout \d+ms exceeded", 0.85),
    Signal(FailureKind.ASSERTION_MISMATCH, r"expect\(received\)\.to", 0.90),
    Signal(FailureKind.ASSERTION_MISMATCH, r"Expected:.*Received:", 0.85),
    Signal(FailureKind.ASSERTION_MISMATCH, r"AssertionError", 0.80),
    Signal(FailureKind.APP_ERROR, r"page\.on\(['\"]pageerror['\"]\)", 0.90),
    Signal(FailureKind.APP_ERROR, r"Uncaught", 0.70),
    Signal(FailureKind.APP_ERROR, r"500 Internal Server Error", 0.85),
    Signal(FailureKind.APP_ERROR, r"unhandledrejection", 0.80),
)


def extract_signals(run: RunResult) -> dict[FailureKind, float]:
    """Match signals against run output and return per-kind confidence scores.

    Confidence per kind = 1 - product(1 - weight) for all matched signals of that kind.
    This gives cumulative confidence: multiple weak signals produce higher confidence.
    """
    text = run.stdout + "\n" + run.stderr
    matched: dict[FailureKind, list[float]] = {}

    for signal in SIGNALS:
        if re.search(signal.pattern, text, re.IGNORECASE):
            matched.setdefault(signal.kind, []).append(signal.weight)

    scores: dict[FailureKind, float] = {}
    for kind, weights in matched.items():
        confidence = 1.0
        for w in weights:
            confidence *= 1.0 - w
        scores[kind] = 1.0 - confidence

    return scores
