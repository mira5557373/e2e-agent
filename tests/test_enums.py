from e2e_agent.enums import EntryKind, ErrorKind, FailureKind, SelectorStrategy
from e2e_agent.exceptions import (
    E2eAgentError,
    IndexerError,
    KnowledgeStoreError,
    OptimisticLockError,
)


def test_failure_kind_has_sixteen_members():
    # Per spec §4.4 — exactly 16 classes
    assert len(list(FailureKind)) == 16


def test_failure_kind_contains_expected_values():
    expected = {
        "selector_not_found",
        "selector_ambiguous",
        "selector_obsolete",
        "route_not_found",
        "network_failure",
        "network_timeout",
        "auth_invalid",
        "permission_denied",
        "timing",
        "timeout",
        "assertion_mismatch",
        "compile_error",
        "browser_crash",
        "infinite_loop",
        "app_error",
        "unknown",
    }
    assert {k.value for k in FailureKind} == expected


def test_failure_kind_values_are_strings():
    # str-Enum so values serialize cleanly into JSON
    assert isinstance(FailureKind.UNKNOWN.value, str)
    assert FailureKind.UNKNOWN == "unknown"


def test_error_kind_members():
    expected = {"TIMEOUT", "NOT_FOUND", "FORBIDDEN", "TRANSIENT", "INVALID", "UNKNOWN"}
    assert {k.name for k in ErrorKind} == expected


def test_selector_strategy_default_member_exists():
    # Default per spec
    assert SelectorStrategy.ROLE_TEXT_THEN_TESTID.value == "role_text_then_testid"


def test_entry_kind_has_six_members():
    assert len(EntryKind) == 6


def test_entry_kind_values():
    expected = {
        "routes_index",
        "selector_map",
        "login_recipes",
        "coverage_map",
        "flaky_notes",
        "code_summary",
    }
    assert {e.value for e in EntryKind} == expected


def test_entry_kind_is_str():
    assert isinstance(EntryKind.SELECTOR_MAP, str)
    assert EntryKind.SELECTOR_MAP == "selector_map"


def test_knowledge_store_error_hierarchy():
    assert issubclass(KnowledgeStoreError, E2eAgentError)
    assert issubclass(OptimisticLockError, KnowledgeStoreError)


def test_indexer_error_hierarchy():
    assert issubclass(IndexerError, E2eAgentError)
    err = IndexerError("indexer_unrecoverable: test")
    assert "indexer_unrecoverable" in str(err)
