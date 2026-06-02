"""AuthPort - abstract interface for OIDC authentication.

Local adapter: Keycloak. AWS adapter: Cognito (or Keycloak on EKS).
See ADR-002 for the JWT blacklist strategy.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Claims:
    """Decoded and verified JWT claims."""

    sub: str
    org_id: str
    project_ids: tuple[str, ...]
    roles: dict[str, str]
    jti: str
    exp: int
    raw: dict[str, Any] = field(default_factory=dict)


class AuthPort(abc.ABC):
    """Abstract interface for authentication and token management."""

    @abc.abstractmethod
    async def verify_token(self, token: str) -> Claims:
        """Verify a JWT and return its decoded claims."""
        ...

    @abc.abstractmethod
    async def revoke(self, jti: str, exp: int) -> None:
        """Add a token jti to the Redis blacklist."""
        ...
