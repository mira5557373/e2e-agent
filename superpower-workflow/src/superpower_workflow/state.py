"""Atomic state management for workflow and phase execution."""

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

# Constants for state files and locks
STATE_FILE = "workflow-state.json"
PHASE_FILE = ".workflow-phase.json"
GAP_REPORT_FILE = ".gap-report.json"
LOCK_FILE = ".workflow.lock"


@dataclass
class WorkflowState:
    """Current state of the workflow execution."""

    current_milestone_index: int = 0
    current_step: str | None = None
    last_phase_session_id: str | None = None
    plan_commit_sha: str | None = None
    completed: list[str] = field(default_factory=list)
    total_cost_usd: float = 0.0
    spec_sha: str = ""
    run_id: str = ""
    started_at: str = ""


@dataclass
class PhaseState:
    """State of a single workflow phase."""

    phase: str
    iteration: int = 0
    max_iterations: int = 5
    previous_important_gaps: int | None = None


def load_state(claude_dir: Path) -> WorkflowState:
    """Load workflow state from file, return defaults if missing.

    Args:
        claude_dir: Path to .claude directory

    Returns:
        WorkflowState with saved values or defaults
    """
    state_path = claude_dir / STATE_FILE
    if not state_path.exists():
        return WorkflowState()

    try:
        with open(state_path) as f:
            data = json.load(f)
        return WorkflowState(**data)
    except (json.JSONDecodeError, TypeError, ValueError):
        return WorkflowState()


def save_state(claude_dir: Path, state: WorkflowState) -> None:
    """Save workflow state to file atomically.

    Uses write-to-tmp-then-replace for atomicity.

    Args:
        claude_dir: Path to .claude directory
        state: WorkflowState to save
    """
    state_path = claude_dir / STATE_FILE
    tmp_path = claude_dir / f"{STATE_FILE}.tmp"

    data = asdict(state)

    # Write to temporary file
    with open(tmp_path, "w") as f:
        json.dump(data, f, indent=2)

    # Atomic replace
    os.replace(tmp_path, state_path)


def load_phase_state(claude_dir: Path) -> PhaseState | None:
    """Load phase state from file, return None if missing.

    Args:
        claude_dir: Path to .claude directory

    Returns:
        PhaseState if file exists, None otherwise
    """
    phase_path = claude_dir / PHASE_FILE
    if not phase_path.exists():
        return None

    try:
        with open(phase_path) as f:
            data = json.load(f)
        return PhaseState(**data)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None


def save_phase_state(claude_dir: Path, phase: PhaseState) -> None:
    """Save phase state to file atomically.

    Uses write-to-tmp-then-replace for atomicity.

    Args:
        claude_dir: Path to .claude directory
        phase: PhaseState to save
    """
    phase_path = claude_dir / PHASE_FILE
    tmp_path = claude_dir / f"{PHASE_FILE}.tmp"

    data = asdict(phase)

    # Write to temporary file
    with open(tmp_path, "w") as f:
        json.dump(data, f, indent=2)

    # Atomic replace
    os.replace(tmp_path, phase_path)


def clear_phase_state(claude_dir: Path) -> None:
    """Delete phase state file and gap report file.

    Handles missing files gracefully.

    Args:
        claude_dir: Path to .claude directory
    """
    phase_path = claude_dir / PHASE_FILE
    gap_path = claude_dir / GAP_REPORT_FILE

    # Remove phase file if it exists
    if phase_path.exists():
        phase_path.unlink()

    # Remove gap report file if it exists
    if gap_path.exists():
        gap_path.unlink()


def acquire_lock(claude_dir: Path) -> bool:
    """Acquire lock file, return False if already locked.

    Args:
        claude_dir: Path to .claude directory

    Returns:
        True if lock acquired, False if already locked
    """
    lock_path = claude_dir / LOCK_FILE

    if lock_path.exists():
        return False

    # Create lock file
    lock_path.touch()
    return True


def release_lock(claude_dir: Path) -> None:
    """Remove lock file.

    Args:
        claude_dir: Path to .claude directory
    """
    lock_path = claude_dir / LOCK_FILE
    if lock_path.exists():
        lock_path.unlink()


def load_config(claude_dir: Path) -> dict:
    """Load config from config.yaml.

    Args:
        claude_dir: Path to .claude directory

    Returns:
        Configuration dictionary

    Raises:
        FileNotFoundError: If config.yaml does not exist
    """
    config_path = claude_dir / "config.yaml"

    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path) as f:
        config = yaml.safe_load(f)

    return config if config is not None else {}
