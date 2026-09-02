"""Integration test: the FULL HTTP auth path through the REAL OIDCAuthAdapter.

Fase 5 (B2.4) — closes the seam the unit suite leaves open. ``test_auth_middleware.py``
injects an ``AsyncMock(spec=AuthPort)`` via ``dependency_overrides[get_auth_port]``,
so the real cryptographic validation (RS256, ``alg=none`` rejection, ``iss``/``aud``/
``exp``/``nbf``) is NEVER exercised over HTTP — the two halves (HTTP middleware +
``OIDCAuthAdapter`` validation) are joined ONLY by a mock there.

This test wires the REAL ``OIDCAuthAdapter`` (no ``AuthPort`` mock) behind a protected
endpoint and drives it with ``TestClient``, proving that middleware + real adapter +
exception mapping (``AuthError`` → 401) + the config ``audience`` (``mobeats-backend``)
all work TOGETHER on the wire — not just in isolated units. A wiring regression in the
composition root (wrong audience, mis-instantiated adapter, missing exception handler)
would now be caught here.

Strategy (per the audit finding):
- ``get_auth_port`` is overridden to return a REAL ``OIDCAuthAdapter`` (NOT a mock),
  built with ``issuer``/``audience``/``jwks_uri``/``google_workspace_hds`` read from the
  real ``Settings`` (identity-authz-and-areas §5 retired the Valkey blacklist this
  fixture used to also wire — revocation is now Postgres-side, covered by
  ``test_identity_provisioning.py``).
- The JWKS download is intercepted by ``pytest-httpx`` (``httpx_mock``) serving the test
  public key — the adapter performs its real RS256 verification against it.
- Tokens are signed by ``make_jwt_token`` (real RSA private key) — valid and malicious.

Traces to spec ``jwt-middleware`` (HTTP integration); design §3.1/§3.2.

Requires no Docker (httpx interception only). Marked ``integration`` because it
exercises the real adapter wiring end-to-end through the HTTP layer.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver, get_settings
from mobeats_kb.api.error_handlers import register_exception_handlers
from mobeats_kb.api.middleware.auth import get_current_claims
from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter
from mobeats_kb.ports.auth_port import Claims

# DEFAULT_JWKS_URI / DEFAULT_KID from conftest — the fake_jwks fixture serves the
# test public key at this URI, and make_jwt_token stamps this kid by default.
from tests.conftest import DEFAULT_JWKS_URI, make_legacy_token_identity_override

# Canonical project values — MUST match the realm clientId / config audience.
_AUDIENCE = "mobeats-backend"
_ISSUER = "https://idp.test/realms/mobeats"
# identity-authz-and-areas §5: the Workspace domain this fixture's tokens carry
# via `hd`, matching the `google_workspace_hds` the real adapter is built with.
_GOOGLE_WORKSPACE_HD = "mobeats.io"

# pytest-httpx: the alg=none case rejects BEFORE fetching the JWKS, so the
# registered JWKS response is intentionally left unconsumed in that test.
pytestmark = [
    pytest.mark.integration,
    pytest.mark.httpx_mock(assert_all_responses_were_requested=False),
]


# Fixed UUIDs for stable assertions (B3.0: org_id + project_ids MUST be valid UUIDs)
_TEST_ORG_ID = "550e8400-e29b-41d4-a716-446655440000"
_TEST_PROJ_A = "6ba7b810-9dad-11d1-80b4-00c04fd430c8"


def _valid_claims() -> dict[str, Any]:
    """A well-formed payload the REAL adapter must accept (all required claims).

    B3.0: org_id and project_ids must be valid UUIDs (validated in _build_claims).
    identity-authz-and-areas §5: ``email_verified``/``hd`` are now part of the
    claim contract every accepted token must satisfy.
    """
    now = int(time.time())
    return {
        "sub": "user-1",
        "org_id": _TEST_ORG_ID,
        "project_ids": [_TEST_PROJ_A],
        "roles_json": f'{{"{_TEST_PROJ_A}": "analyst"}}',
        "jti": "jti-http-flow-1",
        "iss": _ISSUER,
        "aud": _AUDIENCE,
        "exp": now + 3600,
        "iat": now,
        "nbf": now - 10,
        "email_verified": True,
        "hd": _GOOGLE_WORKSPACE_HD,
    }


# Renombrada desde `test_settings_env`: es una FIXTURE, no un test. El prefijo
# `test_` la hacia aparecer en cualquier busqueda de tests y, si alguien sacara
# el decorador en un refactor, pytest intentaria colectar un generador como test
# y el fallo seria confuso. Unico duplicado que encontro el barrido de 1143
# funciones test del 2026-08-14 — y no eran tests duplicados.
@pytest.fixture
def oidc_settings_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Point the REAL Settings at the test issuer/audience/JWKS BEFORE the adapter is
    built.

    CRITICAL ordering: ``real_adapter`` reads ``get_settings()``. Pytest resolves a
    fixture's dependencies before the fixture body runs, so if this env-setup lived in
    ``app`` (which depends on ``real_adapter``), the adapter would be constructed FIRST
    — reading the production defaults (``mobeats-kb-keycloak:8080``) instead of the test
    JWKS, and the JWKS fetch would miss the httpx mock → spurious 401. Making
    ``real_adapter`` depend on THIS fixture guarantees Settings is repointed first.
    """
    monkeypatch.setenv("OIDC_ISSUER", _ISSUER)
    monkeypatch.setenv("OIDC_AUDIENCE", _AUDIENCE)
    monkeypatch.setenv("OIDC_JWKS_URI", DEFAULT_JWKS_URI)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def real_adapter(
    oidc_settings_env: None,
    fake_jwks: dict[str, Any],
) -> OIDCAuthAdapter:
    """The REAL OIDCAuthAdapter under test — no mock of AuthPort whatsoever.

    issuer/audience/jwks_uri are read from the REAL Settings (repointed via
    ``oidc_settings_env`` BEFORE this runs) to prove the config audience flows through.
    The JWKS fetch hits the httpx-mocked endpoint (fake_jwks); signature verification
    is real RS256. identity-authz-and-areas §5: no blacklist wiring anymore.
    """
    settings = get_settings()
    return OIDCAuthAdapter(
        issuer=settings.oidc_issuer,
        audience=settings.oidc_audience,
        jwks_uri=settings.oidc_jwks_uri,
        google_workspace_hds=(_GOOGLE_WORKSPACE_HD,),
    )


