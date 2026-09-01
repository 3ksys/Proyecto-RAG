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

# The CURRENT signing kid, used by every test that does not care about rotation.
# A raw ``jwt.encode`` call with no ``headers`` produces NO ``kid`` at all, and
# after the kid rewrite an absent kid is a hard rejection (design D6) — so every
# hand-built token below must carry this header or it would be rejected for the
# WRONG reason (missing kid) instead of the one each test isolates.
KID = "kid-current"

# The PREVIOUS signing kid — a distinct RSA pair, generated once at import (same
# reasoning as ``rsa_keypair`` in conftest: keygen is ~100 ms and only the overlap
# tests need a second key).
PREVIOUS_KID = "kid-previous"


def _generate_previous_keypair() -> tuple[str, str]:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa as rsa_mod

    key = rsa_mod.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    public = (
        key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("ascii")
    )
    return private, public


PREVIOUS_PRIVATE_PEM, PREVIOUS_PUBLIC_PEM = _generate_previous_keypair()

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
        signing_kid=KID,
        verification_keys={KID: rsa_keypair.public_pem},
        issuer=ISSUER,
        audience=AUDIENCE,
        ttl_seconds=TTL_SECONDS,
        leeway_seconds=30,
    )


@pytest.fixture
def adapter_with_previous_key(rsa_keypair: RSAKeyPair) -> RS256SessionTokenAdapter:
    """An adapter configured for the ROTATION OVERLAP window (design D7).

    Trusts BOTH the current key (``KID``, ``rsa_keypair``) and a previous one
    (``PREVIOUS_KID``, a distinct pair) — the shape ``verify_token`` must accept a
    token signed with either while ``issue()`` only ever signs with the current one.
    """
    return RS256SessionTokenAdapter(
        private_key_pem=rsa_keypair.private_pem,
        signing_kid=KID,
        verification_keys={KID: rsa_keypair.public_pem, PREVIOUS_KID: PREVIOUS_PUBLIC_PEM},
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

    THE `kid` HEADER IS LOAD-BEARING, and it is here because this test was VACUOUS
    without it (found by `sdd-verify`, self-service-tekiio-provisioning, 2026-09-01).
    Once an absent `kid` became a hard rejection, a token built without one was
    rejected at `session_token_adapter.py:156` — before iss/aud were ever read. The
    test kept passing while the sentence above ("a pass proves the issuer/audience
    checks are what reject it") had become false. The docstring was the thing lying,
    not the code, which is this repo's most-repeated defect shape.

    AND THE `match=` IS WHY IT CANNOT SILENTLY RECUR. Asserting only that *something*
    raised is what let a new short-circuit take over the rejection unnoticed. Pinning
    the MESSAGE means any future guard added ahead of the claim check fails this test
    loudly instead of inheriting its green.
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
        headers={"kid": KID},
    )

    with pytest.raises(AuthenticationError, match="session token validation failed"):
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
        headers={"kid": KID},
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
        headers={"kid": KID},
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
        headers={"kid": KID},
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
        headers={"kid": KID},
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
    verifier. ``kid=None`` is safe here even though the adapter now resolves keys
    by ``kid`` (design D6): the algorithm allowlist is checked BEFORE the kid
    lookup, so an ``alg=none`` token is rejected before ``kid`` is ever read.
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

    token = jwt.encode(payload, rsa_keypair.private_pem, algorithm="RS256", headers={"kid": KID})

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
        headers={"kid": KID},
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
    token = jwt.encode(
        _valid_payload(jti="   "),
        rsa_keypair.private_pem,
        algorithm="RS256",
        headers={"kid": KID},
    )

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
        signing_kid=KID,
        verification_keys={KID: rsa_keypair.public_pem},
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
            headers={"kid": KID},
        )

    within = await lenient.verify_token(token_expiring_at(now - 30, "within-leeway"))
    assert within.sub == USER_ID

    with pytest.raises(AuthenticationError):
        await lenient.verify_token(token_expiring_at(now - 600, "beyond-leeway"))


