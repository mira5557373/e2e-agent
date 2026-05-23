# tests/test_recipe_matcher.py
"""Tests for recipe matching — constraint parsing, version comparison, scoring."""

from __future__ import annotations

from e2e_agent.recipes.matcher import parse_dep_constraint


class TestParseDepConstraint:
    def test_bare_name(self):
        dc = parse_dep_constraint("next")
        assert dc.name == "next"
        assert dc.op == "any"
        assert dc.version is None

    def test_gte_major(self):
        dc = parse_dep_constraint("next-auth@>=4")
        assert dc.name == "next-auth"
        assert dc.op == ">="
        assert dc.version == (4,)

    def test_gte_full(self):
        dc = parse_dep_constraint("next-auth@>=4.22.1")
        assert dc.name == "next-auth"
        assert dc.op == ">="
        assert dc.version == (4, 22, 1)

    def test_lt(self):
        dc = parse_dep_constraint("next@<15")
        assert dc.op == "<"
        assert dc.version == (15,)

    def test_gt(self):
        dc = parse_dep_constraint("react@>17")
        assert dc.op == ">"
        assert dc.version == (17,)

    def test_lte(self):
        dc = parse_dep_constraint("react@<=18")
        assert dc.op == "<="
        assert dc.version == (18,)

    def test_exact(self):
        dc = parse_dep_constraint("react@=18.2.0")
        assert dc.op == "="
        assert dc.version == (18, 2, 0)

    def test_implicit_exact(self):
        dc = parse_dep_constraint("react@18.2.0")
        assert dc.op == "="
        assert dc.version == (18, 2, 0)

    def test_scoped_bare(self):
        dc = parse_dep_constraint("@auth0/nextjs-auth0")
        assert dc.name == "@auth0/nextjs-auth0"
        assert dc.op == "any"
        assert dc.version is None

    def test_scoped_with_version(self):
        dc = parse_dep_constraint("@auth/core@>=1")
        assert dc.name == "@auth/core"
        assert dc.op == ">="
        assert dc.version == (1,)

    def test_prerelease_stripped(self):
        dc = parse_dep_constraint("next-auth@>=5.0.0-beta.25")
        assert dc.version == (5, 0, 0)

    def test_empty_string(self):
        dc = parse_dep_constraint("")
        assert dc.name == ""
        assert dc.op == "any"
        assert dc.version is None
