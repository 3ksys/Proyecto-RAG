"""Shared pytest fixtures for the Mobeats KB test suite.

Scaffolding — NOT production code, NOT a RED→GREEN cycle.

Fixtures provided:

--- B2 auth/RBAC fixtures ---
- ``rsa_keypair``      (session-scoped) — a freshly generated RSA-2048 keypair.
- ``make_jwt_token``   — factory that signs arbitrary JWTs (valid *and* malicious:
  ``alg=none``, ``HS256``, expired ``exp``, future ``nbf``, wrong ``aud``/``iss``,
  signed with another key).
- ``fake_jwks``        — serves the public key as a JWKS document at a given
  ``jwks_uri`` via ``pytest-httpx`` (no real network).

--- B3.5 storage fixtures (Fase 0.3 scaffolding) ---
- ``minio_container``  (session-scoped) — starts a real MinIO container via
  testcontainers, waits for the health endpoint /minio/health/live, creates the
  bucket mobeats-kb-raw, and exposes the endpoint URL + credentials for tests.
  Requires a running Docker daemon; skips cleanly if unavailable.
  TESTCONTAINERS_RYUK_DISABLED=true (gotcha Windows).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from collections.abc import Callable, Iterator
from typing import Any, NamedTuple
from unittest.mock import AsyncMock

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt

# Import de nivel módulo a propósito: _FakeLLM hereda de LLMPort, así que hace falta al
# definir la clase. Es seguro — ports/llm_port.py solo importa stdlib, no construye
# Settings() ni toca env vars (que es lo que obliga al resto de los imports de
# mobeats_kb en este archivo a ser lazy).
from mobeats_kb.ports.auth_port import AuthPort, Claims
from mobeats_kb.ports.llm_port import LLMPort
from tests.support.integration_gate import (
    format_skip_summary,
    integration_gate_failure,
    is_gate_exempt,
    is_integration_node,
    strict_integration_enabled,
)
from tests.support.opensearch_endpoint import opensearch_endpoint
from tests.support.s3_endpoint import s3_endpoint

# ingest-xlsx-source-type (design.md D5 STANDING CONDITION): NO
# `OPENPYXL_LXML` forcing needed here. `openpyxl/xml/functions.py` imports
# `iterparse` from stdlib `xml.etree.ElementTree` OUTSIDE the `if LXML:`
# branch, then substitutes `defusedxml.ElementTree.iterparse` (same stdlib
# function under the hood) — `lxml` supplies only `Element`/`fromstring`/
# `tostring`/etc., never `iterparse`. Both the shared-strings and row-
# streaming paths use `iterparse` exclusively, so the streaming backend is
# stdlib ElementTree regardless of `openpyxl.LXML` (already `True` here —
# `lxml` is a transitive dependency of `python-docx`). Re-measured live in
# THIS environment with `lxml` importable: every cap coefficient reproduced
# within noise (reference/measurements.md APPENDIX M7). An earlier revision
# forced `OPENPYXL_LXML=False` before this was known — removed as a no-op
# (see xlsx_parser.py's module docstring for the full mechanism and
# `tests/unit/test_xlsx_bounds.py`'s backend-guard test for the actual
# runtime assertion, which checks the node type `iterparse` yields).

DEFAULT_KID = "test-key"
DEFAULT_JWKS_URI = "https://idp.test/realms/mobeats/protocol/openid-connect/certs"


class RSAKeyPair(NamedTuple):
    """A test RSA keypair with PEM-encoded private/public material."""

    private_pem: str
    public_pem: str
    private_key: rsa.RSAPrivateKey
    public_key: rsa.RSAPublicKey


def _b64url_uint(value: int) -> str:
    """Encode an integer as a base64url string (JWK ``n``/``e`` format)."""
    length = (value.bit_length() + 7) // 8
    raw = value.to_bytes(length, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _public_jwk(public_key: rsa.RSAPublicKey, kid: str) -> dict[str, str]:
    """Build a single RSA JWK entry from a public key."""
    numbers = public_key.public_numbers()
    return {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _b64url_uint(numbers.n),
        "e": _b64url_uint(numbers.e),
    }


@pytest.fixture(scope="session")
def rsa_keypair() -> RSAKeyPair:
    """Generate a session-scoped RSA-2048 keypair for signing test JWTs."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return RSAKeyPair(
        private_pem=private_pem,
        public_pem=public_pem,
        private_key=private_key,
        public_key=public_key,
    )


