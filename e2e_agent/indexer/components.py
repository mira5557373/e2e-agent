"""React component scanning (spec §4.1)."""

from __future__ import annotations

from pathlib import Path

from e2e_agent.events import EventBus
from e2e_agent.indexer.types import ComponentInfo, FrameworkFingerprint, find_source_dir

_COMPONENT_EXTENSIONS = {".tsx", ".jsx", ".ts", ".js"}
_EXCLUDED_DIRS = {"node_modules", ".next", "__tests__", "__mocks__", "dist", "build", ".git"}
_TYPE_NAMES = {"page": "page", "layout": "layout", "template": "template"}


def extract_components(
    project_root: Path,
    fingerprint: FrameworkFingerprint,
    bus: EventBus | None = None,
) -> list[ComponentInfo]:
    """Scan project for React components and classify by type."""
    components: list[ComponentInfo] = []
    scan_dirs = _find_component_dirs(project_root, fingerprint)

    seen_paths: set[str] = set()
    for scan_dir in scan_dirs:
        for file_path in scan_dir.rglob("*"):
            if not file_path.is_file() or file_path.suffix not in _COMPONENT_EXTENSIONS:
                continue
            if _in_excluded_dir(file_path, project_root):
                continue
            try:
                rel = str(file_path.relative_to(project_root)).replace("\\", "/")
            except ValueError:
                continue
            if rel in seen_paths:
                continue
            seen_paths.add(rel)
            comp_type = _TYPE_NAMES.get(file_path.stem, "component")
            components.append(
                ComponentInfo(name=file_path.stem, file_path=rel, component_type=comp_type)
            )

    return sorted(components, key=lambda c: c.file_path)


def _find_component_dirs(project_root: Path, fingerprint: FrameworkFingerprint) -> list[Path]:
    """Locate directories to scan for components."""
    dirs: list[Path] = []
    for name in ["components", "app", "pages"]:
        d = find_source_dir(project_root, fingerprint, name)
        if d:
            dirs.append(d)
    if fingerprint.src_dir:
        d = project_root / "components"
        if d.is_dir() and d not in dirs:
            dirs.append(d)
    return dirs


def _in_excluded_dir(path: Path, base: Path) -> bool:
    """Check whether the path relative to *base* traverses any excluded directory."""
    try:
        return bool(_EXCLUDED_DIRS & set(path.relative_to(base).parts))
    except ValueError:
        return True
