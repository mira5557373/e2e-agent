"""Tests for password hashing (spec §11)."""


def test_argon2_importable():
    from argon2 import PasswordHasher

    assert PasswordHasher is not None


def test_pyjwt_importable():
    import jwt

    assert hasattr(jwt, "encode")


def test_cryptography_importable():
    from cryptography.fernet import Fernet

    assert Fernet.generate_key() is not None


class TestPasswordHashing:
    def test_hash_returns_argon2id_string(self):
        from e2e_agent.service.auth.passwords import hash_password

        h = hash_password("secret123")
        assert h.startswith("$argon2id$")

    def test_verify_correct_password(self):
        from e2e_agent.service.auth.passwords import hash_password, verify_password

        h = hash_password("secret123")
        assert verify_password("secret123", h) is True

    def test_verify_wrong_password(self):
        from e2e_agent.service.auth.passwords import hash_password, verify_password

        h = hash_password("secret123")
        assert verify_password("wrong", h) is False

    def test_hash_unique_per_call(self):
        from e2e_agent.service.auth.passwords import hash_password

        h1 = hash_password("same")
        h2 = hash_password("same")
        assert h1 != h2

    def test_empty_password_hashes(self):
        from e2e_agent.service.auth.passwords import hash_password, verify_password

        h = hash_password("")
        assert verify_password("", h) is True
        assert verify_password("notempty", h) is False
