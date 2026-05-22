from dataclasses import asdict

from e2e_agent.enums import EntryKind, ErrorKind, FailureKind
from e2e_agent.types import (
    SCHEMA_VERSION,
    BudgetUsage,
    ClassifiedFailure,
    DraftSpec,
    FailureSummary,
    FlowSpec,
    JobSpec,
    KnowledgeEntry,
    RunArtifacts,
    RunReport,
    ToolResult,
)


def test_tool_result_ok():
    r: ToolResult[int] = ToolResult(ok=True, value=42, duration_ms=5)
    assert r.ok
    assert r.value == 42
    assert r.error is None
    assert r.error_kind is None
    assert r.warnings == []
    assert r.metadata == {}
    assert r.tool_version == 1


def test_tool_result_error():
    r: ToolResult[None] = ToolResult(
        ok=False,
        error="selector 'foo' not found",
        error_kind=ErrorKind.NOT_FOUND,
        duration_ms=120,
        correlation_id="author-001",
    )
    assert not r.ok
    assert r.value is None
    assert r.error_kind == ErrorKind.NOT_FOUND


def test_tool_result_warnings_default_isolated():
    # Default-factory list must NOT be shared between instances
    a: ToolResult[int] = ToolResult(ok=True, value=1)
    b: ToolResult[int] = ToolResult(ok=True, value=2)
    a.warnings.append("careful")
    assert b.warnings == []


def test_tool_result_serializable():
    r: ToolResult[int] = ToolResult(
        ok=False,
        error="x",
        error_kind=ErrorKind.FORBIDDEN,
        warnings=["w1"],
        metadata={"k": "v"},
    )
    d = asdict(r)
    assert d["error_kind"] == ErrorKind.FORBIDDEN  # asdict preserves enum
    assert d["warnings"] == ["w1"]
    assert d["metadata"] == {"k": "v"}


def test_viewport_defaults():
    from e2e_agent.types import Viewport

    vp = Viewport(name="desktop", width=1280, height=800)
    assert vp.device_scale_factor == 1.0
    assert vp.is_mobile is False


def test_budget_config_defaults_match_spec_p1():
    from e2e_agent.types import BudgetConfig

    # Spec §4.6 single-dim defaults for P1
    bc = BudgetConfig()
    assert bc.tokens_per_job == 500_000
    assert bc.wall_time_min == 30
    assert bc.iterations_per_flow == 8
    assert bc.concurrency == 3  # default for the type; P1 forces 1 at job dispatch
    assert bc.flake_runs == 3
    assert bc.per_spec_exec_timeout_s == 300
    assert bc.pricing_overrides == {}


def test_auth_role_minimal():
    from e2e_agent.types import AuthRole

    role = AuthRole(name="user", env_email="E2E_USER_EMAIL", env_password="E2E_USER_PASSWORD")
    assert role.storage_state_path is None
    assert role.login_recipe is None


def test_runner_config_defaults():
    from e2e_agent.types import RunnerConfig

    rc = RunnerConfig()
    assert rc.mode == "managed"
    assert rc.workers == 1
    assert rc.headed is False
    assert rc.base_branch is None


def test_flow_spec_construction():
    fs = FlowSpec(
        id="checkout-guest-single",
        title="Guest checkout — single item",
        start_url="https://example.com/checkout",
        role=None,
        priority="p0",
        prerequisites=["cart has 1 item"],
        required_data={"items": 1},
        required_fixtures=["seed:product:hat"],
        must_assert=["order confirmation page reached"],
        related_routes=["/checkout", "/cart"],
        related_files=["app/checkout/page.tsx"],
        estimated_tokens=8000,
        tags=["p0", "checkout"],
    )
    assert fs.version == SCHEMA_VERSION
    assert fs.human_hints == []


