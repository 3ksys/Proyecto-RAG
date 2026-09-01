"""RS256SessionTokenAdapter — issues and verifies the app's own session token.

## WIRED, and what selects it

Registered in the composition root: ``get_auth_port`` returns this adapter when
``Settings.session_auth_enabled`` is true (the four ``SESSION_TOKEN_*`` values
configured), and the IdP's ID-token validator otherwise. That is a boot-time
selection from configuration, NOT an in-request fallback — design D6 requires the
middleware to accept exactly one token shape, and it does.

``api/middleware/auth.py`` branches on the SAME predicate to decide how to resolve
identity: by ``users.id`` for this token, by ``email`` for the IdP's. They read one
predicate precisely so they cannot disagree about which mode is live.

(This section said "NOT WIRED YET, on purpose" until the 4R caught it. That was true
for B1 and stopped being true when B2 landed inside the same change. A reader who
trusted it would have treated this file — which signs the app's session credential —
as dead code awaiting a future step.)

## Why RS256

PRD :117 specifies RS256. Beyond compliance it buys a real property: verifying
needs only the PUBLIC key, so a second service that has to validate sessions never
receives signing material. ``_ALLOWED_ALGORITHMS`` is a one-element allowlist for
the same reason ``OIDCAuthAdapter`` uses one — see the algorithm-confusion note on
``verify_token``.

## What this token is NOT allowed to become

Adding ``org_id``/``project_ids``/``roles`` here would be a regression, not a
feature: authorization is resolved from Postgres per request
(``IdentityResolverPort``), which is what makes revocation real-time as PRD :122
requires. An 8 h token carrying permissions would keep asserting them for 8 h
after an admin removed them. ``test_issued_token_carries_no_authorization_claims``
pins the absence.
"""

from __future__ import annotations

import time
import uuid
from typing import Any

from jose import JWTError, jwt

from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthenticationError
from mobeats_kb.ports.auth_port import AuthPort, Claims
from mobeats_kb.ports.session_token_port import IssuedSession, SessionTokenIssuerPort

# HARDCODED allowlist — never the token header's value, never empty.
_ALLOWED_ALGORITHMS = ["RS256"]

# Claims this token cannot be valid without. ``jti`` is required here even though
# the Google path had to give it up: we mint it ourselves, so per-token revocation
# stays possible instead of being structurally impossible.
_REQUIRED_CLAIMS = ("iss", "aud", "sub", "jti", "iat", "exp")


