"""Tests of the startup bootstrap (app.core.bootstrap)."""

import logging

import pytest

from app.config import Settings
from app.core.bootstrap import ensure_admin_credentials
from app.core.security import ADMIN_HASH_FILE, get_admin_password_hash


def test_first_start_sets_no_password_and_logs_none(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Without a hash, no password is generated: the logs only give the CLI command."""
    ADMIN_HASH_FILE.unlink(missing_ok=True)
    with caplog.at_level(logging.INFO):
        ensure_admin_credentials(Settings(admin_username="admin"))
    assert not ADMIN_HASH_FILE.exists()
    assert get_admin_password_hash() == ""
    assert "portalcrane-admin reset-password" in caplog.text
    assert "password :" not in caplog.text
