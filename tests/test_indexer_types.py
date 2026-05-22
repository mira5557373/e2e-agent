"""Tests for indexer-specific dataclasses."""

from pathlib import Path

from e2e_agent.indexer.types import (
    ComponentInfo,
    EndpointInfo,
    FrameworkFingerprint,
    MonorepoInfo,
    ProjectIndex,
    RouteInfo,
    find_source_dir,
)
from e2e_agent.types import SCHEMA_VERSION


def test_framework_fingerprint_defaults():
    fp = FrameworkFingerprint(name="generic")
    assert fp.name == "generic"
    assert fp.version is None
    assert fp.router is None
    assert fp.typescript is False
    assert fp.src_dir is False
    assert fp.dependencies == {}
    assert fp.config_files == []


def test_framework_fingerprint_nextjs():
    fp = FrameworkFingerprint(
        name="nextjs",
        version="14.2.3",
        router="app",
        typescript=True,
        src_dir=False,
        dependencies={"next": "14.2.3", "react": "^18.2.0"},
        config_files=["next.config.mjs", "tsconfig.json"],
    )
    assert fp.name == "nextjs"
    assert fp.version == "14.2.3"
    assert fp.router == "app"
    assert fp.typescript is True
    assert len(fp.dependencies) == 2
    assert len(fp.config_files) == 2


def test_route_info_defaults():
    r = RouteInfo(path="/about", file_path="app/about/page.tsx")
    assert r.path == "/about"
    assert r.file_path == "app/about/page.tsx"
    assert r.dynamic_segments == []
    assert r.methods == ["GET"]
    assert r.has_layout is False


def test_route_info_with_dynamic_segments():
    r = RouteInfo(
        path="/blog/[slug]",
        file_path="app/blog/[slug]/page.tsx",
        dynamic_segments=["slug"],
        has_layout=True,
    )
    assert r.dynamic_segments == ["slug"]
    assert r.has_layout is True


def test_component_info_defaults():
    c = ComponentInfo(name="Header", file_path="components/Header.tsx")
    assert c.name == "Header"
    assert c.component_type == "component"


def test_endpoint_info_construction():
    e = EndpointInfo(path="/api/users", file_path="app/api/users/route.ts", methods=["GET", "POST"])
    assert e.path == "/api/users"
    assert e.methods == ["GET", "POST"]


def test_monorepo_info_defaults():
    m = MonorepoInfo()
    assert m.tool is None
    assert m.packages == []
    assert m.app_package is None


def test_project_index_construction():
    fp = FrameworkFingerprint(name="nextjs", version="14.2.3", router="app")
    idx = ProjectIndex(
        framework=fp,
        routes=[RouteInfo(path="/", file_path="app/page.tsx")],
        endpoints=[
            EndpointInfo(path="/api/users", file_path="app/api/users/route.ts", methods=["GET"])
        ],
        components=[ComponentInfo(name="Header", file_path="components/Header.tsx")],
        file_hashes={"app/page.tsx": "abc123"},
    )
    assert idx.framework.name == "nextjs"
    assert len(idx.routes) == 1
    assert len(idx.endpoints) == 1
    assert len(idx.components) == 1
    assert idx.monorepo is None
    assert idx.version == SCHEMA_VERSION


def test_find_source_dir_with_src_prefix(tmp_path: Path):
    (tmp_path / "src" / "app").mkdir(parents=True)
    fp = FrameworkFingerprint(name="nextjs", src_dir=True)
    result = find_source_dir(tmp_path, fp, "app")
    assert result == tmp_path / "src" / "app"


def test_find_source_dir_without_src_prefix(tmp_path: Path):
    (tmp_path / "app").mkdir()
    fp = FrameworkFingerprint(name="nextjs", src_dir=False)
    result = find_source_dir(tmp_path, fp, "app")
    assert result == tmp_path / "app"


def test_find_source_dir_returns_none_when_missing(tmp_path: Path):
    fp = FrameworkFingerprint(name="nextjs", src_dir=False)
    result = find_source_dir(tmp_path, fp, "app")
    assert result is None


def test_find_source_dir_prefers_src(tmp_path: Path):
    (tmp_path / "src" / "app").mkdir(parents=True)
    (tmp_path / "app").mkdir()
    fp = FrameworkFingerprint(name="nextjs", src_dir=True)
    result = find_source_dir(tmp_path, fp, "app")
    assert result == tmp_path / "src" / "app"
