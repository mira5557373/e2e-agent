"""Tests for ExplorerSession orchestrator."""

from e2e_agent.enums import EntryKind
from e2e_agent.events import EventBus, FlowDiscovered, FlowSkipped, FlowsPlanned
from e2e_agent.explorer.dedup import intent_hash
from e2e_agent.explorer.session import ExplorerSession
from e2e_agent.explorer.types import ExplorerConfig
from e2e_agent.indexer.types import FrameworkFingerprint, ProjectIndex, RouteInfo
from e2e_agent.types import FlowSpec


def _make_index(routes: list[RouteInfo]) -> ProjectIndex:
    return ProjectIndex(framework=FrameworkFingerprint(name="nextjs"), routes=routes)


def _make_session(
    routes: list[RouteInfo],
    *,
    base_url: str = "http://localhost:3000",
    max_flows: int = 20,
    route_coverage_pct: float = 1.0,
    bus: EventBus | None = None,
    store=None,
) -> ExplorerSession:
    index = _make_index(routes)
    config = ExplorerConfig(
        base_url=base_url,
        max_flows=max_flows,
        route_coverage_pct=route_coverage_pct,
    )
    if bus is None:
        bus = EventBus(job_id="test-job")
    return ExplorerSession(index, config, bus, store=store)


# --- discover_all ---


async def test_discover_all_basic():
    session = _make_session(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
            RouteInfo(path="/login", file_path="app/login/page.tsx"),
        ]
    )
    flows = await session.discover_all()
    assert len(flows) == 3
    assert all(isinstance(f, FlowSpec) for f in flows)


async def test_discover_all_skips_api_routes():
    session = _make_session(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/api/users", file_path="app/api/users/route.ts"),
        ]
    )
    flows = await session.discover_all()
    assert len(flows) == 1
    assert flows[0].start_url == "http://localhost:3000/"


async def test_discover_all_sorted_by_priority():
    session = _make_session(
        [
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
            RouteInfo(path="/login", file_path="app/login/page.tsx"),
            RouteInfo(path="/search", file_path="app/search/page.tsx"),
        ]
    )
    flows = await session.discover_all()
    priorities = [f.priority for f in flows]
    assert priorities == sorted(priorities, key=lambda p: {"p0": 0, "p1": 1, "p2": 2}[p])


async def test_discover_all_absolute_urls():
    session = _make_session(
        [
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
        ]
    )
    flows = await session.discover_all()
    assert flows[0].start_url == "http://localhost:3000/about"


async def test_discover_all_unique_ids():
    session = _make_session(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
        ]
    )
    flows = await session.discover_all()
    ids = [f.id for f in flows]
    assert len(set(ids)) == len(ids)


# --- Stopping criteria ---


async def test_stops_at_max_flows():
    routes = [RouteInfo(path=f"/page-{i}", file_path=f"app/page-{i}/page.tsx") for i in range(30)]
    session = _make_session(routes, max_flows=5)
    flows = await session.discover_all()
    assert len(flows) == 5


async def test_stops_at_route_coverage():
    routes = [RouteInfo(path=f"/page-{i}", file_path=f"app/page-{i}/page.tsx") for i in range(10)]
    session = _make_session(routes, route_coverage_pct=0.3, max_flows=100)
    flows = await session.discover_all()
    assert len(flows) <= 3


# --- Dedup with coverage_map ---


async def test_dedup_against_coverage_map(knowledge_store):
    h = intent_hash("/about", "about_navigation")
    knowledge_store.put(
        kind=EntryKind.COVERAGE_MAP,
        key="coverage",
        sha="abc",
        payload={"hashes": [h]},
    )
    bus = EventBus(job_id="test-job")
    session = _make_session(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
        ],
        bus=bus,
        store=knowledge_store,
    )
    flows = await session.discover_all()
    routes = {f.start_url.split("/")[-1] or "/" for f in flows}
    assert "/" in routes
    assert "about" not in routes


# --- Events ---


async def test_emits_flow_discovered_events():
    bus = EventBus(job_id="test-job")
    events = []
    bus.subscribe(events.append)
    session = _make_session(
        [RouteInfo(path="/", file_path="app/page.tsx")],
        bus=bus,
    )
    flows = await session.discover_all()
    discovered = [e for e in events if isinstance(e, FlowDiscovered)]
    assert len(discovered) == 1
    assert discovered[0].title == flows[0].title
    assert discovered[0].priority == "p0"


async def test_emits_flow_skipped_events(knowledge_store):
    h = intent_hash("/about", "about_navigation")
    knowledge_store.put(
        kind=EntryKind.COVERAGE_MAP,
        key="coverage",
        sha="abc",
        payload={"hashes": [h]},
    )
    bus = EventBus(job_id="test-job")
    events = []
    bus.subscribe(events.append)
    session = _make_session(
        [RouteInfo(path="/about", file_path="app/about/page.tsx")],
        bus=bus,
        store=knowledge_store,
    )
    await session.discover_all()
    skipped = [e for e in events if isinstance(e, FlowSkipped)]
    assert len(skipped) == 1
    assert skipped[0].route == "/about"
    assert skipped[0].reason == "already_covered"


async def test_emits_flows_planned_event():
    bus = EventBus(job_id="test-job")
    events = []
    bus.subscribe(events.append)
    session = _make_session(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/login", file_path="app/login/page.tsx"),
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
        ],
        bus=bus,
    )
    await session.discover_all()
    planned = [e for e in events if isinstance(e, FlowsPlanned)]
    assert len(planned) == 1
    assert planned[0].total_discovered == 3
    assert planned[0].total_skipped == 0
    assert planned[0].p0_count == 2
    assert planned[0].p2_count == 1


# --- discover_stream async generator ---


async def test_discover_stream_yields_incrementally():
    session = _make_session(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
            RouteInfo(path="/about", file_path="app/about/page.tsx"),
        ]
    )
    count = 0
    async for flow in session.discover_stream():
        count += 1
        assert isinstance(flow, FlowSpec)
    assert count == 2


async def test_discovered_property():
    session = _make_session(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
        ]
    )
    assert session.discovered == []
    await session.discover_all()
    assert len(session.discovered) == 1


async def test_empty_routes():
    session = _make_session([])
    flows = await session.discover_all()
    assert flows == []


async def test_discover_stream_reentry_guard():
    session = _make_session(
        [
            RouteInfo(path="/", file_path="app/page.tsx"),
        ]
    )
    first = await session.discover_all()
    assert len(first) == 1
    second = await session.discover_all()
    assert second == []
