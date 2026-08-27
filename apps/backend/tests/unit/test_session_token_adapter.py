"""Unit tests for RS256SessionTokenAdapter (B1 — Strict TDD, RED first).

The app's OWN session token. After `google-idp-and-backend-session`, the Bearer
the frontend sends is no longer Google's ID token: the backend validates Google's
ID token ONCE inside the code-exchange endpoint and then signs its own token.
Design D1 explains why; the measured reason it has to work this way is that Google
refuses the code exchange without `client_secret`, so the exchange cannot happen
in the browser.

This adapter is BOTH sides of that token: it issues (signs) and it verifies. It is
the single most security-critical class added by this change, so the negative tests
come first and the algorithm-confusion family is covered explicitly — same threat
model `test_oidc_adapter.py` already pins for the Google path.

Three things here are pinning DESIGN DECISIONS, not just behaviour, and they must
not be "fixed" by loosening them:

- `test_verify_leaves_authorization_fields_empty` pins design D4. The token carries
  NO `org_id`/`project_ids`/`roles`. Those are resolved from Postgres on every
  request (`IdentityResolverPort`). Filling them from the token would reintroduce
  the aging-claims problem `identity-authz-and-areas` removed.
- `test_verify_rejects_a_token_shaped_like_a_google_id_token` pins design D6, the
  token-confusion mitigation. If this adapter ever accepted a Google ID token, any
  `tekiio.com.ar` account holding one minted for our `client_id` — INCLUDING one
  whose app user row is `inactive` — would authenticate straight against the API,
  skipping the per-request status and `tokens_valid_from` checks that PRD :122
  requires. The mitigation is written in design.md; this test is what verifies it.
- `test_clock_skew_leeway_is_actually_applied` exists because a configured-but-
  ignored option is a silent no-op, and this repo already shipped one: a
  `pkce_method` setting on oidc-client-ts that did nothing, fronted by a false
  `@ts-expect-error`. Asserting the leeway CHANGES an outcome is the only way to
  know the library honours it.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import pytest
from jose import jwt

from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthenticationError
from mobeats_kb.infrastructure.adapters.auth.session_token_adapter import (
    RS256SessionTokenAdapter,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.conftest import RSAKeyPair

ISSUER = "https://api.kb.test"
AUDIENCE = "mobeats-kb-api"
USER_ID = "3f8c1d2e-4a5b-6c7d-8e9f-0a1b2c3d4e5f"
TTL_SECONDS = 8 * 60 * 60

# Google's real issuer/audience shape, used only to prove this adapter rejects it.
GOOGLE_ISSUER = "https://accounts.google.com"
GOOGLE_AUDIENCE = "965524254735-1tc0qpmen7imc3d97ed5epe5vl6480o2.apps.googleusercontent.com"


def _valid_payload(*, jti: str, **overrides: object) -> dict[str, object]:
    """A payload this adapter WOULD accept, so a rejection test isolates one cause.

    Every attack test below starts from a payload that is valid in every other
    respect. Without that, a test could pass because the token was malformed in
    some second way, and would keep passing after the defence it names was removed.
    """
    now = int(time.time())
    payload: dict[str, object] = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": USER_ID,
        "jti": jti,
        "iat": now,
        "exp": now + 3600,
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def adapter(rsa_keypair: RSAKeyPair) -> RS256SessionTokenAdapter:
    return RS256SessionTokenAdapter(
        private_key_pem=rsa_keypair.private_pem,
        public_key_pem=rsa_keypair.public_pem,
        issuer=ISSUER,
        audience=AUDIENCE,
        ttl_seconds=TTL_SECONDS,
        leeway_seconds=30,
    )


# --------------------------------------------------------------------------- #
# Round trip                                                                  #
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_issued_token_verifies_and_carries_the_user_id(
    adapter: RS256SessionTokenAdapter,
) -> None:
    issued = adapter.issue(user_id=USER_ID)
    claims = await adapter.verify_token(issued.token)

    assert claims.sub == USER_ID
    assert claims.jti  # a real, non-empty jti — Google ID tokens had none
    assert claims.exp == issued.expires_at


def test_issue_sets_exp_from_the_configured_ttl(adapter: RS256SessionTokenAdapter) -> None:
    before = int(time.time())
    issued = adapter.issue(user_id=USER_ID)

    # Bounded assertion rather than an exact equality on a clock read.
    assert before + TTL_SECONDS <= issued.expires_at <= before + TTL_SECONDS + 5


def test_two_issued_tokens_have_different_jti(adapter: RS256SessionTokenAdapter) -> None:
    """A reused jti would make per-token revocation impossible to key on."""
    first = jwt.get_unverified_claims(adapter.issue(user_id=USER_ID).token)
    second = jwt.get_unverified_claims(adapter.issue(user_id=USER_ID).token)

    assert first["jti"] != second["jti"]


# --------------------------------------------------------------------------- #
# Design pins                                                                 #
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_verify_leaves_authorization_fields_empty(
    adapter: RS256SessionTokenAdapter,
) -> None:
    """Design D4: authorization comes from Postgres per request, never the token."""
    claims = await adapter.verify_token(adapter.issue(user_id=USER_ID).token)

    assert claims.org_id == ""
    assert claims.project_ids == ()
    assert claims.roles == {}


def test_issued_token_carries_no_authorization_claims(
    adapter: RS256SessionTokenAdapter,
) -> None:
    """Same pin, one layer lower: the claims are not merely ignored, they are ABSENT.

    Verifying only that `Claims` comes back empty would still pass if the payload
    carried `org_id` and the mapping happened to drop it. Absent is the contract.
    """
    payload = jwt.get_unverified_claims(adapter.issue(user_id=USER_ID).token)

    for forbidden in ("org_id", "project_ids", "roles", "roles_json", "email"):
        assert forbidden not in payload


@pytest.mark.asyncio
async def test_verify_rejects_a_token_shaped_like_a_google_id_token(
    adapter: RS256SessionTokenAdapter,
    rsa_keypair: RSAKeyPair,
) -> None:
    """Design D6. Signed with OUR key, so only iss/aud can save us — and they must.

    Signing it with our own private key is the strongest form of this test: it
    removes the signature as the thing doing the rejecting, so a pass proves the
    issuer/audience checks are what reject it.
    """
    now = int(time.time())
    google_shaped = jwt.encode(
        {
            "iss": GOOGLE_ISSUER,
            "aud": GOOGLE_AUDIENCE,
            "sub": "104217819384756291043",
            "email": "someone@tekiio.com.ar",
            "hd": "tekiio.com.ar",
            "iat": now,
            "exp": now + 3600,
        },
        rsa_keypair.private_pem,
        algorithm="RS256",
    )

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(google_shaped)


# --------------------------------------------------------------------------- #
# Rejection paths                                                             #
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_verify_rejects_a_wrong_issuer_with_the_right_audience(
    adapter: RS256SessionTokenAdapter, rsa_keypair: RSAKeyPair
) -> None:
    """Isolates the issuer check. Added because mutation testing demanded it.

    ``test_verify_rejects_a_token_shaped_like_a_google_id_token`` changes BOTH
    ``iss`` and ``aud``, so either check alone is enough to make it pass — which
    means neither was individually verified. Disabling the issuer check left the
    suite green. This token is wrong in EXACTLY one way.
    """
    token = jwt.encode(
        _valid_payload(jti="wrong-iss", iss="https://evil.test"),
        rsa_keypair.private_pem,
        algorithm="RS256",
    )

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


@pytest.mark.asyncio
async def test_verify_rejects_a_wrong_audience_with_the_right_issuer(
    adapter: RS256SessionTokenAdapter, rsa_keypair: RSAKeyPair
) -> None:
    """Isolates the audience check — the other half of the pair above.

    Matters beyond symmetry: a token minted by THIS issuer for a DIFFERENT
    audience is a real artefact if the same key ever signs for another service.
    """
    token = jwt.encode(
        _valid_payload(jti="wrong-aud", aud="some-other-service"),
        rsa_keypair.private_pem,
        algorithm="RS256",
    )

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


@pytest.mark.asyncio
async def test_prohibited_alg_is_rejected_before_decode_is_ever_called(
    adapter: RS256SessionTokenAdapter,
    rsa_keypair: RSAKeyPair,
    forge_hs256_confusion: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The allowlist must reject by ORDER, before the key is handed to the decoder.

    Added because mutation testing proved the point was unverified: deleting the
    explicit allowlist check left all 18 tests green, since ``jwt.decode`` also
    receives ``algorithms=_ALLOWED_ALGORITHMS`` and rejects the token anyway. That
    makes the two indistinguishable by outcome — only by ORDER. Spying on
    ``decode`` and asserting ZERO calls is what tells them apart.

    Same guarantee ``test_oidc_adapter.py`` pins for the Google path (R-new3).
    """
    confused = forge_hs256_confusion(_valid_payload(jti="order"), rsa_keypair.public_pem, kid=None)

    import mobeats_kb.infrastructure.adapters.auth.session_token_adapter as mod

    calls: list[object] = []
    real_decode = mod.jwt.decode

    def _spy_decode(*args: object, **kwargs: object) -> object:
        calls.append((args, kwargs))
        return real_decode(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(mod.jwt, "decode", _spy_decode)

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(confused)

    assert calls == [], "decode must NOT be called when alg is prohibited"


@pytest.mark.asyncio
async def test_verify_rejects_an_expired_token(
    adapter: RS256SessionTokenAdapter, rsa_keypair: RSAKeyPair
) -> None:
    now = int(time.time())
    expired = jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": USER_ID,
            "jti": "expired-token",
            "iat": now - 7200,
            "exp": now - 3600,
        },
        rsa_keypair.private_pem,
        algorithm="RS256",
    )

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(expired)


