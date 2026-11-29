"""
Portalcrane - Security helpers
Low-level password hashing, verification, and user credential checking.
Shared by routers/auth.py (login endpoints) and routers/registry_proxy.py
(Basic Auth on the registry proxy).
"""

import json
from pathlib import Path
from typing import Any, cast

import bcrypt

from ..config import DATA_DIR, Settings

_USERS_FILE = Path(f"{DATA_DIR}/local_users.json")

# Bcrypt hash of the built-in admin password, written by the CLI
# (``portalcrane-admin reset-password``) and by the password change endpoint.
# Never read from the environment.
ADMIN_HASH_FILE = Path(f"{DATA_DIR}/admin_password.hash")

# Present while the built-in admin must change its password: created with a
# password it did not choose (CLI reset, change by another administrator),
# removed when the admin changes it itself.
ADMIN_MUST_CHANGE_FILE = Path(f"{DATA_DIR}/admin_password.must_change")

# Key of the same flag in a local user record (local_users.json).
MUST_CHANGE_PASSWORD_KEY = "must_change_password"

# Last hash set in this process: used only when the file cannot be read
# (e.g. a read-only volume), so that a change made here still applies.
_admin_password_hash: str = ""


# ─── Internal helpers ─────────────────────────────────────────────────────────


def _load_users() -> list[dict[str, Any]]:
    """Load local users from disk. Returns empty list when the file is absent."""
    try:
        if _USERS_FILE.exists():
            return cast(list[dict[str, Any]], json.loads(_USERS_FILE.read_text()))
    except Exception:
        pass
    return []


# ─── Public API ───────────────────────────────────────────────────────────────


def must_change_password(username: str, settings: Settings) -> bool:
    """Return True when *username* must change its password before anything else.

    Set when the password was chosen by someone else (CLI reset, user created or
    password reset by an administrator), cleared when the user changes it.
    OIDC accounts have no local password and never carry the flag.
    """
    if username == settings.admin_username:
        return ADMIN_MUST_CHANGE_FILE.exists()
    for user in _load_users():
        if user["username"] == username:
            return bool(user.get(MUST_CHANGE_PASSWORD_KEY, False))
    return False


def set_admin_password_hash(hashed: str) -> None:
    """Set the resolved admin password hash (called by core/bootstrap.py)."""
    global _admin_password_hash
    _admin_password_hash = hashed


def get_admin_password_hash() -> str:
    """Return the bcrypt hash of the built-in admin password.

    The hash is read from ADMIN_HASH_FILE on every call, so a password set by
    the CLI or by another worker applies without a restart. An empty string
    means that no admin password is set: the admin account cannot log in.
    """
    try:
        stored = ADMIN_HASH_FILE.read_text().strip()
    except OSError:
        stored = ""
    return stored or _admin_password_hash


def hash_password(password: str) -> str:
    """Hash a plain-text password with bcrypt. Returns a UTF-8 string.

    bcrypt has a hard limit of 72 bytes — the input is truncated before hashing.
    """
    secret = password.encode("utf-8")[:72]
    return bcrypt.hashpw(secret, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plain-text password against a bcrypt hash.

    Returns False immediately when hashed is empty or blank — this covers
    OIDC-provisioned accounts that have no password_hash stored, preventing
    a ValueError: Invalid salt from bcrypt.
    """
    if not hashed or not hashed.strip():
        return False
    try:
        secret = plain.encode("utf-8")[:72]
        return bcrypt.checkpw(secret, hashed.encode("utf-8"))
    except ValueError:
        # Malformed hash stored on disk — treat as invalid rather than crashing
        return False


def verify_user(username: str, password: str, settings: Settings) -> bool:
    """Verify credentials against the built-in admin, then the local users file.

    OIDC-provisioned users have no password_hash; verify_password returns False
    for them, so they can only authenticate via PAT (registry proxy) or SSO.

    Used by both the login endpoint and the registry proxy Basic Auth handler.
    """
    # Primary: built-in admin — verified against the bcrypt hash set by the
    # CLI or the password change endpoint (see core/bootstrap.py).
    if username == settings.admin_username:
        return verify_password(password, get_admin_password_hash())
    # Secondary: local users stored as bcrypt hashes
    for user in _load_users():
        if user["username"] == username:
            return verify_password(password, user.get("password_hash", ""))
    return False
