"""Tests for CLI argument parser and dispatch."""

from __future__ import annotations

import pytest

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
