"""CodeExchangePort — trade an authorization code for an ID token, server-side.

Exists because of a measurement, not a preference: Google refuses the
authorization-code exchange without ``client_secret`` (HTTP 400
``invalid_request / client_secret is missing``, and the same for a refresh), so the
exchange cannot happen in the browser without publishing the secret in the bundle.

**Deliberately IdP-agnostic** (design D10). The implementation receives its token
endpoint from configuration and never hardcodes a provider. Hardcoding Google would
leave local Keycloak development without a path through this flow, which would force
a second token validator to survive in local environments — exactly what design D6
forbids, and in the environment that gets audited least.

Returns the raw ID token and nothing else. Validating it is a separate concern
(``AuthPort``), and keeping them apart is what lets the exchange be swapped per IdP
while the validation rules stay in one place.
"""

from __future__ import annotations

import abc


class CodeExchangePort(abc.ABC):
    """Abstract interface for the OAuth 2.0 authorization-code exchange."""

    @abc.abstractmethod
    async def exchange(self, *, code: str, code_verifier: str, redirect_uri: str) -> str:
        """Exchange ``code`` for an ID token and return it RAW, unvalidated.

        ``code_verifier`` is the PKCE verifier the browser generated. It travels to
        the backend because the backend is what presents it to the token endpoint;
        that does NOT weaken PKCE — the verifier is still a per-login secret created
        in the browser and sent once over HTTPS, and without it an intercepted code is
        useless. What changed is who presents the pair.

        ``redirect_uri`` MUST match the value used in the authorization request, byte
        for byte, or the provider rejects the exchange.

        Returns:
            The raw ID token string. The caller MUST validate it (signature, issuer,
            audience, expiry, and any Workspace-domain rule) before trusting a single
            claim: this method's contract is transport, not verification.

        Raises:
            An implementation-specific error when the exchange fails — a non-success
            status, a success WITHOUT an ID token (a scope configuration that drops
            ``openid`` returns exactly that), an unparseable body, or the provider
            being unreachable. The provider's own message MUST NOT reach the client:
            it describes OUR configuration and may name an internal host.
        """
        ...