@pytest.fixture
def make_jwt_token(rsa_keypair: RSAKeyPair) -> Callable[..., str]:
    """Return a factory that signs JWTs with arbitrary claims and headers.

    The factory forges both valid and malicious tokens:
        - ``alg="none"``  → unsigned token (algorithm-confusion attack vector).
        - ``alg="HS256"`` → symmetric, signed with ``key`` as the HMAC secret.
        - ``key=<other>`` → signed with a different key (invalid signature).
        - any ``exp``/``nbf``/``aud``/``iss`` in ``claims``.

    Args (of the returned factory):
        claims: the JWT payload (any keys — ``org_id``, ``project_ids``, ``roles``,
            ``jti``, ``exp``, ``iss``, ``aud``, ``nbf``, ...).
        alg: signing algorithm header (default ``"RS256"``).
        key: signing key. Defaults to the test RSA private key (PEM). For ``HS256``
            pass an HMAC secret; for an invalid signature pass another RSA private PEM.
        kid: ``kid`` header (default ``"test-key"``).
    """

    def _make(
        claims: dict[str, Any],
        alg: str = "RS256",
        key: str | None = None,
        kid: str | None = DEFAULT_KID,
    ) -> str:
        headers: dict[str, Any] = {}
        if kid is not None:
            headers["kid"] = kid

        if alg == "none":
            # python-jose does not sign "none"; encode the unsecured JWS manually.
            header = {"alg": "none", "typ": "JWT", **headers}
            segments = [
                base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"="),
                base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"="),
                b"",  # empty signature
            ]
            return b".".join(segments).decode("ascii")

        signing_key = key if key is not None else rsa_keypair.private_pem
        return jwt.encode(claims, signing_key, algorithm=alg, headers=headers)

    return _make


@pytest.fixture
def forge_hs256_confusion() -> Callable[..., str]:
    """Return a factory for the classic algorithm-confusion token.

    HS256 over the signing input, keyed by the VERIFIER'S PUBLIC KEY bytes. The
    public key is not secret, so an adapter that accepted HS256 could have a valid
    token minted for any subject by anyone who can read its JWKS.

    ``jose.jwt.encode`` REFUSES to sign HS256 with an asymmetric PEM (it guards
    against exactly this), so ``make_jwt_token`` cannot produce it and the JWS has
    to be hand-crafted — which is what a real attacker does anyway.

    Lives here, not in a test module, because TWO adapters need it
    (``OIDCAuthAdapter`` for Google ID tokens and ``RS256SessionTokenAdapter`` for
    the app's own session token) and a security helper that exists in two verbatim
    copies is the duplication the 4R readability lens already flagged once in this
    suite (finding #13, ``tests/unit/helpers/tsxScan.ts``).

    Args (of the returned factory):
        claims: the JWT payload.
        hmac_secret: the string used as the HMAC key — pass the PUBLIC key PEM to
            build the attack.
        kid: ``kid`` header, or ``None`` to omit it (adapters that resolve keys by
            ``kid`` need one; adapters with a single configured key do not).
    """

    def _forge(claims: dict[str, Any], hmac_secret: str, kid: str | None = DEFAULT_KID) -> str:
        header: dict[str, Any] = {"alg": "HS256", "typ": "JWT"}
        if kid is not None:
            header["kid"] = kid

        def b64url_json(obj: dict[str, Any]) -> bytes:
            return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=")

        signing_input = b64url_json(header) + b"." + b64url_json(claims)
        sig = hmac.new(hmac_secret.encode(), signing_input, hashlib.sha256).digest()
        return (signing_input + b"." + base64.urlsafe_b64encode(sig).rstrip(b"=")).decode("ascii")

    return _forge


@pytest.fixture
def fake_jwks(
    rsa_keypair: RSAKeyPair,
    httpx_mock: Any,
) -> dict[str, Any]:
    """Serve the test public key as a JWKS document at ``DEFAULT_JWKS_URI``.

    Intercepts the adapter's JWKS download via ``pytest-httpx`` (no real network).
    Returns the JWKS dict so tests can inspect or extend it.
    """
    jwks = {"keys": [_public_jwk(rsa_keypair.public_key, DEFAULT_KID)]}
    httpx_mock.add_response(url=DEFAULT_JWKS_URI, json=jwks)
    return jwks


