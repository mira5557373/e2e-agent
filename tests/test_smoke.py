"""End-to-end M1 smoke test: load default config, init bus, emit and receive events."""

from pathlib import Path

from e2e_agent.config import ProjectConfig, default_config_dict
from e2e_agent.events import EventBus, JobCompleted, JobStarted
from e2e_agent.policies import RedactionPolicy, Redactor


def test_default_config_loads_and_bus_round_trips(tmp_path: Path) -> None:
    # 1. Build a default ProjectConfig
    cfg = ProjectConfig.model_validate(default_config_dict())
    assert cfg.visual_regression is False  # P1 dimension default

    # 2. Init bus with redaction middleware
    bus = EventBus(job_id="job_smoke", redactor=Redactor(RedactionPolicy()))

    captured = []
    bus.subscribe(captured.append)

    # 3. Emit start + completion
    bus.emit(
        JobStarted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            mode="run",
        )
    )
    bus.emit(
        JobCompleted(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            status="success",
            result_count=0,
            total_usd=0.0,
        )
    )

    # 4. Verify ordering, ids, and that the bus injected the job_id
    assert len(captured) == 2
    assert captured[0].seq == 1 and captured[1].seq == 2
    assert captured[0].job_id == "job_smoke"
    assert len(captured[0].event_id) == 26
    assert isinstance(captured[0], JobStarted)
    assert isinstance(captured[1], JobCompleted)
