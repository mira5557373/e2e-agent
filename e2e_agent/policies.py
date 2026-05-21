"""Path, network, and redaction policies attached to RunContext (spec §6.2)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from e2e_agent.exceptions import PathPolicyViolation


@dataclass
class PathPolicy:
    """Constrains where the agent may read, write, and patch (spec §6.2)."""

    project_root: Path
    test_dirs: list[Path]
    patchable_paths: list[Path]
    readable_paths: list[Path]
    deny_symlink_escape: bool = True

    def assert_writable(self, path: Path) -> None:
        """Allowed for fs.write_spec — must resolve under one of test_dirs."""
        self._assert_under(path, self.test_dirs, "writable")

    def assert_patchable(self, path: Path) -> None:
        """Allowed for fs.patch — must resolve under patchable_paths."""
        self._assert_under(path, self.patchable_paths, "patchable")

    def assert_readable(self, path: Path) -> None:
        """Allowed for fs.read / source.read — must resolve under readable_paths."""
        self._assert_under(path, self.readable_paths, "readable")

    def _assert_under(self, path: Path, allowed: list[Path], op: str) -> None:
        resolved = self._resolve_safely(path)
        for root in allowed:
            try:
                resolved.relative_to(root.resolve())
                return
            except ValueError:
                continue
        raise PathPolicyViolation(
            f"path {path!s} (resolved {resolved!s}) is not {op} under {[str(p) for p in allowed]}"
        )

    def _resolve_safely(self, path: Path) -> Path:
        # `.resolve()` follows symlinks AND normalizes `..` traversal.
        # If deny_symlink_escape is True, also verify the resolved path doesn't
        # escape the project root.
        resolved = path.resolve()
        if self.deny_symlink_escape:
            root = self.project_root.resolve()
            try:
                resolved.relative_to(root)
            except ValueError as e:
                raise PathPolicyViolation(
                    f"path {path!s} escapes project root via traversal or symlink"
                ) from e
        return resolved
