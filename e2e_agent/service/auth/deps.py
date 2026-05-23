"""FastAPI auth dependencies — bearer JWT, admin, WebSocket (spec §11)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.tokens import TokenPayload, decode_token
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db
from e2e_agent.service.models import User

_bearer = HTTPBearer(auto_error=True)

BearerDep = Annotated[HTTPAuthorizationCredentials, Depends(_bearer)]
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


async def get_current_user(
    credentials: BearerDep,
    db: DbDep,
    config: ConfigDep,
) -> User:
    """Decode bearer JWT and return the corresponding User row.

    In single-tenant mode, validates against the configured token instead.
    """
    if config.single_tenant and config.single_tenant_token:
        from e2e_agent.service.auth.single_tenant import (
            SINGLE_TENANT_EMAIL,
            validate_single_tenant_token,
        )

        if not validate_single_tenant_token(credentials.credentials, config.single_tenant_token):
            raise HTTPException(status_code=401, detail="invalid single-tenant token")
        result = await db.execute(select(User).where(User.email == SINGLE_TENANT_EMAIL))
        user = result.scalar_one_or_none()
        if user is None:
            raise HTTPException(status_code=401, detail="single-tenant user not bootstrapped")
        return user

    try:
        payload = decode_token(credentials.credentials, config.secret_key)
    except Exception:
        raise HTTPException(status_code=401, detail="invalid or expired token") from None
    if payload.type != "access":
        raise HTTPException(status_code=401, detail="invalid token type")
    result = await db.execute(select(User).where(User.id == uuid.UUID(payload.sub)))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail="user not found")
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


async def require_active_user(
    user: CurrentUserDep,
) -> User:
    """Reject suspended / banned users."""
    if user.status != "active":
        raise HTTPException(status_code=403, detail="account not active")
    return user


ActiveUserDep = Annotated[User, Depends(require_active_user)]


async def require_admin(
    user: ActiveUserDep,
) -> User:
    """Reject non-admin users."""
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="admin access required")
    return user


def ws_authenticate(token: str, job_id: str, secret: str) -> TokenPayload:
    """Validate a WebSocket JWT and check it is scoped to *job_id*."""
    try:
        payload = decode_token(token, secret)
    except Exception:
        raise ValueError("invalid or expired token") from None
    if payload.type != "ws":
        raise ValueError("invalid token type")
    if payload.job_id != job_id:
        raise ValueError("token not scoped to this job")
    return payload
