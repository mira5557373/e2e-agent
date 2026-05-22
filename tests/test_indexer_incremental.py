"""Tests for incremental SHA-based caching."""

from pathlib import Path

from e2e_agent.indexer.incremental import (
    compute_file_hashes,
    has_changes,
    load_cached_index,
    save_index,
)
from e2e_agent.indexer.types import (
    ComponentInfo,
    EndpointInfo,
    FrameworkFingerprint,
    ProjectIndex,
    RouteInfo,
)
from e2e_agent.knowledge.store import KnowledgeStore


def test_compute_file_hashes_basic(tmp_path: Path):
    (tmp_path / "a.txt").write_text("hello")
    (tmp_path / "b.txt").write_text("world")
    hashes = compute_file_hashes(tmp_path, [tmp_path / "a.txt", tmp_path / "b.txt"])
    assert len(hashes) == 2
    assert "a.txt" in hashes
    assert "b.txt" in hashes
    assert len(hashes["a.txt"]) == 64  # SHA256 hex digest


def test_compute_file_hashes_skips_missing(tmp_path: Path):
    (tmp_path / "exists.txt").write_text("yes")
    hashes = compute_file_hashes(tmp_path, [tmp_path / "exists.txt", tmp_path / "nope.txt"])
    assert len(hashes) == 1
    assert "exists.txt" in hashes


def test_has_changes_detects_modification():
    assert has_changes({"a.txt": "aaa"}, {"a.txt": "bbb"}) is True


def test_has_changes_no_changes():
    hashes = {"a.txt": "aaa", "b.txt": "bbb"}
    assert has_changes(hashes, dict(hashes)) is False


def test_has_changes_detects_new_file():
    assert has_changes({"a.txt": "aaa", "new.txt": "ccc"}, {"a.txt": "aaa"}) is True


def test_has_changes_detects_removed_file():
    assert has_changes({"a.txt": "aaa"}, {"a.txt": "aaa", "old.txt": "bbb"}) is True


def _make_index() -> ProjectIndex:
    return ProjectIndex(
        framework=FrameworkFingerprint(name="nextjs", version="14.2.3", router="app"),
        routes=[RouteInfo(path="/", file_path="app/page.tsx")],
        endpoints=[
            EndpointInfo(path="/api/users", file_path="app/api/users/route.ts", methods=["GET"])
        ],
        components=[ComponentInfo(name="Header", file_path="components/Header.tsx")],
        file_hashes={"app/page.tsx": "abc123"},
    )


def test_save_and_load_cached_index(knowledge_store: KnowledgeStore):
    index = _make_index()
    file_hashes = {"app/page.tsx": "abc123", "package.json": "def456"}
    save_index(knowledge_store, index, file_hashes)

    result = load_cached_index(knowledge_store)
    assert result is not None
    loaded_index, loaded_hashes = result
    assert loaded_index.framework.name == "nextjs"
    assert loaded_index.framework.version == "14.2.3"
    assert len(loaded_index.routes) == 1
    assert loaded_index.routes[0].path == "/"
    assert len(loaded_index.endpoints) == 1
    assert len(loaded_index.components) == 1
    assert loaded_hashes == file_hashes


def test_load_returns_none_when_empty(knowledge_store: KnowledgeStore):
    result = load_cached_index(knowledge_store)
    assert result is None


def test_load_returns_none_on_corrupt_data(knowledge_store: KnowledgeStore):
    from e2e_agent.enums import EntryKind

    knowledge_store.put(EntryKind.ROUTES_INDEX, "project_index", "bad", {"garbage": True})
    result = load_cached_index(knowledge_store)
    assert result is None
