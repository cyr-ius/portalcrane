"""
Portalcrane - OIDC Service
All OIDC business logic: config persistence, discovery-document fetching,
authorization-code exchange, and username extraction.
"""

import hmac
import json
import logging
from pathlib import Path
from typing import Any, cast

import httpx
import jwt
from pydantic import BaseModel

from ..config import DATA_DIR, DEFAULT_TIMEOUT, Settings

logger = logging.getLogger(__name__)

# Persistent OIDC configuration file (overrides env vars at runtime)
_OIDC_CONFIG_FILE = Path(f"{DATA_DIR}/oidc_config.json")

# Largest body accepted from the identity provider (discovery, token, userinfo,
# JWKS): real documents are a few KB, so this only stops a hostile or broken
# provider from exhausting memory.
_MAX_OIDC_RESPONSE_BYTES = 1024 * 1024


class OidcResponseTooLargeError(Exception):
    """An identity provider response is larger than _MAX_OIDC_RESPONSE_BYTES."""


class _OidcReply:
    """Status and body of an identity provider response read within the size limit."""

    def __init__(self, status_code: int, body: bytes) -> None:
        """Keep the status code and the body of the response."""
        self.status_code = status_code
        self.body = body

    def json(self) -> Any:
        """Return the body parsed as JSON."""
        return json.loads(self.body)


async def _oidc_request(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    check_status: bool = True,
    **kwargs: Any,
) -> _OidcReply:
    """Send a request to the identity provider and read at most the size limit.

    The body is streamed and the request fails with OidcResponseTooLargeError as
    soon as it exceeds _MAX_OIDC_RESPONSE_BYTES. With *check_status*, an error
    status raises httpx.HTTPStatusError before the body is read.
    """
    async with client.stream(method, url, **kwargs) as response:
        if check_status:
            response.raise_for_status()
        body = bytearray()
        async for chunk in response.aiter_bytes():
            body.extend(chunk)
            if len(body) > _MAX_OIDC_RESPONSE_BYTES:
                raise OidcResponseTooLargeError(
                    f"OIDC response from {url} exceeds {_MAX_OIDC_RESPONSE_BYTES} bytes"
                )
        return _OidcReply(response.status_code, bytes(body))


# ─── Pydantic models ──────────────────────────────────────────────────────────


class OidcPublicConfig(BaseModel):
    """OIDC configuration exposed to the public login page (no secret).

    oidc_only is published so the login page can hide the local credential
    form entirely. The admin mappings (admin_group*) are NEVER exposed here —
    they live only in OidcAdminSettings (admin-gated).
    """

    enabled: bool
    client_id: str
    issuer: str
    redirect_uri: str
    post_logout_redirect_uri: str = ""
    authorization_endpoint: str = ""
    end_session_endpoint: str = ""
    response_type: str = "code"
    scope: str = "openid profile email groups"
    oidc_only: bool = False


class OidcAdminSettings(BaseModel):
    """Full OIDC configuration (including client_secret) for the settings page."""

    enabled: bool = False
    issuer: str = ""
    client_id: str = ""
    client_secret: str = ""
    redirect_uri: str = ""
    post_logout_redirect_uri: str = ""
    response_type: str = "code"
    scope: str = "openid profile email groups"
    # OIDC-only mode and admin bootstrap (see config.Settings for semantics).
    oidc_only: bool = False
    admin_group_claim: str = ""
    admin_group: str = ""
    # Regular-user mapping (see is_oidc_user_allowed for semantics).
    user_group_claim: str = ""
    user_group: str = ""
    # When True, OIDC access is restricted to an allowlist: only users matching
    # the admin OR the regular-user mapping are allowed in; everyone else is
    # denied and never provisioned (see has_user_restriction).
    restrict_to_groups: bool = False


class OidcIdentity(BaseModel):
    """Identity resolved from an OIDC authorization-code exchange.

    groups carries the values of the configured admin group claim (when any),
    used to decide whether the user should be granted admin rights.
    """

    username: str
    groups: list[str] = []


class OidcTestStep(BaseModel):
    """Single diagnostic step of the OIDC connectivity test."""

    name: str
    ok: bool
    detail: str


