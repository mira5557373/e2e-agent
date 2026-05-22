"""Shared pytest fixtures."""

from collections.abc import Generator
from pathlib import Path

import pytest

from e2e_agent.events import EventBus
from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import NetworkPolicy, PathPolicy, RedactionPolicy, Redactor


@pytest.fixture
def tmp_project(tmp_path: Path) -> Path:
    """A throwaway project root with tests/ and .e2e-agent/ subdirs."""
    (tmp_path / "tests").mkdir()
    (tmp_path / ".e2e-agent").mkdir()
    (tmp_path / "package.json").write_text('{"name": "fixture"}')
    return tmp_path


@pytest.fixture
def path_policy(tmp_project: Path) -> PathPolicy:
    return PathPolicy(
        project_root=tmp_project,
        test_dirs=[tmp_project / "tests"],
        patchable_paths=[tmp_project / "tests", tmp_project / ".e2e-agent"],
        readable_paths=[tmp_project],
    )


@pytest.fixture
def network_policy() -> NetworkPolicy:
    return NetworkPolicy(
        base_url="http://localhost:3000",
        allow_domains=["localhost"],
        deny_domains=[],
    )


@pytest.fixture
def redactor() -> Redactor:
    return Redactor(RedactionPolicy())


@pytest.fixture
def bus(redactor: Redactor) -> EventBus:
    return EventBus(job_id="job_test", redactor=redactor)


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
