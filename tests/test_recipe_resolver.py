# tests/test_recipe_resolver.py
"""Tests for recipe resolver — name-based lookup and prompt formatting."""

from __future__ import annotations

from e2e_agent.enums import EntryKind
from e2e_agent.recipes.resolver import resolve_login_recipe
from e2e_agent.recipes.types import RecipeConcern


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
