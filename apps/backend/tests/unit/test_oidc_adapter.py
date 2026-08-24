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
  (``exp``/``iss``/``aud``/``sub``/``jti``) + custom claims mapped to ``Claims``
  (``org_id``/``project_ids``/``roles``) + DEFENSIVE parsing of malformed
  ``roles_json`` (→ 401, NEVER a 500) + blacklist integration (fail-closed).

Tests use ``make_jwt_token`` (forges valid AND malicious tokens) + a controllable
JWKS served via ``pytest-httpx`` (no real network, no Keycloak) + a fake
``BlacklistPort`` (no Valkey).

Traces to spec ``oidc-jwks-validation`` (all 11 scenarios) + spec
``jwt-revocation`` §consulta-de-blacklist-en-verify-token + §fail-closed.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import TYPE_CHECKING, Any

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt

from mobeats_kb.infrastructure.adapters.auth.exceptions import (
    AuthenticationError,
    BlacklistUnavailableError,
)
from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.blacklist_port import BlacklistPort

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import RSAKeyPair

ISSUER = "https://idp.test/realms/mobeats"
JWKS_URI = "https://idp.test/realms/mobeats/protocol/openid-connect/certs"
AUDIENCE = "mobeats-backend"
DEFAULT_KID = "test-key"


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
    }
    claims.update(overrides)
    return claims


def _b64url_json(obj: dict[str, Any]) -> bytes:
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=")


def _forge_hs256_confusion(claims: dict[str, Any], hmac_secret: str, kid: str = DEFAULT_KID) -> str:
    """Hand-craft an HS256 JWS using ``hmac_secret`` as the HMAC key.

    ``jose.jwt.encode`` REFUSES to sign HS256 with an RSA public PEM (it guards
    against exactly this), but a real attacker crafts the JWS manually. This is
    the classic algorithm-confusion token: HS256 over the signing input, keyed by
    the verifier's PUBLIC key bytes. The adapter MUST reject it on the allowlist.
    """
    header = {"alg": "HS256", "typ": "JWT", "kid": kid}
    signing_input = _b64url_json(header) + b"." + _b64url_json(claims)
    sig = hmac.new(hmac_secret.encode(), signing_input, hashlib.sha256).digest()
    return (signing_input + b"." + base64.urlsafe_b64encode(sig).rstrip(b"=")).decode("ascii")


# --------------------------------------------------------------------------- #
# Fake BlacklistPort — no Valkey, fully controllable                          #
# --------------------------------------------------------------------------- #


class FakeBlacklist(BlacklistPort):
    """In-memory fake of the blacklist port for adapter unit tests."""

    def __init__(self, *, revoked: set[str] | None = None, raises: BaseException | None = None):
        self.revoked: set[str] = revoked or set()
        self.raises = raises
        self.added: list[tuple[str, int]] = []

    async def add(self, jti: str, exp: int) -> None:
        if self.raises is not None:
            raise self.raises
        self.added.append((jti, exp))
        self.revoked.add(jti)

    async def is_revoked(self, jti: str) -> bool:
        if self.raises is not None:
            raise self.raises
        return jti in self.revoked


# --------------------------------------------------------------------------- #
# Fixtures                                                                     #
# --------------------------------------------------------------------------- #


@pytest.fixture
def blacklist() -> FakeBlacklist:
    """An empty, non-raising fake blacklist (token not revoked)."""
    return FakeBlacklist()


