"""Tests for existing_tests type construction and defaults."""

from e2e_agent.existing_tests.types import ConventionReport, CoverageEntry, TestFileInfo


def test_test_file_info():
    info = TestFileInfo(
        path="/app/tests/login.spec.ts",
        relative_path="tests/login.spec.ts",
        size_bytes=1024,
        line_count=45,
    )
    assert info.path == "/app/tests/login.spec.ts"
    assert info.relative_path == "tests/login.spec.ts"
    assert info.size_bytes == 1024
    assert info.line_count == 45


def test_convention_report_defaults():
    report = ConventionReport(
        import_patterns=["@playwright/test"],
        fixture_names=["page"],
        naming_pattern="kebab-case",
        assertion_styles=["toHaveURL", "toBeVisible"],
        selector_patterns=["getByRole", "getByTestId"],
        sample_count=3,
    )
    assert report.sample_count == 3
    assert report.has_support_dir is False
    assert report.has_auth_setup is False
    assert report.has_custom_fixtures is False


def test_convention_report_with_extras():
    report = ConventionReport(
        import_patterns=[],
        fixture_names=[],
        naming_pattern="camelCase",
        assertion_styles=[],
        selector_patterns=[],
        sample_count=0,
        has_support_dir=True,
        has_auth_setup=True,
        has_custom_fixtures=True,
    )
    assert report.has_support_dir is True
    assert report.has_auth_setup is True
    assert report.has_custom_fixtures is True


def test_coverage_entry():
    entry = CoverageEntry(
        route="/login",
        test_files=["tests/login.spec.ts"],
        assertions=5,
    )
    assert entry.route == "/login"
    assert entry.test_files == ["tests/login.spec.ts"]
    assert entry.assertions == 5


def test_coverage_entry_multiple_files():
    entry = CoverageEntry(
        route="/dashboard",
        test_files=["tests/dash.spec.ts", "tests/dash-nav.spec.ts"],
        assertions=12,
    )
    assert len(entry.test_files) == 2
