"""FastAPI dependency injection functions."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Request
from redis.asyncio import Redis as AsyncRedis
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.config import ServiceConfig


async def get_config(request: Request) -> ServiceConfig:
    return request.app.state.config


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session


async def get_redis(request: Request) -> AsyncRedis:
    return request.app.state.redis
