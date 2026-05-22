"""Tests for Author template helpers and spec rendering."""

from e2e_agent.author.template import (
    build_selectors_used,
    extract_imports,
    render_assertion,
    render_spec,
    selector_for_button,
    selector_for_field,
)
from e2e_agent.author.types import AuthorConfig
from e2e_agent.enums import SelectorStrategy
from e2e_agent.types import FlowSpec, Viewport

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


# --- Helpers for render_spec tests ---


def _make_flow(**overrides) -> FlowSpec:
    defaults = dict(
        id="FLOW0001",
        title="About page navigation",
        start_url="http://localhost:3000/about",
        role=None,
        priority="p2",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=["page loads without error"],
        related_routes=["/about"],
        related_files=["app/about/page.tsx"],
        estimated_tokens=1500,
        tags=[],
    )
    defaults.update(overrides)
    return FlowSpec(**defaults)


def _make_config(**overrides) -> AuthorConfig:
    defaults = dict(test_dir="tests", base_url="http://localhost:3000")
    defaults.update(overrides)
    return AuthorConfig(**defaults)


# --- render_spec basic ---


def test_render_spec_basic():
    content = render_spec(_make_flow(), _make_config())
    assert "import { test, expect } from '@playwright/test';" in content
    assert "test.describe('About page navigation'" in content
    assert "page.goto('/about')" in content
    assert "waitForLoadState" in content


def test_render_spec_with_form_data():
    flow = _make_flow(
        title="Login authentication",
        start_url="http://localhost:3000/login",
        required_data={"email": "user@example.com", "password": "secret"},
        must_assert=["redirect to dashboard"],
    )
    content = render_spec(flow, _make_config())
    assert "getByLabel(/email/i)" in content
    assert ".fill('user@example.com')" in content
    assert "getByLabel(/password/i)" in content
    assert ".fill('secret')" in content
    assert ".click()" in content
    assert "dashboard" in content


def test_render_spec_testid_strategy():
    flow = _make_flow(
        required_data={"email": "test@test.com"},
    )
    config = _make_config(selector_strategy=SelectorStrategy.TESTID_STRICT)
    content = render_spec(flow, config)
    assert "getByTestId('email')" in content
    assert "getByTestId('submit-btn')" in content


def test_render_spec_with_auth_role():
    flow = _make_flow(role="admin")
    content = render_spec(flow, _make_config())
    assert "storageState" in content
    assert "admin" in content


def test_render_spec_no_auth_role():
    flow = _make_flow(role=None)
    content = render_spec(flow, _make_config())
    assert "storageState" not in content


def test_render_spec_ends_with_newline():
    content = render_spec(_make_flow(), _make_config())
    assert content.endswith("\n")


# --- extract_imports ---


def test_extract_imports():
    content = render_spec(_make_flow(), _make_config())
    imports = extract_imports(content)
    assert len(imports) >= 1
    assert any("@playwright/test" in imp for imp in imports)


def test_extract_imports_empty():
    assert extract_imports("no imports here\njust code") == []


# --- build_selectors_used ---


def test_build_selectors_used_with_data():
    flow = _make_flow(required_data={"email": "a@b.com", "password": "x"})
    config = _make_config()
    selectors = build_selectors_used(flow, config)
    assert "navigation" in selectors
    assert "email_input" in selectors
    assert "password_input" in selectors
    assert "submit_button" in selectors


def test_build_selectors_used_no_form_data():
    flow = _make_flow(required_data={})
    selectors = build_selectors_used(flow, _make_config())
    assert "navigation" in selectors
    assert len(selectors) == 1


def test_render_spec_title_with_single_quote():
    flow = _make_flow(title="User's profile page")
    content = render_spec(flow, _make_config())
    assert "User\\'s profile page" in content


def test_render_spec_empty_must_assert():
    flow = _make_flow(must_assert=[])
    content = render_spec(flow, _make_config())
    assert "test.describe" in content
    assert content.endswith("\n")


# --- viewport / a11y / visual regression ---


def test_render_spec_multi_viewport():
    flow = _make_flow()
    config = _make_config(
        viewports=[
            Viewport(name="desktop", width=1280, height=800),
            Viewport(name="mobile", width=375, height=812, is_mobile=True),
        ]
    )
    content = render_spec(flow, config)
    assert "VIEWPORTS" in content
    assert "desktop" in content
    assert "mobile" in content
    assert "browser.newContext" in content
    assert "context.close()" in content


def test_render_spec_single_viewport_no_loop():
    flow = _make_flow()
    config = _make_config(viewports=[Viewport(name="desktop", width=1280, height=800)])
    content = render_spec(flow, config)
    assert "VIEWPORTS" not in content
    assert "browser.newContext" not in content


def test_render_spec_a11y_block():
    flow = _make_flow()
    config = _make_config(a11y=True)
    content = render_spec(flow, config)
    assert "AxeBuilder" in content
    assert "accessibility violations" in content
    assert "results.violations" in content


def test_render_spec_visual_regression_block():
    flow = _make_flow()
    config = _make_config(visual_regression=True)
    content = render_spec(flow, config)
    assert "toHaveScreenshot" in content
    assert "visual snapshot" in content


def test_render_spec_all_features():
    flow = _make_flow(
        required_data={"email": "a@b.com"},
        must_assert=["page loads without error"],
    )
    config = _make_config(
        viewports=[
            Viewport(name="desktop", width=1280, height=800),
            Viewport(name="mobile", width=375, height=812, is_mobile=True),
        ],
        a11y=True,
        visual_regression=True,
    )
    content = render_spec(flow, config)
    assert "VIEWPORTS" in content
    assert "AxeBuilder" in content
    assert "toHaveScreenshot" in content
    assert ".fill(" in content


def test_render_spec_a11y_import():
    flow = _make_flow()
    config = _make_config(a11y=True)
    content = render_spec(flow, config)
    imports = extract_imports(content)
    assert any("AxeBuilder" in imp for imp in imports)
