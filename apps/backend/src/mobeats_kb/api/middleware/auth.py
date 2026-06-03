"""JWT auth middleware — FastAPI dependency (B2.4, design §3.1).

Modeled as a reusable FastAPI dependency (``get_current_claims``) rather than a
global ASGI middleware: a dependency gives per-endpoint control (public routes
like ``/health`` simply don't depend on it) and composes with the downstream
``RbacService`` (design §3.1). The flow for a protected request:

1. Extract ``Authorization: Bearer <token>``. A missing / non-Bearer / empty
   header → 401 IMMEDIATELY, WITHOUT ever calling ``AuthPort`` (the 401 is decided
   here — there is nothing to verify).
2. ``await auth.verify_token(token)`` — signature + claims + blacklist (fail-closed)
   live in the adapter. Any failure raises ``AuthError`` (→ 401 via the exception
   handler). We deliberately do NOT wrap this in a broad ``try/except`` that could
   turn a failure into a 200 (that would be fail-OPEN — R1/R2).
3. Inject the verified ``Claims`` into ``request.state`` so downstream handlers and
   ``RbacService`` can read ``org_id``/``project_ids``/``roles`` without re-parsing
   the token.

Tenant GUC propagation for RLS (``SET LOCAL app.current_org_id``) is NOT done here
— it lives in the persistence layer (Fase 6, design §6.4); wiring it into the HTTP
flow is a later integration concern, intentionally out of scope for B2.4.
"""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status

from mobeats_kb.api.dependencies import get_auth_port
from mobeats_kb.ports.auth_port import AuthPort, Claims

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
) -> Claims:
    """Authenticate the request and return its verified ``Claims``.

    Use as a dependency on every protected endpoint::

        @router.get("/projects/{pid}")
        async def list(claims: Claims = Depends(get_current_claims)): ...

    A failure in ``verify_token`` (bad signature, expired, revoked, Valkey down)
    raises ``AuthError`` → 401 via the exception handler. The exception is NOT
    swallowed here: letting it propagate is what keeps the path fail-CLOSED.
    """
    token = _extract_bearer(request)
    claims = await auth.verify_token(token)
    request.state.claims = claims
    return claims
