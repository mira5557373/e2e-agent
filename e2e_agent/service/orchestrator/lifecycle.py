"""Sandbox lifecycle orchestration (spec §9.4)."""

from __future__ import annotations

import time

from e2e_agent.events import (
    EventBus,
    SandboxAllocated,
    SandboxReleased,
)
from e2e_agent.service.orchestrator.backend import SandboxBackend
from e2e_agent.service.orchestrator.types import (
    ExecResult,
    SandboxConfig,
    SandboxInfo,
    SandboxState,
)


class SandboxLifecycle:
    """Orchestrates the 8-step sandbox lifecycle per spec §9.4."""

    def __init__(self, backend: SandboxBackend, config: SandboxConfig) -> None:
        self._backend = backend
        self._config = config

    async def allocate(self, job_id: str, bus: EventBus) -> SandboxInfo:
        sandbox_id = f"sb-{job_id}"
        info = await self._backend.create(sandbox_id, self._config)
        info.job_id = job_id
        info.state = SandboxState.RUNNING
        info.allocated_at = time.time()
        bus.emit(
            SandboxAllocated(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
                sandbox_id=sandbox_id,
                region=info.region,
            )
        )
        return info

    @staticmethod
    def _inject_pat(git_url: str, pat: str) -> str:
        if git_url.startswith("https://"):
            return git_url.replace("https://", f"https://{pat}@", 1)
        return git_url

    async def clone_repo(
        self,
        sandbox_id: str,
        git_url: str,
        *,
        base_branch: str | None = None,
        pat: str | None = None,
    ) -> ExecResult:
        effective_url = self._inject_pat(git_url, pat) if pat else git_url
        cmd = ["git", "clone", "--depth=1"]
        if base_branch:
            cmd.extend(["--branch", base_branch])
        cmd.extend([effective_url, "/workspace"])
        return await self._backend.exec_command(sandbox_id, cmd, timeout_s=120)

    async def install_deps(self, sandbox_id: str) -> ExecResult:
        check = await self._backend.exec_command(
            sandbox_id,
            ["test", "-f", "/workspace/pnpm-lock.yaml"],
        )
        if check.exit_code == 0:
            cmd = ["pnpm", "install", "--ignore-scripts"]
        else:
            cmd = ["npm", "ci", "--ignore-scripts"]
        return await self._backend.exec_command(
            sandbox_id,
            cmd,
            timeout_s=self._config.install_timeout_s,
            cwd="/workspace",
        )

    async def teardown(self, sandbox_id: str, bus: EventBus) -> None:
        await self._backend.destroy(sandbox_id)
        bus.emit(
            SandboxReleased(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
                sandbox_id=sandbox_id,
            )
        )