# --------------------------------------------------------------------------- #
# Kid-keyed verification (design D4-D6, rotation overlap)                     #
#                                                                              #
# The trusted set is {kid: pem}. `issue()` always signs with the CURRENT kid; #
# `verify_token` resolves the key by the token's OWN `kid` header, never a    #
# fallback to "the only key configured". An absent, unknown, or non-string    #
# kid is a hard rejection, same generic 401 the rest of the verifier uses.    #
# --------------------------------------------------------------------------- #


def test_issued_token_header_carries_the_current_kid(
    adapter_with_previous_key: RS256SessionTokenAdapter,
) -> None:
    """Design D5/D6: `issue()` stamps the CURRENT kid, never the previous one."""
    issued = adapter_with_previous_key.issue(user_id=USER_ID)

    header = jwt.get_unverified_header(issued.token)
    assert header["kid"] == KID


@pytest.mark.asyncio
async def test_verify_accepts_a_token_signed_with_the_previous_key_during_overlap(
    adapter_with_previous_key: RS256SessionTokenAdapter,
) -> None:
    """This is what lets rotation happen without invalidating live sessions."""
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": USER_ID,
            "jti": "signed-with-previous",
            "iat": now,
            "exp": now + 3600,
        },
        PREVIOUS_PRIVATE_PEM,
        algorithm="RS256",
        headers={"kid": PREVIOUS_KID},
    )

    claims = await adapter_with_previous_key.verify_token(token)

    assert claims.sub == USER_ID


@pytest.mark.asyncio
async def test_verify_still_accepts_a_token_signed_with_the_current_key(
    adapter_with_previous_key: RS256SessionTokenAdapter,
) -> None:
    """The other half of the overlap window: the current key keeps working too."""
    issued = adapter_with_previous_key.issue(user_id=USER_ID)

    claims = await adapter_with_previous_key.verify_token(issued.token)

    assert claims.sub == USER_ID


@pytest.mark.asyncio
async def test_verify_rejects_an_unknown_kid(
    adapter: RS256SessionTokenAdapter, rsa_keypair: RSAKeyPair
) -> None:
    """A kid outside the trusted set is rejected — NEVER tried against another key.

    Trying the other configured key(s) anyway would make `kid` decorative and the
    accepted-key set a property of configuration rather than of the token — the
    "documented control that does nothing" class this repo already shipped once.

    SIGNED WITH THE CURRENT KEY, and that is the whole test (RELY-005). This used
    to sign with `PREVIOUS_PRIVATE_PEM` against a single-key adapter, so the
    signature failed no matter what the `kid` guard did: the rejection was
    guaranteed by the wrong key, and the test could not tell a working guard from
    a deleted one. Signing with the key the adapter DOES trust and stamping a kid
    it does not means the only possible reason to reject is the kid — remove the
    guard and this token verifies.
    """
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": USER_ID,
            "jti": "unknown-kid",
            "iat": now,
            "exp": now + 3600,
        },
        rsa_keypair.private_pem,
        algorithm="RS256",
        headers={"kid": "not-in-the-trusted-set"},
    )

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


@pytest.mark.asyncio
async def test_verify_rejects_an_unknown_kid_even_when_another_trusted_key_would_verify(
    adapter_with_previous_key: RS256SessionTokenAdapter,
) -> None:
    """The multi-key half of the same property: the kid DECIDES, config does not.

    Two keys are trusted here and the token is signed with one of them — the
    PREVIOUS key, whose real kid the adapter would accept — but stamped with a kid
    that is in neither entry. An implementation that iterated the trusted map
    instead of looking the kid up would verify this token successfully. So this is
    the case that separates "the kid selects the key" from "the kid is checked
    after a key was found that works".
    """
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": USER_ID,
            "jti": "unknown-kid-with-valid-signature",
            "iat": now,
            "exp": now + 3600,
        },
        PREVIOUS_PRIVATE_PEM,
        algorithm="RS256",
        headers={"kid": "not-in-the-trusted-set"},
    )

    with pytest.raises(AuthenticationError):
        await adapter_with_previous_key.verify_token(token)


