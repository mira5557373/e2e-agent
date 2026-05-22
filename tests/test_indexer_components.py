"""Tests for component scanning."""

from pathlib import Path

from e2e_agent.indexer.components import extract_components
from e2e_agent.indexer.types import FrameworkFingerprint


def test_components_in_components_dir(tmp_path: Path):
    (tmp_path / "components" / "Header.tsx").parent.mkdir(parents=True)
    (tmp_path / "components" / "Header.tsx").write_text("export function Header() {}")
    (tmp_path / "components" / "Footer.tsx").write_text("export function Footer() {}")
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    comps = extract_components(tmp_path, fp)
    names = [c.name for c in comps]
    assert "Header" in names
    assert "Footer" in names


def test_components_classified_by_type(tmp_path: Path):
    app = tmp_path / "app"
    (app / "page.tsx").parent.mkdir(parents=True, exist_ok=True)
    (app / "page.tsx").write_text("export default function Home() {}")
    (app / "layout.tsx").write_text("export default function Layout() {}")
    (app / "template.tsx").write_text("export default function Template() {}")
    (tmp_path / "components" / "Button.tsx").parent.mkdir(parents=True)
    (tmp_path / "components" / "Button.tsx").write_text("export function Button() {}")
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    comps = extract_components(tmp_path, fp)
    types = {c.name: c.component_type for c in comps}
    assert types["page"] == "page"
    assert types["layout"] == "layout"
    assert types["template"] == "template"
    assert types["Button"] == "component"


def test_components_skips_excluded_dirs(tmp_path: Path):
    (tmp_path / "components" / "Good.tsx").parent.mkdir(parents=True)
    (tmp_path / "components" / "Good.tsx").write_text("export function Good() {}")
    (tmp_path / "node_modules" / "pkg" / "Bad.tsx").parent.mkdir(parents=True)
    (tmp_path / "node_modules" / "pkg" / "Bad.tsx").write_text("nope")
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    comps = extract_components(tmp_path, fp)
    names = [c.name for c in comps]
    assert "Good" in names
    assert "Bad" not in names


def test_components_with_src_prefix(tmp_path: Path):
    (tmp_path / "src" / "components" / "Hero.tsx").parent.mkdir(parents=True)
    (tmp_path / "src" / "components" / "Hero.tsx").write_text("export function Hero() {}")
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=True)
    comps = extract_components(tmp_path, fp)
    names = [c.name for c in comps]
    assert "Hero" in names


def test_components_file_path_uses_forward_slashes(tmp_path: Path):
    (tmp_path / "components" / "Nav.tsx").parent.mkdir(parents=True)
    (tmp_path / "components" / "Nav.tsx").write_text("export function Nav() {}")
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    comps = extract_components(tmp_path, fp)
    for c in comps:
        assert "\\" not in c.file_path


def test_components_not_excluded_by_ancestor_dir_name(tmp_path: Path):
    """Regression: ancestor dirs matching excluded names must not cause false exclusions."""
    project = tmp_path / "build" / "my-app"
    (project / "components" / "Widget.tsx").parent.mkdir(parents=True)
    (project / "components" / "Widget.tsx").write_text("export function Widget() {}")
    fp = FrameworkFingerprint(name="nextjs", router="app", src_dir=False)
    comps = extract_components(project, fp)
    assert len(comps) == 1
    assert comps[0].name == "Widget"
