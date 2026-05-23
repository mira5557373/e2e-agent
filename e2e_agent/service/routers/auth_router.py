"""Auth register/login endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.passwords import hash_password, verify_password
from e2e_agent.service.auth.tokens import create_access_token
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db
from e2e_agent.service.models import User
from e2e_agent.service.routers.schemas import (
    AuthResponse,
    AuthUserResponse,
    LoginRequest,
    RegisterRequest,
)

auth_router = APIRouter(prefix="/auth", tags=["auth"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


@auth_router.post("/register", status_code=201)
async def register(body: RegisterRequest, db: DbDep, config: ConfigDep) -> AuthResponse:
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="email already registered")

    user = User(email=body.email, password_hash=hash_password(body.password))
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(str(user.id), config.secret_key)
    return AuthResponse(
        token=token,
        user=AuthUserResponse(id=str(user.id), email=user.email),
    )


@auth_router.post("/login")
async def login(body: LoginRequest, db: DbDep, config: ConfigDep) -> AuthResponse:
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="invalid credentials")

    token = create_access_token(str(user.id), config.secret_key)
    return AuthResponse(
        token=token,
        user=AuthUserResponse(id=str(user.id), email=user.email),
    )
