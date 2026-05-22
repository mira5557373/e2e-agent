"""Tests for route priority classification (spec section 4.3, 5.1)."""

from e2e_agent.explorer.priority import classify_priority

# --- P0: critical user paths ---


def test_index_route_is_p0():
    assert classify_priority("/") == "p0"


def test_explicit_is_index_flag():
    assert classify_priority("/custom-landing", is_index=True) == "p0"


def test_login_routes_are_p0():
    assert classify_priority("/login") == "p0"
    assert classify_priority("/auth/login") == "p0"
    assert classify_priority("/signin") == "p0"
    assert classify_priority("/sign-in") == "p0"


def test_signup_routes_are_p0():
    assert classify_priority("/signup") == "p0"
    assert classify_priority("/sign-up") == "p0"
    assert classify_priority("/register") == "p0"
    assert classify_priority("/auth/register") == "p0"


def test_checkout_routes_are_p0():
    assert classify_priority("/checkout") == "p0"
    assert classify_priority("/checkout/payment") == "p0"
    assert classify_priority("/payment") == "p0"


def test_password_reset_routes_are_p0():
    assert classify_priority("/reset-password") == "p0"
    assert classify_priority("/forgot-password") == "p0"
    assert classify_priority("/auth/reset-password") == "p0"


# --- P1: secondary user goals ---


def test_search_is_p1():
    assert classify_priority("/search") == "p1"
    assert classify_priority("/search/results") == "p1"


def test_profile_is_p1():
    assert classify_priority("/profile") == "p1"
    assert classify_priority("/profile/edit") == "p1"


def test_settings_is_p1():
    assert classify_priority("/settings") == "p1"
    assert classify_priority("/account/settings") == "p1"


def test_dashboard_is_p1():
    assert classify_priority("/dashboard") == "p1"
    assert classify_priority("/admin/dashboard") == "p1"


def test_cart_is_p1():
    assert classify_priority("/cart") == "p1"


# --- P2: edge cases ---


def test_static_pages_are_p2():
    assert classify_priority("/about") == "p2"
    assert classify_priority("/terms") == "p2"
    assert classify_priority("/privacy") == "p2"
    assert classify_priority("/blog") == "p2"
    assert classify_priority("/contact") == "p2"


# --- Dynamic routes ---


def test_dynamic_routes_classified_by_base():
    assert classify_priority("/blog/[slug]") == "p2"
    assert classify_priority("/checkout/[id]") == "p0"
    assert classify_priority("/profile/[userId]") == "p1"


def test_catch_all_routes_classified_by_base():
    assert classify_priority("/docs/[...slug]") == "p2"
    assert classify_priority("/checkout/[...steps]") == "p0"


# --- Case insensitivity ---


def test_case_insensitive():
    assert classify_priority("/Login") == "p0"
    assert classify_priority("/CHECKOUT") == "p0"
    assert classify_priority("/Search") == "p1"
    assert classify_priority("/ABOUT") == "p2"
