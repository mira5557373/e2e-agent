"""Tests for framework and monorepo detection."""

import json
from pathlib import Path

from e2e_agent.indexer.detect import detect_framework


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
