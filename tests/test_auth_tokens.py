"""Tests for JWT token creation and validation (spec §11)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt as pyjwt
import pytest

SECRET = "a" * 32


class TestAccessTokens:
    def test_create_returns_string(self):
        from e2e_agent.service.auth.tokens import create_access_token

        token = create_access_token("user-123", SECRET)
        assert isinstance(token, str)
        assert len(token) > 0

    def test_decode_roundtrip(self):
        from e2e_agent.service.auth.tokens import create_access_token, decode_token

        token = create_access_token("user-123", SECRET)
        payload = decode_token(token, SECRET)
        assert payload.sub == "user-123"
        assert payload.type == "access"
        assert payload.job_id is None

    def test_decode_has_jti(self):
        from e2e_agent.service.auth.tokens import create_access_token, decode_token

        token = create_access_token("user-123", SECRET)
        payload = decode_token(token, SECRET)
        assert payload.jti is not None
        assert len(payload.jti) > 0

    def test_jti_unique_per_token(self):
        from e2e_agent.service.auth.tokens import create_access_token, decode_token

        t1 = create_access_token("user-123", SECRET)
        t2 = create_access_token("user-123", SECRET)
        p1 = decode_token(t1, SECRET)
        p2 = decode_token(t2, SECRET)
        assert p1.jti != p2.jti

    def test_decode_expired_raises(self):
        from e2e_agent.service.auth.tokens import create_access_token, decode_token

        token = create_access_token("user-123", SECRET, expires_delta=timedelta(seconds=-1))
        with pytest.raises(pyjwt.ExpiredSignatureError):
            decode_token(token, SECRET)

    def test_decode_wrong_secret_raises(self):
        from e2e_agent.service.auth.tokens import create_access_token, decode_token

        token = create_access_token("user-123", SECRET)
        with pytest.raises(pyjwt.InvalidSignatureError):
            decode_token(token, "b" * 32)

    def test_default_expiry_within_one_hour(self):
        from e2e_agent.service.auth.tokens import create_access_token, decode_token

        token = create_access_token("user-123", SECRET)
        payload = decode_token(token, SECRET)
        delta = payload.exp - datetime.now(UTC)
        assert 3540 < delta.total_seconds() <= 3660

    def test_custom_expiry(self):
        from e2e_agent.service.auth.tokens import create_access_token, decode_token

        token = create_access_token("user-123", SECRET, expires_delta=timedelta(minutes=5))
        payload = decode_token(token, SECRET)
        delta = payload.exp - datetime.now(UTC)
        assert 240 < delta.total_seconds() <= 360


class TestWSTokens:
    def test_create_ws_token_returns_string(self):
        from e2e_agent.service.auth.tokens import create_ws_token

        token = create_ws_token("user-123", "job-456", SECRET)
        assert isinstance(token, str)

    def test_ws_token_has_job_scope(self):
        from e2e_agent.service.auth.tokens import create_ws_token, decode_token

        token = create_ws_token("user-123", "job-456", SECRET)
        payload = decode_token(token, SECRET)
        assert payload.type == "ws"
        assert payload.job_id == "job-456"
        assert payload.sub == "user-123"

    def test_ws_token_expires_within_10_minutes(self):
        from e2e_agent.service.auth.tokens import create_ws_token, decode_token

        token = create_ws_token("user-123", "job-456", SECRET)
        payload = decode_token(token, SECRET)
        delta = payload.exp - datetime.now(UTC)
        assert 550 < delta.total_seconds() <= 600

    def test_ws_token_wrong_secret_raises(self):
        from e2e_agent.service.auth.tokens import create_ws_token, decode_token

        token = create_ws_token("user-123", "job-456", SECRET)
        with pytest.raises(pyjwt.InvalidSignatureError):
            decode_token(token, "b" * 32)
