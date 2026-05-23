"""Tests for PAT envelope encryption vault (spec §11)."""

from __future__ import annotations

import pytest
from cryptography.fernet import InvalidToken

SECRET = "x" * 32


class TestPATVault:
    def test_encrypt_decrypt_roundtrip(self):
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        ct, key_id = vault.encrypt("ghp_abc123def456")
        assert vault.decrypt(ct) == "ghp_abc123def456"
        assert key_id == "v1"

    def test_ciphertext_differs_each_call(self):
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        ct1, _ = vault.encrypt("ghp_abc123")
        ct2, _ = vault.encrypt("ghp_abc123")
        assert ct1 != ct2

    def test_ciphertext_contains_key_id_prefix(self):
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        ct, _ = vault.encrypt("test")
        assert ct.startswith("v1:")

    def test_custom_key_id(self):
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET, key_id="v2")
        ct, key_id = vault.encrypt("ghp_abc")
        assert key_id == "v2"
        assert ct.startswith("v2:")
        assert vault.decrypt(ct) == "ghp_abc"

    def test_wrong_master_key_raises(self):
        from e2e_agent.service.auth.vault import PATVault

        vault_a = PATVault("a" * 32)
        vault_b = PATVault("b" * 32)
        ct, _ = vault_a.encrypt("ghp_secret")
        with pytest.raises(InvalidToken):
            vault_b.decrypt(ct)

    def test_tampered_ciphertext_raises(self):
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        ct, _ = vault.encrypt("ghp_secret")
        tampered = ct[:-5] + "XXXXX"
        with pytest.raises(InvalidToken):
            vault.decrypt(tampered)

    def test_empty_plaintext(self):
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        ct, _ = vault.encrypt("")
        assert vault.decrypt(ct) == ""

    def test_long_plaintext(self):
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        long_token = "ghp_" + "a" * 1000
        ct, _ = vault.encrypt(long_token)
        assert vault.decrypt(ct) == long_token

    def test_key_id_mismatch_raises(self):
        from e2e_agent.service.auth.vault import PATVault

        vault_v1 = PATVault(SECRET, key_id="v1")
        vault_v2 = PATVault(SECRET, key_id="v2")
        ct, _ = vault_v1.encrypt("ghp_secret")
        with pytest.raises(ValueError, match="key_id mismatch"):
            vault_v2.decrypt(ct)

    def test_plaintext_not_in_ciphertext(self):
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(SECRET)
        ct, _ = vault.encrypt("ghp_visible_secret")
        assert "ghp_visible_secret" not in ct
