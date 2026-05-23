"""Tests for CLI argument parser and dispatch."""

from __future__ import annotations

import pytest

from e2e_agent.cli.exit_codes import CONFIG_ERROR, SUCCESS
from e2e_agent.cli.main import build_parser


class TestBuildParser:
    def test_init_subcommand(self):
        parser = build_parser()
        args = parser.parse_args(["init"])
        assert args.command == "init"

    def test_init_with_yes(self):
        parser = build_parser()
        args = parser.parse_args(["init", "--yes"])
        assert args.command == "init"
        assert args.yes is True

    def test_init_default_no_yes(self):
        parser = build_parser()
        args = parser.parse_args(["init"])
        assert args.yes is False

    def test_doctor_subcommand(self):
        parser = build_parser()
        args = parser.parse_args(["doctor"])
        assert args.command == "doctor"

    def test_run_subcommand_defaults(self):
        parser = build_parser()
        args = parser.parse_args(["run"])
        assert args.command == "run"
        assert args.prompt is None
        assert args.scope == []
        assert args.dry_run is False
        assert args.json_events is False

    def test_run_with_prompt(self):
        parser = build_parser()
        args = parser.parse_args(["run", "--prompt", "test the login flow"])
        assert args.prompt == "test the login flow"

    def test_run_with_scope(self):
        parser = build_parser()
        args = parser.parse_args(["run", "--scope", "/login", "--scope", "/dashboard"])
        assert args.scope == ["/login", "/dashboard"]

    def test_run_with_dry_run(self):
        parser = build_parser()
        args = parser.parse_args(["run", "--dry-run"])
        assert args.dry_run is True

    def test_run_with_json_events(self):
        parser = build_parser()
        args = parser.parse_args(["run", "--json-events"])
        assert args.json_events is True

    def test_status_subcommand(self):
        parser = build_parser()
        args = parser.parse_args(["status"])
        assert args.command == "status"

    def test_no_command_raises(self):
        parser = build_parser()
        with pytest.raises(SystemExit):
            parser.parse_args([])

    def test_version_flag(self):
        parser = build_parser()
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args(["--version"])
        assert exc_info.value.code == 0


