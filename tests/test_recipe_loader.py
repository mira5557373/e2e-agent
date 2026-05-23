# tests/test_recipe_loader.py
"""Tests for recipe YAML loading and built-in scanning."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from e2e_agent.exceptions import RecipeError
from e2e_agent.recipes.loader import load_builtin_recipes, load_recipe_file, parse_recipe_dict
from e2e_agent.recipes.types import RecipeConcern


def _write_yaml(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.dump(data), encoding="utf-8")
    return path


class TestLoadRecipeFile:
    def test_valid_recipe(self, tmp_path: Path):
        data = {
            "name": "test-auth",
            "concern": "auth",
            "version": 1,
            "match": {"dependencies": ["next-auth@>=4"], "framework": "nextjs"},
            "login_template": "// login code",
            "prompt_context": "Uses NextAuth.",
        }
        path = _write_yaml(tmp_path / "test.yaml", data)
        recipe = load_recipe_file(path)
        assert recipe.name == "test-auth"
        assert recipe.concern == RecipeConcern.AUTH
        assert len(recipe.match.dependencies) == 1
        assert recipe.match.dependencies[0].name == "next-auth"
        assert recipe.match.dependencies[0].op == ">="
        assert recipe.match.framework == "nextjs"
        assert recipe.login_template == "// login code"
        assert recipe.prompt_context == "Uses NextAuth."

    def test_minimal_recipe(self, tmp_path: Path):
        data = {"name": "minimal", "concern": "auth"}
        path = _write_yaml(tmp_path / "minimal.yaml", data)
        recipe = load_recipe_file(path)
        assert recipe.name == "minimal"
        assert recipe.match.dependencies == []
        assert recipe.login_template is None

    def test_with_config_files(self, tmp_path: Path):
        data = {
            "name": "test",
            "concern": "auth",
            "match": {"config_files": ["next.config.js"]},
        }
        path = _write_yaml(tmp_path / "test.yaml", data)
        recipe = load_recipe_file(path)
        assert recipe.match.config_files == ["next.config.js"]

    def test_missing_name_raises(self, tmp_path: Path):
        data = {"concern": "auth"}
        path = _write_yaml(tmp_path / "bad.yaml", data)
        with pytest.raises(RecipeError, match="name"):
            load_recipe_file(path)

    def test_missing_concern_raises(self, tmp_path: Path):
        data = {"name": "test"}
        path = _write_yaml(tmp_path / "bad.yaml", data)
        with pytest.raises(RecipeError, match="concern"):
            load_recipe_file(path)

    def test_invalid_concern_raises(self, tmp_path: Path):
        data = {"name": "test", "concern": "invalid_concern"}
        path = _write_yaml(tmp_path / "bad.yaml", data)
        with pytest.raises(RecipeError, match="concern"):
            load_recipe_file(path)

    def test_missing_file_raises(self, tmp_path: Path):
        with pytest.raises(RecipeError, match="cannot read"):
            load_recipe_file(tmp_path / "nonexistent.yaml")

    def test_malformed_yaml_raises(self, tmp_path: Path):
        path = tmp_path / "bad.yaml"
        path.write_text(": : :\n  - [\n", encoding="utf-8")
        with pytest.raises(RecipeError, match="malformed YAML"):
            load_recipe_file(path)

    def test_non_mapping_raises(self, tmp_path: Path):
        path = tmp_path / "bad.yaml"
        path.write_text("- just\n- a\n- list\n", encoding="utf-8")
        with pytest.raises(RecipeError, match="YAML mapping"):
            load_recipe_file(path)

    def test_non_string_dep_raises(self, tmp_path: Path):
        data = {
            "name": "test",
            "concern": "auth",
            "match": {"dependencies": [{"name": "next"}]},
        }
        path = _write_yaml(tmp_path / "bad.yaml", data)
        with pytest.raises(RecipeError, match="must be a string"):
            load_recipe_file(path)


class TestParseRecipeDict:
    def test_roundtrip(self):
        data = {
            "name": "test",
            "concern": "payment",
            "match": {"dependencies": ["stripe"]},
            "prompt_context": "Uses Stripe.",
        }
        recipe = parse_recipe_dict(data, source="test")
        assert recipe.name == "test"
        assert recipe.concern == RecipeConcern.PAYMENT
        assert recipe.match.dependencies[0].name == "stripe"
        assert recipe.match.dependencies[0].op == "any"


class TestLoadBuiltinRecipes:
    def test_loads_yaml_files(self, tmp_path: Path):
        builtins = tmp_path / "builtins"
        builtins.mkdir()
        _write_yaml(builtins / "a.yaml", {"name": "a", "concern": "auth"})
        _write_yaml(builtins / "b.yaml", {"name": "b", "concern": "payment"})
        recipes = load_builtin_recipes(builtins_dir=builtins)
        assert len(recipes) == 2
        assert {r.name for r in recipes} == {"a", "b"}

    def test_sorted_by_filename(self, tmp_path: Path):
        builtins = tmp_path / "builtins"
        builtins.mkdir()
        _write_yaml(builtins / "z.yaml", {"name": "z", "concern": "auth"})
        _write_yaml(builtins / "a.yaml", {"name": "a", "concern": "auth"})
        recipes = load_builtin_recipes(builtins_dir=builtins)
        assert [r.name for r in recipes] == ["a", "z"]

    def test_missing_dir_returns_empty(self, tmp_path: Path):
        recipes = load_builtin_recipes(builtins_dir=tmp_path / "nonexistent")
        assert recipes == []

    def test_skips_non_yaml(self, tmp_path: Path):
        builtins = tmp_path / "builtins"
        builtins.mkdir()
        _write_yaml(builtins / "a.yaml", {"name": "a", "concern": "auth"})
        (builtins / "readme.txt").write_text("not a recipe", encoding="utf-8")
        recipes = load_builtin_recipes(builtins_dir=builtins)
        assert len(recipes) == 1


class TestBuiltinRecipeValidation:
    """Validate all shipped built-in recipes load and have correct structure."""

    def test_all_load_without_error(self):
        recipes = load_builtin_recipes()
        assert len(recipes) >= 6

    def test_unique_names(self):
        recipes = load_builtin_recipes()
        names = [r.name for r in recipes]
        assert len(names) == len(set(names)), f"duplicate names: {names}"

    def test_all_have_concern(self):
        recipes = load_builtin_recipes()
        for r in recipes:
            assert r.concern in RecipeConcern, f"{r.name} has invalid concern"

    def test_auth_recipes_have_login_template(self):
        recipes = load_builtin_recipes()
        auth = [r for r in recipes if r.concern == RecipeConcern.AUTH]
        assert len(auth) >= 5
        for r in auth:
            assert r.login_template is not None, f"{r.name} missing login_template"
            assert len(r.login_template.strip()) > 0

    def test_all_have_prompt_context(self):
        recipes = load_builtin_recipes()
        for r in recipes:
            assert r.prompt_context.strip(), f"{r.name} missing prompt_context"

    def test_all_have_match_constraints(self):
        recipes = load_builtin_recipes()
        for r in recipes:
            has_deps = len(r.match.dependencies) > 0
            has_framework = r.match.framework is not None
            has_config = len(r.match.config_files) > 0
            assert has_deps or has_framework or has_config, f"{r.name} has no match constraints"

    def test_expected_recipe_names(self):
        recipes = load_builtin_recipes()
        names = {r.name for r in recipes}
        expected = {
            "next-auth",
            "nextauth-v5",
            "auth0",
            "clerk",
            "supabase-auth",
            "stripe-checkout",
        }
        assert expected <= names
