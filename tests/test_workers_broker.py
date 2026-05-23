"""Tests for Dramatiq broker configuration."""

from __future__ import annotations

import dramatiq
from dramatiq.brokers.stub import StubBroker

from e2e_agent.service.workers.broker import (
    JOB_QUEUE,
    MAX_JOB_TIME_MS,
    configure_stub_broker,
)


class TestConfigureStubBroker:
    def test_returns_stub_broker(self):
        broker = configure_stub_broker()
        assert isinstance(broker, StubBroker)

    def test_sets_global_broker(self):
        broker = configure_stub_broker()
        assert dramatiq.get_broker() is broker


class TestConstants:
    def test_job_queue_name(self):
        assert JOB_QUEUE == "e2e_agent_jobs"

    def test_max_time_is_four_hours(self):
        assert MAX_JOB_TIME_MS == 4 * 60 * 60 * 1000