# =============================================================================
# web-source-upload-and-delete (MF-11) — shared Claims/AuthPort test factories.
#
# WHY: no Claims/TestClient factory lived in conftest.py before this — the
# THREE in-file copies (tests/integration/test_api_endpoints.py:72/222,
# tests/unit/test_list_sources_endpoint.py:49/67,
# tests/integration/test_upload_source_endpoint.py:190/202) cover only
# 401/403/415/422 shape cases, and none of them exercise a project_manager or
# org_admin role over the wire against api/main.py (the only project_manager
# coverage, tests/integration/test_auth_e2e.py, runs against a SYNTHETIC
# FastAPI app). Promoted here as PLAIN FUNCTIONS (not fixtures — org_id/
# project_ids are per-suite constants the existing in-file copies default
# internally; a shared conftest fixture cannot guess those), additive: the
# in-file copies stay unchanged, de-duplicating them is a separate refactor.
# =============================================================================


def make_claims(
    org_id: str,
    project_ids: tuple[str, ...],
    *,
    roles: dict[str, str] | None = None,
    sub: str = "user-1",
    jti: str = "jti-1",
    exp: int = 9_999_999_999,
) -> Claims:
    """Build a verified ``Claims`` value object for tests (no JWT involved).

    ``org_id``/``project_ids`` are REQUIRED (no module-level default) — unlike
    the in-file ``_make_claims`` copies, this shared factory has no single
    suite's constants to fall back to.
    """
    return Claims(
        sub=sub,
        org_id=org_id,
        project_ids=project_ids,
        roles=roles if roles is not None else {},
        jti=jti,
        exp=exp,
    )


def make_auth_override(claims: Claims | None) -> AsyncMock:
    """Return an ``AsyncMock(spec=AuthPort)`` for ``app.dependency_overrides[get_auth_port]``.

    ``claims=None`` -> ``verify_token`` raises ``AuthError`` (simulates no/invalid
    token -> 401). Otherwise ``verify_token`` returns ``claims`` unconditionally
    (the bearer token string itself is never inspected — same contract as every
    in-file ``_make_auth_mock`` copy this promotes).
    """
    mock = AsyncMock(spec=AuthPort)
    if claims is not None:
        mock.verify_token.return_value = claims
    else:
        from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthError

        mock.verify_token.side_effect = AuthError("no token")
    return mock


def _subject_claim_to_profile(subject: Any, collection_ids: tuple[str, ...]) -> Any:
    """Traducir el claim de TEST ``kb_subject`` a un ``AccessProfile``.

    ``kb_subject`` es ``{"is_admin": bool, "permissions": [str, ...]}``. No
    pertenece a ningun contrato de IdP: existe para que un test e2e que cruza el
    token por la red pueda declarar el sujeto del modelo NUEVO, en vez de
    heredarlo de la traduccion del rol retirado.

    Los permisos se reparten por EJE segun ``is_admin`` en vez de aceptar dos
    listas: la disyuncion de sujetos ya prohibe que un sujeto tenga los dos, asi
    que dos listas harian expresable un estado que el modelo rechaza, y un test
    escrito contra ese estado probaria algo que no puede pasar.
    """
    if subject is None:
        return None
    from mobeats_kb.ports.identity_port import AccessProfile

    is_admin = bool(subject.get("is_admin", False))
    permissions = tuple(str(k) for k in (subject.get("permissions") or ()))
    return AccessProfile(
        is_admin=is_admin,
        collection_ids=collection_ids,
        platform_permissions=() if is_admin else permissions,
        admin_permissions=permissions if is_admin else (),
    )


