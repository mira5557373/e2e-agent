"""File-level SHA cache for incremental indexing (spec §4.1)."""

from __future__ import annotations

import dataclasses
import hashlib
import json
from pathlib import Path
from typing import Any

from e2e_agent.enums import EntryKind
from e2e_agent.indexer.types import (
    ComponentInfo,
    EndpointInfo,
    FrameworkFingerprint,
    MonorepoInfo,
    ProjectIndex,
    RouteInfo,
)
from e2e_agent.knowledge.store import KnowledgeStore

_CACHE_KEY = "project_index"


def compute_file_hashes(project_root: Path, paths: list[Path]) -> dict[str, str]:
    """Compute SHA256 hex digests for each existing file, keyed by relative path."""
    hashes: dict[str, str] = {}
    for p in paths:
        if p.is_file():
            rel = str(p.relative_to(project_root)).replace("\\", "/")
            hashes[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return hashes


def has_changes(current: dict[str, str], cached: dict[str, str]) -> bool:
    """Return True if current file hashes differ from cached hashes."""
    return current != cached


def save_index(store: KnowledgeStore, index: ProjectIndex, file_hashes: dict[str, str]) -> None:
    """Persist a ProjectIndex and its file hashes to the KnowledgeStore."""
    sha = hashlib.sha256(json.dumps(file_hashes, sort_keys=True).encode()).hexdigest()
    payload: dict[str, Any] = {
        "index": dataclasses.asdict(index),
        "file_hashes": file_hashes,
    }
    store.put(EntryKind.ROUTES_INDEX, _CACHE_KEY, sha, payload)


def load_cached_index(store: KnowledgeStore) -> tuple[ProjectIndex, dict[str, str]] | None:
    """Load a cached ProjectIndex and file hashes, or None if absent/corrupt."""
    entry = store.get(EntryKind.ROUTES_INDEX, _CACHE_KEY)
    if entry is None:
        return None
    try:
        payload = entry.payload
        index = _payload_to_index(payload["index"])
        file_hashes: dict[str, str] = payload["file_hashes"]
        return index, file_hashes
    except (KeyError, TypeError):
        return None


def _payload_to_index(data: dict[str, Any]) -> ProjectIndex:
    """Reconstruct a ProjectIndex from a dict (as stored in KnowledgeStore)."""
    return ProjectIndex(
        framework=FrameworkFingerprint(**data["framework"]),
        routes=[RouteInfo(**r) for r in data.get("routes", [])],
        components=[ComponentInfo(**c) for c in data.get("components", [])],
        endpoints=[EndpointInfo(**e) for e in data.get("endpoints", [])],
        monorepo=MonorepoInfo(**data["monorepo"]) if data.get("monorepo") else None,
        file_hashes=data.get("file_hashes", {}),
        version=data.get("version", 1),
    )
