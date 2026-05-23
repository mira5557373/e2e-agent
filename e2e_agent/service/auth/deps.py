"""FastAPI auth dependencies — bearer JWT, admin, WebSocket (spec §11)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.tokens import decode_token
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
    """Decode bearer JWT and return the corresponding User row."""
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
