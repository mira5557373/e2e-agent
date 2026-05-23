"""Audit logging for admin actions and PAT mutations (spec §11)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.models import AuditLog


async def log_action(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    target_id: str,
    payload: dict | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        target_id=target_id,
        payload_json=payload,
    )
    session.add(entry)
    await session.flush()
    return entry
