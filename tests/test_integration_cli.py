"""Integration tests for CLI cmd_run with real config files."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from e2e_agent.author.types import ValidationResult
from e2e_agent.cli.exit_codes import BUDGET_EXHAUSTED, INTERNAL_ERROR, PARTIAL, SUCCESS
from e2e_agent.cli.output import (
    format_event_human,
    format_event_json,
    format_job_summary,
    is_surface_event,
)
from e2e_agent.cli.run_cmd import (
    acquire_lock,
    build_coordinator_config,
    build_job_spec,
    format_dry_run_index,
    load_project_config,
    map_exit_code,
    release_lock,
)
from e2e_agent.config import default_config_dict
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig, JobResult
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import Event
from e2e_agent.exceptions import ConfigError
from e2e_agent.indexer.types import (
    EndpointInfo,
    FrameworkFingerprint,
    ProjectIndex,
    RouteInfo,
)
from e2e_agent.types import BudgetConfig, BudgetUsage, JobSpec


def _write_config(project_root: Path, overrides: dict | None = None) -> None:
    cfg = default_config_dict()
    cfg["project_root"] = str(project_root)
    if overrides:
        cfg.update(overrides)
    config_path = project_root / ".e2e-agent" / "config.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(yaml.dump(cfg, default_flow_style=False), encoding="utf-8")


class TestLoadProjectConfig:
    """load_project_config reads real YAML config."""

    def test_loads_valid_config(self, integration_project):
        _write_config(integration_project)
        cfg = load_project_config(integration_project)
        assert cfg.base_url is not None
        assert cfg.test_dir is not None

    def test_raises_on_missing_config(self, tmp_path):
        (tmp_path / ".e2e-agent").mkdir()
        with pytest.raises(ConfigError):
            load_project_config(tmp_path)


class TestBuildCoordinatorConfig:
    """build_coordinator_config maps all ProjectConfig fields correctly."""

    def test_preserves_base_url(self, integration_project):
        _write_config(integration_project, {"base_url": "http://localhost:4000"})
        cfg = load_project_config(integration_project)
        coord = build_coordinator_config(cfg, integration_project)
        assert coord.base_url == "http://localhost:4000"

    def test_preserves_test_dir(self, integration_project):
        _write_config(integration_project)
        cfg = load_project_config(integration_project)
        coord = build_coordinator_config(cfg, integration_project)
        assert coord.test_dir == cfg.test_dir

    def test_concurrency_maps_from_budgets(self, integration_project):
        _write_config(integration_project)
        cfg = load_project_config(integration_project)
        coord = build_coordinator_config(cfg, integration_project)
        assert coord.concurrency == cfg.budgets.concurrency

    def test_viewports_transferred(self, integration_project):
        _write_config(integration_project)
        cfg = load_project_config(integration_project)
        coord = build_coordinator_config(cfg, integration_project)
        assert len(coord.viewports) == len(cfg.viewports)
        for cv, pv in zip(coord.viewports, cfg.viewports, strict=True):
            assert cv.width == pv.width
            assert cv.height == pv.height

    def test_budgets_transferred(self, integration_project):
        _write_config(integration_project)
        cfg = load_project_config(integration_project)
        coord = build_coordinator_config(cfg, integration_project)
        assert coord.budgets.tokens_per_job == cfg.budgets.tokens_per_job
        assert coord.budgets.flake_runs == cfg.budgets.flake_runs


class TestBuildJobSpec:
    """build_job_spec creates a JobSpec with a unique ULID job_id."""

    def test_unique_job_ids(self):
        j1 = build_job_spec(prompt=None, scope=[], mode="run")
        j2 = build_job_spec(prompt=None, scope=[], mode="run")
        assert j1.job_id != j2.job_id
        assert len(j1.job_id) == 26

    def test_prompt_passthrough(self):
        j = build_job_spec(prompt="test login flow", scope=["/login"], mode="run")
        assert j.prompt == "test login flow"
        assert j.scope == ["/login"]
        assert j.mode == "run"


class TestMapExitCode:
    """map_exit_code returns correct CLI exit codes."""

    def _budget(self) -> BudgetUsage:
        return BudgetUsage(tokens={}, usd={}, wall_seconds=0.0, iterations=0)

    def test_success(self):
        r = JobResult(
            job_id="x",
            status="success",
            results=[],
            budget=self._budget(),
            flows_discovered=1,
            flows_completed=1,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=100,
        )
        assert map_exit_code(r) == SUCCESS

    def test_partial(self):
        r = JobResult(
            job_id="x",
            status="partial",
            results=[],
            budget=self._budget(),
            flows_discovered=2,
            flows_completed=1,
            flows_abandoned=1,
            flows_cancelled=0,
            duration_ms=100,
        )
        assert map_exit_code(r) == PARTIAL

    def test_failed_with_cancelled_is_budget_exhausted(self):
        r = JobResult(
            job_id="x",
            status="failed",
            results=[],
            budget=self._budget(),
            flows_discovered=2,
            flows_completed=0,
            flows_abandoned=0,
            flows_cancelled=2,
            duration_ms=100,
        )
        assert map_exit_code(r) == BUDGET_EXHAUSTED

    def test_failed_without_cancelled_is_internal_error(self):
        r = JobResult(
            job_id="x",
            status="failed",
            results=[],
            budget=self._budget(),
            flows_discovered=1,
            flows_completed=0,
            flows_abandoned=1,
            flows_cancelled=0,
            duration_ms=100,
        )
        assert map_exit_code(r) == INTERNAL_ERROR


class TestProjectLock:
    """acquire_lock / release_lock prevent concurrent runs."""

    def test_acquire_and_release(self, integration_project):
        assert acquire_lock(integration_project, "j1")
        assert not acquire_lock(integration_project, "j2")
        release_lock(integration_project)
        assert acquire_lock(integration_project, "j3")
        release_lock(integration_project)

    def test_stale_lock_overridden(self, integration_project):
        lock_path = integration_project / ".e2e-agent" / "lock"
        lock_path.write_text(json.dumps({"job_id": "old", "pid": 999999999}), encoding="utf-8")
        assert acquire_lock(integration_project, "new")
        release_lock(integration_project)


class TestFormatDryRunIndex:
    """format_dry_run_index renders a ProjectIndex for human output."""

    def test_formats_routes_and_endpoints(self):
        index = ProjectIndex(
            framework=FrameworkFingerprint(name="nextjs", version="14.0.0", router="app"),
            routes=[RouteInfo(path="/", file_path="app/page.tsx")],
            endpoints=[
                EndpointInfo(
                    path="/api/users",
                    file_path="app/api/users/route.ts",
                    methods=["GET", "POST"],
                )
            ],
        )
        text = format_dry_run_index(index)
        assert "nextjs" in text
        assert "/" in text
        assert "/api/users" in text
        assert "GET" in text

    def test_includes_framework_version_and_router(self):
        index = ProjectIndex(
            framework=FrameworkFingerprint(name="nextjs", version="14.0.0", router="app"),
        )
        text = format_dry_run_index(index)
        assert "14.0.0" in text
        assert "app" in text


async def _green_runner(path: str, content: str) -> RunResult:
    return RunResult(exit_code=0, stdout="1 passed", stderr="", duration_ms=500, status="passed")


async def _ok_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


class TestCLIOutputOverRealEvents:
    """CLI output functions produce valid output for events from a real pipeline."""

    @pytest.mark.asyncio
    async def test_all_surface_events_format_human(
        self, integration_bus, integration_store, integration_project
    ):
        captured: list[Event] = []
        integration_bus.subscribe(captured.append)

        _write_config(integration_project)
        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(flake_runs=1, iterations_per_flow=3),
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="int-out-001", mode="run", prompt=None, scope=[], target_paths=[])
        )

        for event in captured:
            if is_surface_event(event):
                human = format_event_human(event)
                assert isinstance(human, str)
                assert len(human) > 0

    @pytest.mark.asyncio
    async def test_all_surface_events_format_json(
        self, integration_bus, integration_store, integration_project
    ):
        captured: list[Event] = []
        integration_bus.subscribe(captured.append)

        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(flake_runs=1, iterations_per_flow=3),
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        await session.run_job(
            JobSpec(job_id="int-out-002", mode="run", prompt=None, scope=[], target_paths=[])
        )

        for event in captured:
            if is_surface_event(event):
                json_line = format_event_json(event)
                parsed = json.loads(json_line)
                assert "type" in parsed
                assert parsed["type"] == type(event).__name__

    @pytest.mark.asyncio
    async def test_job_summary_renders(
        self, integration_bus, integration_store, integration_project
    ):
        session = CoordinatorSession(
            config=CoordinatorConfig(
                project_root=str(integration_project),
                test_dir="tests",
                base_url="http://localhost:3000",
                budgets=BudgetConfig(flake_runs=1, iterations_per_flow=3),
            ),
            bus=integration_bus,
            store=integration_store,
            runner=_green_runner,
            validator=_ok_validator,
        )
        result = await session.run_job(
            JobSpec(job_id="int-out-003", mode="run", prompt=None, scope=[], target_paths=[])
        )

        summary = format_job_summary(result)
        assert "Status:" in summary
        assert "success" in summary
        assert "Flows:" in summary
        assert "Duration:" in summary
