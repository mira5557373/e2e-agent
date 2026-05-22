"""Playwright spec template generation (spec section 5.2).

Phase 1 uses deterministic templates. LLM-powered generation replaces
these when the Claude Agent SDK integration lands.
"""

from __future__ import annotations

from urllib.parse import urlparse

from e2e_agent.author.types import AuthorConfig
from e2e_agent.enums import SelectorStrategy
from e2e_agent.types import FlowSpec


def selector_for_field(field_name: str, strategy: SelectorStrategy) -> str:
    """Generate a Playwright locator expression for a form field."""
    label = field_name.replace("_", " ")
    if strategy == SelectorStrategy.ROLE_TEXT_THEN_TESTID:
        return f"getByLabel(/{label}/i)"
    if strategy == SelectorStrategy.TESTID_STRICT:
        return f"getByTestId('{field_name}')"
    return f"locator('[name=\"{field_name}\"]')"


def selector_for_button(label: str, strategy: SelectorStrategy) -> str:
    """Generate a Playwright locator expression for a button."""
    if strategy == SelectorStrategy.ROLE_TEXT_THEN_TESTID:
        return f"getByRole('button', {{ name: /{label}/i }})"
    if strategy == SelectorStrategy.TESTID_STRICT:
        return f"getByTestId('{label}-btn')"
    return "locator('button[type=\"submit\"]')"


def render_assertion(assertion: str, route: str) -> str:
    """Convert a must_assert string to a Playwright assertion statement."""
    a = assertion.lower()
    if "page loads" in a or "without error" in a:
        return "await page.waitForLoadState('networkidle');"
    if "visible" in a or "content visible" in a:
        return "await expect(page.locator('body')).toBeVisible();"
    if "redirect" in a:
        target = _extract_redirect_target(assertion)
        return f"await expect(page).toHaveURL(/{target}/);"
    return f"// Assert: {assertion}"


def _extract_redirect_target(assertion: str) -> str:
    """Extract the target path from a redirect assertion string."""
    words = assertion.lower().split()
    skip = {"the", "a", "an"}
    for i, w in enumerate(words):
        if w in ("to", "->"):
            for j in range(i + 1, len(words)):
                if words[j] not in skip:
                    return words[j].strip("/").rstrip(".")
    return ".*"


def render_spec(flow: FlowSpec, config: AuthorConfig) -> str:
    """Render a Playwright TypeScript spec from a FlowSpec."""
    lines: list[str] = []
    lines.append("import { test, expect } from '@playwright/test';")
    lines.append("")

    route = _extract_route(flow.start_url)
    lines.append(f"test.describe('{_escape_ts(flow.title)}', () => {{")

    if flow.role:
        lines.append(f"  test.use({{ storageState: '.e2e-agent/auth/{flow.role}.json' }});")
        lines.append("")

    action = _test_action(flow)
    lines.append(f"  test('should {action}', async ({{ page }}) => {{")
    lines.append(f"    await page.goto('{route}');")
    _add_form_fills(lines, flow, config, indent=4)
    _add_assertions(lines, flow, route, indent=4)
    lines.append("  });")
    lines.append("});")
    lines.append("")
    return "\n".join(lines)


def extract_imports(content: str) -> list[str]:
    """Extract import statements from rendered spec content."""
    return [line for line in content.split("\n") if line.startswith("import ")]


def build_selectors_used(flow: FlowSpec, config: AuthorConfig) -> dict[str, str]:
    """Build the selectors_used mapping for a DraftSpec."""
    selectors: dict[str, str] = {}
    route = _extract_route(flow.start_url)
    selectors["navigation"] = f"page.goto('{route}')"
    for field_name in flow.required_data:
        key = f"{field_name}_input"
        selectors[key] = selector_for_field(field_name, config.selector_strategy)
    if flow.required_data:
        selectors["submit_button"] = selector_for_button("submit", config.selector_strategy)
    return selectors


def _extract_route(start_url: str) -> str:
    return urlparse(start_url).path or "/"


def _escape_ts(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'")


def _test_action(flow: FlowSpec) -> str:
    title = flow.title.lower()
    if any(w in title for w in ("login", "sign in", "signin", "auth")):
        return "complete login"
    if any(w in title for w in ("signup", "sign up", "register")):
        return "complete registration"
    if any(w in title for w in ("checkout", "payment", "purchase")):
        return "complete checkout"
    simplified = (
        title.replace(" page", "").replace(" navigation", "").replace(" load", "")
    ).strip()
    return f"load {simplified}" if simplified else "load page"


def _add_form_fills(lines: list[str], flow: FlowSpec, config: AuthorConfig, indent: int) -> None:
    pad = " " * indent
    for key, value in flow.required_data.items():
        sel = selector_for_field(key, config.selector_strategy)
        lines.append(f"{pad}await page.{sel}.fill('{_escape_ts(str(value))}');")
    if flow.required_data:
        btn = selector_for_button("submit", config.selector_strategy)
        lines.append(f"{pad}await page.{btn}.click();")


def _add_assertions(lines: list[str], flow: FlowSpec, route: str, indent: int) -> None:
    pad = " " * indent
    for assertion in flow.must_assert:
        lines.append(f"{pad}{render_assertion(assertion, route)}")
