"""Tests for PAT rotation policy (spec §11)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta


class TestCheckPatAge:
    def test_fresh_pat_no_warning(self):
        from e2e_agent.service.auth.rotation import check_pat_age

        now = datetime.now(UTC)
        status = check_pat_age(now - timedelta(days=10), now=now)
        assert not status.expired
        assert not status.warning
        assert status.days_remaining == 170

    def test_warning_at_150_days(self):
        from e2e_agent.service.auth.rotation import check_pat_age

        now = datetime.now(UTC)
        status = check_pat_age(now - timedelta(days=155), now=now)
        assert not status.expired
        assert status.warning
        assert status.days_remaining == 25

    def test_expired_at_180_days(self):
        from e2e_agent.service.auth.rotation import check_pat_age

        now = datetime.now(UTC)
        status = check_pat_age(now - timedelta(days=185), now=now)
        assert status.expired
        assert status.warning
        assert status.days_remaining == 0

    def test_exactly_150_days_triggers_warning(self):
        from e2e_agent.service.auth.rotation import check_pat_age

        now = datetime.now(UTC)
        status = check_pat_age(now - timedelta(days=150), now=now)
        assert status.warning
        assert not status.expired

    def test_exactly_180_days_triggers_expired(self):
        from e2e_agent.service.auth.rotation import check_pat_age

        now = datetime.now(UTC)
        status = check_pat_age(now - timedelta(days=180), now=now)
        assert status.expired

    def test_constants_exported(self):
        from e2e_agent.service.auth.rotation import MAX_AGE_DAYS, WARNING_DAYS

        assert MAX_AGE_DAYS == 180
        assert WARNING_DAYS == 150

    def test_defaults_to_utc_now(self):
        from e2e_agent.service.auth.rotation import check_pat_age

        recent = datetime.now(UTC) - timedelta(days=1)
        status = check_pat_age(recent)
        assert not status.expired
        assert status.days_remaining == 179
