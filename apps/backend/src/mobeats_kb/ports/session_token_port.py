"""SessionTokenIssuerPort — the app signs its own session token (design D1).

After `google-idp-and-backend-session` the Bearer the frontend sends is NOT
Google's ID token any more. Measured against the real OAuth client: Google
refuses the authorization-code exchange without ``client_secret`` (HTTP 400
``invalid_request / client_secret is missing``), so the exchange cannot happen in
the browser without publishing the secret in the bundle. Once the backend is in
that path, handing Google's ID token back to the browser buys nothing and inherits
three of its defects — a fixed 1 h lifetime, **no stable ``jti``** (which is why
``identity-authz-and-areas`` retired the blacklist), and a session lifetime tied to
a third party's token format.

Verification lives on the EXISTING ``AuthPort``: the adapter that issues also
implements ``verify_token``, so the middleware keeps depending on one abstraction.
This port covers only the direction ``AuthPort`` has no concept of — minting.

Deliberately SYNCHRONOUS, unlike ``IdentityResolverPort.resolve``: signing is CPU
work with no I/O, and declaring it ``async`` would advertise a suspension point
that does not exist.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass


@dataclass(frozen=True)
class IssuedSession:
    """A freshly minted session token and the instant it stops being valid.

    ``expires_at`` is returned rather than left for the caller to recompute from
    the TTL: the caller would have to read the clock a second time to do it, and
    the two reads can straddle a second boundary. The exchange endpoint hands this
    value to the client, so it has to be the SAME number that is inside the token.
    """

    token: str
    expires_at: int
    """Unix seconds. Identical to the token's ``exp`` claim."""


class SessionTokenIssuerPort(abc.ABC):
    """Abstract interface for minting the application's own session token."""

    @abc.abstractmethod
    def issue(self, *, user_id: str) -> IssuedSession:
        """Mint a session token proving the caller is ``user_id``.

        ``user_id`` is the KB's OWN user id (``users.id``), not the IdP subject —
        the same value ``ResolvedIdentity.user_id`` carries and that
        ``Claims.sub`` already holds downstream.

        The token proves WHO ONLY. It carries no ``org_id``, ``project_ids`` or
        ``roles`` (design D4): authorization is resolved from Postgres on every
        request, so putting it in an 8 h token would reintroduce exactly the
        aging-claims problem ``identity-authz-and-areas`` removed.
        """
        ...
