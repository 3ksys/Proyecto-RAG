"""Auth exceptions — INFRASTRUCTURE layer, NOT domain (design §3.2).

Authentication (401) is an HTTP/transport concern, not a pure-domain business
rule, so these exceptions live in ``infrastructure/adapters/auth`` rather than
``domain/exceptions``. ``ForbiddenError`` (authorization / 403) DOES live in the
domain (``domain/exceptions/base.py``) because role-based authorization is a
business rule.

SECURITY NOTE (design §3.2): the messages on these exceptions are for the LOG
only. The HTTP exception handler MUST NOT leak the exact reason to the client
(no auth oracle: don't reveal *why* a token failed) — it returns a generic 401.
"""

from __future__ import annotations


class AuthError(Exception):
    """Base class for all authentication failures (HTTP 401).

    Covers: invalid signature, prohibited algorithm (``none``/symmetric),
    bad ``iss``/``aud``/``exp``/``nbf``, missing/malformed required claim,
    a revoked token, and an unavailable JWKS endpoint.

    ``code`` (el-retorno-de-google-distingue-dominio-no-autorizado-de-otras-fallas,
    ``identity-provisioning``): an OPTIONAL machine-readable, disclosable cause —
    ``None`` by default, which ``_auth_error_handler`` (``api/error_handlers.py``)
    renders as NO ``code`` extension member on the Problem Detail (the frontend
    then falls back to the generic ``callback_failed``). Today the ONLY caller
    that sets it is ``OIDCAuthAdapter._require_workspace_domain`` with
    ``code="unauthorized_domain"`` — every other ``AuthError`` still carries
    ``code=None``. This is a DIFFERENT disclosure boundary than
    ``IdentityResolutionError.code`` below: that one is only reachable AFTER a
    token we signed for a real, verified person has already validated (D11).
    An ``AuthError`` fires BEFORE that — at the crypto/claim layer, before any
    identity is resolved — so what is safe to disclose here is narrower: only
    "which domain the token's own `hd` claim carried" (a value the browser's own
    login flow already showed the caller), never "does this email have an
    account".
    """

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code

    def __str__(self) -> str:
        return self.message


class AuthenticationError(AuthError):
    """Raised when a token cannot be authenticated (maps to HTTP 401)."""
