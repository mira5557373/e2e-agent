"""Tests for framework and monorepo detection."""

import json
from pathlib import Path

from e2e_agent.indexer.detect import detect_framework, detect_monorepo


def _write_pkg(tmp_path: Path, data: dict) -> None:
    (tmp_path / "package.json").write_text(json.dumps(data), encoding="utf-8")


def test_detect_nextjs_from_package_json(tmp_path: Path):
    _write_pkg(tmp_path, {"dependencies": {"next": "14.2.3", "react": "^18.2.0"}})
    (tmp_path / "app").mkdir()
    fp = detect_framework(tmp_path)
    assert fp.name == "nextjs"
    assert fp.version == "14.2.3"


def test_detect_generic_when_no_framework(tmp_path: Path):
    _write_pkg(tmp_path, {"dependencies": {"express": "^4.18.0"}})
    fp = detect_framework(tmp_path)
    assert fp.name == "generic"


def test_detect_returns_generic_when_no_package_json(tmp_path: Path):
    fp = detect_framework(tmp_path)
    assert fp.name == "generic"
    assert fp.dependencies == {}


def test_detect_returns_generic_when_malformed_json(tmp_path: Path):
    (tmp_path / "package.json").write_text("{invalid json", encoding="utf-8")
    fp = detect_framework(tmp_path)
    assert fp.name == "generic"


def test_detect_extracts_version_strips_prefix(tmp_path: Path):
    _write_pkg(tmp_path, {"dependencies": {"next": "^14.2.3"}})
    (tmp_path / "app").mkdir()
    fp = detect_framework(tmp_path)
    assert fp.version == "14.2.3"


def test_detect_typescript_from_dependency(tmp_path: Path):
    _write_pkg(tmp_path, {"devDependencies": {"typescript": "^5.3.0"}})
    fp = detect_framework(tmp_path)
    assert fp.typescript is True


def test_detect_typescript_from_tsconfig(tmp_path: Path):
    _write_pkg(tmp_path, {"dependencies": {}})
    (tmp_path / "tsconfig.json").write_text("{}", encoding="utf-8")
    fp = detect_framework(tmp_path)
    assert fp.typescript is True


def test_detect_finds_config_files(tmp_path: Path):
    _write_pkg(tmp_path, {"dependencies": {"next": "14.0.0"}})
    (tmp_path / "app").mkdir()
    (tmp_path / "next.config.mjs").write_text("export default {}", encoding="utf-8")
    (tmp_path / "tsconfig.json").write_text("{}", encoding="utf-8")
    fp = detect_framework(tmp_path)
    assert "next.config.mjs" in fp.config_files
    assert "tsconfig.json" in fp.config_files


def test_detect_merges_deps_and_devdeps(tmp_path: Path):
    _write_pkg(
        tmp_path,
        {
            "dependencies": {"next": "14.0.0"},
            "devDependencies": {"typescript": "^5.0.0"},
        },
    )
    (tmp_path / "app").mkdir()
    fp = detect_framework(tmp_path)
    assert "next" in fp.dependencies
    assert "typescript" in fp.dependencies


def test_nextjs_app_router_detection(tmp_path: Path):
    _write_pkg(tmp_path, {"dependencies": {"next": "14.0.0"}})
    (tmp_path / "app").mkdir()
    fp = detect_framework(tmp_path)
    assert fp.router == "app"


def test_nextjs_pages_router_detection(tmp_path: Path):
    _write_pkg(tmp_path, {"dependencies": {"next": "12.3.0"}})
    (tmp_path / "pages").mkdir()
    fp = detect_framework(tmp_path)
    assert fp.router == "pages"


def test_nextjs_app_plus_pages_router(tmp_path: Path):
    _write_pkg(tmp_path, {"dependencies": {"next": "14.0.0"}})
    (tmp_path / "app").mkdir()
    (tmp_path / "pages").mkdir()
    fp = detect_framework(tmp_path)
    assert fp.router == "app+pages"


def test_nextjs_src_dir_app_router(tmp_path: Path):
    _write_pkg(tmp_path, {"dependencies": {"next": "14.0.0"}})
    (tmp_path / "src" / "app").mkdir(parents=True)
    fp = detect_framework(tmp_path)
    assert fp.src_dir is True
    assert fp.router == "app"


def test_nextjs_no_dirs_defaults_to_app(tmp_path: Path):
    _write_pkg(tmp_path, {"dependencies": {"next": "14.0.0"}})
    fp = detect_framework(tmp_path)
    assert fp.router == "app"


def test_detect_monorepo_turborepo(tmp_path: Path):
    _write_pkg(tmp_path, {"workspaces": ["apps/*", "packages/*"]})
    (tmp_path / "turbo.json").write_text("{}", encoding="utf-8")
    apps_web = tmp_path / "apps" / "web"
    apps_web.mkdir(parents=True)
    (apps_web / "package.json").write_text(
        json.dumps({"name": "web", "dependencies": {"next": "14.0.0"}}), encoding="utf-8"
    )
    result = detect_monorepo(tmp_path)
    assert result is not None
    assert result.tool == "turborepo"
    assert "apps/web" in result.packages
    assert result.app_package == "apps/web"


def test_detect_monorepo_pnpm_workspaces(tmp_path: Path):
    _write_pkg(tmp_path, {"name": "root"})
    (tmp_path / "pnpm-workspace.yaml").write_text(
        "packages:\n  - 'apps/*'\n  - 'packages/*'\n", encoding="utf-8"
    )
    apps_web = tmp_path / "apps" / "web"
    apps_web.mkdir(parents=True)
    (apps_web / "package.json").write_text(
        json.dumps({"name": "web", "dependencies": {"next": "14.0.0"}}), encoding="utf-8"
    )
    result = detect_monorepo(tmp_path)
    assert result is not None
    assert result.tool == "pnpm-workspaces"
    assert "apps/web" in result.packages


def test_detect_monorepo_npm_workspaces(tmp_path: Path):
    _write_pkg(tmp_path, {"workspaces": ["packages/*"]})
    pkg_ui = tmp_path / "packages" / "ui"
    pkg_ui.mkdir(parents=True)
    (pkg_ui / "package.json").write_text(json.dumps({"name": "ui"}), encoding="utf-8")
    result = detect_monorepo(tmp_path)
    assert result is not None
    assert result.tool == "npm-workspaces"
    assert "packages/ui" in result.packages


def test_detect_monorepo_none(tmp_path: Path):
    _write_pkg(tmp_path, {"name": "simple-app"})
    result = detect_monorepo(tmp_path)
    assert result is None


def test_detect_monorepo_finds_app_package(tmp_path: Path):
    _write_pkg(tmp_path, {"workspaces": ["apps/*"]})
    (tmp_path / "turbo.json").write_text("{}", encoding="utf-8")
    web = tmp_path / "apps" / "web"
    web.mkdir(parents=True)
    (web / "package.json").write_text(
        json.dumps({"name": "web", "dependencies": {"next": "14.0.0"}}), encoding="utf-8"
    )
    lib = tmp_path / "apps" / "docs"
    lib.mkdir(parents=True)
    (lib / "package.json").write_text(
        json.dumps({"name": "docs", "dependencies": {"astro": "^4.0.0"}}), encoding="utf-8"
    )
    result = detect_monorepo(tmp_path)
    assert result is not None
    assert result.app_package == "apps/web"
