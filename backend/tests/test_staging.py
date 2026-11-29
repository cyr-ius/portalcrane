"""Tests of the staging router (app.routers.staging)."""

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any

import httpx
import pytest
from fastapi import HTTPException

from app.routers import staging

INTERNAL_DETAIL = "proxy.internal.test:3128 refused the connection"


@pytest.mark.parametrize(
    "call",
    [
        lambda: staging.search_dockerhub(q="nginx", page=1, _=None),
        lambda: staging.get_dockerhub_tags(image="library/nginx", _=None),
    ],
    ids=["search", "tags"],
)
def test_dockerhub_failure_does_not_leak_exception(
    monkeypatch: pytest.MonkeyPatch,
    call: Callable[[], Coroutine[Any, Any, Any]],
) -> None:
    """A Docker Hub error returns a neutral 502, without the exception text."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(INTERNAL_DETAIL, request=request)

    real_client = httpx.AsyncClient

    def mocked_client(**kwargs: Any) -> httpx.AsyncClient:
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(staging.httpx, "AsyncClient", mocked_client)

    with pytest.raises(HTTPException) as caught:
        asyncio.run(call())

    assert caught.value.status_code == 502
    assert INTERNAL_DETAIL not in str(caught.value.detail)
