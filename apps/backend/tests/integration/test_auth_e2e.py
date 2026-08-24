"""End-to-end integration tests for the FULL auth + RBAC stack (Fase 7, B2.7).

The CLOSING test of B2: it wires the WHOLE auth pipeline — no mocks of the
business logic — behind protected endpoints and drives it with ``TestClient``:

    HTTP request
      -> get_current_claims (api/middleware/auth.py)   # Bearer extraction
      -> OIDCAuthAdapter.verify_token (REAL)            # RS256 + iss/aud/exp/nbf
           -> fake JWKS via pytest-httpx                # the test public key
           -> ValkeyBlacklistAdapter.is_revoked (REAL)  # fakeredis (or a raising
                                                        # client for fail-closed)
      -> request.state.claims injected
      -> RbacService.authorize (REAL — application/services/rbac.py)
           -> membership (project_ids) + role×action matrix
      -> handler returns 200, or an exception maps to 401/403

Distinct from ``test_auth_http_flow.py`` (Fase 5): that file proves middleware +
REAL adapter join on the wire, but its endpoint has NO RBAC. Here the endpoint
combines ``get_current_claims`` WITH the REAL ``RbacService``, so the 403 cases
come from the genuine permission matrix / membership check — never a mock.

Substitutions (design §8.3 — minimal real subset, no Keycloak, no Docker):
- JWKS download intercepted by ``pytest-httpx`` serving the test public key.
- Tokens signed by ``make_jwt_token`` (real RSA key) — valid AND malicious.
- Valkey is ``fakeredis`` (async); the fail-closed case swaps in a client that
  raises ``ConnectionError`` on reads, so the adapter's fail-closed contract is
  exercised over HTTP, ending in a 401 (NOT 200, NOT 503).

Traces to spec ``auth-integration-tests`` (all 7 deliverable scenarios) +
``oidc-jwks-validation`` §audience + ``jwt-revocation`` §fail-closed; design §0
(7-step end-to-end contract) + the canonical audience note (``mobeats-backend``).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fakeredis import aioredis as fake_aioredis
from fastapi import Depends, FastAPI, Request, status
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver, get_settings
from mobeats_kb.api.error_handlers import register_exception_handlers
from mobeats_kb.api.middleware.auth import get_current_claims
from mobeats_kb.api.routers import auth as auth_router
from mobeats_kb.application.services.rbac import Action, RbacService
from mobeats_kb.domain.value_objects.ids import ProjectId
from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter
from mobeats_kb.infrastructure.adapters.auth.valkey_blacklist_adapter import (
    ValkeyBlacklistAdapter,
)
from mobeats_kb.ports.auth_port import Claims

# DEFAULT_JWKS_URI / DEFAULT_KID from conftest — fake_jwks serves the test public
# key at this URI, and make_jwt_token stamps this kid by default.
from tests.conftest import DEFAULT_JWKS_URI, make_legacy_token_identity_override

# Canonical project values — MUST match the realm clientId / config audience.
_AUDIENCE = "mobeats-backend"
_ISSUER = "https://idp.test/realms/mobeats"

# pytest-httpx: some cases reject BEFORE fetching the JWKS (e.g. no header), so
# the registered JWKS response is intentionally allowed to go unconsumed.
pytestmark = [
    pytest.mark.integration,
    pytest.mark.httpx_mock(assert_all_responses_were_requested=False),
]


# --------------------------------------------------------------------------- #
# Token payload builders                                                      #
# --------------------------------------------------------------------------- #


# Fixed UUIDs for stable assertions (B3.0: org_id + project_ids MUST be valid UUIDs)
_TEST_ORG_ID = "550e8400-e29b-41d4-a716-446655440000"
# Fixed project UUID for stable assertions; callers may override ``project_id``
# but if they pass a custom string it must also be a valid UUID for B3.0 compliance.
_TEST_PROJ_DEFAULT = "6ba7b810-9dad-11d1-80b4-00c04fd430c8"
_TEST_PROJ_A = "6ba7b810-9dad-11d1-80b4-00c04fd430c8"  # alias
_TEST_PROJ_B = "6ba7b811-9dad-11d1-80b4-00c04fd430c8"


def _claims_payload(
    *,
    project_id: str = _TEST_PROJ_DEFAULT,
    role: str = "analyst",
    jti: str = "jti-e2e-1",
    exp_offset: int = 3600,
) -> dict[str, Any]:
    """A well-formed payload: member of ``project_id`` with ``role`` there.

    ``project_ids`` and ``roles_json`` are kept in sync so the membership check
    in RbacService passes for ``project_id`` (unless a test overrides them).

    B3.0: org_id and project_ids must be valid UUIDs.
    """
    now = int(time.time())
    return {
        "sub": "user-1",
        "org_id": _TEST_ORG_ID,
        "project_ids": [project_id],
        "roles_json": f'{{"{project_id}": "{role}"}}',
        "jti": jti,
        "iss": _ISSUER,
        "aud": _AUDIENCE,
        "exp": now + exp_offset,
        "iat": now,
        "nbf": now - 10,
    }


# --------------------------------------------------------------------------- #
# Blacklist fixtures — one healthy (fakeredis), one that fails closed         #
# --------------------------------------------------------------------------- #


class _RaisingRedis:
    """Fake Valkey whose every operation raises — drives the fail-closed path.

    Mirrors the unit-test fake (``test_valkey_blacklist.py``): the adapter MUST
    translate the failure to ``BlacklistUnavailableError`` (a subclass of
    ``AuthError``), which the exception handler maps to 401 — never a fail-open
    200, never a 503.
    """

    async def exists(self, *args: object, **kwargs: object) -> int:
        raise RedisConnectionError("connection refused")

    async def set(self, *args: object, **kwargs: object) -> None:
        raise RedisConnectionError("connection refused")


@pytest.fixture
def fake_blacklist() -> tuple[ValkeyBlacklistAdapter, fake_aioredis.FakeRedis]:
    """A REAL ValkeyBlacklistAdapter backed by fakeredis (EXISTS/is_revoked work).

    Returns the adapter AND the raw client so a test can revoke a jti through the
    adapter (``revoke`` flow) or pre-seed a key directly.
    """
    client: fake_aioredis.FakeRedis = fake_aioredis.FakeRedis(decode_responses=True)
    return ValkeyBlacklistAdapter(redis=client), client


@pytest.fixture
def down_blacklist() -> ValkeyBlacklistAdapter:
    """A REAL adapter wired to a Valkey client that raises on every op (down)."""
    return ValkeyBlacklistAdapter(redis=_RaisingRedis())


# --------------------------------------------------------------------------- #
# Settings repointing + REAL adapter wiring                                   #
# --------------------------------------------------------------------------- #


# Renombrada desde `test_settings_env`: es una FIXTURE, no un test. El prefijo
# `test_` la hacia aparecer en cualquier busqueda de tests y, si alguien sacara
# el decorador en un refactor, pytest intentaria colectar un generador como test
# y el fallo seria confuso. Unico duplicado que encontro el barrido de 1143
# funciones test del 2026-08-14 — y no eran tests duplicados.
@pytest.fixture
def oidc_settings_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Repoint the REAL Settings at the test issuer/audience/JWKS BEFORE the
    adapter is built (the canonical ``mobeats-backend`` audience flows from here).
    """
    monkeypatch.setenv("OIDC_ISSUER", _ISSUER)
    monkeypatch.setenv("OIDC_AUDIENCE", _AUDIENCE)
    monkeypatch.setenv("OIDC_JWKS_URI", DEFAULT_JWKS_URI)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _build_adapter(blacklist: ValkeyBlacklistAdapter) -> OIDCAuthAdapter:
    """Build the REAL OIDCAuthAdapter from the (repointed) Settings."""
    settings = get_settings()
    return OIDCAuthAdapter(
        issuer=settings.oidc_issuer,
        audience=settings.oidc_audience,
        jwks_uri=settings.oidc_jwks_uri,
        blacklist=blacklist,
    )


