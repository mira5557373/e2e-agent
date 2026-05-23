"""Knowledge observer: records successful (classification, fix) pairs (spec section 4.4).

When the Debugger applies a fix and the next iteration improves (different class OR
resolution), the pair is written to the KnowledgeStore: selector_map for selector classes,
flaky_notes for transient timing/timeout.
"""

from __future__ import annotations

import hashlib
import json
import time

from e2e_agent.debugger.types import FixProposal, RunResult
from e2e_agent.enums import EntryKind, FailureKind
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import ClassifiedFailure

_SELECTOR_KINDS = frozenset({FailureKind.SELECTOR_NOT_FOUND, FailureKind.SELECTOR_AMBIGUOUS})
_FLAKY_KINDS = frozenset({FailureKind.TIMING, FailureKind.TIMEOUT})
_RECORDABLE_KINDS = _SELECTOR_KINDS | _FLAKY_KINDS


def observe_fix(
    classification: ClassifiedFailure,
    fix: FixProposal,
    next_run: RunResult,
    next_classification: ClassifiedFailure | None,
    store: KnowledgeStore | None,
    spec_path: str,
) -> bool:
    """Record a fix if the next iteration shows improvement.

    Returns True if the fix was recorded.
    """
    if store is None:
        return False

    if classification.kind not in _RECORDABLE_KINDS:
        return False

    improved = next_run.status == "passed" or (
        next_classification is not None and next_classification.kind != classification.kind
    )
    if not improved:
        return False

    fix_record = {
        "kind": classification.kind.value,
        "fix_description": fix.description,
        "confidence": classification.confidence,
        "timestamp": time.time(),
    }

    if classification.kind in _SELECTOR_KINDS:
        _write_selector_map(store, spec_path, fix_record)
    elif classification.kind in _FLAKY_KINDS:
        _write_flaky_notes(store, spec_path, fix_record)

    return True


def _write_selector_map(store: KnowledgeStore, spec_path: str, fix_record: dict) -> None:
    existing = store.get(EntryKind.SELECTOR_MAP, spec_path)
    if existing is not None:
        payload = existing.payload
        payload.setdefault("learned_fixes", []).append(fix_record)
        store.put(
            EntryKind.SELECTOR_MAP,
            spec_path,
            _sha(payload),
            payload,
            expected_version=existing.version_counter,
        )
    else:
        payload = {"learned_fixes": [fix_record]}
        store.put(EntryKind.SELECTOR_MAP, spec_path, _sha(payload), payload)


def _write_flaky_notes(store: KnowledgeStore, spec_path: str, fix_record: dict) -> None:
    existing = store.get(EntryKind.FLAKY_NOTES, spec_path)
    if existing is not None:
        payload = existing.payload
        payload.setdefault("notes", []).append(fix_record)
        store.put(
            EntryKind.FLAKY_NOTES,
            spec_path,
            _sha(payload),
            payload,
            expected_version=existing.version_counter,
        )
    else:
        payload = {"notes": [fix_record]}
        store.put(EntryKind.FLAKY_NOTES, spec_path, _sha(payload), payload)


def _sha(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
