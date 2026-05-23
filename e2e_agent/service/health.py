"""Health and readiness endpoints (spec §9.2 operational)."""

from __future__ import annotations

from fastapi import APIRouter

health_router = APIRouter(tags=["health"])


@health_router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@health_router.get("/ready")
async def ready() -> dict[str, str]:
    return {"status": "ready"}