def _build_app(adapter: OIDCAuthAdapter) -> FastAPI:
    """A test app with RBAC-protected endpoints wired to the REAL adapter + RbacService.

    ``GET    /protected/{project_id}/resource`` → READ   (RbacService.authorize)
    ``POST   /protected/{project_id}/resource`` → WRITE  (RbacService.authorize)
    ``DELETE /protected/{project_id}/resource`` → DELETE (RbacService.authorize)
    ``POST   /protected/{project_id}/admin``    → ADMIN  (RbacService.authorize)

    All four actions of the matrix (``rbac.py``) are mounted so the FULL
    HTTP→adapter→Claims→``RbacService.authorize(claims, Action.X, ...)`` seam is
    exercised over the wire — not just READ/WRITE. The 403 cases (viewer doing
    WRITE, project_manager doing ADMIN, non-member project) are produced by the
    REAL ``RbacService`` — NOT a mock. ``ForbiddenError`` → 403 via the handler.
    """
    test_app = FastAPI()
    register_exception_handlers(test_app)
    rbac = RbacService()

    @test_app.get("/protected/{project_id}/resource")
    async def read_resource(
        project_id: str,
        request: Request,
        claims: Claims = Depends(get_current_claims),
    ) -> dict[str, Any]:
        # REAL RBAC — raises ForbiddenError (→ 403) on no membership / no role.
        rbac.authorize(claims, Action.READ, ProjectId(project_id))
        state_claims: Claims = request.state.claims
        return {
            "sub": state_claims.sub,
            "org_id": state_claims.org_id,
            "project_ids": list(state_claims.project_ids),
            "roles": state_claims.roles,
            "jti": state_claims.jti,
            "action": Action.READ,
        }

    @test_app.post("/protected/{project_id}/resource", status_code=status.HTTP_200_OK)
    async def write_resource(
        project_id: str,
        request: Request,
        claims: Claims = Depends(get_current_claims),
    ) -> dict[str, Any]:
        rbac.authorize(claims, Action.WRITE, ProjectId(project_id))
        state_claims: Claims = request.state.claims
        return {"sub": state_claims.sub, "action": Action.WRITE}

    @test_app.delete("/protected/{project_id}/resource", status_code=status.HTTP_200_OK)
    async def delete_resource(
        project_id: str,
        request: Request,
        claims: Claims = Depends(get_current_claims),
    ) -> dict[str, Any]:
        rbac.authorize(claims, Action.DELETE, ProjectId(project_id))
        state_claims: Claims = request.state.claims
        return {"sub": state_claims.sub, "action": Action.DELETE}

    @test_app.post("/protected/{project_id}/admin", status_code=status.HTTP_200_OK)
    async def admin_resource(
        project_id: str,
        request: Request,
        claims: Claims = Depends(get_current_claims),
    ) -> dict[str, Any]:
        rbac.authorize(claims, Action.ADMIN, ProjectId(project_id))
        state_claims: Claims = request.state.claims
        return {"sub": state_claims.sub, "action": Action.ADMIN}

    # El /logout ya NO se define acá: se monta el router de PRODUCCIÓN, así estos
    # tests ejercitan el endpoint real (POST /auth/logout) en vez de una copia de
    # scaffolding que podía driftear del comportamiento verdadero. El router usa
    # Depends(get_auth_port), que resuelve al override de abajo — el mismo adapter,
    # así fakeredis sigue en el único event loop del TestClient.
    test_app.include_router(auth_router.router)

    # Override get_auth_port to return the REAL adapter (NOT a mock).
    test_app.dependency_overrides[get_auth_port] = lambda: adapter
    test_app.dependency_overrides[get_identity_resolver] = make_legacy_token_identity_override()
    return test_app


