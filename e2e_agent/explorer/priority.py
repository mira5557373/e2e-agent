"""Route priority classification per spec section 4.3 and 5.1."""

from __future__ import annotations

import re
from typing import Literal

_P0_PATTERNS: list[str] = [
    "login",
    "signin",
    "sign-in",
    "signup",
    "sign-up",
    "register",
    "checkout",
    "payment",
    "pay",
    "reset-password",
    "forgot-password",
]

_P1_PATTERNS: list[str] = [
    "search",
    "profile",
    "settings",
    "account",
    "dashboard",
    "admin",
    "cart",
    "wishlist",
    "orders",
    "notifications",
    "messages",
]


def classify_priority(route: str, *, is_index: bool = False) -> Literal["p0", "p1", "p2"]:
    """Classify a route into a priority tier.

    Args:
        route: URL path (e.g. ``/checkout/[id]``).
        is_index: Override — treat the route as the landing page (→ p0).

    Returns:
        ``"p0"`` for critical user paths, ``"p1"`` for secondary goals,
        ``"p2"`` for everything else.
    """
    if is_index or route == "/":
        return "p0"

    # Normalize: lowercase, strip slashes, remove dynamic segments.
    normalized = route.lower().strip("/")
    cleaned = re.sub(r"\[[\w.]+\]", "", normalized).strip("/")
    parts = cleaned.split("/")

    for part in parts:
        if any(pattern in part for pattern in _P0_PATTERNS):
            return "p0"

    for part in parts:
        if any(pattern in part for pattern in _P1_PATTERNS):
            return "p1"

    return "p2"
