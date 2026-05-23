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


# --- timing ---


def test_fix_timing_adds_wait_after_goto():
    cls = _make_classification(FailureKind.TIMING)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert fix.target_kind == FailureKind.TIMING
    assert "waitForLoadState('networkidle')" in fix.patched_content
    assert "page.goto('/login')" in fix.patched_content


def test_fix_timing_adds_wait_before_click():
    cls = _make_classification(FailureKind.TIMING)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert "waitForLoadState('domcontentloaded')" in fix.patched_content


def test_fix_timing_generates_diff():
    cls = _make_classification(FailureKind.TIMING)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert fix.diff != ""
    assert "waitForLoadState" in fix.diff


# --- timeout ---


def test_fix_timeout_adds_set_timeout():
    cls = _make_classification(FailureKind.TIMEOUT)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert fix.target_kind == FailureKind.TIMEOUT
    assert "test.setTimeout(60_000)" in fix.patched_content


def test_fix_timeout_idempotent():
    content = SAMPLE_SPEC.replace(
        "test.describe('Login', () => {",
        "test.describe('Login', () => {\n  test.setTimeout(60_000);",
    )
    cls = _make_classification(FailureKind.TIMEOUT)
    fix = propose_fix(cls, content, "tests/login.spec.ts")
    assert fix.patched_content.count("test.setTimeout") == 1


def test_fix_timeout_generates_diff():
    cls = _make_classification(FailureKind.TIMEOUT)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert fix.diff != ""


# --- assertion_mismatch ---


def test_fix_assertion_mismatch_no_autofix():
    cls = _make_classification(FailureKind.ASSERTION_MISMATCH)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert fix.target_kind == FailureKind.ASSERTION_MISMATCH
    assert fix.diff == ""
    assert fix.patched_content == SAMPLE_SPEC
    assert "no auto-fix" in fix.description


# --- app_error ---


def test_fix_app_error_no_autofix():
    cls = _make_classification(FailureKind.APP_ERROR)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert fix.target_kind == FailureKind.APP_ERROR
    assert fix.diff == ""
    assert fix.patched_content == SAMPLE_SPEC
    assert "no auto-fix" in fix.description


# --- unknown ---


def test_fix_unknown_no_autofix():
    cls = _make_classification(FailureKind.UNKNOWN)
    fix = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    assert fix.diff == ""
    assert fix.patched_content == SAMPLE_SPEC


# --- edge cases ---


def test_fix_empty_content():
    cls = _make_classification(FailureKind.TIMING)
    fix = propose_fix(cls, "", "tests/x.spec.ts")
    assert fix.patched_content == ""
    assert fix.diff == ""


def test_fix_timing_idempotent():
    cls = _make_classification(FailureKind.TIMING)
    fix1 = propose_fix(cls, SAMPLE_SPEC, "tests/login.spec.ts")
    fix2 = propose_fix(cls, fix1.patched_content, "tests/login.spec.ts")
    assert fix2.patched_content.count(
        "waitForLoadState('networkidle')"
    ) == fix1.patched_content.count("waitForLoadState('networkidle')")
    assert fix2.patched_content.count(
        "waitForLoadState('domcontentloaded')"
    ) == fix1.patched_content.count("waitForLoadState('domcontentloaded')")


def test_fix_content_without_goto():
    content = (
        "import { test } from '@playwright/test';\n"
        "test('basic', async ({ page }) => {\n"
        "  await page.getByLabel(/name/i).fill('test');\n"
        "});\n"
    )
    cls = _make_classification(FailureKind.TIMING)
    fix = propose_fix(cls, content, "tests/x.spec.ts")
    assert "waitForLoadState('networkidle')" not in fix.patched_content
