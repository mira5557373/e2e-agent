"""Tests for the KnowledgeStore high-level wrapper."""

import json
from pathlib import Path

import pytest

from e2e_agent.enums import EntryKind
from e2e_agent.exceptions import KnowledgeStoreError, OptimisticLockError
from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore
from e2e_agent.knowledge.schemas import CURRENT_SCHEMA_VERSION
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import KnowledgeEntry


@pytest.fixture
def backend(tmp_path: Path):
    s = SqliteStore(tmp_path / "test.sqlite")
    yield s
    s.close()


@pytest.fixture
def store(backend: SqliteStore) -> KnowledgeStore:
    return KnowledgeStore(backend=backend)


def test_get_returns_none_for_missing(store: KnowledgeStore):
    assert store.get(EntryKind.SELECTOR_MAP, "nonexistent") is None


def test_put_and_get(store: KnowledgeStore):
    stored = store.put(
        kind=EntryKind.SELECTOR_MAP,
        key="/login#email",
        sha="abc123",
        payload={"locator": "getByRole('textbox')"},
    )
    assert stored.version_counter == 1
    assert stored.kind == EntryKind.SELECTOR_MAP

    retrieved = store.get(EntryKind.SELECTOR_MAP, "/login#email")
    assert retrieved is not None
    assert retrieved.payload == {"locator": "getByRole('textbox')"}


def test_put_with_expected_version(store: KnowledgeStore):
    first = store.put(EntryKind.SELECTOR_MAP, "k1", "s1", {"v": 1})
    assert first.version_counter == 1

    second = store.put(EntryKind.SELECTOR_MAP, "k1", "s2", {"v": 2}, expected_version=1)
    assert second.version_counter == 2


def test_put_with_wrong_version_raises(store: KnowledgeStore):
    store.put(EntryKind.SELECTOR_MAP, "k1", "s1", {"v": 1})
    with pytest.raises(OptimisticLockError):
        store.put(EntryKind.SELECTOR_MAP, "k1", "s2", {"v": 2}, expected_version=99)


def test_get_applies_migration_identity(store: KnowledgeStore):
    store.put(EntryKind.SELECTOR_MAP, "k1", "s1", {"data": 1})
    result = store.get(EntryKind.SELECTOR_MAP, "k1")
    assert result is not None
    assert result.schema_version == CURRENT_SCHEMA_VERSION


def test_get_rejects_future_schema(backend: SqliteStore):
    entry = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP,
        key="future",
        sha="s1",
        payload={"data": 1},
        schema_version=99,
    )
    backend.put(entry)

    store = KnowledgeStore(backend=backend)
    with pytest.raises(KnowledgeStoreError, match="newer"):
        store.get(EntryKind.SELECTOR_MAP, "future")


def test_delete(store: KnowledgeStore):
    store.put(EntryKind.SELECTOR_MAP, "k1", "s1", {})
    assert store.delete(EntryKind.SELECTOR_MAP, "k1") is True
    assert store.get(EntryKind.SELECTOR_MAP, "k1") is None


def test_list_entries_applies_migration(store: KnowledgeStore):
    store.put(EntryKind.SELECTOR_MAP, "k1", "s1", {})
    store.put(EntryKind.CODE_SUMMARY, "k2", "s2", {})

    entries = store.list_entries()
    assert len(entries) == 2
    assert all(e.schema_version == CURRENT_SCHEMA_VERSION for e in entries)


def test_list_entries_filtered(store: KnowledgeStore):
    store.put(EntryKind.SELECTOR_MAP, "k1", "s1", {})
    store.put(EntryKind.CODE_SUMMARY, "k2", "s2", {})

    entries = store.list_entries(kind=EntryKind.SELECTOR_MAP)
    assert len(entries) == 1
    assert entries[0].kind == EntryKind.SELECTOR_MAP


def test_evict_lru_delegates_to_backend(store: KnowledgeStore):
    for i in range(5):
        store.put(EntryKind.SELECTOR_MAP, f"k{i}", f"s{i}", {"d": "x" * 50})
    evicted = store.evict_lru()
    assert evicted == 0  # default 100MB budget, entries are tiny


def test_expire_stale_targets_flaky_notes(store: KnowledgeStore, backend: SqliteStore):
    import time

    store.put(EntryKind.FLAKY_NOTES, "fn1", "s1", {"note": "old"})
    store.put(EntryKind.SELECTOR_MAP, "sm1", "s2", {"loc": "x"})

    # Backdate both entries
    backend._conn.execute(
        "UPDATE knowledge_entries SET last_accessed_at = ?",
        (time.time() - 200 * 86400,),
    )
    backend._conn.commit()

    expired = store.expire_stale()
    assert expired == 1
    assert store.get(EntryKind.FLAKY_NOTES, "fn1") is None
    assert store.get(EntryKind.SELECTOR_MAP, "sm1") is not None


def test_export_produces_valid_json(store: KnowledgeStore):
    store.put(EntryKind.SELECTOR_MAP, "k1", "s1", {"loc": "a"})
    store.put(EntryKind.CODE_SUMMARY, "k2", "s2", {"sum": "b"})

    result = store.export()
    assert result["schema_version"] == CURRENT_SCHEMA_VERSION
    assert "exported_at" in result
    assert len(result["entries"]) == 2

    # Verify it's JSON-serializable
    serialized = json.dumps(result)
    roundtripped = json.loads(serialized)
    assert roundtripped["schema_version"] == CURRENT_SCHEMA_VERSION
    assert len(roundtripped["entries"]) == 2


def test_export_empty_store(store: KnowledgeStore):
    result = store.export()
    assert result["entries"] == []
    assert result["schema_version"] == CURRENT_SCHEMA_VERSION


def test_export_entry_structure(store: KnowledgeStore):
    store.put(EntryKind.SELECTOR_MAP, "k1", "sha_abc", {"locator": "x"})

    result = store.export()
    entry = result["entries"][0]
    assert entry["kind"] == "selector_map"
    assert entry["key"] == "k1"
    assert entry["sha"] == "sha_abc"
    assert entry["payload"] == {"locator": "x"}
    assert entry["version_counter"] == 1
    assert entry["schema_version"] == CURRENT_SCHEMA_VERSION
    assert "created_at" in entry
    assert "updated_at" in entry
    assert "last_accessed_at" in entry
    assert entry["size_bytes"] > 0
