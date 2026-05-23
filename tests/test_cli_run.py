"""Tests for the run CLI command."""

from __future__ import annotations

import json as _json
import os as _os
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import yaml

from e2e_agent.cli.exit_codes import (
    BUDGET_EXHAUSTED,
    CONFIG_ERROR,
    INTERNAL_ERROR,
    PARTIAL,
    SUCCESS,
)
from e2e_agent.cli.run_cmd import (
    acquire_lock,
    build_coordinator_config,
    build_job_spec,
    cmd_run,
    format_dry_run_index,
    load_project_config,
    map_exit_code,
    release_lock,
)
from e2e_agent.config import default_config_dict
from e2e_agent.coordinator.types import JobResult
from e2e_agent.indexer.types import (
    ComponentInfo,
    EndpointInfo,
    FrameworkFingerprint,
    ProjectIndex,
    RouteInfo,
)
from e2e_agent.types import BudgetUsage


@pytest.fixture
def configured_project(tmp_path: Path) -> Path:
    (tmp_path / ".e2e-agent").mkdir()
    (tmp_path / ".e2e-agent" / "config.yaml").write_text(
        yaml.dump(default_config_dict()), encoding="utf-8"
    )
    (tmp_path / "tests").mkdir()
    return tmp_path


class TestLoadProjectConfig:
    def test_loads_valid_config(self, configured_project: Path):
        cfg = load_project_config(configured_project)
        assert cfg.version == 1
        assert cfg.base_url == "http://localhost:3000"

    def test_raises_config_error_when_missing(self, tmp_path: Path):
        from e2e_agent.exceptions import ConfigError

        with pytest.raises(ConfigError):
            load_project_config(tmp_path)


class TestBuildJobSpec:
    def test_default_job_spec(self):
        spec = build_job_spec(prompt=None, scope=[], mode="run")
        assert spec.mode == "run"
        assert spec.prompt is None
        assert spec.scope == []
        assert spec.target_paths == []
        assert len(spec.job_id) == 26

    def test_job_spec_with_prompt(self):
        spec = build_job_spec(prompt="test the login flow", scope=[], mode="run")
        assert spec.prompt == "test the login flow"

    def test_job_spec_with_scope(self):
        spec = build_job_spec(prompt=None, scope=["/login", "/dashboard"], mode="run")
        assert spec.scope == ["/login", "/dashboard"]

    def test_job_spec_explore_mode(self):
        spec = build_job_spec(prompt=None, scope=[], mode="explore")
        assert spec.mode == "explore"

    def test_job_ids_are_unique(self):
        s1 = build_job_spec(prompt=None, scope=[], mode="run")
        s2 = build_job_spec(prompt=None, scope=[], mode="run")
        assert s1.job_id != s2.job_id


class TestBuildCoordinatorConfig:
    def test_maps_project_config_fields(self, configured_project: Path):
        cfg = load_project_config(configured_project)
        coord_cfg = build_coordinator_config(cfg, configured_project)
        assert coord_cfg.base_url == "http://localhost:3000"
        assert coord_cfg.test_dir == "tests"
        assert coord_cfg.concurrency == cfg.budgets.concurrency

    def test_concurrency_maps_from_budgets(self, configured_project: Path):
        cfg = load_project_config(configured_project)
        coord_cfg = build_coordinator_config(cfg, configured_project)
        assert coord_cfg.concurrency == cfg.budgets.concurrency


