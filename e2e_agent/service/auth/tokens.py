"""JWT token creation and validation (spec §11)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

ACCESS_TOKEN_EXPIRE_MINUTES = 60
WS_TOKEN_EXPIRE_MINUTES = 10


@dataclass
class TokenPayload:
    sub: str
    exp: datetime
    jti: str
    type: str
    job_id: str | None = None


def create_access_token(
    user_id: str,
    secret: str,
    *,
    expires_delta: timedelta = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": user_id,
        "exp": now + expires_delta,
        "jti": str(uuid.uuid4()),
        "type": "access",
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def create_ws_token(user_id: str, job_id: str, secret: str) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": user_id,
        "exp": now + timedelta(minutes=WS_TOKEN_EXPIRE_MINUTES),
        "jti": str(uuid.uuid4()),
        "type": "ws",
        "job_id": job_id,
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_token(token: str, secret: str) -> TokenPayload:
    data = jwt.decode(token, secret, algorithms=["HS256"])
    return TokenPayload(
        sub=data["sub"],
        exp=datetime.fromtimestamp(data["exp"], tz=UTC),
        jti=data["jti"],
        type=data["type"],
        job_id=data.get("job_id"),
    )
