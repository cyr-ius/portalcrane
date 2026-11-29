"""Tests of the OIDC router (app.routers.oidc)."""

import asyncio

import pytest
from fastapi import HTTPException, Request, Response

from app.config import Settings
from app.routers import oidc

INTERNAL_DETAIL = "connect to https://idp.internal.test:8443/token failed"


def test_callback_failure_does_not_leak_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed code exchange returns a neutral 401, without the exception text."""

    async def failing_exchange(
        code: str, settings: Settings, code_verifier: str, nonce: str
    ) -> None:
        raise RuntimeError(INTERNAL_DETAIL)

    monkeypatch.setattr(oidc, "exchange_code_for_identity", failing_exchange)
    request = Request({"type": "http", "method": "POST", "path": "/", "headers": []})
    payload = oidc.OidcCallbackRequest(code="code", code_verifier="v" * 43, nonce="n" * 43)

    with pytest.raises(HTTPException) as caught:
        asyncio.run(oidc.oidc_callback(payload, request, Response(), Settings()))

    assert caught.value.status_code == 401
    assert INTERNAL_DETAIL not in str(caught.value.detail)
