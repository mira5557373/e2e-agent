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
    goto_idx = next(i for i, ln in enumerate(lines) if "page.goto" in ln)
    wait_after = any(
        "waitFor" in lines[j] for j in range(goto_idx + 1, min(goto_idx + 3, len(lines)))
    )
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
