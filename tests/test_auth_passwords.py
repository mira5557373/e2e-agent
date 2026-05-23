"""Tests for password hashing (spec §11)."""

from __future__ import annotations


def test_argon2_importable():
    from argon2 import PasswordHasher

    assert PasswordHasher is not None


def test_pyjwt_importable():
    import jwt

    assert hasattr(jwt, "encode")


def test_cryptography_importable():
    from cryptography.fernet import Fernet

    assert Fernet.generate_key() is not None