def _legacy_access_profile(claims: Any) -> Any:
    """Traducir los ejes VIEJOS de un `Claims` de test al `AccessProfile` nuevo.

    POR QUE EXISTE, Y POR QUE ES UN DOBLE Y NO UNA REGLA
    -----------------------------------------------------
    PR2b movio la decision de autorizacion de `claims.project_ids`/`claims.roles`
    (el enum `Role`) al `AccessProfile` que se resuelve en Postgres por request.
    Decenas de tests anteriores a este cambio —uploads, sources, validate,
    query, formats— hornean `project_ids`/`roles` en el `Claims` que le dan a
    `verify_token` y esperan que eso alcance para autorizar. Sin esta
    traduccion, TODOS devuelven 403 y el diff de 2b.1 se vuelve ilegible:
    cientos de ediciones mecanicas tapando las pocas que importan.

    La traduccion, y su justificacion caso por caso:

    - `collection_ids = claims.project_ids`. Es la equivalencia exacta: el
      conjunto que el token decia que el llamante podia ver.
    - la escalera vieja se traduce por TRAMO, no por rol, porque lo que un test
      elegia al elegir un rol era su TRAMO de capacidad:
        * `org_admin` (el unico con `Action.ADMIN`) -> el sujeto **Admin**, con
          sus 6 permisos de administracion y CERO de plataforma (ejes disjuntos);
        * `analyst`/`qa`/`project_manager` (tenian `Action.WRITE`) -> un
          **Miembro** con sus 5 permisos de plataforma;
        * `viewer`, `none` o sin entrada (solo `Action.READ`) -> un **Miembro sin
          ningun permiso**.
      Ese ultimo tramo es el que hace que los tests de "un rol insuficiente
      recibe 403" sigan probando lo que su nombre dice. Traducirlo al conjunto
      completo los habria vuelto 200 — verdes por accidente y afirmando lo
      contrario.
    - `project_manager` PIERDE el borrado de fuentes, y es correcto: ese endpoint
      ahora exige el sujeto Admin (hueco declarado), asi que los tests que lo
      ejercitaban pasan a usar `org_admin`. Es la unica perdida de capacidad de
      la traduccion y esta dicha, no escondida.

    ESTE HELPER ES DEUDA CON FECHA. Vive mientras queden tests que hornean los
    ejes viejos; cuando el ultimo se reescriba, se borra junto con
    `Claims.project_ids`/`Claims.roles`.
    """
    from mobeats_kb.domain.value_objects.access import (
        ADMIN_PERMISSION_KEYS,
        PLATFORM_PERMISSION_KEYS,
    )
    from mobeats_kb.ports.identity_port import AccessProfile

    explicit = getattr(claims, "kb_access", None)
    if explicit is not None:
        # Un test que quiere ejercitar el modelo NUEVO declara su sujeto y sus
        # permisos exactos. Tiene prioridad sobre la traduccion del rol: la
        # traduccion existe para no editar decenas de tests viejos, no para
        # ganarle a uno que dice explicitamente que quiere probar.
        return explicit
    roles = {str(v) for v in (getattr(claims, "roles", None) or {}).values()}
    collection_ids = tuple(getattr(claims, "project_ids", ()) or ())
    if "org_admin" in roles:
        # El tier mas alto era el unico que tenia `Action.ADMIN`, o sea el unico
        # que podia hacer lo que hoy exige el sujeto Admin. Su traduccion es el
        # sujeto Admin, y NO lleva permisos de plataforma (ejes disjuntos).
        return AccessProfile(
            is_admin=True,
            collection_ids=collection_ids,
            admin_permissions=ADMIN_PERMISSION_KEYS,
        )
    if roles & {"analyst", "qa", "project_manager"}:
        # Los tres tiers intermedios tenian `Action.WRITE`, o sea capacidad de
        # ejercer algo. Su traduccion es un Miembro con sus 5 permisos.
        return AccessProfile(
            is_admin=False,
            collection_ids=collection_ids,
            platform_permissions=PLATFORM_PERMISSION_KEYS,
        )
    # `viewer`, `none`, o sin entrada: podia LEER y nada mas. Su traduccion es un
    # Miembro con el conjunto de contenido y CERO permisos de plataforma, que es
    # lo que mantiene verdes los tests de "un rol insuficiente recibe 403" — con
    # el conjunto completo se volverian 200 y probarian lo contrario de su
    # nombre.
    return AccessProfile(is_admin=False, collection_ids=collection_ids)


