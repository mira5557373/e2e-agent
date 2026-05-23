"""CheckpointWriter protocol and NullCheckpointWriter (spec §4.2)."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

__all__ = ["CheckpointWriter", "NullCheckpointWriter"]


@runtime_checkable
class CheckpointWriter(Protocol):
    """Protocol for resumable job state persistence."""

    async def save(self, job_id: str, state: dict[str, Any]) -> None: ...

    async def load(self, job_id: str) -> dict[str, Any] | None: ...

    async def clear(self, job_id: str) -> None: ...


class NullCheckpointWriter:
    """No-op checkpoint writer for non-resumable runs (P1 default)."""

    async def save(self, job_id: str, state: dict[str, Any]) -> None:
        pass

    async def load(self, job_id: str) -> dict[str, Any] | None:
        return None

    async def clear(self, job_id: str) -> None:
        pass