@pytest.mark.asyncio
async def test_verify_rejects_a_tampered_payload(
    adapter: RS256SessionTokenAdapter,
) -> None:
    """Flip the sub in the payload segment; the signature must no longer match."""
    header, payload, signature = adapter.issue(user_id=USER_ID).token.split(".")
    other = adapter.issue(user_id="00000000-0000-0000-0000-000000000000")
    _, other_payload, _ = other.token.split(".")

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(f"{header}.{other_payload}.{signature}")


@pytest.mark.asyncio
async def test_verify_rejects_a_token_signed_by_a_different_key(
    adapter: RS256SessionTokenAdapter,
) -> None:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa as rsa_mod

    foreign = rsa_mod.generate_private_key(public_exponent=65537, key_size=2048)
    foreign_pem = foreign.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")

    now = int(time.time())
    token = jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": USER_ID,
            "jti": "foreign-key",
            "iat": now,
            "exp": now + 3600,
        },
        foreign_pem,
        algorithm="RS256",
    )

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


@pytest.mark.asyncio
async def test_verify_rejects_the_unsigned_alg_none_token(
    adapter: RS256SessionTokenAdapter,
    make_jwt_token: Callable[..., str],
) -> None:
    """`alg=none` must be refused by the allowlist, BEFORE any key is touched.

    Forged via the shared factory rather than ``jwt.encode``: python-jose refuses
    to EMIT an unsecured JWS (``JWSError: Algorithm none not supported``), so
    building it with the library would test the library's encoder, not our
    verifier. ``kid=None`` because this adapter has one configured key and never
    resolves by ``kid``.
    """
    unsigned = make_jwt_token(_valid_payload(jti="unsigned"), alg="none", kid=None)

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(unsigned)


