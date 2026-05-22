"""Tests for the SqliteStore knowledge-store adapter."""

from pathlib import Path

import pytest

from e2e_agent.enums import EntryKind
from e2e_agent.exceptions import OptimisticLockError
from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore
from e2e_agent.knowledge.store import StoreBackend
from e2e_agent.types import KnowledgeEntry


@pytest.fixture
def store(tmp_path: Path):
    s = SqliteStore(tmp_path / "test.sqlite")
    yield s
    s.close()


def test_sqlite_store_satisfies_protocol(store: SqliteStore):
    assert isinstance(store, StoreBackend)


def test_init_creates_database_file(tmp_path: Path):
    db_path = tmp_path / "knowledge.sqlite"
    s = SqliteStore(db_path)
    assert db_path.exists()
    s.close()


def test_get_returns_none_for_missing(store: SqliteStore):
    assert store.get(EntryKind.SELECTOR_MAP, "nonexistent") is None


def test_put_and_get_roundtrip(store: SqliteStore):
    entry = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP,
        key="/login#email",
        sha="abc123",
        payload={"locator": "getByRole('textbox')"},
    )
    stored = store.put(entry)
    assert stored.version_counter == 1
    assert stored.size_bytes > 0

    retrieved = store.get(EntryKind.SELECTOR_MAP, "/login#email")
    assert retrieved is not None
    assert retrieved.kind == EntryKind.SELECTOR_MAP
    assert retrieved.key == "/login#email"
    assert retrieved.sha == "abc123"
    assert retrieved.payload == {"locator": "getByRole('textbox')"}
    assert retrieved.version_counter == 1


def test_put_upsert_increments_version(store: SqliteStore):
    entry = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP,
        key="k1",
        sha="sha_v1",
        payload={"v": 1},
    )
    first = store.put(entry)
    assert first.version_counter == 1

    entry_v2 = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP,
        key="k1",
        sha="sha_v2",
        payload={"v": 2},
    )
    second = store.put(entry_v2)
    assert second.version_counter == 2
    assert second.sha == "sha_v2"
    assert second.payload == {"v": 2}

    retrieved = store.get(EntryKind.SELECTOR_MAP, "k1")
    assert retrieved is not None
    assert retrieved.version_counter == 2


def test_put_upsert_preserves_created_at(store: SqliteStore):
    entry = KnowledgeEntry(
        kind=EntryKind.CODE_SUMMARY,
        key="src/app.tsx",
        sha="s1",
        payload={"summary": "app root"},
    )
    first = store.put(entry)
    created = first.created_at

    updated = KnowledgeEntry(
        kind=EntryKind.CODE_SUMMARY,
        key="src/app.tsx",
        sha="s2",
        payload={"summary": "updated"},
    )
    second = store.put(updated)
    assert second.created_at == pytest.approx(created, abs=0.01)
    assert second.updated_at >= first.updated_at


def test_get_updates_last_accessed_at(store: SqliteStore):
    import time

    entry = KnowledgeEntry(
        kind=EntryKind.ROUTES_INDEX,
        key="/api",
        sha="s1",
        payload={"route": "/api"},
    )
    stored = store.put(entry)
    first_access = stored.last_accessed_at

    time.sleep(0.02)
    retrieved = store.get(EntryKind.ROUTES_INDEX, "/api")
    assert retrieved is not None
    assert retrieved.last_accessed_at > first_access


def test_put_with_correct_expected_version(store: SqliteStore):
    entry = KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k1", sha="s1", payload={"v": 1})
    stored = store.put(entry)
    assert stored.version_counter == 1

    updated = KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k1", sha="s2", payload={"v": 2})
    result = store.put(updated, expected_version=1)
    assert result.version_counter == 2
    assert result.payload == {"v": 2}


def test_put_with_wrong_expected_version_raises(store: SqliteStore):
    entry = KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k1", sha="s1", payload={"v": 1})
    store.put(entry)

    updated = KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k1", sha="s2", payload={"v": 2})
    with pytest.raises(OptimisticLockError, match="version conflict"):
        store.put(updated, expected_version=999)


def test_put_with_expected_version_on_missing_entry_raises(store: SqliteStore):
    entry = KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="missing", sha="s1", payload={})
    with pytest.raises(OptimisticLockError, match="not found"):
        store.put(entry, expected_version=1)


def test_delete_existing_entry(store: SqliteStore):
    entry = KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k1", sha="s1", payload={"a": 1})
    store.put(entry)
    assert store.delete(EntryKind.SELECTOR_MAP, "k1") is True
    assert store.get(EntryKind.SELECTOR_MAP, "k1") is None


def test_delete_missing_entry_returns_false(store: SqliteStore):
    assert store.delete(EntryKind.SELECTOR_MAP, "nonexistent") is False