class TestAsyncMain:
    async def test_init_dispatch(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "package.json").write_text('{"name":"test"}')
        from e2e_agent.cli.main import async_main

        code = await async_main(["init", "--yes"])
        assert code == SUCCESS
        assert (tmp_path / ".e2e-agent" / "config.yaml").exists()

    async def test_status_dispatch(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        from e2e_agent.cli.main import async_main

        code = await async_main(["status"])
        assert code == SUCCESS

    async def test_doctor_dispatch(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        from unittest.mock import AsyncMock, patch

        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (b"v20\n", b"")
        mock_proc.returncode = 0
        with (
            patch("asyncio.create_subprocess_exec", return_value=mock_proc),
            patch.dict("os.environ", {"ANTHROPIC_API_KEY": "sk-test"}),
        ):
            from e2e_agent.cli.main import async_main

            code = await async_main(["doctor"])
        assert isinstance(code, int)

    async def test_run_without_config_returns_config_error(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        from e2e_agent.cli.main import async_main

        code = await async_main(["run"])
        assert code == CONFIG_ERROR

    async def test_internal_error_on_unhandled_exception(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "package.json").write_text('{"name":"test"}')
        from e2e_agent.cli.main import async_main

        await async_main(["init", "--yes"])
        from unittest.mock import patch

        with patch(
            "e2e_agent.cli.run_cmd.CoordinatorSession",
            side_effect=RuntimeError("boom"),
        ):
            from e2e_agent.cli.exit_codes import INTERNAL_ERROR

            code = await async_main(["run"])
        assert code == INTERNAL_ERROR


class TestPackageExports:
    def test_cli_exports_main(self):
        from e2e_agent.cli import async_main, build_parser, main

        assert callable(main)
        assert callable(async_main)
        assert callable(build_parser)

    def test_cli_exports_exit_codes(self):
        from e2e_agent.cli.exit_codes import (  # noqa: F401
            AUTH_ERROR,
            BUDGET_EXHAUSTED,
            CONFIG_ERROR,
            INTERNAL_ERROR,
            PARTIAL,
            SUCCESS,
            TARGET_UNREACHABLE,
            USER_CANCELLED,
            VERSION_MISMATCH,
        )

    def test_cli_exports_commands(self):
        from e2e_agent.cli.doctor_cmd import cmd_doctor
        from e2e_agent.cli.init_cmd import cmd_init
        from e2e_agent.cli.run_cmd import cmd_run
        from e2e_agent.cli.status_cmd import cmd_status

        assert callable(cmd_init)
        assert callable(cmd_doctor)
        assert callable(cmd_run)
        assert callable(cmd_status)


class TestCLIIntegration:
    async def test_init_then_status(self, tmp_path, monkeypatch, capsys):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "package.json").write_text('{"name":"test"}')
        from e2e_agent.cli.main import async_main

        code = await async_main(["init", "--yes"])
        assert code == SUCCESS

        code = await async_main(["status"])
        assert code == SUCCESS
        captured = capsys.readouterr()
        assert "no active job" in captured.out.lower()

    async def test_run_dry_run_with_valid_config(self, tmp_path, monkeypatch, capsys):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "package.json").write_text('{"name":"test"}')
        from e2e_agent.cli.main import async_main

        await async_main(["init", "--yes"])

        from unittest.mock import AsyncMock, patch

        from e2e_agent.coordinator.types import JobResult
        from e2e_agent.types import BudgetUsage

        mock_result = JobResult(
            job_id="j1",
            status="success",
            results=[],
            budget=BudgetUsage(tokens={}, usd={}, wall_seconds=1.0, iterations=0),
            flows_discovered=0,
            flows_completed=0,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=1000,
        )
        mock_session = AsyncMock()
        mock_session.run_job.return_value = mock_result

        with patch("e2e_agent.cli.run_cmd.CoordinatorSession", return_value=mock_session):
            code = await async_main(["run", "--dry-run"])
        assert code == SUCCESS


class TestRunCmdChoiceManagerWiring:
    async def test_run_cmd_creates_choice_manager(self, tmp_path, monkeypatch):
        """cmd_run should create a ChoiceManager and pass it to CoordinatorSession."""
        from unittest.mock import patch

        from e2e_agent.cli.run_cmd import cmd_run
        from e2e_agent.config import default_config_dict

        # Set up minimal project
        e2e_dir = tmp_path / ".e2e-agent"
        e2e_dir.mkdir()
        cfg_data = default_config_dict()
        cfg_data["project_root"] = str(tmp_path)
        import yaml

        (e2e_dir / "config.yaml").write_text(yaml.dump(cfg_data), encoding="utf-8")
        (tmp_path / "tests").mkdir()
        (tmp_path / "package.json").write_text('{"name":"test"}')

        captured_kwargs = {}

        def capture_init(self, config, bus, store=None, **kwargs):
            captured_kwargs.update(kwargs)
            self._config = config
            self._bus = bus
            self._store = store
            self._cancelled = False

        async def mock_run_job(self, job):
            from e2e_agent.coordinator.types import JobResult
            from e2e_agent.types import BudgetUsage

            return JobResult(
                job_id=job.job_id,
                status="success",
                results=[],
                budget=BudgetUsage(tokens={}, usd={}, wall_seconds=0, iterations=0),
                flows_discovered=0,
                flows_completed=0,
                flows_abandoned=0,
                flows_cancelled=0,
                duration_ms=0,
            )

        with (
            patch(
                "e2e_agent.cli.run_cmd.CoordinatorSession.__init__",
                capture_init,
            ),
            patch(
                "e2e_agent.cli.run_cmd.CoordinatorSession.run_job",
                mock_run_job,
            ),
        ):
            exit_code = await cmd_run(
                project_root=tmp_path,
                prompt="test",
                scope=[],
                dry_run=False,
                json_events=True,
            )

        assert exit_code == 0
        assert "choice_manager" in captured_kwargs
        assert captured_kwargs["choice_manager"] is not None
