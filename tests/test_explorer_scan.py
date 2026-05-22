"""Tests for quick scan: route -> CandidateFlow derivation."""

from e2e_agent.explorer.scan import quick_scan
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
