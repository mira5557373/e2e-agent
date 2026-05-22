"""Tests for Author template helpers and spec rendering."""

from e2e_agent.author.template import (
    render_assertion,
    selector_for_button,
    selector_for_field,
)
from e2e_agent.enums import SelectorStrategy

# --- selector_for_field ---


def test_selector_field_role_text():
    result = selector_for_field("email", SelectorStrategy.ROLE_TEXT_THEN_TESTID)
    assert result == "getByLabel(/email/i)"


def test_selector_field_role_text_underscore():
    result = selector_for_field("first_name", SelectorStrategy.ROLE_TEXT_THEN_TESTID)
    assert result == "getByLabel(/first name/i)"


def test_selector_field_testid():
    result = selector_for_field("email", SelectorStrategy.TESTID_STRICT)
    assert result == "getByTestId('email')"


def test_selector_field_css():
    result = selector_for_field("email", SelectorStrategy.CSS_FALLBACK)
    assert "locator" in result
    assert "email" in result


# --- selector_for_button ---


def test_selector_button_role_text():
    result = selector_for_button("submit", SelectorStrategy.ROLE_TEXT_THEN_TESTID)
    assert "getByRole" in result
    assert "button" in result
    assert "submit" in result


def test_selector_button_testid():
    result = selector_for_button("submit", SelectorStrategy.TESTID_STRICT)
    assert result == "getByTestId('submit-btn')"


def test_selector_button_css():
    result = selector_for_button("submit", SelectorStrategy.CSS_FALLBACK)
    assert "locator" in result
    assert "button" in result


# --- render_assertion ---


def test_render_assertion_page_loads():
    result = render_assertion("page loads without error", "/about")
    assert "waitForLoadState" in result


def test_render_assertion_content_visible():
    result = render_assertion("key content visible", "/")
    assert "toBeVisible" in result


def test_render_assertion_redirect():
    result = render_assertion("redirect to dashboard", "/login")
    assert "toHaveURL" in result
    assert "dashboard" in result


def test_render_assertion_redirect_with_article():
    result = render_assertion("user is redirected to the profile page", "/login")
    assert "toHaveURL" in result
    assert "profile" in result


def test_render_assertion_unknown():
    result = render_assertion("custom check XYZ", "/page")
    assert "// Assert:" in result
    assert "custom check XYZ" in result