class RS256SessionTokenAdapter(AuthPort, SessionTokenIssuerPort):
    """Signs and verifies the application's own session token with RS256."""

    def __init__(
        self,
        *,
        private_key_pem: str,
        signing_kid: str,
        verification_keys: dict[str, str],
        issuer: str,
        audience: str,
        ttl_seconds: int,
        leeway_seconds: int = 0,
    ) -> None:
        """Construct the adapter, refusing a signer that cannot verify itself.

        ``verification_keys`` is the trusted set (design D4-D6): the CURRENT
        public key keyed by ``signing_kid``, and — during a rotation overlap —
        the PREVIOUS one keyed by its own kid. ``issue()`` always signs with
        ``signing_kid``; ``verify_token`` resolves the key by the token's own
        ``kid`` header against this set, never a fallback.

        The composition-root guard below kills "signs with a key it cannot
        verify" at construction, the earliest point a half-wired rotation can be
        caught, rather than the first request that hits it.
        """
        if signing_kid not in verification_keys:
            raise ValueError(
                f"signing_kid {signing_kid!r} is not present in verification_keys "
                f"({sorted(verification_keys)}). A signer must always be able to "
                "verify the tokens it issues."
            )
        self._private_key_pem = private_key_pem
        self._signing_kid = signing_kid
        self._verification_keys = verification_keys
        self._issuer = issuer
        self._audience = audience
        self._ttl_seconds = ttl_seconds
        self._leeway_seconds = leeway_seconds

    # ------------------------------------------------------------------ #
    # SessionTokenIssuerPort                                             #
    # ------------------------------------------------------------------ #

    def issue(self, *, user_id: str) -> IssuedSession:
        """Mint a token for ``user_id``. See the port for the claim contract."""
        issued_at = int(time.time())
        expires_at = issued_at + self._ttl_seconds
        payload = {
            "iss": self._issuer,
            "aud": self._audience,
            "sub": user_id,
            "jti": uuid.uuid4().hex,
            "iat": issued_at,
            "exp": expires_at,
        }
        token = jwt.encode(
            payload,
            self._private_key_pem,
            algorithm=_ALLOWED_ALGORITHMS[0],
            headers={"kid": self._signing_kid},
        )
        return IssuedSession(token=token, expires_at=expires_at)

    # ------------------------------------------------------------------ #
    # AuthPort                                                           #
    # ------------------------------------------------------------------ #

    async def verify_token(self, token: str) -> Claims:
        """Verify a session token and return its ``Claims``, or raise 401.

        Order matters, and it is now THREE steps, not two. The algorithm allowlist
        is checked against the UNVERIFIED header BEFORE the key is handed to the
        decoder, which is what stops the algorithm-confusion attack (HMAC the
        token using the PUBLIC key as the shared secret). Then the verification
        key is resolved by the token's OWN ``kid`` header (design D4-D6) — still
        before the decoder runs, and still off the unverified header, exactly like
        ``alg``. Relying on a later decode failure would mean a key had already
        been used in the wrong role, or the wrong key had already been tried.
        """
        try:
            header: dict[str, Any] = jwt.get_unverified_header(token)
        except JWTError as exc:
            raise AuthenticationError(f"malformed token header: {exc}") from exc

        alg = header.get("alg")
        if alg not in _ALLOWED_ALGORITHMS:
            raise AuthenticationError(f"prohibited or unsupported algorithm: {alg!r}")

        # `kid` is attacker-controlled JSON (design D6). The `isinstance` check
        # MUST come first: a `dict`/`list` value is unhashable, so `or`'s
        # short-circuit is what stops it from ever reaching the mapping lookup
        # and raising `TypeError` — a 500 on an auth path, not the intended 401.
        # Absent, empty, non-string, or simply unknown are all the SAME
        # rejection: there is no fallback to "try the only/current key".
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid or kid not in self._verification_keys:
            raise AuthenticationError(f"unknown or missing kid: {kid!r}")

        public_key_pem = self._verification_keys[kid]

        try:
            payload: dict[str, Any] = jwt.decode(
                token,
                public_key_pem,
                algorithms=_ALLOWED_ALGORITHMS,
                audience=self._audience,
                issuer=self._issuer,
                options={
                    # THE OPERATIVE FLAGS ARE THE `require_*` ONES. Measured with a
                    # probe against python-jose 3.5.0 while mutation-testing this
                    # class: with `require_exp`/`require_iss`/`require_aud` set to
                    # True, flipping the matching `verify_exp`/`verify_iss`/
                    # `verify_aud` to False changes NOTHING — an expired token, a
                    # wrong issuer and a wrong audience are all still rejected
                    # ("Signature has expired", "Invalid issuer", "Invalid
                    # audience"). Those three `verify_*` entries are therefore
                    # INERT in this configuration.
                    #
                    # They are kept rather than deleted for two reasons: they are
                    # harmless, and they are correct-if-honoured, so a jose version
                    # that starts respecting them does not silently loosen this
                    # call. What they must NOT be is *described* as the control —
                    # a documented control that does nothing is unauditable, which
                    # is the same defect class as the `pkce_method` no-op this repo
                    # already shipped once on the frontend.
                    #
                    # `require_aud` additionally covers a real gap: jose's
                    # _validate_aud RETURNS EARLY when `aud` is absent, so aud
                    # enforcement cannot rest on a verify flag at all.
                    "require_exp": True,
                    "require_iat": True,
                    "require_iss": True,
                    "require_aud": True,
                    "require_sub": True,
                    "require_jti": True,
                    # verify_signature is NOT inert — mutation killed it.
                    "verify_signature": True,
                    "verify_aud": True,
                    "verify_iss": True,
                    "verify_exp": True,
                    "verify_nbf": True,
                    # EXPLICIT clock-skew tolerance rather than the library's
                    # default. A configured-but-ignored option is a silent no-op
                    # (this repo already shipped one), so
                    # test_clock_skew_leeway_is_actually_applied asserts that this
                    # value CHANGES an outcome, not merely that it is set.
                    "leeway": self._leeway_seconds,
                },
            )
        except JWTError as exc:
            raise AuthenticationError(f"session token validation failed: {exc}") from exc

        return self._build_claims(payload)

    # ------------------------------------------------------------------ #
    # Internals                                                          #
    # ------------------------------------------------------------------ #

    def _build_claims(self, payload: dict[str, Any]) -> Claims:
        """Map a verified payload to ``Claims``, fail-closed.

        Defence in depth over the ``require_*`` options above: those are enforced
        by the library, and a library upgrade that changed their behaviour would
        otherwise silently remove the only check. The two layers are deliberate
        duplication, the same arrangement ``OIDCAuthAdapter._build_claims`` uses.
        """
        for claim in _REQUIRED_CLAIMS:
            if claim not in payload:
                raise AuthenticationError(f"missing required claim: {claim}")

        sub = str(payload["sub"]).strip()
        if not sub:
            raise AuthenticationError("sub is blank")

        jti = str(payload["jti"]).strip()
        if not jti:
            raise AuthenticationError("jti is blank")

        try:
            exp = int(payload["exp"])
        except (TypeError, ValueError) as exc:
            raise AuthenticationError("exp is not an integer") from exc

        # org_id / project_ids / roles stay EMPTY by contract (design D4): the
        # middleware overwrites them from IdentityResolverPort on every request.
        # Empty is also the fail-safe value — it grants nothing — so a caller that
        # wrongly used these instead of the resolved identity would be denied
        # rather than over-privileged.
        return Claims(
            sub=sub,
            org_id="",
            project_ids=(),
            roles={},
            jti=jti,
            exp=exp,
            raw=payload,
        )
