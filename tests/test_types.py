from dataclasses import asdict

from e2e_agent.enums import ErrorKind
from e2e_agent.types import ToolResult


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
        ok=False, error="x", error_kind=ErrorKind.FORBIDDEN,
        warnings=["w1"], metadata={"k": "v"},
    )
    d = asdict(r)
    assert d["error_kind"] == ErrorKind.FORBIDDEN  # asdict preserves enum
    assert d["warnings"] == ["w1"]
    assert d["metadata"] == {"k": "v"}