class OidcTestResult(BaseModel):
    """Aggregated result of the OIDC connectivity test.

    success is True only when every *critical* step succeeded (discovery
    reachable, required endpoints present, issuer coherent and client
    credentials not explicitly rejected).
    """

    success: bool
    steps: list[OidcTestStep] = []


# ─── Persistence helpers ──────────────────────────────────────────────────────


def load_oidc_config() -> dict[str, Any]:
    """Load the persisted OIDC config from disk. Returns {} when absent."""
    try:
        if _OIDC_CONFIG_FILE.exists():
            return cast(dict[str, Any], json.loads(_OIDC_CONFIG_FILE.read_text()))
    except Exception:
        pass
    return {}


def save_oidc_config(data: dict[str, Any]) -> None:
    """Persist OIDC configuration to disk."""
    _OIDC_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    _OIDC_CONFIG_FILE.write_text(json.dumps(data, indent=2))


# ─── Admin mapping helpers ────────────────────────────────────────────────────


def _matches_mapping(identity: OidcIdentity, group_claim: str, group: str) -> bool:
    """Return True when *identity* matches a group mapping.

    A match is granted when *group* is present in identity.groups (only when
    both the claim name and the expected group value are configured).
    """
    if group_claim and group:
        groups = {g.casefold() for g in identity.groups}
        if group.casefold() in groups:
            return True

    return False


def has_admin_mapping(merged: OidcAdminSettings) -> bool:
    """Return True when the admin group mapping is configured.

    Both the claim name and the expected group value must be set. When this is
    False, admin rights are managed manually (via the users panel) and must not
    be overwritten from OIDC on every login.
    """
    return bool(merged.admin_group_claim and merged.admin_group)


def is_oidc_admin(identity: OidcIdentity, merged: OidcAdminSettings) -> bool:
    """Return True when *identity* should be granted admin rights.

    Admin is granted when admin_group is present in identity.groups (only when
    both the claim name and the expected group value are configured).
    """
    return _matches_mapping(identity, merged.admin_group_claim, merged.admin_group)


def has_user_restriction(merged: OidcAdminSettings) -> bool:
    """Return True when OIDC access is restricted to mapped groups.

    Driven by the explicit restrict_to_groups toggle. When True, OIDC access is
    an allowlist: only users matching an admin mapping OR the regular-user
    mapping are allowed in (see is_oidc_user_allowed); everyone else is denied
    and never provisioned. When False, every authenticated OIDC user is admitted.
    """
    return merged.restrict_to_groups


def is_oidc_user_allowed(identity: OidcIdentity, merged: OidcAdminSettings) -> bool:
    """Return True when *identity* matches the regular-user mapping.

    Mirrors is_oidc_admin but against user_group. Only meaningful when
    has_user_restriction is True.
    """
    return _matches_mapping(identity, merged.user_group_claim, merged.user_group)


# ─── Config merge helper ──────────────────────────────────────────────────────


def resolve_oidc_settings(settings: Settings) -> OidcAdminSettings:
    """Merge the persisted JSON file over the env-var defaults.

    The JSON file always wins when a key is present, which lets admins change
    OIDC settings at runtime without restarting the container.
    """
    persisted = load_oidc_config()
    return OidcAdminSettings(
        enabled=persisted.get("enabled", settings.oidc_enabled),
        issuer=persisted.get("issuer", settings.oidc_issuer),
        client_id=persisted.get("client_id", settings.oidc_client_id),
        client_secret=persisted.get("client_secret", settings.oidc_client_secret),
        redirect_uri=persisted.get("redirect_uri", settings.oidc_redirect_uri),
        post_logout_redirect_uri=persisted.get(
            "post_logout_redirect_uri", settings.oidc_post_logout_redirect_uri
        ),
        response_type=persisted.get("response_type", settings.oidc_response_type),
        scope=persisted.get("scope", settings.oidc_scope),
        oidc_only=persisted.get("oidc_only", settings.oidc_only),
        admin_group_claim=persisted.get("admin_group_claim", settings.oidc_admin_group_claim),
        admin_group=persisted.get("admin_group", settings.oidc_admin_group),
        user_group_claim=persisted.get("user_group_claim", settings.oidc_user_group_claim),
        user_group=persisted.get("user_group", settings.oidc_user_group),
        restrict_to_groups=persisted.get("restrict_to_groups", settings.oidc_restrict_to_groups),
    )


