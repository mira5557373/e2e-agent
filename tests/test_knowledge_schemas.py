"""Tests for knowledge schema versioning and migration."""

import pytest

from e2e_agent.enums import EntryKind
from e2e_agent.exceptions import KnowledgeStoreError
from e2e_agent.knowledge.schemas import CURRENT_SCHEMA_VERSION, migrate_entry
from e2e_agent.types import KnowledgeEntry


def test_current_schema_version_matches_types():
    from e2e_agent.types import SCHEMA_VERSION

    assert CURRENT_SCHEMA_VERSION == SCHEMA_VERSION


def test_migrate_current_version_is_identity():
    entry = KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k", sha="s", payload={"a": 1})
    result = migrate_entry(entry)
    assert result is entry


def test_migrate_future_version_raises():
    entry = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP,
        key="k",
        sha="s",
        payload={},
        schema_version=99,
    )
    with pytest.raises(KnowledgeStoreError, match="newer"):
        migrate_entry(entry)


def test_migrate_old_version_raises():
    entry = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP,
        key="k",
        sha="s",
        payload={},
        schema_version=0,
    )
    with pytest.raises(KnowledgeStoreError, match="no migration path"):
        migrate_entry(entry)
