"""The middleware in SESSION mode (B2 — Strict TDD).

Spec: jwt-middleware §validacion-de-token-y-blacklist,
      §revocacion-en-tiempo-real-por-request

Once the session signer is configured, the Bearer on every request is a token the
BACKEND signed and the middleware resolves identity by `users.id`. This file covers the
wiring of that mode, which the adapter tests cannot: they prove the adapter rejects
things, not that the middleware asks the right question.

THE MOST IMPORTANT TEST HERE is
`test_google_id_token_as_bearer_is_rejected_by_the_middleware`. It is what verifies
design D6. Without it the mitigation is written down and unproven, and the failure it
guards against is severe: if the middleware accepted the IdP's ID token as well, any
`tekiio.com.ar` account holding one minted for our `client_id` — INCLUDING one whose
app user row is `inactive` — would authenticate straight against the API, skipping the
per-request status and `tokens_valid_from` checks PRD :122 requires.

`test_identity_resolution_failure_is_fail_closed` covers the other direction: the
database being unreachable must deny, never admit.
"""

from __future__ import annotations

from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from jose import jwt

from mobeats_kb.api.dependencies import get_identity_resolver
from mobeats_kb.api.error_handlers import register_exception_handlers
from mobeats_kb.api.middleware.auth import get_current_claims
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import IdentityResolutionError, ResolvedIdentity

SESSION_ISSUER = "https://api.kb.test"
SESSION_AUDIENCE = "mobeats-kb-api"
# Self-service-tekiio-provisioning (design D4-D6): SESSION_TOKEN_KID joined the
# CORE coherent group, and verify_token now resolves keys by kid — every hand-
# built token below needs one or it is rejected for "missing kid", not for
# whatever this file's test actually names.
SESSION_KID = "kid-test-middleware"
USER_ID = "3f8c1d2e-4a5b-6c7d-8e9f-0a1b2c3d4e5f"
GOOGLE_ISSUER = "https://accounts.google.com"
GOOGLE_CLIENT_ID = "965524254735-example.apps.googleusercontent.com"
FRESH_IAT = 4_000_000_000


@pytest.fixture
def keypair() -> tuple[str, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    public_pem = (
        key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("ascii")
    )
    return private_pem, public_pem


class _FakeResolver:
    """Records how it was asked, so a test can pin WHICH question the middleware asks."""

    def __init__(self, *, error: Exception | None = None) -> None:
        self._error = error
        self.by_id: list[dict[str, Any]] = []
        self.by_email: list[dict[str, Any]] = []

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        self.by_email.append({"email": email, "sub": sub, "iat": iat})
        raise AssertionError("session mode must resolve by user id, not by email")

    async def resolve_by_user_id(self, *, user_id: str, iat: int | None) -> ResolvedIdentity:
        self.by_id.append({"user_id": user_id, "iat": iat})
        if self._error is not None:
            raise self._error
        return ResolvedIdentity(
            user_id=user_id,
            org_id="org-1",
            status="active",
            project_ids=("collection-1",),
            roles={"collection-1": "analyst"},
            # The per-request path gets no email from the token — it reads it from
            # the `users` row, which this double stands in for. `.invalid` (RFC 2606)
            # so it is unmistakable if it ever surfaces in an assertion.
            email="session-user@test.invalid",
            display_name="Session User",
            org_role=None,
        )


@pytest.fixture
def session_mode(monkeypatch: pytest.MonkeyPatch, keypair: tuple[str, str]) -> None:
    """Turn the session signer ON via configuration — the real switch, not a stub.

    Configuring the signer IS how session mode is enabled (`Settings.session_auth_enabled`),
    so setting the env vars exercises the same predicate production reads. Stubbing the
    property instead would leave the wiring between configuration and behaviour untested.
    """
    private_pem, public_pem = keypair
    monkeypatch.setenv("SESSION_TOKEN_PRIVATE_KEY_PEM", private_pem)
    monkeypatch.setenv("SESSION_TOKEN_PUBLIC_KEY_PEM", public_pem)
    monkeypatch.setenv("SESSION_TOKEN_ISSUER", SESSION_ISSUER)
    monkeypatch.setenv("SESSION_TOKEN_AUDIENCE", SESSION_AUDIENCE)
    monkeypatch.setenv("SESSION_TOKEN_KID", SESSION_KID)
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "test-client-secret-never-real")
    monkeypatch.setenv("OIDC_TOKEN_ENDPOINT", "https://oauth2.provider.test/token")

    from mobeats_kb.api.dependencies import (
        get_auth_port,
        get_code_exchange_port,
        get_idp_token_verifier,
        get_session_token_issuer,
    )
    from mobeats_kb.api.settings import get_settings

    # ALL FIVE, and the list is not padding: get_auth_port caches WHICH validator was
    # selected, and the providers cache the adapters themselves. This fixture CHANGES
    # configuration, so leaving any of them warm hands back something built from the
    # previous config — the exact trap a test in test_auth_middleware.py hit.
    caches = (
        get_settings,
        get_session_token_issuer,
        get_idp_token_verifier,
        get_code_exchange_port,
        get_auth_port,
    )
    for cached in caches:
        cached.cache_clear()
    yield
    for cached in caches:
        cached.cache_clear()


def _app(resolver: _FakeResolver) -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/protected")
    async def protected(claims: Claims = Depends(get_current_claims)) -> dict[str, str]:
        return {"sub": claims.sub, "org_id": claims.org_id}

    app.dependency_overrides[get_identity_resolver] = lambda: resolver
    return TestClient(app)


