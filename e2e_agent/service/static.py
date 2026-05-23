"""Optional static file serving for the frontend SPA."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from starlette.responses import Response
from starlette.staticfiles import StaticFiles


def mount_frontend(app: FastAPI) -> None:
    dist_dir = getattr(app.state.config, "frontend_dist_dir", None)
    if not dist_dir or not os.path.isdir(dist_dir):
        return

    dist = Path(dist_dir).resolve()
    index = dist / "index.html"

    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(dist / "assets")), name="static-assets")

    if index.exists():
        index_html = index.read_text(encoding="utf-8")

        @app.get("/{path:path}", include_in_schema=False)
        async def spa_fallback(path: str) -> Response:
            file = dist / path
            if (
                file.is_file()
                and not path.startswith("api/")
                and file.resolve().is_relative_to(dist)
            ):
                return FileResponse(str(file))
            return HTMLResponse(index_html)
