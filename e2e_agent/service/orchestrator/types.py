"""Sandbox orchestrator types (spec §9.4, §9.5, §11)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class SandboxState(StrEnum):
    """Sandbox lifecycle state."""

    WARM = "warm"
    ALLOCATING = "allocating"
    RUNNING = "running"
    COMPLETING = "completing"
    RELEASED = "released"
    CRASHED = "crashed"


@dataclass
class SandboxConfig:
    """Per-sandbox resource limits (spec §11: 2 vCPU, 4 GB RAM, PID 1024, no swap)."""

    image: str = "e2e-agent-sandbox:latest"
    cpus: int = 2
    memory_mb: int = 4096
    disk_mb: int = 8192
    pid_limit: int = 1024
    no_swap: bool = True
    install_timeout_s: int = 300
    exec_timeout_s: int = 14400
    runtime: str = "runsc"


@dataclass
class PoolConfig:
    """Warm pool sizing (spec §9.5: min(2 * peak_concurrent, 32))."""

    min_size: int = 2
    max_size: int = 32
    scale_factor: int = 2


@dataclass
class SandboxInfo:
    """Runtime state of a sandbox instance."""

    sandbox_id: str
    state: SandboxState
    job_id: str | None = None
    region: str = "local"
    created_at: float = 0.0
    allocated_at: float | None = None


@dataclass
class ExecResult:
    """Result of executing a command inside a sandbox."""

    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool = False
