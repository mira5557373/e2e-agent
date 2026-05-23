"""Docker sandbox backend — manages containers via docker CLI (spec §9.4, §11)."""

from __future__ import annotations

import asyncio
import time

from e2e_agent.service.orchestrator.types import (
    ExecResult,
    SandboxConfig,
    SandboxInfo,
    SandboxState,
)


class DockerSandboxBackend:
    """Manages sandbox containers via the Docker CLI subprocess."""

    def __init__(self) -> None:
        self._containers: dict[str, str] = {}

    async def create(self, sandbox_id: str, config: SandboxConfig) -> SandboxInfo:
        cmd: list[str] = [
            "docker",
            "create",
            "--name",
            sandbox_id,
            "--cpus",
            str(config.cpus),
            "--memory",
            f"{config.memory_mb}m",
            "--pids-limit",
            str(config.pid_limit),
            "--network",
            "none",
            "--tmpfs",
            f"/workspace:size={config.disk_mb}m",
        ]
        if config.no_swap:
            cmd.extend(["--memory-swap", f"{config.memory_mb}m"])
        if config.runtime != "default":
            cmd.extend(["--runtime", config.runtime])
        cmd.extend([config.image, "sleep", "infinity"])

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(f"Failed to create sandbox {sandbox_id}: {stderr.decode()}")

        container_id = stdout.decode().strip()
        self._containers[sandbox_id] = container_id

        await self._docker("start", container_id)

        return SandboxInfo(
            sandbox_id=sandbox_id,
            state=SandboxState.WARM,
            created_at=time.time(),
        )

    async def destroy(self, sandbox_id: str) -> None:
        container_id = self._containers.pop(sandbox_id, None)
        if container_id:
            await self._docker("rm", "-f", container_id)

    async def exec_command(
        self,
        sandbox_id: str,
        command: list[str],
        *,
        timeout_s: int = 300,
        env: dict[str, str] | None = None,
        cwd: str | None = None,
    ) -> ExecResult:
        container_id = self._containers.get(sandbox_id)
        if not container_id:
            return ExecResult(
                exit_code=1,
                stdout="",
                stderr="sandbox not found",
                duration_ms=0,
            )

        exec_cmd: list[str] = ["docker", "exec"]
        if cwd:
            exec_cmd.extend(["-w", cwd])
        if env:
            for k, v in env.items():
                exec_cmd.extend(["-e", f"{k}={v}"])
        exec_cmd.append(container_id)
        exec_cmd.extend(command)

        start = time.monotonic()
        timed_out = False
        try:
            proc = await asyncio.create_subprocess_exec(
                *exec_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(),
                timeout=timeout_s,
            )
            exit_code = proc.returncode or 0
        except TimeoutError:
            proc.kill()
            await proc.wait()
            stdout_bytes, stderr_bytes = b"", b"Timed out"
            exit_code = 124
            timed_out = True

        elapsed_ms = int((time.monotonic() - start) * 1000)
        return ExecResult(
            exit_code=exit_code,
            stdout=stdout_bytes.decode("utf-8", errors="replace"),
            stderr=stderr_bytes.decode("utf-8", errors="replace"),
            duration_ms=elapsed_ms,
            timed_out=timed_out,
        )

    async def write_file(self, sandbox_id: str, path: str, content: bytes) -> None:
        container_id = self._containers.get(sandbox_id)
        if not container_id:
            return
        proc = await asyncio.create_subprocess_exec(
            "docker",
            "exec",
            "-i",
            container_id,
            "tee",
            path,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL,
        )
        await proc.communicate(input=content)

    async def read_file(self, sandbox_id: str, path: str) -> bytes:
        container_id = self._containers.get(sandbox_id)
        if not container_id:
            return b""
        proc = await asyncio.create_subprocess_exec(
            "docker",
            "exec",
            container_id,
            "cat",
            path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        return stdout

    async def get_info(self, sandbox_id: str) -> SandboxInfo | None:
        if sandbox_id not in self._containers:
            return None
        return SandboxInfo(sandbox_id=sandbox_id, state=SandboxState.RUNNING)

    async def health_check(self, sandbox_id: str) -> bool:
        container_id = self._containers.get(sandbox_id)
        if not container_id:
            return False
        code, stdout = await self._docker("inspect", "--format", "{{.State.Running}}", container_id)
        return code == 0 and stdout.strip() == "true"

    async def _docker(self, *args: str) -> tuple[int, str]:
        proc = await asyncio.create_subprocess_exec(
            "docker",
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_bytes, _ = await proc.communicate()
        return proc.returncode or 0, (stdout_bytes or b"").decode()
