# e2e_agent/recipes/matcher.py
"""Recipe matching: constraint parsing, fingerprint scoring, best-per-concern selection."""

from __future__ import annotations

from e2e_agent.recipes.types import DepConstraint

_OPS = (">=", "<=", ">", "<", "=")


def parse_dep_constraint(raw: str) -> DepConstraint:
    """Parse 'pkg@>=4' or '@scope/pkg@>=4' into a DepConstraint."""
    if raw.startswith("@"):
        at_idx = raw.find("@", 1)
        if at_idx == -1:
            return DepConstraint(name=raw, op="any", version=None)
        name = raw[:at_idx]
        constraint = raw[at_idx + 1 :]
    else:
        at_idx = raw.find("@")
        if at_idx == -1:
            return DepConstraint(name=raw, op="any", version=None)
        name = raw[:at_idx]
        constraint = raw[at_idx + 1 :]

    for op in _OPS:
        if constraint.startswith(op):
            ver_str = constraint[len(op) :]
            return DepConstraint(name=name, op=op, version=_parse_version(ver_str))

    return DepConstraint(name=name, op="=", version=_parse_version(constraint))


def _parse_version(ver_str: str) -> tuple[int, ...]:
    """Parse '4.22.1-beta.25' -> (4, 22, 1), ignoring pre-release tags."""
    base = ver_str.split("-")[0]
    parts: list[int] = []
    for part in base.split("."):
        try:
            parts.append(int(part))
        except ValueError:
            break
    return tuple(parts) if parts else (0,)
