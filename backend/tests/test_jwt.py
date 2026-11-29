"""Tests of the session JWT validation in app.core.jwt (PyJWT, HS256 only)."""

import asyncio
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from starlette.requests import Request

from app.config import Settings
from app.core.jwt import (
    ALGORITHM,
    PASSWORD_CHANGE_REQUIRED,
    UserInfo,
    create_access_token,
    get_current_user,
    get_current_user_allow_password_change,
)
from app.core.security import ADMIN_MUST_CHANGE_FILE

SECRET = "test-secret-key-0123456789abcdef0123456789abcdef"


def _settings() -> Settings:
    """Return settings with a fixed, fake secret key."""
    return Settings(secret_key=SECRET, admin_username="admin")


def _identify(token: str) -> UserInfo:
    """Resolve *token* (Bearer credentials) to a user, before the password check."""
    request = Request({"type": "http", "headers": []})
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    return asyncio.run(get_current_user_allow_password_change(request, credentials, _settings()))


def _authenticate(token: str) -> str:
    """Run get_current_user with *token* as Bearer credentials; return the user."""
    return asyncio.run(get_current_user(_identify(token))).username


def test_session_token_is_accepted() -> None:
    """A token issued by create_access_token authenticates its subject."""
    token = create_access_token({"sub": "alice"}, _settings())
    assert _authenticate(token) == "alice"


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(
            jwt.encode({"sub": "admin"}, "another-secret-key-0123456789abcdef", ALGORITHM),
            id="wrong-key",
        ),
        pytest.param(
            jwt.encode({"sub": "admin"}, None, algorithm="none"),
            id="unsigned",
        ),
        pytest.param(
            jwt.encode(
                {"sub": "admin", "exp": datetime.now(UTC) - timedelta(minutes=1)},
                SECRET,
                ALGORITHM,
            ),
            id="expired",
        ),
    ],
)
def test_invalid_session_token_is_rejected(token: str) -> None:
    """Forged, unsigned or expired tokens are refused with 401."""
    with pytest.raises(HTTPException) as exc_info:
        _authenticate(token)
    assert exc_info.value.status_code == 401


def test_password_change_required_blocks_all_but_the_change() -> None:
    """While the password must be changed, only the dedicated dependency accepts the user."""
    token = create_access_token({"sub": "admin"}, _settings())
    ADMIN_MUST_CHANGE_FILE.write_text("1")
    try:
        assert _identify(token).must_change_password
        with pytest.raises(HTTPException) as exc_info:
            _authenticate(token)
        assert exc_info.value.status_code == 403
        assert exc_info.value.detail == PASSWORD_CHANGE_REQUIRED
    finally:
        ADMIN_MUST_CHANGE_FILE.unlink(missing_ok=True)
    assert _authenticate(token) == "admin"
