"""CSRF double-submit cookie protection (spec §11)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

CSRF_COOKIE = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"
_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def generate_csrf_token(secret: str) -> str:
    """Generate a signed CSRF token with random nonce + HMAC-SHA256 signature."""
    random_bytes = secrets.token_bytes(32)
    sig = hmac.new(secret.encode(), random_bytes, hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(random_bytes).decode() + "." + sig


def validate_csrf_token(token: str, secret: str) -> bool:
    """Validate a CSRF token's HMAC signature against the secret."""
    try:
        random_part, sig = token.rsplit(".", 1)
        random_bytes = base64.urlsafe_b64decode(random_part.encode())
        expected = hmac.new(secret.encode(), random_bytes, hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, expected)
    except Exception:
        return False


class CSRFMiddleware(BaseHTTPMiddleware):
    """Double-submit cookie CSRF middleware.

    - Safe methods (GET, HEAD, OPTIONS) pass through.
    - Bearer-authenticated requests bypass CSRF (API tokens are not cookie-bound).
    - Mutating requests without Bearer must present matching cookie + header tokens.
    - Sets a CSRF cookie on responses when one is not already present.
    """

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        secret: str = request.app.state.config.secret_key

        if request.method in _MUTATING_METHODS:
            if request.url.path.startswith("/api/auth/"):
                return await call_next(request)
            auth = request.headers.get("authorization", "")
            hmac_sig = request.headers.get("x-e2e-agent-signature", "")
            if not auth.lower().startswith("bearer ") and not hmac_sig:
                cookie_token = request.cookies.get(CSRF_COOKIE)
                header_token = request.headers.get(CSRF_HEADER)
                if (
                    not cookie_token
                    or not header_token
                    or cookie_token != header_token
                    or not validate_csrf_token(header_token, secret)
                ):
                    return JSONResponse(
                        status_code=403,
                        content={"error": "CSRF validation failed"},
                    )

        response = await call_next(request)

        if CSRF_COOKIE not in request.cookies:
            token = generate_csrf_token(secret)
            response.set_cookie(
                CSRF_COOKIE,
                token,
                samesite="lax",
                httponly=False,
                secure=request.url.scheme == "https",
            )

        return response