# ─── Discovery document ───────────────────────────────────────────────────────


async def fetch_oidc_discovery(
    issuer: str, proxy: str | None, verify: str | bool = True
) -> dict[str, Any]:
    """Fetch and return the OIDC discovery document for *issuer*.

    Returns an empty dict when the request fails so callers can degrade
    gracefully (e.g. return empty endpoint strings) instead of raising.
    """
    normalized_issuer = issuer.rstrip("/")
    if not normalized_issuer:
        return {}

    try:
        async with httpx.AsyncClient(proxy=proxy, verify=verify) as client:
            response = await _oidc_request(
                client,
                "GET",
                f"{normalized_issuer}/.well-known/openid-configuration",
                check_status=False,
                timeout=DEFAULT_TIMEOUT,
            )
            if response.status_code == 200:
                return cast(dict[str, Any], response.json())
    except Exception:
        pass
    return {}


# ─── Public config builder ────────────────────────────────────────────────────


async def build_public_config(settings: Settings) -> OidcPublicConfig:
    """Build the OidcPublicConfig object served to the login page.

    Merges env vars with persisted overrides and enriches the result with
    endpoints from the OIDC discovery document (authorization + end-session).
    Returns a disabled config when OIDC is turned off.
    """
    merged = resolve_oidc_settings(settings)

    if not merged.enabled:
        return OidcPublicConfig(
            enabled=False,
            client_id="",
            issuer="",
            redirect_uri="",
            post_logout_redirect_uri="",
        )

    discovery = await fetch_oidc_discovery(
        merged.issuer, settings.httpx_proxy, settings.httpx_verify
    )

    return OidcPublicConfig(
        enabled=True,
        client_id=merged.client_id,
        issuer=merged.issuer,
        redirect_uri=merged.redirect_uri,
        post_logout_redirect_uri=merged.post_logout_redirect_uri,
        authorization_endpoint=discovery.get("authorization_endpoint", ""),
        end_session_endpoint=discovery.get("end_session_endpoint", ""),
        response_type=merged.response_type,
        scope=merged.scope,
        oidc_only=merged.oidc_only,
    )


# ─── Connectivity test ────────────────────────────────────────────────────────


