# tests/test_integration_knowledge.py
"""Integration tests for KnowledgeStore shared state across components."""

import pytest

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import EntryKind
from e2e_agent.events import FlowStarted
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


def _make_session(project, bus, store, runner=_green_runner, **kwargs):
    return CoordinatorSession(
        config=CoordinatorConfig(
            project_root=str(project),
            test_dir="tests",
            base_url="http://localhost:3000",
            budgets=BudgetConfig(flake_runs=1, iterations_per_flow=3),
            **kwargs,
        ),
        bus=bus,
        store=store,
        runner=runner,
        validator=_ok_validator,
    )


class TestCoverageMapPersistence:
    """Green flows update the coverage map; subsequent runs skip them."""

    @pytest.mark.asyncio
    async def test_green_flows_write_coverage_map(
        self, integration_bus, integration_store, integration_project
    ):
        session = _make_session(integration_project, integration_bus, integration_store)
        await session.run_job(
            JobSpec(job_id="int-kb-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        entry = integration_store.get(EntryKind.COVERAGE_MAP, "coverage")
        assert entry is not None
        green = entry.payload.get("green", {})
        assert len(green) >= 1

    @pytest.mark.asyncio
    async def test_second_run_skips_covered_flows(
        self, integration_bus, integration_store, integration_project
    ):
        session1 = _make_session(integration_project, integration_bus, integration_store)
        await session1.run_job(
            JobSpec(job_id="int-kb-002a", mode="run", prompt=None, scope=[], target_paths=[])
        )

        captured = []
        integration_bus.subscribe(captured.append)

        session2 = _make_session(
            integration_project,
            integration_bus,
            integration_store,
            force_overwrite=True,
        )
        result2 = await session2.run_job(
            JobSpec(job_id="int-kb-002b", mode="run", prompt=None, scope=[], target_paths=[])
        )

        flow_started_2 = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(flow_started_2) == 0, "Second run should skip all previously green flows"
        assert result2.status == "success"

    @pytest.mark.asyncio
    async def test_force_rerun_ignores_coverage(
        self, integration_bus, integration_store, integration_project
    ):
        session1 = _make_session(integration_project, integration_bus, integration_store)
        await session1.run_job(
            JobSpec(job_id="int-kb-003a", mode="run", prompt=None, scope=[], target_paths=[])
        )

        captured = []
        integration_bus.subscribe(captured.append)

        session2 = _make_session(
            integration_project,
            integration_bus,
            integration_store,
            force_overwrite=True,
        )
        await session2.run_job(
            JobSpec(
                job_id="int-kb-003b",
                mode="run",
                prompt=None,
                scope=[],
                target_paths=[],
                force_rerun=True,
            )
        )

        flow_started_2 = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(flow_started_2) >= 1, "force_rerun should re-process covered flows"


class TestIndexerCaching:
    """Indexer caches ProjectIndex in KnowledgeStore; second run loads from cache."""

    @pytest.mark.asyncio
    async def test_indexer_writes_routes_index(
        self, integration_bus, integration_store, integration_project
    ):
        session = _make_session(integration_project, integration_bus, integration_store)
        await session.run_job(
            JobSpec(job_id="int-idx-001", mode="explore", prompt=None, scope=[], target_paths=[])
        )

        entry = integration_store.get(EntryKind.ROUTES_INDEX, "project_index")
        assert entry is not None
        assert "file_hashes" in entry.payload or "framework" in entry.payload
