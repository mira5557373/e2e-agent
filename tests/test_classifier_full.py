"""Tests for full 16-class failure classifier."""

from e2e_agent.debugger.classifier import SIGNALS, SUGGESTED_FIX, classify, extract_signals
from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import FailureKind


def _make_run(stderr: str = "", stdout: str = "") -> RunResult:
    return RunResult(exit_code=1, stdout=stdout, stderr=stderr, duration_ms=5000, status="failed")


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
