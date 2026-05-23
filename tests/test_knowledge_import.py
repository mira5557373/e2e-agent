# tests/test_knowledge_import.py
"""Tests for KnowledgeStore.import_entries()."""

from __future__ import annotations

import time

import pytest

from e2e_agent.enums import EntryKind
from e2e_agent.exceptions import KnowledgeStoreError
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import SCHEMA_VERSION


class TestImportEntries:
    def test_import_empty(self, knowledge_store: KnowledgeStore):
        data = {"schema_version": SCHEMA_VERSION, "exported_at": time.time(), "entries": []}
        count = knowledge_store.import_entries(data)
        assert count == 0

    def test_import_single_entry(self, knowledge_store: KnowledgeStore):
        data = {
            "schema_version": SCHEMA_VERSION,
            "exported_at": time.time(),
            "entries": [
                {
                    "kind": "selector_map",
                    "key": "login-form",
                    "sha": "abc123",
                    "payload": {"selector": "#login"},
                    "version_counter": 1,
                    "schema_version": SCHEMA_VERSION,
                    "created_at": 1700000000.0,
                    "updated_at": 1700000000.0,
                    "last_accessed_at": 1700000000.0,
                    "size_bytes": 25,
                },
            ],
        }
        count = knowledge_store.import_entries(data)
        assert count == 1
        entry = knowledge_store.get(EntryKind.SELECTOR_MAP, "login-form")
        assert entry is not None
        assert entry.sha == "abc123"
        assert entry.payload == {"selector": "#login"}

    def test_import_multiple_entries(self, knowledge_store: KnowledgeStore):
        data = {
            "schema_version": SCHEMA_VERSION,
            "exported_at": time.time(),
            "entries": [
                {
                    "kind": "selector_map",
                    "key": "btn-a",
                    "sha": "aaa",
                    "payload": {"s": "a"},
                    "version_counter": 1,
                    "schema_version": SCHEMA_VERSION,
                    "created_at": 1700000000.0,
                    "updated_at": 1700000000.0,
                    "last_accessed_at": 1700000000.0,
                    "size_bytes": 10,
                },
                {
                    "kind": "flaky_notes",
                    "key": "test-x",
                    "sha": "bbb",
                    "payload": {"note": "flaky"},
                    "version_counter": 1,
                    "schema_version": SCHEMA_VERSION,
                    "created_at": 1700000000.0,
                    "updated_at": 1700000000.0,
                    "last_accessed_at": 1700000000.0,
                    "size_bytes": 15,
                },
            ],
        }
        count = knowledge_store.import_entries(data)
        assert count == 2
        assert knowledge_store.get(EntryKind.SELECTOR_MAP, "btn-a") is not None
        assert knowledge_store.get(EntryKind.FLAKY_NOTES, "test-x") is not None

    def test_import_upserts_existing(self, knowledge_store: KnowledgeStore):
        knowledge_store.put(EntryKind.SELECTOR_MAP, "k1", sha="old", payload={"v": 1})
        data = {
            "schema_version": SCHEMA_VERSION,
            "exported_at": time.time(),
            "entries": [
                {
                    "kind": "selector_map",
                    "key": "k1",
                    "sha": "new",
                    "payload": {"v": 2},
                    "version_counter": 1,
                    "schema_version": SCHEMA_VERSION,
                    "created_at": 1700000000.0,
                    "updated_at": 1700000000.0,
                    "last_accessed_at": 1700000000.0,
                    "size_bytes": 10,
                },
            ],
        }
        count = knowledge_store.import_entries(data)
        assert count == 1
        entry = knowledge_store.get(EntryKind.SELECTOR_MAP, "k1")
        assert entry is not None
        assert entry.sha == "new"
        assert entry.payload == {"v": 2}

    def test_import_rejects_future_schema(self, knowledge_store: KnowledgeStore):
        data = {
            "schema_version": SCHEMA_VERSION + 99,
            "exported_at": time.time(),
            "entries": [],
        }
        with pytest.raises(KnowledgeStoreError, match="newer"):
            knowledge_store.import_entries(data)

    def test_import_rejects_missing_schema_version(self, knowledge_store: KnowledgeStore):
        data = {"exported_at": time.time(), "entries": []}
        with pytest.raises(KnowledgeStoreError, match="schema_version"):
            knowledge_store.import_entries(data)

    def test_import_rejects_invalid_kind(self, knowledge_store: KnowledgeStore):
        data = {
            "schema_version": SCHEMA_VERSION,
            "exported_at": time.time(),
            "entries": [
                {
                    "kind": "not_a_real_kind",
                    "key": "k",
                    "sha": "s",
                    "payload": {},
                    "version_counter": 1,
                    "schema_version": SCHEMA_VERSION,
                    "created_at": 0.0,
                    "updated_at": 0.0,
                    "last_accessed_at": 0.0,
                    "size_bytes": 0,
                },
            ],
        }
        with pytest.raises(KnowledgeStoreError, match="kind"):
            knowledge_store.import_entries(data)

    def test_import_rejects_missing_required_fields(self, knowledge_store: KnowledgeStore):
        data = {
            "schema_version": SCHEMA_VERSION,
            "exported_at": time.time(),
            "entries": [{"kind": "selector_map"}],  # missing key, sha, payload
        }
        with pytest.raises(KnowledgeStoreError, match="missing required field"):
            knowledge_store.import_entries(data)

    def test_import_rejects_non_int_schema_version(self, knowledge_store: KnowledgeStore):
        data = {"schema_version": "1", "exported_at": time.time(), "entries": []}
        with pytest.raises(KnowledgeStoreError, match="integer"):
            knowledge_store.import_entries(data)

    def test_import_atomic_no_partial_on_bad_entry(self, knowledge_store: KnowledgeStore):
        data = {
            "schema_version": SCHEMA_VERSION,
            "exported_at": time.time(),
            "entries": [
                {
                    "kind": "selector_map",
                    "key": "good-1",
                    "sha": "aaa",
                    "payload": {"v": 1},
                },
                {
                    "kind": "not_a_real_kind",
                    "key": "bad",
                    "sha": "bbb",
                    "payload": {},
                },
            ],
        }
        with pytest.raises(KnowledgeStoreError, match="kind"):
            knowledge_store.import_entries(data)
        assert knowledge_store.get(EntryKind.SELECTOR_MAP, "good-1") is None


