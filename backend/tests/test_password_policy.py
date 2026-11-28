"""Tests of the password policy (app.core.password_policy)."""

import pytest
from pydantic import ValidationError

from app.core.password_policy import password_policy_errors
from app.routers.auth import ChangePasswordRequest, CreateUserRequest, UpdateUserRequest


@pytest.mark.parametrize(
    ("password", "broken_rule"),
    [
        pytest.param("Short-1a", "at least 12 characters", id="too-short"),
        pytest.param("NOLOWERCASE-123", "a lowercase letter", id="no-lowercase"),
        pytest.param("nouppercase-123", "an uppercase letter", id="no-uppercase"),
        pytest.param("No-Digits-Here", "a digit", id="no-digit"),
        pytest.param("NoSymbol12345", "a non-alphanumeric character", id="no-symbol"),
        pytest.param("Aa1-" + "é" * 40, "at most 72 bytes", id="over-bcrypt-limit"),
    ],
)
def test_policy_reports_each_broken_rule(password: str, broken_rule: str) -> None:
    """Each rule of the policy is checked on its own."""
    assert password_policy_errors(password) == [broken_rule]


def test_policy_applies_to_every_password_request() -> None:
    """Creating a user, resetting or changing a password: all enforce the policy."""
    weak, strong = "password123", "Correct-Horse-9"
    assert password_policy_errors(strong) == []
    for build in (
        lambda pw: CreateUserRequest(username="alice", password=pw),
        lambda pw: UpdateUserRequest(password=pw),
        lambda pw: ChangePasswordRequest(current_password="x", new_password=pw),
    ):
        build(strong)
        with pytest.raises(ValidationError):
            build(weak)
