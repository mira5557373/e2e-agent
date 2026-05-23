"""Sandbox credential decryption and env materialization (spec §9.4 step 4)."""

from __future__ import annotations

from e2e_agent.service.auth.vault import PATVault


def decrypt_project_pat(vault: PATVault, ciphertext: str) -> str:
    """Decrypt an encrypted PAT using the given vault."""
    return vault.decrypt(ciphertext)


def build_sandbox_env(
    vault: PATVault,
    pat_ciphertext: str,
    *,
    extra_env: dict[str, str] | None = None,
) -> dict[str, str]:
    """Build environment dict for sandbox execution.

    Decrypts the PAT and places it as ``GITHUB_PAT``.
    *extra_env* entries are merged but cannot override ``GITHUB_PAT``.
    """
    env: dict[str, str] = {}
    if extra_env:
        env.update(extra_env)
    env["GITHUB_PAT"] = vault.decrypt(pat_ciphertext)
    return env
