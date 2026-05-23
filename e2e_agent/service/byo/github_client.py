"""GitHub REST API client for BYO runner mode (spec §9.6)."""

from __future__ import annotations

import re
from typing import Protocol, runtime_checkable


@runtime_checkable
class GitHubClient(Protocol):
    """Contract for GitHub API operations needed by BYO runner."""

    async def create_repo_secret(
        self,
        owner: str,
        repo: str,
        secret_name: str,
        secret_value: str,
        pat: str,
    ) -> None: ...

    async def create_pull_request(
        self,
        owner: str,
        repo: str,
        title: str,
        body: str,
        head: str,
        base: str,
        pat: str,
    ) -> dict: ...

    async def get_default_branch(
        self,
        owner: str,
        repo: str,
        pat: str,
    ) -> str: ...


class StubGitHubClient:
    """In-memory stub for testing. Records calls; returns synthetic responses."""

    def __init__(self) -> None:
        self.secrets: list[dict] = []
        self.pull_requests: list[dict] = []
        self._pr_counter = 0

    async def create_repo_secret(
        self,
        owner: str,
        repo: str,
        secret_name: str,
        secret_value: str,
        pat: str,
    ) -> None:
        self.secrets.append({"owner": owner, "repo": repo, "secret_name": secret_name})

    async def create_pull_request(
        self,
        owner: str,
        repo: str,
        title: str,
        body: str,
        head: str,
        base: str,
        pat: str,
    ) -> dict:
        self._pr_counter += 1
        pr = {
            "number": self._pr_counter,
            "url": f"https://github.com/{owner}/{repo}/pull/{self._pr_counter}",
            "title": title,
            "head": head,
            "base": base,
        }
        self.pull_requests.append(pr)
        return pr

    async def get_default_branch(
        self,
        owner: str,
        repo: str,
        pat: str,
    ) -> str:
        return "main"


_HTTPS_RE = re.compile(r"https?://github\.com/([^/]+)/([^/.]+?)(?:\.git)?/?$")
_SSH_RE = re.compile(r"git@github\.com:([^/]+)/([^/.]+?)(?:\.git)?$")


def parse_github_url(git_url: str) -> tuple[str, str]:
    """Extract (owner, repo) from a GitHub HTTPS or SSH URL."""
    for pattern in (_HTTPS_RE, _SSH_RE):
        m = pattern.match(git_url)
        if m:
            return m.group(1), m.group(2)
    raise ValueError(f"Cannot parse GitHub URL: {git_url}")
