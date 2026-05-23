"""kb subcommand: KnowledgeStore curation CLI (spec section 4.5)."""

from __future__ import annotations

import dataclasses
import json
import sys
import time as _time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from e2e_agent.cli.exit_codes import CONFIG_ERROR, SUCCESS
from e2e_agent.enums import EntryKind
from e2e_agent.exceptions import KnowledgeStoreError
from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore
from e2e_agent.knowledge.store import KnowledgeStore


def open_store(project_root: Path) -> tuple[KnowledgeStore, Callable[[], None]]:
    """Open the project KnowledgeStore. Returns (store, close_fn)."""
    db_path = project_root / ".e2e-agent" / "knowledge.sqlite"
    if not db_path.parent.exists():
        print(f"No .e2e-agent/ directory found at {project_root}", file=sys.stderr)
        raise SystemExit(CONFIG_ERROR)
    backend = SqliteStore(db_path)
    store = KnowledgeStore(backend=backend)
    return store, store.close


def _validate_kind(kind_str: str) -> EntryKind | None:
    """Validate a kind string, returning the EntryKind or None if invalid."""
    try:
        return EntryKind(kind_str)
    except ValueError:
        return None


def _format_size(size_bytes: int) -> str:
    """Format bytes as human-readable size."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.1f} MB"


def _format_age(timestamp: float) -> str:
    """Format a timestamp as relative age."""
    delta = _time.time() - timestamp
    if delta < 60:
        return "just now"
    if delta < 3600:
        return f"{int(delta / 60)}m ago"
    if delta < 86400:
        return f"{int(delta / 3600)}h ago"
    return f"{int(delta / 86400)}d ago"


def format_entry_row(kind: str, key: str, sha: str, size_bytes: int, updated_at: float) -> str:
    """Format a single entry as a human-readable row."""
    sha_short = sha[:8]
    size = _format_size(size_bytes)
    age = _format_age(updated_at)
    return f"  {kind:<16} {key:<30} {sha_short:<10} {size:>8}  {age}"


async def cmd_kb_list(*, project_root: Path, kind: str | None, as_json: bool) -> int:
    """List knowledge entries, optionally filtered by kind."""
    if kind is not None:
        entry_kind = _validate_kind(kind)
        if entry_kind is None:
            valid = ", ".join(k.value for k in EntryKind)
            print(f"Invalid kind: {kind!r}. Valid kinds: {valid}", file=sys.stderr)
            return CONFIG_ERROR
    else:
        entry_kind = None

    store, close = open_store(project_root)
    try:
        entries = store.list_entries(kind=entry_kind)
        if as_json:
            print(json.dumps([dataclasses.asdict(e) for e in entries], default=str))
            return SUCCESS

        if not entries:
            print("No entries found.")
            return SUCCESS

        print(f"  {'KIND':<16} {'KEY':<30} {'SHA':<10} {'SIZE':>8}  UPDATED")
        print(f"  {'-' * 16} {'-' * 30} {'-' * 10} {'-' * 8}  {'-' * 10}")
        for e in entries:
            print(
                format_entry_row(
                    kind=e.kind.value if isinstance(e.kind, EntryKind) else str(e.kind),
                    key=e.key,
                    sha=e.sha,
                    size_bytes=e.size_bytes,
                    updated_at=e.updated_at,
                )
            )
        print(f"\n  {len(entries)} entries total")
        return SUCCESS
    finally:
        close()


async def cmd_kb_stats(*, project_root: Path, as_json: bool) -> int:
    """Show store statistics: entry counts per kind, total size."""
    store, close = open_store(project_root)
    try:
        entries = store.list_entries()
        total_size = sum(e.size_bytes for e in entries)
        by_kind: dict[str, int] = {}
        oldest = None
        newest = None
        for e in entries:
            k = e.kind.value if isinstance(e.kind, EntryKind) else str(e.kind)
            by_kind[k] = by_kind.get(k, 0) + 1
            if oldest is None or e.created_at < oldest:
                oldest = e.created_at
            if newest is None or e.updated_at > newest:
                newest = e.updated_at

        if as_json:
            print(
                json.dumps(
                    {
                        "total_entries": len(entries),
                        "entries_by_kind": by_kind,
                        "total_size_bytes": total_size,
                        "oldest_created_at": oldest,
                        "newest_updated_at": newest,
                    },
                    default=str,
                )
            )
            return SUCCESS

        print(f"  Total entries: {len(entries)}")
        print(f"  Total size:    {_format_size(total_size)}")
        if by_kind:
            print(f"\n  {'KIND':<20} COUNT")
            print(f"  {'-' * 20} {'-' * 5}")
            for k, v in sorted(by_kind.items()):
                print(f"  {k:<20} {v}")
        if oldest is not None:
            print(f"\n  Oldest entry: {_format_age(oldest)}")
            print(f"  Newest entry: {_format_age(newest)}")
        return SUCCESS
    finally:
        close()


async def cmd_kb_export(*, project_root: Path, output: str | None) -> int:
    """Export store as JSON to stdout or a file."""
    store, close = open_store(project_root)
    try:
        data = store.export()
        text = json.dumps(data, indent=2, default=str)
        if output is not None:
            Path(output).write_text(text, encoding="utf-8")
            print(f"Exported {len(data['entries'])} entries to {output}", file=sys.stderr)
        else:
            print(text)
        return SUCCESS
    finally:
        close()


async def cmd_kb_import(*, project_root: Path, file: str) -> int:
    """Import entries from a JSON export file."""
    file_path = Path(file)
    if not file_path.exists():
        print(f"File not found: {file}", file=sys.stderr)
        return CONFIG_ERROR
    try:
        raw = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"Could not read {file}: {exc}", file=sys.stderr)
        return CONFIG_ERROR
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"Invalid JSON in {file}: {exc}", file=sys.stderr)
        return CONFIG_ERROR

    store, close = open_store(project_root)
    try:
        count = store.import_entries(data)
        print(f"Imported {count} entries.")
        return SUCCESS
    except KnowledgeStoreError as exc:
        print(f"Import failed: {exc}", file=sys.stderr)
        return CONFIG_ERROR
    finally:
        close()


_DEFAULT_FLAKY_TTL_DAYS = 90
_DEFAULT_MAX_BYTES = 100 * 1024 * 1024


def _count_expired_candidates(store: KnowledgeStore, flaky_ttl_days: int) -> int:
    """Count flaky_notes entries that would be expired by TTL."""
    cutoff = _time.time() - flaky_ttl_days * 86400
    entries = store.list_entries(kind=EntryKind.FLAKY_NOTES)
    return sum(1 for e in entries if e.last_accessed_at < cutoff)


async def cmd_kb_prune(*, project_root: Path, dry_run: bool) -> int:
    """Evict LRU entries beyond budget and expire stale flaky notes."""
    store, close = open_store(project_root)
    try:
        if dry_run:
            expired_candidates = _count_expired_candidates(store, _DEFAULT_FLAKY_TTL_DAYS)
            total_size = sum(e.size_bytes for e in store.list_entries())
            over_budget = max(0, total_size - _DEFAULT_MAX_BYTES)
            print("Dry run — no changes made.")
            print(f"  Stale flaky_notes that would be expired: {expired_candidates}")
            if over_budget > 0:
                print(f"  Over budget by {_format_size(over_budget)} — LRU eviction would run")
            else:
                print(
                    f"  Size {_format_size(total_size)} within budget"
                    f" ({_format_size(_DEFAULT_MAX_BYTES)})"
                    " — no LRU eviction needed"
                )
            return SUCCESS

        evicted = store.evict_lru()
        expired = store.expire_stale()
        print(f"Evicted: {evicted}  Expired: {expired}")
        return SUCCESS
    finally:
        close()


async def cmd_kb_delete(*, project_root: Path, kind: str, key: str) -> int:
    """Delete a specific entry by kind and key."""
    entry_kind = _validate_kind(kind)
    if entry_kind is None:
        valid = ", ".join(k.value for k in EntryKind)
        print(f"Invalid kind: {kind!r}. Valid kinds: {valid}", file=sys.stderr)
        return CONFIG_ERROR

    store, close = open_store(project_root)
    try:
        deleted = store.delete(entry_kind, key)
        if deleted:
            print(f"Deleted {kind}/{key}.")
        else:
            print(f"No entry found for {kind}/{key}.")
        return SUCCESS
    finally:
        close()


async def dispatch_kb(*, project_root: Path, args: Any) -> int:
    """Dispatch to the appropriate kb sub-subcommand."""
    match args.kb_command:
        case "list":
            return await cmd_kb_list(project_root=project_root, kind=args.kind, as_json=args.json)
        case "stats":
            return await cmd_kb_stats(project_root=project_root, as_json=args.json)
        case "export":
            return await cmd_kb_export(project_root=project_root, output=args.output)
        case "import":
            return await cmd_kb_import(project_root=project_root, file=args.file)
        case "prune":
            return await cmd_kb_prune(project_root=project_root, dry_run=args.dry_run)
        case "delete":
            return await cmd_kb_delete(project_root=project_root, kind=args.kind, key=args.key)
        case _:
            print(f"Unknown kb command: {args.kb_command}", file=sys.stderr)
            return CONFIG_ERROR
