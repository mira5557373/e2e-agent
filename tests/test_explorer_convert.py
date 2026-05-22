"""Tests for CandidateFlow -> FlowSpec conversion."""

from e2e_agent.explorer.convert import candidate_to_flowspec
from e2e_agent.explorer.types import CandidateFlow
from e2e_agent.types import SCHEMA_VERSION, FlowSpec


def _cf(**overrides) -> CandidateFlow:
    defaults = dict(
        route="/about",
        title="About page navigation",
        intent="about_navigation",
        priority="p2",
    )
    defaults.update(overrides)
    return CandidateFlow(**defaults)


def test_returns_flowspec():
    result = candidate_to_flowspec(_cf(), "http://localhost:3000")
    assert isinstance(result, FlowSpec)


def test_generates_ulid_id():
    result = candidate_to_flowspec(_cf(), "http://localhost:3000")
    assert len(result.id) == 26
    assert result.id.isalnum()


def test_explicit_flow_id():
    result = candidate_to_flowspec(_cf(), "http://localhost:3000", flow_id="custom-id")
    assert result.id == "custom-id"


def test_absolute_start_url():
    result = candidate_to_flowspec(_cf(route="/about"), "http://localhost:3000")
    assert result.start_url == "http://localhost:3000/about"


def test_absolute_start_url_trailing_slash():
    result = candidate_to_flowspec(_cf(route="/about"), "http://localhost:3000/")
    assert result.start_url == "http://localhost:3000/about"


def test_root_route_url():
    result = candidate_to_flowspec(_cf(route="/"), "http://localhost:3000")
    assert result.start_url == "http://localhost:3000/"


def test_copies_title():
    result = candidate_to_flowspec(_cf(title="Login flow"), "http://localhost:3000")
    assert result.title == "Login flow"


def test_copies_priority():
    result = candidate_to_flowspec(_cf(priority="p0"), "http://localhost:3000")
    assert result.priority == "p0"


def test_copies_role():
    result = candidate_to_flowspec(_cf(role="admin"), "http://localhost:3000")
    assert result.role == "admin"


def test_none_role_default():
    result = candidate_to_flowspec(_cf(), "http://localhost:3000")
    assert result.role is None


def test_copies_all_list_fields():
    cf = _cf(
        prerequisites=["login"],
        required_fixtures=["auth"],
        must_assert=["page loads"],
        related_routes=["/about"],
        related_files=["app/about/page.tsx"],
        tags=["static"],
    )
    result = candidate_to_flowspec(cf, "http://localhost:3000")
    assert result.prerequisites == ["login"]
    assert result.required_fixtures == ["auth"]
    assert result.must_assert == ["page loads"]
    assert result.related_routes == ["/about"]
    assert result.related_files == ["app/about/page.tsx"]
    assert result.tags == ["static"]


def test_copies_required_data():
    cf = _cf(required_data={"email": "test@example.com"})
    result = candidate_to_flowspec(cf, "http://localhost:3000")
    assert result.required_data == {"email": "test@example.com"}


def test_estimated_tokens_by_priority():
    p0 = candidate_to_flowspec(_cf(priority="p0"), "http://localhost:3000")
    p1 = candidate_to_flowspec(_cf(priority="p1"), "http://localhost:3000")
    p2 = candidate_to_flowspec(_cf(priority="p2"), "http://localhost:3000")
    assert p0.estimated_tokens > p1.estimated_tokens
    assert p1.estimated_tokens > p2.estimated_tokens
    assert p0.estimated_tokens == 5000
    assert p1.estimated_tokens == 3000
    assert p2.estimated_tokens == 1500


def test_schema_version():
    result = candidate_to_flowspec(_cf(), "http://localhost:3000")
    assert result.version == SCHEMA_VERSION


def test_human_hints_empty():
    result = candidate_to_flowspec(_cf(), "http://localhost:3000")
    assert result.human_hints == []


def test_human_hints_passed_through():
    cf = _cf(human_hints=["focus on error states", "check mobile"])
    result = candidate_to_flowspec(cf, "http://localhost:3000")
    assert result.human_hints == ["focus on error states", "check mobile"]


def test_unique_ids_per_call():
    r1 = candidate_to_flowspec(_cf(), "http://localhost:3000")
    r2 = candidate_to_flowspec(_cf(), "http://localhost:3000")
    assert r1.id != r2.id
