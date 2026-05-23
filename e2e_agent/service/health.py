"""Health and readiness endpoints (spec §9.2 operational)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.deps import get_db

health_router = APIRouter(tags=["health"])

DbDep = Annotated[AsyncSession, Depends(get_db)]


@health_router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@health_router.get("/ready")
async def ready(db: DbDep) -> dict[str, str]:
    await db.execute(text("SELECT 1"))
    return {"status": "ready"}
