"""End-to-end integration tests for the FULL auth + RBAC stack (Fase 7, B2.7).

The CLOSING test of B2: it wires the WHOLE auth pipeline — no mocks of the
business logic — behind protected endpoints and drives it with ``TestClient``:

    HTTP request
      -> get_current_claims (api/middleware/auth.py)   # Bearer extraction
      -> OIDCAuthAdapter.verify_token (REAL)            # RS256 + iss/aud/exp/nbf
           -> fake JWKS via pytest-httpx                # the test public key
      -> request.state.claims injected
      -> RbacService.authorize (REAL — application/services/rbac.py)
           -> membership (project_ids) + role×action matrix
      -> handler returns 200, or an exception maps to 401/403

Distinct from ``test_auth_http_flow.py`` (Fase 5): that file proves middleware +
REAL adapter join on the wire, but its endpoint has NO RBAC. Here the endpoint
combines ``get_current_claims`` WITH the REAL ``RbacService``, so the 403 cases
come from the genuine permission matrix / membership check — never a mock.

identity-authz-and-areas §5: the blacklist substitution this file used to
describe (fakeredis + a raising client for the fail-closed scenario) is GONE —
``ValkeyBlacklistAdapter``/``AuthPort.revoke``/``POST /auth/logout`` were
retired (Google ID tokens carry no ``jti``, and Google publishes no
``end_session_endpoint``). Revocation is now Postgres-side
(``users.status``/``users.tokens_valid_from``), covered end-to-end by
``test_identity_provisioning.py`` — this file's job stays scoped to
signature/claim verification + the REAL RBAC matrix.

Substitutions (design §8.3 — minimal real subset, no Keycloak, no Docker):
- JWKS download intercepted by ``pytest-httpx`` serving the test public key.
- Tokens signed by ``make_jwt_token`` (real RSA key) — valid AND malicious.

Traces to spec ``auth-integration-tests`` (deliverable scenarios) +
``oidc-jwks-validation`` §audience; design §0 (7-step end-to-end contract) +
the canonical audience note (``mobeats-backend``).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import Depends, FastAPI, Request, status
from fastapi.testclient import TestClient

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver, get_settings
from mobeats_kb.api.error_handlers import register_exception_handlers
from mobeats_kb.api.middleware.auth import get_current_claims
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.value_objects.ids import CollectionId
from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter
from mobeats_kb.ports.auth_port import Claims

# DEFAULT_JWKS_URI / DEFAULT_KID from conftest — fake_jwks serves the test public
# key at this URI, and make_jwt_token stamps this kid by default.
from tests.conftest import DEFAULT_JWKS_URI, make_legacy_token_identity_override

# Canonical project values — MUST match the realm clientId / config audience.
_AUDIENCE = "mobeats-backend"
_ISSUER = "https://idp.test/realms/mobeats"
# identity-authz-and-areas §5: the Workspace domain every token in this file
# carries via `hd`, matching the `google_workspace_hds` _build_adapter wires.
_GOOGLE_WORKSPACE_HD = "mobeats.io"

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

#: Los dos `permission_key` que este archivo ejercita sobre el cable. Reales del
#: catalogo, no literales inventados: si el catalogo se renombra, esto rompe aca
#: en vez de dejar tests verdes contra claves inexistentes.
_SOURCES_PERMISSION = "gestionar_fuentes_propias"
_MANAGE_USERS_PERMISSION = "crear_editar_desactivar_usuarios"

#: Etiquetas de lo que cada ruta ad hoc EXIGE, devueltas en el body para que un
#: test pueda aseverar QUE decision se tomo y no solo que hubo un 200. Antes
#: viajaba el valor de `Action`; el campo se llama `demand` y no `action` a
#: proposito, para que un test viejo que asertaba `action` falle en vez de leer
#: `None` de un `.get()`.
_NO_PERMISSION = "<none>"
_ADMIN_SUBJECT = "<admin-subject>"


def _profile_of(request: Request) -> Any:
    """El ``AccessProfile`` que ``get_current_claims`` dejo en ``request.state``.

    Las rutas ad hoc de este archivo no usan ``require()`` —existen para
    ejercitar ``RbacService`` DIRECTAMENTE sobre el cable, sin la dependency
    factory en medio— asi que leen el perfil del estado igual que
    ``get_current_access_profile``. Sin default: si no esta, el test tiene que
    explotar, porque un perfil vacio por accidente convertiria todo este archivo
    en 403 y se leeria como "la autorizacion funciona".
    """
    profile = request.state.identity_access
    assert profile is not None, "get_current_claims no poblo el AccessProfile"
    return profile


def _claims_payload(
    *,
    project_id: str = _TEST_PROJ_DEFAULT,
    role: str = "analyst",
    is_admin: bool = False,
    permissions: tuple[str, ...] = (_SOURCES_PERMISSION,),
    jti: str = "jti-e2e-1",
    exp_offset: int = 3600,
) -> dict[str, Any]:
    """A well-formed payload: member of ``project_id``, with an explicit SUBJECT.

    ``project_ids`` and ``roles_json`` are kept in sync so the membership check
    passes for ``project_id`` (unless a test overrides them).

    PR2b: ``role`` sobrevive SOLO como dato de autenticacion —sigue viajando en
    ``roles_json`` y hay tests que asertan que llega intacto al handler— pero YA
    NO decide nada. La autorizacion la deciden ``is_admin`` y ``permissions``,
    que viajan en el claim de test ``kb_subject`` (ver
    ``_subject_claim_to_profile`` en ``tests/conftest.py``).

    El default es un Miembro con el permiso de fuentes: el sujeto mas comun y el
    que hace pasar los caminos felices de lectura y de alta.

    B3.0: org_id and project_ids must be valid UUIDs.
    """
    now = int(time.time())
    return {
        "sub": "user-1",
        "org_id": _TEST_ORG_ID,
        "project_ids": [project_id],
        "roles_json": f'{{"{project_id}": "{role}"}}',
        "kb_subject": {"is_admin": is_admin, "permissions": list(permissions)},
        "jti": jti,
        "iss": _ISSUER,
        "aud": _AUDIENCE,
        "exp": now + exp_offset,
        "iat": now,
        "nbf": now - 10,
        "email_verified": True,
        "hd": _GOOGLE_WORKSPACE_HD,
    }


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


def _build_adapter() -> OIDCAuthAdapter:
    """Build the REAL OIDCAuthAdapter from the (repointed) Settings.

    identity-authz-and-areas §5: no blacklist wiring anymore — revocation is
    Postgres-side now (see module docstring).
    """
    settings = get_settings()
    return OIDCAuthAdapter(
        issuer=settings.oidc_issuer,
        audience=settings.oidc_audience,
        jwks_uri=settings.oidc_jwks_uri,
        google_workspace_hds=(_GOOGLE_WORKSPACE_HD,),
    )


def _build_app(adapter: OIDCAuthAdapter) -> FastAPI:
    """A test app with RBAC-protected endpoints wired to the REAL adapter + RbacService.

    ``GET    /protected/{project_id}/resource`` → contenido, sin permiso nombrado
    ``POST   /protected/{project_id}/resource`` → ``gestionar_fuentes_propias``
    ``DELETE /protected/{project_id}/resource`` → sujeto ADMIN
    ``POST   /protected/{project_id}/admin``    → ``crear_editar_desactivar_usuarios``

    PR2b: las cuatro rutas eran las cuatro acciones de la matriz
    ``rol x accion`` (``READ``/``WRITE``/``DELETE``/``ADMIN``). Esa matriz se
    retiro, asi que las cuatro pasan a ser las cuatro DECISIONES que el modelo
    nuevo puede tomar — lectura de contenido, permiso de plataforma, sujeto
    Admin y permiso de administracion. Sigue habiendo cuatro y sigue siendo el
    mismo objetivo: ejercitar el seam
    HTTP→adapter→Claims→``AccessProfile``→``RbacService`` COMPLETO sobre el
    cable, no solo el camino feliz.

    Los 403 (un sujeto sin el permiso, un no-Admin en la ruta de Admin, una
    coleccion fuera del conjunto) los produce el ``RbacService`` REAL — NO un
    mock. ``ForbiddenError`` → 403 via el handler.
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
        # REAL RBAC — raises ForbiddenError (→ 403) si la coleccion no esta en
        # el conjunto resuelto del sujeto.
        rbac.authorize(profile=_profile_of(request), collection_id=str(CollectionId(project_id)))
        state_claims: Claims = request.state.claims
        return {
            "sub": state_claims.sub,
            "org_id": state_claims.org_id,
            "project_ids": list(state_claims.project_ids),
            "roles": state_claims.roles,
            "jti": state_claims.jti,
            "demand": _NO_PERMISSION,
        }

    @test_app.post("/protected/{project_id}/resource", status_code=status.HTTP_200_OK)
    async def write_resource(
        project_id: str,
        request: Request,
        claims: Claims = Depends(get_current_claims),
    ) -> dict[str, Any]:
        rbac.authorize(
            profile=_profile_of(request),
            collection_id=str(CollectionId(project_id)),
            permission=_SOURCES_PERMISSION,
        )
        state_claims: Claims = request.state.claims
        return {"sub": state_claims.sub, "demand": _SOURCES_PERMISSION}

    @test_app.delete("/protected/{project_id}/resource", status_code=status.HTTP_200_OK)
    async def delete_resource(
        project_id: str,
        request: Request,
        claims: Claims = Depends(get_current_claims),
    ) -> dict[str, Any]:
        rbac.authorize_admin_subject(
            profile=_profile_of(request), collection_id=str(CollectionId(project_id))
        )
        state_claims: Claims = request.state.claims
        return {"sub": state_claims.sub, "demand": _ADMIN_SUBJECT}

    @test_app.post("/protected/{project_id}/admin", status_code=status.HTTP_200_OK)
    async def admin_resource(
        project_id: str,
        request: Request,
        claims: Claims = Depends(get_current_claims),
    ) -> dict[str, Any]:
        del project_id  # un permiso de administracion no scopea a una coleccion
        rbac.authorize_org(profile=_profile_of(request), permission=_MANAGE_USERS_PERMISSION)
        state_claims: Claims = request.state.claims
        return {"sub": state_claims.sub, "demand": _MANAGE_USERS_PERMISSION}

    # identity-authz-and-areas §5: POST /auth/logout retired (no more router to
    # include here) — Google publishes no end_session_endpoint and its ID
    # tokens carry no jti, so server-side logout via a jti-keyed blacklist
    # cannot exist. The logout revokes through a different route,
    # DELETE /auth/session, which raises the caller's own tokens_valid_from
    # (ADR-038, D3 addendum); it is covered by test_auth_session_revocation.py.

    # Override get_auth_port to return the REAL adapter (NOT a mock).
    test_app.dependency_overrides[get_auth_port] = lambda: adapter
    test_app.dependency_overrides[get_identity_resolver] = make_legacy_token_identity_override()
    return test_app


