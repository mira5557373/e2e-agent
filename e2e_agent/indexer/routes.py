"""Next.js route extraction — App Router and Pages Router (spec §4.1, §12 P1 scope)."""

from __future__ import annotations

import re
from pathlib import Path

from e2e_agent.events import EventBus
from e2e_agent.indexer.types import FrameworkFingerprint, RouteInfo, find_source_dir

_PAGE_FILES = {"page.tsx", "page.jsx", "page.js", "page.ts"}
_LAYOUT_FILES = {"layout.tsx", "layout.jsx", "layout.js", "layout.ts"}
_DYNAMIC_SEGMENT_RE = re.compile(r"\[+\.{0,3}([a-zA-Z_]\w*)\]+")
_PAGE_EXTENSIONS = {".tsx", ".jsx", ".js", ".ts"}
_SKIP_PAGE_FILES = {"_app", "_document", "_error", "_middleware"}


def extract_routes(
    project_root: Path,
    fingerprint: FrameworkFingerprint,
    bus: EventBus | None = None,
) -> list[RouteInfo]:
    """Extract UI routes from a Next.js project.

    Supports App Router (``app/`` directory with ``page.tsx`` convention).
    Pages Router support is added in a follow-up task.
    """
    routes: list[RouteInfo] = []
    if fingerprint.name != "nextjs":
        return routes

    if fingerprint.router in ("app", "app+pages"):
        app_dir = find_source_dir(project_root, fingerprint, "app")
        if app_dir:
            routes.extend(_scan_app_router(app_dir, project_root, bus))

    if fingerprint.router in ("pages", "app+pages"):
        pages_dir = find_source_dir(project_root, fingerprint, "pages")
        if pages_dir:
            routes.extend(_scan_pages_router(pages_dir, project_root, bus))

    return sorted(routes, key=lambda r: r.path)


def _scan_app_router(
    app_dir: Path, project_root: Path, bus: EventBus | None = None
) -> list[RouteInfo]:
    """Walk the ``app/`` tree and collect RouteInfo for each ``page.*`` file."""
    routes: list[RouteInfo] = []
    for file_path in app_dir.rglob("*"):
        if not file_path.is_file() or file_path.name not in _PAGE_FILES:
            continue
        try:
            rel_to_app = file_path.parent.relative_to(app_dir)
        except ValueError:
            continue
        parts = rel_to_app.parts

        # Skip api routes, parallel routes (@slot), private folders (_private), dotfiles
        if any(p.startswith(("@", "_", ".")) or p == "api" for p in parts):
            continue

        # Strip route groups (...) from URL path
        url_parts: list[str] = []
        for part in parts:
            if part.startswith("(") and part.endswith(")"):
                continue
            url_parts.append(part)

        path = "/" + "/".join(url_parts) if url_parts else "/"
        dynamic = _DYNAMIC_SEGMENT_RE.findall(path)
        has_layout = any((file_path.parent / lf).is_file() for lf in _LAYOUT_FILES)

        routes.append(
            RouteInfo(
                path=path,
                file_path=str(file_path.relative_to(project_root)).replace("\\", "/"),
                dynamic_segments=dynamic,
                methods=["GET"],
                has_layout=has_layout,
            )
        )
    return routes


def _scan_pages_router(
    pages_dir: Path, project_root: Path, bus: EventBus | None = None
) -> list[RouteInfo]:
    """Walk the ``pages/`` tree and collect RouteInfo for each page file."""
    routes = []
    for file_path in pages_dir.rglob("*"):
        if not file_path.is_file() or file_path.suffix not in _PAGE_EXTENSIONS:
            continue
        try:
            rel = file_path.relative_to(pages_dir)
        except ValueError:
            continue
        if rel.parts and rel.parts[0] == "api":
            continue
        if file_path.stem in _SKIP_PAGE_FILES:
            continue

        parts = list(rel.parent.parts) + [file_path.stem]
        if parts[-1] == "index":
            parts = parts[:-1]

        path = "/" + "/".join(parts) if parts else "/"
        dynamic = _DYNAMIC_SEGMENT_RE.findall(path)

        routes.append(
            RouteInfo(
                path=path,
                file_path=str(file_path.relative_to(project_root)).replace("\\", "/"),
                dynamic_segments=dynamic,
                methods=["GET"],
                has_layout=False,
            )
        )
    return routes
