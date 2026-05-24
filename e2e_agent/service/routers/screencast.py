"""Screencast control endpoint — FPS and viewport adjustment."""

from __future__ import annotations

import json
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from redis.asyncio import Redis as AsyncRedis
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.deps import ActiveUserDep
from e2e_agent.service.deps import get_db, get_redis
from e2e_agent.service.routers.deps import load_user_job

screencast_router = APIRouter(tags=["screencast"])

SCREENCAST_CTRL_PREFIX = "screencast_ctrl:"

DbDep = Annotated[AsyncSession, Depends(get_db)]
RedisDep = Annotated[AsyncRedis, Depends(get_redis)]


class ScreencastConfigRequest(BaseModel):
    fps_level: Literal["high", "medium", "low", "action-only"]
    viewport: Literal["desktop", "mobile"]


class ScreencastConfigResponse(BaseModel):
    status: str


@screencast_router.post("/jobs/{job_id}/screencast")
async def set_screencast_config(
    job_id: uuid.UUID,
    body: ScreencastConfigRequest,
    user: ActiveUserDep,
    db: DbDep,
    redis: RedisDep,
) -> ScreencastConfigResponse:
    """Update screencast FPS and viewport for a running job."""
    await load_user_job(job_id, user, db)
    key = f"{SCREENCAST_CTRL_PREFIX}{job_id}"
    await redis.set(key, json.dumps(body.model_dump()), ex=3600)
    return ScreencastConfigResponse(status="applied")
