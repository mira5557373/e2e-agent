# tests/test_recipe_matcher.py
"""Tests for recipe matching — constraint parsing, version comparison, scoring."""

from __future__ import annotations

from e2e_agent.indexer.types import FrameworkFingerprint
from e2e_agent.recipes.matcher import (
    check_dep_match,
    parse_dep_constraint,
    score_recipe,
    select_best_recipes,
)
from e2e_agent.recipes.types import DepConstraint, Recipe, RecipeConcern, RecipeMatch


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


class TestCheckDepMatch:
    def test_present_any(self):
        dc = DepConstraint(name="next", op="any", version=None)
        assert check_dep_match(dc, {"next": "^14.0.0"}) is True

    def test_missing(self):
        dc = DepConstraint(name="next-auth", op="any", version=None)
        assert check_dep_match(dc, {"next": "^14.0.0"}) is False

    def test_gte_match(self):
        dc = DepConstraint(name="next-auth", op=">=", version=(4,))
        assert check_dep_match(dc, {"next-auth": "^4.22.1"}) is True

    def test_gte_no_match(self):
        dc = DepConstraint(name="next-auth", op=">=", version=(5,))
        assert check_dep_match(dc, {"next-auth": "^4.22.1"}) is False

    def test_lt_match(self):
        dc = DepConstraint(name="next", op="<", version=(15,))
        assert check_dep_match(dc, {"next": "^14.2.0"}) is True

    def test_lt_no_match(self):
        dc = DepConstraint(name="next", op="<", version=(14,))
        assert check_dep_match(dc, {"next": "^14.2.0"}) is False

    def test_exact_prefix_match(self):
        dc = DepConstraint(name="react", op="=", version=(18,))
        assert check_dep_match(dc, {"react": "^18.2.0"}) is True

    def test_exact_prefix_no_match(self):
        dc = DepConstraint(name="react", op="=", version=(17,))
        assert check_dep_match(dc, {"react": "^18.2.0"}) is False

    def test_star_version(self):
        dc = DepConstraint(name="next-auth", op=">=", version=(4,))
        assert check_dep_match(dc, {"next-auth": "*"}) is False

    def test_latest_version(self):
        dc = DepConstraint(name="next-auth", op=">=", version=(4,))
        assert check_dep_match(dc, {"next-auth": "latest"}) is False

    def test_tilde_cleaned(self):
        dc = DepConstraint(name="next-auth", op=">=", version=(4,))
        assert check_dep_match(dc, {"next-auth": "~4.22.1"}) is True

    def test_workspace_protocol(self):
        dc = DepConstraint(name="next-auth", op=">=", version=(4,))
        assert check_dep_match(dc, {"next-auth": "workspace:^4.22.1"}) is True

    def test_v_prefix_version(self):
        dc = DepConstraint(name="next-auth", op=">=", version=(4,))
        assert check_dep_match(dc, {"next-auth": "v4.22.1"}) is True

    def test_gte_boundary(self):
        dc = DepConstraint(name="next-auth", op=">=", version=(5,))
        assert check_dep_match(dc, {"next-auth": "^5.0.0-beta.25"}) is True

    def test_lt_boundary(self):
        dc = DepConstraint(name="next-auth", op="<", version=(5,))
        assert check_dep_match(dc, {"next-auth": "^5.0.0"}) is False

    def test_gt_match(self):
        dc = DepConstraint(name="react", op=">", version=(17,))
        assert check_dep_match(dc, {"react": "^18.2.0"}) is True

    def test_lte_match(self):
        dc = DepConstraint(name="react", op="<=", version=(18,))
        assert check_dep_match(dc, {"react": "^18.0.0"}) is True


