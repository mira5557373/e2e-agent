"""repair command: fix broken existing test specs."""

from __future__ import annotations

import asyncio
import contextlib
import sys
from pathlib import Path

from ulid import ULID

from e2e_agent.cli.exit_codes import CONFIG_ERROR, INTERNAL_ERROR
from e2e_agent.cli.output import format_job_summary
from e2e_agent.cli.run_cmd import (
    acquire_lock,
    build_coordinator_config,
    load_project_config,
    make_event_handler,
    map_exit_code,
    release_lock,
)
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.events import EventBus
from e2e_agent.exceptions import ConfigError
from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import JobSpec


def build_repair_job_spec(*, paths: list[str]) -> JobSpec:
    """Create a repair-mode JobSpec from target paths."""
    return JobSpec(
        job_id=str(ULID()),
        mode="repair",
        prompt=None,
        scope=[],
        target_paths=paths,
    )


async def cmd_repair(
    *,
    project_root: Path,
    paths: list[str],
    json_events: bool,
) -> int:
    """Execute the repair command: load config, repair target specs."""
    try:
        cfg = load_project_config(project_root)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return CONFIG_ERROR

    coord_cfg = build_coordinator_config(cfg, project_root)
    job = build_repair_job_spec(paths=paths)

    if not acquire_lock(project_root, job.job_id):
        print("Another job is already running in this project.", file=sys.stderr)
        return INTERNAL_ERROR

    db_path = project_root / ".e2e-agent" / "knowledge.sqlite"
    backend = SqliteStore(db_path)
    store = KnowledgeStore(backend=backend)
    bus = EventBus(job_id=job.job_id)
    bus.subscribe(make_event_handler(json_events))

    from e2e_agent.human.manager import ChoiceManager

    manager = ChoiceManager(bus, headless=not json_events and not sys.stdin.isatty())
    reader_task = None

    try:
        session = CoordinatorSession(config=coord_cfg, bus=bus, store=store, choice_manager=manager)

        if json_events or sys.stdin.isatty():
            from e2e_agent.human.reader import run_stdin_reader

            reader_task = asyncio.create_task(run_stdin_reader(manager, json_mode=json_events))

        result = await session.run_job(job)

        if not json_events:
            print(format_job_summary(result))

        return map_exit_code(result)
    except Exception as exc:
        print(f"Internal error: {exc}", file=sys.stderr)
        return INTERNAL_ERROR
    finally:
        if reader_task is not None:
            reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await reader_task
        release_lock(project_root)
        store.close()
