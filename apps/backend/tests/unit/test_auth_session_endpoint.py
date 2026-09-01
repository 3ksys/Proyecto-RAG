"""Unit tests for POST /auth/session (B2 — Strict TDD, RED first).

The login endpoint after the IdP flip. It does four things in a fixed order, and the
ORDER is a security property, not a style choice:

  1. exchange the authorization code for an ID token (server-side, with the secret);
  2. VALIDATE that ID token (signature, audience, Workspace domain, expiry);
  3. resolve the person against Postgres;
  4. mint the app's own session token.

Two of the tests here exist because a plausible implementation gets them wrong:

- `test_identity_is_not_resolved_when_the_id_token_is_invalid` pins step 2 before
  step 3. Resolving first would look up a person by an email claim from a token whose
  signature was never checked — an attacker-chosen email.
- `test_no_session_token_is_issued_when_identity_is_denied` pins that a denied person
  gets NO credential. An implementation that minted first and checked afterwards would
  hand a working 8 h token to a disabled account.

Error shape follows design D11: the pre-identity failures (exchange, ID token) return a
generic 401 with NO cause, because the caller has proven nothing. An identity denial
returns the cause as a Problem Detail extension member, because reaching it requires a
valid ID token for a real Workspace account.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from mobeats_kb.api.error_handlers import register_exception_handlers
from mobeats_kb.api.routers import auth as auth_router
from mobeats_kb.infrastructure.adapters.auth.code_exchange_adapter import CodeExchangeError
from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthenticationError
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import IdentityResolutionError, ResolvedIdentity
from mobeats_kb.ports.session_token_port import IssuedSession

USER_ID = "3f8c1d2e-4a5b-6c7d-8e9f-0a1b2c3d4e5f"
ID_TOKEN = "idp.id.token"
SESSION_TOKEN = "our.session.token"
EXPIRES_AT = 4_000_028_800
EMAIL = "person@tekiio.com.ar"
IDP_SUBJECT = "104217819384756291043"

BODY = {
    "code": "4/0ATestAuthorizationCode",
    "code_verifier": "test-code-verifier-43-chars-minimum-padding-xx",
    "redirect_uri": "https://rag-kb-dev.tekiio.mobeats.io/auth/callback",
}


class _FakeExchange:
    def __init__(self, *, id_token: str = ID_TOKEN, error: Exception | None = None) -> None:
        self._id_token = id_token
        self._error = error
        self.calls: list[dict[str, str]] = []

    async def exchange(self, *, code: str, code_verifier: str, redirect_uri: str) -> str:
        self.calls.append(
            {"code": code, "code_verifier": code_verifier, "redirect_uri": redirect_uri}
        )
        if self._error is not None:
            raise self._error
        return self._id_token


class _FakeIdpVerifier:
    def __init__(self, *, error: Exception | None = None) -> None:
        self._error = error
        self.tokens: list[str] = []

    async def verify_token(self, token: str) -> Claims:
        self.tokens.append(token)
        if self._error is not None:
            raise self._error
        return Claims(
            sub=IDP_SUBJECT,
            org_id="",
            project_ids=(),
            roles={},
            jti="",
            exp=4_000_003_600,
            raw={"email": EMAIL, "iat": 4_000_000_000, "hd": "tekiio.com.ar"},
        )


class _FakeResolver:
    def __init__(self, *, error: Exception | None = None) -> None:
        self._error = error
        self.calls: list[dict[str, Any]] = []

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        self.calls.append({"email": email, "sub": sub, "iat": iat})
        if self._error is not None:
            raise self._error
        return ResolvedIdentity(
            user_id=USER_ID,
            org_id="org-1",
            status="active",
            project_ids=("collection-1",),
            roles={"collection-1": "analyst"},
            # Echoed, not invented: the login path resolves BY email, so the
            # resolved identity's email is the one it was asked about.
            email=email,
            display_name="Auth Session Test",
            org_role=None,
        )

    async def resolve_by_user_id(self, *, user_id: str, iat: int | None) -> ResolvedIdentity:
        raise AssertionError("the login path must resolve by email, not by id")


class _FakeIssuer:
    def __init__(self) -> None:
        self.issued_for: list[str] = []

    def issue(self, *, user_id: str) -> IssuedSession:
        self.issued_for.append(user_id)
        return IssuedSession(token=SESSION_TOKEN, expires_at=EXPIRES_AT)


def _client(
    *,
    exchange: _FakeExchange | None = None,
    verifier: _FakeIdpVerifier | None = None,
    resolver: _FakeResolver | None = None,
    issuer: _FakeIssuer | None = None,
) -> tuple[TestClient, dict[str, Any]]:
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(auth_router.router)

    fakes = {
        "exchange": exchange or _FakeExchange(),
        "verifier": verifier or _FakeIdpVerifier(),
        "resolver": resolver or _FakeResolver(),
        "issuer": issuer or _FakeIssuer(),
    }
    app.dependency_overrides[auth_router.get_code_exchange_port] = lambda: fakes["exchange"]
    app.dependency_overrides[auth_router.get_idp_token_verifier] = lambda: fakes["verifier"]
    app.dependency_overrides[auth_router.get_identity_resolver] = lambda: fakes["resolver"]
    app.dependency_overrides[auth_router.get_session_token_issuer] = lambda: fakes["issuer"]
    return TestClient(app), fakes


# --------------------------------------------------------------------------- #
# Happy path                                                                  #
# --------------------------------------------------------------------------- #


def test_returns_the_session_token_and_its_expiry() -> None:
    client, _ = _client()

    response = client.post("/auth/session", json=BODY)

    assert response.status_code == 200
    assert response.json() == {"session_token": SESSION_TOKEN, "expires_at": EXPIRES_AT}


def test_the_session_is_issued_for_the_RESOLVED_user_id_not_the_idp_subject() -> None:
    """`sub` in our token is `users.id`, never the IdP's subject (design D4).

    Issuing for the IdP subject would produce a token whose `sub` resolves to nobody
    on the per-request path, so every subsequent request would 401 — with a token that
    looks perfectly valid.
    """
    client, fakes = _client()

    client.post("/auth/session", json=BODY)

    assert fakes["issuer"].issued_for == [USER_ID]
    assert IDP_SUBJECT not in fakes["issuer"].issued_for


def test_the_exchange_receives_the_code_and_verifier_from_the_body() -> None:
    client, fakes = _client()

    client.post("/auth/session", json=BODY)

    assert fakes["exchange"].calls == [BODY]


def test_the_id_token_from_the_exchange_is_the_one_validated() -> None:
    """No re-fetch, no substitution: the token validated is the token received."""
    client, fakes = _client()

    client.post("/auth/session", json=BODY)

    assert fakes["verifier"].tokens == [ID_TOKEN]


def test_the_idp_id_token_is_not_returned_to_the_client() -> None:
    """The browser never sees the IdP's token again — that is the point of D1."""
    client, _ = _client()

    body = client.post("/auth/session", json=BODY).text

    assert ID_TOKEN not in body


