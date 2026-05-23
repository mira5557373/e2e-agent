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
