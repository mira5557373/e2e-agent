# e2e_agent/recipes/loader.py
"""Recipe loading: YAML parsing and built-in directory scanning."""

from __future__ import annotations

from pathlib import Path

import yaml

from e2e_agent.exceptions import RecipeError
from e2e_agent.recipes.matcher import parse_dep_constraint
from e2e_agent.recipes.types import Recipe, RecipeConcern, RecipeMatch


def load_recipe_file(path: Path) -> Recipe:
    """Load a single recipe from a YAML file. Raises RecipeError on failure."""
    try:
        raw = path.read_text(encoding="utf-8")
    except (FileNotFoundError, OSError) as e:
        raise RecipeError(f"cannot read recipe file {path}: {e}") from e
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as e:
        raise RecipeError(f"malformed YAML in recipe {path}: {e}") from e
    if not isinstance(data, dict):
        raise RecipeError(f"recipe {path} must be a YAML mapping")
    return parse_recipe_dict(data, source=str(path))


def parse_recipe_dict(data: dict, source: str = "<unknown>") -> Recipe:
    """Parse a recipe data dict into a Recipe dataclass."""
    try:
        name = data["name"]
    except KeyError as e:
        raise RecipeError(f"recipe {source} missing required field: {e}") from e
    try:
        concern = RecipeConcern(data["concern"])
    except KeyError as e:
        raise RecipeError(f"recipe {source} missing required field: {e}") from e
    except ValueError as e:
        raise RecipeError(f"recipe {source} invalid concern: {e}") from e

    match_data = data.get("match", {})
    dep_strs = match_data.get("dependencies", [])
    for i, d in enumerate(dep_strs):
        if not isinstance(d, str):
            raise RecipeError(
                f"recipe {source}: dependencies[{i}] must be a string, got {type(d).__name__}"
            )
    dep_constraints = [parse_dep_constraint(d) for d in dep_strs]
    match = RecipeMatch(
        dependencies=dep_constraints,
        config_files=match_data.get("config_files", []),
        framework=match_data.get("framework"),
    )

    return Recipe(
        name=name,
        concern=concern,
        match=match,
        login_template=data.get("login_template"),
        prompt_context=data.get("prompt_context", ""),
        version=data.get("version", 1),
    )


def load_builtin_recipes(builtins_dir: Path | None = None) -> list[Recipe]:
    """Load all built-in recipe YAML files. Uses bundled builtins/ by default."""
    if builtins_dir is None:
        builtins_dir = Path(__file__).parent / "builtins"
    if not builtins_dir.is_dir():
        return []
    recipes: list[Recipe] = []
    for yaml_path in sorted(builtins_dir.glob("*.yaml")):
        recipes.append(load_recipe_file(yaml_path))
    return recipes
