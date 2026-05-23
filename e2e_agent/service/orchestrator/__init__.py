"""Sandbox orchestration — lifecycle, pool, reaper (spec §9.4)."""

from e2e_agent.service.orchestrator.backend import SandboxBackend
from e2e_agent.service.orchestrator.docker_backend import DockerSandboxBackend
from e2e_agent.service.orchestrator.lifecycle import SandboxLifecycle
from e2e_agent.service.orchestrator.pool import WarmPool
from e2e_agent.service.orchestrator.reaper import SandboxReaper
from e2e_agent.service.orchestrator.stub_backend import StubSandboxBackend
from e2e_agent.service.orchestrator.types import (
    ExecResult,
    PoolConfig,
    SandboxConfig,
    SandboxInfo,
    SandboxState,
)
from e2e_agent.service.orchestrator.wiring import (
    build_sandbox_run_fn,
    sandbox_config_from_service,
)

__all__ = [
    "DockerSandboxBackend",
    "ExecResult",
    "PoolConfig",
    "SandboxBackend",
    "SandboxConfig",
    "SandboxInfo",
    "SandboxLifecycle",
    "SandboxReaper",
    "SandboxState",
    "StubSandboxBackend",
    "WarmPool",
    "build_sandbox_run_fn",
    "sandbox_config_from_service",
]
