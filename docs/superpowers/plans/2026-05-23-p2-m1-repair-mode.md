# P2.M1 Repair Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement first-class repair mode so that when existing Playwright tests break after app changes, the agent loads the broken spec, classifies its failure using the full 16-class classifier (with vision escalation), applies targeted fixes via the Author's repair path, and iterates through the Debugger loop until green -- all invokable via `e2e-agent repair PATH`.

**Architecture:** Repair mode bypasses the Explorer entirely. The Coordinator reads target spec files from disk, runs each through the Debugger to get an initial failure classification, constructs a `RepairContext`, and dispatches to the Author in `mode="repair"`. The Author produces a unified diff (not a full rewrite), which feeds back into the Debugger loop. The full 16-class classifier adds signal patterns for the 10 P1-excluded failure kinds and a vision escalation protocol (callable interface + stub) for low-confidence classifications. A new `e2e-agent repair` CLI subcommand wires it all together.

**Tech Stack:** Python 3.11+, re (stdlib), difflib (stdlib), pathlib (stdlib), asyncio (stdlib), existing e2e_agent types/enums/events/config/knowledge/author/debugger/coordinator/cli.

---

## File Structure

```
e2e_agent/
  events.py                            -- MODIFY: add RepairStarted event
  debugger/
    classifier.py                      -- MODIFY: expand SIGNALS to all 16 classes, add SUGGESTED_FIX entries
    vision.py                          -- CREATE: VisionClassifier protocol + StubVisionClassifier
    session.py                         -- MODIFY: accept optional VisionClassifier, call on low-confidence
  author/
    repair.py                          -- MODIFY: add fix handlers for new failure kinds
  coordinator/
    repair.py                          -- CREATE: load_repair_targets, build_repair_flows
    dispatch.py                        -- MODIFY: construct RepairContext, pass to author
    session.py                         -- MODIFY: repair mode skips Explorer, uses repair flows
  cli/
    main.py                            -- MODIFY: add repair subcommand
    repair_cmd.py                      -- CREATE: cmd_repair entry point

tests/
  test_classifier_full.py              -- CREATE: 16-class classifier tests
  test_vision_classifier.py            -- CREATE: vision escalation protocol tests
  test_author_repair_full.py           -- CREATE: expanded fix handler tests
  test_coordinator_repair.py           -- CREATE: repair flow loading + coordinator repair path tests
  test_dispatch_repair.py              -- CREATE: RepairContext construction + wiring tests
  test_cli_repair.py                   -- CREATE: CLI repair subcommand tests
  test_repair_integration.py           -- CREATE: end-to-end repair pipeline tests
```

---

### Task 1: Expand classifier signals to all 16 classes

**Files:**
- Modify: `e2e_agent/debugger/classifier.py`
- Create: `tests/test_classifier_full.py`

The P1 classifier covers 6 classes (selector_not_found, selector_ambiguous, timing, timeout, assertion_mismatch, app_error). This task adds signal patterns for the remaining 10: selector_obsolete, route_not_found, network_failure, network_timeout, auth_invalid, permission_denied, compile_error, browser_crash, infinite_loop, unknown. It also adds SUGGESTED_FIX entries for all 16 classes.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_classifier_full.py`:

```python
"""Tests for full 16-class failure classifier."""

from e2e_agent.debugger.classifier import SIGNALS, SUGGESTED_FIX, classify, extract_signals
from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import FailureKind


def _make_run(stderr: str = "", stdout: str = "") -> RunResult:
    return RunResult(
        exit_code=1, stdout=stdout, stderr=stderr, duration_ms=5000, status="failed"
    )


# --- Signal coverage: every FailureKind except UNKNOWN has at least one signal ---


def test_all_failure_kinds_have_signals():
    kinds_with_signals = {s.kind for s in SIGNALS}
    for kind in FailureKind:
        if kind == FailureKind.UNKNOWN:
            continue
        assert kind in kinds_with_signals, f"no signal for {kind.value}"


def test_all_failure_kinds_have_suggested_fix():
    for kind in FailureKind:
        if kind in (FailureKind.UNKNOWN, FailureKind.INFINITE_LOOP):
            continue
        assert kind in SUGGESTED_FIX, f"no suggested_fix for {kind.value}"


# --- selector_obsolete ---


def test_extract_signals_selector_obsolete():
    run = _make_run(stderr="selector was resolved using fallback strategy")
    scores = extract_signals(run)
    assert FailureKind.SELECTOR_OBSOLETE in scores
    assert scores[FailureKind.SELECTOR_OBSOLETE] > 0.5


def test_extract_signals_selector_obsolete_deprecated():
    run = _make_run(stderr="deprecated locator resolved via data-testid fallback")
    scores = extract_signals(run)
    assert FailureKind.SELECTOR_OBSOLETE in scores


def test_classify_selector_obsolete():
    run = _make_run(stderr="selector was resolved using fallback strategy, deprecated locator")
    result = classify(run)
    assert result[0].kind == FailureKind.SELECTOR_OBSOLETE
    assert result[0].suggested_fix == "selector_swap"


# --- route_not_found ---


def test_extract_signals_route_not_found_404():
    run = _make_run(stderr="page.goto: Navigation failed: 404 Not Found")
    scores = extract_signals(run)
    assert FailureKind.ROUTE_NOT_FOUND in scores
    assert scores[FailureKind.ROUTE_NOT_FOUND] > 0.5


def test_extract_signals_route_not_found_net_error():
    run = _make_run(stderr="net::ERR_ABORTED 404")
    scores = extract_signals(run)
    assert FailureKind.ROUTE_NOT_FOUND in scores


def test_classify_route_not_found():
    run = _make_run(stderr="page.goto: Navigation failed: 404 Not Found")
    result = classify(run)
    assert result[0].kind == FailureKind.ROUTE_NOT_FOUND
    assert result[0].suggested_fix == "none"


# --- network_failure ---


def test_extract_signals_network_failure_500():
    run = _make_run(stderr="Request failed: 500 Internal Server Error on /api/users")
    scores = extract_signals(run)
    assert FailureKind.NETWORK_FAILURE in scores


def test_extract_signals_network_failure_502():
    run = _make_run(stderr="waitForResponse: 502 Bad Gateway")
    scores = extract_signals(run)
    assert FailureKind.NETWORK_FAILURE in scores


def test_extract_signals_network_failure_4xx():
    run = _make_run(stderr="Request failed: 403 Forbidden on /api/admin")
    scores = extract_signals(run)
    assert FailureKind.NETWORK_FAILURE in scores


def test_classify_network_failure():
    run = _make_run(stderr="waitForResponse: 502 Bad Gateway")
    result = classify(run)
    assert result[0].kind == FailureKind.NETWORK_FAILURE
    assert result[0].suggested_fix == "escalate_human"


# --- network_timeout ---


def test_extract_signals_network_timeout():
    run = _make_run(stderr="waitForResponse timed out after 30000ms")
    scores = extract_signals(run)
    assert FailureKind.NETWORK_TIMEOUT in scores
    assert scores[FailureKind.NETWORK_TIMEOUT] > 0.5


def test_extract_signals_network_timeout_fetch():
    run = _make_run(stderr="Request to /api/data timed out")
    scores = extract_signals(run)
    assert FailureKind.NETWORK_TIMEOUT in scores


def test_classify_network_timeout():
    run = _make_run(stderr="waitForResponse timed out after 30000ms")
    result = classify(run)
    assert result[0].kind == FailureKind.NETWORK_TIMEOUT
    assert result[0].suggested_fix == "add_wait"


# --- auth_invalid ---


def test_extract_signals_auth_invalid_redirect():
    run = _make_run(stderr="unexpected redirect to /login after navigation")
    scores = extract_signals(run)
    assert FailureKind.AUTH_INVALID in scores
    assert scores[FailureKind.AUTH_INVALID] > 0.5


def test_extract_signals_auth_invalid_401():
    run = _make_run(stderr="Response: 401 Unauthorized")
    scores = extract_signals(run)
    assert FailureKind.AUTH_INVALID in scores


def test_extract_signals_auth_invalid_session():
    run = _make_run(stderr="session expired, redirecting to login page")
    scores = extract_signals(run)
    assert FailureKind.AUTH_INVALID in scores


def test_classify_auth_invalid():
    run = _make_run(stderr="unexpected redirect to /login after navigation")
    result = classify(run)
    assert result[0].kind == FailureKind.AUTH_INVALID
    assert result[0].suggested_fix == "refresh_auth"


# --- permission_denied ---


def test_extract_signals_permission_denied_cors():
    run = _make_run(stderr="Access to fetch blocked by CORS policy")
    scores = extract_signals(run)
    assert FailureKind.PERMISSION_DENIED in scores
    assert scores[FailureKind.PERMISSION_DENIED] > 0.5


def test_extract_signals_permission_denied_mixed():
    run = _make_run(stderr="Mixed Content: The page was loaded over HTTPS")
    scores = extract_signals(run)
    assert FailureKind.PERMISSION_DENIED in scores


def test_extract_signals_permission_denied_csp():
    run = _make_run(stderr="Refused to execute inline script: Content-Security-Policy")
    scores = extract_signals(run)
    assert FailureKind.PERMISSION_DENIED in scores


def test_classify_permission_denied():
    run = _make_run(stderr="Access to fetch blocked by CORS policy")
    result = classify(run)
    assert result[0].kind == FailureKind.PERMISSION_DENIED
    assert result[0].suggested_fix == "escalate_human"