class TestMapExitCode:
    def test_success(self):
        result = JobResult(
            job_id="j1",
            status="success",
            results=[],
            budget=BudgetUsage(
                tokens={},
                usd={},
                wall_seconds=10.0,
                iterations=1,
            ),
            flows_discovered=1,
            flows_completed=1,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=10000,
        )
        assert map_exit_code(result) == SUCCESS

    def test_partial(self):
        result = JobResult(
            job_id="j2",
            status="partial",
            results=[],
            budget=BudgetUsage(
                tokens={},
                usd={},
                wall_seconds=10.0,
                iterations=1,
            ),
            flows_discovered=5,
            flows_completed=3,
            flows_abandoned=2,
            flows_cancelled=0,
            duration_ms=10000,
        )
        assert map_exit_code(result) == PARTIAL

    def test_failed_all_cancelled(self):
        result = JobResult(
            job_id="j3",
            status="failed",
            results=[],
            budget=BudgetUsage(
                tokens={},
                usd={},
                wall_seconds=10.0,
                iterations=1,
            ),
            flows_discovered=5,
            flows_completed=0,
            flows_abandoned=0,
            flows_cancelled=5,
            duration_ms=10000,
        )
        assert map_exit_code(result) == BUDGET_EXHAUSTED

    def test_failed_all_abandoned(self):
        result = JobResult(
            job_id="j4",
            status="failed",
            results=[],
            budget=BudgetUsage(
                tokens={},
                usd={},
                wall_seconds=10.0,
                iterations=1,
            ),
            flows_discovered=3,
            flows_completed=0,
            flows_abandoned=3,
            flows_cancelled=0,
            duration_ms=10000,
        )
        assert map_exit_code(result) == INTERNAL_ERROR

    def test_failed_no_flows(self):
        result = JobResult(
            job_id="j5",
            status="failed",
            results=[],
            budget=BudgetUsage(
                tokens={},
                usd={},
                wall_seconds=1.0,
                iterations=0,
            ),
            flows_discovered=0,
            flows_completed=0,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=1000,
        )
        assert map_exit_code(result) == INTERNAL_ERROR


class TestCmdRun:
    async def test_config_error_returns_40(self, tmp_path: Path, capsys):
        code = await cmd_run(
            project_root=tmp_path,
            prompt=None,
            scope=[],
            dry_run=False,
            json_events=False,
        )
        assert code == CONFIG_ERROR

    async def test_successful_run(self, configured_project: Path, capsys):
        mock_result = JobResult(
            job_id="j1",
            status="success",
            results=[],
            budget=BudgetUsage(tokens={}, usd={}, wall_seconds=5.0, iterations=1),
            flows_discovered=2,
            flows_completed=2,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=5000,
        )
        mock_session = AsyncMock()
        mock_session.run_job.return_value = mock_result

        with patch(
            "e2e_agent.cli.run_cmd.CoordinatorSession",
            return_value=mock_session,
        ):
            code = await cmd_run(
                project_root=configured_project,
                prompt="test login",
                scope=[],
                dry_run=False,
                json_events=False,
            )
        assert code == SUCCESS

    async def test_json_events_outputs_json_lines(self, configured_project: Path, capsys):
        import json

        mock_result = JobResult(
            job_id="j1",
            status="success",
            results=[],
            budget=BudgetUsage(tokens={}, usd={}, wall_seconds=5.0, iterations=1),
            flows_discovered=1,
            flows_completed=1,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=5000,
        )
        mock_session = AsyncMock()
        mock_session.run_job.return_value = mock_result

        with patch(
            "e2e_agent.cli.run_cmd.CoordinatorSession",
            return_value=mock_session,
        ):
            code = await cmd_run(
                project_root=configured_project,
                prompt=None,
                scope=[],
                dry_run=False,
                json_events=True,
            )
        assert code == SUCCESS
        captured = capsys.readouterr()
        for line in captured.out.strip().splitlines():
            parsed = json.loads(line)
            assert "type" in parsed


