"""Indexer: framework detection, route/endpoint/component extraction (spec §4.1, §4.2).

Public API:
    build_or_load_incremental — async entry point called by the Coordinator.
"""

from __future__ import annotations

from pathlib import Path

from e2e_agent.events import EventBus, IndexerWarning, IndexReady
from e2e_agent.exceptions import IndexerError
from e2e_agent.indexer import incremental
from e2e_agent.indexer.components import extract_components
from e2e_agent.indexer.detect import detect_framework, detect_monorepo
from e2e_agent.indexer.endpoints import extract_endpoints
from e2e_agent.indexer.generic_dom import build_generic_index
from e2e_agent.indexer.routes import extract_routes
from e2e_agent.indexer.types import (
    ComponentInfo,
    EndpointInfo,
    FrameworkFingerprint,
    MonorepoInfo,
    ProjectIndex,
    RouteInfo,
    find_source_dir,
)
from e2e_agent.knowledge.store import KnowledgeStore

__all__ = [
    "build_or_load_incremental",
    "ComponentInfo",
    "detect_framework",
    "detect_monorepo",
    "EndpointInfo",
    "FrameworkFingerprint",
    "MonorepoInfo",
    "ProjectIndex",
    "RouteInfo",
    "find_source_dir",
]


async def build_or_load_incremental(
    project_root: Path,
    store: KnowledgeStore | None = None,
    bus: EventBus | None = None,
) -> ProjectIndex:
    try:
        return _build_index(project_root, store, bus)
    except IndexerError:
        raise
    except Exception as exc:
        raise IndexerError(f"indexer_unrecoverable: {exc}") from exc


def _build_index(
    project_root: Path,
    store: KnowledgeStore | None,
    bus: EventBus | None,
) -> ProjectIndex:
    if store:
        cached = incremental.load_cached_index(store)
        if cached:
            cached_index, cached_hashes = cached
            # Check both previously-cached files AND newly-discovered source files
            all_paths = _discover_source_files(project_root)
            current_hashes = incremental.compute_file_hashes(project_root, all_paths)
            if not incremental.has_changes(current_hashes, cached_hashes):
                _emit_index_ready(bus, cached_index)
                return cached_index

    try:
        fingerprint = detect_framework(project_root)
    except Exception as exc:
        if bus:
            bus.emit(
                IndexerWarning(
                    event_id="",
                    seq=0,
                    parent_event_id=None,
                    job_id="",
                    flow_id=None,
                    subagent="coordinator",
                    timestamp=0.0,
                    level="warn",
                    file="package.json",
                    reason=f"framework detection failed: {exc}",
                )
            )
        fingerprint = FrameworkFingerprint(name="generic")

    if fingerprint.name == "nextjs":
        routes = extract_routes(project_root, fingerprint, bus)
        endpoints = extract_endpoints(project_root, fingerprint, bus)
        components = extract_components(project_root, fingerprint, bus)
    else:
        routes, endpoints, components = build_generic_index(project_root, bus)

    monorepo = detect_monorepo(project_root)

    all_paths: list[Path] = []
    for item in routes:
        all_paths.append(project_root / item.file_path)
    for item in endpoints:
        all_paths.append(project_root / item.file_path)
    for item in components:
        all_paths.append(project_root / item.file_path)
    pkg_json = project_root / "package.json"
    if pkg_json.is_file():
        all_paths.append(pkg_json)
    for cf in fingerprint.config_files:
        all_paths.append(project_root / cf)
    file_hashes = incremental.compute_file_hashes(project_root, all_paths)

    index = ProjectIndex(
        framework=fingerprint,
        routes=routes,
        components=components,
        endpoints=endpoints,
        monorepo=monorepo,
        file_hashes=file_hashes,
    )

    if store:
        incremental.save_index(store, index, file_hashes)

    _emit_index_ready(bus, index)

    return index


_SOURCE_EXTENSIONS = {".tsx", ".jsx", ".ts", ".js", ".html", ".vue", ".svelte"}
_EXCLUDED_DIRS = {"node_modules", ".next", "dist", "build", ".git", "__pycache__", ".e2e-agent"}


def _discover_source_files(project_root: Path) -> list[Path]:
    """Walk source directories and collect all files that could contribute to the index."""
    found: list[Path] = []
    pkg_json = project_root / "package.json"
    if pkg_json.is_file():
        found.append(pkg_json)
    for f in project_root.rglob("*"):
        if not f.is_file():
            continue
        if f.suffix not in _SOURCE_EXTENSIONS:
            continue
        if _EXCLUDED_DIRS & set(f.parts):
            continue
        found.append(f)
    # Also include known config files
    for name in [
        "next.config.js",
        "next.config.ts",
        "next.config.mjs",
        "tsconfig.json",
        "jsconfig.json",
    ]:
        cfg = project_root / name
        if cfg.is_file() and cfg not in found:
            found.append(cfg)
    return found


def _emit_index_ready(bus: EventBus | None, index: ProjectIndex) -> None:
    if bus is None:
        return
    bus.emit(
        IndexReady(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            framework=index.framework.name,
            monorepo_layout=index.monorepo.tool if index.monorepo else None,
            routes=len(index.routes),
            components=len(index.components),
            endpoints=len(index.endpoints),
        )
    )
