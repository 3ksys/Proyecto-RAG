"""JWT auth middleware — FastAPI dependency (B2.4, design §3.1).

Modeled as a reusable FastAPI dependency (``get_current_claims``) rather than a
global ASGI middleware: a dependency gives per-endpoint control (public routes
like ``/health`` simply don't depend on it) and composes with the downstream
``RbacService`` (design §3.1). The flow for a protected request:

1. Extract ``Authorization: Bearer <token>``. A missing / non-Bearer / empty
   header → 401 IMMEDIATELY, WITHOUT ever calling ``AuthPort`` (the 401 is decided
   here — there is nothing to verify).
2. ``await auth.verify_token(token)`` — signature + claim contract (fail-closed)
   live in the adapter. Any failure raises ``AuthError`` (→ 401 via the exception
   handler). We deliberately do NOT wrap this in a broad ``try/except`` that could
   turn a failure into a 200 (that would be fail-OPEN — R1/R2). There is no
   blacklist step here any more: identity-authz-and-areas §5 retired the
   ``jti``-keyed Valkey blacklist (Google ID tokens carry no ``jti``) and moved
   revocation to ``users.status``/``users.tokens_valid_from``, checked in step 3.
3. Inject the verified ``Claims`` into ``request.state`` so downstream handlers and
   ``RbacService`` can read ``org_id``/``project_ids``/``roles`` without re-parsing
   the token.

Tenant GUC propagation for RLS (``SET LOCAL app.current_org_id``) is NOT done here
— it lives in the persistence layer (Fase 6, design §6.4); wiring it into the HTTP
flow is a later integration concern, intentionally out of scope for B2.4.
"""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.api.settings import get_settings
from mobeats_kb.ports.auth_port import AuthPort, Claims
from mobeats_kb.ports.identity_port import AccessProfile, IdentityResolverPort

# Every 401 from the auth layer advertises the Bearer scheme (RFC 6750).
_WWW_AUTHENTICATE = {"WWW-Authenticate": "Bearer"}
_BEARER_PREFIX = "Bearer "


def _extract_bearer(request: Request) -> str:
    """Return the bearer token, or raise 401 if the header is missing/malformed.

    Raises a bare ``HTTPException(401)`` (not an ``AuthError``) because this is a
    flow-control decision in the transport layer — the token never reached the
    verifier. The body stays generic (no leak) and carries ``WWW-Authenticate``.
    """
    header = request.headers.get("Authorization")
    if header is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers=_WWW_AUTHENTICATE,
        )
    if not header.startswith(_BEARER_PREFIX):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers=_WWW_AUTHENTICATE,
        )
    token = header[len(_BEARER_PREFIX) :].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers=_WWW_AUTHENTICATE,
        )
    return token