@pytest.mark.asyncio
async def test_verify_rejects_hs256_signed_with_the_public_key(
    adapter: RS256SessionTokenAdapter,
    rsa_keypair: RSAKeyPair,
    forge_hs256_confusion: Callable[..., str],
) -> None:
    """The classic algorithm-confusion attack: HMAC the token with the PUBLIC key.

    The public key is not secret, so a verifier that accepted HS256 would let
    anyone mint a valid session for any ``user_id``. python-jose refuses to sign
    HS256 with an asymmetric PEM, so the JWS is hand-crafted by the shared
    ``forge_hs256_confusion`` factory — the same thing a real attacker does.
    """
    confused = forge_hs256_confusion(
        _valid_payload(jti="confused"), rsa_keypair.public_pem, kid=None
    )

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(confused)


@pytest.mark.asyncio
@pytest.mark.parametrize("missing", ["iss", "aud", "sub", "jti", "iat", "exp"])
async def test_verify_rejects_a_token_missing_a_required_claim(
    adapter: RS256SessionTokenAdapter, rsa_keypair: RSAKeyPair, missing: str
) -> None:
    """Every claim in `_REQUIRED_CLAIMS`, one at a time.

    `iss` and `aud` were MISSING from this list until mutation testing exposed it,
    and their absence was the most dangerous kind of gap: rejecting a token with a
    WRONG issuer or audience happens unconditionally inside python-jose, so those
    cases looked covered. Rejecting one that OMITS them does not — jose's
    `_validate_aud` returns early when `aud` is absent, which is the exact reason
    `require_aud` is set in the adapter. With both layers disabled a token carrying
    no audience at all was accepted, and no test noticed.

    Keep this list in step with `_REQUIRED_CLAIMS`.
    """
    payload = _valid_payload(jti="complete")
    del payload[missing]

    token = jwt.encode(payload, rsa_keypair.private_pem, algorithm="RS256")

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


