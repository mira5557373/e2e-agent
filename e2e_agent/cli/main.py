"""CLI entry point: argument parser, async dispatch, and main()."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

import e2e_agent


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="e2e-agent",
        description="End-to-end test authoring agent for web applications",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {e2e_agent.__version__}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # init
    init_p = sub.add_parser("init", help="Scaffold .e2e-agent/ config and Playwright project")
    init_p.add_argument(
        "--yes",
        action="store_true",
        default=False,
        help="Skip interactive prompts (for scripted setups)",
    )

    # doctor
    sub.add_parser("doctor", help="Run diagnostic checks")

    # run
    run_p = sub.add_parser("run", help="Run the test authoring agent")
    run_p.add_argument("--prompt", type=str, default=None, help="Natural-language prompt")
    run_p.add_argument(
        "--scope",
        action="append",
        default=[],
        help="Route or tag scope filter (repeatable)",
    )
    run_p.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Index only, no execution",
    )
    run_p.add_argument(
        "--json-events",
        action="store_true",
        default=False,
        help="Emit events as JSON-lines on stdout",
    )

    # status
    sub.add_parser("status", help="Show current job status")

    # repair
    repair_p = sub.add_parser("repair", help="Repair broken test specs")
    repair_p.add_argument("paths", nargs="+", help="Spec file path(s) to repair")
    repair_p.add_argument(
        "--json-events",
        action="store_true",
        default=False,
        help="Emit events as JSON-lines on stdout",
    )

    return parser


async def async_main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    project_root = Path.cwd()

    from e2e_agent.cli import exit_codes

    try:
        match args.command:
            case "init":
                from e2e_agent.cli.init_cmd import cmd_init

                return await cmd_init(project_root=project_root, yes=args.yes)
            case "doctor":
                from e2e_agent.cli.doctor_cmd import cmd_doctor

                return await cmd_doctor(project_root=project_root)
            case "run":
                from e2e_agent.cli.run_cmd import cmd_run

                return await cmd_run(
                    project_root=project_root,
                    prompt=args.prompt,
                    scope=args.scope,
                    dry_run=args.dry_run,
                    json_events=args.json_events,
                )
            case "status":
                from e2e_agent.cli.status_cmd import cmd_status

                return await cmd_status(project_root=project_root)
            case "repair":
                from e2e_agent.cli.repair_cmd import cmd_repair

                return await cmd_repair(
                    project_root=project_root,
                    paths=args.paths,
                    json_events=args.json_events,
                )
            case _:
                parser.print_help()
                return exit_codes.INTERNAL_ERROR
    except KeyboardInterrupt:
        return exit_codes.USER_CANCELLED
    except Exception:
        import traceback

        traceback.print_exc(file=sys.stderr)
        return exit_codes.INTERNAL_ERROR


def main() -> None:
    sys.exit(asyncio.run(async_main()))
