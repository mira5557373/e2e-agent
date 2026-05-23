"""Tests for per-endpoint rate limit rule matching (spec §9.5)."""

from __future__ import annotations


class TestMatchRule:
    def test_matches_auth_endpoint(self):
        from e2e_agent.service.auth.rate_limit import DEFAULT_RULES, FALLBACK_RULE, match_rule

        rule = match_rule("/auth/login", "POST", DEFAULT_RULES, FALLBACK_RULE)
        assert rule is not None
        assert rule.name == "auth"
        assert rule.max_requests == 10
        assert rule.window_seconds == 60

    def test_matches_project_create(self):
        from e2e_agent.service.auth.rate_limit import DEFAULT_RULES, FALLBACK_RULE, match_rule

        rule = match_rule("/projects", "POST", DEFAULT_RULES, FALLBACK_RULE)
        assert rule is not None
        assert rule.name == "project-create"
        assert rule.max_requests == 5
        assert rule.window_seconds == 3600

    def test_fallback_for_other_post(self):
        from e2e_agent.service.auth.rate_limit import DEFAULT_RULES, FALLBACK_RULE, match_rule

        rule = match_rule("/jobs/123/cancel", "POST", DEFAULT_RULES, FALLBACK_RULE)
        assert rule is not None
        assert rule.name == "default"
        assert rule.max_requests == 60

    def test_returns_none_for_get(self):
        from e2e_agent.service.auth.rate_limit import DEFAULT_RULES, FALLBACK_RULE, match_rule

        rule = match_rule("/projects", "GET", DEFAULT_RULES, FALLBACK_RULE)
        assert rule is None

    def test_most_specific_prefix_wins(self):
        from e2e_agent.service.auth.rate_limit import FALLBACK_RULE, RateLimitRule, match_rule

        rules = [
            RateLimitRule(path_prefix="/api", max_requests=100, window_seconds=60, name="api"),
            RateLimitRule(
                path_prefix="/api/admin",
                max_requests=10,
                window_seconds=60,
                name="api-admin",
            ),
        ]
        rule = match_rule("/api/admin/jobs", "POST", rules, FALLBACK_RULE)
        assert rule is not None
        assert rule.name == "api-admin"

    def test_project_create_does_not_match_job_create(self):
        from e2e_agent.service.auth.rate_limit import DEFAULT_RULES, FALLBACK_RULE, match_rule

        rule = match_rule("/projects/abc-123/jobs", "POST", DEFAULT_RULES, FALLBACK_RULE)
        assert rule is not None
        assert rule.name != "project-create"
        assert rule.name == "default"


class TestRateLimitRule:
    def test_defaults(self):
        from e2e_agent.service.auth.rate_limit import RateLimitRule

        rule = RateLimitRule(path_prefix="/test", max_requests=10, window_seconds=60, name="test")
        assert "POST" in rule.methods
        assert "GET" not in rule.methods

    def test_custom_methods(self):
        from e2e_agent.service.auth.rate_limit import RateLimitRule

        rule = RateLimitRule(
            path_prefix="/test",
            max_requests=10,
            window_seconds=60,
            methods=frozenset({"GET"}),
            name="test",
        )
        assert "GET" in rule.methods
        assert "POST" not in rule.methods