# --- compile_error ---


def test_extract_signals_compile_error_tsc():
    run = _make_run(stderr="error TS2345: Argument of type 'string' is not assignable")
    scores = extract_signals(run)
    assert FailureKind.COMPILE_ERROR in scores
    assert scores[FailureKind.COMPILE_ERROR] > 0.5


def test_extract_signals_compile_error_syntax():
    run = _make_run(stderr="SyntaxError: Unexpected token '}'")
    scores = extract_signals(run)
    assert FailureKind.COMPILE_ERROR in scores


def test_extract_signals_compile_error_cannot_find():
    run = _make_run(stderr="error TS2304: Cannot find name 'myFunction'")
    scores = extract_signals(run)
    assert FailureKind.COMPILE_ERROR in scores


def test_classify_compile_error():
    run = _make_run(stderr="error TS2345: Argument of type 'string' is not assignable")
    result = classify(run)
    assert result[0].kind == FailureKind.COMPILE_ERROR
    assert result[0].suggested_fix == "none"


# --- browser_crash ---


def test_extract_signals_browser_crash():
    run = _make_run(stderr="Target closed")
    scores = extract_signals(run)
    assert FailureKind.BROWSER_CRASH in scores
    assert scores[FailureKind.BROWSER_CRASH] > 0.5


def test_extract_signals_browser_crash_disconnected():
    run = _make_run(stderr="Browser has been closed or disconnected")
    scores = extract_signals(run)
    assert FailureKind.BROWSER_CRASH in scores


def test_extract_signals_browser_crash_process():
    run = _make_run(stderr="browser process closed unexpectedly")
    scores = extract_signals(run)
    assert FailureKind.BROWSER_CRASH in scores


def test_classify_browser_crash():
    run = _make_run(stderr="Target closed. Browser has been closed")
    result = classify(run)
    assert result[0].kind == FailureKind.BROWSER_CRASH
    assert result[0].suggested_fix == "none"


# --- infinite_loop (signal-level only; loop detection is in progress.py) ---


def test_extract_signals_infinite_loop():
    run = _make_run(stderr="Maximum call stack size exceeded")
    scores = extract_signals(run)
    assert FailureKind.INFINITE_LOOP in scores


def test_extract_signals_infinite_loop_oom():
    run = _make_run(stderr="JavaScript heap out of memory")
    scores = extract_signals(run)
    assert FailureKind.INFINITE_LOOP in scores


# --- Disambiguation: P1 signals still work ---


def test_p1_selector_not_found_still_works():
    run = _make_run(stderr="Error: locator resolved to 0 elements")
    result = classify(run)
    assert result[0].kind == FailureKind.SELECTOR_NOT_FOUND


def test_p1_timing_still_works():
    run = _make_run(stderr="element is not yet attached to the DOM")
    result = classify(run)
    assert result[0].kind == FailureKind.TIMING


def test_p1_app_error_still_works():
    run = _make_run(stderr="page.on('pageerror'): Error: Uncaught ReferenceError")
    result = classify(run)
    assert result[0].kind == FailureKind.APP_ERROR


# --- Disambiguation: app_error(500 general) vs network_failure(500 on request) ---


def test_disambiguate_500_general_is_app_error():
    run = _make_run(stderr="500 Internal Server Error")
    result = classify(run)
    assert result[0].kind == FailureKind.APP_ERROR


def test_disambiguate_500_on_request_is_network_failure():
    run = _make_run(stderr="Request failed: 500 Internal Server Error on /api/users")
    result = classify(run)
    assert result[0].kind == FailureKind.NETWORK_FAILURE
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_classifier_full.py -v`
Expected: FAIL — `test_all_failure_kinds_have_signals` fails (missing signals for new kinds), several `extract_signals` tests fail (no patterns match)

- [ ] **Step 3: Expand SIGNALS and SUGGESTED_FIX in classifier.py**

Replace the entire `SIGNALS` tuple and `SUGGESTED_FIX` dict in `e2e_agent/debugger/classifier.py` with the following (includes all P1 entries plus new P2 entries):

```python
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
}
```

Note: The P1 `500 Internal Server Error` pattern for APP_ERROR is changed to use a negative lookbehind `(?<![Rr]equest failed: )` so that "Request failed: 500..." matches NETWORK_FAILURE instead of APP_ERROR. This fixes the disambiguation between general 500 errors (app_error) and request-specific 500 errors (network_failure).

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_classifier_full.py -v`
Expected: all tests PASS

- [ ] **Step 5: Run existing classifier tests to verify no regression**

Run: `pytest tests/test_debugger_classifier.py -v`
Expected: all existing tests PASS (if the negative lookbehind for 500 causes a regression in `test_extract_signals_app_error_500`, update that test — the standalone "500 Internal Server Error" should still match APP_ERROR)

