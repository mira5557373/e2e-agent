"""Tests for ServiceConfig validation."""

from __future__ import annotations

import pytest

from e2e_agent.service.config import ServiceConfig


class TestServiceConfigValid:
    def test_minimal_valid_postgres(self):
        cfg = ServiceConfig(
            database_url="postgresql+asyncpg://user:pass@localhost/db",
            secret_key="a" * 32,
        )
        assert cfg.database_url == "postgresql+asyncpg://user:pass@localhost/db"

    def test_minimal_valid_sqlite(self):
        cfg = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="b" * 32,
        )
        assert "sqlite" in cfg.database_url

    def test_defaults(self):
        cfg = ServiceConfig(
            database_url="postgresql+asyncpg://u:p@h/d",
            secret_key="c" * 32,
        )
        assert cfg.redis_url == "redis://localhost:6379/0"
        assert cfg.s3_bucket == "e2e-agent-artifacts"
        assert cfg.s3_region == "us-east-1"
        assert cfg.s3_endpoint is None
        assert cfg.cors_origins == ["http://localhost:3000"]
        assert cfg.max_concurrent_jobs_per_user == 2
        assert cfg.single_tenant is False
        assert cfg.single_tenant_token is None
        assert cfg.debug is False

    def test_single_tenant_with_token(self):
        cfg = ServiceConfig(
            database_url="postgresql+asyncpg://u:p@h/d",
            secret_key="d" * 32,
            single_tenant=True,
            single_tenant_token="my-token",
        )
        assert cfg.single_tenant is True
        assert cfg.single_tenant_token == "my-token"

    def test_custom_cors_origins(self):
        cfg = ServiceConfig(
            database_url="postgresql+asyncpg://u:p@h/d",
            secret_key="e" * 32,
            cors_origins=["https://app.example.com"],
        )
        assert cfg.cors_origins == ["https://app.example.com"]


class TestServiceConfigInvalid:
    def test_database_url_bad_scheme(self):
        with pytest.raises(ValueError, match="scheme"):
            ServiceConfig(database_url="mysql://u:p@h/d", secret_key="a" * 32)

    def test_database_url_missing(self):
        with pytest.raises(ValueError):
            ServiceConfig(secret_key="a" * 32)  # type: ignore[call-arg]

    def test_secret_key_too_short(self):
        with pytest.raises(ValueError, match="32"):
            ServiceConfig(
                database_url="postgresql+asyncpg://u:p@h/d",
                secret_key="short",
            )

    def test_secret_key_missing(self):
        with pytest.raises(ValueError):
            ServiceConfig(database_url="postgresql+asyncpg://u:p@h/d")  # type: ignore[call-arg]

    def test_single_tenant_without_token(self):
        with pytest.raises(ValueError, match="single_tenant_token"):
            ServiceConfig(
                database_url="postgresql+asyncpg://u:p@h/d",
                secret_key="f" * 32,
                single_tenant=True,
            )

    def test_extra_fields_forbidden(self):
        with pytest.raises(ValueError):
            ServiceConfig(
                database_url="postgresql+asyncpg://u:p@h/d",
                secret_key="g" * 32,
                unknown_field="bad",  # type: ignore[call-arg]
            )


class TestSandboxConfigFields:
    def test_sandbox_defaults(self):
        cfg = ServiceConfig(database_url="postgresql+asyncpg://x", secret_key="a" * 32)
        assert cfg.sandbox_image == "e2e-agent-sandbox:latest"
        assert cfg.sandbox_cpus == 2
        assert cfg.sandbox_memory_mb == 4096
        assert cfg.sandbox_disk_mb == 8192
        assert cfg.sandbox_pid_limit == 1024
        assert cfg.sandbox_runtime == "runsc"
        assert cfg.sandbox_install_timeout_s == 300
        assert cfg.sandbox_exec_timeout_s == 14400
        assert cfg.sandbox_pool_min == 2
        assert cfg.sandbox_pool_max == 32
        assert cfg.sandbox_pool_scale_factor == 2

    def test_sandbox_custom(self):
        cfg = ServiceConfig(
            database_url="postgresql+asyncpg://x",
            secret_key="a" * 32,
            sandbox_cpus=4,
            sandbox_memory_mb=8192,
            sandbox_pool_max=64,
        )
        assert cfg.sandbox_cpus == 4
        assert cfg.sandbox_memory_mb == 8192
        assert cfg.sandbox_pool_max == 64


class TestByoConfigFields:
    def test_byo_feedback_timeout_default(self):
        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
        )
        assert config.byo_feedback_timeout_s == 1800

    def test_byo_callback_base_url_default_none(self):
        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
        )
        assert config.byo_callback_base_url is None

    def test_byo_callback_base_url_validation(self):
        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
            byo_callback_base_url="https://api.example.com",
        )
        assert config.byo_callback_base_url == "https://api.example.com"

    def test_byo_callback_base_url_rejects_non_https(self):
        with pytest.raises(ValueError, match="byo_callback_base_url"):
            ServiceConfig(
                database_url="sqlite+aiosqlite:///:memory:",
                secret_key="x" * 32,
                byo_callback_base_url="ftp://bad.example.com",
            )
