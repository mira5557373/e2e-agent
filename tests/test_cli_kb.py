# tests/test_cli_kb.py
"""Tests for the e2e-agent kb CLI subcommand."""

from __future__ import annotations

from e2e_agent.cli.main import build_parser


class TestKbParser:
    def test_kb_list_default(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "list"])
        assert args.command == "kb"
        assert args.kb_command == "list"
        assert args.kind is None
        assert args.json is False

    def test_kb_list_with_kind(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "list", "--kind", "selector_map"])
        assert args.kind == "selector_map"

    def test_kb_list_json(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "list", "--json"])
        assert args.json is True

    def test_kb_stats(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "stats"])
        assert args.kb_command == "stats"

    def test_kb_stats_json(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "stats", "--json"])
        assert args.json is True

    def test_kb_export_default(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "export"])
        assert args.kb_command == "export"
        assert args.output is None

    def test_kb_export_with_output(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "export", "--output", "dump.json"])
        assert args.output == "dump.json"

    def test_kb_import(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "import", "dump.json"])
        assert args.kb_command == "import"
        assert args.file == "dump.json"

    def test_kb_prune_default(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "prune"])
        assert args.kb_command == "prune"
        assert args.dry_run is False

    def test_kb_prune_dry_run(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "prune", "--dry-run"])
        assert args.dry_run is True

    def test_kb_delete(self):
        parser = build_parser()
        args = parser.parse_args(["kb", "delete", "selector_map", "login-form"])
        assert args.kb_command == "delete"
        assert args.kind == "selector_map"
        assert args.key == "login-form"
