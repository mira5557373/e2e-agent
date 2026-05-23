"""status command: show current job status."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from e2e_agent.cli.exit_codes import SUCCESS


def read_lock(project_root: Path) -> dict[str, Any] | None:
    """Read the lock file and return its data, or None if absent/corrupt."""
    lock_path = project_root / ".e2e-agent" / "lock"
    if not lock_path.exists():
        return None
    try:
        data = json.loads(lock_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, OSError):
        return None


async def cmd_status(*, project_root: Path) -> int:
    """Show the current job status for a project."""
    e2e_dir = project_root / ".e2e-agent"
    if not e2e_dir.is_dir():
        print("Project not initialized. Run 'e2e-agent init' first.")
        return SUCCESS

    lock = read_lock(project_root)
    if lock:
        print(f"Active job: {lock.get('job_id', 'unknown')} (pid {lock.get('pid', '?')})")
    else:
        print("No active job.")
    return SUCCESS
