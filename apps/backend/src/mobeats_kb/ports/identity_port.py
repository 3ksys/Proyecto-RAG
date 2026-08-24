"""IdentityResolverPort — resolves WHO is calling and WHAT they can do (design §3).

The token now proves ONLY "who is calling" (signature + iss/aud/exp/email_
verified); "who can do what" is resolved from Postgres on every request, at
the exact point where the old custom-claims Claims used to be built
(``api/middleware/auth.py``, between ``verify_token`` and
``request.state.claims = claims``). ``set_tenant_guc``/``RbacService``/the
eight existing routers do not change — this port only decides what goes INTO
``Claims.org_id``/``project_ids``/``roles`` before they reach those.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ResolvedIdentity:
    """The output of identity resolution — what ``get_current_claims`` needs.

    ``user_id`` becomes ``Claims.sub`` (the KB's own id, NOT the OIDC subject
    — design §5's declared name debt). ``status`` is not carried by ``Claims``
    (adding it there for the sole benefit of ``GET /me`` would be the same
    "field with one reader" smell as ``app.current_project_ids``); callers
    that need it read it from the same resolution result, not from ``Claims``.
    """

    user_id: str
    org_id: str
    status: str
    project_ids: tuple[str, ...]
    roles: dict[str, str]


class IdentityResolutionError(Exception):
    """Raised when identity resolution rejects the caller — maps to HTTP 401.

    Covers every D6 rejection path: no row for the email, ``inactive``,
    subject mismatch on an already-``active`` row, and a token whose ``iat``
    is older than ``tokens_valid_from`` (design §5's per-token revocation).

    Deliberately a PLAIN exception (not a subclass of the infrastructure-layer
    ``AuthError``): this is a port, and ports MUST NOT import from
    ``infrastructure`` (the same constraint ``api/dependencies/rbac.py``
    documents for ``api/``). ``api/error_handlers.py`` registers its own
    401 mapping for this type, same shape as ``_auth_error_handler``.
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class IdentityResolverPort(abc.ABC):
    """Abstract interface for resolving a verified token identity against Postgres."""

    @abc.abstractmethod
    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        """Resolve ``email`` (verified by the IdP) to a KB identity + permissions.

        Args:
            email: the IdP-verified email from the token payload — the ONLY
                key this looks up by (never ``sub`` — design's D6 table).
            sub: the token's OIDC subject. Compared against ``idp_subject``
                once a row is ``active``; stored on first successful
                ``pending`` activation.
            iat: the token's issued-at timestamp (unix seconds), or ``None``
                if absent. Compared against ``tokens_valid_from``.
            raw: the FULL verified token payload, for implementations that
                want it (e.g. logging, or a test double that predates
                database-backed resolution). ``PostgresIdentityAdapter``
                IGNORES this — production authority comes from ``users``/
                ``role_grants``, never from the token, which is the entire
                point of this port.

        Raises:
            IdentityResolutionError: no row for ``email``, the row is
                ``inactive``, the row is ``active`` with a DIFFERENT
                ``idp_subject``, or ``iat`` is older than
                ``tokens_valid_from``.
        """
        ...
