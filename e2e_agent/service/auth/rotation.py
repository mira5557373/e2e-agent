"""PAT rotation policy — max 180 days, warning at 150 (spec §11)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

MAX_AGE_DAYS = 180
WARNING_DAYS = 150


@dataclass
class RotationStatus:
    expired: bool
    warning: bool
    days_remaining: int


def check_pat_age(created_at: datetime, *, now: datetime | None = None) -> RotationStatus:
    now = now or datetime.now(UTC)
    age_days = (now - created_at).days
    remaining = max(0, MAX_AGE_DAYS - age_days)
    return RotationStatus(
        expired=age_days >= MAX_AGE_DAYS,
        warning=age_days >= WARNING_DAYS,
        days_remaining=remaining,
    )