class _PassthroughIdentityResolver:
    """Default ``get_identity_resolver`` override for pre-existing tests.

    identity-authz-and-areas inserted a SECOND dependency into
    ``get_current_claims`` (``api/middleware/auth.py``): after
    ``auth.verify_token``, it now calls ``identity_resolver.resolve(...)`` and
    OVERWRITES ``org_id``/``project_ids``/``roles`` with whatever that returns.
    Every test written before this change that overrides ONLY
    ``get_auth_port`` (dozens, across capabilities this change never touches —
    uploads, sources, validate, query) baked the final ``org_id``/
    ``project_ids``/``roles`` directly into the ``Claims`` it hands
    ``verify_token``, expecting them to reach the handler unchanged.

    This passthrough keeps that expectation true WITHOUT editing every one of
    those files: it reads whatever ``get_auth_port`` is CURRENTLY overridden
    to on the given app and echoes ITS configured ``verify_token.return_value``
    back as a ``ResolvedIdentity`` — WITHOUT calling ``verify_token`` again.
    Calling it a second time would be observable (some tests assert
    ``verify_token.assert_awaited_once_with(...)``) and wrong for a mock whose
    behaviour is a queued ``side_effect`` rather than a fixed return value.

    A test that cares about REAL identity-resolution behaviour (this change's
    own tests) overrides ``get_identity_resolver`` itself — a later
    ``dependency_overrides[...]  =`` assignment always wins, dict semantics —
    so this default never shadows an intentional override.
    """

    def __init__(self, app: Any) -> None:
        self._app = app

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> Any:
        del email, sub, iat, raw  # echoed from the mocked AuthPort instead, see below
        from mobeats_kb.api.dependencies import get_auth_port
        from mobeats_kb.ports.identity_port import IdentityResolutionError, ResolvedIdentity

        auth_factory = self._app.dependency_overrides.get(get_auth_port)
        if auth_factory is None:
            raise IdentityResolutionError(
                "no get_auth_port override configured — _PassthroughIdentityResolver "
                "has nothing to echo. Override get_identity_resolver explicitly for "
                "this test instead."
            )
        auth = auth_factory()
        verify_token_mock = getattr(auth, "verify_token", None)
        if verify_token_mock is not None and hasattr(verify_token_mock, "return_value"):
            # A Mock/AsyncMock — read the configured value WITHOUT calling it
            # again (see class docstring for why).
            claims = verify_token_mock.return_value
            if claims is None:
                raise IdentityResolutionError(
                    "get_auth_port's verify_token has no configured return_value to "
                    "echo (e.g. it only has a side_effect) — override "
                    "get_identity_resolver explicitly for this test instead."
                )
        else:
            # A plain duck-typed AuthPort implementation (not a Mock — no
            # `.return_value` attribute at all — a duck-typed AuthPort with no
            # Mock machinery at all). There is no call-count assertion possible
            # against a plain object, so calling it again is safe.
            claims = await auth.verify_token("unused-by-passthrough-duck-types")
        return ResolvedIdentity(
            user_id=claims.sub,
            org_id=claims.org_id,
            status="active",
            project_ids=claims.project_ids,
            roles=claims.roles,
            # Echo the token's own email when it has one (this double exists to pass
            # the token straight through), otherwise a marker. `.invalid` is RFC 2606
            # reserved, so it is unmistakable if it ever reaches an assertion.
            email=str((getattr(claims, "raw", None) or {}).get("email", ""))
            or "passthrough@test.invalid",
            # Same echo-or-marker shape as `email` just above.
            display_name=str((getattr(claims, "raw", None) or {}).get("name", ""))
            or "Passthrough User",
            # PR2b: los 13 endpoints autorizan contra esto, no contra
            # project_ids/roles. Ver `_legacy_access_profile`.
            access=_legacy_access_profile(claims),
        )


class _LegacyTokenIdentityResolver:
    """Echoes ``org_id``/``project_ids``/``roles_json`` straight from ``raw``.

    ONLY for the two tests that drive the REAL ``OIDCAuthAdapter`` end to end
    (``test_auth_e2e.py``, ``test_auth_http_flow.py``) — those predate
    identity-authz-and-areas and exist to prove AUTHENTICATION (signature,
    JWKS rotation, revocation) and the ``RbacService`` wiring, not database
    identity resolution (its own capability, with its own suite). Because
    they use the real adapter (not a mock), ``_PassthroughIdentityResolver``
    cannot help — there is no mocked ``verify_token`` to call a second time.
    This reads the SAME org_id/project_ids/roles_json the token already
    carried (via the ``raw`` parameter — see ``ports/identity_port.py``),
    which is exactly what ``get_current_claims`` did before this change.
    """

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> Any:
        import json

        from mobeats_kb.ports.identity_port import ResolvedIdentity

        del iat
        payload = raw or {}
        raw_project_ids = payload.get("project_ids") or []
        if isinstance(raw_project_ids, str):
            raw_project_ids = [raw_project_ids]
        roles = json.loads(payload.get("roles_json") or "{}")
        return ResolvedIdentity(
            user_id=sub,
            org_id=str(payload.get("org_id", "")),
            status="active",
            project_ids=tuple(str(p) for p in raw_project_ids),
            roles={str(k): str(v) for k, v in roles.items()},
            # This double reads everything from the token, so the email it was
            # called with is the right answer here too.
            email=email or "legacy@test.invalid",
            display_name=str(payload.get("name", "")) or "Legacy User",
            access=_legacy_access_profile(
                type(
                    "_TokenClaims",
                    (),
                    {
                        "project_ids": tuple(str(p) for p in raw_project_ids),
                        "roles": {str(k): str(v) for k, v in roles.items()},
                        # `kb_subject` es un claim de TEST, no del contrato de
                        # ningun IdP: lo pone `_claims_payload` cuando el test
                        # quiere declarar el sujeto del modelo nuevo en vez de
                        # heredar la traduccion del rol retirado.
                        "kb_access": _subject_claim_to_profile(
                            payload.get("kb_subject"),
                            tuple(str(p) for p in raw_project_ids),
                        ),
                    },
                )()
            ),
        )