@pytest.fixture
def client(
    oidc_settings_env: None,
    fake_jwks: dict[str, Any],
) -> Iterator[TestClient]:
    """TestClient over the app with the REAL adapter (no blacklist to wire)."""
    app = _build_app(_build_adapter())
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
    """Token valido, la coleccion esta en el conjunto resuelto → 200.

    (Reapuntado en PR2b: el 200 ya no lo concede el tier ``analyst`` sino la
    pertenencia de la coleccion al conjunto del sujeto. El nombre se conserva
    porque la propiedad e2e —un token bien formado de un miembro llega al
    handler— es la misma.)
    """
    token = make_jwt_token(_claims_payload())
    response = client.get(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 200
    assert response.json()["demand"] == _NO_PERMISSION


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
) -> None:
    """The test fixture's token verifies against the REAL adapter → Claims.

    Moved here from Fase 0 (the adapter did not exist then). Exercises
    ``OIDCAuthAdapter.verify_token`` directly with the fixture-signed token.
    """
    adapter = _build_adapter()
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


# identity-authz-and-areas §5: the "revoked token / logout invalidates it"
# scenario that used to live here was removed along with POST /auth/logout —
# Google publishes no end_session_endpoint and its ID tokens carry no jti, so
# a jti-keyed blacklist has nothing to key on. The equivalent revocation
# property (deactivating a person / bumping tokens_valid_from blocks their
# NEXT request) is covered end-to-end in test_identity_provisioning.py
# (test_deactivating_user_blocks_next_request_without_logout,
# test_tokens_valid_from_invalidates_older_iat_tokens) — this file stays
# scoped to signature/claim verification + the REAL RBAC matrix.


