"""SQLite-backed storage adapter for KnowledgeStore (spec section 4.5)."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from e2e_agent.enums import EntryKind
from e2e_agent.exceptions import OptimisticLockError
from e2e_agent.types import KnowledgeEntry

_COLUMNS = (
    "kind, key, sha, payload, version_counter, schema_version, "
    "created_at, updated_at, last_accessed_at, size_bytes"
)


class SqliteStore:
    """SQLite adapter implementing the StoreBackend protocol."""

    def __init__(self, db_path: Path) -> None:
        self._conn = sqlite3.connect(str(db_path))
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._ensure_table()

    def _ensure_table(self) -> None:
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS knowledge_entries (
                kind TEXT NOT NULL,
                key TEXT NOT NULL,
                sha TEXT NOT NULL,
                payload TEXT NOT NULL,
                version_counter INTEGER NOT NULL DEFAULT 1,
                schema_version INTEGER NOT NULL DEFAULT 1,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                last_accessed_at REAL NOT NULL,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (kind, key)
            )"""
        )
        self._conn.commit()

    def get(self, kind: EntryKind, key: str) -> KnowledgeEntry | None:
        now = time.time()
        cursor = self._conn.execute(
            f"UPDATE knowledge_entries SET last_accessed_at = ? "
            f"WHERE kind = ? AND key = ? "
            f"RETURNING {_COLUMNS}",
            (now, kind.value, key),
        )
        row = cursor.fetchone()
        self._conn.commit()
        if row is None:
            return None
        return self._row_to_entry(row)

    def put(self, entry: KnowledgeEntry, expected_version: int | None = None) -> KnowledgeEntry:
        now = time.time()
        payload_json = json.dumps(entry.payload, separators=(",", ":"))
        size = len(payload_json.encode("utf-8"))

        if expected_version is not None:
            cursor = self._conn.execute(
                f"UPDATE knowledge_entries SET sha = ?, payload = ?, "
                f"version_counter = version_counter + 1, schema_version = ?, "
                f"updated_at = ?, last_accessed_at = ?, size_bytes = ? "
                f"WHERE kind = ? AND key = ? AND version_counter = ? "
                f"RETURNING {_COLUMNS}",
                (
                    entry.sha,
                    payload_json,
                    entry.schema_version,
                    now,
                    now,
                    size,
                    entry.kind.value,
                    entry.key,
                    expected_version,
                ),
            )
            row = cursor.fetchone()
            if row is None:
                self._conn.rollback()
                existing = self._conn.execute(
                    "SELECT version_counter FROM knowledge_entries WHERE kind = ? AND key = ?",
                    (entry.kind.value, entry.key),
                ).fetchone()
                if existing is None:
                    raise OptimisticLockError(
                        f"entry ({entry.kind.value}, {entry.key}) not found; "
                        f"cannot verify expected_version={expected_version}"
                    )
                raise OptimisticLockError(
                    f"version conflict on ({entry.kind.value}, {entry.key}): "
                    f"expected {expected_version}, found {existing[0]}"
                )
            self._conn.commit()
            return self._row_to_entry(row)

        cursor = self._conn.execute(
            f"INSERT INTO knowledge_entries ({_COLUMNS}) "
            f"VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?) "
            f"ON CONFLICT(kind, key) DO UPDATE SET "
            f"sha = excluded.sha, payload = excluded.payload, "
            f"version_counter = knowledge_entries.version_counter + 1, "
            f"schema_version = excluded.schema_version, "
            f"updated_at = excluded.updated_at, "
            f"last_accessed_at = excluded.last_accessed_at, "
            f"size_bytes = excluded.size_bytes "
            f"RETURNING {_COLUMNS}",
            (
                entry.kind.value,
                entry.key,
                entry.sha,
                payload_json,
                entry.schema_version,
                now,
                now,
                now,
                size,
            ),
        )
        row = cursor.fetchone()
        self._conn.commit()
        return self._row_to_entry(row)

    def delete(self, kind: EntryKind, key: str) -> bool:
        cursor = self._conn.execute(
            "DELETE FROM knowledge_entries WHERE kind = ? AND key = ?",
            (kind.value, key),
        )
        self._conn.commit()
        return cursor.rowcount > 0

    def list_entries(self, kind: EntryKind | None = None) -> list[KnowledgeEntry]:
        if kind is not None:
            rows = self._conn.execute(
                f"SELECT {_COLUMNS} FROM knowledge_entries WHERE kind = ? ORDER BY key",
                (kind.value,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                f"SELECT {_COLUMNS} FROM knowledge_entries ORDER BY kind, key"
            ).fetchall()
        return [self._row_to_entry(row) for row in rows]

    def total_size_bytes(self) -> int:
        row = self._conn.execute(
            "SELECT COALESCE(SUM(size_bytes), 0) FROM knowledge_entries"
        ).fetchone()
        return row[0]

    def evict_lru(self, target_bytes: int) -> int:
        current = self.total_size_bytes()
        if current <= target_bytes:
            return 0
        to_free = current - target_bytes
        rows = self._conn.execute(
            "SELECT kind, key, size_bytes FROM knowledge_entries ORDER BY last_accessed_at ASC"
        ).fetchall()
        freed = 0
        keys_to_delete: list[tuple[str, str]] = []
        for kind_val, key, size in rows:
            if freed >= to_free:
                break
            keys_to_delete.append((kind_val, key))
            freed += size
        for kind_val, key in keys_to_delete:
            self._conn.execute(
                "DELETE FROM knowledge_entries WHERE kind = ? AND key = ?",
                (kind_val, key),
            )
        self._conn.commit()
        return len(keys_to_delete)

    def expire_before(self, kind: EntryKind, cutoff_timestamp: float) -> int:
        cursor = self._conn.execute(
            "DELETE FROM knowledge_entries WHERE kind = ? AND last_accessed_at < ?",
            (kind.value, cutoff_timestamp),
        )
        self._conn.commit()
        return cursor.rowcount

    def close(self) -> None:
        self._conn.close()

    def _row_to_entry(self, row: tuple) -> KnowledgeEntry:
        return KnowledgeEntry(
            kind=EntryKind(row[0]),
            key=row[1],
            sha=row[2],
            payload=json.loads(row[3]),
            version_counter=row[4],
            schema_version=row[5],
            created_at=row[6],
            updated_at=row[7],
            last_accessed_at=row[8],
            size_bytes=row[9],
        )
