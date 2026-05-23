"""BYO runner mode: test execution in user CI with HMAC callbacks (spec §9.6)."""

from __future__ import annotations

from e2e_agent.service.byo.dispatch import byo_dispatch
from e2e_agent.service.byo.github_client import (
    GitHubClient,
    StubGitHubClient,
    parse_github_url,
)
from e2e_agent.service.byo.keys import compute_signature, generate_signing_key
from e2e_agent.service.byo.timeout import expire_stale_byo_jobs
from e2e_agent.service.byo.workflow import generate_workflow

__all__ = [
    "byo_dispatch",
    "compute_signature",
    "expire_stale_byo_jobs",
    "generate_signing_key",
    "generate_workflow",
    "GitHubClient",
    "parse_github_url",
    "StubGitHubClient",
]
