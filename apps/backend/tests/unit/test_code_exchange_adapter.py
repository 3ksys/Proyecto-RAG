"""Unit tests for HttpCodeExchangeAdapter (B2 — Strict TDD, RED first).

The authorization-code exchange, moved server-side. Measured cause: Google refuses
it without `client_secret` (`400 invalid_request / client_secret is missing`), so it
cannot happen in the browser without publishing the secret in the bundle.

TWO design decisions are pinned here and must not be "simplified" away:

- `test_posts_to_the_configured_token_endpoint` pins design D10. The token endpoint
  comes from CONFIGURATION, not a hardcoded Google URL. Hardcoding it would leave
  local Keycloak dev without a path and force two token validators depending on the
  environment — which is exactly what D6 forbids, and the environment where that
  fallback would live is the least audited one.
- `test_provider_error_detail_is_not_returned_to_the_caller` pins the log-vs-response
  split this module's `exceptions.py` already states: the message is for the log, the
  client gets a generic failure. A provider error here carries OUR configuration
  ("client_secret is missing") and, with a configurable endpoint, potentially an
  internal host name.

No network: `pytest-httpx` intercepts, same as `test_oidc_adapter.py`.
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from mobeats_kb.infrastructure.adapters.auth.code_exchange_adapter import (
    CodeExchangeError,
    HttpCodeExchangeAdapter,
)

TOKEN_ENDPOINT = "https://oauth2.provider.test/token"
CLIENT_ID = "965524254735-example.apps.googleusercontent.com"
CLIENT_SECRET = "test-client-secret-never-real"
REDIRECT_URI = "https://rag-kb-dev.tekiio.mobeats.io/auth/callback"
CODE = "4/0ATestAuthorizationCode"
VERIFIER = "test-code-verifier-43-chars-minimum-padding-xx"
ID_TOKEN = "header.payload.signature"


@pytest.fixture
def adapter() -> HttpCodeExchangeAdapter:
    return HttpCodeExchangeAdapter(
        token_endpoint=TOKEN_ENDPOINT,
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
    )


def _form(request: httpx.Request) -> dict[str, str]:
    """Decode the posted x-www-form-urlencoded body."""
    from urllib.parse import parse_qs

    return {k: v[0] for k, v in parse_qs(request.content.decode("ascii")).items()}


# --------------------------------------------------------------------------- #
# The happy path, and what the request MUST contain                           #
# --------------------------------------------------------------------------- #


async def test_returns_the_id_token_from_the_provider(
    adapter: HttpCodeExchangeAdapter, httpx_mock: Any
) -> None:
    httpx_mock.add_response(
        url=TOKEN_ENDPOINT,
        json={"id_token": ID_TOKEN, "access_token": "at", "expires_in": 3599},
    )

    result = await adapter.exchange(code=CODE, code_verifier=VERIFIER, redirect_uri=REDIRECT_URI)

    assert result == ID_TOKEN


async def test_posts_to_the_configured_token_endpoint(
    adapter: HttpCodeExchangeAdapter, httpx_mock: Any
) -> None:
    """Design D10: the endpoint is configuration, so Keycloak local uses the same path."""
    httpx_mock.add_response(url=TOKEN_ENDPOINT, json={"id_token": ID_TOKEN})

    await adapter.exchange(code=CODE, code_verifier=VERIFIER, redirect_uri=REDIRECT_URI)

    request = httpx_mock.get_requests()[0]
    assert str(request.url) == TOKEN_ENDPOINT
    assert request.method == "POST"


async def test_sends_the_client_secret_and_the_pkce_verifier(
    adapter: HttpCodeExchangeAdapter, httpx_mock: Any
) -> None:
    """The whole reason this moved server-side. Both fields, or the provider refuses.

    Asserting the exact body rather than just a 200 matters: a 200 from a mock proves
    nothing about what was sent, and "what was sent" is the entire point of the change.
    """
    httpx_mock.add_response(url=TOKEN_ENDPOINT, json={"id_token": ID_TOKEN})

    await adapter.exchange(code=CODE, code_verifier=VERIFIER, redirect_uri=REDIRECT_URI)

    form = _form(httpx_mock.get_requests()[0])
    assert form["client_id"] == CLIENT_ID
    assert form["client_secret"] == CLIENT_SECRET
    assert form["code"] == CODE
    assert form["code_verifier"] == VERIFIER
    assert form["redirect_uri"] == REDIRECT_URI
    assert form["grant_type"] == "authorization_code"


async def test_does_not_request_offline_access(
    adapter: HttpCodeExchangeAdapter, httpx_mock: Any
) -> None:
    """Design D7: no refresh token is wanted, so none is asked for.

    Not asking is what guarantees there is no long-lived provider credential to leak.
    `access_type` belongs to the authorize step, not this one — this asserts the
    adapter does not smuggle it in here either.
    """
    httpx_mock.add_response(url=TOKEN_ENDPOINT, json={"id_token": ID_TOKEN})

    await adapter.exchange(code=CODE, code_verifier=VERIFIER, redirect_uri=REDIRECT_URI)

    form = _form(httpx_mock.get_requests()[0])
    assert "access_type" not in form
    assert "prompt" not in form


# --------------------------------------------------------------------------- #
# Failure paths                                                               #
# --------------------------------------------------------------------------- #


async def test_a_non_200_from_the_provider_raises(
    adapter: HttpCodeExchangeAdapter, httpx_mock: Any
) -> None:
    httpx_mock.add_response(
        url=TOKEN_ENDPOINT,
        status_code=400,
        json={"error": "invalid_grant", "error_description": "Bad Request"},
    )

    with pytest.raises(CodeExchangeError):
        await adapter.exchange(code=CODE, code_verifier=VERIFIER, redirect_uri=REDIRECT_URI)


async def test_provider_error_detail_is_not_returned_to_the_caller(
    adapter: HttpCodeExchangeAdapter, httpx_mock: Any
) -> None:
    """The provider's message stays in the log. It describes OUR configuration.

    `client_secret is missing` names a misconfiguration on our side, and with a
    configurable endpoint the body could also carry an internal host. Neither belongs
    in a response to the browser.
    """
    httpx_mock.add_response(
        url=TOKEN_ENDPOINT,
        status_code=400,
        json={
            "error": "invalid_request",
            "error_description": "client_secret is missing.",
        },
    )

    with pytest.raises(CodeExchangeError) as excinfo:
        await adapter.exchange(code=CODE, code_verifier=VERIFIER, redirect_uri=REDIRECT_URI)

    assert "client_secret" not in excinfo.value.client_message
    assert "invalid_request" not in excinfo.value.client_message
    # The detail still has to EXIST somewhere, or the operator cannot debug it.
    assert "client_secret" in str(excinfo.value)


async def test_a_200_without_an_id_token_raises(
    adapter: HttpCodeExchangeAdapter, httpx_mock: Any
) -> None:
    """A 200 is not success. Without an `id_token` there is nothing to authenticate.

    The realistic cause is a scope configuration that drops `openid`, in which case the
    provider returns an access token and no ID token — and a caller that trusted the
    200 would proceed with `None`.
    """
    httpx_mock.add_response(url=TOKEN_ENDPOINT, json={"access_token": "at", "expires_in": 3599})

    with pytest.raises(CodeExchangeError):
        await adapter.exchange(code=CODE, code_verifier=VERIFIER, redirect_uri=REDIRECT_URI)


async def test_a_blank_id_token_raises(adapter: HttpCodeExchangeAdapter, httpx_mock: Any) -> None:
    """Present but empty is the same nothing, and `in` checks would not catch it."""
    httpx_mock.add_response(url=TOKEN_ENDPOINT, json={"id_token": "   "})

    with pytest.raises(CodeExchangeError):
        await adapter.exchange(code=CODE, code_verifier=VERIFIER, redirect_uri=REDIRECT_URI)


async def test_a_non_json_body_raises_instead_of_exploding(
    adapter: HttpCodeExchangeAdapter, httpx_mock: Any
) -> None:
    """A proxy returning HTML must be a handled failure, not a JSONDecodeError."""
    httpx_mock.add_response(url=TOKEN_ENDPOINT, text="<html>502 Bad Gateway</html>")

    with pytest.raises(CodeExchangeError):
        await adapter.exchange(code=CODE, code_verifier=VERIFIER, redirect_uri=REDIRECT_URI)


async def test_a_network_failure_raises_the_domain_error(
    adapter: HttpCodeExchangeAdapter, httpx_mock: Any
) -> None:
    """The provider being unreachable is a login failure, not a 500 from httpx."""
    httpx_mock.add_exception(httpx.ConnectError("provider unreachable"))

    with pytest.raises(CodeExchangeError):
        await adapter.exchange(code=CODE, code_verifier=VERIFIER, redirect_uri=REDIRECT_URI)


async def test_a_timeout_raises_the_domain_error(
    adapter: HttpCodeExchangeAdapter, httpx_mock: Any
) -> None:
    httpx_mock.add_exception(httpx.ReadTimeout("provider timed out"))

    with pytest.raises(CodeExchangeError):
        await adapter.exchange(code=CODE, code_verifier=VERIFIER, redirect_uri=REDIRECT_URI)
