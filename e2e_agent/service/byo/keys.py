"""HMAC signing key generation for BYO runner callbacks (spec §9.6)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time


def generate_signing_key() -> str:
    """Generate a 256-bit (32-byte) hex signing key for HMAC-SHA256."""
    return secrets.token_hex(32)


def compute_signature(body: bytes, key: str, *, timestamp: int | None = None) -> str:
    """Compute ``X-E2E-Agent-Signature`` header value.

    Format: ``t=<unix_ts>,v=<hex_hmac>``
    """
    ts = timestamp if timestamp is not None else int(time.time())
    mac = hmac.new(key.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v={mac}"
