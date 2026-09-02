"""Unit tests for OIDCAuthAdapter (Fase 4 — Strict TDD, RED first).

The HEART of B2 security (R1: signature/auth bypass). Covers, with NEGATIVE
tests written FIRST:

- 4.1 JWKS cache + rotation (refresh on unknown ``kid``) + refresh failure → 401.
- 4.2 Signature + algorithm allowlist (``["RS256"]``). The most critical R1 tests:
  ``alg=none`` rejected, symmetric (``HS256``) rejected — including the
  algorithm-CONFUSION attack (HS256 signed with the PUBLIC key as the HMAC
  secret) AND the ORDER guarantee (the ``alg`` check happens BEFORE the key is
  ever used to decode — mitigates R-new3, the historical python-jose gotcha).
- 4.3 Standard claims (``exp``/``iss``/``aud``/``nbf``) + required claims
  (``exp``/``iss``/``aud``/``sub``) + custom claims mapped to ``Claims``
  (``org_id``/``project_ids``/``roles``) + DEFENSIVE parsing of malformed
  ``roles_json`` (→ 401, NEVER a 500).
- identity-authz-and-areas §5 (Google as IdP, S2): ``jti`` retired as a
  required claim (defaults to ``""``); ``iss`` accepts BOTH
  ``accounts.google.com`` and ``https://accounts.google.com``; ``require_iat``
  is now mandatory; ``email_verified`` must be true; ``hd`` must equal
  EXACTLY one member of the configured Workspace domain SET
  (``google_workspace_hds``, plural — multi-domain-workspace-access widened
  this from equality against ONE domain; never a suffix, prefix or wildcard
  match, which on domains is an authentication bypass). All verifiable with
  hand-built payloads — no Google credential needed.

Tests use ``make_jwt_token`` (forges valid AND malicious tokens) + a controllable
JWKS served via ``pytest-httpx`` (no real network, no Keycloak, no Google).

Traces to spec ``oidc-jwks-validation`` (all scenarios, including the
identity-authz-and-areas delta's ``claims-custom-decodificados`` and
``require-iat-obligatorio-para-la-revocacion-por-tokens-valid-from``).
"""

from __future__ import annotations

import base64
import json
import time
from typing import TYPE_CHECKING, Any

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt

from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthenticationError
from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter
from mobeats_kb.ports.auth_port import Claims

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import RSAKeyPair

ISSUER = "https://idp.test/realms/mobeats"
JWKS_URI = "https://idp.test/realms/mobeats/protocol/openid-connect/certs"
AUDIENCE = "mobeats-backend"
DEFAULT_KID = "test-key"
# Google's dual issuer form (identity-authz-and-areas §5, R5) — a SEPARATE
# constant, not a substitute for ISSUER: the adapter fixture below is
# constructed once with ISSUER only, and the dedicated dual-form tests build
# their OWN adapter instance with a tuple issuer, matching the constructor
# contract (`issuer: str | tuple[str, ...]`).
ISSUER_BARE = "accounts.google.com"
ISSUER_HTTPS = "https://accounts.google.com"
# The single Workspace domain the MODULE-LEVEL `adapter` fixture checks `hd`
# against (identity-authz-and-areas §5), wired in as a ONE-element tuple since
# the constructor takes the plural `google_workspace_hds`. NOT every fixture in
# this file: the multi-domain tests below build their own adapter from
# `GOOGLE_WORKSPACE_HDS`, and `test_no_hd_claim_accepted_when_google_workspace_
# hd_is_unconfigured` builds one from `()`.
GOOGLE_WORKSPACE_HD = "mobeats.io"
# Multi-domain set (multi-domain-workspace-access): one org, two real Google
# Workspace domains — used ONLY by the dedicated multi-domain tests below, a
# SEPARATE adapter instance from the module-level `adapter` fixture (which
# stays wired to the single-domain `GOOGLE_WORKSPACE_HD` constant above).
GOOGLE_WORKSPACE_HDS = ("tekiio.com.ar", "tekiio.com")


# --------------------------------------------------------------------------- #
# Helpers — build JWK documents and valid claim payloads                      #
# --------------------------------------------------------------------------- #


