"""FastAPI exception handlers mapping e2e_agent errors to HTTP responses."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from e2e_agent.exceptions import ConfigError, E2eAgentError, ServiceError


async def _service_error_handler(request: Request, exc: ServiceError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": str(exc), "type": type(exc).__name__},
    )


async def _config_error_handler(request: Request, exc: ConfigError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"error": str(exc), "type": "ConfigError"},
    )


async def _e2e_agent_error_handler(
    request: Request, exc: E2eAgentError
) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"error": str(exc), "type": type(exc).__name__},
    )


async def _validation_error_handler(
    request: Request, exc: ValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"error": str(exc), "type": "ValidationError"},
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ServiceError, _service_error_handler)
    app.add_exception_handler(ConfigError, _config_error_handler)
    app.add_exception_handler(E2eAgentError, _e2e_agent_error_handler)
    app.add_exception_handler(ValidationError, _validation_error_handler)
