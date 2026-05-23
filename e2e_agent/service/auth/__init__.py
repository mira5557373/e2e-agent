"""Authentication and authorization infrastructure (spec §11)."""

from __future__ import annotations

from e2e_agent.service.auth.rotation import (
    MAX_AGE_DAYS,
    WARNING_DAYS,
    RotationStatus,
    check_pat_age,
)

__all__ = [
    "MAX_AGE_DAYS",
    "RotationStatus",
    "WARNING_DAYS",
    "check_pat_age",
]