def make_legacy_token_identity_override() -> Callable[[], _LegacyTokenIdentityResolver]:
    """Factory for the real-adapter e2e tests — see ``_LegacyTokenIdentityResolver``."""
    return lambda: _LegacyTokenIdentityResolver()


def make_identity_override(app: Any) -> Callable[[], _PassthroughIdentityResolver]:
    """Factory for ``app.dependency_overrides[get_identity_resolver]`` — see above.

    Use in any test that builds its OWN ad hoc ``FastAPI()`` instance (the
    shared ``mobeats_kb.api.main.app`` gets this wired automatically by the
    autouse fixture below)::

        test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    """
    return lambda: _PassthroughIdentityResolver(app)


class _DependencyOverridesKeepingDefault(dict):  # type: ignore[type-arg]
    """A ``dict`` whose ``clear()`` re-inserts one default entry.

    WHY THIS EXISTS: many existing test files define their own ``_cleanup()``
    helper that calls ``app.dependency_overrides.clear()`` BETWEEN two
    ``TestClient`` requests within the SAME test function (build client #1,
    request, ``_cleanup()``, build client #2 with fresh overrides, request
    again). A plain ``dependency_overrides[get_identity_resolver] = ...`` set
    once before the test body runs would be WIPED by that first
    ``_cleanup()`` call and never restored for the second request — exactly
    the failure this class prevents, without editing every one of those
    ``_cleanup()`` copies.
    """

    def __init__(self, default_key: Any, default_factory: Any) -> None:
        super().__init__()
        self._default_key = default_key
        self._default_factory = default_factory
        self[default_key] = default_factory

    def clear(self) -> None:
        super().clear()
        self[self._default_key] = self._default_factory


@pytest.fixture(autouse=True)
def _default_identity_resolver_override_on_shared_app() -> Iterator[None]:
    """Wire the passthrough identity resolver onto the SHARED app by default.

    Only affects ``mobeats_kb.api.main.app`` (the singleton every
    ``from mobeats_kb.api.main import app`` test imports) — tests that build
    their own ``FastAPI()`` instance must call ``make_identity_override``
    themselves (see its docstring). The app's ``dependency_overrides`` dict
    is temporarily swapped for a ``_DependencyOverridesKeepingDefault``
    (see above) so the default survives any ``.clear()`` call inside the
    test body, then restored to the original plain dict afterward so
    overrides never leak between tests.
    """
    from mobeats_kb.api.dependencies import get_identity_resolver
    from mobeats_kb.api.main import app as shared_app

    original_overrides = shared_app.dependency_overrides
    shared_app.dependency_overrides = _DependencyOverridesKeepingDefault(
        get_identity_resolver, make_identity_override(shared_app)
    )
    shared_app.dependency_overrides.update(original_overrides)
    yield
    shared_app.dependency_overrides = original_overrides


# =============================================================================
# B3.5 MinIO fixture (ANDAMIAJE, NOT RED→GREEN)
# =============================================================================

_MINIO_IMAGE = "minio/minio"


@pytest.fixture(scope="session")
def minio_container() -> Iterator[dict[str, Any]]:
    """Provide a real MinIO with the raw bucket created.

    Yields {"endpoint_url", "access_key", "secret_key", "bucket_raw"}.

    MinIO comes from a testcontainer locally, or from ``KB_TEST_S3_ENDPOINT_URL``
    when CI provides one (the K8s-executor runner has no Docker daemon). The name
    is kept as ``minio_container`` so the consuming tests read unchanged.
    """
    with s3_endpoint(image=_MINIO_IMAGE) as payload:
        yield payload


# =============================================================================
# B4.5 OpenSearch fixture (ANDAMIAJE, NOT RED→GREEN)
# =============================================================================

_OPENSEARCH_IMAGE = "opensearchproject/opensearch:2.13.0"


