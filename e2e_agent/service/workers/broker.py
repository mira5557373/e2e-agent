"""Dramatiq broker configuration (spec §9.1)."""

from __future__ import annotations

import dramatiq
from dramatiq.brokers.redis import RedisBroker
from dramatiq.brokers.stub import StubBroker
from dramatiq.middleware import AgeLimit, ShutdownNotifications, TimeLimit

JOB_QUEUE = "e2e_agent_jobs"
MAX_JOB_TIME_MS = 4 * 60 * 60 * 1000


def configure_broker(redis_url: str) -> RedisBroker:
    broker = RedisBroker(
        url=redis_url,
        middleware=[
            AgeLimit(),
            TimeLimit(time_limit=MAX_JOB_TIME_MS),
            ShutdownNotifications(),
        ],
    )
    dramatiq.set_broker(broker)
    return broker


def configure_stub_broker() -> StubBroker:
    broker = StubBroker(middleware=[])
    broker.emit_after("process_boot")
    dramatiq.set_broker(broker)
    return broker
