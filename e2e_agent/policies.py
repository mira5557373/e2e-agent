"""Path, network, and redaction policies attached to RunContext (spec §6.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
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


@dataclass
class NetworkPolicy:
    """Constrains network egress and destructive HTTP semantics (spec §6.2)."""

    base_url: str
    allow_domains: list[str]
    deny_domains: list[str]
    block_external_by_default: bool = True
    dry_run_destructive: bool = False
    destructive_methods: tuple[str, ...] = ("POST", "PUT", "PATCH", "DELETE")
    destructive_path_allowlist: list[str] = field(default_factory=list)

    def is_destructive(self, method: str, path: str) -> bool:
        """True if (method, path) should be stubbed under dry_run_destructive."""
        if not self.dry_run_destructive:
            return False
        if method.upper() not in self.destructive_methods:
            return False
        return path not in self.destructive_path_allowlist

    def is_domain_allowed(self, domain: str) -> bool:
        """Deny rules win; then wildcard matches; then default behavior."""
        if any(self._matches(domain, d) for d in self.deny_domains):
            return False
        if any(self._matches(domain, d) for d in self.allow_domains):
            return True
        return not self.block_external_by_default

    @staticmethod
    def _matches(domain: str, pattern: str) -> bool:
        if pattern.startswith("*."):
            suffix = pattern[1:]   # ".example.com"
            return domain.endswith(suffix) or domain == suffix.lstrip(".")
        return domain == pattern
