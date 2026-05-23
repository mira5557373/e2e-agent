"""Tests for fix proposer: generates patches for classified failures."""

from e2e_agent.debugger.proposer import propose_fix
from e2e_agent.enums import FailureKind
from e2e_agent.types import ClassifiedFailure


def _make_classification(kind: FailureKind) -> ClassifiedFailure:
    return ClassifiedFailure(
        kind=kind,
        confidence=0.9,
        rationale=f"matched {kind.value} signals",
        suggested_fix="none",
    )


SAMPLE_SPEC = (
    "import { test, expect } from '@playwright/test';\n"
    "\n"
    "test.describe('Login', () => {\n"
    "  test('should complete login', async ({ page }) => {\n"
    "    await page.goto('/login');\n"
    "    await page.getByLabel(/email/i).fill('user@test.com');\n"
    "    await page.getByLabel(/password/i).fill('secret');\n"
    "    await page.getByRole('button', { name: /submit/i }).click();\n"
    "    await expect(page).toHaveURL(/dashboard/);\n"
    "  });\n"
    "});\n"
)


# --- selector_not_found ---


def test_fix_selector_not_found_swaps_labels():
    cls = _make_classification(FailureKind.SELECTOR_NOT_FOUND)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert fix.target_kind == FailureKind.SELECTOR_NOT_FOUND
    assert "getByTestId" in fix.patched_content
    assert "getByLabel(/email/i)" not in fix.patched_content


def test_fix_selector_not_found_swaps_buttons():
    cls = _make_classification(FailureKind.SELECTOR_NOT_FOUND)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert "getByTestId('submit-btn')" in fix.patched_content
    assert "getByRole('button'" not in fix.patched_content


def test_fix_selector_not_found_generates_diff():
    cls = _make_classification(FailureKind.SELECTOR_NOT_FOUND)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert "--- a/tests/login.spec.ts" in fix.diff
    assert "+++ b/tests/login.spec.ts" in fix.diff
    assert "-" in fix.diff
    assert "+" in fix.diff


def test_fix_selector_not_found_description():
    cls = _make_classification(FailureKind.SELECTOR_NOT_FOUND)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert "selector" in fix.description.lower()


# --- selector_ambiguous ---


def test_fix_selector_ambiguous_adds_first():
    cls = _make_classification(FailureKind.SELECTOR_AMBIGUOUS)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert fix.target_kind == FailureKind.SELECTOR_AMBIGUOUS
    assert ".first()" in fix.patched_content


def test_fix_selector_ambiguous_before_fill():
    cls = _make_classification(FailureKind.SELECTOR_AMBIGUOUS)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert ".first().fill(" in fix.patched_content


def test_fix_selector_ambiguous_before_click():
    cls = _make_classification(FailureKind.SELECTOR_AMBIGUOUS)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert ".first().click()" in fix.patched_content


def test_fix_selector_ambiguous_generates_diff():
    cls = _make_classification(FailureKind.SELECTOR_AMBIGUOUS)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert fix.diff != ""
