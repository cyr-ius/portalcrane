"""Tests of the id_token verification in app.services.oidc_service."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from app.config import Settings
from app.services import oidc_service
from app.services.oidc_service import (
    _MAX_OIDC_RESPONSE_BYTES,
    OidcAdminSettings,
    OidcResponseTooLargeError,
    _verify_id_token,
    exchange_code_for_identity,
)

ISSUER = "https://idp.example.test"
CLIENT_ID = "portalcrane"
JWKS_URI = f"{ISSUER}/jwks"
NONCE = "n0nce-0123456789abcdefghij"

_PROVIDER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_ATTACKER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwks() -> dict[str, Any]:
    """Return the provider JWKS, holding the public key with kid "k1"."""
    jwk = json.loads(RSAAlgorithm.to_jwk(_PROVIDER_KEY.public_key()))
    jwk.update({"kid": "k1", "use": "sig", "alg": "RS256"})
    return {"keys": [jwk]}


def _claims(**overrides: Any) -> dict[str, Any]:
    """Return valid id_token claims, with *overrides* applied."""
    claims: dict[str, Any] = {
        "iss": ISSUER,
        "aud": CLIENT_ID,
        "sub": "user-1",
        "preferred_username": "alice",
        "nonce": NONCE,
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    claims.update(overrides)
    return claims


def _verify(
    token: str, jwks_body: bytes | None = None, discovery_issuer: str = ISSUER
) -> dict[str, Any]:
    """Verify *token* with a mocked provider that serves the JWKS (or *jwks_body*)."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == JWKS_URI
        if jwks_body is not None:
            return httpx.Response(200, content=jwks_body)
        return httpx.Response(200, json=_jwks())

    async def run() -> dict[str, Any]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await _verify_id_token(
                client,
                token,
                {"issuer": discovery_issuer, "jwks_uri": JWKS_URI},
                OidcAdminSettings(issuer=ISSUER, client_id=CLIENT_ID),
                ISSUER,
                NONCE,
            )

    return asyncio.run(run())


def test_signed_id_token_is_accepted() -> None:
    """A token signed by the provider key, for this client, is accepted."""
    token = jwt.encode(_claims(), _PROVIDER_KEY, "RS256", headers={"kid": "k1"})
    assert _verify(token)["preferred_username"] == "alice"


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(
            jwt.encode(_claims(), _ATTACKER_KEY, "RS256", headers={"kid": "k1"}),
            id="forged-signature",
        ),
        pytest.param(
            jwt.encode(_claims(), None, "none"),
            id="unsigned",
        ),
        pytest.param(
            jwt.encode(_claims(), "client-secret-0123456789abcdef0123", "HS256"),
            id="hmac",
        ),
        pytest.param(
            jwt.encode(
                _claims(aud="another-client"),
                _PROVIDER_KEY,
                "RS256",
                headers={"kid": "k1"},
            ),
            id="wrong-audience",
        ),
        pytest.param(
            jwt.encode(
                _claims(iss="https://evil.example.test"),
                _PROVIDER_KEY,
                "RS256",
                headers={"kid": "k1"},
            ),
            id="wrong-issuer",
        ),
        pytest.param(
            jwt.encode(
                _claims(exp=datetime.now(UTC) - timedelta(minutes=1)),
                _PROVIDER_KEY,
                "RS256",
                headers={"kid": "k1"},
            ),
            id="expired",
        ),
        pytest.param(
            jwt.encode(_claims(), _PROVIDER_KEY, "RS256", headers={"kid": "unknown"}),
            id="unknown-kid",
        ),
        pytest.param(
            jwt.encode(
                _claims(nonce="replayed-0123456789abcdef"),
                _PROVIDER_KEY,
                "RS256",
                headers={"kid": "k1"},
            ),
            id="wrong-nonce",
        ),
        pytest.param(
            jwt.encode(
                {k: v for k, v in _claims().items() if k != "nonce"},
                _PROVIDER_KEY,
                "RS256",
                headers={"kid": "k1"},
            ),
            id="no-nonce",
        ),
    ],
)
def test_invalid_id_token_is_rejected(token: str) -> None:
    """Forged, unsigned, HMAC, misaddressed, expired, unknown-key or replayed tokens fail."""
    with pytest.raises(jwt.PyJWTError):
        _verify(token)


def test_token_from_an_advertised_foreign_issuer_is_rejected() -> None:
    """A discovery document naming another issuer cannot widen the accepted issuer."""
    foreign = "https://evil.example.test"
    token = jwt.encode(_claims(iss=foreign), _PROVIDER_KEY, "RS256", headers={"kid": "k1"})

    with pytest.raises(jwt.InvalidIssuerError):
        _verify(token, discovery_issuer=foreign)


def test_oversized_jwks_is_rejected() -> None:
    """A JWKS larger than the response limit is refused before it is parsed."""
    token = jwt.encode(_claims(), _PROVIDER_KEY, "RS256", headers={"kid": "k1"})
    keys = json.dumps(_jwks()["keys"])[1:-1]
    padding = " " * (_MAX_OIDC_RESPONSE_BYTES + 1)
    oversized = f'{{"keys": [{keys}], "padding": "{padding}"}}'.encode()

    with pytest.raises(OidcResponseTooLargeError):
        _verify(token, oversized)


VERIFIER = "v" * 43


@pytest.mark.parametrize(
    ("id_token", "userinfo_sub", "error"),
    [
        pytest.param(None, "user-1", None, id="nominal"),
        pytest.param("", "user-1", jwt.InvalidTokenError, id="no-id-token"),
        pytest.param(None, "user-2", jwt.InvalidTokenError, id="userinfo-sub-mismatch"),
    ],
)
def test_code_exchange(
    monkeypatch: pytest.MonkeyPatch,
    id_token: str | None,
    userinfo_sub: str,
    error: type[Exception] | None,
) -> None:
    """The exchange sends the PKCE verifier and always checks the id_token."""
    token = (
        jwt.encode(_claims(), _PROVIDER_KEY, "RS256", headers={"kid": "k1"})
        if id_token is None
        else id_token
    )
    token_requests: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/.well-known/openid-configuration"):
            return httpx.Response(
                200,
                json={
                    "issuer": ISSUER,
                    "jwks_uri": JWKS_URI,
                    "token_endpoint": f"{ISSUER}/token",
                    "userinfo_endpoint": f"{ISSUER}/userinfo",
                },
            )
        if url == f"{ISSUER}/token":
            token_requests.append(request.content)
            return httpx.Response(200, json={"id_token": token, "access_token": "at"})
        if url == f"{ISSUER}/userinfo":
            return httpx.Response(200, json={"sub": userinfo_sub, "preferred_username": "bob"})
        return httpx.Response(200, json=_jwks())

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        oidc_service.httpx,
        "AsyncClient",
        lambda **_: real_client(transport=httpx.MockTransport(handler)),
    )
    monkeypatch.setattr(
        oidc_service,
        "resolve_oidc_settings",
        lambda _: OidcAdminSettings(issuer=ISSUER, client_id=CLIENT_ID, redirect_uri="https://pc"),
    )
    exchange = exchange_code_for_identity("code", Settings(), VERIFIER, NONCE)

    if error is not None:
        with pytest.raises(error):
            asyncio.run(exchange)
        return
    assert asyncio.run(exchange).username == "bob"
    assert f"code_verifier={VERIFIER}".encode() in token_requests[0]
