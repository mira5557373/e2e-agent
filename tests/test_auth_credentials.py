"""Tests for sandbox credential decryption (spec §9.4 step 4)."""

from __future__ import annotations

import pytest

SECRET = "c" * 32


class TestDecryptProjectPat:
    def test_decrypt_roundtrip(self):
        from e2e_agent.service.auth.credentials import decrypt_project_pat
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        ct, _ = vault.encrypt("ghp_secrettoken123")
        assert decrypt_project_pat(vault, ct) == "ghp_secrettoken123"

    def test_invalid_ciphertext_raises(self):
        from e2e_agent.service.auth.credentials import decrypt_project_pat
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        with pytest.raises(ValueError):
            decrypt_project_pat(vault, "not-valid-ciphertext")


class TestBuildSandboxEnv:
    def test_basic_env(self):
        from e2e_agent.service.auth.credentials import build_sandbox_env
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        ct, _ = vault.encrypt("ghp_abc123")
        env = build_sandbox_env(vault, ct)
        assert env["GITHUB_PAT"] == "ghp_abc123"

    def test_with_extra_env(self):
        from e2e_agent.service.auth.credentials import build_sandbox_env
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        ct, _ = vault.encrypt("ghp_abc123")
        env = build_sandbox_env(vault, ct, extra_env={"E2E_USER_EMAIL": "user@test.com"})
        assert env["GITHUB_PAT"] == "ghp_abc123"
        assert env["E2E_USER_EMAIL"] == "user@test.com"

    def test_extra_env_does_not_override_pat(self):
        from e2e_agent.service.auth.credentials import build_sandbox_env
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        ct, _ = vault.encrypt("ghp_real")
        env = build_sandbox_env(vault, ct, extra_env={"GITHUB_PAT": "ghp_fake"})
        assert env["GITHUB_PAT"] == "ghp_real"

    def test_empty_extra_env(self):
        from e2e_agent.service.auth.credentials import build_sandbox_env
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        ct, _ = vault.encrypt("ghp_abc")
        env = build_sandbox_env(vault, ct, extra_env={})
        assert env == {"GITHUB_PAT": "ghp_abc"}
