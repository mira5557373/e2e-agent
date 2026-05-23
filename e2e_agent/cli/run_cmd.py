"""run command: execute the test authoring agent."""

from __future__ import annotations

import asyncio
import contextlib
import json as _json
import os
import sys
from pathlib import Path

from ulid import ULID

from e2e_agent.cli.exit_codes import (
    BUDGET_EXHAUSTED,
    CONFIG_ERROR,
    INTERNAL_ERROR,
    PARTIAL,
    SUCCESS,
)
from e2e_agent.cli.output import (
    format_event_human,
    format_event_json,
    format_job_summary,
    is_surface_event,
)
from e2e_agent.config import ProjectConfig, load_config
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig, JobResult
from e2e_agent.events import Event, EventBus
from e2e_agent.exceptions import ConfigError
from e2e_agent.indexer.types import ProjectIndex
from e2e_agent.knowledge.adapters.sqlite_store import SqliteStore
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import AuthRole, BudgetConfig, JobSpec, Viewport


def load_project_config(project_root: Path) -> ProjectConfig:
    """Load ProjectConfig from the standard .e2e-agent/config.yaml location."""
    return load_config(project_root / ".e2e-agent" / "config.yaml")


def build_job_spec(
    *,
    prompt: str | None,
    scope: list[str],
    mode: str,
) -> JobSpec:
    """Create a JobSpec with a fresh ULID job_id."""
    return JobSpec(
        job_id=str(ULID()),
        mode=mode,
        prompt=prompt,
        scope=scope,
        target_paths=[],
    )


def build_coordinator_config(
    cfg: ProjectConfig,
    project_root: Path,
) -> CoordinatorConfig:
    """Map a ProjectConfig into a CoordinatorConfig dataclass."""
    viewports = [
        Viewport(
            name=v.name,
            width=v.width,
            height=v.height,
            device_scale_factor=v.device_scale_factor,
            is_mobile=v.is_mobile,
        )
        for v in cfg.viewports
    ]
    auth_roles = [
        AuthRole(
            name=r.name,
            login_recipe=r.login_recipe,
            storage_state_path=r.storage_state_path,
            env_email=r.env_email,
            env_password=r.env_password,
            env_storage_state=r.env_storage_state,
        )
        for r in cfg.auth_roles
    ]
    budgets = BudgetConfig(
        tokens_per_job=cfg.budgets.tokens_per_job,
        usd_per_job_soft=cfg.budgets.usd_per_job_soft,
        wall_time_min=cfg.budgets.wall_time_min,
        iterations_per_flow=cfg.budgets.iterations_per_flow,
        concurrency=cfg.budgets.concurrency,
        flake_runs=cfg.budgets.flake_runs,
        per_spec_exec_timeout_s=cfg.budgets.per_spec_exec_timeout_s,
        pricing_overrides=cfg.budgets.pricing_overrides,
    )
    return CoordinatorConfig(
        project_root=str(project_root),
        test_dir=cfg.test_dir,
        base_url=cfg.base_url,
        selector_strategy=cfg.selector_strategy,
        viewports=viewports,
        budgets=budgets,
        auth_roles=auth_roles,
        concurrency=cfg.budgets.concurrency,
        visual_regression=cfg.visual_regression,
        a11y=cfg.a11y,
    )


def map_exit_code(result: JobResult) -> int:
    """Map a JobResult status to a CLI exit code."""
    match result.status:
        case "success":
            return SUCCESS
        case "partial":
            return PARTIAL
        case "failed":
            if result.flows_cancelled > 0:
                return BUDGET_EXHAUSTED
            return INTERNAL_ERROR
        case _:
            return INTERNAL_ERROR


def format_dry_run_index(index: ProjectIndex) -> str:
    """Format a ProjectIndex for human-readable dry-run output."""
    lines = [
        f"Framework: {index.framework.name}"
        + (f" {index.framework.version}" if index.framework.version else "")
        + (f" ({index.framework.router})" if index.framework.router else ""),
        "",
    ]
    if index.routes:
        lines.append(f"Routes ({len(index.routes)}):")
        for r in index.routes:
            lines.append(f"  {r.path}  ({r.file_path})")
    if index.endpoints:
        lines.append(f"Endpoints ({len(index.endpoints)}):")
        for e in index.endpoints:
            methods = ", ".join(e.methods) if e.methods else "ALL"
            lines.append(f"  {e.path}  [{methods}]  ({e.file_path})")
    if index.components:
        lines.append(f"Components ({len(index.components)}):")
        for c in index.components:
            lines.append(f"  {c.name}  ({c.file_path})")
    return "\n".join(lines)


def make_event_handler(json_events: bool):
    """Create an event handler that formats events for CLI output."""

    def handler(event: Event) -> None:
        if json_events:
            print(format_event_json(event), flush=True)
        elif is_surface_event(event):
            print(format_event_human(event), flush=True)

    return handler


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def acquire_lock(project_root: Path, job_id: str) -> bool:
    """Acquire a project-level lock file. Returns True if acquired."""
    lock_path = project_root / ".e2e-agent" / "lock"
    if lock_path.exists():
        try:
            data = _json.loads(lock_path.read_text(encoding="utf-8"))
            pid = data.get("pid", 0) if isinstance(data, dict) else 0
            if isinstance(pid, int) and pid > 0 and _pid_alive(pid):
                return False
        except (ValueError, OSError, TypeError):
            pass
        lock_path.unlink(missing_ok=True)
    lock_path.write_text(
        _json.dumps({"job_id": job_id, "pid": os.getpid()}),
        encoding="utf-8",
    )
    return True


def release_lock(project_root: Path) -> None:
    """Release the project-level lock file."""
    lock_path = project_root / ".e2e-agent" / "lock"
    if lock_path.exists():
        lock_path.unlink()


async def cmd_run(
    *,
    project_root: Path,
    prompt: str | None,
    scope: list[str],
    dry_run: bool,
    json_events: bool,
) -> int:
    """Execute the run command: load config, run coordinator, return exit code."""
    try:
        cfg = load_project_config(project_root)
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return CONFIG_ERROR

    coord_cfg = build_coordinator_config(cfg, project_root)
    job = build_job_spec(
        prompt=prompt,
        scope=scope,
        mode="explore" if dry_run else "run",
    )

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
