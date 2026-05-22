"""End-to-end integration tests for the Indexer subsystem."""

from pathlib import Path

from e2e_agent.events import EventBus, IndexReady
from e2e_agent.indexer import build_or_load_incremental
from e2e_agent.indexer.types import ProjectIndex
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import RedactionPolicy, Redactor


async def test_full_nextjs_app_router_lifecycle(nextjs_app_project: Path):
    index = await build_or_load_incremental(nextjs_app_project)

    assert isinstance(index, ProjectIndex)
    assert index.framework.name == "nextjs"
    assert index.framework.version == "14.2.3"
    assert index.framework.router == "app"
    assert index.framework.typescript is True

    route_paths = sorted(r.path for r in index.routes)
    assert "/" in route_paths
    assert "/about" in route_paths
    assert "/blog/[slug]" in route_paths

    endpoint_paths = sorted(e.path for e in index.endpoints)
    assert "/api/users" in endpoint_paths
    assert "/api/users/[id]" in endpoint_paths

    users_ep = next(e for e in index.endpoints if e.path == "/api/users")
    assert "GET" in users_ep.methods
    assert "POST" in users_ep.methods

    assert len(index.components) >= 2
    comp_names = [c.name for c in index.components]
    assert "Header" in comp_names
    assert "Footer" in comp_names

    assert len(index.file_hashes) > 0


async def test_full_nextjs_pages_router_lifecycle(nextjs_pages_project: Path):
    index = await build_or_load_incremental(nextjs_pages_project)

    assert index.framework.name == "nextjs"
    assert index.framework.router == "pages"

    route_paths = [r.path for r in index.routes]
    assert "/" in route_paths
    assert "/about" in route_paths
    assert "/blog/[slug]" in route_paths
    assert not any("_app" in p for p in route_paths)
    assert not any("api" in p for p in route_paths)

    assert len(index.endpoints) >= 1
    assert index.endpoints[0].path == "/api/users"


async def test_full_generic_lifecycle(generic_project: Path):
    index = await build_or_load_incremental(generic_project)

    assert index.framework.name == "generic"
    route_paths = [r.path for r in index.routes]
    assert "/" in route_paths
    assert "/about" in route_paths
    assert len(index.components) >= 1


async def test_incremental_cache_round_trip(
    nextjs_app_project: Path, knowledge_store: KnowledgeStore
):
    index1 = await build_or_load_incremental(nextjs_app_project, store=knowledge_store)
    route_count = len(index1.routes)

    index2 = await build_or_load_incremental(nextjs_app_project, store=knowledge_store)
    assert len(index2.routes) == route_count
    assert index2.framework.name == index1.framework.name

    (nextjs_app_project / "app" / "contact" / "page.tsx").parent.mkdir(parents=True)
    (nextjs_app_project / "app" / "contact" / "page.tsx").write_text(
        "export default function Contact() {}"
    )

    index3 = await build_or_load_incremental(nextjs_app_project, store=knowledge_store)
    assert len(index3.routes) == route_count + 1
    assert "/contact" in [r.path for r in index3.routes]


async def test_events_emitted_correctly(nextjs_app_project: Path):
    bus = EventBus(job_id="integration_test", redactor=Redactor(RedactionPolicy()))
    received = []
    bus.subscribe(lambda e: received.append(e))

    index = await build_or_load_incremental(nextjs_app_project, bus=bus)

    ready_events = [e for e in received if isinstance(e, IndexReady)]
    assert len(ready_events) == 1

    evt = ready_events[0]
    assert evt.framework == "nextjs"
    assert evt.routes == len(index.routes)
    assert evt.endpoints == len(index.endpoints)
    assert evt.components == len(index.components)
    assert evt.job_id == "integration_test"
    assert evt.seq > 0