@pytest.mark.asyncio
async def test_verify_rejects_a_blank_sub(
    adapter: RS256SessionTokenAdapter, rsa_keypair: RSAKeyPair
) -> None:
    """A blank sub resolves to no user, so it must die here rather than downstream."""
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": "   ",
            "jti": "blank-sub",
            "iat": now,
            "exp": now + 3600,
        },
        rsa_keypair.private_pem,
        algorithm="RS256",
    )

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


@pytest.mark.asyncio
async def test_verify_rejects_a_blank_jti(
    adapter: RS256SessionTokenAdapter, rsa_keypair: RSAKeyPair
) -> None:
    """A whitespace-only jti is present but useless. Added: mutation found the hole.

    `require_jti` only checks PRESENCE, and `test_verify_rejects_a_token_missing_a_
    required_claim` only removes the claim entirely — so blanking the guard in
    `_build_claims` left every test green. A jti that is technically there but
    empty is what would silently break per-token revocation, which is the one
    thing this token has that Google's ID token did not.
    """
    token = jwt.encode(_valid_payload(jti="   "), rsa_keypair.private_pem, algorithm="RS256")

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


@pytest.mark.asyncio
async def test_verify_rejects_garbage_that_is_not_a_jwt(
    adapter: RS256SessionTokenAdapter,
) -> None:
    """Must be a 401, never a 500 — a malformed Bearer is a client error."""
    with pytest.raises(AuthenticationError):
        await adapter.verify_token("not-a-jwt")


# --------------------------------------------------------------------------- #
# Clock skew                                                                  #
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_clock_skew_leeway_is_actually_applied(rsa_keypair: RSAKeyPair) -> None:
    """A token expired by LESS than the leeway is accepted; by MORE is rejected.

    Both halves matter. Only the first would pass if the library ignored leeway and
    the token were still valid; only the second would pass if leeway were infinite.
    """
    lenient = RS256SessionTokenAdapter(
        private_key_pem=rsa_keypair.private_pem,
        public_key_pem=rsa_keypair.public_pem,
        issuer=ISSUER,
        audience=AUDIENCE,
        ttl_seconds=TTL_SECONDS,
        leeway_seconds=120,
    )
    now = int(time.time())

    def token_expiring_at(exp: int, jti: str) -> str:
        return jwt.encode(
            {
                "iss": ISSUER,
                "aud": AUDIENCE,
                "sub": USER_ID,
                "jti": jti,
                "iat": now - 3600,
                "exp": exp,
            },
            rsa_keypair.private_pem,
            algorithm="RS256",
        )

    within = await lenient.verify_token(token_expiring_at(now - 30, "within-leeway"))
    assert within.sub == USER_ID

    with pytest.raises(AuthenticationError):
        await lenient.verify_token(token_expiring_at(now - 600, "beyond-leeway"))
