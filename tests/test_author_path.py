"""Tests for spec path derivation (spec section 5.2 file location policy)."""

from e2e_agent.author.path import derive_spec_path, flow_group, flow_slug
from e2e_agent.types import FlowSpec


def _make_flow(start_url: str, title: str) -> FlowSpec:
    return FlowSpec(
        id="FLOW0001",
        title=title,
        start_url=start_url,
        role=None,
        priority="p2",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=[],
        related_routes=[],
        related_files=[],
        estimated_tokens=1500,
        tags=[],
    )


# --- flow_group ---


def test_flow_group_basic():
    assert flow_group("http://localhost:3000/about") == "about"


def test_flow_group_nested_route():
    assert flow_group("http://localhost:3000/checkout/payment") == "checkout"


def test_flow_group_root():
    assert flow_group("http://localhost:3000/") == "home"


def test_flow_group_root_no_trailing_slash():
    assert flow_group("http://localhost:3000") == "home"


def test_flow_group_dynamic_segment_skipped():
    assert flow_group("http://localhost:3000/blog/[slug]") == "blog"


def test_flow_group_uppercase_normalized():
    assert flow_group("http://localhost:3000/Dashboard") == "dashboard"


# --- flow_slug ---


def test_flow_slug_basic():
    assert flow_slug("About page navigation") == "about-page-navigation"


def test_flow_slug_special_chars():
    assert flow_slug("Login (OAuth 2.0)") == "login-oauth-2-0"


def test_flow_slug_spaces_and_dashes():
    assert flow_slug("  Hello World -- Test  ") == "hello-world-test"


def test_flow_slug_empty():
    assert flow_slug("") == "untitled"


def test_flow_slug_single_word():
    assert flow_slug("Checkout") == "checkout"


# --- derive_spec_path ---


def test_derive_spec_path_basic():
    flow = _make_flow("http://localhost:3000/about", "About page navigation")
    assert derive_spec_path(flow, "tests") == "tests/about/about-page-navigation.spec.ts"


def test_derive_spec_path_root():
    flow = _make_flow("http://localhost:3000/", "Home page load")
    assert derive_spec_path(flow, "tests") == "tests/home/home-page-load.spec.ts"


def test_derive_spec_path_nested():
    flow = _make_flow("http://localhost:3000/checkout/payment", "Checkout payment flow")
    assert derive_spec_path(flow, "tests") == "tests/checkout/checkout-payment-flow.spec.ts"


def test_derive_spec_path_dynamic():
    flow = _make_flow("http://localhost:3000/blog/[slug]", "Blog detail page")
    assert derive_spec_path(flow, "tests") == "tests/blog/blog-detail-page.spec.ts"


def test_derive_spec_path_custom_test_dir():
    flow = _make_flow("http://localhost:3000/about", "About page")
    assert derive_spec_path(flow, "e2e") == "e2e/about/about-page.spec.ts"
