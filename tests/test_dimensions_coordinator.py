"""Tests for coordinator dimension config and wiring."""

from e2e_agent.coordinator.types import CoordinatorConfig

# --- CoordinatorConfig dimension fields ---


def test_coordinator_config_dimensions_default_off():
    cfg = CoordinatorConfig(project_root=".", test_dir="tests", base_url="http://localhost:3000")
    assert cfg.visual_regression is False
    assert cfg.a11y is False


def test_coordinator_config_dimensions_enabled():
    cfg = CoordinatorConfig(
        project_root=".",
        test_dir="tests",
        base_url="http://localhost:3000",
        visual_regression=True,
        a11y=True,
    )
    assert cfg.visual_regression is True
    assert cfg.a11y is True


# --- _build_author passes dimensions ---


def _make_config(**overrides) -> CoordinatorConfig:
    defaults = dict(
        project_root="/tmp/proj",
        test_dir="tests",
        base_url="http://localhost:3000",
    )
    defaults.update(overrides)
    return CoordinatorConfig(**defaults)


def test_build_author_passes_a11y():
    from e2e_agent.coordinator.session import CoordinatorSession
    from e2e_agent.events import EventBus

    cfg = _make_config(a11y=True)
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    author = session._build_author()
    assert author._config.a11y is True


def test_build_author_passes_visual_regression():
    from e2e_agent.coordinator.session import CoordinatorSession
    from e2e_agent.events import EventBus

    cfg = _make_config(visual_regression=True)
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    author = session._build_author()
    assert author._config.visual_regression is True


def test_build_author_dimensions_off_by_default():
    from e2e_agent.coordinator.session import CoordinatorSession
    from e2e_agent.events import EventBus

    cfg = _make_config()
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    author = session._build_author()
    assert author._config.a11y is False
    assert author._config.visual_regression is False


# --- _build_debugger passes dimensions ---


def test_build_debugger_passes_a11y():
    from e2e_agent.coordinator.budgets import BudgetLedger
    from e2e_agent.coordinator.session import CoordinatorSession
    from e2e_agent.events import EventBus
    from e2e_agent.types import BudgetConfig

    cfg = _make_config(a11y=True)
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    ledger = BudgetLedger(BudgetConfig())
    debugger = session._build_debugger(ledger)
    assert debugger._config.a11y is True


def test_build_debugger_passes_visual_regression():
    from e2e_agent.coordinator.budgets import BudgetLedger
    from e2e_agent.coordinator.session import CoordinatorSession
    from e2e_agent.events import EventBus
    from e2e_agent.types import BudgetConfig

    cfg = _make_config(visual_regression=True)
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    ledger = BudgetLedger(BudgetConfig())
    debugger = session._build_debugger(ledger)
    assert debugger._config.visual_regression is True
