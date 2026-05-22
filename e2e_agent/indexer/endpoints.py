"""Next.js API endpoint extraction (spec §4.1)."""

from __future__ import annotations

import re
from pathlib import Path

from e2e_agent.events import EventBus, IndexerWarning
from e2e_agent.indexer.types import EndpointInfo, FrameworkFingerprint, find_source_dir

_ROUTE_FILES = {"route.ts", "route.tsx", "route.js", "route.jsx"}
_API_EXTENSIONS = {".ts", ".tsx", ".js", ".jsx"}
_HTTP_METHODS = {"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"}
_NAMED_EXPORT_RE = re.compile(
    r"export\s+(?:async\s+)?function\s+(" + "|".join(_HTTP_METHODS) + r")\b"
)


def extract_endpoints(
    project_root: Path,
    fingerprint: FrameworkFingerprint,
    bus: EventBus | None = None,
) -> list[EndpointInfo]:
    """Extract API endpoints from a Next.js project.

    For App Router, scans ``app/api/`` for ``route.ts`` files and parses
    exported HTTP method functions (GET, POST, etc.).  For Pages Router,
    scans ``pages/api/`` and marks all endpoints as method ``ALL`` (since
    Pages Router handlers check ``req.method`` at runtime).
    """
    endpoints: list[EndpointInfo] = []
    if fingerprint.name != "nextjs":
        return endpoints

    if fingerprint.router in ("app", "app+pages"):
        app_dir = find_source_dir(project_root, fingerprint, "app")
        if app_dir:
            api_dir = app_dir / "api"
            if api_dir.is_dir():
                endpoints.extend(_scan_app_api(api_dir, app_dir, project_root, bus))

    if fingerprint.router in ("pages", "app+pages"):
        pages_dir = find_source_dir(project_root, fingerprint, "pages")
        if pages_dir:
            api_dir = pages_dir / "api"
            if api_dir.is_dir():
                endpoints.extend(_scan_pages_api(api_dir, pages_dir, project_root, bus))

    return sorted(endpoints, key=lambda e: e.path)


def _scan_app_api(
    api_dir: Path, app_dir: Path, project_root: Path, bus: EventBus | None
) -> list[EndpointInfo]:
    results: list[EndpointInfo] = []
    for file_path in api_dir.rglob("*"):
        if not file_path.is_file() or file_path.name not in _ROUTE_FILES:
            continue
        rel_to_app = file_path.parent.relative_to(app_dir)
        path = "/" + "/".join(rel_to_app.parts)
        try:
            content = file_path.read_text(encoding="utf-8")
            methods = sorted(set(_NAMED_EXPORT_RE.findall(content)))
        except OSError as exc:
            if bus:
                _emit_warning(bus, str(file_path.relative_to(project_root)), str(exc))
            continue
        if not methods:
            methods = ["GET"]
        results.append(
            EndpointInfo(
                path=path,
                file_path=str(file_path.relative_to(project_root)).replace("\\", "/"),
                methods=methods,
            )
        )
    return results


def _scan_pages_api(
    api_dir: Path, pages_dir: Path, project_root: Path, bus: EventBus | None
) -> list[EndpointInfo]:
    results: list[EndpointInfo] = []
    for file_path in api_dir.rglob("*"):
        if not file_path.is_file() or file_path.suffix not in _API_EXTENSIONS:
            continue
        rel = file_path.relative_to(pages_dir)
        parts = list(rel.parent.parts) + [file_path.stem]
        if parts[-1] == "index":
            parts = parts[:-1]
        path = "/" + "/".join(parts)
        results.append(
            EndpointInfo(
                path=path,
                file_path=str(file_path.relative_to(project_root)).replace("\\", "/"),
                methods=["ALL"],
            )
        )
    return results


def _emit_warning(bus: EventBus, file: str, reason: str) -> None:
    bus.emit(
        IndexerWarning(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
            file=file,
            reason=reason,
        )
    )
