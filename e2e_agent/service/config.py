"""ServiceConfig pydantic model for the web service backend (spec §9.1)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ServiceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)

    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    secret_key: str
    s3_bucket: str = "e2e-agent-artifacts"
    s3_region: str = "us-east-1"
    s3_endpoint: str | None = None
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    max_concurrent_jobs_per_user: int = 2
    monthly_job_limit: int = 50
    daily_walltime_limit_s: int = 14400
    artifact_storage_limit_bytes: int = 21_474_836_480  # 20 GB
    single_tenant: bool = False
    single_tenant_token: str | None = None
    debug: bool = False
    frontend_dist_dir: str | None = None
    sandbox_image: str = "e2e-agent-sandbox:latest"
    sandbox_cpus: int = 2
    sandbox_memory_mb: int = 4096
    sandbox_disk_mb: int = 8192
    sandbox_pid_limit: int = 1024
    sandbox_runtime: str = "runsc"
    sandbox_install_timeout_s: int = 300
    sandbox_exec_timeout_s: int = 14400
    sandbox_pool_min: int = 2
    sandbox_pool_max: int = 32
    sandbox_pool_scale_factor: int = 2
    byo_feedback_timeout_s: int = 1800
    byo_callback_base_url: str | None = None

    @field_validator("byo_callback_base_url")
    @classmethod
    def _validate_byo_callback_url(cls, v: str | None) -> str | None:
        if v is not None and not v.startswith(("http://", "https://")):
            raise ValueError("byo_callback_base_url must use http:// or https:// scheme")
        return v

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, v: str) -> str:
        allowed_prefixes = ("postgresql+asyncpg://", "sqlite+aiosqlite://")
        if not any(v.startswith(p) for p in allowed_prefixes):
            raise ValueError(
                "database_url must use postgresql+asyncpg:// or sqlite+aiosqlite:// scheme"
            )
        return v

    @field_validator("secret_key")
    @classmethod
    def _validate_secret_key(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("secret_key must be at least 32 characters")
        return v

    @model_validator(mode="after")
    def _validate_single_tenant(self) -> ServiceConfig:
        if self.single_tenant and not self.single_tenant_token:
            raise ValueError("single_tenant_token is required when single_tenant=True")
        return self
