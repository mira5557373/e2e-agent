# P1.M2 KnowledgeStore Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the per-project KnowledgeStore with SQLite backend, schema migration on read, optimistic locking, LRU eviction, and TTL expiry (spec section 4.5).

**Architecture:** Two-layer design. A high-level `KnowledgeStore` class in `knowledge/store.py` provides the public API with schema migration on read, while `SqliteStore` in `knowledge/adapters/sqlite_store.py` handles raw SQLite persistence. Entries are keyed by `(EntryKind, key)` with 6 entry kinds. A `StoreBackend` protocol defines the adapter interface so PostgresStore can be added in P3 without changing the KnowledgeStore class. Optimistic concurrency uses a `version_counter` incremented atomically on each write. LRU eviction and TTL expiry are backend operations orchestrated by the KnowledgeStore wrapper.

**Tech Stack:** Python 3.11+, sqlite3 (stdlib), dataclasses, existing e2e_agent enums/types/exceptions/events.

---

## File Structure

```
e2e_agent/
  enums.py                           -- MODIFY: add EntryKind (6 values)
  exceptions.py                      -- MODIFY: add KnowledgeStoreError, OptimisticLockError
  types.py                           -- MODIFY: add KnowledgeEntry dataclass
  events.py                          -- MODIFY: add KnowledgeUpdated event
  knowledge/
    __init__.py                      -- CREATE: package re-exports
    schemas.py                       -- CREATE: CURRENT_SCHEMA_VERSION, migrate_entry()
    store.py                         -- CREATE: StoreBackend protocol + KnowledgeStore class
    adapters/
      __init__.py                    -- CREATE: re-exports SqliteStore
      sqlite_store.py                -- CREATE: SqliteStore (sqlite3 adapter)

tests/
  test_enums.py                      -- MODIFY: add EntryKind + exception tests
  test_types.py                      -- MODIFY: add KnowledgeEntry tests
  test_knowledge_schemas.py          -- CREATE: schema migration tests
  test_sqlite_store.py               -- CREATE: SqliteStore unit tests
  test_knowledge_store.py            -- CREATE: KnowledgeStore wrapper tests
  test_events.py                     -- MODIFY: add KnowledgeUpdated tests
  test_knowledge_integration.py      -- CREATE: end-to-end integration test
  conftest.py                        -- MODIFY: add knowledge fixtures
```

---

### Task 1: EntryKind enum + KnowledgeStore exceptions

**Files:**
- Modify: `e2e_agent/enums.py`
- Modify: `e2e_agent/exceptions.py`
- Modify: `tests/test_enums.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_enums.py`:

```python
from e2e_agent.enums import EntryKind
from e2e_agent.exceptions import KnowledgeStoreError, OptimisticLockError, E2eAgentError


def test_entry_kind_has_six_members():
    assert len(EntryKind) == 6


def test_entry_kind_values():
    expected = {
        "routes_index", "selector_map", "login_recipes",
        "coverage_map", "flaky_notes", "code_summary",
    }
    assert {e.value for e in EntryKind} == expected


def test_entry_kind_is_str():
    assert isinstance(EntryKind.SELECTOR_MAP, str)
    assert EntryKind.SELECTOR_MAP == "selector_map"


def test_knowledge_store_error_hierarchy():
    assert issubclass(KnowledgeStoreError, E2eAgentError)
    assert issubclass(OptimisticLockError, KnowledgeStoreError)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_enums.py -v -k "entry_kind or knowledge_store_error"`
