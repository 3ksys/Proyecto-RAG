"""Exception handlers — map domain/infra exceptions to HTTP responses (B2.4).

Centralizes the situation→HTTP mapping of design §3.2:

| Internal exception                         | HTTP |
|--------------------------------------------|------|
| ``AuthError`` (bad sig / alg / iss / aud / | 401  |
|   exp / nbf / revoked / Valkey-down / ...)  |      |
| ``ForbiddenError`` (RBAC: no role/membership)| 403 |

SECURITY (design §3.2): the response body MUST NOT leak the internal reason — no
stack trace, no library internals, no role/action name (no auth oracle, no RBAC
oracle). The exact reason is logged; the client gets a GENERIC message. The 401
also advertises ``WWW-Authenticate: Bearer`` (RFC 6750).

Registered on the app via ``register_exception_handlers(app)`` so the same mapping
is shared between the production app (``main.py``) and the middleware tests.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthError

logger = logging.getLogger("mobeats_kb.auth")

# Generic, leak-free client messages. The real reason goes to the log only.
_GENERIC_401 = "Invalid or missing credentials"
_GENERIC_403 = "Forbidden"
_WWW_AUTHENTICATE = {"WWW-Authenticate": "Bearer"}


async def _auth_error_handler(request: Request, exc: AuthError) -> JSONResponse:
    """401 for any authentication failure — generic body, Bearer challenge."""
    # The exact reason (str(exc)) is logged, NEVER returned to the client.
    logger.warning("auth failure on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": _GENERIC_401},
        headers=_WWW_AUTHENTICATE,
    )


async def _forbidden_error_handler(request: Request, exc: ForbiddenError) -> JSONResponse:
    """403 for an authorization (RBAC) failure — body never names role/action."""
    logger.info("authorization denied on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=status.HTTP_403_FORBIDDEN,
        content={"detail": _GENERIC_403},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register the auth/authorization exception handlers on ``app``.

    ``AuthError`` is the base of every 401 auth failure (its subclasses
    ``AuthenticationError`` / ``BlacklistUnavailableError`` are caught by the same
    handler), so registering the base covers them all.
    """
    app.add_exception_handler(AuthError, _auth_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(ForbiddenError, _forbidden_error_handler)  # type: ignore[arg-type]
