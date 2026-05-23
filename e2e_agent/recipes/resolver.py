# e2e_agent/recipes/resolver.py
"""Recipe resolution: three-layer lookup and prompt excerpt formatting."""

from __future__ import annotations

from e2e_agent.enums import EntryKind
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.recipes.loader import load_builtin_recipes, parse_recipe_dict
from e2e_agent.recipes.types import Recipe, RecipeConcern


def resolve_login_recipe(
    recipe_name: str,
    store: KnowledgeStore | None = None,
) -> Recipe | None:
    """Resolve a login recipe by name (three-layer lookup per spec section 4.5).

    Layer 1: Per-project store (if provided)
    Layer 2: User-scoped overrides (deferred to P3)
    Layer 3: Built-in recipes
    """
    if store is not None:
        entry = store.get(EntryKind.LOGIN_RECIPES, recipe_name)
        if entry is not None:
            return parse_recipe_dict(entry.payload, source=f"store:{recipe_name}")

    for recipe in load_builtin_recipes():
        if recipe.name == recipe_name:
            return recipe

    return None


def format_recipes_excerpt(selected: dict[RecipeConcern, Recipe]) -> str:
    """Format selected recipes into a prompt excerpt for the cache-stable prefix (spec section 4.8)."""
    if not selected:
        return ""
    parts: list[str] = []
    for concern in sorted(selected):
        recipe = selected[concern]
        parts.append(f"## {recipe.name} ({concern.value})")
        if recipe.prompt_context:
            parts.append(recipe.prompt_context.strip())
        if recipe.login_template:
            parts.append(f"### Login template\n```typescript\n{recipe.login_template.strip()}\n```")
        parts.append("")
    return "\n".join(parts)
