"""Self-validation smoke tests for the auth test scaffolding (tasks 0.3).

The shared fixtures in ``tests/conftest.py`` (``rsa_keypair``, ``make_jwt_token``,
``fake_jwks``) are ANDAMIAJE for the OIDC adapter tests of Fase 4 — they are NOT a
RED→GREEN production cycle. Without these smoke tests their logic would run ZERO
times until Fase 4, letting the scaffolding rot silently (a broken ``make_jwt_token``
or a ``fake_jwks`` that fails to register would only surface much later).

These tests exercise the scaffolding directly — using ``jose``/``httpx`` themselves,
WITHOUT instantiating ``OIDCAuthAdapter`` (which does not exist until Fase 4) — so the
fixtures are guaranteed to be live, signable, and servable from the moment they land.

Traces to: tasks 0.3 (smoke del andamiaje), spec ``auth-integration-tests``
§fixture-de-tokens-de-test §Scenario fixture genera token válido.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
from jose import jwt

from tests.conftest import DEFAULT_JWKS_URI, DEFAULT_KID, RSAKeyPair


def test_make_jwt_token_signs_and_decodes(
    make_jwt_token: Callable[..., str], rsa_keypair: RSAKeyPair
) -> None:
    """make_jwt_token signs a RS256 JWT that round-trips with the public key.

    Validates the default signing path of the factory without any adapter: sign with
    the test private key, decode/verify with the matching public key.
    """
    claims = {
        "sub": "user-1",
        "org_id": "org-1",
        "project_ids": ["proj-A"],
        "jti": "jti-1",
        "exp": 9999999999,
    }
    token = make_jwt_token(claims)

    header = jwt.get_unverified_header(token)
    assert header["alg"] == "RS256"
    assert header["kid"] == DEFAULT_KID

    decoded = jwt.decode(
        token,
        rsa_keypair.public_pem,
        algorithms=["RS256"],
        options={"verify_aud": False},
    )
    assert decoded["sub"] == "user-1"
    assert decoded["org_id"] == "org-1"
    assert decoded["jti"] == "jti-1"


def test_make_jwt_token_alg_none_is_unsigned(make_jwt_token: Callable[..., str]) -> None:
    """The alg='none' path produces an unsecured JWS (empty signature segment).

    This is the algorithm-confusion attack vector the Fase 4 negative tests rely on;
    smoke-validating it here ensures the hand-rolled encoder stays well-formed.
    """
    token = make_jwt_token({"sub": "attacker"}, alg="none")
    header = jwt.get_unverified_header(token)
    assert header["alg"] == "none"
    # Three segments, empty signature.
    assert token.count(".") == 2
    assert token.endswith(".")


def test_fake_jwks_served_over_http(fake_jwks: dict[str, Any]) -> None:
    """fake_jwks registers the public key as a JWKS document at DEFAULT_JWKS_URI.

    Exercises the pytest-httpx interception so the fixture (and its httpx_mock
    dependency) is proven to actually serve a JWK with the expected kid — no real
    network, no adapter.
    """
    assert fake_jwks["keys"], "fake_jwks must serve at least one key"
    assert fake_jwks["keys"][0]["kid"] == DEFAULT_KID
    assert fake_jwks["keys"][0]["kty"] == "RSA"

    resp = httpx.get(DEFAULT_JWKS_URI)
    assert resp.status_code == 200
    served = resp.json()
    assert served["keys"][0]["kid"] == DEFAULT_KID
    assert "n" in served["keys"][0] and "e" in served["keys"][0]
