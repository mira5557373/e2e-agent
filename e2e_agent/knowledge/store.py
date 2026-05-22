"""KnowledgeStore and StoreBackend protocol (spec section 4.5)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from e2e_agent.enums import EntryKind
from e2e_agent.types import KnowledgeEntry


@runtime_checkable
class StoreBackend(Protocol):
    """Storage adapter interface for KnowledgeStore entries.

    Implementations: SqliteStore (P1), PostgresStore (P3).
    """

    def get(self, kind: EntryKind, key: str) -> KnowledgeEntry | None: ...

    def put(self, entry: KnowledgeEntry, expected_version: int | None = None) -> KnowledgeEntry: ...

    def delete(self, kind: EntryKind, key: str) -> bool: ...

    def list_entries(self, kind: EntryKind | None = None) -> list[KnowledgeEntry]: ...

    def total_size_bytes(self) -> int: ...

    def evict_lru(self, target_bytes: int) -> int: ...

    def expire_before(self, kind: EntryKind, cutoff_timestamp: float) -> int: ...

    def close(self) -> None: ...
