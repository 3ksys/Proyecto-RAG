"""Shared pytest fixtures for the auth/RBAC test suite (Bloque 2).

Scaffolding (design §8.1) — NOT production code, NOT a RED→GREEN cycle.
These fixtures let the OIDC adapter tests (Fase 4+) run without a real Keycloak:
a test RSA keypair signs JWTs, and a fake JWKS endpoint serves the public key.

Fixtures provided:
- ``rsa_keypair``      (session-scoped) — a freshly generated RSA-2048 keypair.
- ``make_jwt_token``   — factory that signs arbitrary JWTs (valid *and* malicious:
  ``alg=none``, ``HS256``, expired ``exp``, future ``nbf``, wrong ``aud``/``iss``,
  signed with another key).
- ``fake_jwks``        — serves the public key as a JWKS document at a given
  ``jwks_uri`` via ``pytest-httpx`` (no real network).
"""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from typing import Any, NamedTuple

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt

DEFAULT_KID = "test-key"
DEFAULT_JWKS_URI = "https://idp.test/realms/mobeats/protocol/openid-connect/certs"


class RSAKeyPair(NamedTuple):
    """A test RSA keypair with PEM-encoded private/public material."""

    private_pem: str
    public_pem: str
    private_key: rsa.RSAPrivateKey
    public_key: rsa.RSAPublicKey


def _b64url_uint(value: int) -> str:
    """Encode an integer as a base64url string (JWK ``n``/``e`` format)."""
    length = (value.bit_length() + 7) // 8
    raw = value.to_bytes(length, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _public_jwk(public_key: rsa.RSAPublicKey, kid: str) -> dict[str, str]:
    """Build a single RSA JWK entry from a public key."""
    numbers = public_key.public_numbers()
    return {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _b64url_uint(numbers.n),
        "e": _b64url_uint(numbers.e),
    }


@pytest.fixture(scope="session")
def rsa_keypair() -> RSAKeyPair:
    """Generate a session-scoped RSA-2048 keypair for signing test JWTs."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    public_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return RSAKeyPair(
        private_pem=private_pem,
        public_pem=public_pem,
        private_key=private_key,
        public_key=public_key,
    )


@pytest.fixture
def make_jwt_token(rsa_keypair: RSAKeyPair) -> Callable[..., str]:
    """Return a factory that signs JWTs with arbitrary claims and headers.

    The factory forges both valid and malicious tokens:
        - ``alg="none"``  → unsigned token (algorithm-confusion attack vector).
        - ``alg="HS256"`` → symmetric, signed with ``key`` as the HMAC secret.
        - ``key=<other>`` → signed with a different key (invalid signature).
        - any ``exp``/``nbf``/``aud``/``iss`` in ``claims``.

    Args (of the returned factory):
        claims: the JWT payload (any keys — ``org_id``, ``project_ids``, ``roles``,
            ``jti``, ``exp``, ``iss``, ``aud``, ``nbf``, ...).
        alg: signing algorithm header (default ``"RS256"``).
        key: signing key. Defaults to the test RSA private key (PEM). For ``HS256``
            pass an HMAC secret; for an invalid signature pass another RSA private PEM.
        kid: ``kid`` header (default ``"test-key"``).
    """

    def _make(
        claims: dict[str, Any],
        alg: str = "RS256",
        key: str | None = None,
        kid: str | None = DEFAULT_KID,
    ) -> str:
        headers: dict[str, Any] = {}
        if kid is not None:
            headers["kid"] = kid

        if alg == "none":
            # python-jose does not sign "none"; encode the unsecured JWS manually.
            header = {"alg": "none", "typ": "JWT", **headers}
            segments = [
                base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"="),
                base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"="),
                b"",  # empty signature
            ]
            return b".".join(segments).decode("ascii")

        signing_key = key if key is not None else rsa_keypair.private_pem
        return jwt.encode(claims, signing_key, algorithm=alg, headers=headers)

    return _make


@pytest.fixture
def fake_jwks(
    rsa_keypair: RSAKeyPair,
    httpx_mock: Any,
) -> dict[str, Any]:
    """Serve the test public key as a JWKS document at ``DEFAULT_JWKS_URI``.

    Intercepts the adapter's JWKS download via ``pytest-httpx`` (no real network).
    Returns the JWKS dict so tests can inspect or extend it.
    """
    jwks = {"keys": [_public_jwk(rsa_keypair.public_key, DEFAULT_KID)]}
    httpx_mock.add_response(url=DEFAULT_JWKS_URI, json=jwks)
    return jwks