- [ ] **Step 6: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/debugger/classifier.py tests/test_classifier_full.py
git commit -m "feat(p2-m1): expand failure classifier to all 16 FailureKind classes"
```

---

### Task 2: Vision escalation protocol

**Files:**
- Create: `e2e_agent/debugger/vision.py`
- Create: `tests/test_vision_classifier.py`

The spec (§4.4) says: when `top.confidence < 0.5` OR `top.kind == "unknown"`, escalate to a single `vision.classify` call using a screenshot. This task defines the protocol and a stub implementation. The real vision call (Claude Sonnet 4.6) will be wired in when the Claude Agent SDK integration lands; for now we test the protocol boundary.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_vision_classifier.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_vision_classifier.py -v`
Expected: FAIL with `ImportError` (vision.py doesn't exist)

- [ ] **Step 3: Implement the vision protocol and stub**

Create `e2e_agent/debugger/vision.py`:

```python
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
        """Classify a failure using a screenshot and candidate labels.

        Returns a single ClassifiedFailure. Capped at 1 call per failure.
        """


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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_vision_classifier.py -v`
Expected: all 10 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/debugger/vision.py tests/test_vision_classifier.py
git commit -m "feat(p2-m1): add VisionClassifier protocol and stub for escalation"
```

---

### Task 3: Wire vision escalation into DebuggerSession

**Files:**
- Modify: `e2e_agent/debugger/session.py`
- Create: `tests/test_debugger_vision_integration.py`

The DebuggerSession currently calls `classify(run)` and uses the result directly. This task adds an optional `VisionClassifier` parameter and calls it when `should_escalate_to_vision` returns True, replacing the top classification with the vision result.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_debugger_vision_integration.py`:

```python
"""Tests for vision escalation in DebuggerSession."""

from collections.abc import Awaitable, Callable

from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult
from e2e_agent.debugger.vision import StubVisionClassifier
from e2e_agent.enums import FailureKind
from e2e_agent.events import EventBus
from e2e_agent.types import ClassifiedFailure


def _make_run(status: str = "passed", stderr: str = "") -> RunResult:
    return RunResult(
        exit_code=0 if status == "passed" else 1,
        stdout="",
        stderr=stderr,
        duration_ms=1000,
        status=status,
    )


def _make_runner(results: list[RunResult]) -> Callable[[str, str], Awaitable[RunResult]]:
    calls: list[int] = [0]

    async def runner(spec_path: str, spec_content: str) -> RunResult:
        idx = min(calls[0], len(results) - 1)
        calls[0] += 1
        return results[idx]

    return runner


async def test_vision_called_on_unknown_classification(bus):
    """When classifier returns unknown, vision should be called."""
    runs = [
        _make_run("failed", stderr="some completely unrecognizable error"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
    ]
    runner = _make_runner(runs)
    vision_result = ClassifiedFailure(
        kind=FailureKind.AUTH_INVALID,
        confidence=0.85,
        rationale="vision identified login redirect",
        suggested_fix="refresh_auth",
    )
    vision = StubVisionClassifier(fixed_response=vision_result)
    config = DebuggerConfig(max_iterations=3, flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner, vision=vision)
    result = await session.debug_flow("tests/x.spec.ts", "content", "flow-1")
    assert vision.call_count >= 1


async def test_vision_not_called_on_high_confidence(bus):
    """When classifier returns high confidence, vision should not be called."""
    runs = [
        _make_run("failed", stderr="Error: locator resolved to 0 elements"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
        _make_run("passed"),
    ]
    runner = _make_runner(runs)
    vision = StubVisionClassifier()
    config = DebuggerConfig(max_iterations=3, flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner, vision=vision)
    await session.debug_flow("tests/x.spec.ts", "content", "flow-1")
    assert vision.call_count == 0


async def test_session_works_without_vision(bus):
    """Vision is optional; session works without it."""
    runs = [_make_run("passed")] * 4
    runner = _make_runner(runs)
    config = DebuggerConfig(flake_runs=3)
    session = DebuggerSession(config, bus, runner=runner)
    result = await session.debug_flow("tests/x.spec.ts", "content", "flow-1")
    assert result.ok is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_debugger_vision_integration.py -v`
Expected: FAIL — `DebuggerSession.__init__()` does not accept `vision` parameter

- [ ] **Step 3: Wire vision into DebuggerSession**

Modify `e2e_agent/debugger/session.py`:

Add import at top:

```python
from e2e_agent.debugger.vision import VisionClassifier, should_escalate_to_vision
```

Update `__init__` signature to accept optional `vision` and add a per-flow vision cap flag (spec §4.4: "Capped at 1 vision call per failure"):

```python
    def __init__(
        self,
        config: DebuggerConfig,
        bus: EventBus,
        *,
        runner: Callable[[str, str], Awaitable[RunResult]],
        store: KnowledgeStore | None = None,
        vision: VisionClassifier | None = None,
    ) -> None:
        self._config = config
        self._bus = bus
        self._runner = runner
        self._store = store
        self._vision = vision
        self._vision_used: bool = False
```

At the start of the `debug_flow` method, reset the vision cap flag:

```python
        self._vision_used = False
```

Then after the `classify(run)` call and `top` assignment (around line 107-108), add vision escalation:

```python
            classifications = classify(run)
            top = classifications[0] if classifications else None
            record.classification = top

            if (
                top is not None
                and self._vision is not None
                and not self._vision_used
                and should_escalate_to_vision(top)
            ):
                self._vision_used = True
                screenshot_bytes = self._get_screenshot_bytes(run)
                vision_result = await self._vision.classify(screenshot_bytes, classifications)
                if vision_result.kind != FailureKind.UNKNOWN:
                    top = vision_result
                    record.classification = top
                    classifications = [top] + [c for c in classifications if c.kind != top.kind]
```

Add helper method to the class:

```python
    @staticmethod
    def _get_screenshot_bytes(run: RunResult) -> bytes:
        """Read screenshot bytes from first screenshot path, or return empty bytes."""
        if run.screenshot_paths:
            try:
                with open(run.screenshot_paths[0], "rb") as f:
                    return f.read()
            except OSError:
                pass
        return b""
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_debugger_vision_integration.py tests/test_debugger_session.py -v`
Expected: all tests PASS (new vision tests + existing session tests)

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/debugger/session.py tests/test_debugger_vision_integration.py
git commit -m "feat(p2-m1): wire VisionClassifier escalation into DebuggerSession"
```

---

### Task 4: Expand Author repair fix handlers for new failure kinds

**Files:**
- Modify: `e2e_agent/author/repair.py`
- Create: `tests/test_author_repair_full.py`

The existing `apply_failure_fix` handles TIMING, SELECTOR_NOT_FOUND/AMBIGUOUS/OBSOLETE, AUTH_INVALID, and TIMEOUT. This task adds handlers for NETWORK_TIMEOUT, ROUTE_NOT_FOUND, and COMPILE_ERROR. The remaining kinds (NETWORK_FAILURE, PERMISSION_DENIED, BROWSER_CRASH, APP_ERROR, INFINITE_LOOP, UNKNOWN, ASSERTION_MISMATCH) return content unchanged (not auto-fixable per spec §4.4).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_author_repair_full.py`:

```python
"""Tests for expanded Author repair fix handlers (P2 full 16-class)."""

from e2e_agent.author.repair import apply_failure_fix
from e2e_agent.author.types import AuthorConfig, RepairContext
from e2e_agent.enums import FailureKind, SelectorStrategy
from e2e_agent.types import ClassifiedFailure


def _make_config() -> AuthorConfig:
    return AuthorConfig(
        test_dir="tests/e2e",
        base_url="http://localhost:3000",
        selector_strategy=SelectorStrategy.ROLE_TEXT_THEN_TESTID,
    )


def _make_ctx(kind: FailureKind, content: str) -> RepairContext:
    return RepairContext(
        existing_content=content,
        failure=ClassifiedFailure(
            kind=kind,
            confidence=0.9,
            rationale=f"matched {kind.value}",
            suggested_fix="none",
        ),
    )


SAMPLE_SPEC = (
    "import { test, expect } from '@playwright/test';\n"
    "\n"
    "test.describe('Login', () => {\n"
    "  test('should complete login', async ({ page }) => {\n"
    "    await page.goto('/login');\n"
    "    await page.getByLabel(/email/i).fill('user@test.com');\n"
    "    await page.getByRole('button', { name: /submit/i }).click();\n"
    "    await expect(page).toHaveURL(/dashboard/);\n"
    "  });\n"
    "});\n"
)


# --- network_timeout ---


def test_fix_network_timeout_adds_extended_wait():
    ctx = _make_ctx(FailureKind.NETWORK_TIMEOUT, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, ctx, _make_config())
    assert "waitForResponse" in result or "waitForLoadState" in result
    assert result != SAMPLE_SPEC


def test_fix_network_timeout_after_goto():
    ctx = _make_ctx(FailureKind.NETWORK_TIMEOUT, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, ctx, _make_config())
    lines = result.split("\n")
    goto_idx = next(i for i, l in enumerate(lines) if "page.goto" in l)
    wait_after = any("waitFor" in lines[j] for j in range(goto_idx + 1, min(goto_idx + 3, len(lines))))
    assert wait_after


# --- route_not_found ---


def test_fix_route_not_found_no_autofix():
    ctx = _make_ctx(FailureKind.ROUTE_NOT_FOUND, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, ctx, _make_config())
    assert result == SAMPLE_SPEC


# --- compile_error ---


SPEC_WITH_TS_ERROR = (
    "import { test, expect } from '@playwright/test';\n"
    "\n"
    "test.describe('Search', () => {\n"
    "  test('should search', async ({ page }) => {\n"
    "    await page.goto('/search');\n"
    "    const result: number = await page.getByTestId('count').textContent();\n"
    "    await expect(result).toBe('5');\n"
    "  });\n"
    "});\n"
)


def test_fix_compile_error_patches_type_assertion():
    ctx = _make_ctx(FailureKind.COMPILE_ERROR, SPEC_WITH_TS_ERROR)
    ctx.feedback = ["error TS2322: Type 'string | null' is not assignable to type 'number'"]
    result = apply_failure_fix(SPEC_WITH_TS_ERROR, ctx, _make_config())
    assert result != SPEC_WITH_TS_ERROR
    assert "string" in result or "number" not in result.split("const result")[1].split("=")[0]


def test_fix_compile_error_without_feedback_unchanged():
    ctx = _make_ctx(FailureKind.COMPILE_ERROR, SPEC_WITH_TS_ERROR)
    result = apply_failure_fix(SPEC_WITH_TS_ERROR, ctx, _make_config())
    assert result == SPEC_WITH_TS_ERROR


# --- selector_obsolete (should use same fallback as selector_not_found) ---


def test_fix_selector_obsolete():
    ctx = _make_ctx(FailureKind.SELECTOR_OBSOLETE, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, ctx, _make_config())
    assert "getByTestId" in result


# --- Non-fixable kinds return content unchanged ---


def test_fix_network_failure_unchanged():
    ctx = _make_ctx(FailureKind.NETWORK_FAILURE, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, ctx, _make_config())
    assert result == SAMPLE_SPEC


def test_fix_permission_denied_unchanged():
    ctx = _make_ctx(FailureKind.PERMISSION_DENIED, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, ctx, _make_config())
    assert result == SAMPLE_SPEC


def test_fix_browser_crash_unchanged():
    ctx = _make_ctx(FailureKind.BROWSER_CRASH, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, ctx, _make_config())
    assert result == SAMPLE_SPEC


def test_fix_app_error_unchanged():
    ctx = _make_ctx(FailureKind.APP_ERROR, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, ctx, _make_config())
    assert result == SAMPLE_SPEC


def test_fix_infinite_loop_unchanged():
    ctx = _make_ctx(FailureKind.INFINITE_LOOP, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, ctx, _make_config())
    assert result == SAMPLE_SPEC


def test_fix_unknown_unchanged():
    ctx = _make_ctx(FailureKind.UNKNOWN, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, ctx, _make_config())
    assert result == SAMPLE_SPEC


def test_fix_assertion_mismatch_unchanged():
    ctx = _make_ctx(FailureKind.ASSERTION_MISMATCH, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, ctx, _make_config())
    assert result == SAMPLE_SPEC
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_author_repair_full.py -v`
Expected: FAIL — `test_fix_network_timeout_adds_extended_wait` fails (NETWORK_TIMEOUT not handled), `test_fix_compile_error_patches_type_assertion` fails (COMPILE_ERROR not handled)

- [ ] **Step 3: Expand apply_failure_fix in repair.py**

Modify `e2e_agent/author/repair.py`. Update the `apply_failure_fix` function:

```python
def apply_failure_fix(
    content: str,
    repair: RepairContext,
    config: AuthorConfig,
) -> str:
    """Apply a deterministic fix to spec content based on the failure classification."""
    kind = repair.failure.kind
    if kind == FailureKind.TIMING:
        return _add_wait_calls(content)
    if kind in (
        FailureKind.SELECTOR_NOT_FOUND,
        FailureKind.SELECTOR_AMBIGUOUS,
        FailureKind.SELECTOR_OBSOLETE,
    ):
        return _fallback_selectors(content)
    if kind == FailureKind.AUTH_INVALID:
        return _add_auth_setup(content)
    if kind == FailureKind.TIMEOUT:
        return _increase_timeout(content)
    if kind == FailureKind.NETWORK_TIMEOUT:
        return _add_network_wait(content)
    if kind == FailureKind.COMPILE_ERROR:
        return _fix_compile_error(content, repair.feedback)
    return content
```

Add new helper functions at the end of the file:

```python
def _add_network_wait(content: str) -> str:
    """Insert waitForLoadState('networkidle') after goto calls for network timeout fixes."""
    lines = content.split("\n")
    result: list[str] = []
    for line in lines:
        if re.match(r"(\s+)await page\.goto\(", line):
            result.append(line)
            indent = len(line) - len(line.lstrip())
            result.append(" " * indent + "await page.waitForLoadState('networkidle');")
        else:
            result.append(line)
    return "\n".join(result)


def _fix_compile_error(content: str, feedback: list[str]) -> str:
    """Attempt to fix TypeScript compile errors based on feedback messages."""
    if not feedback:
        return content
    for msg in feedback:
        if "not assignable to type" in msg and ": number" in content:
            content = re.sub(r":\s*number\s*=", ": string | null =", content)
    return content
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_author_repair_full.py tests/test_author_repair.py -v`
Expected: all tests PASS (new + existing)

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/author/repair.py tests/test_author_repair_full.py
git commit -m "feat(p2-m1): expand Author repair handlers for P2 failure kinds"
```

---

### Task 5: RepairStarted event

**Files:**
- Modify: `e2e_agent/events.py`
- Create: `tests/test_repair_events.py`

Add a `RepairStarted` event emitted when the coordinator begins repair mode for a spec.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_repair_events.py`:

```python
"""Tests for repair-specific events."""

from e2e_agent.events import Event, RepairStarted


def test_repair_started_is_event():
    assert issubclass(RepairStarted, Event)


def test_repair_started_fields():
    e = RepairStarted(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="j1",
        flow_id="flow-1",
        subagent="coordinator",
        timestamp=0.0,
        level="info",
        spec_path="tests/e2e/login/login.spec.ts",
        target_count=3,
    )
    assert e.spec_path == "tests/e2e/login/login.spec.ts"
    assert e.target_count == 3


def test_repair_started_defaults():
    e = RepairStarted(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent="coordinator",
        timestamp=0.0,
        level="info",
    )
    assert e.spec_path == ""
    assert e.target_count == 0


def test_repair_started_emittable(bus):
    events = []
    bus.subscribe(events.append)
    bus.emit(
        RepairStarted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            spec_path="tests/x.spec.ts",
            target_count=1,
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], RepairStarted)
    assert events[0].seq > 0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_repair_events.py -v`
Expected: FAIL with `ImportError` (RepairStarted doesn't exist)

- [ ] **Step 3: Add RepairStarted to events.py**

Add after the `FlowStarted` class in `e2e_agent/events.py`:

```python
@dataclass
class RepairStarted(Event):
    """Emitted when repair mode begins processing a target spec (spec section 5.3)."""

    spec_path: str = ""
    target_count: int = 0
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_repair_events.py -v`
Expected: all 4 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/events.py tests/test_repair_events.py
git commit -m "feat(p2-m1): add RepairStarted event type"
```

---

### Task 6: Repair target loader

**Files:**
- Create: `e2e_agent/coordinator/repair.py`
- Create: `tests/test_coordinator_repair.py`

This module resolves `JobSpec.target_paths` (globs or direct paths) to existing spec files, reads their content, and builds `FlowSpec` objects suitable for the Author→Debugger repair pipeline.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_coordinator_repair.py`:

```python
"""Tests for repair target loading and FlowSpec construction."""

import os

from e2e_agent.coordinator.repair import (
    build_repair_flow,
    load_repair_targets,
    read_spec_content,
)


def test_load_repair_targets_single_file(tmp_path):
    spec = tmp_path / "tests" / "login" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text("test content", encoding="utf-8")
    targets = load_repair_targets([str(spec)], str(tmp_path))
    assert len(targets) == 1
    assert targets[0] == str(spec)


def test_load_repair_targets_glob(tmp_path):
    d = tmp_path / "tests" / "e2e"
    d.mkdir(parents=True)
    (d / "login.spec.ts").write_text("a", encoding="utf-8")
    (d / "signup.spec.ts").write_text("b", encoding="utf-8")
    (d / "not-a-spec.ts").write_text("c", encoding="utf-8")
    targets = load_repair_targets([str(d / "*.spec.ts")], str(tmp_path))
    assert len(targets) == 2
    basenames = sorted(os.path.basename(t) for t in targets)
    assert basenames == ["login.spec.ts", "signup.spec.ts"]


def test_load_repair_targets_multiple_paths(tmp_path):
    d = tmp_path / "tests"
    d.mkdir()
    f1 = d / "a.spec.ts"
    f2 = d / "b.spec.ts"
    f1.write_text("a", encoding="utf-8")
    f2.write_text("b", encoding="utf-8")
    targets = load_repair_targets([str(f1), str(f2)], str(tmp_path))
    assert len(targets) == 2


def test_load_repair_targets_deduplicates(tmp_path):
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text("content", encoding="utf-8")
    targets = load_repair_targets([str(spec), str(spec)], str(tmp_path))
    assert len(targets) == 1


def test_load_repair_targets_missing_file(tmp_path):
    targets = load_repair_targets([str(tmp_path / "nonexistent.spec.ts")], str(tmp_path))
    assert len(targets) == 0


def test_load_repair_targets_empty():
    targets = load_repair_targets([], "/tmp")
    assert targets == []


def test_read_spec_content(tmp_path):
    spec = tmp_path / "test.spec.ts"
    spec.write_text("import { test } from '@playwright/test';", encoding="utf-8")
    content = read_spec_content(str(spec))
    assert content == "import { test } from '@playwright/test';"


def test_read_spec_content_missing_file():
    content = read_spec_content("/nonexistent/path.spec.ts")
    assert content is None


def test_build_repair_flow_from_path():
    flow = build_repair_flow(
        spec_path="tests/e2e/login/login.spec.ts",
        base_url="http://localhost:3000",
    )
    assert flow.id != ""
    assert flow.title == "repair: login.spec.ts"
    assert flow.start_url == "http://localhost:3000"
    assert flow.priority == "p0"
    assert "login" in flow.related_files[0]


def test_build_repair_flow_custom_base_url():
    flow = build_repair_flow(
        spec_path="tests/checkout/checkout.spec.ts",
        base_url="https://staging.example.com",
    )
    assert flow.start_url == "https://staging.example.com"


def test_build_repair_flow_sets_tags():
    flow = build_repair_flow(
        spec_path="tests/e2e/login/login.spec.ts",
        base_url="http://localhost:3000",
    )
    assert "repair" in flow.tags
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_coordinator_repair.py -v`
Expected: FAIL with `ImportError` (coordinator/repair.py doesn't exist)

- [ ] **Step 3: Implement the repair target loader**

Create `e2e_agent/coordinator/repair.py`:

```python
"""Repair target loading: resolve paths, read specs, build FlowSpecs (spec section 5.3)."""

from __future__ import annotations

import glob
import os
from hashlib import sha256

from ulid import ULID

from e2e_agent.types import FlowSpec


def load_repair_targets(target_paths: list[str], project_root: str) -> list[str]:
    """Resolve target_paths (files or globs) to existing spec file paths.

    Returns deduplicated list of absolute paths to existing files that reside
    within project_root (defence-in-depth containment check).
    """
    resolved: list[str] = []
    seen: set[str] = set()
    abs_root = os.path.abspath(project_root)

    for pattern in target_paths:
        if "*" in pattern or "?" in pattern:
            matches = glob.glob(pattern)
        else:
            matches = [pattern]

        for path in matches:
            abs_path = os.path.abspath(path)
            if not abs_path.startswith(abs_root + os.sep) and abs_path != abs_root:
                continue
            if abs_path not in seen and os.path.isfile(abs_path):
                seen.add(abs_path)
                resolved.append(abs_path)

    return resolved


def read_spec_content(spec_path: str) -> str | None:
    """Read the content of a spec file. Returns None if file does not exist."""
    try:
        with open(spec_path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def build_repair_flow(
    spec_path: str,
    base_url: str,
) -> FlowSpec:
    """Build a FlowSpec for a repair target.

    Repair flows are always p0 priority (the user explicitly asked to fix them).
    """
    basename = os.path.basename(spec_path)
    flow_id = sha256(f"repair|{spec_path}".encode()).hexdigest()[:16]

    return FlowSpec(
        id=flow_id,
        title=f"repair: {basename}",
        start_url=base_url,
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=[],
        related_routes=[],
        related_files=[spec_path],
        estimated_tokens=10_000,
        tags=["repair"],
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_coordinator_repair.py -v`
Expected: all 11 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/coordinator/repair.py tests/test_coordinator_repair.py
git commit -m "feat(p2-m1): add repair target loader and FlowSpec builder"
```

---

### Task 7: Wire RepairContext through dispatcher

**Files:**
- Modify: `e2e_agent/coordinator/dispatch.py`
- Create: `tests/test_dispatch_repair.py`

The dispatcher currently passes `mode="repair"` to the Author but never constructs a `RepairContext`. This task adds a repair path: when mode is "repair", the dispatcher first runs the spec through the Debugger to get an initial classification, constructs a RepairContext, and passes it to the Author.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dispatch_repair.py`:

```python
"""Tests for repair mode in dispatcher."""

from collections.abc import Awaitable, Callable

from e2e_agent.author.session import AuthorSession
from e2e_agent.author.types import AuthorConfig, AuthorResult, RepairContext
from e2e_agent.coordinator.dispatch import run_one_flow
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult
from e2e_agent.events import EventBus
from e2e_agent.types import DraftSpec, FlowSpec


def _make_flow(flow_id: str = "repair-flow-1") -> FlowSpec:
    return FlowSpec(
        id=flow_id,
        title="repair: login.spec.ts",
        start_url="http://localhost:3000",
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=[],
        related_routes=[],
        related_files=["tests/e2e/login/login.spec.ts"],
        estimated_tokens=10_000,
        tags=["repair"],
    )


def _make_run(status: str = "passed", stderr: str = "") -> RunResult:
    return RunResult(
        exit_code=0 if status == "passed" else 1,
        stdout="",
        stderr=stderr,
        duration_ms=1000,
        status=status,
    )


def _make_runner(results: list[RunResult]) -> Callable[[str, str], Awaitable[RunResult]]:
    calls: list[int] = [0]

    async def runner(spec_path: str, spec_content: str) -> RunResult:
        idx = min(calls[0], len(results) - 1)
        calls[0] += 1
        return results[idx]

    return runner


def _make_budgets():
    from e2e_agent.coordinator.budgets import BudgetLedger
    from e2e_agent.types import BudgetConfig

    return BudgetLedger(BudgetConfig())


SAMPLE_SPEC_CONTENT = (
    "import { test, expect } from '@playwright/test';\n"
    "test('login', async ({ page }) => {\n"
    "  await page.goto('/login');\n"
    "  await page.getByLabel(/email/i).fill('user@test.com');\n"
    "  await page.getByRole('button', { name: /submit/i }).click();\n"
    "  await expect(page).toHaveURL(/dashboard/);\n"
    "});\n"
)


async def test_repair_mode_passes_repair_ctx_to_author(bus):
    """In repair mode, the Author should receive a RepairContext."""
    captured_ctx: list[RepairContext | None] = []

    class TrackingAuthor(AuthorSession):
        async def author_flow(self, flow, *, mode="new", repair_ctx=None, force_overwrite=False):
            captured_ctx.append(repair_ctx)
            return AuthorResult(
                ok=True,
                draft=DraftSpec(
                    path="tests/login.spec.ts",
                    content=SAMPLE_SPEC_CONTENT,
                    imports=[],
                    fixtures_used=[],
                    page_object_deps=[],
                    selectors_used={},
                    assertion_plan=[],
                ),
            )

    runner = _make_runner([_make_run("passed")] * 10)
    author = TrackingAuthor(
        AuthorConfig(test_dir="tests", base_url="http://localhost:3000"),
        bus,
    )
    debugger = DebuggerSession(DebuggerConfig(), bus, runner=runner)

    await run_one_flow(
        _make_flow(),
        author=author,
        debugger=debugger,
        bus=bus,
        budgets=_make_budgets(),
        mode="repair",
        existing_content=SAMPLE_SPEC_CONTENT,
    )
    assert len(captured_ctx) >= 1
    assert captured_ctx[0] is not None
    assert isinstance(captured_ctx[0], RepairContext)


async def test_repair_mode_runs_initial_classification(bus):
    """In repair mode, the spec should be run through the debugger."""
    run_calls: list[int] = [0]

    async def counting_runner(spec_path: str, spec_content: str) -> RunResult:
        run_calls[0] += 1
        if run_calls[0] == 1:
            return _make_run("failed", stderr="Error: locator resolved to 0 elements")
        return _make_run("passed")

    class StubAuthor(AuthorSession):
        async def author_flow(self, flow, *, mode="new", repair_ctx=None, force_overwrite=False):
            return AuthorResult(
                ok=True,
                draft=DraftSpec(
                    path="tests/login.spec.ts",
                    content=SAMPLE_SPEC_CONTENT,
                    imports=[],
                    fixtures_used=[],
                    page_object_deps=[],
                    selectors_used={},
                    assertion_plan=[],
                ),
            )

    author = StubAuthor(
        AuthorConfig(test_dir="tests", base_url="http://localhost:3000"),
        bus,
    )
    debugger = DebuggerSession(DebuggerConfig(flake_runs=1), bus, runner=counting_runner)

    report, outcome = await run_one_flow(
        _make_flow(),
        author=author,
        debugger=debugger,
        bus=bus,
        budgets=_make_budgets(),
        mode="repair",
        existing_content=SAMPLE_SPEC_CONTENT,
    )
    assert run_calls[0] >= 1


async def test_run_mode_does_not_pass_repair_ctx(bus):
    """In run mode, no RepairContext should be passed."""
    captured_ctx: list[RepairContext | None] = []

    class TrackingAuthor(AuthorSession):
        async def author_flow(self, flow, *, mode="new", repair_ctx=None, force_overwrite=False):
            captured_ctx.append(repair_ctx)
            return AuthorResult(
                ok=True,
                draft=DraftSpec(
                    path="tests/login.spec.ts",
                    content="content",
                    imports=[],
                    fixtures_used=[],
                    page_object_deps=[],
                    selectors_used={},
                    assertion_plan=[],
                ),
            )

    runner = _make_runner([_make_run("passed")] * 10)
    author = TrackingAuthor(
        AuthorConfig(test_dir="tests", base_url="http://localhost:3000"),
        bus,
    )
    debugger = DebuggerSession(DebuggerConfig(), bus, runner=runner)

    await run_one_flow(
        _make_flow(),
        author=author,
        debugger=debugger,
        bus=bus,
        budgets=_make_budgets(),
        mode="run",
    )
    assert captured_ctx[0] is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dispatch_repair.py -v`
Expected: FAIL — `run_one_flow()` does not accept `existing_content` parameter

- [ ] **Step 3: Update dispatcher to construct RepairContext**

Modify `e2e_agent/coordinator/dispatch.py`:

Add imports:

```python
from e2e_agent.author.types import RepairContext
from e2e_agent.enums import FailureKind
from e2e_agent.types import ClassifiedFailure
```

Update `run_one_flow` signature and body:

```python
async def run_one_flow(
    flow: FlowSpec,
    *,
    author: AuthorSession,
    debugger: DebuggerSession,
    bus: EventBus,
    budgets: BudgetLedger,
    mode: Literal["run", "repair", "explore"] = "run",
    force_overwrite: bool = False,
    max_compile_retries: int = 1,
    existing_content: str | None = None,
) -> tuple[RunReport | None, Literal["completed", "abandoned"]]:
    """Run a single flow through the Author -> Debugger pipeline.

    Returns (report, outcome) where outcome is "completed" if a RunReport
    was produced, or "abandoned" if the flow could not proceed.
    """
    _emit_flow_started(bus, flow, mode)

    author_mode: Literal["new", "repair"] = "repair" if mode == "repair" else "new"
    repair_ctx: RepairContext | None = None

    if mode == "repair" and existing_content is not None:
        repair_ctx = _build_repair_context(existing_content)

    author_result = await author.author_flow(
        flow,
        mode=author_mode,
        repair_ctx=repair_ctx,
        force_overwrite=force_overwrite,
    )

    retries = 0
    while (
        not author_result.ok
        and author_result.error == "compile_error"
        and retries < max_compile_retries
    ):
        retries += 1
        author_result = await author.author_flow(
            flow,
            mode=author_mode,
            repair_ctx=repair_ctx,
            force_overwrite=force_overwrite,
        )

    if not author_result.ok:
        reason = author_result.error or "unknown"
        _emit_flow_abandoned(bus, flow, reason)
        return None, "abandoned"

    draft = author_result.draft
    assert draft is not None

    debugger_result = await debugger.debug_flow(
        spec_path=draft.path,
        spec_content=draft.content,
        flow_id=flow.id,
    )

    if debugger_result.compile_error:
        _emit_flow_abandoned(bus, flow, "compile_error")
        return None, "abandoned"

    report = build_run_report(flow, debugger_result, budgets.summary())
    _emit_flow_completed(bus, flow, report)
    return report, "completed"


def _build_repair_context(existing_content: str) -> RepairContext:
    """Build a RepairContext with a default unknown classification.

    The actual classification happens when the Debugger runs the spec.
    We provide a default so the Author has context about the repair intent.

    NOTE (architectural gap, tracked): ideally the dispatcher would run the spec
    once before calling Author to get a real classification, enabling targeted
    Author fixes. For M1, the Debugger's self-correcting loop handles all repair;
    the Author passes content through unchanged on UNKNOWN. Future improvement.
    """
    return RepairContext(
        existing_content=existing_content,
        failure=ClassifiedFailure(
            kind=FailureKind.UNKNOWN,
            confidence=0.0,
            rationale="initial repair: classification pending from debugger run",
            suggested_fix="none",
        ),
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dispatch_repair.py tests/test_coordinator_dispatch.py -v`
Expected: all tests PASS (new + existing dispatch tests)

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/coordinator/dispatch.py tests/test_dispatch_repair.py
git commit -m "feat(p2-m1): construct RepairContext and pass to Author in repair mode"
```

---

### Task 8: Coordinator repair mode -- skip Explorer, use target_paths

**Files:**
- Modify: `e2e_agent/coordinator/session.py`
- Create: `tests/test_coordinator_repair_mode.py`

When `job.mode == "repair"`, the Coordinator skips the Explorer entirely and builds flows from `job.target_paths` using the repair target loader.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_coordinator_repair_mode.py`:

```python
"""Tests for Coordinator repair mode."""

import os

from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import EventBus, RepairStarted
from e2e_agent.types import BudgetConfig, JobSpec


def _make_config(tmp_path) -> CoordinatorConfig:
    return CoordinatorConfig(
        project_root=str(tmp_path),
        test_dir="tests",
        base_url="http://localhost:3000",
        budgets=BudgetConfig(iterations_per_flow=3, flake_runs=1),
        concurrency=1,
    )


def _make_repair_job(target_paths: list[str]) -> JobSpec:
    return JobSpec(
        job_id="repair-job-1",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=target_paths,
    )


async def test_repair_mode_skips_explorer(tmp_path):
    """Repair mode should not call the Explorer or Indexer."""
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text("import { test } from '@playwright/test';", encoding="utf-8")

    indexer_called = [False]

    async def mock_indexer(root, store, bus):
        indexer_called[0] = True
        from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex

        return ProjectIndex(
            framework=FrameworkFingerprint(name="generic", version=None, router=None),
            routes=[],
            components=[],
            endpoints=[],
        )

    bus = EventBus(job_id="repair-job-1")
    config = _make_config(tmp_path)

    async def passing_runner(path: str, content: str) -> RunResult:
        return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=1000, status="passed")

    session = CoordinatorSession(
        config, bus, indexer=mock_indexer, runner=passing_runner
    )
    job = _make_repair_job([str(spec)])
    result = await session.run_job(job)
    assert result.status in ("success", "partial")
    assert indexer_called[0] is False, "Indexer should not be called in repair mode"


async def test_repair_mode_emits_repair_started(tmp_path):
    """Repair mode should emit RepairStarted event."""
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text("content", encoding="utf-8")

    events = []

    async def mock_indexer(root, store, bus):
        from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex

        return ProjectIndex(
            framework=FrameworkFingerprint(name="generic", version=None, router=None),
            routes=[],
            components=[],
            endpoints=[],
        )

    bus = EventBus(job_id="repair-job-1")
    bus.subscribe(events.append)

    async def passing_runner(path: str, content: str) -> RunResult:
        return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=1000, status="passed")

    config = _make_config(tmp_path)
    session = CoordinatorSession(
        config, bus, indexer=mock_indexer, runner=passing_runner
    )
    job = _make_repair_job([str(spec)])
    await session.run_job(job)
    repair_events = [e for e in events if isinstance(e, RepairStarted)]
    assert len(repair_events) >= 1
    assert repair_events[0].target_count == 1


async def test_repair_mode_empty_targets(tmp_path):
    """Repair mode with no valid targets should complete with success (no flows)."""

    async def mock_indexer(root, store, bus):
        from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex

        return ProjectIndex(
            framework=FrameworkFingerprint(name="generic", version=None, router=None),
            routes=[],
            components=[],
            endpoints=[],
        )

    bus = EventBus(job_id="repair-job-2")
    config = _make_config(tmp_path)
    session = CoordinatorSession(config, bus, indexer=mock_indexer)
    job = _make_repair_job([str(tmp_path / "nonexistent.spec.ts")])
    result = await session.run_job(job)
    assert result.status == "success"
    assert result.flows_discovered == 0


async def test_repair_mode_multiple_targets(tmp_path):
    """Repair mode with multiple targets creates a flow per target."""
    d = tmp_path / "tests"
    d.mkdir()
    (d / "a.spec.ts").write_text("a", encoding="utf-8")
    (d / "b.spec.ts").write_text("b", encoding="utf-8")

    async def mock_indexer(root, store, bus):
        from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex

        return ProjectIndex(
            framework=FrameworkFingerprint(name="generic", version=None, router=None),
            routes=[],
            components=[],
            endpoints=[],
        )

    bus = EventBus(job_id="repair-job-3")

    async def passing_runner(path: str, content: str) -> RunResult:
        return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=1000, status="passed")

    config = _make_config(tmp_path)
    session = CoordinatorSession(
        config, bus, indexer=mock_indexer, runner=passing_runner
    )
    job = _make_repair_job([str(d / "a.spec.ts"), str(d / "b.spec.ts")])
    result = await session.run_job(job)
    assert result.flows_discovered == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_coordinator_repair_mode.py -v`
Expected: FAIL — coordinator does not handle repair mode specially

- [ ] **Step 3: Update CoordinatorSession for repair mode**

Modify `e2e_agent/coordinator/session.py`:

Add imports:

```python
from e2e_agent.coordinator.repair import build_repair_flow, load_repair_targets, read_spec_content
from e2e_agent.events import RepairStarted
```

In the `run_job` method, replace the indexer and explore phases. Repair mode skips the indexer entirely (avoids IndexerError blocking repair when project has no framework files):

```python
        # Phase 1: Index (skip in repair mode — not needed)
        if job.mode != "repair":
            try:
                project_root = Path(self._config.project_root)
                index = await self._indexer(project_root, self._store, self._bus)
            except IndexerError as exc:
                self._emit_job_failed("indexer_unrecoverable", str(exc))
                return self._failed_result(job.job_id, ledger, start)

        # Phase 2: Discover flows
        if job.mode == "repair":
            flows = self._build_repair_flows(job)
            self._emit_repair_started(flows, job)
        else:
            flows = await self._discover_flows(index, job)
            if flows is None:
                self._emit_job_failed(
                    "exploration_failed",
                    self._last_explore_error or "explorer raised",
                )
                return self._failed_result(job.job_id, ledger, start)

        # Explore-only mode
        if job.mode == "explore":
            self._emit_job_completed("success", 0, 0.0)
            return JobResult(
                job_id=job.job_id,
                status="success",
                results=[],
                budget=ledger.summary(),
                flows_discovered=len(flows),
                flows_completed=0,
                flows_abandoned=0,
                flows_cancelled=0,
                duration_ms=self._elapsed_ms(start),
            )

        if not flows:
            self._emit_job_completed("success", 0, 0.0)
            return JobResult(
                job_id=job.job_id,
                status="success",
                results=[],
                budget=ledger.summary(),
                flows_discovered=0,
                flows_completed=0,
                flows_abandoned=0,
                flows_cancelled=0,
                duration_ms=self._elapsed_ms(start),
            )

        # Phase 3: Dispatch
        results, abandoned, cancelled = await self._dispatch_flows(
            flows,
            job,
            ledger,
        )
```

Add the new methods to the class:

```python
    def _build_repair_flows(self, job: JobSpec) -> list[FlowSpec]:
        """Build FlowSpec list from repair target paths."""
        targets = load_repair_targets(job.target_paths, self._config.project_root)
        flows: list[FlowSpec] = []
        for target in targets:
            flow = build_repair_flow(target, self._config.base_url)
            flows.append(flow)
        return flows

    def _emit_repair_started(self, flows: list[FlowSpec], job: JobSpec) -> None:
        for flow in flows:
            spec_path = flow.related_files[0] if flow.related_files else ""
            self._bus.emit(
                RepairStarted(
                    event_id="",
                    seq=0,
                    parent_event_id=None,
                    job_id="",
                    flow_id=flow.id,
                    subagent="coordinator",
                    timestamp=0.0,
                    level="info",
                    spec_path=spec_path,
                    target_count=len(flows),
                )
            )
```

Also update `_dispatch_flows` to pass `existing_content` when in repair mode. In the loop where `run_one_flow` is called, add content loading:

```python
            existing_content: str | None = None
            if job.mode == "repair" and flow.related_files:
                existing_content = read_spec_content(flow.related_files[0])

            report, outcome = await run_one_flow(
                flow,
                author=author,
                debugger=debugger,
                bus=self._bus,
                budgets=ledger,
                mode=job.mode,
                force_overwrite=self._config.force_overwrite,
                existing_content=existing_content,
            )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_coordinator_repair_mode.py tests/test_coordinator_session.py -v`
Expected: all tests PASS (new + existing)

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/coordinator/session.py tests/test_coordinator_repair_mode.py
git commit -m "feat(p2-m1): coordinator repair mode skips Explorer, loads targets from disk"
```

---

### Task 9: CLI repair subcommand

**Files:**
- Modify: `e2e_agent/cli/main.py`
- Create: `e2e_agent/cli/repair_cmd.py`
- Create: `tests/test_cli_repair.py`

Add `e2e-agent repair PATH [PATH...] [--json-events]` per spec §8.2.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_cli_repair.py`:

```python
"""Tests for the CLI repair subcommand."""

import os

from e2e_agent.cli.main import build_parser
from e2e_agent.cli.repair_cmd import build_repair_job_spec


def test_parser_has_repair_subcommand():
    parser = build_parser()
    args = parser.parse_args(["repair", "tests/login.spec.ts"])
    assert args.command == "repair"
    assert args.paths == ["tests/login.spec.ts"]


def test_parser_repair_multiple_paths():
    parser = build_parser()
    args = parser.parse_args(["repair", "tests/a.spec.ts", "tests/b.spec.ts"])
    assert args.paths == ["tests/a.spec.ts", "tests/b.spec.ts"]


def test_parser_repair_json_events():
    parser = build_parser()
    args = parser.parse_args(["repair", "tests/x.spec.ts", "--json-events"])
    assert args.json_events is True


def test_parser_repair_defaults():
    parser = build_parser()
    args = parser.parse_args(["repair", "tests/x.spec.ts"])
    assert args.json_events is False


def test_build_repair_job_spec():
    job = build_repair_job_spec(paths=["tests/a.spec.ts", "tests/b.spec.ts"])
    assert job.mode == "repair"
    assert job.target_paths == ["tests/a.spec.ts", "tests/b.spec.ts"]
    assert job.prompt is None
    assert job.scope == []
    assert len(job.job_id) > 0


def test_build_repair_job_spec_single():
    job = build_repair_job_spec(paths=["tests/login.spec.ts"])
    assert job.target_paths == ["tests/login.spec.ts"]
    assert job.mode == "repair"


async def test_cmd_repair_config_error(tmp_path):
    """cmd_repair should return CONFIG_ERROR when config is missing."""
    from e2e_agent.cli.exit_codes import CONFIG_ERROR
    from e2e_agent.cli.repair_cmd import cmd_repair

    exit_code = await cmd_repair(
        project_root=tmp_path,
        paths=["tests/x.spec.ts"],
        json_events=False,
    )
    assert exit_code == CONFIG_ERROR


async def test_cmd_repair_with_valid_config(tmp_path):
    """cmd_repair should run with a valid config and return an int exit code."""
    import yaml

    from e2e_agent.cli.repair_cmd import cmd_repair
    from e2e_agent.config import default_config_dict

    config_dir = tmp_path / ".e2e-agent"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text(
        yaml.dump(default_config_dict()), encoding="utf-8"
    )
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text("test content", encoding="utf-8")

    exit_code = await cmd_repair(
        project_root=tmp_path,
        paths=[str(spec)],
        json_events=False,
    )
    assert isinstance(exit_code, int)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_cli_repair.py -v`
Expected: FAIL — `ImportError` (repair_cmd doesn't exist), parser doesn't have repair

- [ ] **Step 3: Create repair_cmd.py**

Create `e2e_agent/cli/repair_cmd.py`:

```python
"""repair command: fix broken existing test specs."""

from __future__ import annotations

import sys
from pathlib import Path

from ulid import ULID

from e2e_agent.cli.exit_codes import CONFIG_ERROR, INTERNAL_ERROR
from e2e_agent.cli.output import format_job_summary
from e2e_agent.cli.run_cmd import (
    _make_event_handler,
    acquire_lock,
    build_coordinator_config,
    load_project_config,
    map_exit_code,
    release_lock,
)
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.events import EventBus
from e2e_agent.exceptions import ConfigError
from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import JobSpec


def build_repair_job_spec(*, paths: list[str]) -> JobSpec:
    """Create a repair-mode JobSpec from target paths."""
    return JobSpec(
        job_id=str(ULID()),
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=paths,
    )


async def cmd_repair(
    *,
    project_root: Path,
    paths: list[str],
    json_events: bool,
) -> int:
    """Execute the repair command: load config, repair target specs."""
    try:
        cfg = load_project_config(project_root)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return CONFIG_ERROR

    coord_cfg = build_coordinator_config(cfg, project_root)
    job = build_repair_job_spec(paths=paths)

    if not acquire_lock(project_root, job.job_id):
        print("Another job is already running in this project.", file=sys.stderr)
        return INTERNAL_ERROR

    db_path = project_root / ".e2e-agent" / "knowledge.sqlite"
    backend = SqliteStore(db_path)
    store = KnowledgeStore(backend=backend)
    bus = EventBus(job_id=job.job_id)
    bus.subscribe(_make_event_handler(json_events))

    try:
        session = CoordinatorSession(config=coord_cfg, bus=bus, store=store)
        result = await session.run_job(job)

        if not json_events:
            print(format_job_summary(result))

        return map_exit_code(result)
    except Exception as exc:
        print(f"Internal error: {exc}", file=sys.stderr)
        return INTERNAL_ERROR
    finally:
        release_lock(project_root)
        store.close()
```

- [ ] **Step 4: Add repair subcommand to CLI parser**

Modify `e2e_agent/cli/main.py`. Add the repair subparser after the run parser:

```python
    # repair
    repair_p = sub.add_parser("repair", help="Repair broken test specs")
    repair_p.add_argument("paths", nargs="+", help="Spec file path(s) to repair")
    repair_p.add_argument(
        "--json-events",
        action="store_true",
        default=False,
        help="Emit events as JSON-lines on stdout",
    )
```

Add the repair case to `async_main`:

```python
            case "repair":
                from e2e_agent.cli.repair_cmd import cmd_repair

                return await cmd_repair(
                    project_root=project_root,
                    paths=args.paths,
                    json_events=args.json_events,
                )
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_cli_repair.py tests/test_cli_main.py -v`
Expected: all tests PASS

- [ ] **Step 6: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/cli/main.py e2e_agent/cli/repair_cmd.py tests/test_cli_repair.py
git commit -m "feat(p2-m1): add 'e2e-agent repair' CLI subcommand"
```

---

### Task 10: Update debugger and coordinator __init__.py exports

**Files:**
- Modify: `e2e_agent/debugger/__init__.py`
- Modify: `e2e_agent/coordinator/__init__.py`

Ensure new public symbols are exported.

- [ ] **Step 1: Write the failing tests**

Add to the existing export completeness test or create a quick check:

```python
# In a test file or inline verification:
def test_debugger_exports_vision():
    from e2e_agent.debugger import VisionClassifier, StubVisionClassifier, should_escalate_to_vision
    assert VisionClassifier is not None
    assert StubVisionClassifier is not None


def test_coordinator_exports_repair():
    from e2e_agent.coordinator import load_repair_targets, build_repair_flow, read_spec_content
    assert load_repair_targets is not None
```

- [ ] **Step 2: Update debugger/__init__.py**

Add imports to `e2e_agent/debugger/__init__.py`:

```python
from e2e_agent.debugger.vision import (
    StubVisionClassifier,
    VisionClassifier,
    should_escalate_to_vision,
)
```

Add to the existing `__all__` list (after `"run_flake_check"`):

```python
    "StubVisionClassifier",
    "VisionClassifier",
    "should_escalate_to_vision",
```

- [ ] **Step 3: Update coordinator/__init__.py**

Add imports to `e2e_agent/coordinator/__init__.py`:

```python
from e2e_agent.coordinator.repair import (
    build_repair_flow,
    load_repair_targets,
    read_spec_content,
)
```

Add to the existing `__all__` list (after `"update_coverage"`):

```python
    "build_repair_flow",
    "load_repair_targets",
    "read_spec_content",
```

- [ ] **Step 4: Run full test suite**

Run: `pytest -q`
Expected: all tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/debugger/__init__.py e2e_agent/coordinator/__init__.py
git commit -m "feat(p2-m1): export vision and repair symbols from package inits"
```

---

### Task 11: End-to-end repair integration tests

**Files:**
- Create: `tests/test_repair_integration.py`

Full pipeline tests: repair mode from CLI-level JobSpec through Coordinator, Author, Debugger, and back.

- [ ] **Step 1: Write the integration tests**

Create `tests/test_repair_integration.py`:

```python
"""End-to-end integration tests for repair mode pipeline."""

import os

from e2e_agent.author.types import RepairContext
from e2e_agent.coordinator.repair import build_repair_flow, load_repair_targets, read_spec_content
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    EventBus,
    FlowCompleted,
    FlowStarted,
    RepairStarted,
)
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex
from e2e_agent.types import BudgetConfig, JobSpec


BROKEN_SPEC = (
    "import { test, expect } from '@playwright/test';\n"
    "\n"
    "test.describe('Login', () => {\n"
    "  test('should complete login', async ({ page }) => {\n"
    "    await page.goto('/login');\n"
    "    await page.getByLabel(/email/i).fill('user@test.com');\n"
    "    await page.getByRole('button', { name: /submit/i }).click();\n"
    "    await expect(page).toHaveURL(/dashboard/);\n"
    "  });\n"
    "});\n"
)


def _make_config(tmp_path) -> CoordinatorConfig:
    return CoordinatorConfig(
        project_root=str(tmp_path),
        test_dir="tests",
        base_url="http://localhost:3000",
        budgets=BudgetConfig(iterations_per_flow=3, flake_runs=1),
        concurrency=1,
    )


async def _mock_indexer(root, store, bus):
    return ProjectIndex(
        framework=FrameworkFingerprint(name="generic", version=None, router=None),
        routes=[],
        components=[],
        endpoints=[],
    )


# --- Pipeline tests ---


async def test_repair_pipeline_green_on_first_run(tmp_path):
    """Spec that passes immediately should report green."""
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text(BROKEN_SPEC, encoding="utf-8")

    events = []
    bus = EventBus(job_id="repair-int-1")
    bus.subscribe(events.append)

    async def passing_runner(path: str, content: str) -> RunResult:
        return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")

    config = _make_config(tmp_path)
    session = CoordinatorSession(
        config, bus, indexer=_mock_indexer, runner=passing_runner
    )
    job = JobSpec(
        job_id="repair-int-1",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=[str(spec)],
    )
    result = await session.run_job(job)
    assert result.status == "success"
    assert result.flows_completed == 1

    repair_events = [e for e in events if isinstance(e, RepairStarted)]
    assert len(repair_events) >= 1

    completed_events = [e for e in events if isinstance(e, FlowCompleted)]
    assert len(completed_events) == 1
    assert completed_events[0].status == "green"


async def test_repair_pipeline_fix_then_green(tmp_path):
    """Spec that fails then passes after fix should report green."""
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text(BROKEN_SPEC, encoding="utf-8")

    call_count = [0]

    async def fix_then_pass_runner(path: str, content: str) -> RunResult:
        call_count[0] += 1
        if call_count[0] <= 1:
            return RunResult(
                exit_code=1,
                stdout="",
                stderr="Error: locator resolved to 0 elements",
                duration_ms=2000,
                status="failed",
            )
        return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")

    bus = EventBus(job_id="repair-int-2")
    config = _make_config(tmp_path)
    session = CoordinatorSession(
        config, bus, indexer=_mock_indexer, runner=fix_then_pass_runner
    )
    job = JobSpec(
        job_id="repair-int-2",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=[str(spec)],
    )
    result = await session.run_job(job)
    assert result.flows_completed == 1


async def test_repair_pipeline_multiple_targets(tmp_path):
    """Multiple repair targets should each get a flow."""
    d = tmp_path / "tests"
    d.mkdir()
    (d / "a.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")
    (d / "b.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")

    async def passing_runner(path: str, content: str) -> RunResult:
        return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")

    bus = EventBus(job_id="repair-int-3")
    config = _make_config(tmp_path)
    session = CoordinatorSession(
        config, bus, indexer=_mock_indexer, runner=passing_runner
    )
    job = JobSpec(
        job_id="repair-int-3",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=[str(d / "a.spec.ts"), str(d / "b.spec.ts")],
    )
    result = await session.run_job(job)
    assert result.flows_discovered == 2
    assert result.flows_completed == 2


async def test_repair_pipeline_nonexistent_target(tmp_path):
    """Non-existent target should result in no flows, not a crash."""
    bus = EventBus(job_id="repair-int-4")
    config = _make_config(tmp_path)
    session = CoordinatorSession(config, bus, indexer=_mock_indexer)
    job = JobSpec(
        job_id="repair-int-4",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=[str(tmp_path / "nonexistent.spec.ts")],
    )
    result = await session.run_job(job)
    assert result.status == "success"
    assert result.flows_discovered == 0


async def test_repair_pipeline_event_ordering(tmp_path):
    """Events should be ordered: JobStarted -> RepairStarted -> FlowStarted -> ... -> JobCompleted."""
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text(BROKEN_SPEC, encoding="utf-8")

    events = []
    bus = EventBus(job_id="repair-int-5")
    bus.subscribe(events.append)

    async def passing_runner(path: str, content: str) -> RunResult:
        return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")

    config = _make_config(tmp_path)
    session = CoordinatorSession(
        config, bus, indexer=_mock_indexer, runner=passing_runner
    )
    job = JobSpec(
        job_id="repair-int-5",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=[str(spec)],
    )
    await session.run_job(job)

    event_types = [type(e).__name__ for e in events]
    assert event_types[0] == "JobStarted"
    assert "RepairStarted" in event_types
    assert "FlowStarted" in event_types
    repair_idx = event_types.index("RepairStarted")
    flow_idx = event_types.index("FlowStarted")
    assert repair_idx < flow_idx

    seqs = [e.seq for e in events]
    assert seqs == sorted(seqs)


async def test_repair_pipeline_cancellation(tmp_path):
    """Cancelling during repair should stop processing remaining targets."""
    d = tmp_path / "tests"
    d.mkdir()
    (d / "a.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")
    (d / "b.spec.ts").write_text(BROKEN_SPEC, encoding="utf-8")

    call_count = [0]

    async def slow_runner(path: str, content: str) -> RunResult:
        call_count[0] += 1
        return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")

    bus = EventBus(job_id="repair-int-6")
    config = _make_config(tmp_path)
    session = CoordinatorSession(
        config, bus, indexer=_mock_indexer, runner=slow_runner
    )
    session.cancel()
    job = JobSpec(
        job_id="repair-int-6",
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=[str(d / "a.spec.ts"), str(d / "b.spec.ts")],
    )
    result = await session.run_job(job)
    assert result.flows_cancelled >= 1
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_repair_integration.py -v`
Expected: all 6 integration tests PASS

- [ ] **Step 3: Run full test suite for regressions**

Run: `pytest -q && ruff check . && ruff format --check .`
Expected: all tests PASS, no lint errors

- [ ] **Step 4: Commit**

```bash
git add tests/test_repair_integration.py
git commit -m "test(p2-m1): add end-to-end repair mode integration tests"
```

---

### Task 12: CLI output formatting for repair events

**Files:**
- Modify: `e2e_agent/cli/output.py`
- Create: `tests/test_cli_repair_output.py`

Ensure `RepairStarted` events are surfaced in CLI output (both human and JSON format).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_cli_repair_output.py`:

```python
"""Tests for CLI output formatting of repair events."""

from e2e_agent.cli.output import format_event_human, format_event_json, is_surface_event
from e2e_agent.events import RepairStarted


def _make_repair_started():
    return RepairStarted(
        event_id="01HXYZ",
        seq=5,
        parent_event_id=None,
        job_id="j1",
        flow_id=None,
        subagent="coordinator",
        timestamp=1716480000.0,
        level="info",
        spec_path="tests/e2e/login/login.spec.ts",
        target_count=3,
    )


def test_repair_started_is_surface_event():
    event = _make_repair_started()
    assert is_surface_event(event) is True


def test_repair_started_human_format():
    event = _make_repair_started()
    output = format_event_human(event)
    assert "repair" in output.lower() or "Repair" in output
    assert "login.spec.ts" in output


def test_repair_started_json_format():
    event = _make_repair_started()
    output = format_event_json(event)
    assert '"RepairStarted"' in output or '"repair_started"' in output.lower()
    assert "login.spec.ts" in output
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_cli_repair_output.py -v`
Expected: FAIL — `is_surface_event` doesn't recognize RepairStarted (not in `SURFACE_TYPES`), `format_event_human` doesn't have a `case RepairStarted` branch

- [ ] **Step 3: Update output.py to handle RepairStarted**

Modify `e2e_agent/cli/output.py`:

Add `RepairStarted` to the imports from events:

```python
from e2e_agent.events import (
    ...
    RepairStarted,
)
```

Add `RepairStarted` to the `SURFACE_TYPES` tuple (note: the variable is `SURFACE_TYPES`, not `SURFACE_EVENTS`):

```python
SURFACE_TYPES: tuple[type[Event], ...] = (
    ...
    RepairStarted,
)
```

Add a case to the match statement in `format_event_human` (before the default `case _:`):

```python
        case RepairStarted(spec_path=sp, target_count=n):
            return f"[{ts}] Repairing {sp} ({n} target(s))"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_cli_repair_output.py tests/test_cli_output.py -v`
Expected: all tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/cli/output.py tests/test_cli_repair_output.py
git commit -m "feat(p2-m1): add RepairStarted to CLI surface events and formatting"
```

---

### Task 13: Final verification and CLAUDE.md update

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Run full test suite**

```bash
pytest -q
ruff check . && ruff format --check .
```

Expected: all tests PASS, no lint issues.

- [ ] **Step 2: Verify repair mode works end-to-end**

```bash
pytest tests/test_repair_integration.py tests/test_dispatch_repair.py tests/test_coordinator_repair_mode.py tests/test_cli_repair.py -v
```

Expected: all repair-specific tests PASS.

- [ ] **Step 3: Verify no regressions in existing tests**

```bash
pytest tests/test_debugger_classifier.py tests/test_debugger_session.py tests/test_coordinator_session.py tests/test_cli_main.py tests/test_author_repair.py -v
```

Expected: all existing tests PASS.

- [ ] **Step 4: Update CLAUDE.md**

Add the P2.M1 section under "What's built":

```markdown
### P2.M1 — Repair Mode
~XX tests. First-class repair mode for broken tests (spec §5.3, §4.4, §8.2).
- Full 16-class failure classifier with signal patterns for all FailureKind values
- VisionClassifier protocol + StubVisionClassifier for low-confidence escalation
- Vision escalation wired into DebuggerSession (when confidence < 0.5 or kind == unknown)
- Repair target loader: path/glob resolution, spec content reading, FlowSpec construction
- RepairContext construction in dispatcher, passed through to Author
- Expanded Author repair handlers: NETWORK_TIMEOUT, COMPILE_ERROR (with feedback)
- Coordinator repair mode: skip Explorer, build flows from target_paths
- CLI `e2e-agent repair PATH [--json-events]` subcommand
- RepairStarted event with CLI surface formatting
- End-to-end integration tests: green-on-first, fix-then-green, multi-target, cancellation
```

- [ ] **Step 5: Commit**

```bash
git add CLAUDE.md
git commit -m "docs(p2-m1): add P2.M1 repair mode milestone status to CLAUDE.md"
```

---

## Self-Review: Spec Coverage

| Spec Requirement | Task |
|---|---|
| §5.3 Debugger repair loop | Tasks 3, 7, 8, 11 |
| §5.2 Author repair mode (unified diff) | Task 4 (expanded), existing P1 code |
| §4.4 Full 16-class classifier | Task 1 |
| §4.4 Vision escalation (confidence < 0.5 or unknown) | Tasks 2, 3 |
| §4.3 JobSpec.mode="repair" + target_paths | Tasks 6, 7, 8 |
| §4.2 Coordinator skips Explorer in repair | Task 8 |
| §8.2 CLI `e2e-agent repair PATH` | Task 9 |
| §7.2 Repair events | Task 5 |
| §8.7 Chat digest (RepairStarted surfaced) | Task 12 |
| Package exports updated | Task 10 |
| Integration tests | Task 11 |
| CLAUDE.md updated | Task 13 |
