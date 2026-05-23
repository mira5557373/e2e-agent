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


async def dispatch_kb(*, project_root: Path, args: Any) -> int:
    """Dispatch to the appropriate kb sub-subcommand."""
    match args.kb_command:
        case "list":
            return await cmd_kb_list(project_root=project_root, kind=args.kind, as_json=args.json)
        case _:
            print(f"Unknown kb command: {args.kb_command}", file=sys.stderr)
            return CONFIG_ERROR
