"""Tests for BYO signing key generation (spec §9.6)."""

from __future__ import annotations

import hashlib
import hmac
import time


class TestGenerateSigningKey:
    def test_returns_hex_string(self):
        from e2e_agent.service.byo.keys import generate_signing_key

        key = generate_signing_key()
        assert isinstance(key, str)
        bytes.fromhex(key)

    def test_length_is_64_hex_chars(self):
        from e2e_agent.service.byo.keys import generate_signing_key

        key = generate_signing_key()
        assert len(key) == 64  # 32 bytes = 64 hex chars

    def test_keys_are_unique(self):
        from e2e_agent.service.byo.keys import generate_signing_key

        keys = {generate_signing_key() for _ in range(10)}
        assert len(keys) == 10


class TestComputeSignature:
    def test_produces_valid_format(self):
        from e2e_agent.service.byo.keys import compute_signature

        sig = compute_signature(b'{"status":"passed"}', "aa" * 32)
        assert sig.startswith("t=")
        assert ",v=" in sig

    def test_timestamp_is_recent(self):
        from e2e_agent.service.byo.keys import compute_signature

        before = int(time.time())
        sig = compute_signature(b"body", "bb" * 32)
        after = int(time.time())
        parts = dict(p.split("=", 1) for p in sig.split(","))
        ts = int(parts["t"])
        assert before <= ts <= after

    def test_hmac_is_correct(self):
        from e2e_agent.service.byo.keys import compute_signature

        key = "cc" * 32
        body = b'{"status":"passed"}'
        sig = compute_signature(body, key)
        parts = dict(p.split("=", 1) for p in sig.split(","))
        ts = parts["t"]
        expected = hmac.new(key.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
        assert parts["v"] == expected

    def test_with_explicit_timestamp(self):
        from e2e_agent.service.byo.keys import compute_signature

        sig = compute_signature(b"body", "dd" * 32, timestamp=1700000000)
        assert sig.startswith("t=1700000000,v=")
