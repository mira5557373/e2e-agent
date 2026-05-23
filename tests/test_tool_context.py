"""Tests for ToolContext."""

from pathlib import Path

import pytest

from e2e_agent.events import EventBus
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import NetworkPolicy, PathPolicy, RedactionPolicy, Redactor
from e2e_agent.tools.context import ToolContext


@pytest.fixture
def tool_context(tmp_path: Path):
    pp = PathPolicy(
        project_root=tmp_path,
        test_dirs=[],
        patchable_paths=[],
        readable_paths=[tmp_path],
    )
    np = NetworkPolicy(base_url="http://localhost:3000", allow_domains=[], deny_domains=[])
    bus = EventBus(job_id="j1")
    return ToolContext(project_root=tmp_path, path_policy=pp, network_policy=np, bus=bus)


def test_tool_context_construction(tmp_path: Path):
    pp = PathPolicy(
        project_root=tmp_path,
        test_dirs=[tmp_path / "tests"],
        patchable_paths=[tmp_path / "tests"],
        readable_paths=[tmp_path],
    )
    np = NetworkPolicy(
        base_url="http://localhost:3000", allow_domains=["localhost"], deny_domains=[]
    )
    bus = EventBus(job_id="j1", redactor=Redactor(RedactionPolicy()))
    ctx = ToolContext(
        project_root=tmp_path,
        path_policy=pp,
        network_policy=np,
        bus=bus,
        correlation_id="corr-001",
    )
    assert ctx.project_root == tmp_path
    assert ctx.path_policy is pp
    assert ctx.network_policy is np
    assert ctx.bus is bus
    assert ctx.store is None
    assert ctx.config is None
    assert ctx.correlation_id == "corr-001"


def test_tool_context_with_store(tmp_path: Path, knowledge_store: KnowledgeStore):
    pp = PathPolicy(
        project_root=tmp_path,
        test_dirs=[tmp_path / "tests"],
        patchable_paths=[tmp_path / "tests"],
        readable_paths=[tmp_path],
    )
    np = NetworkPolicy(
        base_url="http://localhost:3000", allow_domains=["localhost"], deny_domains=[]
    )
    bus = EventBus(job_id="j1")
    ctx = ToolContext(
        project_root=tmp_path,
        path_policy=pp,
        network_policy=np,
        bus=bus,
        store=knowledge_store,
        correlation_id="corr-002",
    )
    assert ctx.store is knowledge_store


def test_tool_context_defaults(tmp_path: Path):
    pp = PathPolicy(
        project_root=tmp_path,
        test_dirs=[],
        patchable_paths=[],
        readable_paths=[tmp_path],
    )
    np = NetworkPolicy(base_url="http://localhost:3000", allow_domains=[], deny_domains=[])
    bus = EventBus(job_id="j1")
    ctx = ToolContext(project_root=tmp_path, path_policy=pp, network_policy=np, bus=bus)
    assert ctx.store is None
    assert ctx.config is None
    assert ctx.correlation_id == ""


def test_choice_manager_defaults_to_none(tool_context):
    assert tool_context.choice_manager is None


def test_choice_manager_can_be_set():
    from pathlib import Path

    from e2e_agent.events import EventBus
    from e2e_agent.policies import NetworkPolicy, PathPolicy
    from e2e_agent.tools.context import ToolContext

    ctx = ToolContext(
        project_root=Path("/tmp"),
        path_policy=PathPolicy(
            project_root=Path("/tmp"),
            test_dirs=[],
            patchable_paths=[],
            readable_paths=[Path("/tmp")],
        ),
        network_policy=NetworkPolicy(
            base_url="http://localhost:3000", allow_domains=[], deny_domains=[]
        ),
        bus=EventBus(job_id="test"),
        choice_manager="fake-manager",
    )
    assert ctx.choice_manager == "fake-manager"