@pytest.fixture
def app(real_adapter: OIDCAuthAdapter) -> Iterator[FastAPI]:
    """App with a protected endpoint wired to the REAL adapter (no AuthPort mock)."""
    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/protected")
    async def protected(
        request: Request, claims: Claims = Depends(get_current_claims)
    ) -> dict[str, Any]:
        state_claims: Claims = request.state.claims
        return {
            "sub": state_claims.sub,
            "org_id": state_claims.org_id,
            "roles": state_claims.roles,
            "jti": state_claims.jti,
        }

    # Override get_auth_port to return the REAL adapter (NOT a mock). This is the
    # whole point: the HTTP path runs real RS256 + claim validation.
    test_app.dependency_overrides[get_auth_port] = lambda: real_adapter
    test_app.dependency_overrides[get_identity_resolver] = make_legacy_token_identity_override()
    yield test_app
    test_app.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


# --------------------------------------------------------------------------- #
# (1) Valid RS256 token → 200, real claims from request.state                  #
# --------------------------------------------------------------------------- #


def test_valid_rs256_token_passes_real_adapter_returns_200(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """A correctly-signed RS256 token with the canonical audience flows end-to-end:
    real signature + claim + audience validation, claims injected into request.state."""
    token = make_jwt_token(_valid_claims())
    response = client.get("/protected", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    body = response.json()
    assert body["sub"] == "user-1"
    assert body["org_id"] == _TEST_ORG_ID
    assert body["roles"] == {_TEST_PROJ_A: "analyst"}
    assert body["jti"] == "jti-http-flow-1"


# --------------------------------------------------------------------------- #
# (2) alg=none / invalid signature → 401 with WWW-Authenticate: Bearer         #
# --------------------------------------------------------------------------- #


def test_alg_none_token_rejected_returns_401(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """An ``alg=none`` (unsigned) token is rejected by the REAL adapter's allowlist
    over HTTP → 401, Bearer challenge. (No JWKS fetch happens — rejected by order.)"""
    token = make_jwt_token(_valid_claims(), alg="none")
    response = client.get("/protected", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"


def test_invalid_signature_token_rejected_returns_401(
    client: TestClient, make_jwt_token: Callable[..., str], rsa_keypair: Any
) -> None:
    """A token signed with a DIFFERENT RSA key fails real RS256 verification → 401.

    Proves the signature check is genuinely exercised over HTTP, not mocked away.
    """
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_pem = other_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")

    token = make_jwt_token(_valid_claims(), key=other_pem)
    response = client.get("/protected", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"


# --------------------------------------------------------------------------- #
# (3) Google claim contract over HTTP (identity-authz-and-areas §5)            #
# --------------------------------------------------------------------------- #
# Deep coverage of the claim contract (jti optional, iss dual-form,
# email_verified, hd) lives in tests/unit/test_oidc_adapter.py — this file's
# job is proving the WIRING (middleware + real adapter + exception mapping),
# not re-deriving every claim-contract branch over HTTP. One representative
# rejection is kept here so a wiring regression in exception mapping for THIS
# specific failure mode would still be caught on the wire.


def test_token_with_mismatched_hd_rejected_returns_401(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """A cryptographically VALID token from the WRONG Workspace domain is
    rejected over HTTP → 401, same exception-mapping path as any other
    AuthenticationError."""
    claims = _valid_claims()
    claims["hd"] = "another-company.com"
    token = make_jwt_token(claims)
    response = client.get("/protected", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"