def test_draft_spec_construction():
    ds = DraftSpec(
        path="tests/checkout/guest-single.spec.ts",
        content="import { test } from '@playwright/test';",
        imports=["@playwright/test"],
        fixtures_used=["seedCart"],
        page_object_deps=[],
        selectors_used={"checkout_button": "getByRole('button', { name: /check out/i })"},
        assertion_plan=["URL contains /confirmation"],
    )
    assert ds.version == SCHEMA_VERSION


def test_classified_failure_construction():
    cf = ClassifiedFailure(
        kind=FailureKind.SELECTOR_NOT_FOUND,
        confidence=0.85,
        rationale="locator did not match any element",
        suggested_fix="selector_swap",
    )
    assert cf.kind == FailureKind.SELECTOR_NOT_FOUND


def test_run_report_status_literal():
    rr = RunReport(
        flow_id="x",
        test_id="abc123",
        status="green",
        iterations=2,
        flake_runs_passed=3,
        duration_ms=4000,
        playwright_version="1.50.0",
        final_path="tests/x.spec.ts",
        failure=None,
        artifacts=RunArtifacts(
            trace_zip_url=None,
            video_url=None,
            html_report_url=None,
            screenshots=[],
            har_url=None,
            raw_logs_url=None,
        ),
        cost=BudgetUsage(
            tokens={"explorer": 1000, "author": 2000, "debugger": 3000},
            usd={"explorer": 0.01, "author": 0.02, "debugger": 0.03},
            wall_seconds=120.5,
            iterations=2,
        ),
        diff_vs_prior_green=None,
    )
    assert rr.status == "green"


def test_job_spec_defaults():
    js = JobSpec(
        job_id="job_01HXY...",
        mode="run",
        prompt="test the checkout flow",
        scope=[],
        target_paths=[],
    )
    assert js.force_rerun is False


def test_failure_summary_top_n():
    fs = FailureSummary(
        classes=[
            ClassifiedFailure(
                kind=FailureKind.SELECTOR_NOT_FOUND,
                confidence=0.7,
                rationale="x",
                suggested_fix="selector_swap",
            ),
            ClassifiedFailure(
                kind=FailureKind.TIMING, confidence=0.2, rationale="y", suggested_fix="add_wait"
            ),
        ],
        excerpt="Locator missing",
        suggested_owner="test",
        screenshot_url=None,
        trace_url=None,
        console_log_url=None,
        network_log_url=None,
        raw_report_url="s3://...",
    )
    assert len(fs.classes) == 2
    assert fs.classes[0].confidence > fs.classes[1].confidence


def test_knowledge_entry_construction():
    entry = KnowledgeEntry(
        kind=EntryKind.SELECTOR_MAP,
        key="/login#email",
        sha="abc123def456",
        payload={"locator": "getByRole('textbox', {name: 'Email'})"},
    )
    assert entry.kind == EntryKind.SELECTOR_MAP
    assert entry.key == "/login#email"
    assert entry.sha == "abc123def456"
    assert entry.payload == {"locator": "getByRole('textbox', {name: 'Email'})"}
    assert entry.version_counter == 1
    assert entry.schema_version == SCHEMA_VERSION
    assert entry.size_bytes == 0


def test_knowledge_entry_timestamps_auto_set():
    entry = KnowledgeEntry(
        kind=EntryKind.CODE_SUMMARY,
        key="src/index.tsx",
        sha="deadbeef",
        payload={"summary": "main entry point"},
    )
    assert entry.created_at > 0
    assert entry.updated_at > 0
    assert entry.last_accessed_at > 0


def test_knowledge_entry_payload_isolation():
    payload = {"data": [1, 2, 3]}
    e1 = KnowledgeEntry(kind=EntryKind.FLAKY_NOTES, key="k1", sha="s1", payload=payload)
    e2 = KnowledgeEntry(kind=EntryKind.FLAKY_NOTES, key="k2", sha="s2", payload=payload)
    e1.payload["data"].append(4)
    assert e2.payload["data"] == [1, 2, 3, 4]  # dataclass shares refs (by design)
