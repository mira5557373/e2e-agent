"""Tests for Next.js route extraction."""

from pathlib import Path

from e2e_agent.indexer.routes import extract_routes
from e2e_agent.indexer.types import FrameworkFingerprint


def _make_app_router_project(tmp_path: Path) -> FrameworkFingerprint:
    """Create a Next.js App Router project structure and return its fingerprint."""
    app = tmp_path / "app"
    (app / "page.tsx").parent.mkdir(parents=True, exist_ok=True)
    (app / "page.tsx").write_text("export default function Home() {}")
    (app / "layout.tsx").write_text("export default function Layout({children}) {}")
    (app / "about" / "page.tsx").parent.mkdir(parents=True, exist_ok=True)
    (app / "about" / "page.tsx").write_text("export default function About() {}")
    (app / "blog" / "[slug]" / "page.tsx").parent.mkdir(parents=True, exist_ok=True)
    (app / "blog" / "[slug]" / "page.tsx").write_text("export default function Blog() {}")
    (app / "blog" / "[slug]" / "layout.tsx").write_text("export default function L() {}")
    return FrameworkFingerprint(name="nextjs", router="app", src_dir=False)


def test_app_router_root_page(tmp_path: Path):
    fp = _make_app_router_project(tmp_path)
    routes = extract_routes(tmp_path, fp)
    paths = [r.path for r in routes]
    assert "/" in paths


def test_app_router_nested_pages(tmp_path: Path):
    fp = _make_app_router_project(tmp_path)
    routes = extract_routes(tmp_path, fp)
    paths = [r.path for r in routes]
    assert "/about" in paths


def test_app_router_dynamic_segments(tmp_path: Path):
    fp = _make_app_router_project(tmp_path)
    routes = extract_routes(tmp_path, fp)
    blog_route = next(r for r in routes if r.path == "/blog/[slug]")
    assert blog_route.dynamic_segments == ["slug"]


def test_app_router_has_layout_detection(tmp_path: Path):
    fp = _make_app_router_project(tmp_path)
    routes = extract_routes(tmp_path, fp)
    root = next(r for r in routes if r.path == "/")
    blog = next(r for r in routes if r.path == "/blog/[slug]")
    assert root.has_layout is True
    assert blog.has_layout is True


def test_app_router_route_groups_stripped(tmp_path: Path):
    app = tmp_path / "app"
    (app / "(auth)" / "login" / "page.tsx").parent.mkdir(parents=True)
    (app / "(auth)" / "login" / "page.tsx").write_text("export default function Login() {}")
    (app / "(marketing)" / "page.tsx").parent.mkdir(parents=True)
    (app / "(marketing)" / "page.tsx").write_text("export default function Home() {}")
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    routes = extract_routes(tmp_path, fp)
    paths = [r.path for r in routes]
    assert "/login" in paths
    assert "/" in paths
    assert "(auth)" not in str(paths)


def test_app_router_skips_api_dir(tmp_path: Path):
    app = tmp_path / "app"
    (app / "page.tsx").parent.mkdir(parents=True, exist_ok=True)
    (app / "page.tsx").write_text("export default function Home() {}")
    (app / "api" / "users" / "route.ts").parent.mkdir(parents=True)
    (app / "api" / "users" / "route.ts").write_text("export async function GET() {}")
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    routes = extract_routes(tmp_path, fp)
    paths = [r.path for r in routes]
    assert "/" in paths
    assert "/api/users" not in paths


def test_app_router_skips_parallel_routes(tmp_path: Path):
    app = tmp_path / "app"
    (app / "page.tsx").parent.mkdir(parents=True, exist_ok=True)
    (app / "page.tsx").write_text("export default function Home() {}")
    (app / "@modal" / "photo" / "page.tsx").parent.mkdir(parents=True)
    (app / "@modal" / "photo" / "page.tsx").write_text("export default function Photo() {}")
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    routes = extract_routes(tmp_path, fp)
    paths = [r.path for r in routes]
    assert "/" in paths
    assert len(routes) == 1


