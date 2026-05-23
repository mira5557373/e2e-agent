# tests/test_recipe_types.py
"""Tests for recipe type definitions."""

from __future__ import annotations

import pytest

from e2e_agent.exceptions import E2eAgentError, RecipeError
from e2e_agent.recipes.types import (
    DepConstraint,
    MatchResult,
    Recipe,
    RecipeConcern,
    RecipeMatch,
)


class TestRecipeConcern:
    def test_auth_value(self):
        assert RecipeConcern.AUTH == "auth"

    def test_payment_value(self):
        assert RecipeConcern.PAYMENT == "payment"

    def test_file_upload_value(self):
        assert RecipeConcern.FILE_UPLOAD == "file_upload"

    def test_is_str_enum(self):
        assert isinstance(RecipeConcern.AUTH, str)


class TestDepConstraint:
    def test_construction(self):
        dc = DepConstraint(name="next-auth", op=">=", version=(4,))
        assert dc.name == "next-auth"
        assert dc.op == ">="
        assert dc.version == (4,)

    def test_any_version(self):
        dc = DepConstraint(name="next", op="any", version=None)
        assert dc.op == "any"
        assert dc.version is None

    def test_multi_part_version(self):
        dc = DepConstraint(name="react", op="=", version=(18, 2, 0))
        assert dc.version == (18, 2, 0)


class TestRecipeMatch:
    def test_defaults(self):
        m = RecipeMatch()
        assert m.dependencies == []
        assert m.config_files == []
        assert m.framework is None

    def test_with_constraints(self):
        dc = DepConstraint(name="next", op="any", version=None)
        m = RecipeMatch(
            dependencies=[dc],
            config_files=["next.config.js"],
            framework="nextjs",
        )
        assert len(m.dependencies) == 1
        assert m.config_files == ["next.config.js"]
        assert m.framework == "nextjs"


class TestRecipe:
    def test_minimal(self):
        r = Recipe(
            name="next-auth",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(),
        )
        assert r.name == "next-auth"
        assert r.concern == RecipeConcern.AUTH
        assert r.login_template is None
        assert r.prompt_context == ""
        assert r.version == 1

    def test_all_fields(self):
        r = Recipe(
            name="next-auth",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(),
            login_template="// login code",
            prompt_context="Uses NextAuth.",
            version=2,
        )
        assert r.login_template == "// login code"
        assert r.prompt_context == "Uses NextAuth."
        assert r.version == 2


class TestMatchResult:
    def test_matched(self):
        mr = MatchResult(recipe_name="next-auth", matched=True, score=3)
        assert mr.matched is True
        assert mr.score == 3
        assert mr.unmatched == []

    def test_unmatched(self):
        mr = MatchResult(
            recipe_name="next-auth",
            matched=False,
            score=0,
            unmatched=["dependency: next-auth"],
        )
        assert mr.matched is False
        assert mr.unmatched == ["dependency: next-auth"]


class TestRecipeError:
    def test_is_e2e_agent_error(self):
        assert issubclass(RecipeError, E2eAgentError)

    def test_message(self):
        err = RecipeError("bad recipe")
        assert str(err) == "bad recipe"

    def test_raise_catch(self):
        with pytest.raises(RecipeError, match="missing field"):
            raise RecipeError("missing field: name")


class TestRecipePackageExports:
    def test_recipes_package_imports(self):
        from e2e_agent.recipes import (
            DepConstraint,  # noqa: F401
            MatchResult,  # noqa: F401
            Recipe,
            RecipeConcern,
            RecipeMatch,  # noqa: F401
            check_dep_match,  # noqa: F401
            format_recipes_excerpt,  # noqa: F401
            load_builtin_recipes,  # noqa: F401
            load_recipe_file,  # noqa: F401
            parse_dep_constraint,  # noqa: F401
            parse_recipe_dict,  # noqa: F401
            resolve_login_recipe,  # noqa: F401
            score_recipe,  # noqa: F401
            select_best_recipes,  # noqa: F401
        )

        assert Recipe is not None
        assert RecipeConcern is not None

    def test_recipes_all_complete(self):
        import e2e_agent.recipes as pkg

        expected = {
            "DepConstraint",
            "MatchResult",
            "Recipe",
            "RecipeConcern",
            "RecipeMatch",
            "check_dep_match",
            "format_recipes_excerpt",
            "load_builtin_recipes",
            "load_recipe_file",
            "parse_dep_constraint",
            "parse_recipe_dict",
            "resolve_login_recipe",
            "score_recipe",
            "select_best_recipes",
        }
        assert expected <= set(pkg.__all__)

    def test_root_package_exports(self):
        from e2e_agent import Recipe, RecipeConcern, RecipeError

        assert Recipe is not None
        assert RecipeConcern is not None
        assert RecipeError is not None

    def test_root_all_includes_recipe_types(self):
        import e2e_agent

        assert "Recipe" in e2e_agent.__all__
        assert "RecipeConcern" in e2e_agent.__all__
        assert "RecipeError" in e2e_agent.__all__
