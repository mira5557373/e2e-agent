# tests/test_recipe_resolver.py
"""Tests for recipe resolver — name-based lookup and prompt formatting."""

from __future__ import annotations

from e2e_agent.enums import EntryKind
from e2e_agent.recipes.resolver import format_recipes_excerpt, resolve_login_recipe
from e2e_agent.recipes.types import Recipe, RecipeConcern, RecipeMatch


class TestResolveLoginRecipe:
    def test_finds_builtin_by_name(self):
        recipe = resolve_login_recipe("next-auth")
        assert recipe is not None
        assert recipe.name == "next-auth"
        assert recipe.concern == RecipeConcern.AUTH

    def test_finds_all_builtins(self):
        for name in (
            "next-auth",
            "nextauth-v5",
            "auth0",
            "clerk",
            "supabase-auth",
            "stripe-checkout",
        ):
            recipe = resolve_login_recipe(name)
            assert recipe is not None, f"builtin {name} not found"

    def test_returns_none_for_unknown(self):
        assert resolve_login_recipe("nonexistent") is None

    def test_store_overrides_builtin(self, knowledge_store):
        custom_payload = {
            "name": "next-auth",
            "concern": "auth",
            "prompt_context": "Custom project override.",
        }
        knowledge_store.put(
            kind=EntryKind.LOGIN_RECIPES,
            key="next-auth",
            sha="custom-sha",
            payload=custom_payload,
        )
        recipe = resolve_login_recipe("next-auth", store=knowledge_store)
        assert recipe is not None
        assert recipe.prompt_context == "Custom project override."

    def test_store_miss_falls_to_builtin(self, knowledge_store):
        recipe = resolve_login_recipe("next-auth", store=knowledge_store)
        assert recipe is not None
        assert recipe.name == "next-auth"
        assert "NextAuth v4" in recipe.prompt_context

    def test_store_custom_recipe(self, knowledge_store):
        custom_payload = {
            "name": "custom-auth",
            "concern": "auth",
            "login_template": "// custom login",
            "prompt_context": "Custom auth system.",
        }
        knowledge_store.put(
            kind=EntryKind.LOGIN_RECIPES,
            key="custom-auth",
            sha="custom-sha",
            payload=custom_payload,
        )
        recipe = resolve_login_recipe("custom-auth", store=knowledge_store)
        assert recipe is not None
        assert recipe.login_template == "// custom login"


class TestFormatRecipesExcerpt:
    def test_empty(self):
        assert format_recipes_excerpt({}) == ""

    def test_single_with_login_template(self):
        recipe = Recipe(
            name="test-auth",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(),
            prompt_context="Uses test auth.",
            login_template="// login code",
        )
        result = format_recipes_excerpt({RecipeConcern.AUTH: recipe})
        assert "## test-auth (auth)" in result
        assert "Uses test auth." in result
        assert "```typescript" in result
        assert "// login code" in result

    def test_no_login_template(self):
        recipe = Recipe(
            name="stripe",
            concern=RecipeConcern.PAYMENT,
            match=RecipeMatch(),
            prompt_context="Uses Stripe.",
        )
        result = format_recipes_excerpt({RecipeConcern.PAYMENT: recipe})
        assert "```typescript" not in result
        assert "Uses Stripe." in result

    def test_multiple_concerns_sorted(self):
        auth = Recipe(
            name="auth",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(),
            prompt_context="Auth.",
        )
        payment = Recipe(
            name="pay",
            concern=RecipeConcern.PAYMENT,
            match=RecipeMatch(),
            prompt_context="Pay.",
        )
        result = format_recipes_excerpt({RecipeConcern.PAYMENT: payment, RecipeConcern.AUTH: auth})
        auth_idx = result.index("## auth")
        pay_idx = result.index("## pay")
        assert auth_idx < pay_idx

    def test_no_prompt_context(self):
        recipe = Recipe(
            name="bare",
            concern=RecipeConcern.AUTH,
            match=RecipeMatch(),
            login_template="// login",
        )
        result = format_recipes_excerpt({RecipeConcern.AUTH: recipe})
        assert "## bare (auth)" in result
        assert "// login" in result
