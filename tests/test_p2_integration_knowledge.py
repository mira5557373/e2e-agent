"""P2 KB persistence, recipe store entries, and hit rate metric tests.

Verifies coverage map persists across P2 runs (with dimensions),
recipe entries survive pipeline runs, and KB hit rate >= 50% on
second run (P2 success metric from spec section 12).
"""

from __future__ import annotations

from e2e_agent.author.types import ValidationResult
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.enums import EntryKind
from e2e_agent.events import FlowStarted
from e2e_agent.recipes.resolver import resolve_login_recipe
from e2e_agent.types import BudgetConfig, JobSpec


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


def _make_session(project, bus, store, *, a11y=False, visual_regression=False, **kw):
    return CoordinatorSession(
        config=CoordinatorConfig(
            project_root=str(project),
            test_dir="tests",
            base_url="http://localhost:3000",
            budgets=BudgetConfig(flake_runs=1, iterations_per_flow=3),
            a11y=a11y,
            visual_regression=visual_regression,
            **kw,
        ),
        bus=bus,
        store=store,
        runner=_green_runner,
        validator=_ok_validator,
    )


class TestP2KBPersistence:
    """Coverage map and recipe entries persist correctly across P2 pipeline runs."""

    async def test_dimensions_run_writes_coverage_map(
        self, integration_bus, integration_store, integration_project
    ):
        session = _make_session(
            integration_project,
            integration_bus,
            integration_store,
            a11y=True,
            visual_regression=True,
        )
        await session.run_job(
            JobSpec(job_id="p2-kb-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        entry = integration_store.get(EntryKind.COVERAGE_MAP, "coverage")
        assert entry is not None
        green = entry.payload.get("green", {})
        assert len(green) >= 1, "No green entries in coverage map after dimensions run"

    async def test_recipe_store_entry_survives_pipeline_run(
        self, integration_bus, integration_store, integration_project
    ):
        integration_store.put(
            kind=EntryKind.LOGIN_RECIPES,
            key="next-auth",
            sha="test-sha",
            payload={
                "name": "next-auth",
                "concern": "auth",
                "prompt_context": "Custom project override for P2 integration.",
                "login_template": "// custom login template",
            },
        )

        session = _make_session(integration_project, integration_bus, integration_store)
        await session.run_job(
            JobSpec(job_id="p2-kb-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        recipe = resolve_login_recipe("next-auth", store=integration_store)
        assert recipe is not None
        assert recipe.prompt_context == "Custom project override for P2 integration."

    async def test_indexer_cache_persists_with_dimensions(
        self, integration_bus, integration_store, integration_project
    ):
        session = _make_session(
            integration_project,
            integration_bus,
            integration_store,
            a11y=True,
        )
        await session.run_job(
            JobSpec(job_id="p2-kb-003", mode="explore", prompt=None, scope=[], target_paths=[])
        )

        entry = integration_store.get(EntryKind.ROUTES_INDEX, "project_index")
        assert entry is not None


class TestP2KBHitRate:
    """KB hit rate >= 50% on second run of same project (P2 success metric)."""

    async def test_second_run_skips_covered_flows(
        self, integration_bus, integration_store, integration_project
    ):
        session1 = _make_session(
            integration_project,
            integration_bus,
            integration_store,
            a11y=True,
            visual_regression=True,
        )
        result1 = await session1.run_job(
            JobSpec(job_id="p2-hr-001a", mode="run", prompt=None, scope=[], target_paths=[])
        )

        assert result1.flows_completed >= 1

        captured: list = []
        integration_bus.subscribe(captured.append)

        session2 = _make_session(
            integration_project,
            integration_bus,
            integration_store,
            a11y=True,
            visual_regression=True,
        )
        result2 = await session2.run_job(
            JobSpec(job_id="p2-hr-001b", mode="run", prompt=None, scope=[], target_paths=[])
        )

        flow_started_2 = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(flow_started_2) == 0, "Second run should skip all covered flows"
        assert result2.status == "success"

    async def test_hit_rate_at_least_50_percent(
        self, integration_bus, integration_store, integration_project
    ):
        session1 = _make_session(integration_project, integration_bus, integration_store)
        result1 = await session1.run_job(
            JobSpec(job_id="p2-hr-002a", mode="run", prompt=None, scope=[], target_paths=[])
        )

        flows_first = result1.flows_discovered
        assert flows_first >= 1

        captured: list = []
        integration_bus.subscribe(captured.append)

        session2 = _make_session(
            integration_project,
            integration_bus,
            integration_store,
        )
        await session2.run_job(
            JobSpec(job_id="p2-hr-002b", mode="run", prompt=None, scope=[], target_paths=[])
        )

        dispatched_second = len([e for e in captured if isinstance(e, FlowStarted)])
        skipped = flows_first - dispatched_second
        hit_rate = skipped / flows_first if flows_first > 0 else 0
        assert hit_rate >= 0.5, f"KB hit rate {hit_rate:.0%} < 50%"

    async def test_force_rerun_bypasses_coverage(
        self, integration_bus, integration_store, integration_project
    ):
        session1 = _make_session(integration_project, integration_bus, integration_store)
        await session1.run_job(
            JobSpec(job_id="p2-hr-003a", mode="run", prompt=None, scope=[], target_paths=[])
        )

        captured: list = []
        integration_bus.subscribe(captured.append)

        session2 = _make_session(
            integration_project,
            integration_bus,
            integration_store,
        )
        await session2.run_job(
            JobSpec(
                job_id="p2-hr-003b",
                mode="run",
                prompt=None,
                scope=[],
                target_paths=[],
                force_rerun=True,
            )
        )

        dispatched = [e for e in captured if isinstance(e, FlowStarted)]
        assert len(dispatched) >= 1, "force_rerun should bypass coverage skip"
