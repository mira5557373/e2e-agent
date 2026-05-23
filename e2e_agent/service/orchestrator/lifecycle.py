"""Sandbox lifecycle orchestration (spec §9.4)."""

from __future__ import annotations

import time

from e2e_agent.events import (
    EventBus,
    SandboxAllocated,
    SandboxReleased,
)
from e2e_agent.exceptions import SandboxLifecycleError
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

    async def write_env(self, sandbox_id: str, env_vars: dict[str, str]) -> None:
        content = "\n".join(f"{k}={v}" for k, v in env_vars.items())
        await self._backend.write_file(
            sandbox_id,
            "/workspace/.env.e2e",
            content.encode(),
        )

    async def run_agent(
        self,
        sandbox_id: str,
        *,
        mode: str = "run",
        prompt: str | None = None,
        scope: list[str] | None = None,
    ) -> ExecResult:
        cmd = ["e2e-agent", mode, "--json-events"]
        if prompt:
            cmd.extend(["--prompt", prompt])
        if scope:
            for s in scope:
                cmd.extend(["--scope", s])
        return await self._backend.exec_command(
            sandbox_id,
            cmd,
            timeout_s=self._config.exec_timeout_s,
            cwd="/workspace",
        )

    async def create_branch_and_push(
        self,
        sandbox_id: str,
        job_id: str,
        *,
        max_retries: int = 3,
    ) -> ExecResult:
        for attempt in range(max_retries):
            suffix = f"-{attempt}" if attempt > 0 else ""
            branch = f"e2e-agent/{job_id}{suffix}"
            steps = [
                ["git", "checkout", "-b", branch],
                ["git", "add", "."],
                ["git", "commit", "-m", f"test: add e2e tests (job {job_id})"],
                ["git", "push", "origin", branch],
            ]
            result = ExecResult(exit_code=0, stdout="", stderr="", duration_ms=0)
            for cmd in steps:
                result = await self._backend.exec_command(sandbox_id, cmd, cwd="/workspace")
                if result.exit_code != 0:
                    break
            if result.exit_code == 0:
                return result
            if "already exists" not in result.stderr:
                return result
            await self._backend.exec_command(
                sandbox_id,
                ["git", "checkout", "-"],
                cwd="/workspace",
            )
        return result

    async def run_job(
        self,
        job_id: str,
        bus: EventBus,
        *,
        git_url: str,
        base_branch: str | None = None,
        pat: str | None = None,
        env_vars: dict[str, str] | None = None,
        mode: str = "run",
        prompt: str | None = None,
        scope: list[str] | None = None,
    ) -> None:
        info = await self.allocate(job_id, bus)
        sandbox_id = info.sandbox_id
        try:
            result = await self.clone_repo(
                sandbox_id,
                git_url,
                base_branch=base_branch,
                pat=pat,
            )
            if result.exit_code != 0:
                raise SandboxLifecycleError(
                    f"Clone failed: {result.stderr}",
                    step="clone",
                    sandbox_id=sandbox_id,
                )

            if env_vars:
                await self.write_env(sandbox_id, env_vars)

            result = await self.install_deps(sandbox_id)
            if result.exit_code != 0:
                raise SandboxLifecycleError(
                    f"Install failed: {result.stderr}",
                    step="install",
                    sandbox_id=sandbox_id,
                )

            result = await self.run_agent(
                sandbox_id,
                mode=mode,
                prompt=prompt,
                scope=scope,
            )

            if result.exit_code == 0:
                await self.create_branch_and_push(sandbox_id, job_id)
        finally:
            await self.teardown(sandbox_id, bus)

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
