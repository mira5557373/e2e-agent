"""FastAPI application factory and lifespan management (spec §9)."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis as AsyncRedis
from starlette.middleware.cors import CORSMiddleware

from e2e_agent.service.auth.csrf import CSRFMiddleware
from e2e_agent.service.auth.rate_limit import RateLimitMiddleware
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.database import create_engine_from_url, create_session_factory
from e2e_agent.service.errors import register_error_handlers
from e2e_agent.service.health import health_router
from e2e_agent.service.middleware import RequestIDMiddleware


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    config: ServiceConfig = app.state.config
    engine = create_engine_from_url(config.database_url, echo=config.debug)
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.redis = AsyncRedis.from_url(config.redis_url)

    if config.single_tenant:
        from e2e_agent.service.auth.single_tenant import ensure_single_tenant_user

        async with app.state.session_factory() as session:
            await ensure_single_tenant_user(session)

    yield
    await app.state.redis.aclose()
    await engine.dispose()


def create_app(config: ServiceConfig) -> FastAPI:
    app = FastAPI(
        title="e2e-agent-service",
        version="0.1.0.dev0",
        lifespan=_lifespan,
    )
    app.state.config = config
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(CSRFMiddleware)
    app.add_middleware(RateLimitMiddleware)
    register_error_handlers(app)
    app.include_router(health_router)

    from e2e_agent.service.routers.projects import project_router

    app.include_router(project_router, prefix="/api")

    from e2e_agent.service.routers.jobs import jobs_router

    app.include_router(jobs_router, prefix="/api")

    from e2e_agent.service.routers.stream import stream_router

    app.include_router(stream_router, prefix="/api")

    from e2e_agent.service.routers.admin import admin_router

    app.include_router(admin_router, prefix="/api")

    from e2e_agent.service.routers.me import me_router

    app.include_router(me_router, prefix="/api")

    from e2e_agent.service.routers.auth_router import auth_router

    app.include_router(auth_router, prefix="/api")

    from e2e_agent.service.routers.editor import editor_router

    app.include_router(editor_router, prefix="/api")

    from e2e_agent.service.routers.screencast import screencast_router

    app.include_router(screencast_router, prefix="/api")

    from e2e_agent.service.routers.templates import template_router

    app.include_router(template_router, prefix="/api")

    from e2e_agent.service.static import mount_frontend

    mount_frontend(app)
    return app


def _create_app_from_env() -> FastAPI:
    config = ServiceConfig(
        database_url=os.environ["DATABASE_URL"],
        secret_key=os.environ["SECRET_KEY"],
    )
    return create_app(config)


def run() -> None:
    import uvicorn

    uvicorn.run(
        "e2e_agent.service.app:_create_app_from_env",
        factory=True,
        host="0.0.0.0",
        port=8000,
    )
