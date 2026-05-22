"""Tests for intent hash computation and dedup logic."""

from e2e_agent.explorer.dedup import dedup_flows, intent_hash
from e2e_agent.explorer.types import CandidateFlow


def _cf(route: str, intent: str, priority: str = "p2") -> CandidateFlow:
    return CandidateFlow(route=route, title=f"{route} flow", intent=intent, priority=priority)


# --- intent_hash ---


def test_intent_hash_returns_hex_string():
    h = intent_hash("/login", "login_navigation")
    assert isinstance(h, str)
    assert len(h) == 16
    assert all(c in "0123456789abcdef" for c in h)


def test_intent_hash_deterministic():
    h1 = intent_hash("/login", "login_navigation")
    h2 = intent_hash("/login", "login_navigation")
    assert h1 == h2


def test_intent_hash_different_routes():
    h1 = intent_hash("/login", "login_navigation")
    h2 = intent_hash("/signup", "signup_navigation")
    assert h1 != h2


def test_intent_hash_same_route_different_intent():
    h1 = intent_hash("/login", "login_basic")
    h2 = intent_hash("/login", "login_with_oauth")
    assert h1 != h2


# --- dedup_flows ---


def test_dedup_no_coverage():
    candidates = [_cf("/login", "login_nav"), _cf("/about", "about_nav")]
    kept, skipped = dedup_flows(candidates)
    assert len(kept) == 2
    assert len(skipped) == 0


def test_dedup_removes_covered():
    candidates = [_cf("/login", "login_nav"), _cf("/about", "about_nav")]
    covered_hash = intent_hash("/login", "login_nav")
    kept, skipped = dedup_flows(candidates, coverage_hashes={covered_hash})
    assert len(kept) == 1
    assert kept[0].route == "/about"
    assert len(skipped) == 1
    assert skipped[0][0].route == "/login"
    assert skipped[0][1] == "already_covered"


def test_dedup_removes_internal_duplicates():
    candidates = [
        _cf("/login", "login_nav"),
        _cf("/login", "login_nav"),
    ]
    kept, skipped = dedup_flows(candidates)
    assert len(kept) == 1
    assert len(skipped) == 1
    assert skipped[0][1] == "duplicate"


def test_dedup_keeps_same_route_different_intent():
    candidates = [
        _cf("/login", "login_basic"),
        _cf("/login", "login_oauth"),
    ]
    kept, skipped = dedup_flows(candidates)
    assert len(kept) == 2
    assert len(skipped) == 0


def test_dedup_empty_candidates():
    kept, skipped = dedup_flows([])
    assert kept == []
    assert skipped == []


def test_dedup_all_covered():
    candidates = [_cf("/login", "login_nav")]
    covered = {intent_hash("/login", "login_nav")}
    kept, skipped = dedup_flows(candidates, coverage_hashes=covered)
    assert len(kept) == 0
    assert len(skipped) == 1
