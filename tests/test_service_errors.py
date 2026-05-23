"""Tests for ServiceError exception."""

from __future__ import annotations

from e2e_agent.exceptions import E2eAgentError, ServiceError


class TestServiceError:
    def test_is_e2e_agent_error_subclass(self):
        assert issubclass(ServiceError, E2eAgentError)

    def test_default_status_code(self):
        err = ServiceError("something went wrong")
        assert err.status_code == 500
        assert str(err) == "something went wrong"

    def test_custom_status_code(self):
        err = ServiceError("not found", status_code=404)
        assert err.status_code == 404

    def test_importable_from_root(self):
        from e2e_agent import ServiceError as RootServiceError

        assert RootServiceError is ServiceError