async def get_current_claims(
    request: Request,
    auth: AuthPort = Depends(get_auth_port),
    identity_resolver: IdentityResolverPort = Depends(get_identity_resolver),
) -> Claims:
    """Authenticate the request, resolve WHO+WHAT from Postgres, return ``Claims``.

    Use as a dependency on every protected endpoint::

        @router.get("/collections/{pid}")
        async def list(claims: Claims = Depends(get_current_claims)): ...

    identity-authz-and-areas (design §3): the token now proves ONLY "who is
    calling" — ``auth.verify_token`` still runs first and a failure there
    (bad signature, expired, wrong issuer/audience, missing required claim,
    JWKS unreachable) raises ``AuthError`` → 401, exactly as before. "Valkey
    down" is NO LONGER one of those failure modes (corrected 2026-08-25,
    READ-009): §5 of this same change retired the Valkey blacklist, so this
    path never touches Valkey. Naming a dependency the code no longer has
    sends whoever is debugging a 401 storm to the wrong service.

    What changed is what happens AFTER: instead of trusting
    the token's custom claims for ``org_id``/``project_ids``/``roles``, this
    now calls ``identity_resolver.resolve(...)`` — the exact insertion point
    design.md §3 calls out, between ``verify_token`` and
    ``request.state.claims = claims`` — to resolve those three fields from the
    database on every request. A rejection there (no such user, inactive,
    subject mismatch, stale ``iat``) raises ``IdentityResolutionError`` → 401,
    same generic body, registered in ``api/error_handlers.py``.

    ``Claims.sub`` becomes the KB's OWN user id (not the OIDC subject) —
    design §5's declared name debt; every downstream consumer
    (``set_tenant_guc``, ``RbacService``, the empty-``sub`` guard in
    ``api/dependencies/rbac.py``) keeps working unmodified because it only
    ever needed A stable per-person string, never specifically the IdP's.
    """
    token = _extract_bearer(request)
    token_claims = await auth.verify_token(token)
    iat_raw = token_claims.raw.get("iat")
    iat = int(iat_raw) if iat_raw is not None else None

    # google-idp-and-backend-session: HOW identity is resolved follows WHICH token this
    # is, and both follow the same predicate `get_auth_port` used to choose the
    # validator — so the two cannot get out of step.
    #
    # Session mode: the Bearer is a token we signed, its `sub` IS `users.id`, and it
    # carries no `email` at all (design D4), so resolving by email would look every
    # request up by an empty string.
    #
    # IdP mode: the Bearer is the IdP's ID token, whose `sub` is the IdP subject and
    # whose `email` is the lookup key — the behaviour before this change, kept so the
    # backend can ship before the five config values flip and so local Keycloak
    # development keeps working.
    #
    # TRANSITIONAL. This branch disappears when the IdP-token mode is retired; until
    # then it is one explicit branch in one place rather than a fallback, which is the
    # distinction design D6 turns on.
    if get_settings().session_auth_enabled:
        identity = await identity_resolver.resolve_by_user_id(user_id=token_claims.sub, iat=iat)
    else:
        email = str(token_claims.raw.get("email", ""))
        identity = await identity_resolver.resolve(
            email=email, sub=token_claims.sub, iat=iat, raw=token_claims.raw
        )
    claims = Claims(
        sub=identity.user_id,
        org_id=identity.org_id,
        # PR2b (2b.4): ESTOS DOS YA NO SON ENTRADA DE AUTORIZACION, Y VUELVEN A
        # SALIR DEL TOKEN.
        #
        # Salian de `identity.project_ids`/`identity.roles`, resueltos de
        # `role_grants` — la tabla que 2b.4 dropea. Lo que autoriza ahora es el
        # `AccessProfile` (`request.state.identity_access`, mas abajo), resuelto
        # en Postgres por request: ADR-038 sigue en pie y de hecho se endurece,
        # porque el eje que el token cargaba dejo de tener cualquier efecto.
        #
        # Se conservan como PASSTHROUGH del token en vez de vaciarse a `()`/`{}`
        # por dos razones. La primera es honesta: `()` seria una AFIRMACION
        # ("esta persona no es miembro de nada") y el passthrough no afirma nada
        # mas que "esto decia el token". La segunda es de alcance: varios tests
        # de AUTENTICACION —que es lo que sigue existiendo— asertan que los
        # custom claims cruzan el borde intactos, y retirar los campos del
        # dataclass es un barrido de 29 archivos que enterraria este cambio.
        #
        # Lo que impide que alguien vuelva a autorizar con ellos NO es este
        # comentario: es `test_no_production_module_authorizes_on_claims_project_ids`,
        # que falla si cualquier modulo de `src/` los lee.
        project_ids=token_claims.project_ids,
        roles=token_claims.roles,
        jti=token_claims.jti,
        exp=token_claims.exp,
        raw=token_claims.raw,
    )
    request.state.claims = claims
    request.state.identity_status = identity.status
    # PR2b (2b.4): SALIO `request.state.identity_org_role`.
    #
    # Su unico lector era `require_org()`, que ahora autoriza contra un
    # `permission_key` de administracion del `AccessProfile`. El estado se
    # retira junto con `get_current_org_role`: un campo de `request.state` sin
    # lector es peor que uno inexistente, porque parece disponible.
    # google-idp-and-backend-session: DISPLAY data for GET /me, read by
    # get_current_identity_email below. Same request.state precedent as
    # identity_status, and deliberately NOT a field on Claims — Claims is
    # permission-bearing and this is a label for a greeting.
    request.state.identity_email = identity.email
    # self-service-tekiio-provisioning Phase 2: same shape and same reason as
    # identity_email just above. Read by get_current_identity_display_name below.
    request.state.identity_display_name = identity.display_name
    # areas-niveles-proyectos-mvp1 (PR2a): el perfil de acceso del modelo nuevo,
    # leido por get_current_access_profile mas abajo. UN objeto y no cinco
    # campos de estado, porque los cinco se resuelven juntos: separarlos abriria
    # la posibilidad de que uno quede desactualizado respecto de los otros.
    request.state.identity_access = identity.access
    return claims


