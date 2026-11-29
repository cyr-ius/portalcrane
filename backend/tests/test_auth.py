"""Tests of the authentication routes (app.routers.auth)."""

import asyncio
from collections.abc import Iterator

import pytest
from fastapi import HTTPException

from app.config import Settings
from app.core import security
from app.core.bootstrap import set_admin_password
from app.core.jwt import UserInfo
from app.core.security import ADMIN_HASH_FILE, ADMIN_MUST_CHANGE_FILE, must_change_password
from app.routers.auth import ChangePasswordRequest, change_own_password

INITIAL = "Initial-Password-1"
CHOSEN = "Chosen-Password-2"


@pytest.fixture
def admin_must_change() -> Iterator[Settings]:
    """Give the admin a password set by someone else (it must be changed)."""
    assert set_admin_password(INITIAL, must_change=True)
    yield Settings(admin_username="admin")
    for path in (ADMIN_HASH_FILE, ADMIN_MUST_CHANGE_FILE):
        path.unlink(missing_ok=True)
    security.set_admin_password_hash("")


def _change(settings: Settings, current: str, new: str) -> None:
    """Call the own-password change route as the admin."""
    payload = ChangePasswordRequest(current_password=current, new_password=new)
    user = UserInfo(username="admin", is_admin=True, must_change_password=True)
    asyncio.run(change_own_password(payload, user, settings))


def test_own_change_clears_the_obligation(admin_must_change: Settings) -> None:
    """Changing its own password ends the password-change obligation."""
    _change(admin_must_change, INITIAL, CHOSEN)
    assert not must_change_password("admin", admin_must_change)
    assert security.verify_user("admin", CHOSEN, admin_must_change)


def test_own_change_refuses_the_same_password(admin_must_change: Settings) -> None:
    """The imposed password cannot be kept: the obligation stays."""
    with pytest.raises(HTTPException) as exc_info:
        _change(admin_must_change, INITIAL, INITIAL)
    assert exc_info.value.status_code == 400
    assert must_change_password("admin", admin_must_change)