Expected: FAIL with `ImportError` (EntryKind and exception classes don't exist yet)

- [ ] **Step 3: Implement EntryKind and exceptions**

Add to `e2e_agent/enums.py` after the `SelectorStrategy` class:

```python
class EntryKind(StrEnum):
    """KnowledgeStore entry kinds (spec section 4.5)."""

    ROUTES_INDEX = "routes_index"
    SELECTOR_MAP = "selector_map"
    LOGIN_RECIPES = "login_recipes"
    COVERAGE_MAP = "coverage_map"
    FLAKY_NOTES = "flaky_notes"
    CODE_SUMMARY = "code_summary"
```

Add to `e2e_agent/exceptions.py` after the `RedactionError` class:

```python
class KnowledgeStoreError(E2eAgentError):
    """Base for knowledge-store failures."""


class OptimisticLockError(KnowledgeStoreError):
    """Raised when a write conflicts with a concurrent update."""
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_enums.py -v`
Expected: all tests PASS (existing + 4 new)

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/enums.py e2e_agent/exceptions.py tests/test_enums.py
git commit -m "feat: add EntryKind enum and knowledge-store exceptions"
```

---

### Task 2: KnowledgeEntry dataclass

**Files:**
- Modify: `e2e_agent/types.py`
- Modify: `tests/test_types.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_types.py`:

```python
from e2e_agent.enums import EntryKind
from e2e_agent.types import KnowledgeEntry, SCHEMA_VERSION


def test_knowledge_entry_construction():
    entry = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP,
        key="/login#email",
        sha="abc123def456",
        payload={"locator": "getByRole('textbox', {name: 'Email'})"},
    )
    assert entry.kind == EntryKind.SELECTOR_MAP
    assert entry.key == "/login#email"
    assert entry.sha == "abc123def456"
    assert entry.payload == {"locator": "getByRole('textbox', {name: 'Email'})"}
    assert entry.version_counter == 1
    assert entry.schema_version == SCHEMA_VERSION
    assert entry.size_bytes == 0


def test_knowledge_entry_timestamps_auto_set():
    entry = KnowledgeEntry(
        kind=EntryKind.CODE_SUMMARY,
        key="src/index.tsx",
        sha="deadbeef",
        payload={"summary": "main entry point"},
    )
    assert entry.created_at > 0
    assert entry.updated_at > 0
    assert entry.last_accessed_at > 0


def test_knowledge_entry_payload_isolation():
    payload = {"data": [1, 2, 3]}
    e1 = KnowledgeEntry(kind=EntryKind.FLAKY_NOTES, key="k1", sha="s1", payload=payload)
    e2 = KnowledgeEntry(kind=EntryKind.FLAKY_NOTES, key="k2", sha="s2", payload=payload)
    e1.payload["data"].append(4)
    assert e2.payload["data"] == [1, 2, 3, 4]  # dataclass shares refs (by design)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_types.py -v -k "knowledge_entry"`
Expected: FAIL with `ImportError` (KnowledgeEntry doesn't exist yet)

- [ ] **Step 3: Implement KnowledgeEntry**

Add `import time` to the imports in `e2e_agent/types.py`, and add `EntryKind` to the enum import:

```python
import time

from e2e_agent.enums import EntryKind, ErrorKind, FailureKind
```

First, move the `SCHEMA_VERSION = 1` line so it appears **after** `RunnerConfig` and **before** `KnowledgeEntry`. This ensures `KnowledgeEntry` can reference it. The final order in types.py is: component types (Viewport, BudgetConfig, AuthRole, RunnerConfig), then `SCHEMA_VERSION = 1`, then `KnowledgeEntry`, then the subagent contracts (FlowSpec, DraftSpec, etc.).

Add the `KnowledgeEntry` dataclass immediately after the relocated `SCHEMA_VERSION`:

```python
@dataclass
class KnowledgeEntry:
    """A single entry in the KnowledgeStore (spec section 4.5)."""

    kind: EntryKind
    key: str
    sha: str
    payload: dict[str, Any]
    version_counter: int = 1
    schema_version: int = SCHEMA_VERSION
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    last_accessed_at: float = field(default_factory=time.time)
    size_bytes: int = 0
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_types.py -v`
Expected: all tests PASS (existing + 3 new)

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/types.py tests/test_types.py
git commit -m "feat: add KnowledgeEntry dataclass"
```

---

### Task 3: knowledge/ package scaffold + schemas.py + StoreBackend protocol

**Files:**
- Create: `e2e_agent/knowledge/__init__.py`
- Create: `e2e_agent/knowledge/schemas.py`
- Create: `e2e_agent/knowledge/store.py` (StoreBackend protocol only for now)
- Create: `tests/test_knowledge_schemas.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_knowledge_schemas.py`:

```python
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
    entry = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP, key="k", sha="s", payload={"a": 1}
    )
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_knowledge_schemas.py -v`
Expected: FAIL with `ModuleNotFoundError` (knowledge package doesn't exist yet)

- [ ] **Step 3: Create knowledge package and implement schemas + protocol**

Create `e2e_agent/knowledge/__init__.py`:

```python
"""KnowledgeStore: SHA-keyed, per-project cache with schema migration (spec section 4.5)."""
```

Create `e2e_agent/knowledge/schemas.py`:

```python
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
        f"no migration path from schema version {entry.schema_version} "
        f"to {CURRENT_SCHEMA_VERSION}"
    )
