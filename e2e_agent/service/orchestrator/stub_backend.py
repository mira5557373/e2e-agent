"""In-memory stub sandbox backend for testing (spec §9.4)."""

from __future__ import annotations

import time

from e2e_agent.service.orchestrator.types import (
    ExecResult,
    SandboxConfig,
    SandboxInfo,
    SandboxState,
)


class StubSandboxBackend:
    """Test double — tracks calls and supports exec result overrides."""

    def __init__(self) -> None:
        self._sandboxes: dict[str, SandboxInfo] = {}
        self._files: dict[str, dict[str, bytes]] = {}
        self._exec_overrides: list[tuple[str, ExecResult]] = []
        self.create_calls: list[str] = []
        self.destroy_calls: list[str] = []
        self.exec_calls: list[tuple[str, list[str]]] = []

    def set_exec_result(self, command_prefix: str, result: ExecResult) -> None:
        self._exec_overrides.append((command_prefix, result))

    async def create(self, sandbox_id: str, config: SandboxConfig) -> SandboxInfo:
        self.create_calls.append(sandbox_id)
        info = SandboxInfo(
            sandbox_id=sandbox_id,
            state=SandboxState.WARM,
            created_at=time.time(),
        )
        self._sandboxes[sandbox_id] = info
        self._files[sandbox_id] = {}
        return info

    async def destroy(self, sandbox_id: str) -> None:
        self.destroy_calls.append(sandbox_id)
        self._sandboxes.pop(sandbox_id, None)
        self._files.pop(sandbox_id, None)

    async def exec_command(
        self,
        sandbox_id: str,
        command: list[str],
        *,
        timeout_s: int = 300,
        env: dict[str, str] | None = None,
        cwd: str | None = None,
    ) -> ExecResult:
        self.exec_calls.append((sandbox_id, list(command)))
        if sandbox_id not in self._sandboxes:
            return ExecResult(
                exit_code=1,
                stdout="",
                stderr="sandbox not found",
                duration_ms=0,
            )
        cmd_str = " ".join(command)
        for prefix, result in self._exec_overrides:
            if cmd_str.startswith(prefix):
                return result
        return ExecResult(exit_code=0, stdout="", stderr="", duration_ms=100)

    async def write_file(self, sandbox_id: str, path: str, content: bytes) -> None:
        if sandbox_id in self._files:
            self._files[sandbox_id][path] = content

    async def read_file(self, sandbox_id: str, path: str) -> bytes:
        return self._files.get(sandbox_id, {}).get(path, b"")

    async def get_info(self, sandbox_id: str) -> SandboxInfo | None:
        return self._sandboxes.get(sandbox_id)

    async def health_check(self, sandbox_id: str) -> bool:
        return sandbox_id in self._sandboxes
