"""Tests for coverage loading from KnowledgeStore."""

from e2e_agent.enums import EntryKind
from e2e_agent.existing_tests.coverage import load_coverage
from e2e_agent.existing_tests.types import CoverageEntry


def test_load_coverage_from_store(knowledge_store):
    payload = {
        "routes": [
            {"route": "/login", "test_files": ["tests/login.spec.ts"], "assertions": 5},
            {
                "route": "/dashboard",
                "test_files": ["tests/dash.spec.ts", "tests/dash-nav.spec.ts"],
                "assertions": 12,
            },
        ]
    }
    knowledge_store.put(EntryKind.COVERAGE_MAP, "coverage_map", "abc123", payload)

    result = load_coverage(knowledge_store)
    assert len(result) == 2
    assert isinstance(result[0], CoverageEntry)
    login = next(r for r in result if r.route == "/login")
    assert login.test_files == ["tests/login.spec.ts"]
    assert login.assertions == 5


def test_load_coverage_no_store():
    result = load_coverage(None)
    assert result == []


def test_load_coverage_no_entry(knowledge_store):
    result = load_coverage(knowledge_store)
    assert result == []


def test_load_coverage_malformed_payload(knowledge_store):
    knowledge_store.put(EntryKind.COVERAGE_MAP, "coverage_map", "xyz", {"not_routes": "bad data"})

    result = load_coverage(knowledge_store)
    assert result == []
