"""Template CRUD endpoints (spec §10.9)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.deps import ActiveUserDep
from e2e_agent.service.auth.vault import PATVault
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db
from e2e_agent.service.models import PAT, Project, ProjectTemplate
from e2e_agent.service.routers.schemas import (
    ProjectResponse,
    TemplateCreateProjectRequest,
    TemplateCreateRequest,
    TemplateListResponse,
    TemplateResponse,
    project_response_from_model,
)

template_router = APIRouter(tags=["templates"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


def _template_response(t: ProjectTemplate) -> TemplateResponse:
    return TemplateResponse(
        id=str(t.id),
        name=t.name,
        git_url=t.git_url,
        base_url=t.base_url,
        runner_mode=t.runner_mode,
        network_policy=t.network_policy,
        redaction_policy=t.redaction_policy,
        created_at=t.created_at.isoformat(),
    )


@template_router.post("/templates", status_code=201)
async def create_template(
    body: TemplateCreateRequest,
    user: ActiveUserDep,
    db: DbDep,
) -> TemplateResponse:
    template = ProjectTemplate(
        user_id=user.id,
        name=body.name,
        git_url=body.git_url,
        base_url=body.base_url,
        runner_mode=body.runner_mode,
        network_policy=body.network_policy,
        redaction_policy=body.redaction_policy,
    )
    db.add(template)
    await db.commit()
    await db.refresh(template)
    return _template_response(template)


@template_router.get("/templates")
async def list_templates(
    user: ActiveUserDep,
    db: DbDep,
) -> TemplateListResponse:
    stmt = (
        select(ProjectTemplate)
        .where(ProjectTemplate.user_id == user.id)
        .order_by(ProjectTemplate.created_at.desc())
    )
    result = await db.execute(stmt)
    templates = result.scalars().all()
    return TemplateListResponse(
        templates=[_template_response(t) for t in templates],
        total=len(templates),
    )


@template_router.delete("/templates/{template_id}")
async def delete_template(
    template_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> dict:
    template = await db.get(ProjectTemplate, template_id)
    if template is None or template.user_id != user.id:
        raise HTTPException(status_code=404, detail="template not found")
    await db.delete(template)
    await db.commit()
    return {"status": "deleted"}


@template_router.post("/templates/{template_id}/create-project", status_code=201)
async def create_project_from_template(
    template_id: uuid.UUID,
    body: TemplateCreateProjectRequest,
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> ProjectResponse:
    template = await db.get(ProjectTemplate, template_id)
    if template is None or template.user_id != user.id:
        raise HTTPException(status_code=404, detail="template not found")
    project = Project(
        user_id=user.id,
        git_url=template.git_url,
        base_url=template.base_url,
        runner_mode=template.runner_mode,
        network_policy=template.network_policy,
        redaction_policy=template.redaction_policy,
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
