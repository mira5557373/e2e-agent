"""KnowledgeStore and StoreBackend protocol (spec section 4.5)."""

from __future__ import annotations

import dataclasses
import time
from typing import Any, Protocol, runtime_checkable

from e2e_agent.enums import EntryKind
from e2e_agent.knowledge.schemas import migrate_entry
from e2e_agent.types import SCHEMA_VERSION, KnowledgeEntry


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


class KnowledgeStore:
    """High-level knowledge store with schema migration, eviction, and TTL (spec section 4.5)."""

    def __init__(
        self,
        backend: StoreBackend,
        max_bytes: int = 100 * 1024 * 1024,
        flaky_ttl_days: int = 90,
    ) -> None:
        self._backend = backend
        self._max_bytes = max_bytes
        self._flaky_ttl_days = flaky_ttl_days

    def get(self, kind: EntryKind, key: str) -> KnowledgeEntry | None:
        entry = self._backend.get(kind, key)
        if entry is None:
            return None
        return migrate_entry(entry)

    def put(
        self,
        kind: EntryKind,
        key: str,
        sha: str,
        payload: dict[str, Any],
        expected_version: int | None = None,
    ) -> KnowledgeEntry:
        entry = KnowledgeEntry(
            kind=kind,
            key=key,
            sha=sha,
            payload=payload,
            schema_version=SCHEMA_VERSION,
        )
        return self._backend.put(entry, expected_version)

    def delete(self, kind: EntryKind, key: str) -> bool:
        return self._backend.delete(kind, key)

    def list_entries(self, kind: EntryKind | None = None) -> list[KnowledgeEntry]:
        entries = self._backend.list_entries(kind)
        return [migrate_entry(e) for e in entries]

    def evict_lru(self) -> int:
        return self._backend.evict_lru(self._max_bytes)

    def expire_stale(self) -> int:
        cutoff = time.time() - self._flaky_ttl_days * 86400
        return self._backend.expire_before(EntryKind.FLAKY_NOTES, cutoff)

    def export(self) -> dict[str, Any]:
        entries = self.list_entries()
        return {
            "schema_version": SCHEMA_VERSION,
            "exported_at": time.time(),
            "entries": [dataclasses.asdict(e) for e in entries],
        }

    def close(self) -> None:
        self._backend.close()
