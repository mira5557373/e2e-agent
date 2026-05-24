# e2e_agent/service/routers/jobs.py
"""Job lifecycle endpoints (spec §9.2)."""

from __future__ import annotations

import hashlib
import hmac as _hmac
import json
import time
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from ulid import ULID

from e2e_agent.service.auth.deps import ActiveUserDep
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db, get_redis
from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import ArtifactMeta, EventRow, Job
from e2e_agent.service.routers.deps import load_user_job
from e2e_agent.service.routers.schemas import (
    ArtifactItemResponse,
    ArtifactListResponse,
    CancelResponse,
    DiffResponse,
    EventListResponse,
    EventResponse,
    FeedbackRequest,
    FileAtResponse,
    JobResponse,
    PRResponse,
    ResumeResponse,
    job_response_from_model,
)

jobs_router = APIRouter(tags=["jobs"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]
RedisDep = Annotated[object, Depends(get_redis)]


@jobs_router.get("/jobs/{job_id}")
async def get_job(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> JobResponse:
    job, _ = await load_user_job(job_id, user, db)
    return job_response_from_model(job)


@jobs_router.get("/jobs/{job_id}/events")
async def get_events(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
    since: int = 0,
    limit: int = 500,
) -> EventListResponse:
    job, _ = await load_user_job(job_id, user, db)
    from e2e_agent.service.routers.quotas import EVENTS_PAGE_LIMIT

    capped = min(limit, EVENTS_PAGE_LIMIT)
    stmt = (
        select(EventRow)
        .where(EventRow.job_id == job.id, EventRow.seq > since)
        .order_by(EventRow.seq)
        .limit(capped)
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()
    return EventListResponse(
        events=[
            EventResponse(
                event_id=row.event_id,
                seq=row.seq,
                type=row.type,
                parent_event_id=row.parent_event_id,
                payload=row.payload_json,
                created_at=row.created_at.isoformat(),
            )
            for row in rows
        ]
    )


@jobs_router.post("/jobs/{job_id}/cancel")
async def cancel_job(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
    redis: RedisDep,
) -> CancelResponse:
    job, _ = await load_user_job(job_id, user, db)
    if job.status not in (JobStatus.QUEUED, JobStatus.RUNNING):
        raise HTTPException(status_code=409, detail="job cannot be cancelled")
    from e2e_agent.service.workers.cancel import request_cancel

    await request_cancel(redis, str(job.id))
    job.status = JobStatus.CANCELLED
    job.completed_at = datetime.now(UTC)
    await db.commit()
    return CancelResponse(status="cancelled")


@jobs_router.post("/jobs/{job_id}/resume")
async def resume_job(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> ResumeResponse:
    job, _ = await load_user_job(job_id, user, db)
    if job.status != JobStatus.AWAITING_FEEDBACK:
        raise HTTPException(status_code=409, detail="job is not awaiting feedback")
    job.status = JobStatus.RUNNING
    await db.commit()
    return ResumeResponse(status="resumed")


@jobs_router.post("/jobs/{job_id}/restart", status_code=201)
async def restart_job(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> JobResponse:
    job, project = await load_user_job(job_id, user, db)
    terminal = (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED)
    if job.status not in terminal:
        raise HTTPException(status_code=409, detail="only terminal jobs can be restarted")
    new_job = Job(
        project_id=project.id,
        mode=job.mode,
        prompt=job.prompt,
        scope=job.scope,
        force_rerun=True,
    )
    if project.runner_mode == "byo":
        from e2e_agent.service.byo.keys import generate_signing_key

        new_job.feedback_signing_key = generate_signing_key()
    db.add(new_job)
    await db.commit()
    await db.refresh(new_job)

    from e2e_agent.service.workers.actors import dispatch_job

    dispatch_job.send(str(new_job.id))
    return job_response_from_model(new_job)


@jobs_router.post("/jobs/{job_id}/pr")
async def create_pr(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> PRResponse:
    job, _ = await load_user_job(job_id, user, db)
    if job.status not in (JobStatus.COMPLETED, JobStatus.FAILED):
        raise HTTPException(status_code=409, detail="job not in terminal state")
    stmt = select(EventRow).where(
        EventRow.job_id == job.id,
        EventRow.type == "PullRequestOpened",
    )
    result = await db.execute(stmt)
    existing = result.scalar_one_or_none()
    if existing is not None:
        payload = existing.payload_json or {}
        return PRResponse(
            url=payload.get("url"),
            number=payload.get("number"),
            status="already_exists",
        )
    return PRResponse(status="pending")


@jobs_router.post("/jobs/{job_id}/feedback")
async def submit_feedback(
    request: Request,
    job_id: uuid.UUID,
    db: DbDep,
) -> dict:
    body = await request.body()
    signature = request.headers.get("X-E2E-Agent-Signature")
    if not signature:
        raise HTTPException(status_code=401, detail="missing signature")
    job = await db.get(Job, job_id)
    if job is None or not job.feedback_signing_key:
        raise HTTPException(status_code=404, detail="job not found")
    if not _verify_hmac(body, signature, job.feedback_signing_key.encode()):
        raise HTTPException(status_code=401, detail="invalid signature")
    payload = FeedbackRequest.model_validate_json(body)
    if payload.status == "passed":
        job.status = JobStatus.COMPLETED
    else:
        job.status = JobStatus.AWAITING_FEEDBACK
    job.completed_at = datetime.now(UTC)

    max_seq_result = await db.execute(
        select(func.coalesce(func.max(EventRow.seq), 0)).where(EventRow.job_id == job.id)
    )
    next_seq = max_seq_result.scalar() + 1

    event_row = EventRow(
        job_id=job.id,
        seq=next_seq,
        event_id=str(ULID()),
        type="FeedbackReceived",
        payload_json={
            "feedback_status": payload.status,
            "has_report": payload.report is not None,
        },
    )
    db.add(event_row)

    if payload.status == "passed":
        next_seq += 1
        completed_row = EventRow(
            job_id=job.id,
            seq=next_seq,
            event_id=str(ULID()),
            type="JobCompleted",
            payload_json={},
        )
        db.add(completed_row)

    await db.commit()

    redis = request.app.state.redis
    await redis.publish(
        f"events:{job_id}",
        json.dumps({"type": "FeedbackReceived", "feedback_status": payload.status}),
    )

    return {"status": "accepted"}


def _verify_hmac(body: bytes, signature: str, key: bytes, max_age: int = 600) -> bool:
    try:
        parts = dict(p.split("=", 1) for p in signature.split(","))
        ts = int(parts["t"])
        sig = parts["v"]
    except (KeyError, ValueError):
        return False
    if time.time() - ts > max_age:
        return False
    expected = _hmac.new(key, f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return _hmac.compare_digest(sig, expected)


@jobs_router.get("/jobs/{job_id}/artifacts")
async def list_artifacts(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> ArtifactListResponse:
    job, _ = await load_user_job(job_id, user, db)
    stmt = select(ArtifactMeta).where(ArtifactMeta.job_id == job.id)
    result = await db.execute(stmt)
    artifacts = result.scalars().all()
    items = [
        ArtifactItemResponse(
            id=str(a.id),
            kind=a.kind,
            size_bytes=a.size_bytes,
            content_type=a.content_type,
            url=_generate_signed_url(config, a.s3_key),
        )
        for a in artifacts
    ]
    return ArtifactListResponse(artifacts=items)


@jobs_router.get("/jobs/{job_id}/diff")
async def get_diff(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> DiffResponse:
    job, _ = await load_user_job(job_id, user, db)
    stmt = select(ArtifactMeta).where(
        ArtifactMeta.job_id == job.id,
        ArtifactMeta.kind == "diff_content",
    )
    result = await db.execute(stmt)
    artifact = result.scalar_one_or_none()
    if artifact is None:
        raise HTTPException(status_code=404, detail="no diff available")
    url = _generate_signed_url(config, artifact.s3_key)
    return DiffResponse(
        path=artifact.s3_key,
        original=None,
        modified=url,
        is_repair=job.mode == "repair",
    )


@jobs_router.get("/jobs/{job_id}/file-at")
async def get_file_at(
    job_id: uuid.UUID,
    seq: int,
    user: ActiveUserDep,
    db: DbDep,
) -> FileAtResponse:
    job, _ = await load_user_job(job_id, user, db)
    file_stmt = (
        select(EventRow)
        .where(
            EventRow.job_id == job.id,
            EventRow.seq <= seq,
            EventRow.type.in_(["DraftCompleted", "FilePatched"]),
        )
        .order_by(EventRow.seq.desc())
        .limit(1)
    )
    file_result = await db.execute(file_stmt)
    file_event = file_result.scalar_one_or_none()
    if file_event is None:
        raise HTTPException(status_code=404, detail="no file state at this point")

    payload = file_event.payload_json or {}
    path = payload.get("path", "")

    return FileAtResponse(
        path=path,
        event_seq=file_event.seq,
        event_type=file_event.type,
    )


@jobs_router.get("/jobs/{job_id}/artifacts/{name}")
async def get_artifact(
    job_id: uuid.UUID,
    name: str,
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> RedirectResponse:
    job, _ = await load_user_job(job_id, user, db)
    stmt = select(ArtifactMeta).where(
        ArtifactMeta.job_id == job.id,
        ArtifactMeta.kind == name,
    )
    result = await db.execute(stmt)
    artifact = result.scalar_one_or_none()
    if artifact is None:
        raise HTTPException(status_code=404, detail="artifact not found")
    url = _generate_signed_url(config, artifact.s3_key)
    return RedirectResponse(url=url, status_code=307)


def _generate_signed_url(config: ServiceConfig, s3_key: str, ttl: int = 900) -> str:
    return f"https://{config.s3_bucket}.s3.{config.s3_region}.amazonaws.com/{s3_key}?ttl={ttl}"