class TestScoreRecipe:
    def test_all_match(self):
        recipe = Recipe(
            name="test",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(
                dependencies=[DepConstraint(name="next-auth", op=">=", version=(4,))],
                framework="nextjs",
            ),
        )
        fp = FrameworkFingerprint(
            name="nextjs", dependencies={"next-auth": "^4.22.1", "next": "^14.0.0"}
        )
        result = score_recipe(recipe, fp)
        assert result.matched is True
        assert result.score == 2

    def test_framework_mismatch(self):
        recipe = Recipe(
            name="test",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(framework="nextjs"),
        )
        fp = FrameworkFingerprint(name="generic")
        result = score_recipe(recipe, fp)
        assert result.matched is False
        assert "framework" in result.unmatched[0]

    def test_dep_mismatch(self):
        recipe = Recipe(
            name="test",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(
                dependencies=[DepConstraint(name="next-auth", op=">=", version=(5,))],
            ),
        )
        fp = FrameworkFingerprint(name="nextjs", dependencies={"next-auth": "^4.22.1"})
        result = score_recipe(recipe, fp)
        assert result.matched is False

    def test_config_file_mismatch(self):
        recipe = Recipe(
            name="test",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(config_files=["next.config.js"]),
        )
        fp = FrameworkFingerprint(name="nextjs", config_files=[])
        result = score_recipe(recipe, fp)
        assert result.matched is False
        assert "config_file" in result.unmatched[0]

    def test_no_constraints_matches_score_zero(self):
        recipe = Recipe(
            name="test",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(),
        )
        fp = FrameworkFingerprint(name="generic")
        result = score_recipe(recipe, fp)
        assert result.matched is True
        assert result.score == 0

    def test_config_file_match(self):
        recipe = Recipe(
            name="test",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(config_files=["next.config.js"]),
        )
        fp = FrameworkFingerprint(name="nextjs", config_files=["next.config.js", "tsconfig.json"])
        result = score_recipe(recipe, fp)
        assert result.matched is True
        assert result.score == 1

    def test_multiple_deps_all_must_match(self):
        recipe = Recipe(
            name="test",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(
                dependencies=[
                    DepConstraint(name="next-auth", op=">=", version=(4,)),
                    DepConstraint(name="next", op="any", version=None),
                ],
            ),
        )
        fp = FrameworkFingerprint(
            name="nextjs", dependencies={"next-auth": "^4.22.1", "next": "^14.0.0"}
        )
        result = score_recipe(recipe, fp)
        assert result.matched is True
        assert result.score == 2

    def test_partial_dep_match_fails(self):
        recipe = Recipe(
            name="test",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(
                dependencies=[
                    DepConstraint(name="next-auth", op=">=", version=(4,)),
                    DepConstraint(name="missing-pkg", op="any", version=None),
                ],
            ),
        )
        fp = FrameworkFingerprint(name="nextjs", dependencies={"next-auth": "^4.22.1"})
        result = score_recipe(recipe, fp)
        assert result.matched is False

    def test_all_three_constraint_types(self):
        recipe = Recipe(
            name="test",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(
                dependencies=[DepConstraint(name="next-auth", op=">=", version=(4,))],
                config_files=["next.config.js"],
                framework="nextjs",
            ),
        )
        fp = FrameworkFingerprint(
            name="nextjs",
            dependencies={"next-auth": "^4.22.1"},
            config_files=["next.config.js", "tsconfig.json"],
        )
        result = score_recipe(recipe, fp)
        assert result.matched is True
        assert result.score == 3


class TestSelectBestRecipes:
    def test_highest_score_wins(self):
        generic_auth = Recipe(
            name="generic-auth",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(),
        )
        specific_auth = Recipe(
            name="next-auth",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(
                dependencies=[DepConstraint(name="next-auth", op=">=", version=(4,))],
                framework="nextjs",
            ),
        )
        fp = FrameworkFingerprint(name="nextjs", dependencies={"next-auth": "^4.22.1"})
        result = select_best_recipes([generic_auth, specific_auth], fp)
        assert result[RecipeConcern.AUTH].name == "next-auth"

    def test_multiple_concerns(self):
        auth = Recipe(name="auth", concern=RecipeConcern.AUTH, match=RecipeMatch())
        payment = Recipe(name="payment", concern=RecipeConcern.PAYMENT, match=RecipeMatch())
        fp = FrameworkFingerprint(name="generic")
        result = select_best_recipes([auth, payment], fp)
        assert RecipeConcern.AUTH in result
        assert RecipeConcern.PAYMENT in result

    def test_unmatched_excluded(self):
        recipe = Recipe(
            name="next-auth",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(framework="nextjs"),
        )
        fp = FrameworkFingerprint(name="generic")
        result = select_best_recipes([recipe], fp)
        assert result == {}

    def test_empty_input(self):
        fp = FrameworkFingerprint(name="generic")
        result = select_best_recipes([], fp)
        assert result == {}

    def test_first_wins_on_tie(self):
        a = Recipe(name="a", concern=RecipeConcern.AUTH, match=RecipeMatch())
        b = Recipe(name="b", concern=RecipeConcern.AUTH, match=RecipeMatch())
        fp = FrameworkFingerprint(name="generic")
        result = select_best_recipes([a, b], fp)
        assert result[RecipeConcern.AUTH].name == "a"
