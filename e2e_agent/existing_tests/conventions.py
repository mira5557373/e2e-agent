"""Extract naming/selector/assertion conventions from existing test files."""

from __future__ import annotations

import re
from pathlib import Path

from e2e_agent.existing_tests.scanner import list_test_files
from e2e_agent.existing_tests.types import ConventionReport

_IMPORT_RE = re.compile(r"""from\s+['"](.+?)['"]""")
_SELECTOR_RE = re.compile(
    r"(getByRole|getByText|getByTestId|getByLabel|getByPlaceholder|getByAltText|locator)\s*\("
)
_ASSERT_RE = re.compile(
    r"\.(toHaveURL|toBeVisible|toBeHidden|toHaveText|toContainText|toBeTruthy|"
    r"toHaveCount|toHaveValue|toBeChecked|toBeEnabled|toBeDisabled|toHaveAttribute|"
    r"toHaveClass|toHaveCSS|toHaveId|toHaveScreenshot|toMatchSnapshot)\s*\("
)
_EXTEND_RE = re.compile(r"\.extend\s*[<(]")
_FIXTURE_PARAM_RE = re.compile(r"async\s*\(\s*\{([^}]+)\}\s*\)")


def extract_conventions(
    test_dir: Path,
    *,
    max_sample: int = 10,
) -> ConventionReport:
    """Analyze existing test files for patterns the Author should follow."""
    files = list_test_files(test_dir)
    sampled = files[:max_sample]

    import_set: set[str] = set()
    selector_set: set[str] = set()
    assert_set: set[str] = set()
    fixture_set: set[str] = set()
    has_custom_fixtures = False
    filenames: list[str] = []

    for info in sampled:
        p = Path(info.path)
        filenames.append(p.stem.replace(".spec", "").replace(".test", ""))
        try:
            content = p.read_text(encoding="utf-8")
        except OSError:
            continue

        for m in _IMPORT_RE.finditer(content):
            import_set.add(m.group(1))
        for m in _SELECTOR_RE.finditer(content):
            selector_set.add(m.group(1))
        for m in _ASSERT_RE.finditer(content):
            assert_set.add(m.group(1))
        for m in _FIXTURE_PARAM_RE.finditer(content):
            for name in m.group(1).split(","):
                name = name.strip()
                if name:
                    fixture_set.add(name)
        if _EXTEND_RE.search(content):
            has_custom_fixtures = True
        for imp in _IMPORT_RE.findall(content):
            if imp.startswith("."):
                has_custom_fixtures = True

    support_dir = test_dir / "support"
    has_support = support_dir.is_dir()
    has_auth = (support_dir / "auth.ts").is_file() or (support_dir / "auth.js").is_file()

    return ConventionReport(
        import_patterns=sorted(import_set),
        fixture_names=sorted(fixture_set),
        naming_pattern=_detect_naming(filenames),
        assertion_styles=sorted(assert_set),
        selector_patterns=sorted(selector_set),
        sample_count=len(sampled),
        has_support_dir=has_support,
        has_auth_setup=has_auth,
        has_custom_fixtures=has_custom_fixtures,
    )


def _detect_naming(stems: list[str]) -> str:
    if not stems:
        return "flat"
    kebab = sum(1 for s in stems if "-" in s)
    snake = sum(1 for s in stems if "_" in s)
    camel = sum(1 for s in stems if re.search(r"[a-z][A-Z]", s))
    if kebab == 0 and snake == 0 and camel == 0:
        return "flat"
    if kebab >= snake and kebab >= camel:
        return "kebab-case"
    if snake >= camel:
        return "snake_case"
    return "camelCase"