def _b64url_uint(value: int) -> str:
    length = (value.bit_length() + 7) // 8
    raw = value.to_bytes(length, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _public_jwk(public_key: rsa.RSAPublicKey, kid: str) -> dict[str, str]:
    numbers = public_key.public_numbers()
    return {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _b64url_uint(numbers.n),
        "e": _b64url_uint(numbers.e),
    }


def _jwks_doc(public_key: rsa.RSAPublicKey, kid: str) -> dict[str, Any]:
    return {"keys": [_public_jwk(public_key, kid)]}


# Fixed UUIDs for stable assertions (B3.0: org_id + project_ids MUST be valid UUIDs)
_TEST_ORG_ID = "550e8400-e29b-41d4-a716-446655440000"
_TEST_PROJ_1 = "6ba7b810-9dad-11d1-80b4-00c04fd430c8"
_TEST_PROJ_2 = "6ba7b811-9dad-11d1-80b4-00c04fd430c8"


def _valid_claims(**overrides: Any) -> dict[str, Any]:
    """A baseline of valid claims; override individual fields per test.

    B3.0: org_id and project_ids MUST be valid UUIDs (validated in _build_claims).
    Updated from 'org-abc'/'proj-1'/'proj-2' to stable UUID constants.

    identity-authz-and-areas §5: ``email_verified``/``hd`` are now part of the
    baseline — every test that does not care about them gets a token that
    passes those checks for free; the tests that DO care override them
    explicitly. ``iat`` stays present by default (``require_iat: True`` now
    rejects its absence at the crypto layer) — the dedicated missing-``iat``
    test deletes it explicitly.
    """
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": "user-123",
        "org_id": _TEST_ORG_ID,
        "project_ids": [_TEST_PROJ_1, _TEST_PROJ_2],
        "roles_json": json.dumps({_TEST_PROJ_1: "analyst", _TEST_PROJ_2: "viewer"}),
        "jti": "tok-xyz",
        "iss": ISSUER,
        "aud": AUDIENCE,
        "exp": now + 900,
        "iat": now,
        "email_verified": True,
        "hd": GOOGLE_WORKSPACE_HD,
    }
    claims.update(overrides)
    return claims


# --------------------------------------------------------------------------- #
# Fixtures                                                                     #
# --------------------------------------------------------------------------- #


@pytest.fixture
def adapter() -> OIDCAuthAdapter:
    """An adapter wired to the test issuer/audience/JWKS URI + Workspace domain."""
    return OIDCAuthAdapter(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_uri=JWKS_URI,
        google_workspace_hds=(GOOGLE_WORKSPACE_HD,),
    )


@pytest.fixture
def assert_all_responses_were_requested() -> bool:
    """Allow staged JWKS responses to go unused.

    Some negative tests reject the token on the algorithm allowlist BEFORE the
    JWKS is ever fetched (that ordering is the whole point of R-new3), so the
    staged JWKS response is intentionally left unconsumed. pytest-httpx would
    otherwise error at teardown.
    """
    return False


@pytest.fixture
def serve_jwks(rsa_keypair: RSAKeyPair, httpx_mock: Any) -> Callable[..., None]:
    """Return a helper that registers a JWKS HTTP response for a given kid.

    Each call adds ONE response to the mock queue, so a test can stage the
    sequence of JWKS bodies returned across refreshes (rotation).
    """

    def _serve(public_key: rsa.RSAPublicKey | None = None, kid: str = DEFAULT_KID) -> None:
        key = public_key if public_key is not None else rsa_keypair.public_key
        httpx_mock.add_response(url=JWKS_URI, json=_jwks_doc(key, kid), is_optional=True)

    return _serve


# =========================================================================== #
# 4.1 — JWKS cache / rotation / refresh failure                               #
# =========================================================================== #


async def test_jwks_cached_after_first_call(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
    httpx_mock: Any,
) -> None:
    """Two verify_token calls with the same kid → exactly 1 JWKS request."""
    serve_jwks()  # single JWKS response staged
    token = make_jwt_token(_valid_claims())

    await adapter.verify_token(token)
    await adapter.verify_token(token)

    jwks_requests = [r for r in httpx_mock.get_requests() if r.url == JWKS_URI]
    assert len(jwks_requests) == 1


async def test_unknown_kid_triggers_jwks_refresh(
    adapter: OIDCAuthAdapter,
    rsa_keypair: RSAKeyPair,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
    httpx_mock: Any,
) -> None:
    """A token with an unknown kid forces ONE JWKS refresh, then validates."""
    # First JWKS only has kid=A; the refresh returns a doc that also has kid=B.
    other_private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_public = other_private.public_key()
    other_pem = other_private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")

    serve_jwks(kid="A")  # initial cache: only kid=A
    httpx_mock.add_response(url=JWKS_URI, json=_jwks_doc(other_public, "B"))  # refresh: kid=B

    # Prime the cache with a kid=A token signed by the default keypair.
    await adapter.verify_token(make_jwt_token(_valid_claims(), kid="A"))

    # Now a kid=B token (new key) → triggers refresh → validates.
    token_b = make_jwt_token(_valid_claims(jti="tok-b"), key=other_pem, kid="B")
    claims = await adapter.verify_token(token_b)
    assert claims.jti == "tok-b"


