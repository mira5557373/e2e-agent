"""Tests for repair mode: failure-specific fixes and diff generation."""

from e2e_agent.author.repair import apply_failure_fix, generate_repair_diff
from e2e_agent.author.types import AuthorConfig, RepairContext
from e2e_agent.enums import FailureKind
from e2e_agent.types import ClassifiedFailure


def _make_repair(kind: FailureKind, content: str) -> RepairContext:
    return RepairContext(
        existing_content=content,
        failure=ClassifiedFailure(
            kind=kind,
            confidence=0.9,
            rationale="test",
            suggested_fix="none",
        ),
    )


def _make_config(**overrides) -> AuthorConfig:
    defaults = dict(test_dir="tests", base_url="http://localhost:3000")
    defaults.update(overrides)
    return AuthorConfig(**defaults)


SAMPLE_SPEC = (
    "import { test, expect } from '@playwright/test';\n"
    "\n"
    "test.describe('Login', () => {\n"
    "  test('should login', async ({ page }) => {\n"
    "    await page.goto('/login');\n"
    "    await page.getByLabel(/email/i).fill('user@test.com');\n"
    "    await page.getByRole('button', { name: /submit/i }).click();\n"
    "    await expect(page).toHaveURL(/dashboard/);\n"
    "  });\n"
    "});\n"
)


# --- apply_failure_fix ---


def test_apply_timing_fix():
    repair = _make_repair(FailureKind.TIMING, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, repair, _make_config())
    assert "waitForLoadState" in result
    assert "page.goto" in result


def test_apply_selector_not_found_fix():
    repair = _make_repair(FailureKind.SELECTOR_NOT_FOUND, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, repair, _make_config())
    assert "getByTestId" in result
    assert "getByLabel(/email/i)" not in result


def test_apply_selector_ambiguous_fix():
    repair = _make_repair(FailureKind.SELECTOR_AMBIGUOUS, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, repair, _make_config())
    assert "getByTestId" in result


def test_apply_auth_invalid_fix():
    repair = _make_repair(FailureKind.AUTH_INVALID, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, repair, _make_config())
    assert "import { login }" in result or "support/auth" in result


def test_apply_timeout_fix():
    repair = _make_repair(FailureKind.TIMEOUT, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, repair, _make_config())
    assert "test.setTimeout" in result


def test_apply_unknown_returns_unchanged():
    repair = _make_repair(FailureKind.UNKNOWN, SAMPLE_SPEC)
    result = apply_failure_fix(SAMPLE_SPEC, repair, _make_config())
    assert result == SAMPLE_SPEC


# --- generate_repair_diff ---


def test_generate_repair_diff_basic():
    existing = "line1\nline2\nline3\n"
    repaired = "line1\nline2_changed\nline3\n"
    diff = generate_repair_diff(existing, repaired, "tests/login.spec.ts")
    assert "--- a/tests/login.spec.ts" in diff
    assert "+++ b/tests/login.spec.ts" in diff
    assert "-line2" in diff
    assert "+line2_changed" in diff


def test_generate_repair_diff_no_changes():
    content = "same\ncontent\n"
    diff = generate_repair_diff(content, content, "tests/x.spec.ts")
    assert diff == ""
