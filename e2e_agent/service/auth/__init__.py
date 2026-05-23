"""Authentication and authorization infrastructure (spec §11)."""

from e2e_agent.service.auth.audit import log_action
from e2e_agent.service.auth.credentials import build_sandbox_env, decrypt_project_pat
from e2e_agent.service.auth.csrf import CSRFMiddleware, generate_csrf_token, validate_csrf_token
from e2e_agent.service.auth.deps import (
    get_current_user,
    require_active_user,
    require_admin,
    ws_authenticate,
)
from e2e_agent.service.auth.passwords import hash_password, verify_password
from e2e_agent.service.auth.rate_limit import (
    DEFAULT_RULES,
    FALLBACK_RULE,
    RateLimiter,
    RateLimitMiddleware,
    RateLimitRule,
    match_rule,
)
from e2e_agent.service.auth.rotation import (
    MAX_AGE_DAYS,
    WARNING_DAYS,
    RotationStatus,
    check_pat_age,
)
from e2e_agent.service.auth.scopes import PATScope, check_scope, validate_scopes
from e2e_agent.service.auth.tokens import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    WS_TOKEN_EXPIRE_MINUTES,
    TokenPayload,
    create_access_token,
    create_ws_token,
    decode_token,
)
from e2e_agent.service.auth.vault import PATVault

__all__ = [
    "ACCESS_TOKEN_EXPIRE_MINUTES",
    "CSRFMiddleware",
    "DEFAULT_RULES",
    "FALLBACK_RULE",
    "MAX_AGE_DAYS",
    "PATScope",
    "PATVault",
    "RateLimiter",
    "RateLimitMiddleware",
    "RateLimitRule",
    "RotationStatus",
    "TokenPayload",
    "WARNING_DAYS",
    "WS_TOKEN_EXPIRE_MINUTES",
    "build_sandbox_env",
    "check_pat_age",
    "check_scope",
    "create_access_token",
    "create_ws_token",
    "decode_token",
    "decrypt_project_pat",
    "generate_csrf_token",
    "get_current_user",
    "hash_password",
    "log_action",
    "match_rule",
    "require_active_user",
    "require_admin",
    "validate_csrf_token",
    "validate_scopes",
    "verify_password",
    "ws_authenticate",
]