```

Create `e2e_agent/knowledge/store.py`:

```python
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

    def put(
        self, entry: KnowledgeEntry, expected_version: int | None = None
    ) -> KnowledgeEntry: ...

    def delete(self, kind: EntryKind, key: str) -> bool: ...

    def list_entries(self, kind: EntryKind | None = None) -> list[KnowledgeEntry]: ...

    def total_size_bytes(self) -> int: ...

    def evict_lru(self, target_bytes: int) -> int: ...

    def expire_before(self, kind: EntryKind, cutoff_timestamp: float) -> int: ...

    def close(self) -> None: ...
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_knowledge_schemas.py -v`
Expected: all 4 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/knowledge/ tests/test_knowledge_schemas.py
git commit -m "feat: add knowledge package with schema migration and StoreBackend protocol"
```

---

### Task 4: SqliteStore — init + basic get + put

**Files:**
- Create: `e2e_agent/knowledge/adapters/__init__.py`
- Create: `e2e_agent/knowledge/adapters/sqlite_store.py`
- Create: `tests/test_sqlite_store.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_sqlite_store.py`:

```python
"""Tests for the SqliteStore knowledge-store adapter."""

from pathlib import Path

import pytest

from e2e_agent.enums import EntryKind
from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore
from e2e_agent.types import KnowledgeEntry


@pytest.fixture
def store(tmp_path: Path):
    s = SqliteStore(tmp_path / "test.sqlite")
    yield s
    s.close()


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_sqlite_store.py -v`
Expected: FAIL with `ModuleNotFoundError` (adapters package doesn't exist yet)

- [ ] **Step 3: Implement SqliteStore**

Create `e2e_agent/knowledge/adapters/__init__.py`:

```python
"""Storage adapters for KnowledgeStore."""
```

Create `e2e_agent/knowledge/adapters/sqlite_store.py`:

```python
"""SQLite-backed storage adapter for KnowledgeStore (spec section 4.5)."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from e2e_agent.enums import EntryKind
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

    def put(
        self, entry: KnowledgeEntry, expected_version: int | None = None
    ) -> KnowledgeEntry:
        now = time.time()
        payload_json = json.dumps(entry.payload, separators=(",", ":"))
        size = len(payload_json.encode("utf-8"))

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
                entry.kind.value, entry.key, entry.sha, payload_json,
                entry.schema_version, now, now, now, size,
            ),
        )
        row = cursor.fetchone()
        self._conn.commit()
        return self._row_to_entry(row)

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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_sqlite_store.py -v`
Expected: all 6 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/knowledge/adapters/ tests/test_sqlite_store.py
git commit -m "feat: add SqliteStore with basic get/put CRUD"
```

---

### Task 5: SqliteStore — optimistic locking

**Files:**
- Modify: `e2e_agent/knowledge/adapters/sqlite_store.py`
- Modify: `tests/test_sqlite_store.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_sqlite_store.py`:

```python
from e2e_agent.exceptions import OptimisticLockError


def test_put_with_correct_expected_version(store: SqliteStore):
    entry = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP, key="k1", sha="s1", payload={"v": 1}
    )
    stored = store.put(entry)
    assert stored.version_counter == 1

    updated = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP, key="k1", sha="s2", payload={"v": 2}
    )
    result = store.put(updated, expected_version=1)
    assert result.version_counter == 2
    assert result.payload == {"v": 2}


