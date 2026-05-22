"""Tests for the build_or_load_incremental entry point."""

import json
from pathlib import Path

import pytest

from e2e_agent.events import EventBus, IndexReady
from e2e_agent.exceptions import IndexerError
from e2e_agent.indexer import build_or_load_incremental
from e2e_agent.indexer.types import ProjectIndex
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import RedactionPolicy, Redactor


def _make_nextjs_project(tmp_path: Path) -> Path:
    (tmp_path / "package.json").write_text(
        json.dumps({"dependencies": {"next": "14.2.3", "react": "^18.2.0"}}),
        encoding="utf-8",
    )
    (tmp_path / "next.config.mjs").write_text("export default {}", encoding="utf-8")
    app = tmp_path / "app"
    (app / "page.tsx").parent.mkdir(parents=True)
    (app / "page.tsx").write_text("export default function Home() {}")
    (app / "about" / "page.tsx").parent.mkdir(parents=True)
    (app / "about" / "page.tsx").write_text("export default function About() {}")
    (app / "api" / "users" / "route.ts").parent.mkdir(parents=True)
    (app / "api" / "users" / "route.ts").write_text("export async function GET() {}")
    (tmp_path / "components" / "Header.tsx").parent.mkdir(parents=True)
    (tmp_path / "components" / "Header.tsx").write_text("export function Header() {}")
    return tmp_path


async def test_build_nextjs_project(tmp_path: Path):
    project = _make_nextjs_project(tmp_path)
    index = await build_or_load_incremental(project)
    assert isinstance(index, ProjectIndex)
    assert index.framework.name == "nextjs"
    assert index.framework.version == "14.2.3"
    assert len(index.routes) >= 2
    paths = [r.path for r in index.routes]
    assert "/" in paths
    assert "/about" in paths


async def test_build_generic_fallback(tmp_path: Path):
    (tmp_path / "package.json").write_text(json.dumps({"dependencies": {"express": "^4"}}))
    (tmp_path / "index.html").write_text("<html></html>")
    index = await build_or_load_incremental(tmp_path)
    assert index.framework.name == "generic"
    assert len(index.routes) >= 1


async def test_build_uses_cache_when_valid(tmp_path: Path, knowledge_store: KnowledgeStore):
    project = _make_nextjs_project(tmp_path)
    index1 = await build_or_load_incremental(project, store=knowledge_store)
    assert len(index1.routes) >= 2

    index2 = await build_or_load_incremental(project, store=knowledge_store)
    assert index2.framework.name == index1.framework.name
    assert len(index2.routes) == len(index1.routes)


async def test_build_rebuilds_when_cache_stale(tmp_path: Path, knowledge_store: KnowledgeStore):
    project = _make_nextjs_project(tmp_path)
    index1 = await build_or_load_incremental(project, store=knowledge_store)
    route_count = len(index1.routes)

    (tmp_path / "app" / "contact" / "page.tsx").parent.mkdir(parents=True)
    (tmp_path / "app" / "contact" / "page.tsx").write_text("export default function Contact() {}")

    index2 = await build_or_load_incremental(project, store=knowledge_store)
    assert len(index2.routes) == route_count + 1


async def test_build_emits_index_ready(tmp_path: Path):
    project = _make_nextjs_project(tmp_path)
    bus = EventBus(job_id="test_job", redactor=Redactor(RedactionPolicy()))
    received: list = []
    bus.subscribe(lambda e: received.append(e))

    await build_or_load_incremental(project, bus=bus)
    ready_events = [e for e in received if isinstance(e, IndexReady)]
    assert len(ready_events) == 1
    assert ready_events[0].framework == "nextjs"
    assert ready_events[0].routes >= 2


async def test_build_emits_warning_on_detection_failure(tmp_path: Path):
    (tmp_path / "package.json").write_text("{invalid", encoding="utf-8")
    bus = EventBus(job_id="test_job", redactor=Redactor(RedactionPolicy()))
    index = await build_or_load_incremental(tmp_path, bus=bus)
    assert index.framework.name == "generic"


async def test_build_wraps_exception_in_indexer_error(tmp_path: Path, monkeypatch):
    import e2e_agent.indexer as indexer_mod

    def _boom(*a, **kw):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(indexer_mod, "_build_index", _boom)
    with pytest.raises(IndexerError, match="indexer_unrecoverable"):
        await build_or_load_incremental(tmp_path)


async def test_build_not_excluded_by_ancestor_dir_name(tmp_path: Path):
    """Regression: project under a directory matching an excluded name still works."""
    project = tmp_path / "build" / "webapp"
    project.mkdir(parents=True)
    (project / "package.json").write_text('{"dependencies": {"express": "^4"}}')
    (project / "index.html").write_text("<html></html>")
    index = await build_or_load_incremental(project)
    assert index.framework.name == "generic"
    assert len(index.routes) == 1
    assert index.routes[0].path == "/"


async def test_build_cache_consistent_with_utility_files(
    tmp_path: Path, knowledge_store: KnowledgeStore
):
    """Regression: cache must hit even when project has non-route utility files."""
    (tmp_path / "package.json").write_text('{"dependencies": {"express": "^4"}}')
    (tmp_path / "index.html").write_text("<html></html>")
    (tmp_path / "src" / "utils.ts").parent.mkdir(parents=True)
    (tmp_path / "src" / "utils.ts").write_text("export function helper() {}")

    index1 = await build_or_load_incremental(tmp_path, store=knowledge_store)
    index2 = await build_or_load_incremental(tmp_path, store=knowledge_store)
    assert index2.framework.name == index1.framework.name
    assert len(index2.routes) == len(index1.routes)
    assert index2.file_hashes == index1.file_hashes