class TestLockFile:
    def test_acquire_creates_lock(self, tmp_path: Path):
        lock_path = tmp_path / ".e2e-agent" / "lock"
        (tmp_path / ".e2e-agent").mkdir()
        acquired = acquire_lock(tmp_path, "job_123")
        assert acquired is True
        assert lock_path.exists()
        data = _json.loads(lock_path.read_text())
        assert data["job_id"] == "job_123"
        assert "pid" in data

    def test_acquire_fails_if_locked_by_live_pid(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        lock_path = tmp_path / ".e2e-agent" / "lock"
        lock_path.write_text(_json.dumps({"job_id": "other", "pid": _os.getpid()}))
        acquired = acquire_lock(tmp_path, "job_123")
        assert acquired is False

    def test_acquire_cleans_stale_lock(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        lock_path = tmp_path / ".e2e-agent" / "lock"
        lock_path.write_text(_json.dumps({"job_id": "old", "pid": 2147483647}))
        acquired = acquire_lock(tmp_path, "job_123")
        assert acquired is True

    def test_release_removes_lock(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        acquire_lock(tmp_path, "job_123")
        release_lock(tmp_path)
        assert not (tmp_path / ".e2e-agent" / "lock").exists()

    def test_acquire_cleans_non_dict_json_lock(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        (tmp_path / ".e2e-agent" / "lock").write_text("123")
        acquired = acquire_lock(tmp_path, "job_123")
        assert acquired is True

    def test_acquire_cleans_lock_with_string_pid(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        (tmp_path / ".e2e-agent" / "lock").write_text(
            _json.dumps({"job_id": "old", "pid": "not_int"})
        )
        acquired = acquire_lock(tmp_path, "job_123")
        assert acquired is True

    def test_acquire_cleans_lock_with_zero_pid(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        (tmp_path / ".e2e-agent" / "lock").write_text(_json.dumps({"job_id": "old"}))
        acquired = acquire_lock(tmp_path, "job_123")
        assert acquired is True

    def test_release_noop_if_no_lock(self, tmp_path: Path):
        (tmp_path / ".e2e-agent").mkdir()
        release_lock(tmp_path)

    async def test_cmd_run_acquires_and_releases_lock(self, configured_project: Path):
        mock_result = JobResult(
            job_id="j1",
            status="success",
            results=[],
            budget=BudgetUsage(tokens={}, usd={}, wall_seconds=5.0, iterations=1),
            flows_discovered=1,
            flows_completed=1,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=5000,
        )
        mock_session = AsyncMock()
        mock_session.run_job.return_value = mock_result

        with patch("e2e_agent.cli.run_cmd.CoordinatorSession", return_value=mock_session):
            code = await cmd_run(
                project_root=configured_project,
                prompt=None,
                scope=[],
                dry_run=False,
                json_events=False,
            )
        assert code == SUCCESS
        assert not (configured_project / ".e2e-agent" / "lock").exists()

    async def test_cmd_run_fails_when_locked(self, configured_project: Path, capsys):
        lock_path = configured_project / ".e2e-agent" / "lock"
        lock_path.write_text(_json.dumps({"job_id": "other", "pid": _os.getpid()}))
        code = await cmd_run(
            project_root=configured_project,
            prompt=None,
            scope=[],
            dry_run=False,
            json_events=False,
        )
        assert code == INTERNAL_ERROR
        captured = capsys.readouterr()
        assert "already running" in captured.err.lower()


class TestDryRun:
    def test_format_dry_run_index(self):
        index = ProjectIndex(
            framework=FrameworkFingerprint(name="nextjs", version="14.2.3", router="app"),
            routes=[
                RouteInfo(path="/", file_path="app/page.tsx"),
                RouteInfo(path="/about", file_path="app/about/page.tsx"),
            ],
            components=[ComponentInfo(name="Header", file_path="components/Header.tsx")],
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
        assert "/about" in text
        assert "Header" in text
        assert "/api/users" in text

    async def test_dry_run_uses_explore_mode(self, configured_project: Path, capsys):
        mock_result = JobResult(
            job_id="j1",
            status="success",
            results=[],
            budget=BudgetUsage(tokens={}, usd={}, wall_seconds=1.0, iterations=0),
            flows_discovered=3,
            flows_completed=0,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=1000,
        )
        mock_session = AsyncMock()
        mock_session.run_job.return_value = mock_result

        with patch(
            "e2e_agent.cli.run_cmd.CoordinatorSession",
            return_value=mock_session,
        ):
            code = await cmd_run(
                project_root=configured_project,
                prompt="test login",
                scope=[],
                dry_run=True,
                json_events=False,
            )
        assert code == SUCCESS
        mock_session.run_job.assert_called_once()
        job_arg = mock_session.run_job.call_args[0][0]
        assert job_arg.mode == "explore"