def test_put_with_wrong_expected_version_raises(store: SqliteStore):
    entry = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP, key="k1", sha="s1", payload={"v": 1}
    )
    store.put(entry)

    updated = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP, key="k1", sha="s2", payload={"v": 2}
    )
    with pytest.raises(OptimisticLockError, match="version conflict"):
        store.put(updated, expected_version=999)


def test_put_with_expected_version_on_missing_entry_raises(store: SqliteStore):
    entry = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP, key="missing", sha="s1", payload={}
    )
    with pytest.raises(OptimisticLockError, match="not found"):
        store.put(entry, expected_version=1)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_sqlite_store.py -v -k "expected_version"`
Expected: FAIL (put ignores expected_version currently)

- [ ] **Step 3: Implement optimistic locking**

Replace the `put` method in `e2e_agent/knowledge/adapters/sqlite_store.py`:

```python
    def put(
        self, entry: KnowledgeEntry, expected_version: int | None = None
    ) -> KnowledgeEntry:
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
                    entry.sha, payload_json, entry.schema_version,
                    now, now, size, entry.kind.value, entry.key, expected_version,
                ),
            )
            row = cursor.fetchone()
            if row is None:
                self._conn.rollback()
                existing = self._conn.execute(
                    "SELECT version_counter FROM knowledge_entries "
                    "WHERE kind = ? AND key = ?",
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
                entry.kind.value, entry.key, entry.sha, payload_json,
                entry.schema_version, now, now, now, size,
            ),
        )
        row = cursor.fetchone()
        self._conn.commit()
        return self._row_to_entry(row)
```

Add the import at the top of `sqlite_store.py`:

```python
from e2e_agent.exceptions import OptimisticLockError
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_sqlite_store.py -v`
Expected: all 9 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/knowledge/adapters/sqlite_store.py tests/test_sqlite_store.py
git commit -m "feat: add optimistic locking to SqliteStore.put"
```

---

### Task 6: SqliteStore — delete + list_entries + total_size_bytes

**Files:**
- Modify: `e2e_agent/knowledge/adapters/sqlite_store.py`
- Modify: `tests/test_sqlite_store.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_sqlite_store.py`:

```python
def test_delete_existing_entry(store: SqliteStore):
    entry = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP, key="k1", sha="s1", payload={"a": 1}
    )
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
    store.put(KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k1", sha="s1", payload={"data": "a"}))
    store.put(KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="k2", sha="s2", payload={"data": "b"}))

    total = store.total_size_bytes()
    assert total > 0


def test_total_size_bytes_empty(store: SqliteStore):
    assert store.total_size_bytes() == 0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_sqlite_store.py -v -k "delete or list_entries or total_size"`
