# e2e_agent/service/routers/projects.py
"""Project and job creation endpoints (spec §9.2)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.audit import log_action
from e2e_agent.service.auth.deps import ActiveUserDep
from e2e_agent.service.auth.vault import PATVault
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db
from e2e_agent.service.models import PAT, Job, Project
from e2e_agent.service.routers.deps import load_user_project
from e2e_agent.service.routers.quotas import (
    check_artifact_storage,
    check_concurrent_jobs,
    check_daily_walltime,
    check_monthly_jobs,
)
from e2e_agent.service.routers.schemas import (
    JobCreateRequest,
    JobListResponse,
    JobResponse,
    ProjectCreateRequest,
    ProjectListResponse,
    ProjectResponse,
    job_response_from_model,
    project_response_from_model,
)

project_router = APIRouter(tags=["projects"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


@project_router.post("/projects", status_code=201)
async def create_project(
    body: ProjectCreateRequest,
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> ProjectResponse:
    existing = await db.execute(
        select(Project).where(Project.user_id == user.id, Project.git_url == body.git_url)
    )
    project = existing.scalar_one_or_none()
    if project is not None:
        return project_response_from_model(project)

    project = Project(
        user_id=user.id,
        git_url=body.git_url,
        base_url=body.base_url,
        runner_mode=body.runner_mode,
    )
    db.add(project)
    await db.flush()

    vault = PATVault(config.secret_key)
    ciphertext, key_id = vault.encrypt(body.pat)
    pat = PAT(
        user_id=user.id,
        project_id=project.id,
        ciphertext=ciphertext,
        key_id=key_id,
    )
    db.add(pat)
    await db.commit()
    await db.refresh(project)
    return project_response_from_model(project)


@project_router.post("/projects/{project_id}/jobs", status_code=201)
async def create_job(
    project_id: uuid.UUID,
    body: JobCreateRequest,
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> JobResponse:
    project = await db.get(Project, project_id)
    if project is None or project.user_id != user.id:
        raise HTTPException(status_code=404, detail="project not found")

    if not await check_concurrent_jobs(db, user.id, config.max_concurrent_jobs_per_user):
        await log_action(
            db, actor_id=user.id, action="quota_concurrent_blocked", target_id=str(project_id)
        )
        await db.commit()
        raise HTTPException(status_code=429, detail="concurrent job limit reached")
    if not await check_monthly_jobs(db, user.id, config.monthly_job_limit):
        await log_action(
            db, actor_id=user.id, action="quota_monthly_blocked", target_id=str(project_id)
        )
        await db.commit()
        raise HTTPException(status_code=429, detail="monthly job limit reached")
    if not await check_daily_walltime(db, user.id, config.daily_walltime_limit_s):
        await log_action(
            db, actor_id=user.id, action="quota_walltime_blocked", target_id=str(project_id)
        )
        await db.commit()
        raise HTTPException(status_code=429, detail="daily walltime limit reached")
    if not await check_artifact_storage(db, user.id, config.artifact_storage_limit_bytes):
        await log_action(
            db, actor_id=user.id, action="quota_storage_blocked", target_id=str(project_id)
        )
        await db.commit()
        raise HTTPException(status_code=429, detail="artifact storage limit reached")

    job = Job(
        project_id=project.id,
        mode=body.mode,
        prompt=body.prompt,
        scope=body.scope,
        force_rerun=body.force_rerun,
    )
    if project.runner_mode == "byo":
        from e2e_agent.service.byo.keys import generate_signing_key

        job.feedback_signing_key = generate_signing_key()
    db.add(job)
    await db.commit()
    await db.refresh(job)

    from e2e_agent.service.workers.actors import dispatch_job

    dispatch_job.send(str(job.id))
    return job_response_from_model(job)


@project_router.get("/projects")
async def list_projects(
    user: ActiveUserDep,
    db: DbDep,
) -> ProjectListResponse:
    result = await db.execute(
        select(Project).where(Project.user_id == user.id).order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    return ProjectListResponse(
        projects=[project_response_from_model(p) for p in projects],
        total=len(projects),
    )


@project_router.get("/projects/{project_id}")
async def get_project(
    project_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> ProjectResponse:
    project = await load_user_project(project_id, user, db)
    return project_response_from_model(project)


@project_router.get("/projects/{project_id}/jobs")
async def list_project_jobs(
    project_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> JobListResponse:
    project = await load_user_project(project_id, user, db)
    result = await db.execute(
        select(Job).where(Job.project_id == project.id).order_by(Job.created_at.desc())
    )
    jobs = result.scalars().all()
    return JobListResponse(
        jobs=[job_response_from_model(j) for j in jobs],
        total=len(jobs),
    )
