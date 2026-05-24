"""Dramatiq worker infrastructure for job dispatch (spec §9.1)."""

from e2e_agent.service.workers.broker import (
    JOB_QUEUE,
    MAX_JOB_TIME_MS,
    configure_broker,
    configure_stub_broker,
)
from e2e_agent.service.workers.cancel import (
    CANCEL_KEY_PREFIX,
    CANCEL_TTL,
    clear_cancel,
    is_cancelled,
    request_cancel,
    watch_cancel,
)
from e2e_agent.service.workers.crash_handler import create_crash_handler
from e2e_agent.service.workers.heartbeat import HEARTBEAT_PREFIX, Heartbeat
from e2e_agent.service.workers.lifecycle import (
    check_user_concurrency,
    load_job_with_project,
    mark_cancelled,
    mark_completed,
    mark_failed,
    mark_job_crashed,
    mark_running,
)
from e2e_agent.service.workers.relay import EVENTS_CHANNEL_PREFIX, EventRelay, serialize_event
from e2e_agent.service.workers.screencast_ctrl import (
    FPS_LEVEL_MAP,
    ScreencastControlWatcher,
)

__all__ = [
    "CANCEL_KEY_PREFIX",
    "CANCEL_TTL",
    "EVENTS_CHANNEL_PREFIX",
    "EventRelay",
    "FPS_LEVEL_MAP",
    "HEARTBEAT_PREFIX",
    "Heartbeat",
    "JOB_QUEUE",
    "MAX_JOB_TIME_MS",
    "check_user_concurrency",
    "clear_cancel",
    "configure_broker",
    "configure_stub_broker",
    "create_crash_handler",
    "is_cancelled",
    "load_job_with_project",
    "mark_cancelled",
    "mark_completed",
    "mark_failed",
    "mark_job_crashed",
    "mark_running",
    "request_cancel",
    "ScreencastControlWatcher",
    "serialize_event",
    "watch_cancel",
]
