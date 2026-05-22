"""Indexer-specific dataclasses: FrameworkFingerprint, RouteInfo, ProjectIndex, etc."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from e2e_agent.types import SCHEMA_VERSION


@dataclass
class FrameworkFingerprint:
    name: str
    version: str | None = None
    router: str | None = None
    typescript: bool = False
    src_dir: bool = False
    dependencies: dict[str, str] = field(default_factory=dict)
    config_files: list[str] = field(default_factory=list)


@dataclass
class RouteInfo:
    path: str
    file_path: str
    dynamic_segments: list[str] = field(default_factory=list)
    methods: list[str] = field(default_factory=lambda: ["GET"])
    has_layout: bool = False


@dataclass
class ComponentInfo:
    name: str
    file_path: str
    component_type: str = "component"


@dataclass
class EndpointInfo:
    path: str
    file_path: str
    methods: list[str] = field(default_factory=list)


@dataclass
class MonorepoInfo:
    tool: str | None = None
    packages: list[str] = field(default_factory=list)
    app_package: str | None = None


@dataclass
class ProjectIndex:
    framework: FrameworkFingerprint
    routes: list[RouteInfo] = field(default_factory=list)
    components: list[ComponentInfo] = field(default_factory=list)
    endpoints: list[EndpointInfo] = field(default_factory=list)
    monorepo: MonorepoInfo | None = None
    file_hashes: dict[str, str] = field(default_factory=dict)
    version: int = SCHEMA_VERSION


def find_source_dir(
    project_root: Path, fingerprint: FrameworkFingerprint, name: str
) -> Path | None:
    """Resolve the source directory, accounting for src/ prefix convention."""
    if fingerprint.src_dir:
        d = project_root / "src" / name
        if d.is_dir():
            return d
    d = project_root / name
    return d if d.is_dir() else None