def test_identity_is_resolved_from_the_VERIFIED_claims() -> None:
    """Email and subject come from the validated token, not from the request body."""
    client, fakes = _client()

    client.post("/auth/session", json=BODY)

    assert fakes["resolver"].calls == [{"email": EMAIL, "sub": IDP_SUBJECT, "iat": 4_000_000_000}]


# --------------------------------------------------------------------------- #
# Order — both of these are security properties                               #
# --------------------------------------------------------------------------- #


def test_identity_is_not_resolved_when_the_id_token_is_invalid() -> None:
    """Validation MUST precede resolution.

    Resolving first would look up a person by an `email` claim read out of a token
    whose signature was never checked — an email the caller chose.
    """
    resolver = _FakeResolver()
    client, fakes = _client(
        verifier=_FakeIdpVerifier(error=AuthenticationError("bad signature")),
        resolver=resolver,
    )

    response = client.post("/auth/session", json=BODY)

    assert response.status_code == 401
    assert resolver.calls == []
    assert fakes["issuer"].issued_for == []


def test_no_session_token_is_issued_when_identity_is_denied() -> None:
    """A denied person gets NO credential.

    An implementation that minted first and checked afterwards would hand a working
    8 h session to a disabled account.
    """
    client, fakes = _client(
        resolver=_FakeResolver(
            error=IdentityResolutionError(
                "user is inactive", code=IdentityResolutionError.CODE_INACTIVE_ACCOUNT
            )
        )
    )

    response = client.post("/auth/session", json=BODY)

    assert response.status_code == 401
    assert fakes["issuer"].issued_for == []
    assert SESSION_TOKEN not in response.text


# --------------------------------------------------------------------------- #
# Error shape (design D11)                                                    #
# --------------------------------------------------------------------------- #


def test_an_exchange_failure_is_a_generic_401_with_no_cause() -> None:
    """Pre-identity: the caller proved nothing, so no cause is disclosed.

    And specifically NOT the provider's message, which describes our configuration.
    """
    client, _ = _client(
        exchange=_FakeExchange(
            error=CodeExchangeError("code exchange rejected: client_secret is missing")
        )
    )

    response = client.post("/auth/session", json=BODY)

    assert response.status_code == 401
    assert response.json().get("code") is None
    assert "client_secret" not in response.text


def test_an_invalid_id_token_is_a_generic_401_with_no_cause() -> None:
    client, _ = _client(verifier=_FakeIdpVerifier(error=AuthenticationError("wrong hd")))

    response = client.post("/auth/session", json=BODY)

    assert response.status_code == 401
    assert response.json().get("code") is None
    assert "hd" not in response.json().get("detail", "")


@pytest.mark.parametrize(
    ("raised", "expected_code"),
    [
        (IdentityResolutionError.CODE_INACTIVE_ACCOUNT, "inactive_account"),
        (IdentityResolutionError.CODE_UNKNOWN_USER, "access_check_failed"),
        (IdentityResolutionError.CODE_INVALID_TOKEN, "invalid_token"),
    ],
)
def test_an_identity_denial_returns_its_cause_as_a_problem_extension(
    raised: str, expected_code: str
) -> None:
    """Design D11: reachable only after a valid ID token, so the cause is disclosable.

    The three codes map onto messages the login page already has, which is why this
    change needs no new copy.
    """
    client, _ = _client(resolver=_FakeResolver(error=IdentityResolutionError("nope", code=raised)))

    response = client.post("/auth/session", json=BODY)

    assert response.status_code == 401
    assert response.json()["code"] == expected_code


def test_a_body_missing_a_field_is_a_422_not_a_500() -> None:
    client, fakes = _client()

    response = client.post("/auth/session", json={"code": "only-the-code"})

    assert response.status_code == 422
    assert fakes["exchange"].calls == []
