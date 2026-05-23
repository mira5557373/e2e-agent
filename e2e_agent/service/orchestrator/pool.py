"""Warm pool management for sandbox pre-allocation (spec §9.5)."""

from __future__ import annotations

import time

from ulid import ULID

from e2e_agent.service.orchestrator.backend import SandboxBackend
from e2e_agent.service.orchestrator.types import (
    PoolConfig,
    SandboxConfig,
    SandboxInfo,
    SandboxState,
)


class WarmPool:
    """Manages a pool of pre-allocated sandboxes for fast job startup."""

    def __init__(
        self,
        backend: SandboxBackend,
        sandbox_config: SandboxConfig,
        pool_config: PoolConfig,
    ) -> None:
        self._backend = backend
        self._sandbox_config = sandbox_config
        self._pool_config = pool_config
        self._warm: list[SandboxInfo] = []
        self._active: dict[str, SandboxInfo] = {}

    async def acquire(self, job_id: str) -> SandboxInfo:
        """Acquire a sandbox for a job, preferring warm pool then on-demand creation."""
        if self._warm:
            info = self._warm.pop(0)
            info.job_id = job_id
            info.state = SandboxState.RUNNING
            info.allocated_at = time.time()
            self._active[info.sandbox_id] = info
            return info
        sandbox_id = f"sb-{job_id}"
        info = await self._backend.create(sandbox_id, self._sandbox_config)
        info.job_id = job_id
        info.state = SandboxState.RUNNING
        info.allocated_at = time.time()
        self._active[info.sandbox_id] = info
        return info

    async def release(self, sandbox_id: str) -> None:
        """Release a sandbox back, destroying it."""
        info = self._active.pop(sandbox_id, None)
        if info is not None:
            await self._backend.destroy(sandbox_id)

    async def fill(self) -> int:
        """Fill the warm pool up to min_size, returning the number created."""
        needed = self._pool_config.min_size - len(self._warm)
        created = 0
        for _ in range(max(0, needed)):
            sandbox_id = f"sb-warm-{ULID()}"
            info = await self._backend.create(sandbox_id, self._sandbox_config)
            self._warm.append(info)
            created += 1
        return created

    async def drain(self) -> int:
        """Destroy all warm sandboxes, returning the number destroyed."""
        count = len(self._warm)
        for info in self._warm:
            await self._backend.destroy(info.sandbox_id)
        self._warm.clear()
        return count

    @property
    def warm_count(self) -> int:
        """Number of pre-allocated sandboxes ready for use."""
        return len(self._warm)

    @property
    def active_count(self) -> int:
        """Number of sandboxes currently assigned to jobs."""
        return len(self._active)

    @property
    def active_sandboxes(self) -> dict[str, SandboxInfo]:
        """Read-only snapshot of sandboxes currently assigned to jobs."""
        return dict(self._active)

    def desired_size(self, peak_concurrent: int) -> int:
        """Calculate desired pool size based on peak concurrency."""
        return min(
            self._pool_config.scale_factor * peak_concurrent,
            self._pool_config.max_size,
        )
