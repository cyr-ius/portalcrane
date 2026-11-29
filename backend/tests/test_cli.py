"""Tests of the administration CLI (app.cli)."""

import os
from collections.abc import Iterator

import pytest

from app import cli
from app.config import Settings
from app.core import security
from app.core.password_policy import password_policy_errors
from app.core.security import (
    ADMIN_HASH_FILE,
    ADMIN_MUST_CHANGE_FILE,
    must_change_password,
    verify_user,
)


@pytest.fixture(autouse=True)
def _no_admin_password() -> Iterator[None]:
    """Start and end each test without an admin password."""
    for path in (ADMIN_HASH_FILE, ADMIN_MUST_CHANGE_FILE):
        path.unlink(missing_ok=True)
    security.set_admin_password_hash("")
    yield
    for path in (ADMIN_HASH_FILE, ADMIN_MUST_CHANGE_FILE):
        path.unlink(missing_ok=True)
    security.set_admin_password_hash("")


def test_reset_password_prints_a_password_that_logs_in(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The printed password follows the policy, logs in, and must be changed first."""
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    assert cli.main(["reset-password"]) == cli.EXIT_OK
    password = capsys.readouterr().out.splitlines()[1]

    # Another process (the backend) only sees the file: drop the in-memory copy
    security.set_admin_password_hash("")
    settings = Settings(admin_username="admin")
    assert verify_user("admin", password, settings)
    assert not verify_user("admin", password + "x", settings)
    assert ADMIN_HASH_FILE.stat().st_mode & 0o777 == 0o600
    assert password_policy_errors(password) == []
    assert must_change_password("admin", settings)


def test_reset_password_refuses_root(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """As root the hash would be unreadable by the backend: nothing is written."""
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert cli.main(["reset-password"]) == cli.EXIT_USAGE
    assert "-u portalcrane" in capsys.readouterr().err
    assert not ADMIN_HASH_FILE.exists()
