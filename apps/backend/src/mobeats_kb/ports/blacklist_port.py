"""BlacklistPort - abstract interface for the JWT revocation blacklist.

Local/AWS adapter: Valkey/Redis (``jti`` keys with TTL = remaining token lifetime).
See ADR-002 for the fail-closed revocation strategy.

Kept as a SEPARATE port from ``AuthPort`` (design §6.1): the responsibility is
distinct (revocation store vs. token verification), and the separation lets the
OIDC adapter be tested with a *fake* blacklist without touching Valkey/Redis.

The domain/application/ports layers NEVER import the ``redis`` SDK — that lives
only in ``infrastructure/adapters``.
"""

from __future__ import annotations

import abc


class BlacklistPort(abc.ABC):
    """Abstract interface for the JWT revocation blacklist.

    Implemented by ``ValkeyBlacklistAdapter`` (infrastructure). Consumed by the
    OIDC adapter (``AuthPort.revoke`` → ``BlacklistPort.add``;
    ``AuthPort.verify_token`` → ``BlacklistPort.is_revoked``) via injection.
    """

    @abc.abstractmethod
    async def add(self, jti: str, exp: int) -> None:
        """Add a token ``jti`` to the blacklist with TTL = ``exp - now``.

        If ``exp`` is already in the past the token has expired naturally and
        MUST NOT be inserted (the blacklist stays bounded).

        Args:
            jti: the JWT ID to revoke.
            exp: the token expiry as a Unix timestamp (seconds).
        """
        ...

    @abc.abstractmethod
    async def is_revoked(self, jti: str) -> bool:
        """Return whether a token ``jti`` is present in the blacklist.

        FAIL-CLOSED contract (ADR-002): if the backing store is unavailable the
        implementation MUST raise (propagate the error), NEVER return ``False``
        ("not revoked") — an inaccessible blacklist must deny, not allow.

        Args:
            jti: the JWT ID to check.

        Returns:
            ``True`` if the ``jti`` is revoked, ``False`` otherwise.
        """
        ...
