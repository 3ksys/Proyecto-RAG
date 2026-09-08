"""OIDCAuthAdapter — OIDC/JWKS token verification (design §2.1/§2.2, B2.3).

The HEART of B2 security (mitigates R1: signature/auth bypass). Implements the
``AuthPort`` ABC with ``python-jose``. The ``jose``/``httpx`` SDKs live ONLY here
(hexagonal rule "Only adapters touch infrastructure SDKs").

Security invariants — NON-NEGOTIABLE (design §2.2, R1 + R-new3):

1. EXPLICIT asymmetric allowlist. ``jose.jwt.decode`` is ALWAYS called with
   ``algorithms=["RS256"]`` (hardcoded — never derived from the token header,
   never an empty list). ``alg=none`` and symmetric algorithms (``HS256`` etc.)
   are REJECTED. Crucially, the ``alg`` check runs on the UNVERIFIED header
   *before* the signing key is resolved or used — so a symmetric-confusion token
   (HS256 signed with the PUBLIC key as the HMAC secret) is rejected by ORDER,
   not by a downstream decode failure (the historical python-jose gotcha, R-new3).
2. ``iss`` / ``aud`` / ``exp`` / ``nbf`` validated, and the OPERATIVE options are the
   ``require_*`` ones plus the ``issuer=``/``audience=`` ARGUMENTS to ``jwt.decode``.
   ``verify_exp``/``verify_iss``/``verify_aud`` are set here but are **INERT** in this
   configuration — MEASURED with a probe against python-jose 3.5.0: with the matching
   ``require_*`` set to True, flipping a ``verify_*`` to False changes nothing, the
   token is still rejected. They are kept because they are correct-if-honoured, so a
   jose version that starts respecting them does not silently loosen this call.
   What they must NOT be is DESCRIBED as the control — a documented control that does
   nothing is unauditable, and the spec this change ships says so normatively
   (``backend-session-tokens`` §tolerancia-de-clock-skew-explicita-y-verificada).
   The concrete hazard, which is why the 4R rated this CRITICAL rather than a wording
   nit: ``_build_claims`` below checks only claim PRESENCE, never value match. So an
   engineer who removed ``require_aud``/``require_iss`` as "redundant" — believing the
   paragraph that used to sit here, which said ``verify_aud`` still catches a mismatch
   — would downgrade audience and issuer enforcement to presence-only, reopening the
   cross-audience gap this very comment claims to close. ``iss`` may be a TUPLE
   (identity-authz-and-areas §5, R5): Google's own "Verify the ID token"
   guidance says the value is ``accounts.google.com`` OR
   ``https://accounts.google.com``, and jose's ``issuer`` option accepts either
   a ``str`` or an iterable. The tuple is BUILT in ``Settings.oidc_issuers`` and
   passed by ``api/dependencies/__init__.py``; until the RISK-003 correction of
   2026-08-25 that composition root passed the raw ``str``, so this paragraph
   described a capability nothing in the process ever used and exactly one of
   the two spellings got a 401.
3. Invalid signature (signed with another key) → rejected.
4. JWKS cached in memory with a TTL; an unknown ``kid`` triggers ONE refresh
   (key rotation); if still absent → rejected.
5. ``iat`` is now REQUIRED (``require_iat: True`` — identity-authz-and-areas
   §5): revocation moved from a Valkey blacklist keyed by ``jti`` (retired —
   Google ID tokens never carry ``jti``) to ``users.tokens_valid_from``
   compared against ``iat`` in ``PostgresIdentityAdapter.resolve``
   (``infrastructure/persistence/postgres/identity_adapter.py``). That
   comparison already fails closed on a missing ``iat``; requiring ``iat``
   HERE, at the crypto layer, closes the gap one layer earlier — the identity
   adapter's own guard stays as defence-in-depth, not removed.
6. ``email_verified`` MUST be truthy (unconditional — both Keycloak and
   Cognito already emit it). ``hd`` MUST EXACTLY match one member of the
   configured Workspace domain set (``google_workspace_hds``, plural — a
   single org can span more than one Google Workspace domain) ONLY WHEN that
   set is non-empty — never by suffix, prefix, or wildcard (a domain-suffix
   match is a classic authentication bypass). Google-specific defense in
   depth so a personal (non-Workspace) Google account cannot even attempt the
   ``identity-provisioning`` email lookup. An empty ``google_workspace_hds``
   skips the ``hd`` check entirely (neither Keycloak nor Cognito ever emits
   ``hd``); ``Settings`` refuses to boot with a Google issuer and an empty
   domain set, so the skip is never reachable in the one deployment where it
   would matter.
7. Custom claims (``org_id``/``project_ids``/``roles_json``) parsed DEFENSIVELY
   into ``Claims``: any malformation (bad JSON, wrong shape, non-string values)
   → ``AuthenticationError`` (401), NEVER an unhandled exception (500).

SECURITY NOTE (design §3.2): exception messages are for the LOG only — the HTTP
handler returns a generic 401 without leaking the exact reason (no auth oracle).
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

import httpx
from jose import jwt
from jose.exceptions import JWTError

from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthenticationError
from mobeats_kb.ports.auth_port import AuthPort, Claims

# Asymmetric allowlist — the ONLY algorithm we ever pass to jose.jwt.decode.
# Hardcoded on purpose (R1/R-new3): never derived from the token header.
_ALLOWED_ALGORITHMS = ["RS256"]

# Algorithms we explicitly REJECT before touching the key. ``none`` (unsigned)
# and the symmetric HMAC family enable the algorithm-confusion attack (signing
# with the public verification key as an HMAC secret). The check is an allowlist
# (alg must be in _ALLOWED_ALGORITHMS); this set documents the classic offenders.
_PROHIBITED_ALGORITHMS = frozenset({"none", "HS256", "HS384", "HS512"})

# Claims that MUST be present on every accepted token.
# `jti` retired (identity-authz-and-areas §5): Google ID tokens never carry
# one, and revocation no longer depends on it (see module docstring point 5).
# `Claims.jti` still exists as a log-only field, filled defensively from
# whatever the token carries (empty string if absent).
_REQUIRED_STANDARD_CLAIMS = ("exp", "iss", "aud", "sub")
# `org_id` used to be required here too (Cognito custom claim). Retired by
# identity-authz-and-areas (design §7, "Refinamiento 1"): Google never emits
# it, and `get_current_claims` now resolves org_id/project_ids/roles from the
# database on every request regardless of what the token carries.

# Truthy spellings of `email_verified` accepted defensively — Google emits a
# real JSON boolean, but some IdPs have historically emitted the string
# "true". Anything else (False, "false", absent, 1, ...) is rejected.
_TRUTHY_EMAIL_VERIFIED = (True, "true", "True")

# Anti-stampede / DoS-amplification guard (audit: blacklist-jwks-hexagonal).
# Minimum seconds between two unknown-kid-triggered JWKS refreshes. An
# unauthenticated attacker can forge tokens with random (attacker-controlled)
# kids; without this guard each one would force an outbound IdP fetch, amplifying
# load onto Keycloak/Cognito and potentially tripping rate limits that break
# legitimate auth. Inside this window, an unknown kid rejects WITHOUT a refresh.
# A real key rotation is still picked up once the window elapses (well under the
# 1h cache TTL), so legitimate rotation is unaffected.
_JWKS_UNKNOWN_KID_REFRESH_MIN_INTERVAL = 10.0


class OIDCAuthAdapter(AuthPort):
    """Verify OIDC JWTs against a cached JWKS, then enforce the claim contract.

    OIDC-agnostic on ``issuer``/``audience``/``jwks_uri``: swapping Keycloak
    (local) → Google (AWS/production, identity-authz-and-areas S2) changes
    only those values plus ``google_workspace_hds`` — zero code (design §0,
    §5, §7 S2, R6).

    ``email_verified`` enforcement is unconditional — both Keycloak and
    Cognito already emit it, so it costs nothing and rejects a real gap
    everywhere. ``hd`` enforcement is CONDITIONAL on ``google_workspace_hds``
    being configured (see ``_require_workspace_domain``'s own docstring for
    the full reasoning): empty means "no Workspace domain to check" (the
    truthful Keycloak/Cognito state, neither ever emits ``hd``), and
    ``Settings`` refuses to boot with a Google issuer and an empty domain set —
    so the check is never silently absent in the one deployment where it
    matters.
    """

    def __init__(
        self,
        issuer: str | tuple[str, ...],
        audience: str,
        jwks_uri: str,
        google_workspace_hds: tuple[str, ...],
        jwks_cache_ttl: int = 3600,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._issuer = issuer
        self._audience = audience
        self._jwks_uri = jwks_uri
        self._google_workspace_hds = google_workspace_hds
        self._jwks_cache_ttl = jwks_cache_ttl
        self._http_client = http_client
        # kid → JWK dict. Empty until the first fetch.
        self._jwks_by_kid: dict[str, dict[str, Any]] = {}
        self._jwks_fetched_at: float = 0.0
        # Timestamp of the last refresh TRIGGERED by an unknown kid (anti-stampede).
        # -inf so the very first unknown kid is always allowed to refresh (rotation).
        self._last_unknown_kid_refresh_at: float = float("-inf")

    async def verify_token(self, token: str) -> Claims:
        """Verify a JWT and return its decoded ``Claims`` (or raise 401)."""
        # 1. Read the UNVERIFIED header — alg/kid — WITHOUT trusting it yet.
        header = self._unverified_header(token)
        alg = header.get("alg")
        kid = header.get("kid")

        # 2. ALGORITHM ALLOWLIST — runs BEFORE the key is resolved/used (R-new3).
        #    A symmetric-confusion token with a valid kid is rejected HERE, by
        #    order, not by a later decode failure.
        if alg not in _ALLOWED_ALGORITHMS:
            raise AuthenticationError(f"prohibited or unsupported algorithm: {alg!r}")

        # 3. Resolve the public key by kid (refresh JWKS once on an unknown kid).
        key = await self._resolve_key(kid)

        # 4. Verify signature + standard claims in one shot. ``algorithms`` is the
        #    HARDCODED allowlist — never the header value, never an empty list.
        try:
            payload: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=_ALLOWED_ALGORITHMS,
                audience=self._audience,
                issuer=self._issuer,
                options={
                    # Defense in depth (audit C1): python-jose 3.5.0's
                    # _validate_aud RETURNS EARLY when 'aud' is absent (the raise
                    # is commented out upstream), so verify_aud=True alone does NOT
                    # reject a token that simply OMITS aud — it only catches a
                    # mismatch. require_aud forces jose to reject the ABSENCE at the
                    # crypto layer, so aud enforcement no longer rests SOLELY on the
                    # _build_claims loop (which would be a single point of failure a
                    # refactor could silently remove). Same for iss/sub/exp: their
                    # presence is now enforced by jose AND by _build_claims.
                    "require_exp": True,
                    "require_aud": True,
                    "require_iss": True,
                    "require_sub": True,
                    # identity-authz-and-areas §5: iat is now MANDATORY. Revocation
                    # by tokens_valid_from (PostgresIdentityAdapter.resolve) needs
                    # iat to compare against; a token with none used to sail through
                    # this layer and rely solely on the identity adapter's own
                    # fail-closed guard. Requiring it here closes the gap one layer
                    # earlier — that guard stays as defence-in-depth, not removed.
                    "require_iat": True,
                    "verify_aud": True,
                    "verify_iss": True,
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_signature": True,
                    # at_hash liga el ID token al access token (OIDC) y SOLO tiene sentido para
                    # un cliente que recibe AMBOS tokens. Acá el ID token llega como Bearer SIN
                    # el access token, así que python-jose (verify_at_hash=True por defecto), al
                    # ver el at_hash que el IdP incluye en el ID token, lanza "No access_token
                    # provided to compare against at_hash claim" → 401. Lo desactivamos: la firma
                    # RS256 ya garantiza integridad y aud/iss/exp/nbf/iat se siguen validando;
                    # at_hash no aporta nada a un resource server que valida el ID token. (No
                    # saltaba con Keycloak porque el front mandaba el access token, que no trae
                    # at_hash.)
                    #
                    # `jti` YA NO figura en esa lista (corrección READ-008): esta razón lo citaba
                    # como claim todavía validado, y desde identity-authz-and-areas §5 no lo es —
                    # la blacklist keyed por `jti` fue retirada porque los ID tokens de Google no
                    # traen `jti`, y no hay ningún `verify_jti`/`require_jti` acá. Enumerar un
                    # control inexistente entre las razones para apagar otro control es
                    # exactamente el argumento que no se puede auditar.
                    "verify_at_hash": False,
                },
            )
        except JWTError as exc:
            # Invalid signature, expired, bad iss/aud, future nbf — all → 401.
            raise AuthenticationError(f"token validation failed: {exc}") from exc

        # 5. Enforce required claims + map custom claims DEFENSIVELY.
        return self._build_claims(payload)

    # --------------------------------------------------------------------- #
    # JWKS handling (cache + rotation)                                      #
    # --------------------------------------------------------------------- #

    def _unverified_header(self, token: str) -> dict[str, Any]:
        """Parse the JWT header WITHOUT verifying the signature.

        ``jose`` is untyped (no py.typed), so ``get_unverified_header`` returns
        ``Any``; we re-type it explicitly at this adapter boundary so the untyped
        surface never leaks past infrastructure (mypy strict stays clean).
        """
        try:
            header: dict[str, Any] = jwt.get_unverified_header(token)
        except JWTError as exc:
            raise AuthenticationError(f"malformed token header: {exc}") from exc
        return header

    async def _resolve_key(self, kid: str | None) -> dict[str, Any]:
        """Return the JWK for ``kid``, refreshing the JWKS once if it is unknown."""
        if kid is None:
            raise AuthenticationError("token header missing 'kid'")

        if self._cache_is_empty_or_stale():
            await self._refresh_jwks()

        key = self._jwks_by_kid.get(kid)
        if key is None and self._unknown_kid_refresh_allowed():
            # Unknown kid → assume key rotation → refresh ONCE and retry.
            # Rate-limited (anti-stampede): we refresh on the FIRST unknown kid in
            # the window (so a LEGITIMATE key rotation is picked up promptly), but
            # any further unknown kid within the window is rejected WITHOUT a fetch.
            # So a flood of attacker-controlled random kids amplifies into AT MOST
            # one outbound IdP request per window, not one per token.
            self._last_unknown_kid_refresh_at = time.monotonic()
            await self._refresh_jwks()
            key = self._jwks_by_kid.get(kid)

        if key is None:
            raise AuthenticationError(f"no signing key found for kid {kid!r}")
        return key

    def _unknown_kid_refresh_allowed(self) -> bool:
        """True only if no unknown-kid refresh happened within the recent window."""
        elapsed = time.monotonic() - self._last_unknown_kid_refresh_at
        return elapsed >= _JWKS_UNKNOWN_KID_REFRESH_MIN_INTERVAL

    def _cache_is_empty_or_stale(self) -> bool:
        if not self._jwks_by_kid:
            return True
        return (time.monotonic() - self._jwks_fetched_at) >= self._jwks_cache_ttl

    async def _refresh_jwks(self) -> None:
        """Download the JWKS and rebuild the kid → JWK cache."""
        try:
            if self._http_client is not None:
                response = await self._http_client.get(self._jwks_uri)
            else:
                async with httpx.AsyncClient() as client:
                    response = await client.get(self._jwks_uri)
            response.raise_for_status()
            document = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # Unreachable / non-JSON JWKS → cannot validate → 401 (never a 500).
            raise AuthenticationError(f"JWKS fetch failed: {exc}") from exc

        keys = document.get("keys", []) if isinstance(document, dict) else []
        self._jwks_by_kid = {
            jwk["kid"]: jwk for jwk in keys if isinstance(jwk, dict) and "kid" in jwk
        }
        self._jwks_fetched_at = time.monotonic()

    # --------------------------------------------------------------------- #
    # Claim mapping (defensive — mitigates R4 on the consumer side)         #
    # --------------------------------------------------------------------- #

    @staticmethod
    def _require_uuid(value: str, field: str) -> str:
        """Validate and CANONICALIZE ``value`` as a UUID; raise AuthenticationError if not.

        DESIGN DECISION (B3.0, G1, design §0.2 + finding B3.0-1):
          ``Claims.org_id`` and each element of ``project_ids`` MUST be valid UUIDs
          before they reach the RLS ``::uuid`` cast in Postgres. If a non-UUID value
          arrives at the cast, Postgres raises an invalid-input-syntax error which
          surfaces as HTTP 500. This method converts that 500 into a clean 401 at
          the authentication boundary — BEFORE any SQL is executed.

          CANONICALIZATION (B3.0-1 fix): Python's ``uuid.UUID()`` accepts several
          non-canonical forms that Postgres ``::uuid`` REJECTS:
            - URN form:          ``urn:uuid:550e8400-...``  → Postgres rejects
            - Braces form:       ``{550e8400-...}``         → Postgres rejects
            - Hex without dashes: ``550e8400e29b...``       → Postgres rejects
            - Uppercase:          ``550E8400-E29B-...``     → Postgres accepts
                                                               (case-insensitive),
                                                               but canonical is lower

          The previous implementation returned ``value`` (the original string)
          unchanged. This caused HTTP 500 whenever a JWT carried any of these forms.
          The fix: return ``str(uuid.UUID(value))`` which ALWAYS produces the
          canonical 8-4-4-4-12 lower-case form that ``::uuid`` accepts.

          ``Claims.org_id`` stays ``str`` — the type of the value object is unchanged.
          ``set_tenant_guc`` receives the canonical string and passes it to
          ``set_config`` without conversion. The RLS cast ``::uuid`` always succeeds.
        """
        try:
            canonical = uuid.UUID(value)
        except (ValueError, AttributeError, TypeError) as exc:
            raise AuthenticationError(f"claim {field} is not a valid uuid: {value!r}") from exc
        return str(canonical)

    def _build_claims(self, payload: dict[str, Any]) -> Claims:
        """Map a verified payload to ``Claims``; any malformation → 401, not 500.

        identity-authz-and-areas (design §7, "Refinamiento 1"): custom claims
        (``org_id``/``project_ids``/``roles_json``) are now OPTIONAL, not
        required. Google never emits them; Cognito still does today and this
        adapter now IGNORES them either way — ``get_current_claims``
        (``api/middleware/auth.py``) overwrites ``org_id``/``project_ids``/
        ``roles`` with the database-resolved values immediately after this
        call returns. Whatever this method returns for those three fields is
        a placeholder that never reaches a handler unmodified.
        """
        # Required standard claims — SECOND layer. jose's require_* already rejects
        # a missing exp/aud/iss/sub at decode (see verify_token options); this loop
        # is the redundant adapter-side guard. Keep BOTH: removing aud here without
        # the require_aud option would reopen the C1 cross-audience bypass.
        for name in _REQUIRED_STANDARD_CLAIMS:
            if payload.get(name) in (None, ""):
                raise AuthenticationError(f"missing required claim: {name}")

        self._require_email_verified(payload)
        self._require_workspace_domain(payload)

        roles = self._parse_roles(payload.get("roles_json"))
        project_ids = self._parse_project_ids(payload.get("project_ids"))

        try:
            exp = int(payload["exp"])
        except (TypeError, ValueError) as exc:
            raise AuthenticationError("claim 'exp' is not an integer") from exc

        # B3.0 (G1): validate org_id and every project_id as UUID at the border,
        # ONLY when present — identity resolution replaces both right after,
        # so an absent org_id (every Google token) is no longer an error here.
        # Claims.org_id stays str — the type of the value object is unchanged.
        raw_org_id = payload.get("org_id")
        org_id = self._require_uuid(str(raw_org_id), "org_id") if raw_org_id else ""
        validated_project_ids = tuple(self._require_uuid(p, "project_ids[]") for p in project_ids)

        return Claims(
            sub=str(payload["sub"]),
            org_id=org_id,
            project_ids=validated_project_ids,
            roles=roles,
            # jti retired as a required claim (identity-authz-and-areas §5) — Google
            # ID tokens never carry one. Kept defensively as a log-only field.
            jti=str(payload.get("jti", "")),
            exp=exp,
            raw=payload,
        )

    def _require_email_verified(self, payload: dict[str, Any]) -> None:
        """``email_verified`` MUST be truthy (identity-authz-and-areas §5).

        This is a distinct, named check (not folded into the generic
        ``_REQUIRED_STANDARD_CLAIMS`` loop) because it needs its own message:
        an unverified email is an AUTHORIZATION-flavoured rejection (D6's
        email lookup would otherwise resolve identity for an address the IdP
        itself does not vouch for), not a "malformed token" one.
        """
        if payload.get("email_verified") not in _TRUTHY_EMAIL_VERIFIED:
            raise AuthenticationError(
                "claim 'email_verified' is not true — identity resolution looks "
                "the person up by email, and the IdP has not vouched for this one"
            )

    def _require_workspace_domain(self, payload: dict[str, Any]) -> None:
        """``hd`` MUST EXACTLY match ONE member of ``google_workspace_hds``.

        (multi-domain-workspace-access): rewritten from a single-string
        equality check to EXACT membership in an enumerated set — a real
        Tekiio Workspace login was rejected because the account's `hd`
        (``tekiio.com``) did not equal the ONE domain then configured
        (``tekiio.com.ar``), even though both domains belong to the SAME
        organization. Membership is ALWAYS exact — never suffix, prefix, or
        wildcard: a domain-suffix match (``hd.endswith(domain)``) is a
        classic authentication bypass and would let an attacker-controlled
        ``evil-tekiio.com`` or an unrelated tenant's ``sub.tekiio.com``
        through. Widening the trust boundary must be bought for something;
        suffix matching buys nothing this change's motivation requires.

        When ``google_workspace_hds`` is EMPTY this check is a no-op — an
        empty set means "no Workspace domain configured", the truthful
        state for Keycloak (local) and Cognito (still live in some
        environments during the S1->S2 transition): NEITHER emits ``hd`` at
        all, so rejecting on it would reject every token from those IdPs,
        and the resulting message would be nonsense to whoever reads it —
        those IdPs were never Workspace-scoped restrictions in the first
        place; their own client configuration is what restricts who can log
        in.

        This is NOT a silent hole: ``Settings`` (``api/settings.py``) refuses
        to start when ``oidc_issuer`` names Google and the FILTERED
        ``google_workspace_hds`` is empty
        (``_require_google_workspace_hd_when_google_is_the_issuer``). So the
        ONE environment where skipping this check would matter — a real
        Google-issuer deployment with no domain configured — is unstartable
        before it can ever call ``verify_token``. Skipping here is correct
        specifically BECAUSE the dangerous case is closed one layer up, at
        boot, not despite it.

        When ``google_workspace_hds`` IS configured (the real Google
        deployment), the checks below are unconditional: Google emits ``hd``
        ONLY for accounts that belong to a Workspace domain — a personal
        ``@gmail.com`` account carries NO ``hd`` claim at all. That absence
        means "this is not a Workspace account", a legitimate AUTHORIZATION
        rejection, not a malformed or missing standard claim — so the message
        names the real cause instead of "missing required claim" (which would
        send whoever reads the log looking for a broken token, not a personal
        account). Either rejection message enumerates EVERY configured
        domain, never just one: with more than one domain configured, naming
        only one would leave an operator unable to tell whether the token's
        ``hd`` was allowed under a DIFFERENT configured entry.
        """
        if not self._google_workspace_hds:
            return
        hd = payload.get("hd")
        if not hd:
            raise AuthenticationError(
                "account is not part of any of the configured Workspace domains "
                f"{self._google_workspace_hds!r} — the token carries no 'hd' claim "
                "at all, which is how Google marks a personal (non-Workspace) "
                "account, not a malformed token",
                code="unauthorized_domain",
            )
        if hd not in self._google_workspace_hds:
            raise AuthenticationError(
                "account is not part of any of the configured Workspace domains "
                f"{self._google_workspace_hds!r} (token hd={hd!r})",
                code="unauthorized_domain",
            )

    @staticmethod
    def _parse_roles(raw: Any) -> dict[str, str]:
        """Parse ``roles_json`` (a JSON string) into a ``{project_id: role}`` dict.

        DEFENSIVE: a non-string, unparseable JSON, or non-object shape → 401 (never
        a json.loads crash → 500). Non-string values are coerced to ``str`` so an
        odd value maps to ``Role.NONE`` downstream rather than crashing.
        """
        if raw is None:
            return {}
        if not isinstance(raw, str):
            raise AuthenticationError("claim 'roles_json' must be a JSON string")
        try:
            parsed = json.loads(raw)
        except (ValueError, TypeError) as exc:
            raise AuthenticationError("claim 'roles_json' is not valid JSON") from exc
        if not isinstance(parsed, dict):
            raise AuthenticationError("claim 'roles_json' must decode to an object")
        # Coerce keys and values to str defensively (odd values → Role.NONE later).
        return {str(k): str(v) for k, v in parsed.items()}

    @staticmethod
    def _parse_project_ids(raw: Any) -> tuple[str, ...]:
        """Parse ``project_ids`` (a multivalued claim) into a tuple of strings.

        DEFENSIVE: a single string is wrapped; a list is coerced element-by-element
        to ``str``; anything else → 401. Never raises an unhandled exception.
        """
        if raw is None:
            return ()
        if isinstance(raw, str):
            return (raw,)
        if isinstance(raw, (list, tuple)):
            return tuple(str(item) for item in raw)
        raise AuthenticationError("claim 'project_ids' has an unexpected shape")