Expected: FAIL with `AttributeError` (methods don't exist yet)

- [ ] **Step 3: Implement delete, list_entries, total_size_bytes**

Add to the `SqliteStore` class in `e2e_agent/knowledge/adapters/sqlite_store.py`:

```python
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
                f"SELECT {_COLUMNS} FROM knowledge_entries "
                f"WHERE kind = ? ORDER BY key",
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_sqlite_store.py -v`
Expected: all 16 tests PASS (6 from Task 4 + 3 from Task 5 + 7 new)

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/knowledge/adapters/sqlite_store.py tests/test_sqlite_store.py
git commit -m "feat: add delete, list_entries, total_size_bytes to SqliteStore"
```

---

### Task 7: SqliteStore — LRU eviction

**Files:**
- Modify: `e2e_agent/knowledge/adapters/sqlite_store.py`
- Modify: `tests/test_sqlite_store.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_sqlite_store.py`:

```python
def test_evict_lru_removes_oldest_accessed(store: SqliteStore):
    import time

    store.put(KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="old", sha="s1", payload={"x": "a" * 100}))
    time.sleep(0.02)
    store.put(KnowledgeEntry(kind=EntryKind.SELECTOR_MAP, key="new", sha="s2", payload={"x": "b" * 100}))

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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_sqlite_store.py -v -k "evict_lru"`
Expected: FAIL with `AttributeError` (evict_lru doesn't exist yet)

- [ ] **Step 3: Implement evict_lru**

Add to the `SqliteStore` class in `e2e_agent/knowledge/adapters/sqlite_store.py`:

```python
    def evict_lru(self, target_bytes: int) -> int:
        current = self.total_size_bytes()
        if current <= target_bytes:
            return 0
        to_free = current - target_bytes
        rows = self._conn.execute(
            "SELECT kind, key, size_bytes FROM knowledge_entries "
            "ORDER BY last_accessed_at ASC"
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_sqlite_store.py -v`
Expected: all 19 tests PASS (16 prior + 3 new)

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/knowledge/adapters/sqlite_store.py tests/test_sqlite_store.py
git commit -m "feat: add LRU eviction to SqliteStore"
```

---

### Task 8: SqliteStore — TTL expiry

**Files:**
- Modify: `e2e_agent/knowledge/adapters/sqlite_store.py`
- Modify: `tests/test_sqlite_store.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_sqlite_store.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_sqlite_store.py -v -k "expire_before"`
Expected: FAIL with `AttributeError` (expire_before doesn't exist yet)

- [ ] **Step 3: Implement expire_before**

Add to the `SqliteStore` class in `e2e_agent/knowledge/adapters/sqlite_store.py`:

```python
    def expire_before(self, kind: EntryKind, cutoff_timestamp: float) -> int:
        cursor = self._conn.execute(
            "DELETE FROM knowledge_entries WHERE kind = ? AND last_accessed_at < ?",
            (kind.value, cutoff_timestamp),
        )
        self._conn.commit()
        return cursor.rowcount
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_sqlite_store.py -v`
Expected: all 22 tests PASS (19 prior + 3 new)

- [ ] **Step 5: Verify SqliteStore satisfies StoreBackend protocol, lint, and commit**

Add one more test to `tests/test_sqlite_store.py` (after the fixture):

```python
from e2e_agent.knowledge.store import StoreBackend


def test_sqlite_store_satisfies_protocol(store: SqliteStore):
    assert isinstance(store, StoreBackend)
```

Run and commit:

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/knowledge/adapters/sqlite_store.py tests/test_sqlite_store.py
git commit -m "feat: add TTL expiry to SqliteStore; verify protocol compliance"
```

---

### Task 9: KnowledgeStore wrapper with migration on read

**Files:**
- Modify: `e2e_agent/knowledge/store.py` (add KnowledgeStore class)
- Create: `tests/test_knowledge_store.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_knowledge_store.py`:

```python
"""Tests for the KnowledgeStore high-level wrapper."""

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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_knowledge_store.py -v`
Expected: FAIL with `ImportError` (KnowledgeStore class doesn't exist yet)

- [ ] **Step 3: Implement KnowledgeStore**

Add to `e2e_agent/knowledge/store.py` after the `StoreBackend` class:

```python
import time
from typing import Any

from e2e_agent.knowledge.schemas import migrate_entry
from e2e_agent.types import SCHEMA_VERSION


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

    def close(self) -> None:
        self._backend.close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_knowledge_store.py -v`
Expected: all 11 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/knowledge/store.py tests/test_knowledge_store.py
git commit -m "feat: add KnowledgeStore wrapper with migration, eviction, and TTL"
```

**Note on merging imports in `store.py`:** Task 3 created `store.py` with these imports:

```python
from __future__ import annotations
from typing import Protocol, runtime_checkable
from e2e_agent.enums import EntryKind
from e2e_agent.types import KnowledgeEntry
```

After adding the KnowledgeStore class, the complete import block should be:

```python
from __future__ import annotations

import time
from typing import Any, Protocol, runtime_checkable

from e2e_agent.enums import EntryKind
from e2e_agent.knowledge.schemas import migrate_entry
from e2e_agent.types import SCHEMA_VERSION, KnowledgeEntry
```

---

### Task 10: KnowledgeUpdated event

**Files:**
- Modify: `e2e_agent/events.py`
- Modify: `tests/test_events.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_events.py`:

```python
from e2e_agent.events import KnowledgeUpdated


def test_knowledge_updated_event():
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
        keys_changed=["/login#email", "/signup#name"],
    )
    assert evt.kind == "selector_map"
    assert evt.keys_changed == ["/login#email", "/signup#name"]


def test_knowledge_updated_defaults():
    evt = KnowledgeUpdated(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent=None,
        timestamp=0.0,
        level="info",
    )
    assert evt.kind == ""
    assert evt.keys_changed == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_events.py -v -k "knowledge_updated"`
Expected: FAIL with `ImportError` (KnowledgeUpdated doesn't exist yet)

- [ ] **Step 3: Implement KnowledgeUpdated**

Add to `e2e_agent/events.py` after `JobFailed`, before the logger:

```python
@dataclass
class KnowledgeUpdated(Event):
    kind: str = ""
    keys_changed: list[str] = field(default_factory=list)
```

Update the dataclass import at the top of `events.py` from:

```python
from dataclasses import dataclass
```

to:

```python
from dataclasses import dataclass, field
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_events.py -v`
Expected: all tests PASS (existing + 2 new)

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/events.py tests/test_events.py
git commit -m "feat: add KnowledgeUpdated event"
```

---

### Task 11: Export to JSON + package __init__.py exports

**Files:**
- Modify: `e2e_agent/knowledge/store.py` (add export method)
- Modify: `e2e_agent/knowledge/__init__.py` (add re-exports)
- Modify: `e2e_agent/knowledge/adapters/__init__.py` (add re-export)
- Modify: `tests/test_knowledge_store.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_knowledge_store.py`:

```python
import json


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_knowledge_store.py -v -k "export"`
Expected: FAIL with `AttributeError` (export method doesn't exist yet)

- [ ] **Step 3: Implement export and update package __init__.py files**

Add `import dataclasses` to the imports in `e2e_agent/knowledge/store.py` (after `import time`), then add the `export` method to the `KnowledgeStore` class:

```python
    def export(self) -> dict[str, Any]:
        entries = self.list_entries()
        return {
            "schema_version": SCHEMA_VERSION,
            "exported_at": time.time(),
            "entries": [dataclasses.asdict(e) for e in entries],
        }
```

Update `e2e_agent/knowledge/__init__.py`:

```python
"""KnowledgeStore: SHA-keyed, per-project cache with schema migration (spec section 4.5)."""

from e2e_agent.knowledge.schemas import CURRENT_SCHEMA_VERSION, migrate_entry
from e2e_agent.knowledge.store import KnowledgeStore, StoreBackend

__all__ = [
    "CURRENT_SCHEMA_VERSION",
    "KnowledgeStore",
    "StoreBackend",
    "migrate_entry",
]
```

Update `e2e_agent/knowledge/adapters/__init__.py`:

```python
"""Storage adapters for KnowledgeStore."""

from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore

__all__ = ["SqliteStore"]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_knowledge_store.py -v`
Expected: all 14 tests PASS (11 from Task 9 + 3 new)

- [ ] **Step 5: Verify package imports work, lint, and commit**

Quick import check:

```bash
python -c "from e2e_agent.knowledge import KnowledgeStore, StoreBackend, migrate_entry, CURRENT_SCHEMA_VERSION; from e2e_agent.knowledge.adapters import SqliteStore; print('imports OK')"
```

Then:

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/knowledge/ tests/test_knowledge_store.py
git commit -m "feat: add export method and finalize knowledge package exports"
```

---

### Task 12: conftest fixtures + integration test

**Files:**
- Modify: `tests/conftest.py`
- Create: `tests/test_knowledge_integration.py`

- [ ] **Step 1: Add fixtures to conftest.py**

Update the imports at the top of `tests/conftest.py` from:

```python
from pathlib import Path

import pytest

from e2e_agent.events import EventBus
from e2e_agent.policies import NetworkPolicy, PathPolicy, RedactionPolicy, Redactor
```

to:

```python
from collections.abc import Generator
from pathlib import Path

import pytest

from e2e_agent.events import EventBus
from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import NetworkPolicy, PathPolicy, RedactionPolicy, Redactor
```

Then add the following fixtures after the existing `bus` fixture:

```python
@pytest.fixture
def knowledge_db(tmp_path: Path) -> Path:
    return tmp_path / "knowledge.sqlite"


@pytest.fixture
def sqlite_store(knowledge_db: Path) -> Generator[SqliteStore, None, None]:
    store = SqliteStore(knowledge_db)
    yield store
    store.close()


@pytest.fixture
def knowledge_store(sqlite_store: SqliteStore) -> KnowledgeStore:
    return KnowledgeStore(backend=sqlite_store)
```

- [ ] **Step 2: Write the integration test**

Create `tests/test_knowledge_integration.py`:

```python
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
    store.put(EntryKind.SELECTOR_MAP, "/login#password", "sha2", {"locator": "getByLabel('Password')"})
    store.put(EntryKind.COVERAGE_MAP, "/login", "sha3", {"status": "green", "intent_hash": "abc"})
    store.put(EntryKind.CODE_SUMMARY, "src/app.tsx", "sha4", {"summary": "main entry"})
    store.put(EntryKind.FLAKY_NOTES, "/checkout", "sha5", {"note": "timing issue on CI"})

    # 2. Read and verify
    email_sel = store.get(EntryKind.SELECTOR_MAP, "/login#email")
    assert email_sel is not None
    assert email_sel.payload["locator"] == "getByRole('textbox')"
    assert email_sel.schema_version == CURRENT_SCHEMA_VERSION

    # 3. Update with optimistic lock
    first = store.put(EntryKind.SELECTOR_MAP, "/login#email", "sha1_v2", {"locator": "getByLabel('Email')"}, expected_version=1)
    assert first.version_counter == 2
    with pytest.raises(OptimisticLockError):
        store.put(EntryKind.SELECTOR_MAP, "/login#email", "sha1_v3", {"locator": "bad"}, expected_version=1)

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
        knowledge_store.put(
            EntryKind.SELECTOR_MAP, f"sel_{i}", f"sha_{i}", {"data": "x" * 100}
        )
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
```

- [ ] **Step 3: Run the integration tests**

Run: `pytest tests/test_knowledge_integration.py -v`
Expected: all 4 tests PASS

- [ ] **Step 4: Run the full suite**

```bash
ruff check . && ruff format --check .
pytest -q
```

Expected: all tests PASS (61 existing + new), lint clean

- [ ] **Step 5: Commit**

```bash
git add tests/conftest.py tests/test_knowledge_integration.py
git commit -m "test: add knowledge-store integration tests and shared fixtures"
```
