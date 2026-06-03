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
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class AuthenticationError(AuthError):
    """Raised when a token cannot be authenticated (maps to HTTP 401)."""


class BlacklistUnavailableError(AuthenticationError):
    """Raised when the Valkey/Redis blacklist is unreachable (fail-closed).

    ADR-002 / R2: if the blacklist cannot be queried we cannot confirm a token
    is NOT revoked, so we DENY (401) rather than allow. This is a subclass of
    ``AuthenticationError`` so the middleware maps it to 401 like any other auth
    failure, without a special case.
    """
