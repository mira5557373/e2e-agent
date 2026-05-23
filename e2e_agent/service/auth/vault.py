"""PAT envelope encryption using HKDF + Fernet (spec §11)."""

from __future__ import annotations

import base64

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_SALT = b"e2e-agent-pat-vault"
_INFO = b"pat-encryption"


class PATVault:
    """Envelope-encrypts PAT tokens with HKDF-derived master key."""

    def __init__(self, master_secret: str, *, key_id: str = "v1") -> None:
        self._key_id = key_id
        derived = HKDF(
            algorithm=SHA256(),
            length=32,
            salt=_SALT,
            info=_INFO,
        ).derive(master_secret.encode())
        self._master = Fernet(base64.urlsafe_b64encode(derived))

    @property
    def key_id(self) -> str:
        return self._key_id

    def encrypt(self, plaintext: str) -> tuple[str, str]:
        """Encrypt *plaintext* with a fresh DEK, return ``(ciphertext, key_id)``."""
        dek = Fernet.generate_key()
        encrypted_data = Fernet(dek).encrypt(plaintext.encode()).decode()
        encrypted_dek = self._master.encrypt(dek).decode()
        ct = f"{self._key_id}:{encrypted_dek}:{encrypted_data}"
        return ct, self._key_id

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt *ciphertext* produced by :meth:`encrypt`."""
        ct_key_id, encrypted_dek, encrypted_data = ciphertext.split(":", 2)
        if ct_key_id != self._key_id:
            raise ValueError(f"key_id mismatch: expected {self._key_id!r}, got {ct_key_id!r}")
        dek = self._master.decrypt(encrypted_dek.encode())
        return Fernet(dek).decrypt(encrypted_data.encode()).decode()
