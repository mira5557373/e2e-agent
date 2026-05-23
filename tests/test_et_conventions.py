"""Tests for convention extraction from existing test files."""

from pathlib import Path

from e2e_agent.existing_tests.conventions import extract_conventions


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


SAMPLE_TEST = """\
import { test, expect } from '@playwright/test';

test('should login successfully', async ({ page }) => {
  await page.goto('/login');
  await page.getByRole('textbox', { name: 'Email' }).fill('user@test.com');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page).toHaveURL('/dashboard');
  await expect(page.getByText('Welcome')).toBeVisible();
});
"""

CUSTOM_FIXTURE_TEST = """\
import { test } from './fixtures';
import { expect } from '@playwright/test';

test('should show profile', async ({ authenticatedPage }) => {
  await authenticatedPage.goto('/profile');
  await expect(authenticatedPage.getByTestId('profile-name')).toContainText('John');
});
"""


def test_extract_import_patterns(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert "@playwright/test" in report.import_patterns


def test_extract_selector_patterns(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert "getByRole" in report.selector_patterns
    assert "getByText" in report.selector_patterns


def test_extract_assertion_styles(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert "toHaveURL" in report.assertion_styles
    assert "toBeVisible" in report.assertion_styles


def test_extract_custom_fixtures(tmp_path):
    _write(tmp_path / "profile.spec.ts", CUSTOM_FIXTURE_TEST)

    report = extract_conventions(tmp_path)
    assert report.has_custom_fixtures is True
    assert "./fixtures" in report.import_patterns


def test_extract_testid_pattern(tmp_path):
    _write(tmp_path / "profile.spec.ts", CUSTOM_FIXTURE_TEST)

    report = extract_conventions(tmp_path)
    assert "getByTestId" in report.selector_patterns


def test_naming_pattern_kebab(tmp_path):
    _write(tmp_path / "user-login.spec.ts", SAMPLE_TEST)
    _write(tmp_path / "user-signup.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert report.naming_pattern == "kebab-case"


def test_naming_pattern_snake(tmp_path):
    _write(tmp_path / "user_login.spec.ts", SAMPLE_TEST)
    _write(tmp_path / "user_signup.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert report.naming_pattern == "snake_case"


def test_naming_pattern_single_word(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert report.naming_pattern in ("kebab-case", "flat")


def test_support_dir_detection(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)
    _write(tmp_path / "support" / "fixtures.ts", "export const test = base.extend({});")

    report = extract_conventions(tmp_path)
    assert report.has_support_dir is True


def test_auth_setup_detection(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)
    _write(tmp_path / "support" / "auth.ts", "export async function login() {}")

    report = extract_conventions(tmp_path)
    assert report.has_auth_setup is True


def test_empty_dir(tmp_path):
    report = extract_conventions(tmp_path)
    assert report.sample_count == 0
    assert report.import_patterns == []
    assert report.naming_pattern == "flat"


def test_max_sample_limit(tmp_path):
    for i in range(10):
        _write(tmp_path / f"test{i}.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path, max_sample=3)
    assert report.sample_count == 3


def test_assertion_style_tocontaintext(tmp_path):
    _write(tmp_path / "profile.spec.ts", CUSTOM_FIXTURE_TEST)

    report = extract_conventions(tmp_path)
    assert "toContainText" in report.assertion_styles


def test_fixture_names_extracted(tmp_path):
    _write(tmp_path / "login.spec.ts", SAMPLE_TEST)

    report = extract_conventions(tmp_path)
    assert "page" in report.fixture_names


def test_custom_fixture_names(tmp_path):
    _write(tmp_path / "profile.spec.ts", CUSTOM_FIXTURE_TEST)

    report = extract_conventions(tmp_path)
    assert "authenticatedPage" in report.fixture_names