async def test_oidc_connection(config: OidcAdminSettings, settings: Settings) -> OidcTestResult:
    """Run a live connectivity check against the configured OIDC provider.

    Validates, in order:
      1. the discovery document is reachable;
      2. the required endpoints (authorization/token/userinfo/jwks) are present;
      3. the discovery issuer matches the configured one;
      4. the signing keys (JWKS) can be fetched;
      5. the client_id/secret are not rejected by the token endpoint.

    The test uses the values passed in *config* (typically the unsaved form
    values) so an admin can validate settings before persisting them. When the
    submitted client_secret is empty, the persisted/env value is used instead
    (mirroring the "leave empty to keep current value" behaviour of the form).

    success is True only when the critical steps (1-3 and, when testable,
    step 5) succeed. The client-credentials step is best-effort: a provider may
    legitimately reject the client_credentials grant for an authorization-code
    client, which is reported without failing the whole test.
    """
    steps: list[OidcTestStep] = []
    proxy = settings.httpx_proxy

    issuer = config.issuer.rstrip("/")
    if not issuer:
        return OidcTestResult(
            success=False,
            steps=[
                OidcTestStep(
                    name="Issuer URL",
                    ok=False,
                    detail="No issuer URL configured.",
                )
            ],
        )

    # Fall back to the stored secret when the form left it empty.
    client_secret = config.client_secret or resolve_oidc_settings(settings).client_secret

    critical_ok = True
    discovery: dict[str, Any] = {}

    async with httpx.AsyncClient(proxy=proxy, verify=settings.httpx_verify) as client:
        # Step 1 — discovery document
        discovery_url = f"{issuer}/.well-known/openid-configuration"
        try:
            resp = await _oidc_request(client, "GET", discovery_url, timeout=DEFAULT_TIMEOUT)
            discovery = resp.json()
            steps.append(
                OidcTestStep(
                    name="Discovery document",
                    ok=True,
                    detail=f"Reached {discovery_url}",
                )
            )
        except Exception as exc:
            steps.append(
                OidcTestStep(
                    name="Discovery document",
                    ok=False,
                    detail=f"Failed to fetch {discovery_url}: {exc}",
                )
            )
            # Without discovery no further step is possible.
            return OidcTestResult(success=False, steps=steps)

        # Step 2 — required endpoints
        required = [
            "authorization_endpoint",
            "token_endpoint",
            "userinfo_endpoint",
            "jwks_uri",
        ]
        missing = [name for name in required if not discovery.get(name)]
        if missing:
            critical_ok = False
            steps.append(
                OidcTestStep(
                    name="Required endpoints",
                    ok=False,
                    detail=f"Missing from discovery: {', '.join(missing)}.",
                )
            )
        else:
            steps.append(
                OidcTestStep(
                    name="Required endpoints",
                    ok=True,
                    detail=("authorization, token, userinfo and jwks endpoints are published."),
                )
            )

        # Step 3 — issuer coherence
        disc_issuer = str(discovery.get("issuer", "")).rstrip("/")
        if disc_issuer and disc_issuer != issuer:
            critical_ok = False
            steps.append(
                OidcTestStep(
                    name="Issuer match",
                    ok=False,
                    detail=(
                        f"Discovery issuer '{disc_issuer}' differs from the configured '{issuer}'."
                    ),
                )
            )
        else:
            steps.append(
                OidcTestStep(
                    name="Issuer match",
                    ok=True,
                    detail=f"Issuer '{disc_issuer or issuer}' is coherent.",
                )
            )

        # Step 4 — signing keys (JWKS) — informational, not critical
        jwks_uri = discovery.get("jwks_uri", "")
        if jwks_uri:
            try:
                jwks_resp = await _oidc_request(client, "GET", jwks_uri, timeout=DEFAULT_TIMEOUT)
                keys = jwks_resp.json().get("keys", [])
                steps.append(
                    OidcTestStep(
                        name="Signing keys (JWKS)",
                        ok=bool(keys),
                        detail=(
                            f"{len(keys)} signing key(s) published."
                            if keys
                            else "JWKS reachable but contains no keys."
                        ),
                    )
                )
            except Exception as exc:
                steps.append(
                    OidcTestStep(
                        name="Signing keys (JWKS)",
                        ok=False,
                        detail=f"Failed to fetch JWKS: {exc}",
                    )
                )

        # Step 5 — client credentials (best-effort)
        token_endpoint = discovery.get("token_endpoint", "")
        if token_endpoint and config.client_id and client_secret:
            try:
                cred_resp = await _oidc_request(
                    client,
                    "POST",
                    token_endpoint,
                    check_status=False,
                    data={"grant_type": "client_credentials", "scope": config.scope},
                    auth=(config.client_id, client_secret),
                    timeout=DEFAULT_TIMEOUT,
                )
                error = ""
                try:
                    error = str(cred_resp.json().get("error", ""))
                except Exception:
                    pass

                if cred_resp.status_code == 200:
                    steps.append(
                        OidcTestStep(
                            name="Client credentials",
                            ok=True,
                            detail="client_id/secret accepted by the token endpoint.",
                        )
                    )
                elif error == "invalid_client":
                    critical_ok = False
                    steps.append(
                        OidcTestStep(
                            name="Client credentials",
                            ok=False,
                            detail=(
                                "Invalid client_id or client_secret "
                                "(rejected by the token endpoint)."
                            ),
                        )
                    )
                else:
                    # unsupported_grant_type / unauthorized_client / etc.: the
                    # credentials are recognised but this grant is not enabled —
                    # expected for authorization-code-only clients.
                    steps.append(
                        OidcTestStep(
                            name="Client credentials",
                            ok=True,
                            detail=(
                                "Credentials recognised; the client_credentials "
                                "grant is not enabled for this client "
                                f"(error='{error or cred_resp.status_code}'). "
                                "This is expected for a code-flow client."
                            ),
                        )
                    )
            except Exception as exc:
                steps.append(
                    OidcTestStep(
                        name="Client credentials",
                        ok=False,
                        detail=f"Token endpoint request failed: {exc}",
                    )
                )
        else:
            steps.append(
                OidcTestStep(
                    name="Client credentials",
                    ok=True,
                    detail="Skipped (client_id or client_secret not provided).",
                )
            )

    return OidcTestResult(success=critical_ok, steps=steps)


