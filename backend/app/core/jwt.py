"""
Portalcrane - JWT helpers
Token creation, decoding, and FastAPI dependency functions used across all routers.

Pull/push permission checks have been removed from UserInfo.
All access control is now handled exclusively by folder rules in registry_proxy.py.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from jwt import PyJWTError
from pydantic import BaseModel

from ..config import DATA_DIR, Settings, get_settings
from .security import must_change_password

# Personal Access Token (API key) scheme. Rendered as the "Authorize" entry in
# Swagger UI: paste a raw PAT (pct_…) or a session JWT and it is sent as
# `Authorization: Bearer <token>`. auto_error=False so it stays optional and can
# co-exist with the HttpOnly auth cookie.
api_key_scheme = HTTPBearer(
    scheme_name="Personal Access Token (PAT)",
    description="Paste a personal access token (pct_…) created from your account.",
    bearerFormat="pct",
    auto_error=False,
)

ALGORITHM = "HS256"
_USERS_FILE = Path(f"{DATA_DIR}/local_users.json")


# ─── Pydantic models shared by all routers ───────────────────────────────────


class Token(BaseModel):
    """JWT access-token response returned after a successful login."""

    access_token: str
    token_type: str
    expires_in: int


class UserInfo(BaseModel):
    """Authenticated user information returned by /me and used as dependency.

    can_pull_images and can_push_images have been removed — access control
    is now handled exclusively through folder permissions.
    """

    username: str
    is_admin: bool = False
    can_bypass_vuln_block: bool = False
    # The password was set by someone else and must be changed first: until
    # then, get_current_user refuses every route (403) but /me and the
    # password change.
    must_change_password: bool = False


# ─── Internal helpers ─────────────────────────────────────────────────────────


def _load_users() -> list[dict[str, Any]]:
    """Load local users from disk. Returns empty list when the file is absent."""
    try:
        if _USERS_FILE.exists():
            result: list[dict[str, Any]] = json.loads(_USERS_FILE.read_text())
            return result
    except Exception:
        pass
    return []


def is_admin_user(username: str, settings: Settings) -> bool:
    """Return True when the username has admin rights."""
    if username == settings.admin_username:
        return True
    for user in _load_users():
        if user["username"] == username:
            return bool(user.get("is_admin", False))
    return False


def can_bypass_vuln_block(username: str, settings: Settings) -> bool:
    """Return True when the user may push despite blocking CVE severities.

    Admins always bypass; other users need the explicit per-account flag.
    """
    if is_admin_user(username, settings):
        return True
    for user in _load_users():
        if user["username"] == username:
            return bool(user.get("can_bypass_vuln_block", False))
    return False


def is_user_disabled(username: str, settings: Settings) -> bool:
    """Return True when the account has been deactivated by an admin.

    The built-in env-admin can never be disabled. Local and OIDC accounts carry
    a ``disabled`` flag toggled from the users panel; a disabled account is
    rejected everywhere (login, session cookie, PAT, registry proxy).
    """
    if username == settings.admin_username:
        return False
    for user in _load_users():
        if user["username"] == username:
            return bool(user.get("disabled", False))
    return False


# ─── Public API ───────────────────────────────────────────────────────────────


def create_access_token(data: dict[str, Any], settings: Settings) -> str:
    """Sign and return a JWT access token containing *data* as claims."""
    to_encode = data.copy()
    expire = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    to_encode.update({"exp": expire})
    return str(jwt.encode(to_encode, settings.secret_key, algorithm=ALGORITHM))


async def get_current_user_allow_password_change(
    request: Request,
    api_key: HTTPAuthorizationCredentials | None = Depends(api_key_scheme),
    settings: Settings = Depends(get_settings),
) -> UserInfo:
    """FastAPI dependency: validate the caller's credentials and return UserInfo.

    Two credential sources are accepted, in order of preference:
      1. ``Authorization: Bearer`` header — either a short-lived session JWT or
         a personal access token / API key (``pct_…``) created by the user.
      2. The HttpOnly auth cookie (browser sessions set at login).
    Personal access tokens are always validated against the on-disk store so
    that revoked or expired keys are rejected, even though they are signed JWTs.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # Prefer an explicit Bearer header (session JWT or API key); fall back to
    # the HttpOnly cookie carried by browser sessions.
    token = (api_key.credentials if api_key else None) or request.cookies.get(
        settings.auth_cookie_name
    )
    if not token:
        raise credentials_exception

    # Personal access token (API key) path — validated against the store so that
    # revocation, expiry and scope are honoured. Only api-scoped tokens are
    # accepted here; docker-scoped tokens are rejected. Imported lazily to avoid
    # a circular import (personal_tokens imports from this module).
    from ..routers.personal_tokens import (
        _TOKEN_PREFIX,
        SCOPE_API,
        verify_personal_token,
    )

    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except PyJWTError:
        payload = None

    is_pat = token.startswith(_TOKEN_PREFIX) or bool(payload and payload.get("pat"))
    if is_pat:
        # When PATs are disabled, reject API keys outright regardless of whether
        # the stored record still exists.
        if not settings.api_keys_enabled:
            raise credentials_exception
        # Reconstruct the prefixed form so verify_personal_token can decode and
        # locate the record even when only the inner JWT was supplied.
        raw = token if token.startswith(_TOKEN_PREFIX) else _TOKEN_PREFIX + token
        username = verify_personal_token(raw, settings, expected_scope=SCOPE_API)
        if not username or is_user_disabled(username, settings):
            raise credentials_exception
        return UserInfo(
            username=username,
            is_admin=is_admin_user(username, settings),
            can_bypass_vuln_block=can_bypass_vuln_block(username, settings),
            must_change_password=must_change_password(username, settings),
        )

    # Session JWT path.
    if payload is None:
        raise credentials_exception
    sub = payload.get("sub")
    if sub is None:
        raise credentials_exception
    username = str(sub)
    if is_user_disabled(username, settings):
        raise credentials_exception

    return UserInfo(
        username=username,
        is_admin=is_admin_user(username, settings),
        can_bypass_vuln_block=can_bypass_vuln_block(username, settings),
        must_change_password=must_change_password(username, settings),
    )


