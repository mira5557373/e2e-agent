"""Author subagent: produces DraftSpecs from FlowSpecs (spec section 5.2)."""

from e2e_agent.author.fixtures import (
    detect_fixture_status,
    scaffold_auth_fixture,
    scaffold_test_fixtures,
)
from e2e_agent.author.path import derive_spec_path, flow_group, flow_slug
from e2e_agent.author.repair import apply_failure_fix, generate_repair_diff
from e2e_agent.author.session import AuthorSession
from e2e_agent.author.template import (
    build_selectors_used,
    extract_imports,
    render_assertion,
    render_spec,
    selector_for_button,
    selector_for_field,
)
from e2e_agent.author.types import (
    AuthorConfig,
    AuthorResult,
    FixtureStatus,
    RepairContext,
    ValidationResult,
)
from e2e_agent.author.validate import run_validation_loop

__all__ = [
    "AuthorConfig",
    "AuthorResult",
    "AuthorSession",
    "FixtureStatus",
    "RepairContext",
    "ValidationResult",
    "apply_failure_fix",
    "build_selectors_used",
    "derive_spec_path",
    "detect_fixture_status",
    "extract_imports",
    "flow_group",
    "flow_slug",
    "generate_repair_diff",
    "render_assertion",
    "render_spec",
    "run_validation_loop",
    "scaffold_auth_fixture",
    "scaffold_test_fixtures",
    "selector_for_button",
    "selector_for_field",
]