@pytest.fixture(scope="session")
def opensearch_container() -> Iterator[dict[str, Any]]:
    """Provide a real OpenSearch for the BM25 tests. Yields {"url": ...}.

    Comes from a testcontainer locally, or from ``KB_TEST_OPENSEARCH_URL`` when CI
    provides one (the K8s-executor runner has no Docker daemon). The name is kept as
    ``opensearch_container`` so the consuming tests read unchanged.
    """
    with opensearch_endpoint(image=_OPENSEARCH_IMAGE) as payload:
        yield payload


# =============================================================================
# B4.2/B4.6 Ollama fake helper (Fase 0.4 — ANDAMIAJE)
# =============================================================================


@pytest.fixture
def ollama_embed_response() -> Callable[..., dict[str, Any]]:
    """Factory for a canonical Ollama POST /api/embed response (D3 contract).

    Returns ``_make(n_inputs=1, dim=1024) -> {"embeddings": [[float]*dim]*n_inputs}``.
    Use with pytest-httpx (``httpx_mock.add_response(json=...)``) to fake Ollama in
    the adapter unit tests, or as the body of a minimal HTTP stub for the E2E.

    The ``embeddings`` key is PLURAL (array-of-arrays) per D3 — NOT ``embedding``
    singular (that is the legacy /api/embeddings shape and MUST NOT be used).
    """

    def _make(n_inputs: int = 1, dim: int = 1024) -> dict[str, Any]:
        return {"embeddings": [[0.1] * dim for _ in range(n_inputs)]}

    return _make


# =============================================================================
# B5.1 — Ensure ANTHROPIC_API_KEY is always set in the test environment.
# This prevents ValidationError from the required Settings.anthropic_api_key
# field in tests that instantiate Settings() without the env var (e.g. B4 settings
# tests). The test_settings_llm tests that verify "raises on missing" use
# monkeypatch.delenv("ANTHROPIC_API_KEY") to temporarily unset it.
# =============================================================================


def pytest_configure(config: pytest.Config) -> None:
    """Set ANTHROPIC_API_KEY in os.environ BEFORE any fixture runs (the earliest hook).

    Settings.anthropic_api_key (B5.1) is REQUIRED (no default). Integration fixtures
    (e.g. pg_container, scope="module") run `alembic upgrade head` in a SUBPROCESS that
    inherits os.environ — and alembic's env.py builds Settings() at import time. A
    function-scoped autouse fixture runs AFTER the module-scoped container fixture, so
    its monkeypatch is NOT yet in os.environ when the subprocess starts → ValidationError
    breaks ALL integration suites (B2-B5). Setting it here guarantees the subprocess
    inherits the key. (Regression caught by the B5 F1/F2 adversarial review.)
    """
    os.environ.setdefault("ANTHROPIC_API_KEY", "sk-test-dummy")
    # Same reasoning, same hook, for IDENTITY_DATABASE_URL: `Settings` now REJECTS
    # an empty value (design §8 R3 — the `mobeats_identity` role is on the hot
    # path of every protected request, so a silent fallback DSN was the defect).
    # `alembic/env.py` builds the whole Settings object at import time and runs in
    # a SUBPROCESS that inherits os.environ, so a function-scoped fixture would be
    # too late for module-scoped container fixtures. Tests that need a REAL
    # identity DSN (test_identity_provisioning) overwrite this with their
    # container's URL; tests that only need Settings to construct never connect.
    os.environ.setdefault(
        "IDENTITY_DATABASE_URL",
        "postgresql+asyncpg://mobeats_identity:mobeats_identity_dev@localhost:5432/mobeats_kb",
    )


