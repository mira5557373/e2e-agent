"""Coverage skip/update logic against KnowledgeStore (spec section 4.2, 4.5)."""

from __future__ import annotations

import hashlib

from e2e_agent.enums import EntryKind
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import FlowSpec


def flow_key(flow: FlowSpec) -> str:
    """Deterministic 16-char hex key from start_url + title."""
    raw = f"{flow.start_url}|{flow.title}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def coverage_skip(
    flow: FlowSpec,
    store: KnowledgeStore | None,
    force_rerun: bool = False,
) -> bool:
    """Return True if *flow* already has a green entry in the coverage map."""
    if force_rerun:
        return False
    if store is None:
        return False
    entry = store.get(EntryKind.COVERAGE_MAP, "coverage")
    if entry is None:
        return False
    green = entry.payload.get("green", {})
    return flow_key(flow) in green


def update_coverage(
    flow: FlowSpec,
    store: KnowledgeStore | None,
    status: str,
) -> None:
    """Record a green flow in the coverage map; non-green statuses are no-ops."""
    if store is None:
        return
    if status != "green":
        return
    key = flow_key(flow)
    entry = store.get(EntryKind.COVERAGE_MAP, "coverage")
    if entry is None:
        green = {key: flow.id}
        store.put(
            EntryKind.COVERAGE_MAP,
            "coverage",
            sha=key,
            payload={"green": green, "hashes": list(green.keys())},
        )
    else:
        green = dict(entry.payload.get("green", {}))
        green[key] = flow.id
        store.put(
            EntryKind.COVERAGE_MAP,
            "coverage",
            sha=key,
            payload={"green": green, "hashes": list(green.keys())},
            expected_version=entry.version_counter,
        )
