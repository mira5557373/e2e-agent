"""Tests for the pre-handoff validation loop (spec section 5.2)."""

from e2e_agent.author.types import ValidationResult
from e2e_agent.author.validate import run_validation_loop


class _CountingValidator:
    """Mock validator that passes on the Nth call."""

    def __init__(self, pass_on: int = 1):
        self.calls = 0
        self._pass_on = pass_on

    async def __call__(self) -> ValidationResult:
        self.calls += 1
        if self.calls >= self._pass_on:
            return ValidationResult(typecheck_ok=True, lint_ok=True)
        return ValidationResult(
            typecheck_ok=False,
            lint_ok=False,
            typecheck_errors=[f"error on attempt {self.calls}"],
        )


async def _always_pass() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


async def _always_fail() -> ValidationResult:
    return ValidationResult(
        typecheck_ok=False,
        lint_ok=False,
        typecheck_errors=["TS2304: Cannot find name 'x'"],
    )


async def test_validation_passes_first_attempt():
    passed, history = await run_validation_loop(_always_pass)
    assert passed is True
    assert len(history) == 1
    assert history[0].ok is True


async def test_validation_fails_all_attempts():
    passed, history = await run_validation_loop(_always_fail, max_attempts=3)
    assert passed is False
    assert len(history) == 3
    assert all(not r.ok for r in history)


async def test_validation_passes_second_attempt():
    validator = _CountingValidator(pass_on=2)
    passed, history = await run_validation_loop(validator, max_attempts=3)
    assert passed is True
    assert len(history) == 2
    assert not history[0].ok
    assert history[1].ok


async def test_validation_max_attempts_respected():
    validator = _CountingValidator(pass_on=10)
    passed, history = await run_validation_loop(validator, max_attempts=3)
    assert passed is False
    assert len(history) == 3
    assert validator.calls == 3


async def test_validation_stops_on_success():
    validator = _CountingValidator(pass_on=1)
    passed, history = await run_validation_loop(validator, max_attempts=5)
    assert passed is True
    assert len(history) == 1
    assert validator.calls == 1


async def test_validation_single_attempt():
    passed, history = await run_validation_loop(_always_fail, max_attempts=1)
    assert passed is False
    assert len(history) == 1


async def test_validation_returns_error_details():
    passed, history = await run_validation_loop(_always_fail, max_attempts=1)
    assert history[0].typecheck_errors == ["TS2304: Cannot find name 'x'"]