@pytest.mark.asyncio
async def test_verify_rejects_a_token_with_no_kid_header(
    adapter: RS256SessionTokenAdapter, rsa_keypair: RSAKeyPair
) -> None:
    """Absent is treated as unknown, never as "try the only configured key"."""
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": USER_ID,
            "jti": "no-kid-header",
            "iat": now,
            "exp": now + 3600,
        },
        rsa_keypair.private_pem,
        algorithm="RS256",
        # no `headers=` at all — jose emits {"alg": "RS256", "typ": "JWT"}.
    )

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


def test_init_raises_when_signing_kid_is_not_in_verification_keys(
    rsa_keypair: RSAKeyPair,
) -> None:
    """Composition-root guard (design D4): a signer must verify its own tokens.

    Kills "signs with a key it cannot verify" at CONSTRUCTION, not at the first
    request — a misconfiguration this shape cannot survive to production.
    """
    with pytest.raises(ValueError, match="signing_kid"):
        RS256SessionTokenAdapter(
            private_key_pem=rsa_keypair.private_pem,
            signing_kid="not-a-verification-key",
            verification_keys={KID: rsa_keypair.public_pem},
            issuer=ISSUER,
            audience=AUDIENCE,
            ttl_seconds=TTL_SECONDS,
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_kid",
    [123, {"nested": "object"}, ["a", "list"]],
    ids=["int", "dict", "list"],
)
async def test_verify_rejects_a_non_string_kid(
    adapter: RS256SessionTokenAdapter,
    rsa_keypair: RSAKeyPair,
    bad_kid: object,
) -> None:
    """Design D6: a non-string kid MUST NOT reach the `{kid: pem}` map as a key.

    `header.get("kid")` is attacker-controlled JSON. A `dict` or `list` value is
    unhashable, so using it directly as a mapping key would raise `TypeError` —
    a 500 on an auth path that `identity_adapter.py:316-327` documents as costing
    the browser an opaque "CORS error" (the catch-all runs above the CORS
    middleware). The type check MUST short-circuit before any lookup is attempted.
    """
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": USER_ID,
            "jti": "non-string-kid",
            "iat": now,
            "exp": now + 3600,
        },
        rsa_keypair.private_pem,
        algorithm="RS256",
        headers={"kid": bad_kid},
    )

    with pytest.raises(AuthenticationError):
        await adapter.verify_token(token)


def test_single_key_adapter_ignores_a_kid_header_and_verifies_normally(
    rsa_keypair: RSAKeyPair,
) -> None:
    """Pins design's declared ROLLBACK guarantee (D7 rollback, piece 3).

    Reverting to a single fixed public key (this adapter's pre-rotation shape,
    ``jose.jwt.decode(token, pem_string, ...)``) must stay safe even if a token
    still carries a `kid` header: python-jose consults `kid` only when `key` is a
    JWK-SET, never for a bare PEM string, so the header is inert in that
    configuration. EXPECTED per design, not previously VERIFIED — this
    characterization test of the underlying library is the verification. It
    passes today, unmodified by this change: it pins third-party behaviour, not
    new production code.
    """
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": USER_ID,
            "jti": "rollback-pin",
            "iat": now,
            "exp": now + 3600,
        },
        rsa_keypair.private_pem,
        algorithm="RS256",
        headers={"kid": "some-kid-a-single-key-verifier-never-consults"},
    )

    payload = jwt.decode(
        token,
        rsa_keypair.public_pem,
        algorithms=["RS256"],
        audience=AUDIENCE,
        issuer=ISSUER,
    )

    assert payload["sub"] == USER_ID
