"""SandboxBackend protocol for sandbox implementations (spec §9.4)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from e2e_agent.service.orchestrator.types import ExecResult, SandboxConfig, SandboxInfo


@runtime_checkable
class SandboxBackend(Protocol):
    """Contract for sandbox container management."""

    async def create(self, sandbox_id: str, config: SandboxConfig) -> SandboxInfo: ...

    async def destroy(self, sandbox_id: str) -> None: ...

    async def exec_command(
        self,
        sandbox_id: str,
        command: list[str],
        *,
        timeout_s: int = 300,
        env: dict[str, str] | None = None,
        cwd: str | None = None,
    ) -> ExecResult: ...

    async def write_file(self, sandbox_id: str, path: str, content: bytes) -> None: ...

    async def read_file(self, sandbox_id: str, path: str) -> bytes: ...

    async def get_info(self, sandbox_id: str) -> SandboxInfo | None: ...

    async def health_check(self, sandbox_id: str) -> bool: ...