# ─── Authorization-code exchange ─────────────────────────────────────────────


def _extract_username(source: dict[str, Any]) -> str:
    """Pick the best username candidate from a userinfo/claims mapping."""
    return source.get("preferred_username") or source.get("name") or source.get("email") or ""


def _extract_groups(source: dict[str, Any], claim: str) -> list[str]:
    """Read the configured group claim and normalise it to a list of strings.

    Providers expose groups/roles either as a JSON array or as a single string;
    both shapes are normalised here. Returns an empty list when no claim name is
    configured or the value is absent.
    """
    if not claim:
        return []
    value = source.get(claim)
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple, set)):
        return [str(v) for v in value]
    return [str(value)]


def _collect_groups(source: dict[str, Any], merged: OidcAdminSettings) -> list[str]:
    """Collect group values from every configured group claim (admin + user).

    Admin and regular-user mappings may point at different claims (e.g. "groups"
    and "roles"); the values of all configured claims are merged into a single
    de-duplicated list used by both is_oidc_admin and is_oidc_user_allowed.
    """
    claims: list[str] = []
    for claim in (merged.admin_group_claim, merged.user_group_claim):
        if claim and claim not in claims:
            claims.append(claim)

    result: list[str] = []
    for claim in claims:
        for group in _extract_groups(source, claim):
            if group not in result:
                result.append(group)
    return result


# Asymmetric algorithms accepted for the id_token signature. HMAC ("HS*") and
# "none" are refused: the key must come from the provider's JWKS.
_ID_TOKEN_ALGORITHMS = frozenset(
    {
        "RS256",
        "RS384",
        "RS512",
        "PS256",
        "PS384",
        "PS512",
        "ES256",
        "ES384",
        "ES512",
        "EdDSA",
    }
)


async def _verify_id_token(
    client: httpx.AsyncClient,
    id_token: str,
    discovery: dict[str, Any],
    merged: OidcAdminSettings,
    configured_issuer: str,
    nonce: str,
) -> dict[str, Any]:
    """Verify the id_token against the provider's JWKS and return its claims.

    The signature, the issuer, the audience (client_id), the expiry and the
    nonce (sent on the authorization request, against replay) are checked. The
    JWKS is fetched with *client* so that the configured proxy and TLS settings
    apply.

    Raises:
        jwt.PyJWTError: the token is invalid, or no matching key is published.
        httpx.HTTPError: the JWKS cannot be fetched.
    """
    jwks_uri = str(discovery.get("jwks_uri", ""))
    if not jwks_uri:
        raise jwt.InvalidTokenError("The discovery document has no jwks_uri")

    header = jwt.get_unverified_header(id_token)
    algorithm = str(header.get("alg", ""))
    if algorithm not in _ID_TOKEN_ALGORITHMS:
        raise jwt.InvalidAlgorithmError(f"Unsupported id_token algorithm: {algorithm}")

    jwks_resp = await _oidc_request(client, "GET", jwks_uri, timeout=DEFAULT_TIMEOUT)
    key_set = jwt.PyJWKSet.from_dict(jwks_resp.json())

    kid = header.get("kid")
    if kid:
        try:
            signing_key = key_set[str(kid)]
        except KeyError as exc:
            raise jwt.InvalidTokenError("No JWKS key matches the id_token kid") from exc
    elif len(key_set.keys) == 1:
        signing_key = key_set.keys[0]
    else:
        raise jwt.InvalidTokenError("The id_token has no kid and the JWKS has many keys")

    # OIDC Discovery 4.3: the advertised issuer must be the configured one; the
    # id_token is then checked against the configured value, never the document.
    advertised_issuer = str(discovery.get("issuer", "")).rstrip("/")
    if advertised_issuer and advertised_issuer != configured_issuer:
        raise jwt.InvalidIssuerError("The discovery issuer does not match the configured issuer")
    issuer = configured_issuer
    claims: dict[str, Any] = jwt.decode(
        id_token,
        signing_key.key,
        algorithms=[algorithm],
        audience=merged.client_id,
        issuer=[issuer, f"{issuer}/"],
        options={"require": ["exp", "iss", "aud", "sub", "nonce"]},
    )
    if not hmac.compare_digest(str(claims["nonce"]), nonce):
        raise jwt.InvalidTokenError("The id_token nonce does not match")
    return claims


