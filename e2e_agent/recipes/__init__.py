"""Cross-project recipes: framework-specific patterns shipped with the library (spec section 4.5)."""

from e2e_agent.recipes.loader import load_builtin_recipes, load_recipe_file, parse_recipe_dict
from e2e_agent.recipes.matcher import (
    check_dep_match,
    parse_dep_constraint,
    score_recipe,
    select_best_recipes,
)
from e2e_agent.recipes.resolver import format_recipes_excerpt, resolve_login_recipe
from e2e_agent.recipes.types import DepConstraint, MatchResult, Recipe, RecipeConcern, RecipeMatch

__all__ = [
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
]
