"""Tests for PAT scope validation (spec §11)."""

from __future__ import annotations

import pytest


class TestPATScope:
    def test_scope_values(self):
        from e2e_agent.service.auth.scopes import PATScope

        assert PATScope.READ_PROJECT == "read:project"
        assert PATScope.WRITE_PROJECT == "write:project"
        assert PATScope.CREATE_JOB == "create:job"
        assert PATScope.ADMIN == "admin"

    def test_scope_is_str_enum(self):
        from e2e_agent.service.auth.scopes import PATScope

        assert isinstance(PATScope.ADMIN, str)


class TestValidateScopes:
    def test_valid_scopes(self):
        from e2e_agent.service.auth.scopes import PATScope, validate_scopes

        result = validate_scopes(["read:project", "create:job"])
        assert result == [PATScope.READ_PROJECT, PATScope.CREATE_JOB]

    def test_invalid_scope_raises(self):
        from e2e_agent.service.auth.scopes import validate_scopes

        with pytest.raises(ValueError, match="unknown scope"):
            validate_scopes(["read:project", "invalid:scope"])

    def test_empty_list(self):
        from e2e_agent.service.auth.scopes import validate_scopes

        assert validate_scopes([]) == []

    def test_all_scopes_valid(self):
        from e2e_agent.service.auth.scopes import PATScope, validate_scopes

        all_values = [s.value for s in PATScope]
        result = validate_scopes(all_values)
        assert len(result) == len(PATScope)


class TestCheckScope:
    def test_scope_present(self):
        from e2e_agent.service.auth.scopes import PATScope, check_scope

        assert check_scope([PATScope.READ_PROJECT, PATScope.CREATE_JOB], PATScope.READ_PROJECT)

    def test_scope_missing(self):
        from e2e_agent.service.auth.scopes import PATScope, check_scope

        assert not check_scope([PATScope.READ_PROJECT], PATScope.ADMIN)

    def test_admin_implies_all(self):
        from e2e_agent.service.auth.scopes import PATScope, check_scope

        assert check_scope([PATScope.ADMIN], PATScope.READ_PROJECT)
        assert check_scope([PATScope.ADMIN], PATScope.WRITE_PROJECT)
        assert check_scope([PATScope.ADMIN], PATScope.CREATE_JOB)

    def test_empty_scopes(self):
        from e2e_agent.service.auth.scopes import PATScope, check_scope

        assert not check_scope([], PATScope.READ_PROJECT)