def test_app_router_catch_all_segments(tmp_path: Path):
    app = tmp_path / "app"
    (app / "shop" / "[...slug]" / "page.tsx").parent.mkdir(parents=True)
    (app / "shop" / "[...slug]" / "page.tsx").write_text("export default function Shop() {}")
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    routes = extract_routes(tmp_path, fp)
    assert len(routes) == 1
    assert routes[0].path == "/shop/[...slug]"
    assert routes[0].dynamic_segments == ["slug"]


def test_app_router_file_path_uses_forward_slashes(tmp_path: Path):
    fp = _make_app_router_project(tmp_path)
    routes = extract_routes(tmp_path, fp)
    for r in routes:
        assert "\\" not in r.file_path


def _make_pages_router_project(tmp_path: Path) -> FrameworkFingerprint:
    """Create a Next.js Pages Router project structure."""
    pages = tmp_path / "pages"
    (pages / "index.tsx").parent.mkdir(parents=True, exist_ok=True)
    (pages / "index.tsx").write_text("export default function Home() {}")
    (pages / "about.tsx").write_text("export default function About() {}")
    (pages / "blog" / "[slug].tsx").parent.mkdir(parents=True)
    (pages / "blog" / "[slug].tsx").write_text("export default function Blog() {}")
    (pages / "_app.tsx").write_text("export default function App() {}")
    (pages / "_document.tsx").write_text("export default function Doc() {}")
    (pages / "api" / "users.ts").parent.mkdir(parents=True)
    (pages / "api" / "users.ts").write_text("export default function handler() {}")
    return FrameworkFingerprint(name="nextjs", router="pages", src_dir=False)


def test_pages_router_basic(tmp_path: Path):
    fp = _make_pages_router_project(tmp_path)
    routes = extract_routes(tmp_path, fp)
    paths = [r.path for r in routes]
    assert "/" in paths
    assert "/about" in paths


def test_pages_router_index_maps_to_root(tmp_path: Path):
    fp = _make_pages_router_project(tmp_path)
    routes = extract_routes(tmp_path, fp)
    root = next(r for r in routes if r.path == "/")
    assert "index.tsx" in root.file_path


def test_pages_router_skips_framework_files(tmp_path: Path):
    fp = _make_pages_router_project(tmp_path)
    routes = extract_routes(tmp_path, fp)
    paths = [r.path for r in routes]
    assert "_app" not in str(paths)
    assert "_document" not in str(paths)


def test_pages_router_skips_api_directory(tmp_path: Path):
    fp = _make_pages_router_project(tmp_path)
    routes = extract_routes(tmp_path, fp)
    paths = [r.path for r in routes]
    assert not any("api" in p for p in paths)


def test_pages_router_dynamic_segments(tmp_path: Path):
    fp = _make_pages_router_project(tmp_path)
    routes = extract_routes(tmp_path, fp)
    blog = next(r for r in routes if "blog" in r.path)
    assert blog.path == "/blog/[slug]"
    assert blog.dynamic_segments == ["slug"]


def test_extract_routes_dispatches_by_router(tmp_path: Path):
    # App + Pages mode
    app = tmp_path / "app"
    (app / "page.tsx").parent.mkdir(parents=True, exist_ok=True)
    (app / "page.tsx").write_text("export default function Home() {}")
    pages = tmp_path / "pages"
    (pages / "legacy.tsx").parent.mkdir(parents=True, exist_ok=True)
    (pages / "legacy.tsx").write_text("export default function Legacy() {}")
    fp = FrameworkFingerprint(name="nextjs", router="app+pages", src_dir=False)
    routes = extract_routes(tmp_path, fp)
    paths = [r.path for r in routes]
    assert "/" in paths
    assert "/legacy" in paths