@pytest.fixture
def client(
    oidc_settings_env: None,
    fake_jwks: dict[str, Any],
    fake_blacklist: tuple[ValkeyBlacklistAdapter, fake_aioredis.FakeRedis],
) -> Iterator[TestClient]:
    """TestClient over the app with a HEALTHY (fakeredis) blacklist."""
    blacklist, _ = fake_blacklist
    app = _build_app(_build_adapter(blacklist))
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def client_valkey_down(
    oidc_settings_env: None,
    fake_jwks: dict[str, Any],
    down_blacklist: ValkeyBlacklistAdapter,
) -> Iterator[TestClient]:
    """TestClient over the app with a DOWN blacklist (reads raise)."""
    app = _build_app(_build_adapter(down_blacklist))
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# --------------------------------------------------------------------------- #
# Scenario: happy path → 200 + claims accessible in the handler               #
# --------------------------------------------------------------------------- #


def test_valid_token_with_sufficient_role_returns_200(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """Valid token, member of proj-test as analyst, READ → 200 (RbacService allows)."""
    token = make_jwt_token(_claims_payload(role="analyst"))
    response = client.get(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 200
    assert response.json()["action"] == Action.READ


def test_claims_accessible_in_handler(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """The verified Claims are injected into request.state and readable downstream."""
    token = make_jwt_token(_claims_payload(role="analyst"))
    response = client.get(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 200
    body = response.json()
    assert body["sub"] == "user-1"
    assert body["org_id"] == _TEST_ORG_ID
    assert body["project_ids"] == [_TEST_PROJ_DEFAULT]
    assert body["roles"] == {_TEST_PROJ_DEFAULT: "analyst"}
    assert body["jti"] == "jti-e2e-1"


# --------------------------------------------------------------------------- #
# Scenario: this is the fixture-token-verifiable case moved from Fase 0       #
# --------------------------------------------------------------------------- #


async def test_fixture_token_verifiable(
    make_jwt_token: Callable[..., str],
    fake_jwks: dict[str, Any],
    oidc_settings_env: None,
    fake_blacklist: tuple[ValkeyBlacklistAdapter, fake_aioredis.FakeRedis],
) -> None:
    """The test fixture's token verifies against the REAL adapter → Claims.

    Moved here from Fase 0 (the adapter did not exist then). Exercises
    ``OIDCAuthAdapter.verify_token`` directly with the fixture-signed token.
    """
    blacklist, _ = fake_blacklist
    adapter = _build_adapter(blacklist)
    token = make_jwt_token(_claims_payload())

    claims = await adapter.verify_token(token)

    assert isinstance(claims, Claims)
    assert claims.org_id == _TEST_ORG_ID


# --------------------------------------------------------------------------- #
# Scenario: expired token → 401 with WWW-Authenticate: Bearer                 #
# --------------------------------------------------------------------------- #


def test_expired_token_returns_401(client: TestClient, make_jwt_token: Callable[..., str]) -> None:
    """exp 1h in the past → 401, Bearer challenge, generic body (no stack trace).

    CLOSED-FORM assertion (Finding 1): the body MUST have EXACTLY the 5 RFC 7807
    fields.  The token used here is a real expired JWT — the error message from
    python-jose may contain "expired" or timing details.  The closed-form check
    ensures none of those values are added as extra fields.
    """
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}

    token = make_jwt_token(_claims_payload(exp_offset=-3600))
    response = client.get(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"
    # B3.1: response is now RFC 7807 application/problem+json (conscious contract change)
    assert "application/problem+json" in response.headers.get("content-type", "")
    body = response.json()
    # Anchor the leak-free contract: detail is the GENERIC 401 message, never
    # the exact JWT reason ("Signature has expired", the expected iss/aud, etc.).
    assert body.get("detail") == "Invalid or missing credentials"
    assert body.get("status") == 401
    assert "type" in body
    assert "instance" in body
    # CLOSED-FORM: exactly 5 RFC 7807 fields — no extras that could carry JWT internals
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"401 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(body.keys())!r}"
    )
    assert "expired" not in str(body).lower()
    assert "Traceback" not in str(body)


# --------------------------------------------------------------------------- #
# Scenario: revoked token (jti in blacklist via revoke) → 401                 #
# --------------------------------------------------------------------------- #


def test_revoked_token_returns_401(client: TestClient, make_jwt_token: Callable[..., str]) -> None:
    """The logout flow invalidates a token: the SAME token is 200 before logout
    and 401 after it.

    Asserting the 200→401 DELTA on a single token isolates the cause to the
    revocation alone — a bare 401 could be a 401 for the WRONG reason (e.g. a
    silently-broken signature). Logout goes over the wire through the REAL
    AuthPort.revoke → blacklist.add (the real POST /auth/logout endpoint), so revoke and the
    later is_revoked share fakeredis on the TestClient's single event loop; the
    next request hits is_revoked → 401."""
    token = make_jwt_token(_claims_payload(jti="jti-revoked"))

    # 1. Same token, NOT yet revoked → 200 (proves the token is otherwise valid).
    before = client.get(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))
    assert before.status_code == 200

    # 2. Logout over HTTP: the REAL adapter.revoke → blacklist.add runs server-side.
    logout = client.post("/auth/logout", headers=_auth(token))
    assert logout.status_code == 204  # el endpoint real devuelve 204 No Content

    # 3. Same token, now revoked → 401. The ONLY variable changed was the revoke.
    after = client.get(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert after.status_code == 401
    assert after.headers.get("WWW-Authenticate") == "Bearer"


def test_logout_fail_closed_when_valkey_down_returns_401(
    client_valkey_down: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """Logout with a DOWN blacklist must fail-closed: the blacklist ``add`` raises
    BlacklistUnavailableError → 401, NEVER a silent 200 that drops the revocation.

    Note: the 401 surfaces because verify_token already fails-closed on is_revoked
    (the read path raises before revoke is reached) — so the caller never gets a
    misleading 'logout succeeded'. Either way the logout flow does NOT fail-OPEN.
    Exercises the ``_RaisingRedis.set`` write path that the read-only fail-closed
    test never reaches."""
    token = make_jwt_token(_claims_payload(role="analyst"))
    response = client_valkey_down.post("/auth/logout", headers=_auth(token))

    assert response.status_code == 401
    assert response.status_code not in (200, 503)
    assert response.headers.get("WWW-Authenticate") == "Bearer"


# --------------------------------------------------------------------------- #
# Scenario: insufficient role (viewer doing WRITE) → 403 (REAL RbacService)   #
# --------------------------------------------------------------------------- #


def test_viewer_write_returns_403(client: TestClient, make_jwt_token: Callable[..., str]) -> None:
    """Authenticated viewer attempting WRITE → REAL RbacService denies → 403.

    B3.1: body is RFC 7807 application/problem+json with generic detail "Forbidden".

    CLOSED-FORM assertion (Finding 1): exactly 5 RFC 7807 fields.  The JWT carries
    role "viewer" and the action is WRITE — if either leaked as an extra field it
    would be caught here.
    """
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}

    token = make_jwt_token(_claims_payload(role="viewer"))
    response = client.post(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 403
    # B3.1: RFC 7807 format (conscious contract change — tasks.md R8)
    assert "application/problem+json" in response.headers.get("content-type", "")
    body = response.json()
    assert body.get("detail") == "Forbidden"  # generic detail preserved from B2
    assert body.get("status") == 403
    assert "type" in body
    # CLOSED-FORM: exactly 5 RFC 7807 fields — no extras that could carry RBAC oracle data
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"403 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(body.keys())!r}"
    )
    # No RBAC oracle: the body must not name the role or the action in ``detail``.
    # "viewer" is the REAL role in this token; "write" is the REAL action attempted.
    # NOTE: the ``instance`` field legitimately reflects the request path per RFC 7807 §3.3;
    # oracle checks are scoped to ``detail`` only.
    detail = body.get("detail", "").lower()
    assert "viewer" not in detail
    assert "write" not in detail


# --------------------------------------------------------------------------- #
# Scenario: no project membership → 403 (REAL RbacService)                    #
# --------------------------------------------------------------------------- #


def test_non_member_project_returns_403(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """Token scoped to proj-A only; accessing proj-B → REAL RbacService denies → 403.

    Authentication SUCCEEDS (valid token); authorization fails (not a member).
    B3.1: body is RFC 7807 application/problem+json.

    CLOSED-FORM assertion (Finding 1): exactly 5 RFC 7807 fields.  The token carries
    project_id _TEST_PROJ_A (a real UUID) and the request targets _TEST_PROJ_B (a
    different real UUID) — if either UUID leaked as an extra field it would be caught.
    """
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}

    payload = _claims_payload(project_id=_TEST_PROJ_A, role="analyst")
    token = make_jwt_token(payload)
    response = client.get(f"/protected/{_TEST_PROJ_B}/resource", headers=_auth(token))

    assert response.status_code == 403
    # B3.1: RFC 7807 format (conscious contract change)
    body = response.json()
    assert body.get("detail") == "Forbidden"
    assert body.get("status") == 403
    # CLOSED-FORM: exactly 5 RFC 7807 fields
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"403 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(body.keys())!r}"
    )
    # The real project UUIDs must NOT appear in the ``detail`` field (no project oracle).
    # NOTE: the ``instance`` field legitimately reflects the request path (RFC 7807 §3.3),
    # which may contain the requested project UUID (_TEST_PROJ_B) — that is expected and
    # not a leak (the client already knows the path they requested).  The oracle risk is
    # only in ``detail``, which must never name the internal membership state.
    detail = body.get("detail", "")
    assert _TEST_PROJ_A not in detail, "Project UUID A leaked in 403 detail"
    assert _TEST_PROJ_B not in detail, "Project UUID B leaked in 403 detail"


# --------------------------------------------------------------------------- #
# Scenario: Valkey down → 401 fail-closed (NOT 200, NOT 503)                   #
# --------------------------------------------------------------------------- #


def test_valkey_down_fail_closed_returns_401(
    client_valkey_down: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """A token that would be a 200 normally → 401 when the blacklist is down.

    The blacklist read raises ConnectionError → BlacklistUnavailableError
    (AuthError) → 401. NEVER fail-open (200) and NEVER 503.
    """
    token = make_jwt_token(_claims_payload(role="analyst"))
    response = client_valkey_down.get(
        f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token)
    )

    assert response.status_code == 401
    assert response.status_code not in (200, 503)
    assert response.headers.get("WWW-Authenticate") == "Bearer"


def test_valkey_down_fail_closed_on_write_returns_401(
    client_valkey_down: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """Fail-closed is enforced on EVERY verb, not just READ: a WRITE the matrix
    would normally allow (analyst) → 401 when the blacklist is down.

    Differentiated from the READ case (which was a pure clone before): the
    blacklist is consulted in verify_token on every request regardless of the
    HTTP method, so the fail-closed contract must hold for state-changing verbs
    too — a down blacklist must NOT fail-OPEN into an accepted write."""
    token = make_jwt_token(_claims_payload(role="analyst"))
    response = client_valkey_down.post(
        f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token)
    )

    assert response.status_code == 401
    assert response.status_code not in (200, 503)
    assert response.headers.get("WWW-Authenticate") == "Bearer"


# --------------------------------------------------------------------------- #
# Scenario: no Authorization header on a protected endpoint → 401             #
# --------------------------------------------------------------------------- #


def test_no_auth_header_protected_endpoint_returns_401(client: TestClient) -> None:
    """No Authorization header → 401 BEFORE any AuthPort call, Bearer challenge."""
    response = client.get(f"/protected/{_TEST_PROJ_DEFAULT}/resource")

    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"


# --------------------------------------------------------------------------- #
# Scenario: audience consistency end-to-end (R1 — aud not relaxed)            #
# --------------------------------------------------------------------------- #


def test_token_for_other_client_rejected(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """A token signed for a DIFFERENT audience → 401.

    Guards that aud validation was NOT relaxed (verify_aud=False) to paper over a
    clientId/audience name mismatch — the canonical audience is mobeats-backend
    end-to-end and a token for "otro-client" MUST be rejected.
    """
    payload = _claims_payload(role="analyst")
    payload["aud"] = "otro-client"
    token = make_jwt_token(payload)
    response = client.get(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"


def test_token_with_missing_audience_rejected(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """A token that OMITS ``aud`` entirely → 401.

    This is a DIFFERENT defense from the wrong-audience case above. python-jose's
    ``verify_aud=True`` only catches a MISMATCH — its ``_validate_aud`` returns
    early when ``aud`` is ABSENT (the upstream raise is commented out). Only the
    explicit ``require_aud=True`` option (oidc_adapter, decode options) + the
    ``_build_claims`` required-claim loop reject the ABSENCE. A wrong-aud test
    passes even if ``require_aud`` were removed; THIS test fails if it is — so it
    pins the absence-defense that the mismatch case cannot.
    """
    payload = _claims_payload(role="analyst")
    del payload["aud"]
    token = make_jwt_token(payload)
    response = client.get(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"


# --------------------------------------------------------------------------- #
# Scenario: positive WRITE half — analyst doing WRITE → 200 (matrix allows)   #
# --------------------------------------------------------------------------- #


def test_analyst_write_returns_200(client: TestClient, make_jwt_token: Callable[..., str]) -> None:
    """An analyst (WRITE allowed) doing POST → 200. The positive half of the WRITE
    pair (the negative is viewer→403), proving the WRITE route + status_code wire
    a permitted action through RBAC correctly — not only that it denies."""
    token = make_jwt_token(_claims_payload(role="analyst"))
    response = client.post(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 200
    assert response.json()["action"] == Action.WRITE


# --------------------------------------------------------------------------- #
# Scenario: DELETE / ADMIN matrix edges over the wire (never reached by READ/  #
# WRITE-only tests) — the finest matrix boundary: PM may DELETE but not ADMIN  #
# --------------------------------------------------------------------------- #


def test_project_manager_delete_returns_200(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """project_manager DELETE → 200 (matrix grants DELETE to PM)."""
    token = make_jwt_token(_claims_payload(role="project_manager"))
    response = client.delete(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 200
    assert response.json()["action"] == Action.DELETE


def test_project_manager_admin_returns_403(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """project_manager ADMIN → 403 — the finest matrix edge: PM has DELETE but NOT
    ADMIN. Exercises the ADMIN action over the wire (only org_admin may ADMIN).
    B3.1: body is RFC 7807 application/problem+json.

    CLOSED-FORM assertion (Finding 1): exactly 5 RFC 7807 fields.  The JWT carries
    role "project_manager" and the action is ADMIN — if either leaked as an extra
    field it would be caught here.
    """
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}

    token = make_jwt_token(_claims_payload(role="project_manager"))
    response = client.post(f"/protected/{_TEST_PROJ_DEFAULT}/admin", headers=_auth(token))

    assert response.status_code == 403
    # B3.1: RFC 7807 format (conscious contract change)
    body = response.json()
    assert body.get("detail") == "Forbidden"
    assert body.get("status") == 403
    # CLOSED-FORM: exactly 5 RFC 7807 fields
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"403 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(body.keys())!r}"
    )
    # The real role must NOT appear in ``detail`` (no RBAC oracle).
    # NOTE: the ``instance`` field legitimately contains the request path (/admin suffix)
    # per RFC 7807 §3.3 — that is not a leak.  The oracle risk is in ``detail`` only.
    detail = body.get("detail", "").lower()
    assert "project_manager" not in detail, "Role 'project_manager' leaked in 403 detail"


def test_org_admin_admin_returns_200(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """org_admin ADMIN → 200 — the positive half of the ADMIN edge over the wire."""
    token = make_jwt_token(_claims_payload(role="org_admin"))
    response = client.post(f"/protected/{_TEST_PROJ_DEFAULT}/admin", headers=_auth(token))

    assert response.status_code == 200
    assert response.json()["action"] == Action.ADMIN


# --------------------------------------------------------------------------- #
# Scenario: multi-role token — role MUST be scoped to the requested project,   #
# never inherited from a higher role in ANOTHER project (privilege-escalation  #
# guard). Unit-tested in test_rbac_service.py, but the roles_json→Claims.roles #
# mapping in the adapter is only validated end-to-end HERE.                    #
# --------------------------------------------------------------------------- #


def test_role_scoped_to_requested_project_e2e(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """A token that is viewer in proj-A AND org_admin in proj-B must use the role of
    the project being accessed — NEVER inherit org_admin into proj-A.

    WRITE on proj-A → 403 (uses viewer-of-A, the org_admin-of-B does NOT leak in).
    WRITE on proj-B → 200 (org_admin-of-B applies only to B).

    This is the seam the RBAC unit test cannot reach: it receives an already
    well-formed ``roles`` dict, so a regression that FLATTENED ``roles_json`` (e.g.
    took the first/highest role) in the adapter's ``_parse_roles`` would keep the
    unit green while silently escalating privileges in production. Only an E2E
    token with a multi-project ``roles_json`` crossing the wire catches it.
    """
    now = int(time.time())
    payload = {
        "sub": "user-multi",
        "org_id": _TEST_ORG_ID,
        "project_ids": [_TEST_PROJ_A, _TEST_PROJ_B],
        "roles_json": f'{{"{_TEST_PROJ_A}": "viewer", "{_TEST_PROJ_B}": "org_admin"}}',
        "jti": "jti-multi-role",
        "iss": _ISSUER,
        "aud": _AUDIENCE,
        "exp": now + 3600,
        "iat": now,
        "nbf": now - 10,
    }
    token = make_jwt_token(payload)

    # viewer-of-A must NOT be able to WRITE on proj-A (no inheritance from B).
    denied = client.post(f"/protected/{_TEST_PROJ_A}/resource", headers=_auth(token))
    assert denied.status_code == 403
    # B3.1: RFC 7807 format (conscious contract change)
    denied_body = denied.json()
    assert denied_body.get("detail") == "Forbidden"
    assert denied_body.get("status") == 403
    # CLOSED-FORM (Finding 1): exactly 5 RFC 7807 fields.  The multi-role token carries
    # both project UUIDs and both roles — none should leak as extra fields.
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
    assert set(denied_body.keys()) == _RFC7807_KEYS, (
        f"403 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(denied_body.keys())!r}"
    )
    # Oracle check scoped to ``detail`` only — the ``instance`` field legitimately
    # reflects the request path (RFC 7807 §3.3), which includes the project UUID.
    denied_detail = denied_body.get("detail", "").lower()
    assert "viewer" not in denied_detail, "Role 'viewer' leaked in 403 detail"
    assert "org_admin" not in denied_detail, "Role 'org_admin' leaked in 403 detail"
    assert _TEST_PROJ_A not in denied_body.get("detail", ""), "Proj-A UUID leaked in 403 detail"

    # org_admin-of-B may WRITE on proj-B.
    allowed = client.post(f"/protected/{_TEST_PROJ_B}/resource", headers=_auth(token))
    assert allowed.status_code == 200
    assert allowed.json()["action"] == Action.WRITE


# --------------------------------------------------------------------------- #
# Scenario: token missing the jti claim → 401 (jti is the revocation anchor)   #
# --------------------------------------------------------------------------- #


def test_token_missing_jti_returns_401(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """A signature-valid token with NO ``jti`` → 401, before any RBAC.

    ``jti`` is required (oidc_adapter ``_REQUIRED_STANDARD_CLAIMS`` + ``_build_claims``)
    and is the anchor of revocation — without it there is no logout/blacklist key.
    A token that omits it must be rejected at the verifier, not silently accepted
    with an empty jti."""
    payload = _claims_payload(role="analyst")
    del payload["jti"]
    token = make_jwt_token(payload)
    response = client.get(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"


# --------------------------------------------------------------------------- #
# Scenario: invalid signature → 401, in THIS closing file (self-sufficiency).  #
# The R1 signature-bypass vector lives in test_auth_http_flow.py too, but the  #
# B2-closing file must itself prove the signature is verified before RBAC.     #
# --------------------------------------------------------------------------- #


def test_invalid_signature_returns_401(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """A token signed with a DIFFERENT RSA key fails real RS256 verification → 401.

    Makes this closing E2E file self-sufficient in demonstrating that the signature
    is genuinely checked (against the JWKS public key) BEFORE RBAC — a 200 here
    would mean the crypto was short-circuited. Complements the happy path (which
    a poisoned-cache short-circuit could otherwise pass)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_pem = other_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")

    token = make_jwt_token(_claims_payload(role="analyst"), key=other_pem)
    response = client.get(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"
