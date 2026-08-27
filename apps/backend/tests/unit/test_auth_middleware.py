"""Unit tests for the JWT auth middleware + exception handlers + composition root.

Fase 5 (B2.4) — Strict TDD, RED first. Covers:

- 5.1 Bearer extraction: missing header / non-Bearer scheme / empty token → 401
  WITHOUT calling ``AuthPort`` (the 401 is decided in the middleware itself).
- 5.2 Validation + injection + error mapping: a valid token reaches the handler
  with ``Claims`` in ``request.state``; ``AuthenticationError`` (invalid / revoked)
  → 401 and the handler is NOT invoked; ``/health``
  bypasses auth; the 401 carries ``WWW-Authenticate: Bearer`` and a leak-free
  body; ``ForbiddenError`` → 403 ``{"detail": "Forbidden"}`` without leaking the
  role/action.
- 5.3c Composition root: ``get_auth_port()`` wires an ``OIDCAuthAdapter`` with the
  canonical ``audience`` from config (NOT hardcoded in the module), and the JWKS
  cache is a SINGLETON (one adapter reused across requests, so the JWKS is not
  re-fetched per request).

The middleware is exercised with FastAPI's ``TestClient`` + a mock ``AuthPort``
(no real Keycloak / Valkey). The mock is injected by overriding ``get_auth_port``.

Traces to spec ``jwt-middleware`` (all scenarios) + spec ``rbac-authorization``
§forbidden-error-bien-definido; design §3.1/§3.2.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.api.error_handlers import register_exception_handlers
from mobeats_kb.api.middleware.auth import get_current_claims
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthenticationError
from mobeats_kb.ports.auth_port import AuthPort, Claims
from tests.conftest import make_identity_override

if TYPE_CHECKING:
    from collections.abc import Iterator


# --------------------------------------------------------------------------- #
# Test fixtures: a FastAPI app with a protected endpoint + a mock AuthPort     #
# --------------------------------------------------------------------------- #


def _make_claims(
    *,
    sub: str = "user-1",
    org_id: str = "org-1",
    project_ids: tuple[str, ...] = ("proj-A",),
    roles: dict[str, str] | None = None,
    jti: str = "jti-1",
    exp: int = 9999999999,
) -> Claims:
    return Claims(
        sub=sub,
        org_id=org_id,
        project_ids=project_ids,
        roles=roles if roles is not None else {"proj-A": "analyst"},
        jti=jti,
        exp=exp,
    )


@pytest.fixture
def mock_auth() -> AsyncMock:
    """A mock ``AuthPort`` whose ``verify_token`` behaviour each test controls."""
    auth = AsyncMock(spec=AuthPort)
    return auth


@pytest.fixture
def app(mock_auth: AsyncMock) -> Iterator[FastAPI]:
    """A test app: a protected endpoint, a public /health, and the real handlers.

    The protected endpoint depends on ``get_current_claims`` (the middleware under
    test) and returns the injected claims so the test can assert they reached the
    handler via ``request.state``.
    """
    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/protected")
    async def protected(
        request: Request, claims: Claims = Depends(get_current_claims)
    ) -> dict[str, Any]:
        # Read from request.state to prove the middleware injected the claims
        # (not just returned them from the dependency).
        state_claims: Claims = request.state.claims
        return {
            "org_id": state_claims.org_id,
            "roles": state_claims.roles,
            "sub": state_claims.sub,
        }

    @test_app.get("/forbidden")
    async def forbidden(claims: Claims = Depends(get_current_claims)) -> dict[str, str]:
        # Simulate a downstream RBAC failure (role 'viewer' attempting 'delete').
        raise ForbiddenError("role viewer cannot delete in project proj-A")

    @test_app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    # Inject the mock AuthPort in place of the real composition-root adapter.
    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    yield test_app
    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    # raise_server_exceptions=False so an unmapped 500 surfaces as a response, not
    # a raised exception — lets us assert mapping instead of crashing the test.
    return TestClient(app, raise_server_exceptions=False)


_VALID_BEARER = {"Authorization": "Bearer eyJhbGciOiJSUzI1NiJ9.payload.sig"}


# --------------------------------------------------------------------------- #
# 5.1 — Bearer extraction (401 decided in the middleware, AuthPort NOT called)  #
# --------------------------------------------------------------------------- #


def test_bearer_token_extracted_and_passed_to_auth_port(
    client: TestClient, mock_auth: AsyncMock
) -> None:
    mock_auth.verify_token.return_value = _make_claims()
    client.get("/protected", headers={"Authorization": "Bearer the-token-123"})
    mock_auth.verify_token.assert_awaited_once_with("the-token-123")


def test_missing_authorization_header_returns_401(client: TestClient, mock_auth: AsyncMock) -> None:
    response = client.get("/protected")
    assert response.status_code == 401
    mock_auth.verify_token.assert_not_called()


def test_non_bearer_scheme_returns_401(client: TestClient, mock_auth: AsyncMock) -> None:
    response = client.get("/protected", headers={"Authorization": "Basic dXNlcjpwYXNz"})
    assert response.status_code == 401
    mock_auth.verify_token.assert_not_called()


def test_empty_bearer_token_returns_401(client: TestClient, mock_auth: AsyncMock) -> None:
    response = client.get("/protected", headers={"Authorization": "Bearer "})
    assert response.status_code == 401
    mock_auth.verify_token.assert_not_called()


# --------------------------------------------------------------------------- #
# 5.2 — Validation, injection, error mapping                                   #
# --------------------------------------------------------------------------- #


def test_valid_token_reaches_handler(client: TestClient, mock_auth: AsyncMock) -> None:
    mock_auth.verify_token.return_value = _make_claims(org_id="org-42")
    response = client.get("/protected", headers=_VALID_BEARER)
    assert response.status_code == 200
    assert response.json()["org_id"] == "org-42"


def test_invalid_token_returns_401(client: TestClient, mock_auth: AsyncMock) -> None:
    mock_auth.verify_token.side_effect = AuthenticationError("bad signature")
    response = client.get("/protected", headers=_VALID_BEARER)
    assert response.status_code == 401


def test_revoked_token_returns_401(client: TestClient, mock_auth: AsyncMock) -> None:
    mock_auth.verify_token.side_effect = AuthenticationError("Token revoked")
    response = client.get("/protected", headers=_VALID_BEARER)
    assert response.status_code == 401


def test_claims_injected_into_request_state(client: TestClient, mock_auth: AsyncMock) -> None:
    mock_auth.verify_token.return_value = _make_claims(org_id="org-1", roles={"proj-A": "analyst"})
    response = client.get("/protected", headers=_VALID_BEARER)
    assert response.status_code == 200
    body = response.json()
    assert body["org_id"] == "org-1"
    assert body["roles"] == {"proj-A": "analyst"}


def test_public_endpoint_bypasses_middleware(client: TestClient, mock_auth: AsyncMock) -> None:
    response = client.get("/health")  # no Authorization header
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    mock_auth.verify_token.assert_not_called()


def test_401_response_format(client: TestClient, mock_auth: AsyncMock) -> None:
    mock_auth.verify_token.side_effect = AuthenticationError(
        "token validation failed: signature mismatch in module jose.backends"
    )
    response = client.get("/protected", headers=_VALID_BEARER)
    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"
    # B3.1: response is now RFC 7807 application/problem+json (not plain {"detail"})
    assert "application/problem+json" in response.headers.get("content-type", "")
    body = response.json()
    assert "detail" in body
    assert "type" in body  # RFC 7807 required field
    assert "status" in body  # RFC 7807 required field
    assert "instance" in body  # RFC 7807 required field
    # CLOSED-FORM (Finding 1): exactly 5 RFC 7807 fields — no extras that could carry
    # oracle data (e.g. a future ``reason`` field that leaked the signature error).
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"401 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(body.keys())!r}"
    )
    # MUST NOT leak the internal reason / stack trace / library internals.
    # The test token uses the literal "jose.backends" and "signature mismatch" — these
    # are the REAL scenario values, so if either leaked it would be caught here too.
    body_str = str(body).lower()
    assert "jose" not in body_str
    assert "signature mismatch" not in body_str


def test_missing_header_401_has_www_authenticate(client: TestClient) -> None:
    response = client.get("/protected")
    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"


def test_forbidden_error_returns_403(client: TestClient, mock_auth: AsyncMock) -> None:
    mock_auth.verify_token.return_value = _make_claims()
    response = client.get("/forbidden", headers=_VALID_BEARER)
    assert response.status_code == 403
    # B3.1: response is now RFC 7807 application/problem+json (conscious contract change)
    assert "application/problem+json" in response.headers.get("content-type", "")
    body = response.json()
    assert body.get("detail") == "Forbidden"  # generic detail preserved from B2
    assert body.get("status") == 403
    assert "type" in body
    assert "instance" in body
    # CLOSED-FORM (Finding 1): exactly 5 RFC 7807 fields — no extras that could carry
    # RBAC oracle data (e.g. a ``role`` field from the ForbiddenError message).
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"403 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(body.keys())!r}"
    )


def test_403_body_does_not_leak_role_info(client: TestClient, mock_auth: AsyncMock) -> None:
    mock_auth.verify_token.return_value = _make_claims()
    response = client.get("/forbidden", headers=_VALID_BEARER)
    assert response.status_code == 403
    # B3.1: RFC 7807 format — detail is still generic ("Forbidden"), no role/action leak
    # The ForbiddenError message is "role viewer cannot delete in project proj-A" —
    # these are the REAL scenario values for this test app's /forbidden endpoint.
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
    body = response.json()
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"403 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(body.keys())!r}"
    )
    body_str = str(body).lower()
    assert "viewer" not in body_str
    assert "delete" not in body_str
    assert "proj-a" not in body_str


# --------------------------------------------------------------------------- #
# 5.3c — Composition root (get_auth_port) + JWKS-cache singleton               #
# --------------------------------------------------------------------------- #


def test_get_auth_port_returns_oidc_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    """``get_auth_port()`` wires an ``OIDCAuthAdapter`` with the canonical
    ``audience`` taken from config (not hardcoded).

    identity-authz-and-areas §5: no more blacklist wiring to assert here —
    ``ValkeyBlacklistAdapter`` was retired (revocation moved to Postgres).
    """
    import mobeats_kb.api.dependencies as deps
    from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter

    # The provider is what holds the memoization now — `get_auth_port` is a selector and
    # carries no cache of its own (google-idp-and-backend-session).
    # BOTH caches: the provider holds the adapter, get_auth_port holds the selection.
    deps.get_idp_token_verifier.cache_clear()
    deps.get_auth_port.cache_clear()
    adapter = deps.get_auth_port()

    # And with the session signer UNCONFIGURED — the default, and the state before the
    # config flip — the selector must hand back the IdP validator. That is what lets the
    # backend ship and run before the five values move to Google.
    assert isinstance(adapter, OIDCAuthAdapter)
    assert adapter._audience == "mobeats-backend"  # canonical, from config
    deps.get_idp_token_verifier.cache_clear()
    deps.get_auth_port.cache_clear()


def test_auth_port_is_a_singleton() -> None:
    """The JWKS cache must be a SINGLETON: two calls return the SAME adapter so the
    in-memory JWKS cache is not rebuilt (and thus not re-fetched) per request."""
    import mobeats_kb.api.dependencies as deps

    # The memoization moved INWARDS: `get_auth_port` is now a selector between two
    # memoized providers, so it is the provider that must be cleared. The property under
    # test is unchanged — two calls must hand back the same adapter, or the JWKS cache is
    # rebuilt (and re-fetched) per request.
    deps.get_idp_token_verifier.cache_clear()
    deps.get_auth_port.cache_clear()
    first = deps.get_auth_port()
    second = deps.get_auth_port()
    assert first is second  # same instance → same JWKS cache, fetched once
    deps.get_idp_token_verifier.cache_clear()
    deps.get_auth_port.cache_clear()


def test_audience_comes_from_config_not_hardcoded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Overriding the config audience must change the adapter's audience — proving
    it is read from config, not a literal in the module."""
    import mobeats_kb.api.dependencies as deps

    monkeypatch.setenv("OIDC_AUDIENCE", "some-other-client")
    deps.get_settings.cache_clear()
    # Clear the PROVIDER, not `get_auth_port`. This test is what found the trap: clearing
    # only the outer function returned an adapter built from the previous configuration,
    # because the provider underneath was still memoized.
    deps.get_idp_token_verifier.cache_clear()
    deps.get_auth_port.cache_clear()
    adapter = deps.get_auth_port()
    assert adapter._audience == "some-other-client"
    deps.get_settings.cache_clear()
    deps.get_idp_token_verifier.cache_clear()
    deps.get_auth_port.cache_clear()
