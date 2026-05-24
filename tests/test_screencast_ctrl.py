"""Tests for ScreencastControlWatcher."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from e2e_agent.service.workers.screencast_ctrl import ScreencastControlWatcher


@pytest.fixture
def mock_session():
    session = MagicMock()
    session.set_fps = MagicMock()
    session.active = True
    return session


@pytest.fixture
def sessions_registry(mock_session):
    return {"page-1": mock_session}


class TestScreencastControlWatcher:
    async def test_applies_fps_from_redis(self, mock_session, sessions_registry):
        """Watcher reads FPS config from Redis and applies to active session."""
        redis = AsyncMock()
        redis.get = AsyncMock(
            return_value=json.dumps({"fps_level": "medium", "viewport": "desktop"})
        )

        watcher = ScreencastControlWatcher(
            redis=redis,
            job_id="job-1",
            sessions=sessions_registry,
        )
        await watcher.check_once()

        mock_session.set_fps.assert_called_once_with(5.0)

    async def test_maps_fps_levels_correctly(self, mock_session, sessions_registry):
        """All FPS levels map to correct numeric values."""
        redis = AsyncMock()

        for level, expected_fps in [
            ("high", 10.0),
            ("medium", 5.0),
            ("low", 2.0),
            ("action-only", 0.0),
        ]:
            redis.get = AsyncMock(
                return_value=json.dumps({"fps_level": level, "viewport": "desktop"})
            )
            mock_session.set_fps.reset_mock()

            watcher = ScreencastControlWatcher(
                redis=redis, job_id="job-1", sessions=sessions_registry
            )
            await watcher.check_once()
            mock_session.set_fps.assert_called_once_with(expected_fps)

    async def test_no_config_in_redis_is_noop(self, mock_session, sessions_registry):
        """When no config key exists in Redis, no changes are made."""
        redis = AsyncMock()
        redis.get = AsyncMock(return_value=None)

        watcher = ScreencastControlWatcher(redis=redis, job_id="job-1", sessions=sessions_registry)
        await watcher.check_once()

        mock_session.set_fps.assert_not_called()

    async def test_empty_sessions_is_noop(self):
        """When no screencast sessions are active, watcher does nothing."""
        redis = AsyncMock()
        redis.get = AsyncMock(return_value=json.dumps({"fps_level": "low", "viewport": "desktop"}))

        watcher = ScreencastControlWatcher(
            redis=redis,
            job_id="job-1",
            sessions={},
        )
        # Should not raise
        await watcher.check_once()
