"""Tests for the CLI repair subcommand."""

from __future__ import annotations

from e2e_agent.cli.main import build_parser
from e2e_agent.cli.repair_cmd import build_repair_job_spec


def test_parser_has_repair_subcommand():
    parser = build_parser()
    args = parser.parse_args(["repair", "tests/login.spec.ts"])
    assert args.command == "repair"
    assert args.paths == ["tests/login.spec.ts"]


def test_parser_repair_multiple_paths():
    parser = build_parser()
    args = parser.parse_args(["repair", "tests/a.spec.ts", "tests/b.spec.ts"])
    assert args.paths == ["tests/a.spec.ts", "tests/b.spec.ts"]


def test_parser_repair_json_events():
    parser = build_parser()
    args = parser.parse_args(["repair", "tests/x.spec.ts", "--json-events"])
    assert args.json_events is True


def test_parser_repair_defaults():
    parser = build_parser()
    args = parser.parse_args(["repair", "tests/x.spec.ts"])
    assert args.json_events is False


def test_build_repair_job_spec():
    job = build_repair_job_spec(paths=["tests/a.spec.ts", "tests/b.spec.ts"])
    assert job.mode == "repair"
    assert job.target_paths == ["tests/a.spec.ts", "tests/b.spec.ts"]
    assert job.prompt is None
    assert job.scope == []
    assert len(job.job_id) > 0


def test_build_repair_job_spec_single():
    job = build_repair_job_spec(paths=["tests/login.spec.ts"])
    assert job.target_paths == ["tests/login.spec.ts"]
    assert job.mode == "repair"


async def test_cmd_repair_config_error(tmp_path):
    """cmd_repair should return CONFIG_ERROR when config is missing."""
    from e2e_agent.cli.exit_codes import CONFIG_ERROR
    from e2e_agent.cli.repair_cmd import cmd_repair

    exit_code = await cmd_repair(
        project_root=tmp_path,
        paths=["tests/x.spec.ts"],
        json_events=False,
    )
    assert exit_code == CONFIG_ERROR


async def test_cmd_repair_with_valid_config(tmp_path):
    """cmd_repair should run with a valid config and return an int exit code."""
    import yaml

    from e2e_agent.cli.repair_cmd import cmd_repair
    from e2e_agent.config import default_config_dict

    config_dir = tmp_path / ".e2e-agent"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text(yaml.dump(default_config_dict()), encoding="utf-8")
    spec = tmp_path / "tests" / "login.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text("test content", encoding="utf-8")

    exit_code = await cmd_repair(
        project_root=tmp_path,
        paths=[str(spec)],
        json_events=False,
    )
    assert isinstance(exit_code, int)