async def exchange_code_for_identity(
    code: str,
    settings: Settings,
    code_verifier: str,
    nonce: str,
) -> OidcIdentity:
    """Exchange an authorization code for an OIDC identity (username + groups).

    Steps:
    1. Fetch the discovery document to get token_endpoint and userinfo_endpoint.
    2. POST the code (plus the PKCE code_verifier) to token_endpoint
       (client_credentials in Basic Auth).
    3. Verify the id_token (signature, issuer, audience, expiry and nonce).
    4. Call userinfo_endpoint with the returned access_token; its sub must
       match the id_token sub (OIDC Core 5.3.2).

    The username and the configured admin group claim are merged from both the
    userinfo response and the id_token claims (userinfo wins).

    code_verifier is the PKCE (RFC 7636) proof matching the code_challenge sent
    to the authorization endpoint; the provider rejects the exchange if it does
    not match, protecting against authorization-code interception. nonce is the
    value sent on the authorization request, bound to the id_token.

    Raises on any HTTP failure so the calling route can wrap it in an
    appropriate HTTPException.
    """
    merged = resolve_oidc_settings(settings)

    async with httpx.AsyncClient(
        proxy=settings.httpx_proxy, verify=settings.httpx_verify
    ) as client:
        # Step 1 — discovery
        normalized_issuer = merged.issuer.rstrip("/")
        discovery_resp = await _oidc_request(
            client,
            "GET",
            f"{normalized_issuer}/.well-known/openid-configuration",
            timeout=DEFAULT_TIMEOUT,
        )
        discovery = discovery_resp.json()
        token_endpoint: str = discovery.get("token_endpoint", "")
        userinfo_endpoint: str = discovery.get("userinfo_endpoint", "")

        # Step 2 — exchange authorization code for tokens
        token_resp = await _oidc_request(
            client,
            "POST",
            token_endpoint,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": merged.redirect_uri,
                "code_verifier": code_verifier,
            },
            auth=(merged.client_id, merged.client_secret),
            timeout=DEFAULT_TIMEOUT,
        )
        token_data = token_resp.json()

        id_token: str = token_data.get("id_token", "")
        access_token_oidc: str = token_data.get("access_token", "")
        if not id_token:
            raise jwt.InvalidTokenError("The token response has no id_token")

        # Step 3 — id_token, always verified (it carries the nonce)
        claims = await _verify_id_token(
            client, id_token, discovery, merged, normalized_issuer, nonce
        )
        username = _extract_username(claims) or str(claims["sub"])
        groups = _collect_groups(claims, merged)

        # Step 4 — userinfo endpoint (preferred source of the profile)
        if userinfo_endpoint and access_token_oidc:
            userinfo_resp = await _oidc_request(
                client,
                "GET",
                userinfo_endpoint,
                headers={"Authorization": f"Bearer {access_token_oidc}"},
                timeout=DEFAULT_TIMEOUT,
            )
            userinfo = userinfo_resp.json()
            if str(userinfo.get("sub", "")) != str(claims["sub"]):
                raise jwt.InvalidTokenError("The userinfo sub does not match the id_token")
            username = _extract_username(userinfo) or username
            groups = _collect_groups(userinfo, merged) or groups

    logger.debug(
        "OIDC identity resolved: username=%s groups=%s",
        username or "oidc-user",
        groups,
    )
    return OidcIdentity(username=username or "oidc-user", groups=groups)