async def test_jwks_refresh_failure_raises_auth_error(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    httpx_mock: Any,
) -> None:
    """JWKS endpoint unreachable → AuthenticationError (not a raw httpx error)."""
    httpx_mock.add_exception(httpx.ConnectError("connection refused"), url=JWKS_URI)
    token = make_jwt_token(_valid_claims())

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_unknown_kid_spam_does_not_amplify_jwks_fetches(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
    httpx_mock: Any,
) -> None:
    """Many tokens with DISTINCT unknown kids → bounded JWKS fetches (anti-stampede).

    Audit finding (blacklist-jwks-hexagonal): an UNAUTHENTICATED remote attacker can
    forge tokens carrying random ``kid`` values (the alg allowlist passes for RS256
    and ``kid`` is attacker-controlled). With a FRESH cache, the old code re-fetched
    the JWKS unconditionally on every unknown ``kid`` — turning each request into an
    outbound IdP fetch (DoS amplification, can trip IdP rate limits and break real
    auth).

    Contract: within the refresh window, the cache is populated ONCE; subsequent
    unknown-kid tokens reject WITHOUT re-fetching. So N>1 distinct unknown-kid
    tokens must produce at most ``initial_fetch + 1`` JWKS requests, NOT one per
    token.
    """
    # Cache starts empty: the first verify_token populates it (1 fetch). Every
    # later unknown-kid token must reuse that fresh cache, not hammer the IdP.
    # Stage MORE responses than the bounded contract allows: if the adapter is
    # vulnerable it consumes one per spam token, and the assertion below (count)
    # is what fails — not a missing-mock error at the mock layer.
    for _ in range(10):
        serve_jwks(kid="real")  # the only legitimate kid the IdP ever serves

    spam_count = 5
    for i in range(spam_count):
        # Each token has a DISTINCT unknown kid; no valid signature needed.
        token = make_jwt_token(_valid_claims(jti=f"spam-{i}"), kid=f"spam-{i}")
        with pytest.raises(AuthenticationError):
            await adapter.verify_token(token)

    jwks_requests = [r for r in httpx_mock.get_requests() if r.url == JWKS_URI]
    # At most ONE refresh beyond the initial population — never one per spam token.
    assert len(jwks_requests) <= 2, (
        f"unknown-kid spam amplified to {len(jwks_requests)} JWKS fetches "
        f"(expected <= 2 within the refresh window)"
    )


# =========================================================================== #
# 4.2 — Signature + algorithm allowlist (the core of R1 / R-new3)             #
# =========================================================================== #


