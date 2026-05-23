"""Load coverage data from the KnowledgeStore coverage_map."""

from __future__ import annotations

from e2e_agent.enums import EntryKind
from e2e_agent.existing_tests.types import CoverageEntry
from e2e_agent.knowledge.store import KnowledgeStore


def load_coverage(store: KnowledgeStore | None) -> list[CoverageEntry]:
    """Load coverage entries from the KnowledgeStore.

    Returns an empty list if the store is None, no coverage_map entry exists,
    or the store raises an exception.
    """
    if store is None:
        return []

    try:
        entry = store.get(EntryKind.COVERAGE_MAP, "coverage_map")
    except Exception:
        return []
    if entry is None:
        return []

    routes = entry.payload.get("routes", [])
    if not isinstance(routes, list):
        return []

    results: list[CoverageEntry] = []
    for item in routes:
        if not isinstance(item, dict) or "route" not in item:
            continue
        results.append(
            CoverageEntry(
                route=item["route"],
                test_files=item.get("test_files", []),
                assertions=item.get("assertions", 0),
            )
        )
    return results
