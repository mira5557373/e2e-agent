"""Tests for the generic DOM fallback indexer."""

from pathlib import Path

from e2e_agent.indexer.generic_dom import build_generic_index


def test_generic_finds_html_routes(tmp_path: Path):
    (tmp_path / "index.html").write_text("<html></html>")
    (tmp_path / "about.html").write_text("<html></html>")
    (tmp_path / "blog" / "index.html").parent.mkdir()
    (tmp_path / "blog" / "index.html").write_text("<html></html>")
    routes, endpoints, components = build_generic_index(tmp_path)
    paths = [r.path for r in routes]
    assert "/" in paths
    assert "/about" in paths
    assert "/blog" in paths


def test_generic_finds_components(tmp_path: Path):
    (tmp_path / "src" / "components" / "App.tsx").parent.mkdir(parents=True)
    (tmp_path / "src" / "components" / "App.tsx").write_text("export function App() {}")
    (tmp_path / "src" / "components" / "Nav.jsx").write_text("export function Nav() {}")
    routes, endpoints, components = build_generic_index(tmp_path)
    names = [c.name for c in components]
    assert "App" in names
    assert "Nav" in names


def test_generic_empty_project(tmp_path: Path):
    routes, endpoints, components = build_generic_index(tmp_path)
    assert routes == []
    assert endpoints == []
    assert components == []


def test_generic_skips_excluded_dirs(tmp_path: Path):
    (tmp_path / "index.html").write_text("<html></html>")
    (tmp_path / "node_modules" / "pkg" / "index.html").parent.mkdir(parents=True)
    (tmp_path / "node_modules" / "pkg" / "index.html").write_text("<html></html>")
    (tmp_path / "dist" / "index.html").parent.mkdir()
    (tmp_path / "dist" / "index.html").write_text("<html></html>")
    routes, endpoints, components = build_generic_index(tmp_path)
    assert len(routes) == 1
    assert routes[0].path == "/"


def test_generic_not_excluded_by_ancestor_dir_name(tmp_path: Path):
    """Regression: ancestor dirs matching excluded names must not cause false exclusions."""
    project = tmp_path / "dist" / "site"
    project.mkdir(parents=True)
    (project / "index.html").write_text("<html></html>")
    (project / "src" / "components" / "App.tsx").parent.mkdir(parents=True)
    (project / "src" / "components" / "App.tsx").write_text("export function App() {}")
    routes, endpoints, components = build_generic_index(project)
    assert len(routes) == 1
    assert routes[0].path == "/"
    assert len(components) == 1
    assert components[0].name == "App"
