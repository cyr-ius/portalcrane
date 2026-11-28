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

from app.services.oidc_service import (
    _MAX_OIDC_RESPONSE_BYTES,
    OidcAdminSettings,
    OidcResponseTooLargeError,
    _verify_id_token,
)

ISSUER = "https://idp.example.test"
CLIENT_ID = "portalcrane"
JWKS_URI = f"{ISSUER}/jwks"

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
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    claims.update(overrides)
    return claims


def _verify(token: str, jwks_body: bytes | None = None) -> dict[str, Any]:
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
                {"issuer": ISSUER, "jwks_uri": JWKS_URI},
                OidcAdminSettings(issuer=ISSUER, client_id=CLIENT_ID),
                ISSUER,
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
    ],
)
def test_invalid_id_token_is_rejected(token: str) -> None:
    """Forged, unsigned, HMAC, misaddressed, expired or unknown-key tokens fail."""
    with pytest.raises(jwt.PyJWTError):
        _verify(token)


def test_oversized_jwks_is_rejected() -> None:
    """A JWKS larger than the response limit is refused before it is parsed."""
    token = jwt.encode(_claims(), _PROVIDER_KEY, "RS256", headers={"kid": "k1"})
    keys = json.dumps(_jwks()["keys"])[1:-1]
    padding = " " * (_MAX_OIDC_RESPONSE_BYTES + 1)
    oversized = f'{{"keys": [{keys}], "padding": "{padding}"}}'.encode()

    with pytest.raises(OidcResponseTooLargeError):
        _verify(token, oversized)
