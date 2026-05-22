"""Tests for quick scan: route -> CandidateFlow derivation."""

from e2e_agent.explorer.scan import is_api_route, quick_scan
from e2e_agent.indexer.types import (
    FrameworkFingerprint,
    ProjectIndex,
    RouteInfo,
)


def _make_index(routes: list[RouteInfo]) -> ProjectIndex:
    return ProjectIndex(framework=FrameworkFingerprint(name="nextjs"), routes=routes)


def test_quick_scan_basic():
    index = _make_index(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    assert len(result) == 2
    routes = {c.route for c in result}
    assert routes == {"/", "/about"}


def test_quick_scan_skips_api_routes():
    index = _make_index(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/api/users", file_path="app/api/users/route.ts"),
            RouteInfo(path="/api/users/[id]", file_path="app/api/users/[id]/route.ts"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    assert len(result) == 1
    assert result[0].route == "/"


def test_quick_scan_sets_priority():
    index = _make_index(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/login", file_path="app/login/page.tsx"),
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
            RouteInfo(path="/dashboard", file_path="app/dashboard/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    priorities = {c.route: c.priority for c in result}
    assert priorities["/"] == "p0"
    assert priorities["/login"] == "p0"
    assert priorities["/about"] == "p2"
    assert priorities["/dashboard"] == "p1"


def test_quick_scan_sets_title():
    index = _make_index(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    home = [c for c in result if c.route == "/"][0]
    about = [c for c in result if c.route == "/about"][0]
    assert home.title == "Home page load"
    assert "About" in about.title


def test_quick_scan_sets_intent():
    index = _make_index(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    home = [c for c in result if c.route == "/"][0]
    about = [c for c in result if c.route == "/about"][0]
    assert home.intent == "home_page_load"
    assert "about" in about.intent


def test_quick_scan_sets_related_files():
    index = _make_index(
        [
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    assert result[0].related_files == ["app/about/page.tsx"]


def test_quick_scan_sets_related_routes():
    index = _make_index(
        [
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    assert result[0].related_routes == ["/about"]


def test_quick_scan_tags_dynamic_routes():
    index = _make_index(
        [
            RouteInfo(
                path="/blog/[slug]",
                file_path="app/blog/[slug]/page.tsx",
                dynamic_segments=["slug"],
            ),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    assert "dynamic" in result[0].tags


def test_quick_scan_tags_layout_routes():
    index = _make_index(
        [
            RouteInfo(path="/about", file_path="app/about/page.tsx", has_layout=True),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    assert "has_layout" in result[0].tags


def test_quick_scan_must_assert_includes_page_loads():
    index = _make_index(
        [
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    assert "page loads without error" in result[0].must_assert


def test_quick_scan_empty_routes():
    index = _make_index([])
    result = quick_scan(index, "http://localhost:3000")
    assert result == []


def test_quick_scan_dynamic_route_title():
    index = _make_index(
        [
            RouteInfo(
                path="/blog/[slug]",
                file_path="app/blog/[slug]/page.tsx",
                dynamic_segments=["slug"],
            ),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    assert "Blog" in result[0].title
    assert "Detail" in result[0].title


def test_quick_scan_prompt_boosts_p2_to_p1():
    index = _make_index(
        [
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
            RouteInfo(path="/blog", file_path="app/blog/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000", prompt="test the about page")
    about = [c for c in result if c.route == "/about"][0]
    blog = [c for c in result if c.route == "/blog"][0]
    assert about.priority == "p1"
    assert "prompt_match" in about.tags
    assert blog.priority == "p2"
    assert "prompt_match" not in blog.tags


def test_quick_scan_prompt_boosts_p1_to_p0():
    index = _make_index(
        [
            RouteInfo(path="/search", file_path="app/search/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000", prompt="verify search works")
    assert result[0].priority == "p0"
    assert "prompt_match" in result[0].tags


def test_quick_scan_prompt_does_not_boost_p0():
    index = _make_index(
        [
            RouteInfo(path="/login", file_path="app/login/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000", prompt="test login")
    assert result[0].priority == "p0"


def test_quick_scan_no_prompt_no_boost():
    index = _make_index(
        [
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    assert result[0].priority == "p2"
    assert "prompt_match" not in result[0].tags


def test_quick_scan_prompt_ignores_dynamic_segments():
    index = _make_index(
        [
            RouteInfo(
                path="/blog/[slug]", file_path="app/blog/[slug]/page.tsx", dynamic_segments=["slug"]
            ),
        ]
    )
    result = quick_scan(index, "http://localhost:3000", prompt="test blog pages")
    assert result[0].priority == "p1"
    assert "prompt_match" in result[0].tags


def test_quick_scan_prompt_matches_hyphenated_segments():
    index = _make_index(
        [
            RouteInfo(path="/forgot-password", file_path="app/forgot-password/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000", prompt="test forgot flow")
    assert "prompt_match" in result[0].tags


def test_quick_scan_prompt_tags_p0_without_boost():
    index = _make_index(
        [
            RouteInfo(path="/login", file_path="app/login/page.tsx"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000", prompt="test login")
    assert result[0].priority == "p0"
    assert "prompt_match" in result[0].tags


def test_is_api_route_exact_api():
    assert is_api_route("/api") is True


def test_is_api_route_api_subpath():
    assert is_api_route("/api/users") is True


def test_is_api_route_non_api():
    assert is_api_route("/about") is False


def test_is_api_route_api_prefix_not_subpath():
    assert is_api_route("/apartment") is False
    assert is_api_route("/api-docs") is False
    assert is_api_route("/applied") is False


def test_quick_scan_does_not_filter_api_prefix_routes():
    index = _make_index(
        [
            RouteInfo(path="/apartment", file_path="app/apartment/page.tsx"),
            RouteInfo(path="/api/users", file_path="app/api/users/route.ts"),
        ]
    )
    result = quick_scan(index, "http://localhost:3000")
    assert len(result) == 1
    assert result[0].route == "/apartment"