def test_list_entries_all(store: SqliteStore):
    store.put(KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k1", sha="s1", payload={}))
    store.put(KnowledgeEntry(kind=EntryKind.CODE_SUMMARY, key="k2", sha="s2", payload={}))
    store.put(KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k3", sha="s3", payload={}))

    entries = store.list_entries()
    assert len(entries) == 3


def test_list_entries_filtered_by_kind(store: SqliteStore):
    store.put(KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k1", sha="s1", payload={}))
    store.put(KnowledgeEntry(kind=EntryKind.CODE_SUMMARY, key="k2", sha="s2", payload={}))
    store.put(KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k3", sha="s3", payload={}))

    entries = store.list_entries(kind=EntryKind.SELECTOR_MAP)
    assert len(entries) == 2
    assert all(e.kind == EntryKind.SELECTOR_MAP for e in entries)


def test_list_entries_empty(store: SqliteStore):
    assert store.list_entries() == []


def test_total_size_bytes(store: SqliteStore):
    store.put(
        KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k1", sha="s1", payload={"data": "a"})
    )
    store.put(
        KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k2", sha="s2", payload={"data": "b"})
    )

    total = store.total_size_bytes()
    assert total > 0


def test_total_size_bytes_empty(store: SqliteStore):
    assert store.total_size_bytes() == 0


def test_evict_lru_removes_oldest_accessed(store: SqliteStore):
    import time

    store.put(
        KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="old", sha="s1", payload={"x": "a" * 100})
    )
    time.sleep(0.02)
    store.put(
        KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="new", sha="s2", payload={"x": "b" * 100})
    )

    # Touch "new" to ensure it's most recently accessed
    store.get(EntryKind.SELECTOR_MAP, "new")

    # Evict to a budget that only fits one entry
    single_size = store.get(EntryKind.SELECTOR_MAP, "new").size_bytes
    evicted = store.evict_lru(target_bytes=single_size)
    assert evicted == 1

    # "old" should be gone (least recently accessed), "new" should remain
    assert store.get(EntryKind.SELECTOR_MAP, "old") is None
    assert store.get(EntryKind.SELECTOR_MAP, "new") is not None


def test_evict_lru_noop_when_under_budget(store: SqliteStore):
    store.put(KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k1", sha="s1", payload={}))
    evicted = store.evict_lru(target_bytes=1_000_000)
    assert evicted == 0


def test_evict_lru_returns_count(store: SqliteStore):
    for i in range(5):
        store.put(
            KnowledgeEntry(
                kind=EntryKind.SELECTOR_MAP, key=f"k{i}", sha=f"s{i}", payload={"d": "x" * 50}
            )
        )
    evicted = store.evict_lru(target_bytes=0)
    assert evicted == 5
    assert store.total_size_bytes() == 0


def test_expire_before_removes_old_entries(store: SqliteStore):
    import time

    old_entry = KnowledgeEntry(
        kind=EntryKind.FLAKY_NOTES,
        key="old_note",
        sha="s1",
        payload={"note": "flaky"},
    )
    store.put(old_entry)

    # Backdate last_accessed_at to simulate a stale entry
    store._conn.execute(
        "UPDATE knowledge_entries SET last_accessed_at = ? WHERE key = ?",
        (time.time() - 200 * 86400, "old_note"),
    )
    store._conn.commit()

    fresh_entry = KnowledgeEntry(
        kind=EntryKind.FLAKY_NOTES,
        key="fresh_note",
        sha="s2",
        payload={"note": "recent"},
    )
    store.put(fresh_entry)

    cutoff = time.time() - 90 * 86400
    expired = store.expire_before(EntryKind.FLAKY_NOTES, cutoff)
    assert expired == 1
    assert store.get(EntryKind.FLAKY_NOTES, "old_note") is None
    assert store.get(EntryKind.FLAKY_NOTES, "fresh_note") is not None


def test_expire_before_only_affects_specified_kind(store: SqliteStore):
    import time

    store.put(KnowledgeEntry(kind=EntryKind.FLAKY_NOTES, key="fn1", sha="s1", payload={}))
    store.put(KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="sm1", sha="s2", payload={}))

    # Backdate both
    store._conn.execute(
        "UPDATE knowledge_entries SET last_accessed_at = ?",
        (time.time() - 200 * 86400,),
    )
    store._conn.commit()

    cutoff = time.time() - 90 * 86400
    expired = store.expire_before(EntryKind.FLAKY_NOTES, cutoff)
    assert expired == 1
    assert store.get(EntryKind.SELECTOR_MAP, "sm1") is not None


def test_expire_before_returns_zero_when_nothing_expired(store: SqliteStore):
    store.put(KnowledgeEntry(kind=EntryKind.FLAKY_NOTES, key="fn1", sha="s1", payload={}))
    cutoff = 0.0  # everything is newer than epoch
    assert store.expire_before(EntryKind.FLAKY_NOTES, cutoff) == 0
