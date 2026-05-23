# e2e_agent/recipes/matcher.py
"""Recipe matching: constraint parsing, fingerprint scoring, best-per-concern selection."""

from __future__ import annotations

from e2e_agent.indexer.types import FrameworkFingerprint
from e2e_agent.recipes.types import DepConstraint, MatchResult, Recipe, RecipeConcern

_OPS = (">=", "<=", ">", "<", "=")


def parse_dep_constraint(raw: str) -> DepConstraint:
    """Parse 'pkg@>=4' or '@scope/pkg@>=4' into a DepConstraint."""
    if raw.startswith("@"):
        at_idx = raw.find("@", 1)
        if at_idx == -1:
            return DepConstraint(name=raw, op="any", version=None)
        name = raw[:at_idx]
        constraint = raw[at_idx + 1 :]
    else:
        at_idx = raw.find("@")
        if at_idx == -1:
            return DepConstraint(name=raw, op="any", version=None)
        name = raw[:at_idx]
        constraint = raw[at_idx + 1 :]

    for op in _OPS:
        if constraint.startswith(op):
            ver_str = constraint[len(op) :]
            return DepConstraint(name=name, op=op, version=_parse_version(ver_str))

    return DepConstraint(name=name, op="=", version=_parse_version(constraint))


def _parse_version(ver_str: str) -> tuple[int, ...]:
    """Parse '4.22.1-beta.25' -> (4, 22, 1), ignoring pre-release tags."""
    base = ver_str.split("-")[0]
    parts: list[int] = []
    for part in base.split("."):
        try:
            parts.append(int(part))
        except ValueError:
            break
    return tuple(parts) if parts else (0,)


def check_dep_match(constraint: DepConstraint, dependencies: dict[str, str]) -> bool:
    """Check if a dependency constraint is satisfied by actual dependencies."""
    if constraint.name not in dependencies:
        return False
    if constraint.op == "any":
        return True
    raw_version = dependencies[constraint.name]
    actual = _clean_version(raw_version)
    if actual is None:
        return False
    return _compare_versions(actual, constraint.op, constraint.version or (0,))


def _clean_version(raw: str) -> tuple[int, ...] | None:
    """Clean version from package.json: '^4.22.1' -> (4, 22, 1). None if unparseable."""
    cleaned = raw
    if ":" in cleaned:
        cleaned = cleaned.split(":", 1)[1]
    cleaned = cleaned.lstrip("^~>=< ")
    if not cleaned or cleaned in ("*", "latest", "next"):
        return None
    base = cleaned.split("-")[0]
    parts: list[int] = []
    for part in base.split("."):
        try:
            parts.append(int(part))
        except ValueError:
            break
    return tuple(parts) if parts else None


def _compare_versions(actual: tuple[int, ...], op: str, required: tuple[int, ...]) -> bool:
    """Compare version tuples using the given operator."""
    if op == "=":
        return actual[: len(required)] == required
    max_len = max(len(actual), len(required))
    a = actual + (0,) * (max_len - len(actual))
    r = required + (0,) * (max_len - len(required))
    if op == ">=":
        return a >= r
    if op == ">":
        return a > r
    if op == "<=":
        return a <= r
    if op == "<":
        return a < r
    return False


def score_recipe(recipe: Recipe, fingerprint: FrameworkFingerprint) -> MatchResult:
    """Score how well a recipe matches a FrameworkFingerprint.

    All constraints use AND logic. Score = number of matched constraints.
    """
    score = 0

    if recipe.match.framework is not None:
        if fingerprint.name == recipe.match.framework:
            score += 1
        else:
            return MatchResult(
                recipe_name=recipe.name,
                matched=False,
                score=0,
                unmatched=[f"framework: expected {recipe.match.framework}, got {fingerprint.name}"],
            )

    for dep in recipe.match.dependencies:
        if check_dep_match(dep, fingerprint.dependencies):
            score += 1
        else:
            return MatchResult(
                recipe_name=recipe.name,
                matched=False,
                score=0,
                unmatched=[f"dependency: {dep.name}"],
            )

    for cf in recipe.match.config_files:
        if cf in fingerprint.config_files:
            score += 1
        else:
            return MatchResult(
                recipe_name=recipe.name,
                matched=False,
                score=0,
                unmatched=[f"config_file: {cf}"],
            )

    return MatchResult(recipe_name=recipe.name, matched=True, score=score)


def select_best_recipes(
    recipes: list[Recipe], fingerprint: FrameworkFingerprint
) -> dict[RecipeConcern, Recipe]:
    """Select the highest-scoring recipe per concern. Ties won by input order."""
    best: dict[RecipeConcern, tuple[int, Recipe]] = {}
    for recipe in recipes:
        result = score_recipe(recipe, fingerprint)
        if not result.matched:
            continue
        current = best.get(recipe.concern)
        if current is None or result.score > current[0]:
            best[recipe.concern] = (result.score, recipe)
    return {concern: recipe for concern, (_, recipe) in best.items()}
