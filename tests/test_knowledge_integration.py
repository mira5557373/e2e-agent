"""End-to-end integration test for the KnowledgeStore stack."""

import json
import time

import pytest

from e2e_agent.enums import EntryKind
from e2e_agent.events import EventBus, KnowledgeUpdated
from e2e_agent.exceptions import OptimisticLockError
from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore
from e2e_agent.knowledge.schemas import CURRENT_SCHEMA_VERSION
from e2e_agent.knowledge.store import KnowledgeStore


def test_full_lifecycle(knowledge_store: KnowledgeStore, sqlite_store: SqliteStore):
    """Full put/get/update/evict/expire/export cycle."""
    store = knowledge_store

    # 1. Store entries across multiple kinds
    store.put(EntryKind.SELECTOR_MAP, "/login#email", "sha1", {"locator": "getByRole('textbox')"})
    store.put(
        EntryKind.SELECTOR_MAP, "/login#password", "sha2", {"locator": "getByLabel('Password')"}
    )
    store.put(EntryKind.COVERAGE_MAP, "/login", "sha3", {"status": "green", "intent_hash": "abc"})
    store.put(EntryKind.CODE_SUMMARY, "src/app.tsx", "sha4", {"summary": "main entry"})
    store.put(EntryKind.FLAKY_NOTES, "/checkout", "sha5", {"note": "timing issue on CI"})

    # 2. Read and verify
    email_sel = store.get(EntryKind.SELECTOR_MAP, "/login#email")
    assert email_sel is not None
    assert email_sel.payload["locator"] == "getByRole('textbox')"
    assert email_sel.schema_version == CURRENT_SCHEMA_VERSION

    # 3. Update with optimistic lock
    first = store.put(
        EntryKind.SELECTOR_MAP,
        "/login#email",
        "sha1_v2",
        {"locator": "getByLabel('Email')"},
        expected_version=1,
    )
    assert first.version_counter == 2
    with pytest.raises(OptimisticLockError):
        store.put(
            EntryKind.SELECTOR_MAP,
            "/login#email",
            "sha1_v3",
            {"locator": "bad"},
            expected_version=1,
        )

    # 4. List by kind
    selectors = store.list_entries(kind=EntryKind.SELECTOR_MAP)
    assert len(selectors) == 2

    all_entries = store.list_entries()
    assert len(all_entries) == 5

    # 5. Delete
    assert store.delete(EntryKind.CODE_SUMMARY, "src/app.tsx") is True
    assert store.get(EntryKind.CODE_SUMMARY, "src/app.tsx") is None
    assert len(store.list_entries()) == 4

    # 6. TTL expiry on flaky_notes
    sqlite_store._conn.execute(
        "UPDATE knowledge_entries SET last_accessed_at = ? WHERE kind = ?",
        (time.time() - 200 * 86400, EntryKind.FLAKY_NOTES.value),
    )
    sqlite_store._conn.commit()
    expired = store.expire_stale()
    assert expired == 1
    assert store.get(EntryKind.FLAKY_NOTES, "/checkout") is None

    # 7. Export
    export = store.export()
    assert export["schema_version"] == CURRENT_SCHEMA_VERSION
    assert len(export["entries"]) == 3
    serialized = json.dumps(export)
    assert json.loads(serialized) == export


def test_event_bus_emits_knowledge_updated(bus: EventBus):
    """KnowledgeUpdated events integrate with the existing EventBus."""
    received = []
    bus.subscribe(lambda e: received.append(e))

    evt = KnowledgeUpdated(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent="coordinator",
        timestamp=0.0,
        level="info",
        kind="selector_map",
        keys_changed=["/login#email"],
    )
    delivered = bus.emit(evt)
    assert len(received) == 1
    assert received[0].kind == "selector_map"
    assert received[0].keys_changed == ["/login#email"]
    assert delivered.seq == 1


def test_sqlite_store_persistence(knowledge_db, sqlite_store: SqliteStore):
    """Data survives close + reopen."""
    from e2e_agent.knowledge.store import KnowledgeStore

    store1 = KnowledgeStore(backend=sqlite_store)
    store1.put(EntryKind.ROUTES_INDEX, "/api/users", "sha1", {"methods": ["GET", "POST"]})
    sqlite_store.close()

    store2_backend = SqliteStore(knowledge_db)
    store2 = KnowledgeStore(backend=store2_backend)
    entry = store2.get(EntryKind.ROUTES_INDEX, "/api/users")
    assert entry is not None
    assert entry.payload == {"methods": ["GET", "POST"]}
    store2_backend.close()


def test_eviction_under_tight_budget(knowledge_store: KnowledgeStore):
    """LRU eviction removes oldest-accessed entries to meet budget."""
    import time

    for i in range(10):
        knowledge_store.put(EntryKind.SELECTOR_MAP, f"sel_{i}", f"sha_{i}", {"data": "x" * 100})
        time.sleep(0.01)

    # Touch only the last 3 to make them most-recently-accessed
    for i in range(7, 10):
        knowledge_store.get(EntryKind.SELECTOR_MAP, f"sel_{i}")

    tight_store = KnowledgeStore(
        backend=knowledge_store._backend,
        max_bytes=knowledge_store._backend.total_size_bytes() // 2,
    )
    evicted = tight_store.evict_lru()
    assert evicted > 0

    remaining = tight_store.list_entries()
    remaining_keys = {e.key for e in remaining}
    # The most recently accessed entries (sel_7, sel_8, sel_9) should survive
    for i in range(7, 10):
        assert f"sel_{i}" in remaining_keys