def get_current_access_profile(
    request: Request,
    claims: Claims = Depends(get_current_claims),
) -> AccessProfile:
    """Leer el ``AccessProfile`` que resolvio ``get_current_claims``, para ``GET /me``.

    Misma forma y misma razon que ``get_current_identity_status``, incluido el
    parametro ``claims`` deliberadamente sin usar: es el borde de dependencia
    explicito que fuerza a ``get_current_claims`` a correr —y por lo tanto a
    poblar ``request.state.identity_access``— ANTES que esta funcion. Dos
    ``Depends()`` independientes sobre el MISMO endpoint no tienen orden
    garantizado entre si; solo un borde explicito lo tiene.

    Estado ausente es 401, NO un perfil vacio. Las dos respuestas se parecen
    —ninguna concede acceso— pero significan cosas distintas: un perfil vacio
    dice "esta persona todavia no tiene sujeto asignado", que es un estado
    normal y esperado, y devolverlo aca convertiria "no estas autenticado" en
    "estas autenticado y no tenes nada", que es indistinguible de una cuenta
    recien creada.
    """
    del claims
    profile = getattr(request.state, "identity_access", None)
    # `isinstance` y no `is None`: `request.state` es un bolso sin tipar, asi que
    # mypy no puede probar que lo guardado sea un AccessProfile. Estrechar aca
    # convierte "el estado tiene algo raro" en el mismo 401 que "no hay estado",
    # en vez de dejar que un objeto de otro tipo llegue al serializador y
    # explote como 500 en la ruta de auth — donde el error sale por encima del
    # middleware de CORS y el browser lo reporta como un opaco "CORS error".
    if not isinstance(profile, AccessProfile):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers=_WWW_AUTHENTICATE,
        )
    return profile


def get_current_identity_status(
    request: Request,
    claims: Claims = Depends(get_current_claims),
) -> str:
    """Read the ``status`` resolved by ``get_current_claims`` for ``GET /me``.

    An EXPLICIT dependency (same pattern as ``_get_claims_from_state`` in
    ``api/dependencies/__init__.py``), not a hidden ``getattr``. Declaring
    ``claims: Claims = Depends(get_current_claims)`` here — even though the
    value itself is unused — is NOT decorative: it is what makes FastAPI
    resolve ``get_current_claims`` (and therefore populate
    ``request.state.identity_status``) BEFORE this function runs. Two
    independent ``Depends()`` parameters on the SAME endpoint have no
    guaranteed ordering against each other; only an explicit dependency edge
    does. Without this, ``GET /me`` intermittently 401s here even though
    ``get_current_claims`` succeeded moments earlier in the same request.
    """
    del claims
    status_value = getattr(request.state, "identity_status", None)
    if status_value is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers=_WWW_AUTHENTICATE,
        )
    return str(status_value)


def get_current_identity_email(
    request: Request,
    claims: Claims = Depends(get_current_claims),
) -> str:
    """Read the caller's own ``email`` resolved by ``get_current_claims``, for ``GET /me``.

    Same shape and same reason as ``get_current_identity_status`` above, including
    the deliberately-unused ``claims`` parameter: it is the explicit dependency edge
    that forces ``get_current_claims`` to run — and therefore
    ``request.state.identity_email`` to exist — before this function does.

    Absent state is a 401, not an empty string. Reaching here without it means
    ``get_current_claims`` did not run, so the caller is not authenticated; handing
    back ``""`` would let ``GET /me`` answer 200 with no identity in it.
    """
    del claims
    email_value = getattr(request.state, "identity_email", None)
    if email_value is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers=_WWW_AUTHENTICATE,
        )
    return str(email_value)


def get_current_identity_display_name(
    request: Request,
    claims: Claims = Depends(get_current_claims),
) -> str:
    """Read the caller's own ``display_name`` resolved by ``get_current_claims``.

    Same shape and same reason as ``get_current_identity_email`` right above,
    including the deliberately-unused ``claims`` parameter: it is the explicit
    dependency edge that forces ``get_current_claims`` to run — and therefore
    ``request.state.identity_display_name`` to exist — before this function does.

    Absent state is a 401, not an empty string, for the same reason as the
    sibling function: reaching here without it means ``get_current_claims`` did
    not run, so handing back ``""`` would let ``GET /me`` answer 200 with no
    identity in it.
    """
    del claims
    display_name_value = getattr(request.state, "identity_display_name", None)
    if display_name_value is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers=_WWW_AUTHENTICATE,
        )
    return str(display_name_value)
