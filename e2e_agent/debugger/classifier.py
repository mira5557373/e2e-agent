"""Failure classifier: regex signal extraction + confidence scoring (spec section 4.4).

All 16 FailureKind classes have signal patterns. No vision escalation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import FailureKind
from e2e_agent.types import ClassifiedFailure


@dataclass(frozen=True)
class Signal:
    kind: FailureKind
    pattern: str
    weight: float


SIGNALS: tuple[Signal, ...] = (
    # P1 signals (existing)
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
    Signal(FailureKind.APP_ERROR, r"(?<![Rr]equest failed: )500 Internal Server Error", 0.85),
    Signal(FailureKind.APP_ERROR, r"unhandledrejection", 0.80),
    # P2 signals (new)
    Signal(FailureKind.SELECTOR_OBSOLETE, r"resolved using fallback strategy", 0.85),
    Signal(FailureKind.SELECTOR_OBSOLETE, r"deprecated locator", 0.80),
    Signal(FailureKind.ROUTE_NOT_FOUND, r"Navigation failed.*404", 0.90),
    Signal(FailureKind.ROUTE_NOT_FOUND, r"net::ERR_ABORTED 404", 0.85),
    Signal(FailureKind.NETWORK_FAILURE, r"[Rr]equest failed:.*(?:4\d{2}|5\d{2})", 0.85),
    Signal(FailureKind.NETWORK_FAILURE, r"waitForResponse:.*(?:5\d{2}|Bad Gateway)", 0.80),
    Signal(FailureKind.NETWORK_TIMEOUT, r"waitForResponse timed out", 0.90),
    Signal(FailureKind.NETWORK_TIMEOUT, r"[Rr]equest to .* timed out", 0.80),
    Signal(FailureKind.AUTH_INVALID, r"unexpected redirect to.*/login", 0.90),
    Signal(FailureKind.AUTH_INVALID, r"401 Unauthorized", 0.85),
    Signal(FailureKind.AUTH_INVALID, r"session expired", 0.80),
    Signal(FailureKind.PERMISSION_DENIED, r"blocked by CORS policy", 0.90),
    Signal(FailureKind.PERMISSION_DENIED, r"Mixed Content:", 0.85),
    Signal(FailureKind.PERMISSION_DENIED, r"Content-Security-Policy", 0.80),
    Signal(FailureKind.COMPILE_ERROR, r"error TS\d+:", 0.95),
    Signal(FailureKind.COMPILE_ERROR, r"SyntaxError:", 0.90),
    Signal(FailureKind.COMPILE_ERROR, r"Cannot find name", 0.80),
    Signal(FailureKind.BROWSER_CRASH, r"Target closed", 0.90),
    Signal(FailureKind.BROWSER_CRASH, r"[Bb]rowser has been closed", 0.85),
    Signal(FailureKind.BROWSER_CRASH, r"browser process closed", 0.80),
    Signal(FailureKind.INFINITE_LOOP, r"Maximum call stack size exceeded", 0.90),
    Signal(FailureKind.INFINITE_LOOP, r"JavaScript heap out of memory", 0.85),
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


SUGGESTED_FIX: dict[FailureKind, str] = {
    FailureKind.SELECTOR_NOT_FOUND: "selector_swap",
    FailureKind.SELECTOR_AMBIGUOUS: "selector_swap",
    FailureKind.SELECTOR_OBSOLETE: "selector_swap",
    FailureKind.ROUTE_NOT_FOUND: "none",
    FailureKind.NETWORK_FAILURE: "escalate_human",
    FailureKind.NETWORK_TIMEOUT: "add_wait",
    FailureKind.AUTH_INVALID: "refresh_auth",
    FailureKind.PERMISSION_DENIED: "escalate_human",
    FailureKind.TIMING: "add_wait",
    FailureKind.TIMEOUT: "none",
    FailureKind.ASSERTION_MISMATCH: "none",
    FailureKind.COMPILE_ERROR: "none",
    FailureKind.BROWSER_CRASH: "none",
    FailureKind.APP_ERROR: "escalate_human",
    FailureKind.INFINITE_LOOP: "escalate_human",
    FailureKind.UNKNOWN: "escalate_human",
}


def classify(run: RunResult, *, top_n: int = 3) -> list[ClassifiedFailure]:
    """Classify a test run failure. Returns top-N ClassifiedFailure sorted by confidence.

    Returns empty list for passed runs. Returns [unknown] when no signals match.
    """
    if run.status == "passed":
        return []

    scores = extract_signals(run)

    if not scores:
        return [
            ClassifiedFailure(
                kind=FailureKind.UNKNOWN,
                confidence=0.0,
                rationale="no matching failure signals found",
                suggested_fix="escalate_human",
            )
        ]

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:top_n]
    return [
        ClassifiedFailure(
            kind=kind,
            confidence=round(conf, 4),
            rationale=f"matched {kind.value} signals (confidence={conf:.2f})",
            suggested_fix=SUGGESTED_FIX.get(kind, "escalate_human"),
        )
        for kind, conf in ranked
    ]
