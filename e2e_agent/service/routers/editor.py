# e2e_agent/service/routers/editor.py
"""Editor support endpoints — ws-token, file content, hints (P4-M1 spec §10.1)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.deps import ActiveUserDep
from e2e_agent.service.auth.tokens import create_ws_token
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db
from e2e_agent.service.routers.deps import load_user_job

editor_router = APIRouter(tags=["editor"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


# --- Pydantic schemas ---


class WsTokenResponse(BaseModel):
    token: str


class FileContentResponse(BaseModel):
    path: str
    content: str
    language: str


class HintsRequest(BaseModel):
    hints: list[str]

    @field_validator("hints")
    @classmethod
    def hints_non_empty(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("hints must not be empty")
        return v


class HintsResponse(BaseModel):
    status: str


# --- Endpoints ---


@editor_router.post("/jobs/{job_id}/ws-token")
async def create_editor_ws_token(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> WsTokenResponse:
    """Issue a short-lived WebSocket JWT scoped to a specific job."""
    job, _ = await load_user_job(job_id, user, db)
    token = create_ws_token(str(user.id), str(job.id), config.secret_key)
    return WsTokenResponse(token=token)


@editor_router.get("/jobs/{job_id}/files/{file_path:path}")
async def get_file_content(
    job_id: uuid.UUID,
    file_path: str,
    user: ActiveUserDep,
    db: DbDep,
) -> FileContentResponse:
    """Serve sandbox file content (stub — returns 404 until sandbox proxy is wired)."""
    job, _ = await load_user_job(job_id, user, db)
    if not job.sandbox_id:
        raise HTTPException(status_code=404, detail="no active sandbox")
    raise HTTPException(status_code=404, detail="sandbox file proxy not wired")


@editor_router.post("/jobs/{job_id}/hints")
async def submit_hints(
    job_id: uuid.UUID,
    body: HintsRequest,
    user: ActiveUserDep,
    db: DbDep,
) -> HintsResponse:
    """Accept an array of hints for the running job."""
    await load_user_job(job_id, user, db)
    return HintsResponse(status="accepted")
