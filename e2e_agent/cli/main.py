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

    # kb
    kb_p = sub.add_parser("kb", help="Manage the KnowledgeStore")
    kb_sub = kb_p.add_subparsers(dest="kb_command", required=True)

    # kb list
    kb_list_p = kb_sub.add_parser("list", help="List knowledge entries")
    kb_list_p.add_argument("--kind", type=str, default=None, help="Filter by entry kind")
    kb_list_p.add_argument("--json", action="store_true", default=False, help="JSON output")

    # kb stats
    kb_stats_p = kb_sub.add_parser("stats", help="Show store statistics")
    kb_stats_p.add_argument("--json", action="store_true", default=False, help="JSON output")

    # kb export
    kb_export_p = kb_sub.add_parser("export", help="Export store as JSON")
    kb_export_p.add_argument("--output", type=str, default=None, help="Output file path")

    # kb import
    kb_import_p = kb_sub.add_parser("import", help="Import entries from JSON file")
    kb_import_p.add_argument("file", type=str, help="JSON file to import")

    # kb prune
    kb_prune_p = kb_sub.add_parser("prune", help="Evict LRU entries and expire stale flaky notes")
    kb_prune_p.add_argument(
        "--dry-run", action="store_true", default=False, help="Show what would be pruned"
    )

    # kb delete
    kb_delete_p = kb_sub.add_parser("delete", help="Delete a specific entry")
    kb_delete_p.add_argument("kind", type=str, help="Entry kind (e.g. selector_map)")
    kb_delete_p.add_argument("key", type=str, help="Entry key")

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
            case "kb":
                from e2e_agent.cli.kb_cmd import dispatch_kb

                return await dispatch_kb(project_root=project_root, args=args)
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
