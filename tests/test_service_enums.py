"""Tests for service-specific enums."""

from __future__ import annotations

from e2e_agent.service.enums import (
    ArtifactKind,
    JobMode,
    JobStatus,
    PATStatus,
    RunnerMode,
    RunStatus,
    UserStatus,
)


class TestUserStatus:
    def test_values(self):
        assert UserStatus.ACTIVE == "active"
        assert UserStatus.SUSPENDED == "suspended"
        assert UserStatus.DELETED == "deleted"

    def test_is_str(self):
        assert isinstance(UserStatus.ACTIVE, str)

    def test_member_count(self):
        assert len(UserStatus) == 3


class TestPATStatus:
    def test_values(self):
        assert PATStatus.VALID == "valid"
        assert PATStatus.INVALID == "invalid"
        assert PATStatus.EXPIRED == "expired"

    def test_member_count(self):
        assert len(PATStatus) == 3


class TestJobStatus:
    def test_values(self):
        assert JobStatus.QUEUED == "queued"
        assert JobStatus.RUNNING == "running"
        assert JobStatus.COMPLETED == "completed"
        assert JobStatus.FAILED == "failed"
        assert JobStatus.CANCELLED == "cancelled"
        assert JobStatus.AWAITING_FEEDBACK == "awaiting_feedback"

    def test_member_count(self):
        assert len(JobStatus) == 6


class TestJobMode:
    def test_values(self):
        assert JobMode.RUN == "run"
        assert JobMode.REPAIR == "repair"
        assert JobMode.EXPLORE == "explore"

    def test_member_count(self):
        assert len(JobMode) == 3


class TestRunStatus:
    def test_values(self):
        assert RunStatus.RUNNING == "running"
        assert RunStatus.PASSED == "passed"
        assert RunStatus.FAILED == "failed"

    def test_member_count(self):
        assert len(RunStatus) == 3


class TestArtifactKind:
    def test_values(self):
        assert ArtifactKind.TRACE == "trace"
        assert ArtifactKind.VIDEO == "video"
        assert ArtifactKind.SCREENSHOT == "screenshot"
        assert ArtifactKind.REPORT == "report"
        assert ArtifactKind.SCREENCAST == "screencast"

    def test_member_count(self):
        assert len(ArtifactKind) == 5


class TestRunnerMode:
    def test_values(self):
        assert RunnerMode.MANAGED == "managed"
        assert RunnerMode.BYO == "byo"

    def test_member_count(self):
        assert len(RunnerMode) == 2
