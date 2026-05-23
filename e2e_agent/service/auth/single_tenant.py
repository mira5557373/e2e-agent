"""Single-tenant auth: skip email auth, accept env-configured token (spec §9.8)."""

from __future__ import annotations

import hmac

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.models import User

SINGLE_TENANT_EMAIL = "admin@localhost"


def validate_single_tenant_token(provided: str, expected: str) -> bool:
    """Constant-time comparison of the provided token against the expected one."""
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided, expected)


async def ensure_single_tenant_user(session: AsyncSession) -> User:
    """Return the single-tenant admin user, creating it if needed."""
    result = await session.execute(select(User).where(User.email == SINGLE_TENANT_EMAIL))
    user = result.scalar_one_or_none()
    if user is not None:
        return user
    user = User(
        email=SINGLE_TENANT_EMAIL,
        password_hash="single-tenant-no-password",
        is_admin=True,
        status="active",
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user
