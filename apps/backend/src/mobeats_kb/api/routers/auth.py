"""Router for POST /auth/session — the login exchange (google-idp-and-backend-session).

Spec: backend-session-tokens, jwt-middleware. Design D1, D4, D10, D11.

The ONLY endpoint that talks to the IdP, and the only place the client secret is used.
Everything downstream authenticates with the token this endpoint mints.

## The order is a security property, not a style choice

1. exchange the authorization code for an ID token (server-side, with the secret);
2. VALIDATE that ID token — signature, audience, Workspace domain, expiry;
3. resolve the person against Postgres;
4. mint the app's own session token.

Steps 2 and 3 cannot be swapped: resolving first would look up a person by an `email`
claim read out of a token whose signature was never checked, i.e. an email the caller
chose. Step 4 cannot move before step 3 either — that would hand a working 8 h session
to a person the database denies.

## No authentication dependency, deliberately

This route has no `Depends(get_current_claims)`. It cannot: it is what PRODUCES the
credential that dependency checks. The authorization code plus the PKCE verifier are
what authenticate the caller here.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from mobeats_kb.api.dependencies import (
    get_code_exchange_port,
    get_identity_resolver,
    get_idp_token_verifier,
    get_session_token_issuer,
)
from mobeats_kb.ports.auth_port import AuthPort
from mobeats_kb.ports.code_exchange_port import CodeExchangePort
from mobeats_kb.ports.identity_port import IdentityResolverPort
from mobeats_kb.ports.session_token_port import SessionTokenIssuerPort

router = APIRouter()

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