def _session_token(private_pem: str, **overrides: Any) -> str:
    payload = {
        "iss": SESSION_ISSUER,
        "aud": SESSION_AUDIENCE,
        "sub": USER_ID,
        "jti": "test-jti",
        "iat": FRESH_IAT,
        "exp": FRESH_IAT + 28_800,
    }
    payload.update(overrides)
    return jwt.encode(payload, private_pem, algorithm="RS256", headers={"kid": SESSION_KID})


# --------------------------------------------------------------------------- #


def test_session_token_reaches_handler(session_mode: None, keypair: tuple[str, str]) -> None:
    private_pem, _ = keypair
    resolver = _FakeResolver()
    client = _app(resolver)

    response = client.get(
        "/protected", headers={"Authorization": f"Bearer {_session_token(private_pem)}"}
    )

    assert response.status_code == 200
    # Resolved by ID, and the org came from the DATABASE, not from the token — the
    # token carries no org at all (design D4).
    assert resolver.by_id == [{"user_id": USER_ID, "iat": FRESH_IAT}]
    assert resolver.by_email == []
    assert response.json() == {"sub": USER_ID, "org_id": "org-1"}


def test_google_id_token_as_bearer_is_rejected_by_the_middleware(
    session_mode: None, keypair: tuple[str, str]
) -> None:
    """Design D6. Signed with OUR key, so only iss/aud can reject it — and they must.

    Signing the Google-shaped token with our own private key is the strongest form of
    this test: it removes the signature as the thing doing the rejecting, so passing
    proves the issuer/audience checks are what refuse it.
    """
    private_pem, _ = keypair
    resolver = _FakeResolver()
    client = _app(resolver)

    google_shaped = jwt.encode(
        {
            "iss": GOOGLE_ISSUER,
            "aud": GOOGLE_CLIENT_ID,
            "sub": "104217819384756291043",
            "email": "person@tekiio.com.ar",
            "hd": "tekiio.com.ar",
            "iat": FRESH_IAT,
            "exp": FRESH_IAT + 3600,
        },
        private_pem,
        algorithm="RS256",
        # A real kid, so a pass proves iss/aud rejects it, not the kid check.
        headers={"kid": SESSION_KID},
    )

    response = client.get("/protected", headers={"Authorization": f"Bearer {google_shaped}"})

    assert response.status_code == 401
    # And it died BEFORE identity resolution: no lookup happened at all.
    assert resolver.by_id == []
    assert resolver.by_email == []


def test_unknown_sub_is_rejected(session_mode: None, keypair: tuple[str, str]) -> None:
    """A deleted user leaves perfectly valid signed tokens in circulation."""
    private_pem, _ = keypair
    resolver = _FakeResolver(
        error=IdentityResolutionError(
            "no user for this id", code=IdentityResolutionError.CODE_UNKNOWN_USER
        )
    )
    client = _app(resolver)

    response = client.get(
        "/protected", headers={"Authorization": f"Bearer {_session_token(private_pem)}"}
    )

    assert response.status_code == 401
    assert response.json()["code"] == "access_check_failed"


def test_inactive_user_is_rejected_on_the_next_request(
    session_mode: None, keypair: tuple[str, str]
) -> None:
    """PRD :122 — revocation lands on the next request, with no logout and no expiry.

    The token here is valid and unexpired. What denies it is the per-request database
    check, which is the only reason an 8 h session satisfies that requirement.
    """
    private_pem, _ = keypair
    resolver = _FakeResolver(
        error=IdentityResolutionError(
            "user is inactive", code=IdentityResolutionError.CODE_INACTIVE_ACCOUNT
        )
    )
    client = _app(resolver)

    response = client.get(
        "/protected", headers={"Authorization": f"Bearer {_session_token(private_pem)}"}
    )

    assert response.status_code == 401
    assert response.json()["code"] == "inactive_account"


def test_token_issued_before_tokens_valid_from_is_rejected(
    session_mode: None, keypair: tuple[str, str]
) -> None:
    private_pem, _ = keypair
    resolver = _FakeResolver(error=IdentityResolutionError("token issued before tokens_valid_from"))
    client = _app(resolver)

    response = client.get(
        "/protected", headers={"Authorization": f"Bearer {_session_token(private_pem)}"}
    )

    assert response.status_code == 401


def test_the_middleware_passes_the_token_iat_to_the_resolver(
    session_mode: None, keypair: tuple[str, str]
) -> None:
    """Without the `iat`, `tokens_valid_from` has nothing to compare against.

    Pinned separately because dropping it is a silent downgrade: every request would
    still succeed, and per-person revocation would simply stop working.
    """
    private_pem, _ = keypair
    resolver = _FakeResolver()
    client = _app(resolver)

    client.get(
        "/protected",
        headers={"Authorization": f"Bearer {_session_token(private_pem, iat=FRESH_IAT + 5)}"},
    )

    assert resolver.by_id[0]["iat"] == FRESH_IAT + 5


def test_identity_resolution_failure_is_fail_closed(
    session_mode: None, keypair: tuple[str, str]
) -> None:
    """The database being unreachable must DENY, never admit.

    A generic exception, not `IdentityResolutionError`: the point is that an unexpected
    failure in resolution cannot become a 200.
    """
    private_pem, _ = keypair
    resolver = _FakeResolver(error=RuntimeError("connection refused"))
    client = _app(resolver)

    with pytest.raises(RuntimeError):
        # TestClient re-raises unhandled server exceptions. What matters is that the
        # request did NOT succeed: no branch turns a resolution failure into access.
        client.get("/protected", headers={"Authorization": f"Bearer {_session_token(private_pem)}"})
