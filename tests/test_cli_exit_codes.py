"""Tests for CLI exit code constants (spec section 8.3)."""

from e2e_agent.cli.exit_codes import (
    AUTH_ERROR,
    BUDGET_EXHAUSTED,
    CONFIG_ERROR,
    INTERNAL_ERROR,
    PARTIAL,
    SUCCESS,
    TARGET_UNREACHABLE,
    USER_CANCELLED,
    VERSION_MISMATCH,
)


def test_success_is_zero():
    assert SUCCESS == 0


def test_partial_is_two():
    assert PARTIAL == 2


def test_budget_exhausted():
    assert BUDGET_EXHAUSTED == 10


def test_user_cancelled():
    assert USER_CANCELLED == 20


def test_target_unreachable():
    assert TARGET_UNREACHABLE == 30


def test_config_error():
    assert CONFIG_ERROR == 40


def test_auth_error():
    assert AUTH_ERROR == 50


def test_version_mismatch():
    assert VERSION_MISMATCH == 51


def test_internal_error():
    assert INTERNAL_ERROR == 60


def test_all_codes_are_distinct():
    codes = [
        SUCCESS,
        PARTIAL,
        BUDGET_EXHAUSTED,
        USER_CANCELLED,
        TARGET_UNREACHABLE,
        CONFIG_ERROR,
        AUTH_ERROR,
        VERSION_MISMATCH,
        INTERNAL_ERROR,
    ]
    assert len(codes) == len(set(codes))