class TestExportImportRoundTrip:
    def test_round_trip_preserves_entries(self, knowledge_store: KnowledgeStore):
        knowledge_store.put(EntryKind.SELECTOR_MAP, "sel-1", sha="s1", payload={"a": 1})
        knowledge_store.put(EntryKind.COVERAGE_MAP, "cov-1", sha="s2", payload={"b": 2})
        knowledge_store.put(EntryKind.FLAKY_NOTES, "flk-1", sha="s3", payload={"c": 3})

        exported = knowledge_store.export()
        assert len(exported["entries"]) == 3

        # Delete all, then re-import
        knowledge_store.delete(EntryKind.SELECTOR_MAP, "sel-1")
        knowledge_store.delete(EntryKind.COVERAGE_MAP, "cov-1")
        knowledge_store.delete(EntryKind.FLAKY_NOTES, "flk-1")
        assert knowledge_store.list_entries() == []

        count = knowledge_store.import_entries(exported)
        assert count == 3

        restored = knowledge_store.get(EntryKind.SELECTOR_MAP, "sel-1")
        assert restored is not None
        assert restored.sha == "s1"
        assert restored.payload == {"a": 1}

        restored_cov = knowledge_store.get(EntryKind.COVERAGE_MAP, "cov-1")
        assert restored_cov is not None
        assert restored_cov.payload == {"b": 2}
