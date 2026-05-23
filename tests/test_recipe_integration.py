# tests/test_recipe_integration.py
"""Integration tests: full recipe pipeline from framework detection to resolution."""

from __future__ import annotations

import json
from pathlib import Path

from e2e_agent.enums import EntryKind
from e2e_agent.indexer.detect import detect_framework
from e2e_agent.recipes.loader import load_builtin_recipes
from e2e_agent.recipes.matcher import select_best_recipes
from e2e_agent.recipes.resolver import format_recipes_excerpt, resolve_login_recipe
from e2e_agent.recipes.types import RecipeConcern


def _write_pkg(tmp_path: Path, deps: dict[str, str], *, app_dir: bool = True) -> None:
    (tmp_path / "package.json").write_text(json.dumps({"dependencies": deps}), encoding="utf-8")
    if app_dir:
        (tmp_path / "app").mkdir(exist_ok=True)


class TestRecipePipelineNextAuthV4:
    def test_detect_match_select(self, tmp_path: Path):
        _write_pkg(tmp_path, {"next": "^14.0.0", "next-auth": "^4.22.1"})
        fp = detect_framework(tmp_path)
        assert fp.name == "nextjs"
        builtins = load_builtin_recipes()
        selected = select_best_recipes(builtins, fp)
        assert RecipeConcern.AUTH in selected
        assert selected[RecipeConcern.AUTH].name == "next-auth"

    def test_resolve_by_name(self):
        recipe = resolve_login_recipe("next-auth")
        assert recipe is not None
        assert recipe.login_template is not None
        assert "storageState" in recipe.login_template

    def test_format_excerpt(self, tmp_path: Path):
        _write_pkg(tmp_path, {"next": "^14.0.0", "next-auth": "^4.22.1"})
        fp = detect_framework(tmp_path)
        selected = select_best_recipes(load_builtin_recipes(), fp)
        excerpt = format_recipes_excerpt(selected)
        assert "next-auth" in excerpt
        assert "NextAuth v4" in excerpt


class TestRecipePipelineNextAuthV5:
    def test_v5_matches_v5_project(self, tmp_path: Path):
        _write_pkg(tmp_path, {"next": "^14.0.0", "next-auth": "^5.0.0-beta.25"})
        fp = detect_framework(tmp_path)
        selected = select_best_recipes(load_builtin_recipes(), fp)
        assert selected[RecipeConcern.AUTH].name == "nextauth-v5"

    def test_v4_excluded_from_v5_project(self, tmp_path: Path):
        _write_pkg(tmp_path, {"next": "^14.0.0", "next-auth": "^5.0.0"})
        fp = detect_framework(tmp_path)
        selected = select_best_recipes(load_builtin_recipes(), fp)
        assert selected[RecipeConcern.AUTH].name != "next-auth"


class TestRecipePipelineAuth0:
    def test_auth0_project(self, tmp_path: Path):
        _write_pkg(tmp_path, {"next": "^14.0.0", "@auth0/nextjs-auth0": "^3.0.0"})
        fp = detect_framework(tmp_path)
        selected = select_best_recipes(load_builtin_recipes(), fp)
        assert RecipeConcern.AUTH in selected
        assert selected[RecipeConcern.AUTH].name == "auth0"


class TestRecipePipelineClerk:
    def test_clerk_project(self, tmp_path: Path):
        _write_pkg(tmp_path, {"next": "^14.0.0", "@clerk/nextjs": "^4.0.0"})
        fp = detect_framework(tmp_path)
        selected = select_best_recipes(load_builtin_recipes(), fp)
        assert RecipeConcern.AUTH in selected
        assert selected[RecipeConcern.AUTH].name == "clerk"


class TestRecipePipelineSupabase:
    def test_supabase_project(self, tmp_path: Path):
        _write_pkg(tmp_path, {"next": "^14.0.0", "@supabase/supabase-js": "^2.0.0"})
        fp = detect_framework(tmp_path)
        selected = select_best_recipes(load_builtin_recipes(), fp)
        assert RecipeConcern.AUTH in selected
        assert selected[RecipeConcern.AUTH].name == "supabase-auth"


class TestRecipePipelineStripe:
    def test_stripe_project(self, tmp_path: Path):
        _write_pkg(tmp_path, {"next": "^14.0.0", "@stripe/stripe-js": "^2.0.0"})
        fp = detect_framework(tmp_path)
        selected = select_best_recipes(load_builtin_recipes(), fp)
        assert RecipeConcern.PAYMENT in selected
        assert selected[RecipeConcern.PAYMENT].name == "stripe-checkout"

    def test_stripe_plus_auth(self, tmp_path: Path):
        _write_pkg(
            tmp_path,
            {
                "next": "^14.0.0",
                "next-auth": "^4.22.1",
                "@stripe/stripe-js": "^2.0.0",
            },
        )
        fp = detect_framework(tmp_path)
        selected = select_best_recipes(load_builtin_recipes(), fp)
        assert RecipeConcern.AUTH in selected
        assert RecipeConcern.PAYMENT in selected
        assert selected[RecipeConcern.AUTH].name == "next-auth"
        assert selected[RecipeConcern.PAYMENT].name == "stripe-checkout"


class TestRecipePipelineGeneric:
    def test_no_matches(self, tmp_path: Path):
        _write_pkg(tmp_path, {"express": "^4.0.0"}, app_dir=False)
        fp = detect_framework(tmp_path)
        selected = select_best_recipes(load_builtin_recipes(), fp)
        assert selected == {}

    def test_empty_project(self, tmp_path: Path):
        fp = detect_framework(tmp_path)
        selected = select_best_recipes(load_builtin_recipes(), fp)
        assert selected == {}


class TestRecipePipelineStoreOverride:
    def test_store_overrides_builtin(self, knowledge_store, tmp_path: Path):
        _write_pkg(tmp_path, {"next": "^14.0.0", "next-auth": "^4.22.1"})
        knowledge_store.put(
            kind=EntryKind.LOGIN_RECIPES,
            key="next-auth",
            sha="custom",
            payload={
                "name": "next-auth",
                "concern": "auth",
                "prompt_context": "Custom project override.",
                "login_template": "// custom login",
            },
        )
        recipe = resolve_login_recipe("next-auth", store=knowledge_store)
        assert recipe is not None
        assert recipe.prompt_context == "Custom project override."
        assert recipe.login_template == "// custom login"

    def test_store_custom_recipe_not_in_builtins(self, knowledge_store):
        knowledge_store.put(
            kind=EntryKind.LOGIN_RECIPES,
            key="my-custom-auth",
            sha="custom",
            payload={
                "name": "my-custom-auth",
                "concern": "auth",
                "prompt_context": "Internal SSO.",
            },
        )
        recipe = resolve_login_recipe("my-custom-auth", store=knowledge_store)
        assert recipe is not None
        assert recipe.prompt_context == "Internal SSO."
