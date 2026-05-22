"""Versioned schemas and migration for KnowledgeStore entries (spec section 4.5)."""

from __future__ import annotations

from e2e_agent.exceptions import KnowledgeStoreError
from e2e_agent.types import SCHEMA_VERSION, KnowledgeEntry

CURRENT_SCHEMA_VERSION = SCHEMA_VERSION


def migrate_entry(entry: KnowledgeEntry) -> KnowledgeEntry:
    """Migrate an entry to the current schema version on read.

    Returns the entry unchanged if already at current version.
    Raises KnowledgeStoreError for unsupported versions.
    """
    if entry.schema_version == CURRENT_SCHEMA_VERSION:
        return entry
    if entry.schema_version > CURRENT_SCHEMA_VERSION:
        raise KnowledgeStoreError(
            f"entry schema version {entry.schema_version} is newer than "
            f"current {CURRENT_SCHEMA_VERSION}"
        )
    raise KnowledgeStoreError(
        f"no migration path from schema version {entry.schema_version} to {CURRENT_SCHEMA_VERSION}"
    )