@pytest.fixture
def adapter(blacklist: FakeBlacklist) -> OIDCAuthAdapter:
    """An adapter wired to the test issuer/audience/JWKS URI + fake blacklist."""
    return OIDCAuthAdapter(
        issuer=ISSUER,
        audience=AUDIENCE,
        jwks_uri=JWKS_URI,
        blacklist=blacklist,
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
) -> None:
    """HS256 signed with the PUBLIC key as HMAC secret (alg-confusion) → rejected."""
    serve_jwks()
    # Classic algorithm-confusion: attacker uses the (public) verification key
    # as a symmetric HMAC secret. Must be rejected by the asymmetric allowlist.
    token = _forge_hs256_confusion(_valid_claims(), rsa_keypair.public_pem)

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_symmetric_alg_with_valid_kid_rejected(
    adapter: OIDCAuthAdapter,
    rsa_keypair: RSAKeyPair,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """HS256 + the TRUSTED kid → still rejected by the allowlist, BEFORE the key.

    The rejection must NOT happen "for the wrong reason" (kid-not-found): the
    token carries a VALID kid, so the only correct rejection is the algorithm
    allowlist check, which must run BEFORE the key is resolved/used (R-new3).
    """
    serve_jwks()  # the kid IS in the JWKS
    token = _forge_hs256_confusion(_valid_claims(), rsa_keypair.public_pem, kid=DEFAULT_KID)

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_prohibited_alg_never_invokes_decode_with_key(
    adapter: OIDCAuthAdapter,
    rsa_keypair: RSAKeyPair,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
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

    token = _forge_hs256_confusion(_valid_claims(), rsa_keypair.public_pem)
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
# 4.3 — Standard claims + custom claims + defensive parsing + blacklist        #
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


@pytest.mark.parametrize("missing_claim", ["exp", "iss", "aud", "sub", "jti"])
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
    ``require_*`` (cryptographic layer) AND ``_build_claims`` (adapter layer); ``jti``
    is enforced by ``_build_claims``. This test passes if EITHER layer rejects.
    """
    serve_jwks()
    claims = _valid_claims()
    del claims[missing_claim]
    token = make_jwt_token(claims)

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


# --- blacklist integration --------------------------------------------------- #


async def test_revoked_jti_in_verify_token_raises_auth_error(
    rsa_keypair: RSAKeyPair,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """A jti present in the blacklist → verify_token rejects it (401)."""
    serve_jwks()
    blacklist = FakeBlacklist(revoked={"tok-revoked"})
    adapter = OIDCAuthAdapter(
        issuer=ISSUER, audience=AUDIENCE, jwks_uri=JWKS_URI, blacklist=blacklist
    )
    token = make_jwt_token(_valid_claims(jti="tok-revoked"))

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_non_revoked_token_passes_blacklist_check(
    adapter: OIDCAuthAdapter,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """Empty blacklist → verify_token returns Claims normally."""
    serve_jwks()
    token = make_jwt_token(_valid_claims(jti="tok-active"))

    claims = await adapter.verify_token(token)
    assert claims.jti == "tok-active"


async def test_logout_then_verify_raises(
    rsa_keypair: RSAKeyPair,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """revoke(jti) then verify_token(same token) → 401 (logout flow)."""
    serve_jwks()
    blacklist = FakeBlacklist()
    adapter = OIDCAuthAdapter(
        issuer=ISSUER, audience=AUDIENCE, jwks_uri=JWKS_URI, blacklist=blacklist
    )
    exp = int(time.time()) + 900
    token = make_jwt_token(_valid_claims(jti="tok-logout-test", exp=exp))

    # First verification passes.
    await adapter.verify_token(token)
    # Logout: revoke the jti (delegates to blacklist.add).
    await adapter.revoke("tok-logout-test", exp)
    assert blacklist.added == [("tok-logout-test", exp)]

    # Next verification of the same token → rejected.
    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


async def test_valkey_unavailable_fail_closed(
    rsa_keypair: RSAKeyPair,
    make_jwt_token: Callable[..., str],
    serve_jwks: Callable[..., None],
) -> None:
    """Blacklist raises (Valkey down) → AuthenticationError, NEVER Claims."""
    serve_jwks()
    blacklist = FakeBlacklist(raises=BlacklistUnavailableError("down"))
    adapter = OIDCAuthAdapter(
        issuer=ISSUER, audience=AUDIENCE, jwks_uri=JWKS_URI, blacklist=blacklist
    )
    token = make_jwt_token(_valid_claims())

    with pytest.raises(AuthenticationError):
        result = await adapter.verify_token(token)
        pytest.fail(f"verify_token failed OPEN — returned {result!r} instead of raising")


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
    blacklist: FakeBlacklist,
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
            blacklist=blacklist,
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