async def test_valid_token_returns_claims(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """A well-formed RS256 token → a populated Claims object."""
    serve_jwks()
    token = make_jwt_token(_valid_claims())

    claims = await adapter.verify_token(token)

    assert isinstance(claims, Claims)
    assert claims.sub == "user-123"
    assert claims.jti == "tok-xyz"


async def test_id_token_with_at_hash_accepted(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """An ID token carrying ``at_hash`` (Cognito includes it) is ACCEPTED (B8 regression).

    The ID token is presented as the Bearer WITHOUT the access_token. python-jose
    defaults ``verify_at_hash=True``: on seeing an ``at_hash`` claim it tries to compare
    it against the access_token and, with none provided, raises "No access_token provided
    to compare against at_hash claim" → 401. That broke the first real Cognito login (the
    frontend correctly sends the ID token, which carries ``at_hash``; the access token does
    not, which is why local/Keycloak never hit it). The adapter sets ``verify_at_hash=False``
    — a resource server validates the ID token ALONE; the RS256 signature already guarantees
    integrity and aud/iss/exp/jti are still enforced. Before the fix this test is RED.
    """
    serve_jwks()
    token = make_jwt_token(_valid_claims(at_hash="8wIhimtCg8oAY7zdSFXGKQ"))

    claims = await adapter.verify_token(token)

    assert claims.sub == "user-123"
    assert claims.jti == "tok-xyz"


async def test_invalid_signature_raises_401(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """A token signed with a DIFFERENT RSA key → rejected (signature invalid)."""
    serve_jwks()  # JWKS has key #1
    other_private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_pem = other_private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    # signed with key #2 but presents the trusted kid → only signature differs
    token = make_jwt_token(_valid_claims(), key=other_pem)

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_alg_none_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """``alg=none`` (unsigned) → rejected explicitly."""
    serve_jwks()
    token = make_jwt_token(_valid_claims(), alg="none")

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_symmetric_alg_rejected(
    adapter: OIDCAuthAdapter,
    rsa_keypair: RSAKeyPair,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
    forge_hs256_confusion: Callable[..., str],
) -> None:
    """HS256 signed with the PUBLIC key as HMAC secret (alg-confusion) → rejected."""
    serve_jwks()
    # Classic algorithm-confusion: attacker uses the (public) verification key
    # as a symmetric HMAC secret. Must be rejected by the asymmetric allowlist.
    token = forge_hs256_confusion(_valid_claims(), rsa_keypair.public_pem)

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_symmetric_alg_with_valid_kid_rejected(
    adapter: OIDCAuthAdapter,
    rsa_keypair: RSAKeyPair,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
    forge_hs256_confusion: Callable[..., str],
) -> None:
    """HS256 + the TRUSTED kid → still rejected by the allowlist, BEFORE the key.

    The rejection must NOT happen "for the wrong reason" (kid-not-found): the
    token carries a VALID kid, so the only correct rejection is the algorithm
    allowlist check, which must run BEFORE the key is resolved/used (R-new3).
    """
    serve_jwks()  # the kid IS in the JWKS
    token = forge_hs256_confusion(_valid_claims(), rsa_keypair.public_pem, kid=DEFAULT_KID)

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_prohibited_alg_never_invokes_decode_with_key(
    adapter: OIDCAuthAdapter,
    rsa_keypair: RSAKeyPair,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
    forge_hs256_confusion: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """On a prohibited alg, ``jose.jwt.decode`` is NEVER reached (order guarantee).

    Spy on the decode function: a prohibited algorithm must be rejected by the
    allowlist check BEFORE any attempt to decode with a resolved key — so decode
    is invoked ZERO times. This proves the rejection is by ORDER, not by a
    downstream failure inside decode.
    """
    serve_jwks()
    calls: list[Any] = []

    import mobeats_kb.infrastructure.adapters.auth.oidc_adapter as mod

    real_decode = mod.jwt.decode

    def _spy_decode(*args: Any, **kwargs: Any) -> Any:
        calls.append((args, kwargs))
        return real_decode(*args, **kwargs)

    monkeypatch.setattr(mod.jwt, "decode", _spy_decode)

    token = forge_hs256_confusion(_valid_claims(), rsa_keypair.public_pem)
    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)

    assert calls == [], "decode must NOT be called when alg is prohibited"


async def test_decode_always_passes_explicit_RS256_list(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``jose.jwt.decode`` ALWAYS receives ``algorithms=["RS256"]`` hardcoded.

    Never derived from the token header, never an empty list. Spy captures the
    ``algorithms`` argument and asserts it is exactly ``["RS256"]``.
    """
    serve_jwks()
    captured: dict[str, Any] = {}

    import mobeats_kb.infrastructure.adapters.auth.oidc_adapter as mod

    real_decode = mod.jwt.decode

    def _spy_decode(token: str, key: Any, *args: Any, **kwargs: Any) -> Any:
        # algorithms may be positional or keyword depending on the call style.
        if "algorithms" in kwargs:
            captured["algorithms"] = kwargs["algorithms"]
        elif args:
            captured["algorithms"] = args[0]
        return real_decode(token, key, *args, **kwargs)

    monkeypatch.setattr(mod.jwt, "decode", _spy_decode)

    await adapter.verify_token(make_jwt_token(_valid_claims()))

    assert captured.get("algorithms") == ["RS256"]


async def test_decode_requires_aud_iss_sub_presence_at_crypto_layer(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``jose.jwt.decode`` is called with require_aud/iss/sub/exp (defense in depth).

    The claims-validation audit (finding C1) proved python-jose 3.5.0 ACCEPTS a
    token whose ``aud`` claim is ABSENT (``_validate_aud`` returns early; the raise
    is commented out). Today the only thing rejecting a missing ``aud`` is the
    ``_build_claims`` loop — a single point of failure. A refactor that drops
    ``aud`` from that loop ("jose already validates aud") would silently reopen a
    cross-audience token-replay bypass.

    This test is the crypto-layer lock: ``aud``/``iss``/``sub``/``exp`` presence
    MUST be enforced at the ``jwt.decode`` ``options`` level so jose itself rejects
    the absence, NOT only the adapter loop. Spy the options dict.
    """
    serve_jwks()
    captured: dict[str, Any] = {}

    import mobeats_kb.infrastructure.adapters.auth.oidc_adapter as mod

    real_decode = mod.jwt.decode

    def _spy_decode(token: str, key: Any, *args: Any, **kwargs: Any) -> Any:
        captured["options"] = kwargs.get("options", {})
        return real_decode(token, key, *args, **kwargs)

    monkeypatch.setattr(mod.jwt, "decode", _spy_decode)

    await adapter.verify_token(make_jwt_token(_valid_claims()))

    options = captured.get("options", {})
    assert options.get("require_aud") is True, "jose must enforce aud presence"
    assert options.get("require_iss") is True, "jose must enforce iss presence"
    assert options.get("require_sub") is True, "jose must enforce sub presence"
    assert options.get("require_exp") is True, "jose must enforce exp presence"


# =========================================================================== #
# 4.3 — Standard claims + custom claims + defensive parsing                   #
# =========================================================================== #


async def test_expired_token_raises_auth_error(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """exp in the past → rejected."""
    serve_jwks()
    token = make_jwt_token(_valid_claims(exp=int(time.time()) - 3600))

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_wrong_issuer_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """iss different from the configured issuer → rejected."""
    serve_jwks()
    token = make_jwt_token(_valid_claims(iss="https://evil.com"))

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_wrong_audience_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """aud different from the configured audience (mobeats-backend) → rejected."""
    serve_jwks()
    token = make_jwt_token(_valid_claims(aud="other-service"))

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_nbf_future_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """nbf = now + 300 (valid only in 5 min) → rejected."""
    serve_jwks()
    token = make_jwt_token(_valid_claims(nbf=int(time.time()) + 300))

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_custom_claims_mapped_correctly(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """org_id / project_ids (tuple) / roles (dict) mapped field-by-field.

    B3.0: uses UUID values for org_id and project_ids (_require_uuid validates them).
    """
    serve_jwks()
    exp = int(time.time()) + 900
    token = make_jwt_token(
        _valid_claims(
            sub="user-123",
            org_id=_TEST_ORG_ID,
            project_ids=[_TEST_PROJ_1, _TEST_PROJ_2],
            roles_json=json.dumps({_TEST_PROJ_1: "analyst", _TEST_PROJ_2: "viewer"}),
            jti="tok-xyz",
            exp=exp,
        )
    )

    claims = await adapter.verify_token(token)

    assert claims.sub == "user-123"
    assert claims.org_id == _TEST_ORG_ID
    assert claims.project_ids == (_TEST_PROJ_1, _TEST_PROJ_2)
    assert claims.roles == {_TEST_PROJ_1: "analyst", _TEST_PROJ_2: "viewer"}
    assert claims.jti == "tok-xyz"
    assert claims.exp == exp


async def test_custom_claims_mapped_correctly_without_org_id_or_jti(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """spec oidc-jwks-validation §claims-custom-decodificados:
    'retorna Claims(sub="user-123", ...) sin exigir org_id ni jti en el payload'.

    A Google-shaped token (no ``org_id``, no ``jti`` at all — exactly what a
    real Google ID token looks like) still maps to a well-formed ``Claims``:
    ``sub`` is present and correct, ``org_id`` falls back to the empty-string
    placeholder (identity resolution replaces it downstream), and ``jti``
    defaults to ``""`` rather than raising.
    """
    serve_jwks()
    claims = _valid_claims()
    del claims["org_id"]
    del claims["jti"]
    token = make_jwt_token(claims)

    resolved = await adapter.verify_token(token)

    assert resolved.sub == "user-123"
    assert resolved.org_id == ""
    assert resolved.jti == ""


async def test_missing_org_id_no_longer_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """No org_id claim → NO LONGER rejected here (identity-authz-and-areas, D3).

    Spec: oidc-jwks-validation §claims-custom-decodificados
      "token sin org_id ya NO es rechazado"

    ``org_id``/``project_ids``/``roles`` stop being read from the token
    entirely — ``get_current_claims`` (api/middleware/auth.py) resolves them
    from the database on every request (identity-provisioning). Google never
    emits ``org_id``; Cognito may still emit it and this adapter now ignores
    it. This adapter-level test only proves ``verify_token`` itself no longer
    raises for its absence — nothing here asserts what the DB resolution
    would produce (that is identity-provisioning's own test suite).
    """
    serve_jwks()
    claims = _valid_claims()
    del claims["org_id"]
    token = make_jwt_token(claims)

    resolved = await adapter.verify_token(token)
    assert resolved.org_id == "", (
        "with no org_id claim, the adapter's placeholder value MUST be the "
        "empty string — never a fabricated UUID, and never a raised exception"
    )


@pytest.mark.parametrize("missing_claim", ["exp", "iss", "aud", "sub"])
async def test_missing_required_standard_claim_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
    missing_claim: str,
) -> None:
    """Each required standard claim absent → 401 (exhaustive matrix).

    Anchors the spec contract (oidc-jwks-validation §validacion-de-claims-estandar)
    AND defends against a refactor that removes a claim from the enforcement loop.
    An attacker controls which claims it omits, so EVERY required claim must have a
    rejection test. ``exp``/``iss``/``aud``/``sub`` are doubly protected: jose's own
    ``require_*`` (cryptographic layer) AND ``_build_claims`` (adapter layer). This
    test passes if EITHER layer rejects.

    ``jti`` dropped from this matrix (identity-authz-and-areas §5): it is no
    longer required at all — see ``test_custom_claims_mapped_correctly_without_org_id_or_jti``
    and ``test_missing_jti_no_longer_rejected_and_defaults_to_empty_string``.
    """
    serve_jwks()
    claims = _valid_claims()
    del claims[missing_claim]
    token = make_jwt_token(claims)

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


# =========================================================================== #
# identity-authz-and-areas §5 — Google as IdP: jti optional, require_iat,      #
# iss dual-form, email_verified, hd (spec oidc-jwks-validation delta)         #
# =========================================================================== #


async def test_missing_jti_no_longer_rejected_and_defaults_to_empty_string(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """spec oidc-jwks-validation §claims-custom-decodificados:
    'retorna Claims con jti == "", sin excepción'.

    Google ID tokens never carry a ``jti`` at all. A token missing it MUST
    verify normally — ``jti`` is a log-only field now, never a guard.
    """
    serve_jwks()
    claims = _valid_claims()
    del claims["jti"]
    token = make_jwt_token(claims)

    resolved = await adapter.verify_token(token)

    assert resolved.jti == ""


async def test_missing_iat_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """spec oidc-jwks-validation §require-iat-obligatorio-para-la-revocacion-por-tokens-valid-from.

    identity-authz-and-areas §5: ``require_iat: True`` now rejects a token
    with no ``iat`` at the crypto layer — revocation by ``tokens_valid_from``
    (``identity-provisioning``) needs ``iat`` to compare against, and this is
    the earlier of the two defence-in-depth layers (the other is the
    fail-closed guard in ``identity_adapter.py``, which stays as a second
    line — see that spec's own updated scenario).

    NAMED MUTATION: flipping ``require_iat`` back to ``False`` in the decode
    options MUST turn this test from RED to GREEN→pass (i.e. make it fail —
    the token would then verify despite missing ``iat``).
    """
    serve_jwks()
    claims = _valid_claims()
    del claims["iat"]
    token = make_jwt_token(claims)

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_google_issuer_accepts_bare_and_https_forms(
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """spec oidc-jwks-validation §claims-custom-decodificados:
    'los dos [tokens] pasan la validación de issuer'.

    identity-authz-and-areas §5 (R5): Google historically emits BOTH
    ``accounts.google.com`` and ``https://accounts.google.com`` as ``iss``.
    The adapter's ``issuer`` constructor param accepts a tuple of accepted
    forms (python-jose's ``issuer`` decode option accepts a str OR an
    iterable) — a SEPARATE adapter instance from the module-level ``adapter``
    fixture, which is wired to the single-string ``ISSUER`` used everywhere
    else in this file.
    """
    serve_jwks()
    google_adapter = OIDCAuthAdapter(
        issuer=(ISSUER_BARE, ISSUER_HTTPS),
        audience=AUDIENCE,
        jwks_uri=JWKS_URI,
        google_workspace_hds=(GOOGLE_WORKSPACE_HD,),
    )

    bare_token = make_jwt_token(_valid_claims(iss=ISSUER_BARE))
    https_token = make_jwt_token(_valid_claims(iss=ISSUER_HTTPS))

    bare_claims = await google_adapter.verify_token(bare_token)
    https_claims = await google_adapter.verify_token(https_token)

    assert bare_claims.sub == "user-123"
    assert https_claims.sub == "user-123"


async def test_google_email_not_verified_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """spec oidc-jwks-validation §claims-custom-decodificados:
    'email_verified false es rechazado'.

    identity-authz-and-areas §5: identity resolution looks the person up by
    email — an IdP that has not verified the address cannot be trusted for
    that lookup.

    NAMED MUTATION: removing the ``_require_email_verified`` call from
    ``_build_claims`` MUST turn this test from RED to pass-when-it-shouldn't
    (i.e. it stops raising).
    """
    serve_jwks()
    token = make_jwt_token(_valid_claims(email_verified=False))

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_google_hosted_domain_mismatch_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """spec oidc-jwks-validation §claims-custom-decodificados:
    'hd distinto al dominio configurado es rechazado'.

    A Google account from a DIFFERENT Workspace domain (or another org
    entirely) must never authenticate against this deployment's identity
    lookup, even though the token is otherwise perfectly valid.
    """
    serve_jwks()
    token = make_jwt_token(_valid_claims(hd="another-company.com"))

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_google_personal_account_with_no_hd_claim_rejected_with_workspace_message(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """A personal @gmail.com account (no ``hd`` claim AT ALL, not merely a
    wrong one — Google only emits ``hd`` for Workspace accounts) is rejected
    with a message that names the REAL cause.

    This is the distinction the brief is explicit about: the absence of
    ``hd`` means "not a Workspace account" (an authorization rejection), NOT
    "missing required claim" (which would send whoever reads the log
    debugging a malformed token instead of noticing a personal account was
    used). Asserting on the exception's own message (not just its type) is
    what actually pins that distinction — asserting only ``AuthenticationError``
    would pass identically whether or not this test's whole point held.
    """
    serve_jwks()
    claims = _valid_claims()
    del claims["hd"]
    token = make_jwt_token(claims)

    with pytest.raises(AuthenticationError) as exc_info:
        await adapter.verify_token(token)

    message = str(exc_info.value).lower()
    assert "missing required claim" not in message, (
        "a personal account with no 'hd' claim must NOT be reported as a "
        "malformed/missing-claim token — that sends the reader looking for a "
        "broken token instead of noticing a personal Google account was used"
    )
    assert "workspace" in message


async def test_no_hd_claim_accepted_when_google_workspace_hd_is_unconfigured(
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """Orchestrator correction (2026-08-24): an EMPTY ``google_workspace_hds``
    means "no Workspace domain to check" — the truthful state for Keycloak and
    Cognito, NEITHER of which ever emits ``hd`` at all. A token with no ``hd``
    claim MUST verify normally against an adapter configured with an empty
    domain — this is a SEPARATE adapter instance from the module-level
    ``adapter`` fixture (which is wired to ``GOOGLE_WORKSPACE_HD`` and is what
    ``test_google_personal_account_with_no_hd_claim_rejected_with_workspace_message``
    exercises instead — the two tests are the "off" and "on" halves of the
    same conditional check).

    ``Settings`` separately refuses to boot with a Google issuer and an empty
    domain (``tests/unit/test_settings_google_workspace_hd.py``) — that is
    what makes skipping the check here safe rather than a silent hole.

    NAMED MUTATION (paired with the ``Settings`` mutation in the settings
    test file): making ``_require_workspace_domain`` skip UNCONDITIONALLY
    (ignoring ``self._google_workspace_hds`` entirely — note the plural: the
    attribute is a tuple, and the singular name this instruction used to give
    does not exist, so the mutation was not reproducible as written) would
    make THIS test
    stay green for the wrong reason but turn
    ``test_google_personal_account_with_no_hd_claim_rejected_with_workspace_message``
    and ``test_google_hosted_domain_mismatch_rejected`` from RED to
    pass-when-they-shouldn't (they stop raising) — that is the test that
    catches this specific mutation.
    """
    serve_jwks()
    no_domain_adapter = OIDCAuthAdapter(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_uri=JWKS_URI,
        google_workspace_hds=(),  # explicitly unconfigured — Keycloak/Cognito shape
    )
    claims = _valid_claims()
    del claims["hd"]
    token = make_jwt_token(claims)

    resolved = await no_domain_adapter.verify_token(token)

    assert resolved.sub == "user-123"


async def test_google_hosted_domain_accepted_for_any_configured_domain(
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """spec oidc-jwks-validation §claims-custom-decodificados:
    'hd que coincide con CUALQUIER dominio configurado es aceptado'.

    (multi-domain-workspace-access): one org, two Workspace domains
    (``tekiio.com.ar`` and ``tekiio.com``) — a token from EITHER configured
    domain must pass, not just the first one in the tuple. An equality check
    against a single domain (the pre-multi-domain shape) would reject this.
    """
    serve_jwks()
    multi_domain_adapter = OIDCAuthAdapter(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_uri=JWKS_URI,
        google_workspace_hds=GOOGLE_WORKSPACE_HDS,
    )
    token = make_jwt_token(_valid_claims(hd="tekiio.com"))

    claims = await multi_domain_adapter.verify_token(token)

    assert claims.sub == "user-123"


async def test_google_hosted_domain_mismatch_message_enumerates_all_configured_domains(
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """The rejection message MUST name EVERY configured domain, not just one.

    (multi-domain-workspace-access): with more than one domain configured, an
    operator reading a message naming only ONE cannot tell whether the
    token's domain was allowed under a DIFFERENT configured entry — the
    message is the only place the `hd` value is recorded at all
    (`api/error_handlers.py:146`).
    """
    serve_jwks()
    multi_domain_adapter = OIDCAuthAdapter(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_uri=JWKS_URI,
        google_workspace_hds=GOOGLE_WORKSPACE_HDS,
    )
    token = make_jwt_token(_valid_claims(hd="evil.com"))

    with pytest.raises(AuthenticationError) as exc_info:
        await multi_domain_adapter.verify_token(token)

    message = str(exc_info.value)
    assert "tekiio.com.ar" in message
    # `tekiio.com` is a SUBSTRING of `tekiio.com.ar`, so a bare
    # `assert "tekiio.com" in message` is ENTAILED by the assertion above and
    # adds ZERO constraint: it holds for a message rendering only the FIRST
    # domain — i.e. the pre-multi-domain, single-domain wording this test
    # exists to reject — leaving the test unable to fail for the property in
    # its own name. Measured 2026-09-02: mutating the message to interpolate
    # `self._google_workspace_hds[0]!r` left this test PASSING.
    #
    # Deleting every occurrence of the longer domain first is what makes the
    # shorter domain's presence INDEPENDENT evidence. Done by string surgery
    # rather than by choosing two non-overlapping domains because the overlap
    # is LOAD-BEARING elsewhere: `test_google_hosted_domain_subdomain_not_
    # matched_by_suffix` below needs `tekiio.com` inside
    # `GOOGLE_WORKSPACE_HDS` so that `"sub.tekiio.com".endswith(...)` exposes
    # an `endswith` mutant. Removing it from the shared constant would trade
    # one vacuous test for another.
    #
    # Format-independent on purpose: this holds for the current tuple-`repr`
    # rendering and for any comma-joined rewrite of the message.
    residual = message.replace("tekiio.com.ar", "")
    assert "tekiio.com" in residual, (
        "the rejection message MUST enumerate EVERY configured domain; a "
        "message naming only the first domain would leave no independent "
        f"occurrence of 'tekiio.com'. residual={residual!r}"
    )


async def test_google_hosted_domain_subdomain_not_matched_by_suffix(
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """A subdomain of a configured domain MUST NOT be accepted by suffix match.

    (multi-domain-workspace-access): membership MUST be EXACT equality
    against the enumerated set — never suffix, prefix, or wildcard. Suffix
    matching on domains is an authentication bypass.

    NAMED MUTATION: rewriting the membership check as
    ``any(hd.endswith(domain) for domain in ...)`` MUST turn this test from
    RED to pass-when-it-shouldn't — this is the test that catches that
    specific regression; the module docstring's own principle (a widened
    trust boundary must be bought for something) is what it enforces.
    """
    serve_jwks()
    multi_domain_adapter = OIDCAuthAdapter(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_uri=JWKS_URI,
        google_workspace_hds=GOOGLE_WORKSPACE_HDS,
    )
    token = make_jwt_token(_valid_claims(hd="sub.tekiio.com"))

    with pytest.raises(AuthenticationError):
        await multi_domain_adapter.verify_token(token)


# --- defensive parsing of custom claim SHAPE (closes R4, consumer side) ------ #


async def test_malformed_roles_json_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """roles_json that is not parseable JSON → 401, NEVER a 500 (json.loads crash)."""
    serve_jwks()
    token = make_jwt_token(_valid_claims(roles_json="{not valid json"))

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_roles_json_not_an_object_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """roles_json that parses to a non-object (array/number) → 401, not a crash."""
    serve_jwks()
    token = make_jwt_token(_valid_claims(roles_json=json.dumps(["proj-1", "analyst"])))

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_roles_json_non_string_values_handled(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """roles with a non-string value ({"proj": 123}) is handled, never crashes.

    Either rejected (401) or coerced defensively (treated as Role.NONE downstream)
    — but NEVER an unhandled exception (500).
    """
    serve_jwks()
    token = make_jwt_token(_valid_claims(roles_json=json.dumps({"proj-1": 123})))

    try:
        claims = await adapter.verify_token(token)
    except AuthenticationError:
        return  # rejecting is acceptable
    # If accepted, the value must have been coerced to a string defensively.
    assert all(isinstance(v, str) for v in claims.roles.values())


async def test_project_ids_non_string_values_handled(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """project_ids with non-string elements → handled defensively, never a crash."""
    serve_jwks()
    token = make_jwt_token(_valid_claims(project_ids=["proj-1", 999]))

    try:
        claims = await adapter.verify_token(token)
    except AuthenticationError:
        return  # rejecting is acceptable
    assert all(isinstance(p, str) for p in claims.project_ids)


# =========================================================================== #
# 4.x — Remaining rejection branches (security-relevant; ≥90% coverage gate)   #
# =========================================================================== #


async def test_malformed_token_header_rejected(
    adapter: OIDCAuthAdapter,
    serve_jwks: Callable[..., None],
) -> None:
    """A token whose header cannot be parsed → 401, NEVER an unhandled JWTError.

    Garbage in the Bearer position must fail closed at the very first step
    (header parse), before any key resolution.
    """
    serve_jwks()
    with pytest.raises(AuthenticationError):
        await adapter.verify_token("not-a-jwt.at-all")


async def test_token_without_kid_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """A token with NO ``kid`` in the header → 401.

    Without a kid the signing key cannot be resolved unambiguously; accepting it
    would force a guess across the JWKS (a downgrade vector). Reject outright.
    """
    serve_jwks()
    token = make_jwt_token(_valid_claims(), kid=None)

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_kid_absent_after_refresh_rejected(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    httpx_mock: Any,
) -> None:
    """Unknown kid that is STILL absent after the single refresh → 401.

    Distinct from the network-failure case: here the JWKS endpoint answers fine
    (twice) but simply never contains the requested kid. After exactly one
    rotation refresh the adapter must give up and reject — not loop, not 500.
    """
    # Both the initial fetch and the refresh serve a JWKS for kid="server-key",
    # but the token presents kid="ghost" which never appears.
    httpx_mock.add_response(url=JWKS_URI, json={"keys": []})  # initial: empty
    httpx_mock.add_response(url=JWKS_URI, json={"keys": []})  # refresh: still empty
    token = make_jwt_token(_valid_claims(), kid="ghost")

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_injected_http_client_is_used_for_jwks(
    rsa_keypair: RSAKeyPair,
    make_jwt_token: Callable[..., str],
    httpx_mock: Any,
) -> None:
    """An injected ``http_client`` (composition-root path) is used for the JWKS.

    The default fixture lets the adapter build its own client; the composition
    root injects a shared one. Cover that branch end-to-end: inject a real
    AsyncClient (mocked transport via pytest-httpx) and verify a valid token
    still validates.
    """
    httpx_mock.add_response(url=JWKS_URI, json=_jwks_doc(rsa_keypair.public_key, DEFAULT_KID))
    async with httpx.AsyncClient() as client:
        adapter = OIDCAuthAdapter(
            issuer=ISSUER,
            audience=AUDIENCE,
            jwks_uri=JWKS_URI,
            google_workspace_hds=(GOOGLE_WORKSPACE_HD,),
            http_client=client,
        )
        claims = await adapter.verify_token(make_jwt_token(_valid_claims()))

    assert claims.sub == "user-123"


async def test_non_integer_exp_rejected(
    adapter: OIDCAuthAdapter,
    rsa_keypair: RSAKeyPair,
    serve_jwks: Callable[..., None],
) -> None:
    """A signed token whose ``exp`` is not an integer → 401, never an int() crash.

    jose's own exp check coerces, so we forge a token where exp survives decode
    but is a non-numeric string, exercising the defensive ``int(exp)`` guard in
    the claim mapper.
    """
    serve_jwks()
    # Build a real RS256 token, then verify the mapper guards a bad exp type.
    # jose rejects non-numeric exp at decode, so we assert the broader contract:
    # any exp that cannot become an int → AuthenticationError (not a 500).
    claims = _valid_claims(exp="not-a-number")
    token = jwt.encode(
        claims, rsa_keypair.private_pem, algorithm="RS256", headers={"kid": DEFAULT_KID}
    )

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)