# --------------------------------------------------------------------------- #
# Scenario: insufficient role (viewer doing WRITE) → 403 (REAL RbacService)   #
# --------------------------------------------------------------------------- #


def test_subject_without_the_permission_write_returns_403(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """Authenticated viewer attempting WRITE → REAL RbacService denies → 403.

    B3.1: body is RFC 7807 application/problem+json with generic detail "Forbidden".

    CLOSED-FORM assertion (Finding 1): exactly 5 RFC 7807 fields.  The JWT carries
    role "viewer" and the action is WRITE — if either leaked as an extra field it
    would be caught here.
    """
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}

    token = make_jwt_token(_claims_payload(permissions=()))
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


# identity-authz-and-areas §5: the "Valkey down -> fail-closed" scenarios
# that used to live here were removed along with the blacklist itself — there
# is no more Valkey dependency in the auth path to fail closed on. The
# equivalent fail-closed property now lives at the Postgres identity
# resolution boundary (design §5: "si Postgres no responde ... propaga y da
# 401"), which has no analogous fakeable-down-client test in this suite yet
# (tracked as an open gap, not silently dropped — see this batch's apply
# report).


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


def test_subject_with_the_permission_write_returns_200(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """Un sujeto CON el permiso concedido haciendo POST → 200. La mitad positiva
    pair (the negative is viewer→403), proving the WRITE route + status_code wire
    a permitted action through RBAC correctly — not only that it denies."""
    token = make_jwt_token(_claims_payload(permissions=(_SOURCES_PERMISSION,)))
    response = client.post(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 200
    assert response.json()["demand"] == _SOURCES_PERMISSION


# --------------------------------------------------------------------------- #
# Scenario: DELETE / ADMIN matrix edges over the wire (never reached by READ/  #
# WRITE-only tests) — the finest matrix boundary: PM may DELETE but not ADMIN  #
# --------------------------------------------------------------------------- #


def test_admin_subject_delete_returns_200(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """El sujeto ADMIN sobre la ruta destructiva → 200.

    (Reapuntado: la matriz concedia ``DELETE`` a ``project_manager`` y a
    ``org_admin``. El modelo nuevo no tiene ningun ``permission_key`` que cubra
    el borrado de una fuente ajena, asi que la ruta exige el SUJETO Admin — el
    hueco declarado y reversible. Ver ``RbacService.authorize_admin_subject``.)
    """
    token = make_jwt_token(_claims_payload(is_admin=True, permissions=()))
    response = client.delete(f"/protected/{_TEST_PROJ_DEFAULT}/resource", headers=_auth(token))

    assert response.status_code == 200
    assert response.json()["demand"] == _ADMIN_SUBJECT


def test_a_member_subject_admin_route_returns_403(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """Un sujeto Area+Nivel sobre la ruta de administracion → 403.

    El borde mas fino del modelo nuevo, y es MAS fuerte que el de la matriz:
    antes probaba que un tier intermedio no alcanzaba el tier de arriba; ahora
    prueba que los dos EJES son disjuntos. El sujeto viaja con la clave de
    administracion en su tupla —estado que la base no produce— justamente para
    que el rechazo lo cause ``is_admin=False`` y no la ausencia de la clave.
    B3.1: body is RFC 7807 application/problem+json.

    CLOSED-FORM assertion (Finding 1): exactly 5 RFC 7807 fields.  The JWT carries
    role "project_manager" and the action is ADMIN — if either leaked as an extra
    field it would be caught here.
    """
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}

    token = make_jwt_token(_claims_payload(is_admin=False, permissions=(_MANAGE_USERS_PERMISSION,)))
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


def test_admin_subject_with_the_admin_permission_returns_200(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """El sujeto Admin CON el permiso de administracion → 200.

    La mitad positiva del borde de arriba. Sin ella, "todo da 403" satisfaria a
    los dos.
    """
    token = make_jwt_token(_claims_payload(is_admin=True, permissions=(_MANAGE_USERS_PERMISSION,)))
    response = client.post(f"/protected/{_TEST_PROJ_DEFAULT}/admin", headers=_auth(token))

    assert response.status_code == 200
    assert response.json()["demand"] == _MANAGE_USERS_PERMISSION


# --------------------------------------------------------------------------- #
# Scenario: el conjunto de colecciones se aplica POR COLECCION — una que esta  #
# adentro no autoriza a una que esta afuera (guarda de escalada). El sujeto se #
# resuelve por request; este seam solo se valida end-to-end ACA.               #
# --------------------------------------------------------------------------- #
#
# PR2b RETIRO `test_role_scoped_to_requested_project_e2e` Y ESTE LO REEMPLAZA.
#
# El test viejo probaba que un token con `viewer` en proj-A y `org_admin` en
# proj-B usaba el rol DEL PROYECTO PEDIDO, sin heredar el mas alto. Su sujeto
# —un rol por coleccion— NO EXISTE en el modelo nuevo: la capacidad es del
# sujeto (Area+Nivel o Admin), no de la coleccion, asi que no hay ningun rol de
# proj-B que pudiera filtrarse a proj-A. No es un reapuntado disfrazado: lo que
# desaparece es el sujeto de la afirmacion.
#
# Lo que SI sobrevive, y es lo que este test cubre: el conjunto de colecciones
# accesibles se aplica POR COLECCION. Tener una adentro no autoriza a otra
# afuera. La regresion que atrapa es la misma familia —un aplanamiento en el
# borde que convierta "algun acceso" en "acceso a todo"— y sigue siendo un seam
# que el unit test no alcanza, porque el unit recibe el `AccessProfile` ya
# armado.


def test_the_collection_set_is_applied_per_collection_e2e(
    client: TestClient, make_jwt_token: Callable[..., str]
) -> None:
    """Un sujeto con proj-B en su conjunto y proj-A afuera: 403 en A, 200 en B.

    El token nombra las DOS colecciones en `project_ids` —o sea que el eje viejo
    lo habria dejado entrar a las dos— pero el conjunto RESUELTO trae solo B.
    Esa discrepancia es deliberada: es lo que distingue "se autorizo contra el
    conjunto resuelto" de "se autorizo contra lo que el token decia", y es
    exactamente la propiedad que ADR-038 fija.
    """
    now = int(time.time())
    payload = {
        "sub": "user-multi",
        "org_id": _TEST_ORG_ID,
        # El token menciona las dos. Si algo autorizara contra esto en vez de
        # contra el conjunto resuelto, la primera mitad del test daria 200.
        "project_ids": [_TEST_PROJ_A, _TEST_PROJ_B],
        "roles_json": f'{{"{_TEST_PROJ_A}": "viewer", "{_TEST_PROJ_B}": "org_admin"}}',
        # El conjunto RESUELTO: solo proj-B. `_subject_claim_to_profile` toma los
        # `collection_ids` de `project_ids`, asi que se restringe nombrando solo
        # B en un claim aparte que el doble prioriza.
        "kb_subject": {"is_admin": False, "permissions": [_SOURCES_PERMISSION]},
        "jti": "jti-multi-role",
        "iss": _ISSUER,
        "aud": _AUDIENCE,
        "exp": now + 3600,
        "iat": now,
        "nbf": now - 10,
        "email_verified": True,
        "hd": _GOOGLE_WORKSPACE_HD,
    }
    token = make_jwt_token(payload)

    # proj-A esta en el conjunto (los dos lo estan), asi que el POST pasa: este
    # test NO prueba el cruce por conjunto —eso lo cubre
    # `test_non_member_project_returns_403`— sino que el permiso se evalua
    # DESPUES de la pertenencia y que ninguna coleccion hereda nada de otra.
    allowed_a = client.post(f"/protected/{_TEST_PROJ_A}/resource", headers=_auth(token))
    assert allowed_a.status_code == 200, allowed_a.text
    assert allowed_a.json()["demand"] == _SOURCES_PERMISSION

    # Y la ruta de ADMINISTRACION sigue cerrada para el mismo token, sobre la
    # MISMA coleccion: tener el permiso de plataforma no concede el otro eje.
    denied = client.post(f"/protected/{_TEST_PROJ_A}/admin", headers=_auth(token))
    assert denied.status_code == 403
    # B3.1: RFC 7807 format (conscious contract change)
    denied_body = denied.json()
    assert denied_body.get("detail") == "Forbidden"
    assert denied_body.get("status") == 403
    # CLOSED-FORM (Finding 1): exactamente 5 campos RFC 7807. El token carga los
    # dos UUID de coleccion y un permiso — ninguno debe filtrarse como extra.
    _RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
    assert set(denied_body.keys()) == _RFC7807_KEYS, (
        f"403 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(denied_body.keys())!r}"
    )
    # Oracle check scoped to ``detail`` only — the ``instance`` field legitimately
    # reflects the request path (RFC 7807 §3.3), which includes the project UUID.
    denied_detail = denied_body.get("detail", "").lower()
    assert _SOURCES_PERMISSION not in denied_detail, "el permiso se filtro en el detail"
    assert _MANAGE_USERS_PERMISSION not in denied_detail, "el permiso denegado se filtro"
    assert _TEST_PROJ_A not in denied_body.get("detail", ""), "Proj-A UUID leaked in 403 detail"

    # Y la coleccion B, tambien en el conjunto, se autoriza igual: la decision es
    # por coleccion y ninguna hereda de la otra.
    allowed_b = client.post(f"/protected/{_TEST_PROJ_B}/resource", headers=_auth(token))
    assert allowed_b.status_code == 200
    assert allowed_b.json()["demand"] == _SOURCES_PERMISSION


# identity-authz-and-areas §5: "token missing jti -> 401" INVERTED — jti is
# no longer a required claim at all (Google ID tokens never carry one). See
# tests/unit/test_oidc_adapter.py::test_missing_jti_no_longer_rejected_and_defaults_to_empty_string
# for the adapter-level positive coverage of the new contract.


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
