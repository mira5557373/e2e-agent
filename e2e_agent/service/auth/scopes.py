"""PAT scope definitions and validation (spec §11)."""

from __future__ import annotations

from enum import StrEnum


class PATScope(StrEnum):
    READ_PROJECT = "read:project"
    WRITE_PROJECT = "write:project"
    CREATE_JOB = "create:job"
    ADMIN = "admin"


def validate_scopes(scopes: list[str]) -> list[PATScope]:
    """Validate and convert raw scope strings to PATScope enums.

    Raises ValueError for unknown scopes. Deduplicates while preserving order.
    """
    valid = {s.value for s in PATScope}
    seen: set[str] = set()
    result: list[PATScope] = []
    for s in scopes:
        if s not in valid:
            raise ValueError(f"unknown scope: {s!r}")
        if s not in seen:
            seen.add(s)
            result.append(PATScope(s))
    return result


def check_scope(token_scopes: list[PATScope], required: PATScope) -> bool:
    """Check whether *required* is satisfied by *token_scopes*.

    The ADMIN scope implicitly grants all other scopes.
    """
    if PATScope.ADMIN in token_scopes:
        return True
    return required in token_scopes