@pytest.fixture(autouse=True)
def _set_anthropic_api_key_for_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set a dummy ANTHROPIC_API_KEY env var for all tests.

    This is a test-environment concern only — production provides the real key
    via the K8s Secret mobeats-kb-anthropic-secret. The dummy value here prevents
    ValidationError in tests that construct Settings() without the field.
    """
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-dummy")
    # Also clear the lru_cache so subsequent Settings() calls see the new env var.
    from mobeats_kb.api.settings import get_settings

    get_settings.cache_clear()
    yield  # type: ignore[misc]
    # Cleanup: clear cache again so the next test gets a fresh Settings().
    get_settings.cache_clear()


# =============================================================================
# B5.0 Fake LLM — ANDAMIAJE (duck-types LLMPort: generate/stream/generate_tool)
# =============================================================================


class _FakeLLM(LLMPort):
    """Configurable LLMPort test double — no anthropic SDK, no network.

    Implements the LLMPort surface that B5 nodes use: generate(), generate_with_usage(),
    stream() and generate_tool() (the latter is added to the LLMPort ABC in B5.1).
    Records each call in .calls so graph/node tests can assert call order and arguments.
    The ClaudeAdapter UNIT tests mock the anthropic SDK directly; this fake is for the
    rag/ graph layer (nodes depend on the port surface, not on the concrete adapter).

    HEREDA de LLMPort a propósito. Antes era duck-typed y eso costó caro: cuando el
    puerto ganó `generate_with_usage`, el fake no se enteró y 7 tests de integración
    quedaron rotos sin que nadie lo viera. Heredando, Python exige los métodos
    abstractos al instanciar y los concretos llegan gratis — el drift deja de ser
    posible en vez de depender de que alguien corra un test.

    OJO con las firmas: el default del puerto llama
    `self.generate(system, messages, max_tokens, temperature)` POSICIONALMENTE, así que
    `generate` no puede declararse `(self, system, messages, **kwargs)`.
    """

    def __init__(
        self,
        *,
        generate_return: str = "respuesta de prueba",
        tool_return: dict[str, Any] | None = None,
    ) -> None:
        self._generate_return = generate_return
        self._tool_return = tool_return if tool_return is not None else {}
        self.calls: list[tuple[str, Any, Any]] = []

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        self.calls.append(("generate", system, messages))
        return self._generate_return

    async def generate_with_usage(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> Any:
        """Usage-aware variant — what the generator node (B8-usage) actually calls.

        Mirrors LLMPort's DEFAULT implementation: same text as generate(), wrapped in
        an LLMResult with NO usage metadata. A fake must not invent token counts, and
        leaving them None keeps the generator on its deterministic no-usage branch
        (it only emits "usage" when input_tokens is not None).

        Does NOT delegate to self.generate(): that would append a phantom "generate"
        entry to .calls and silently break call-order assertions.

        Local import (same style as the other duck-typed fakes) to keep this module's
        import graph free of mobeats_kb at collection time.
        """
        from mobeats_kb.ports.llm_port import LLMResult

        self.calls.append(("generate_with_usage", system, messages))
        return LLMResult(text=self._generate_return)

    async def stream(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
    ):
        self.calls.append(("stream", system, messages))
        for token in self._generate_return.split():
            yield token

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        self.calls.append(("generate_tool", system, messages))
        return self._tool_return


@pytest.fixture
def fake_llm() -> Callable[..., _FakeLLM]:
    """Factory of a configurable LLMPort fake for B5 node/graph/endpoint tests.

    Usage: ``llm = fake_llm(generate_return="...", tool_return={"intent": "query"})``.
    Duck-types the LLMPort surface (generate/stream/generate_tool) — no SDK, no network.
    """

    def _make(
        *,
        generate_return: str = "respuesta de prueba",
        tool_return: dict[str, Any] | None = None,
    ) -> _FakeLLM:
        return _FakeLLM(generate_return=generate_return, tool_return=tool_return)

    return _make


# =============================================================================
# Integration-coverage gate — see tests/support/integration_gate.py for the WHY.
#
# Short version: the integration fixtures skip cleanly when Docker is missing, so
# `pytest -v` exits 0 with the whole integration suite skipped. These hooks make
# that ALWAYS VISIBLE, and a HARD FAILURE when KB_REQUIRE_INTEGRATION is truthy.
# Default (env unset) = OFF → no behaviour change for local runs or today's CI.
# =============================================================================

_skipped_integration_nodes: list[str] = []


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Record integration tests reported as skipped.

    The fixtures call ``pytest.skip()`` during SETUP (not the call phase), which is
    why every report is inspected rather than only ``report.when == "call"``.
    """
    if (
        report.skipped
        and is_integration_node(report.nodeid, report.keywords)
        and not is_gate_exempt(report.keywords)
    ):
        _skipped_integration_nodes.append(report.nodeid)


def pytest_terminal_summary(
    terminalreporter: Any,
    exitstatus: int,
    config: pytest.Config,
) -> None:
    """Print the integration-coverage verdict so a skipped suite cannot pass unnoticed."""
    summary = format_skip_summary(_skipped_integration_nodes)
    if summary is None:
        return

    failure = integration_gate_failure(
        strict=strict_integration_enabled(os.environ),
        skipped=_skipped_integration_nodes,
    )
    terminalreporter.section("integration coverage", sep="=", red=failure is not None)
    terminalreporter.write_line(failure if failure is not None else summary)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Fail the session when the gate is enabled and integration tests were skipped."""
    if integration_gate_failure(
        strict=strict_integration_enabled(os.environ),
        skipped=_skipped_integration_nodes,
    ):
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
