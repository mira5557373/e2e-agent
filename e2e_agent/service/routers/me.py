"""User-facing endpoints (spec §9.5)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.deps import ActiveUserDep
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db
from e2e_agent.service.routers.quotas import get_quota_usage
from e2e_agent.service.routers.schemas import QuotaUsageResponse

me_router = APIRouter(prefix="/me", tags=["me"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


@me_router.get("/quotas")
async def get_my_quotas(
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> QuotaUsageResponse:
    usage = await get_quota_usage(db, user.id)
    return QuotaUsageResponse(
        concurrent_jobs=usage["concurrent_jobs"],
        concurrent_limit=config.max_concurrent_jobs_per_user,
        monthly_jobs=usage["monthly_jobs"],
        monthly_limit=config.monthly_job_limit,
        daily_walltime_s=usage["daily_walltime_s"],
        daily_walltime_limit_s=config.daily_walltime_limit_s,
        artifact_storage_bytes=usage["artifact_storage_bytes"],
        artifact_storage_limit_bytes=config.artifact_storage_limit_bytes,
    )
