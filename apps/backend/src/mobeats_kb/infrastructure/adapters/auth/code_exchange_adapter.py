"""HttpCodeExchangeAdapter — the authorization-code exchange over HTTP.

IdP-agnostic by construction (design D10): the token endpoint arrives as
configuration. Google and local Keycloak go through the same code, which is what lets
the application keep exactly ONE token validator in every environment (design D6).

The error split is deliberate and matches what this package's ``exceptions.py``
already states: ``CodeExchangeError`` carries the provider's detail for the LOG, and a
separate generic ``client_message`` for the response. A provider error here says things
like ``client_secret is missing`` — a description of OUR misconfiguration — and with a
configurable endpoint the body can also name an internal host.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthError
from mobeats_kb.ports.code_exchange_port import CodeExchangePort

logger = logging.getLogger(__name__)

_GENERIC_CLIENT_MESSAGE = "Could not complete the sign-in exchange."
_DEFAULT_TIMEOUT_SECONDS = 10.0


class CodeExchangeError(AuthError):
    """The authorization-code exchange failed.

    Subclasses ``AuthError`` so the existing 401 handler covers it without a new
    mapping: from the caller's side a failed exchange is a failed login.

    ``client_message`` is what may be shown; ``str(self)`` is what goes to the log. The
    two are separate FIELDS rather than a convention about how to format one string,
    because a convention is what gets forgotten at the one call site that matters.
    """

    def __init__(self, message: str, *, client_message: str = _GENERIC_CLIENT_MESSAGE) -> None:
        super().__init__(message)
        self.client_message = client_message


class HttpCodeExchangeAdapter(CodeExchangePort):
    """Exchange an authorization code for an ID token against a configured endpoint."""

    def __init__(
        self,
        *,
        token_endpoint: str,
        client_id: str,
        client_secret: str,
        http_client: httpx.AsyncClient | None = None,
        timeout_seconds: float = _DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._token_endpoint = token_endpoint
        self._client_id = client_id
        self._client_secret = client_secret
        self._http_client = http_client
        self._timeout_seconds = timeout_seconds

    async def exchange(self, *, code: str, code_verifier: str, redirect_uri: str) -> str:
        """Exchange the code and return the RAW ID token. See the port for the contract."""
        form = {
            "client_id": self._client_id,
            "client_secret": self._client_secret,
            "code": code,
            "code_verifier": code_verifier,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }
        # NOTHING ELSE goes in this body. In particular no `access_type=offline`
        # (design D7): we do not want a provider refresh token, and not asking for one
        # is what guarantees there is none to leak. `access_type`/`prompt` belong to the
        # authorize step anyway, so smuggling them here would be doubly wrong.

        try:
            response = await self._post(form)
        except httpx.HTTPError as exc:
            # Unreachable or slow provider is a LOGIN failure, not a 500 from httpx.
            logger.warning("code exchange transport failure: %s", exc)
            raise CodeExchangeError(f"code exchange transport failure: {exc}") from exc

        if response.status_code != httpx.codes.OK:
            # The body is logged, never returned: it describes our configuration.
            detail = response.text[:500]
            logger.warning(
                "code exchange rejected by the provider: HTTP %s %s",
                response.status_code,
                detail,
            )
            raise CodeExchangeError(f"code exchange rejected: HTTP {response.status_code} {detail}")

        try:
            payload: dict[str, Any] = response.json()
        except (json.JSONDecodeError, ValueError) as exc:
            # A proxy answering HTML must be a handled failure, not a decode crash.
            logger.warning("code exchange returned a non-JSON body: %s", exc)
            raise CodeExchangeError(f"code exchange returned a non-JSON body: {exc}") from exc

        id_token = str(payload.get("id_token") or "").strip()
        if not id_token:
            # A 200 is NOT success on its own. A scope configuration that drops
            # `openid` returns an access token and no ID token, and a caller that
            # trusted the status code would proceed with nothing to authenticate.
            logger.warning(
                "code exchange succeeded with no id_token; keys=%s", sorted(payload.keys())
            )
            raise CodeExchangeError("code exchange returned no id_token")

        return id_token

    async def _post(self, form: dict[str, str]) -> httpx.Response:
        """POST the form, reusing an injected client when there is one.

        The injected-client branch exists so a caller can supply a configured client
        (pooling, proxies); the default branch owns its client and closes it, which
        matters because this runs on the login path and a leaked connection per login
        adds up.
        """
        if self._http_client is not None:
            return await self._http_client.post(
                self._token_endpoint, data=form, timeout=self._timeout_seconds
            )
        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            return await client.post(self._token_endpoint, data=form)
