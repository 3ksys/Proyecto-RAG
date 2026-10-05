"""Router for ``/auth/session`` — the login exchange and the logout.

Spec: backend-session-tokens, jwt-middleware. Design D1, D4, D10, D11
(google-idp-and-backend-session) and D3 (sesion-multipestana-y-proyectos-admin).

Two routes on one resource:

- ``POST /auth/session`` — the login. The ONLY endpoint that talks to the IdP, and the
  only place the client secret is used. Everything downstream authenticates with the
  token it mints. It is the only route of this router WITHOUT an authentication
  dependency (see below).
- ``DELETE /auth/session`` — the logout. Authenticated with ``get_current_claims``; it
  raises the caller's own revocation floor, so every session token of that person stops
  working on every device. See ``delete_session``.

## The order of the login is a security property, not a style choice

1. exchange the authorization code for an ID token (server-side, with the secret);
2. VALIDATE that ID token — signature, audience, Workspace domain, expiry;
3. resolve the person against Postgres;
4. mint the app's own session token.

Steps 2 and 3 cannot be swapped: resolving first would look up a person by an `email`
claim read out of a token whose signature was never checked, i.e. an email the caller
chose. Step 4 cannot move before step 3 either — that would hand a working 8 h session
to a person the database denies.

## The login has no authentication dependency, deliberately

``POST /auth/session`` has no `Depends(get_current_claims)`. It cannot: it is what
PRODUCES the credential that dependency checks. The authorization code plus the PKCE
verifier are what authenticate the caller there. The logout is the opposite case: it
consumes that credential, so it depends on it.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.api.dependencies import (
    get_code_exchange_port,
    get_identity_resolver,
    get_idp_token_verifier,
    get_session_token_issuer,
)
from mobeats_kb.api.middleware.auth import get_current_claims
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.application.services.admin_role_audit import revocation_floor
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import AuthPort, Claims
from mobeats_kb.ports.code_exchange_port import CodeExchangePort
from mobeats_kb.ports.identity_port import IdentityResolverPort
from mobeats_kb.ports.session_token_port import SessionTokenIssuerPort

router = APIRouter()

#: Same logger as the subject-type audit line (``admin_role_audit``): one
#: channel that can be filtered or routed apart from the rest of ``mobeats_kb``.
_audit_logger = logging.getLogger("mobeats_kb.audit")

# The logout's ONE write. Three properties, each pinned by its own test in
# `tests/integration/test_auth_session_revocation.py`:
#
# - `WHERE id = :sub` is the whole radius: the caller's own row and nothing else.
#   RLS (`set_tenant_guc`) keeps it inside the caller's organization; the WHERE is
#   what keeps it off a colleague of the SAME organization, which RLS does not.
# - `:floor` comes from `revocation_floor()` — the app clock, next whole second —
#   and NEVER from Postgres' `now()`: the `iat` it is compared against is stamped
#   by the process, not by the database.
# - `GREATEST` so a pod whose clock runs behind cannot LOWER a floor another
#   writer (a subject-type change, another logout) already raised.
_REVOKE_OWN_SESSIONS_SQL = text(
    "UPDATE users SET tokens_valid_from = GREATEST(tokens_valid_from, :floor) WHERE id = :sub"
)

# Re-exported so tests can target them in `dependency_overrides` without importing
# from the composition root, and so this module's dependency surface is visible in one
# place rather than spread across the signature below.
__all__ = [
    "get_code_exchange_port",
    "get_identity_resolver",
    "get_idp_token_verifier",
    "get_session_token_issuer",
    "router",
]


class SessionRequest(BaseModel):
    """What the browser sends after the IdP redirects back to the callback."""

    code: str = Field(min_length=1, description="The authorization code from the IdP redirect.")
    code_verifier: str = Field(
        min_length=1,
        description=(
            "The PKCE verifier the browser generated for THIS login. It travels here "
            "because the backend is what presents it to the token endpoint; the "
            "verifier is still a per-login secret created in the browser and sent once "
            "over HTTPS, so an intercepted code remains useless without it."
        ),
    )
    redirect_uri: str = Field(
        min_length=1,
        description=(
            "MUST match the authorization request byte for byte, or the IdP rejects the exchange."
        ),
    )


class SessionResponse(BaseModel):
    """The app's own session token. The IdP's ID token is NOT part of this response.

    ``expires_at`` is returned rather than left for the client to compute from a TTL it
    would have to be told separately: it is the same number that is inside the token,
    so there is nothing for the two sides to disagree about.
    """

    session_token: str
    expires_at: int


@router.post(
    "/auth/session",
    response_model=SessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Exchange an authorization code for an application session token",
)
async def create_session(
    payload: SessionRequest,
    exchange: CodeExchangePort = Depends(get_code_exchange_port),
    idp_verifier: AuthPort = Depends(get_idp_token_verifier),
    resolver: IdentityResolverPort = Depends(get_identity_resolver),
    issuer: SessionTokenIssuerPort = Depends(get_session_token_issuer),
) -> SessionResponse:
    """Log in: exchange, validate, resolve, mint. See the module docstring for order.

    Every failure path leaves through the exception handlers rather than being caught
    here, which is deliberate: `CodeExchangeError` and `AuthenticationError` are
    `AuthError` subclasses and get the GENERIC 401 (the caller has proven nothing yet),
    while `IdentityResolutionError` gets a 401 carrying its machine-readable cause
    (design D11 — reaching it requires a valid ID token for a real account). Catching
    them here to re-shape the response would duplicate that policy in a second place.
    """
    id_token = await exchange.exchange(
        code=payload.code,
        code_verifier=payload.code_verifier,
        redirect_uri=payload.redirect_uri,
    )

    # RAW until this line. Nothing below may read a claim that this call did not verify.
    claims = await idp_verifier.verify_token(id_token)

    email = str(claims.raw.get("email", ""))
    iat_raw = claims.raw.get("iat")
    iat = int(iat_raw) if iat_raw is not None else None

    identity = await resolver.resolve(email=email, sub=claims.sub, iat=iat, raw=claims.raw)

    # LAST. A denied person must never reach this line.
    issued = issuer.issue(user_id=identity.user_id)
    return SessionResponse(session_token=issued.token, expires_at=issued.expires_at)


@router.delete(
    "/auth/session",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Log out: revoke every session token of the caller, on every device",
    responses={401: {"model": ProblemDetail, "description": "Not authenticated"}},
)
async def delete_session(
    claims: Claims = Depends(get_current_claims),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> Response:
    """spec backend-session-tokens §delete-auth-session-revoca-las-sesiones-del-propio-llamante.

    Raises the caller's OWN revocation floor to ``revocation_floor()``: every
    token of this person with ``iat <= floor(t)`` stops working — this one, the
    one on another device, and one minted in this same second (design D3.c). A
    login that completes in this same second gets 401 too; retrying works.

    Authenticated with ``get_current_claims`` and nothing else: a missing,
    expired or already-revoked token is a 401 from the dependency and this body
    never runs, which is also why a second ``DELETE`` with the same token is a
    401 rather than a second write. There is no authorization decision to make
    — the route acts only on the caller's own row, like ``GET /me``
    (``_NO_AUTHORIZATION_DECISION``).

    204 with no body, also when the ``UPDATE`` matched no row; the audit line,
    however, is emitted only after the commit and only for ``rowcount == 1`` —
    a line for a write that did not happen would be a false audit record.
    """
    async with sm() as session, session.begin():
        conn = await session.connection()
        await set_tenant_guc(conn, claims)  # RLS — BEFORE any business SQL
        result = await conn.execute(
            _REVOKE_OWN_SESSIONS_SQL, {"sub": claims.sub, "floor": revocation_floor()}
        )
        updated = result.rowcount

    if updated == 1:
        # Already outside `session.begin()`: the transaction committed. Ids only.
        _audit_logger.info(
            "session_revoked: org_id=%s user_id=%s via=logout", claims.org_id, claims.sub
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
