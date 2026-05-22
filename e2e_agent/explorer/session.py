"""ExplorerSession: orchestrates quick scan, dedup, prioritize, stream (spec section 5.1)."""

from __future__ import annotations

from collections.abc import AsyncIterator

from e2e_agent.enums import EntryKind
from e2e_agent.events import EventBus, FlowDiscovered, FlowSkipped, FlowsPlanned
from e2e_agent.explorer.convert import candidate_to_flowspec
from e2e_agent.explorer.dedup import dedup_flows
from e2e_agent.explorer.scan import is_api_route, quick_scan
from e2e_agent.explorer.stopping import check_stopping
from e2e_agent.explorer.types import ExplorerConfig
from e2e_agent.indexer.types import ProjectIndex
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import FlowSpec


class ExplorerSession:
    """Explorer subagent orchestrator.

    Phase 1 implements quick-scan only (deterministic, no browser).
    """

    def __init__(
        self,
        index: ProjectIndex,
        config: ExplorerConfig,
        bus: EventBus,
        store: KnowledgeStore | None = None,
    ) -> None:
        self._index = index
        self._config = config
        self._bus = bus
        self._store = store
        self._discovered: list[FlowSpec] = []
        self._skipped_count: int = 0
        self._started: bool = False

    @property
    def discovered(self) -> list[FlowSpec]:
        return list(self._discovered)

    async def discover_stream(self) -> AsyncIterator[FlowSpec]:
        """Async generator that yields FlowSpecs as discovered."""
        if self._started:
            return
        self._started = True

        candidates = quick_scan(self._index, self._config.base_url, prompt=self._config.prompt)
        coverage_hashes = self._load_coverage_hashes()
        kept, skipped = dedup_flows(candidates, coverage_hashes)
        self._skipped_count = len(skipped)

        for candidate, reason in skipped:
            self._emit_skipped(candidate.route, reason)

        priority_order = {"p0": 0, "p1": 1, "p2": 2}
        kept.sort(key=lambda c: priority_order.get(c.priority, 3))

        ui_route_count = sum(1 for r in self._index.routes if not is_api_route(r.path))

        for candidate in kept:
            stop = check_stopping(
                total_routes=ui_route_count,
                routes_explored=len(self._discovered),
                flows_discovered=len(self._discovered),
                budget_remaining_pct=1.0,
                route_coverage_pct=self._config.route_coverage_pct,
                max_flows=self._config.max_flows,
            )
            if stop.should_stop:
                break
            flow = candidate_to_flowspec(candidate, self._config.base_url)
            self._discovered.append(flow)
            self._emit_discovered(flow, candidate.route)
            yield flow

        self._emit_planned(ui_route_count)

    async def discover_all(self) -> list[FlowSpec]:
        """Convenience: collect all discovered FlowSpecs."""
        result: list[FlowSpec] = []
        async for flow in self.discover_stream():
            result.append(flow)
        return result

    def _load_coverage_hashes(self) -> set[str]:
        if self._store is None:
            return set()
        entry = self._store.get(EntryKind.COVERAGE_MAP, "coverage")
        if entry is None:
            return set()
        hashes = entry.payload.get("hashes", [])
        return set(hashes)

    def _emit_discovered(self, flow: FlowSpec, route: str) -> None:
        self._bus.emit(
            FlowDiscovered(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow.id,
                subagent="explorer",
                timestamp=0.0,
                level="info",
                title=flow.title,
                priority=flow.priority,
                route=route,
            )
        )

    def _emit_skipped(self, route: str, reason: str) -> None:
        self._bus.emit(
            FlowSkipped(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="explorer",
                timestamp=0.0,
                level="info",
                route=route,
                reason=reason,
            )
        )

    def _emit_planned(self, ui_route_count: int) -> None:
        p0 = sum(1 for f in self._discovered if f.priority == "p0")
        p1 = sum(1 for f in self._discovered if f.priority == "p1")
        p2 = sum(1 for f in self._discovered if f.priority == "p2")
        pct = len(self._discovered) / ui_route_count if ui_route_count > 0 else 1.0
        self._bus.emit(
            FlowsPlanned(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="explorer",
                timestamp=0.0,
                level="info",
                total_discovered=len(self._discovered),
                total_skipped=self._skipped_count,
                p0_count=p0,
                p1_count=p1,
                p2_count=p2,
                routes_explored_pct=pct,
            )
        )
