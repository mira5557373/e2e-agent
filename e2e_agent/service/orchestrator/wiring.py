"""Factory functions for wiring sandbox lifecycle into workers (spec §9.4)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from e2e_agent.events import EventBus
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.orchestrator.backend import SandboxBackend
from e2e_agent.service.orchestrator.lifecycle import SandboxLifecycle
from e2e_agent.service.orchestrator.types import SandboxConfig

RunFn = Callable[[EventBus], Awaitable[None]]


def sandbox_config_from_service(svc_config: ServiceConfig) -> SandboxConfig:
    """Extract SandboxConfig from a ServiceConfig instance."""
    return SandboxConfig(
        image=svc_config.sandbox_image,
        cpus=svc_config.sandbox_cpus,
        memory_mb=svc_config.sandbox_memory_mb,
        disk_mb=svc_config.sandbox_disk_mb,
        pid_limit=svc_config.sandbox_pid_limit,
        runtime=svc_config.sandbox_runtime,
        install_timeout_s=svc_config.sandbox_install_timeout_s,
        exec_timeout_s=svc_config.sandbox_exec_timeout_s,
    )


def build_sandbox_run_fn(
    backend: SandboxBackend,
    config: SandboxConfig,
    *,
    job_id: str,
    git_url: str,
    base_branch: str | None = None,
    pat: str | None = None,
    env_vars: dict[str, str] | None = None,
    mode: str = "run",
    prompt: str | None = None,
    scope: list[str] | None = None,
) -> RunFn:
    """Build a run function that executes the full sandbox lifecycle for one job."""
    lifecycle = SandboxLifecycle(backend=backend, config=config)

    async def run_fn(bus: EventBus) -> None:
        await lifecycle.run_job(
            job_id=job_id,
            bus=bus,
            git_url=git_url,
            base_branch=base_branch,
            pat=pat,
            env_vars=env_vars,
            mode=mode,
            prompt=prompt,
            scope=scope,
        )

    return run_fn
