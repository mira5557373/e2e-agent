"""End-to-end integration tests for the Explorer pipeline."""

from e2e_agent.enums import EntryKind
from e2e_agent.events import FlowDiscovered, FlowSkipped, FlowsPlanned
from e2e_agent.explorer import ExplorerConfig, ExplorerSession, intent_hash
from e2e_agent.explorer.session import ExplorerSession as SessionDirect
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex, RouteInfo
from e2e_agent.types import FlowSpec


async def test_full_pipeline(explorer_index, explorer_config, bus):
    """ProjectIndex -> ExplorerSession -> FlowSpecs with correct properties."""
    session = ExplorerSession(explorer_index, explorer_config, bus)
    flows = await session.discover_all()
    assert len(flows) > 0
    assert all(isinstance(f, FlowSpec) for f in flows)
    for flow in flows:
        assert len(flow.id) == 26
        assert flow.start_url.startswith("http://localhost:3000")
        assert flow.priority in ("p0", "p1", "p2")
        assert flow.estimated_tokens > 0
        assert flow.version == 1


async def test_pipeline_priority_ordering(explorer_index, explorer_config, bus):
    """Flows are yielded P0 first, then P1, then P2."""
    session = ExplorerSession(explorer_index, explorer_config, bus)
    flows = await session.discover_all()
    order = {"p0": 0, "p1": 1, "p2": 2}
    priorities = [order[f.priority] for f in flows]
    assert priorities == sorted(priorities)


async def test_pipeline_skips_api_routes(explorer_index, explorer_config, bus):
    """API routes are not included in discovered flows."""
    session = ExplorerSession(explorer_index, explorer_config, bus)
    flows = await session.discover_all()
    urls = [f.start_url for f in flows]
    assert not any("/api/" in u for u in urls)


async def test_pipeline_dedup_integration(explorer_index, bus, knowledge_store):
    """Covered routes are deduped and emit FlowSkipped events."""
    h = intent_hash("/about", "about_navigation")
    knowledge_store.put(
        kind=EntryKind.COVERAGE_MAP,
        key="coverage",
        sha="abc",
        payload={"hashes": [h]},
    )
    config = ExplorerConfig(base_url="http://localhost:3000")
    events = []
    bus.subscribe(events.append)
    session = ExplorerSession(explorer_index, config, bus, store=knowledge_store)
    flows = await session.discover_all()
    urls = [f.start_url for f in flows]
    assert "http://localhost:3000/about" not in urls
    skipped = [e for e in events if isinstance(e, FlowSkipped)]
    assert len(skipped) >= 1
    assert any(e.route == "/about" and e.reason == "already_covered" for e in skipped)


async def test_pipeline_events_complete(explorer_index, explorer_config, bus):
    """Full event lifecycle: N discovered + 0 skipped + 1 planned."""
    events = []
    bus.subscribe(events.append)
    session = ExplorerSession(explorer_index, explorer_config, bus)
    flows = await session.discover_all()
    discovered = [e for e in events if isinstance(e, FlowDiscovered)]
    planned = [e for e in events if isinstance(e, FlowsPlanned)]
    assert len(discovered) == len(flows)
    assert len(planned) == 1
    assert planned[0].total_discovered == len(flows)


async def test_pipeline_stopping_at_max_flows(bus):
    """Session respects max_flows configuration."""
    routes = [RouteInfo(path=f"/page-{i}", file_path=f"app/page-{i}/page.tsx") for i in range(50)]
    index = ProjectIndex(framework=FrameworkFingerprint(name="generic"), routes=routes)
    config = ExplorerConfig(base_url="http://localhost:3000", max_flows=10)
    session = ExplorerSession(index, config, bus)
    flows = await session.discover_all()
    assert len(flows) == 10


def test_package_exports():
    """All public symbols importable from the package."""
    from e2e_agent.explorer import (  # noqa: F811
        CandidateFlow,
        ExplorerConfig,
        ExplorerSession,
        StoppingResult,
        candidate_to_flowspec,
        check_stopping,
        classify_priority,
        dedup_flows,
        intent_hash,
        is_api_route,
        quick_scan,
    )

    assert ExplorerSession is SessionDirect
    assert CandidateFlow is not None
    assert ExplorerConfig is not None
    assert StoppingResult is not None
    assert candidate_to_flowspec is not None
    assert check_stopping is not None
    assert classify_priority is not None
    assert dedup_flows is not None
    assert intent_hash is not None
    assert is_api_route is not None
    assert quick_scan is not None
