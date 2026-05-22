"""Framework + monorepo detection from package.json, config files, directory structure."""

from __future__ import annotations

import json
import re
from pathlib import Path

from e2e_agent.indexer.types import FrameworkFingerprint

_VERSION_PREFIX_RE = re.compile(r"^[\^~>=<\s]+")

_KNOWN_CONFIG_FILES = [
    "next.config.js",
    "next.config.ts",
    "next.config.mjs",
    "tsconfig.json",
    "jsconfig.json",
    "tailwind.config.js",
    "tailwind.config.ts",
    "postcss.config.js",
    "postcss.config.mjs",
]


def detect_framework(project_root: Path) -> FrameworkFingerprint:
    """Detect the web framework used in *project_root* by inspecting package.json."""
    pkg = _read_package_json(project_root)
    if pkg is None:
        return FrameworkFingerprint(name="generic")

    all_deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
    config_files = _find_config_files(project_root)
    typescript = "typescript" in all_deps or (project_root / "tsconfig.json").is_file()
    src_dir = (project_root / "src").is_dir()

    if "next" in all_deps:
        raw_version = all_deps["next"]
        version = _VERSION_PREFIX_RE.sub("", raw_version).split(",")[0].strip() or None
        router = _detect_nextjs_router(project_root, src_dir)
        return FrameworkFingerprint(
            name="nextjs",
            version=version,
            router=router,
            typescript=typescript,
            src_dir=src_dir,
            dependencies=all_deps,
            config_files=config_files,
        )

    return FrameworkFingerprint(
        name="generic",
        typescript=typescript,
        src_dir=src_dir,
        dependencies=all_deps,
        config_files=config_files,
    )


def _read_package_json(project_root: Path) -> dict | None:
    """Return parsed package.json or *None* on missing / malformed file."""
    pkg_path = project_root / "package.json"
    if not pkg_path.is_file():
        return None
    try:
        return json.loads(pkg_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def _find_config_files(project_root: Path) -> list[str]:
    """Return names of known config files present in *project_root*."""
    return [name for name in _KNOWN_CONFIG_FILES if (project_root / name).is_file()]


def _detect_nextjs_router(project_root: Path, src_dir: bool) -> str:
    """Determine Next.js router type from directory layout."""
    candidates = [project_root / "src", project_root] if src_dir else [project_root]
    has_app = any((c / "app").is_dir() for c in candidates)
    has_pages = any((c / "pages").is_dir() for c in candidates)
    if has_app and has_pages:
        return "app+pages"
    if has_app:
        return "app"
    if has_pages:
        return "pages"
    return "app"
