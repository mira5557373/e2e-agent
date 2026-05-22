"""Fallback indexer when no known framework is detected (spec §4.1, §12)."""

from __future__ import annotations

from pathlib import Path

from e2e_agent.events import EventBus
from e2e_agent.indexer.types import ComponentInfo, EndpointInfo, RouteInfo

_EXCLUDED_DIRS = {"node_modules", ".next", "dist", "build", ".git", "__pycache__", ".e2e-agent"}
_COMPONENT_EXTENSIONS = {".tsx", ".jsx", ".js", ".ts", ".vue", ".svelte"}


def build_generic_index(
    project_root: Path,
    bus: EventBus | None = None,
) -> tuple[list[RouteInfo], list[EndpointInfo], list[ComponentInfo]]:
    """Build index for a project with no recognized framework.

    Scans HTML files as routes and common component directories for components.
    Endpoints are always empty for the generic fallback.
    """
    routes = _scan_html_routes(project_root)
    components = _scan_generic_components(project_root)
    return routes, [], components


def _scan_html_routes(project_root: Path) -> list[RouteInfo]:
    """Discover routes from static HTML files."""
    routes: list[RouteInfo] = []
    for html_file in project_root.rglob("*.html"):
        if _in_excluded_dir(html_file, project_root):
            continue
        rel = html_file.relative_to(project_root)
        parts = list(rel.parent.parts)
        if html_file.stem == "index":
            path = "/" + "/".join(parts) if parts else "/"
        else:
            parts.append(html_file.stem)
            path = "/" + "/".join(parts)
        routes.append(
            RouteInfo(
                path=path,
                file_path=str(rel).replace("\\", "/"),
            )
        )
    return sorted(routes, key=lambda r: r.path)


def _scan_generic_components(project_root: Path) -> list[ComponentInfo]:
    """Scan common component directories for UI components."""
    components: list[ComponentInfo] = []
    for candidate in ["src/components", "components", "src/views", "views"]:
        comp_dir = project_root / candidate
        if not comp_dir.is_dir():
            continue
        for f in comp_dir.rglob("*"):
            if (
                f.is_file()
                and f.suffix in _COMPONENT_EXTENSIONS
                and not _in_excluded_dir(f, project_root)
            ):
                components.append(
                    ComponentInfo(
                        name=f.stem,
                        file_path=str(f.relative_to(project_root)).replace("\\", "/"),
                    )
                )
    return sorted(components, key=lambda c: c.file_path)


def _in_excluded_dir(path: Path, base: Path) -> bool:
    """Check whether the path relative to *base* traverses any excluded directory."""
    try:
        return bool(_EXCLUDED_DIRS & set(path.relative_to(base).parts))
    except ValueError:
        return True