# Detail of the 403 returned while the password must be changed: the frontend
# recognises it and opens the password change page.
PASSWORD_CHANGE_REQUIRED = "Password change required"


async def get_current_user(
    current_user: UserInfo = Depends(get_current_user_allow_password_change),
) -> UserInfo:
    """FastAPI dependency: the authenticated user, once its password is its own.

    Raises 403 PASSWORD_CHANGE_REQUIRED while the user must change a password
    set by someone else (see UserInfo.must_change_password). Only /me and the
    password change use get_current_user_allow_password_change instead.
    """
    if current_user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=PASSWORD_CHANGE_REQUIRED,
        )
    return current_user


def require_admin(current_user: UserInfo = Depends(get_current_user)) -> UserInfo:
    """FastAPI dependency: raise 403 when the current user is not an admin."""
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return current_user


def require_pull_access(current_user: UserInfo = Depends(get_current_user)) -> UserInfo:
    """
    Ensures the user is authenticated; does NOT itself check pull permissions.

    Authorization is enforced by each route handler according to its target:
      - Docker pull/push through the registry proxy → _authorize_registry_proxy
        (registry_proxy.py) applies folder-based permissions.
      - REST image routes (routers/repositories.py) apply folder-based
        permissions explicitly via _ensure_folder_permission, plus registry
        ownership via resolve_owned_registry.
      - Sync/export/import routes enforce registry ownership via
        _ensure_registry_access.

    This dependency only guarantees a valid JWT token.
    """
    return current_user


def require_push_access(current_user: UserInfo = Depends(get_current_user)) -> UserInfo:
    """
    Ensures the user is authenticated; does NOT itself check push permissions.

    Authorization is enforced by each route handler according to its target;
    see require_pull_access for the breakdown. This dependency only guarantees
    a valid JWT token.
    """
    return current_user
