"""AuthPort - abstract interface for OIDC authentication.

Local adapter: Keycloak. AWS/production adapter: Google (identity-authz-and-areas
S2 — Cognito retired). See ADR-003 for the revocation strategy (superseded
ADR-002's jti/Valkey blacklist, retired the same S2: Google ID tokens carry no
``jti`` and publish no ``end_session_endpoint``).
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
