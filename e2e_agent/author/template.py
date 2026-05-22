"""Playwright spec template generation (spec section 5.2).

Phase 1 uses deterministic templates. LLM-powered generation replaces
these when the Claude Agent SDK integration lands.
"""

from __future__ import annotations

from e2e_agent.enums import SelectorStrategy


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
