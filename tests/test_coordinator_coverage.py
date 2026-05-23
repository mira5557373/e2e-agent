"""Tests for coverage skip and update logic."""

from e2e_agent.coordinator.coverage import coverage_skip, flow_key, update_coverage
from e2e_agent.enums import EntryKind
from e2e_agent.types import FlowSpec


def _make_flow(
    flow_id: str = "flow-1", title: str = "Login", url: str = "http://localhost:3000/login"
) -> FlowSpec:
    return FlowSpec(
        id=flow_id,
        title=title,
        start_url=url,
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=["visible login form"],
        related_routes=["/login"],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )


class TestFlowKey:
    def test_deterministic(self):
        flow = _make_flow()
        assert flow_key(flow) == flow_key(flow)

    def test_different_flows_different_keys(self):
        f1 = _make_flow(title="Login")
        f2 = _make_flow(title="Signup")
        assert flow_key(f1) != flow_key(f2)

    def test_key_is_16_chars(self):
        flow = _make_flow()
        assert len(flow_key(flow)) == 16


class TestCoverageSkip:
    def test_no_store(self):
        flow = _make_flow()
        assert not coverage_skip(flow, None)

    def test_no_coverage_entry(self, knowledge_store):
        flow = _make_flow()
        assert not coverage_skip(flow, knowledge_store)

    def test_flow_not_in_coverage(self, knowledge_store):
        flow = _make_flow()
        knowledge_store.put(
            EntryKind.COVERAGE_MAP,
            "coverage",
            sha="abc",
            payload={"green": {"other_key": "other_flow"}},
        )
        assert not coverage_skip(flow, knowledge_store)

    def test_flow_in_coverage(self, knowledge_store):
        flow = _make_flow()
        key = flow_key(flow)
        knowledge_store.put(
            EntryKind.COVERAGE_MAP,
            "coverage",
            sha="abc",
            payload={"green": {key: flow.id}},
        )
        assert coverage_skip(flow, knowledge_store)

    def test_force_rerun_overrides(self, knowledge_store):
        flow = _make_flow()
        key = flow_key(flow)
        knowledge_store.put(
            EntryKind.COVERAGE_MAP,
            "coverage",
            sha="abc",
            payload={"green": {key: flow.id}},
        )
        assert not coverage_skip(flow, knowledge_store, force_rerun=True)


class TestUpdateCoverage:
    def test_update_green(self, knowledge_store):
        flow = _make_flow()
        update_coverage(flow, knowledge_store, "green")
        entry = knowledge_store.get(EntryKind.COVERAGE_MAP, "coverage")
        assert entry is not None
        key = flow_key(flow)
        assert key in entry.payload["green"]

    def test_update_non_green_no_op(self, knowledge_store):
        flow = _make_flow()
        update_coverage(flow, knowledge_store, "red")
        entry = knowledge_store.get(EntryKind.COVERAGE_MAP, "coverage")
        assert entry is None

    def test_update_no_store(self):
        flow = _make_flow()
        update_coverage(flow, None, "green")

    def test_update_appends_to_existing(self, knowledge_store):
        f1 = _make_flow(flow_id="f1", title="Login")
        f2 = _make_flow(flow_id="f2", title="Signup")
        update_coverage(f1, knowledge_store, "green")
        update_coverage(f2, knowledge_store, "green")
        entry = knowledge_store.get(EntryKind.COVERAGE_MAP, "coverage")
        assert entry is not None
        assert len(entry.payload["green"]) == 2
