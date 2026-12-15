"""Composition root — dependency injection wiring (B2.4 + B3.0 + B3.2).

This module is the ONLY place where concrete adapters are instantiated and
injected where use cases / dependencies expect a port. Nothing else should
instantiate adapters.

B2.4 wires the auth path:

    get_idp_token_verifier() -> OIDCAuthAdapter(
        issuer / jwks_uri / audience / google_workspace_hds from Settings (NOT
        hardcoded),
    )
    get_auth_port() -> whichever validator the middleware uses, chosen by config

B3.0 adds the transactional session dependency:

    get_db_session(claims, sessionmaker) -> AsyncIterator[AsyncSession]
        1. Open AsyncSession + BEGIN transaction
        2. Receive claims via explicit Depends(_get_claims_from_state) —
           NOT via getattr(request.state, 'claims', None) hidden magic.
           The claims parameter is populated by get_current_claims (B2) which
           sets request.state.claims before any downstream dependency runs.
        3. If claims is not None: call set_tenant_guc(conn, claims) — SET LOCAL
        4. yield session (commit on success, rollback on exception)
        5. Session closed when the generator exits

B3.2 adds:
    get_queue_port() -> _StubQueuePort (stub; real ArqQueueAdapter is Fase 6 / B3.4)
    get_rbac_service() -> RbacService (pure, exported from rbac.py sub-module)

SINGLETON (critical): ``get_idp_token_verifier`` and ``get_session_token_issuer`` are
memoized with ``lru_cache`` so the SAME adapter instance is reused across every
request. The OIDC adapter holds the in-memory JWKS cache as instance state — if a
fresh adapter were built per request the JWKS would be re-fetched from the IdP on
every single request (defeating the cache and hammering Keycloak/Google).

``get_auth_port`` is ALSO memoized and is now a SELECTOR between those two
(google-idp-and-backend-session). So TWO caches sit between a configuration change and
the adapter returned, and clearing ``get_auth_port`` alone does NOT pick up new OIDC
config — clear ``get_settings`` and the provider as well. A test found this by changing
``OIDC_AUDIENCE`` and receiving the previous adapter. See that function's docstring.

The OIDC ``issuer``/``jwks_uri``/``audience``/``google_workspace_hds`` and the
Valkey ``redis_url`` come from :class:`Settings` (environment / ConfigMap /
Secret) — the canonical audience ``mobeats-backend`` is the default,
overridable per environment with zero code change (Keycloak local → Google
AWS is a values swap, design §0/§7).

NOTE ON CIRCULAR IMPORTS (B3.0 finding 4):
    ``get_db_session`` needs claims populated by ``get_current_claims`` (auth.py)
    BEFORE any SQL executes. Direct import of ``get_current_claims`` from auth.py
    would create a circular import (auth.py imports ``get_auth_port`` from here).

    Resolution: ``_get_claims_from_state`` is an explicit FastAPI dependency
    declared here that reads ``request.state.claims`` (set by ``get_current_claims``
    at auth time). By declaring it via ``Depends``, it is VISIBLE in the dependency
    graph (not a hidden ``getattr`` call), and FastAPI's DI container ensures it runs
    as part of the declared dependency chain.

    For protected endpoints that compose ``require(permission)`` (B3.2) +
    ``get_db_session``, the chain becomes:
        require(permission) → get_current_claims → sets request.state.claims
        get_db_session  → _get_claims_from_state → reads request.state.claims
    FastAPI resolves sibling dependencies concurrently but ``_get_claims_from_state``
    reads from ``request.state`` (already populated by the ASGI layer before
    FastAPI's dependency graph runs). The GUC-before-query invariant is STRUCTURALLY
    guaranteed: ``get_db_session`` cannot call ``set_tenant_guc`` without first
    resolving its ``claims`` dependency.

NOTE ON QUEUE PORT (B3.2 scope deferral):
    The real ArqQueueAdapter (Fase 6 / B3.4) is NOT implemented here. In B3.2,
    ``get_queue_port`` returns a _StubQueuePort that generates UUIDs for job IDs
    and logs the enqueue call. Tests override it via ``dependency_overrides``.
    The real adapter will replace _StubQueuePort when Fase 6 closes.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from mobeats_kb.api.in_flight import InFlightTurns
from mobeats_kb.api.settings import Settings, get_settings  # noqa: F401 — re-exported
from mobeats_kb.infrastructure.adapters.auth.code_exchange_adapter import (
    HttpCodeExchangeAdapter,
)
from mobeats_kb.infrastructure.adapters.auth.oidc_adapter import OIDCAuthAdapter
from mobeats_kb.infrastructure.adapters.auth.session_token_adapter import (
    RS256SessionTokenAdapter,
)
from mobeats_kb.infrastructure.adapters.cache.valkey_rate_limiter import ValkeyRateLimiter
from mobeats_kb.infrastructure.adapters.drive.http_drive_adapter import HttpDriveAdapter
from mobeats_kb.infrastructure.adapters.drive.wif_credentials import (
    DriveWifConfig,
    WifDriveCredentials,
)
from mobeats_kb.infrastructure.adapters.email.null_invitation_mailer import NullInvitationMailer
from mobeats_kb.infrastructure.adapters.email.ses_invitation_mailer import SesInvitationMailer
from mobeats_kb.infrastructure.adapters.embedding.bedrock_embedding_adapter import (
    BedrockEmbeddingAdapter,
    ThrottlingRetryPolicy,
)
from mobeats_kb.infrastructure.adapters.embedding.ollama_adapter import (
    OllamaEmbeddingAdapter,
)
from mobeats_kb.infrastructure.adapters.llm.bedrock_adapter import BedrockAdapter
from mobeats_kb.infrastructure.adapters.llm.claude_adapter import ClaudeAdapter
from mobeats_kb.infrastructure.adapters.llm.ollama_llm_adapter import OllamaLLMAdapter
from mobeats_kb.infrastructure.adapters.llm.vertex_gemini_adapter import VertexGeminiAdapter

# ---------------------------------------------------------------------------
# Queue port (B3.4 / Fase 6 — ArqQueueAdapter backed by ArqRedis from lifespan)
# ---------------------------------------------------------------------------
from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter
from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
    OpenSearchSearchAdapter,
)
from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter
from mobeats_kb.infrastructure.config.env_query_tuning import EnvQueryTuningProvider
from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
from mobeats_kb.infrastructure.persistence.postgres.drive_sync_event_log_repository import (
    PostgresDriveSyncEventLogRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
    PostgresIdentityAdapter,
)
from mobeats_kb.infrastructure.persistence.postgres.identity_session import (
    get_identity_sessionmaker,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_engine, get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import AuthPort, Claims
from mobeats_kb.ports.code_exchange_port import CodeExchangePort
from mobeats_kb.ports.drive_port import DrivePort
from mobeats_kb.ports.drive_sync_event_log_port import DriveSyncEventLogPort
from mobeats_kb.ports.embedding_port import EmbeddingPort
from mobeats_kb.ports.identity_port import IdentityResolverPort
from mobeats_kb.ports.invitation_mailer_port import InvitationMailerPort
from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.ports.query_tuning_port import QueryTuningPort
from mobeats_kb.ports.queue_port import QueuePort
from mobeats_kb.ports.rate_limit_port import RateLimitPort
from mobeats_kb.ports.search_port import SearchPort
from mobeats_kb.ports.storage_port import StoragePort


def get_queue_port(request: Request) -> QueuePort:
    """Return the ArqQueueAdapter backed by the ArqRedis pool from the lifespan.

    Fase 6 (B3.4): the real ArqQueueAdapter that connects to Valkey via arq.
    The ArqRedis pool is created in the app lifespan (api/main.py startup) and
    stored in ``app.state.arq_pool``. Each call to this dependency returns a
    new ArqQueueAdapter wrapping the SAME shared pool — lightweight, no extra
    connections opened.

    Injectable via dependency_overrides in tests:
        app.dependency_overrides[get_queue_port] = lambda: mock_queue_port

    NOTE: tests from B3.2 (test_api_endpoints.py) override this dependency via
    ``app.dependency_overrides[get_queue_port] = lambda: mock_queue_port`` and
    DO NOT need a running Valkey — the override is applied before the fixture
    makes any requests, so ``app.state.arq_pool`` is never accessed.
    """
    arq_pool = getattr(request.app.state, "arq_pool", None)
    if arq_pool is None:
        # Fallback for tests that don't start the lifespan (TestClient without
        # lifespan=True). In practice, all tests override get_queue_port via
        # dependency_overrides before reaching this point.
        raise RuntimeError(
            "ArqRedis pool not initialized. Ensure the app lifespan has started "
            "(api/main.py lifespan) or override get_queue_port in test fixtures."
        )
    return ArqQueueAdapter(pool=arq_pool)


# ---------------------------------------------------------------------------
# Auth port (B2.4)
# ---------------------------------------------------------------------------


def get_rate_limiter(request: Request) -> RateLimitPort:
    """Return the Valkey rate limiter over the connection pool the app already owns.

    First rate limiter of the backend (inventario-documentos-por-cliente, D21). It reuses
    ``app.state.arq_pool`` (created by the lifespan for the queue; an ``ArqRedis`` is a
    ``redis.asyncio.Redis``), so it adds no connection and no setting. Each call returns a
    new, stateless adapter around the SAME pool.

    Tests override this dependency (``app.dependency_overrides[get_rate_limiter]``) and need
    no Valkey: the override is applied before any request reaches the dependency.
    """
    arq_pool = getattr(request.app.state, "arq_pool", None)
    if arq_pool is None:
        raise RuntimeError(
            "ArqRedis pool not initialized. Ensure the app lifespan has started "
            "(api/main.py lifespan) or override get_rate_limiter in test fixtures."
        )
    return ValkeyRateLimiter(arq_pool)


@lru_cache(maxsize=1)
def get_idp_token_verifier() -> AuthPort:
    """Return the SINGLETON ``OIDCAuthAdapter`` — the IdP's ID token validator.

    Memoized: the same instance is returned on every call, so the adapter's
    in-memory JWKS cache survives across requests (one fetch per TTL, not one
    per request).

    RENAMED from ``get_auth_port`` by ``google-idp-and-backend-session``, and the name
    is the point. This validates the IDP's ID token, which after the flip happens in
    exactly ONE place — ``POST /auth/session``, once per login. It is no longer what
    authenticates ordinary requests; ``get_auth_port`` below is. Leaving it called
    "the auth port" would invite a future reader to reach for it in the middleware,
    which is precisely the two-validator state design D6 forbids.

    identity-authz-and-areas §5: no blacklist wiring here anymore — revocation
    moved to Postgres (`users.status`/`users.tokens_valid_from`, consumed by
    ``PostgresIdentityAdapter``, see ``get_identity_resolver`` below).
    """
    settings = get_settings()
    return OIDCAuthAdapter(
        # `oidc_issuers` (plural), NOT `oidc_issuer`: for a Google issuer this
        # is the TUPLE of both spellings Google emits. Passing the raw string
        # here accepted exactly one of them while the adapter's docstring
        # promised both — RISK-003. See `Settings.oidc_issuers`.
        issuer=settings.oidc_issuers,
        audience=settings.oidc_audience,
        jwks_uri=settings.oidc_jwks_uri,
        google_workspace_hds=settings.google_workspace_hds,
        jwks_cache_ttl=settings.oidc_jwks_cache_ttl,
    )


@lru_cache(maxsize=1)
def get_session_token_issuer() -> RS256SessionTokenAdapter:
    """Return the SINGLETON adapter that signs AND verifies the app's session token.

    One object plays both roles on purpose: the two directions must agree on `iss`,
    `aud` and the key pair, and two separately-constructed objects could be configured
    to disagree — a state whose symptom is "every login succeeds and every subsequent
    request 401s", with both halves looking correct.

    ``verification_keys`` is the trusted ``{kid: pem}`` set (self-service-tekiio-
    provisioning, design D4-D7): the CURRENT key always, and — only while a
    rotation overlap is configured — the PREVIOUS one too. ``Settings`` already
    guarantees ``session_token_kid_previous``/``public_key_pem_previous`` are
    configured together or not at all, so checking one non-empty here is enough.
    """
    settings = get_settings()
    verification_keys = {settings.session_token_kid: settings.session_token_public_key_pem}
    if settings.session_token_kid_previous:
        verification_keys[settings.session_token_kid_previous] = (
            settings.session_token_public_key_pem_previous
        )
    return RS256SessionTokenAdapter(
        private_key_pem=settings.session_token_private_key_pem.get_secret_value(),
        signing_kid=settings.session_token_kid,
        verification_keys=verification_keys,
        issuer=settings.session_token_issuer,
        audience=settings.session_token_audience,
        ttl_seconds=settings.session_token_ttl_seconds,
        leeway_seconds=settings.session_token_leeway_seconds,
    )


@lru_cache(maxsize=1)
def get_code_exchange_port() -> CodeExchangePort:
    """Return the SINGLETON authorization-code exchange adapter.

    ``oidc_audience`` is passed as the client id, not a second setting: the ID token's
    `aud` IS the client id, so a separate field holding the same value would be free to
    drift — and the failure that drift produces (the exchange works while validation
    401s, or the reverse) presents as "the login is broken" with both halves looking
    right.
    """
    settings = get_settings()
    return HttpCodeExchangeAdapter(
        token_endpoint=settings.oidc_token_endpoint,
        client_id=settings.oidc_audience,
        client_secret=settings.oidc_client_secret.get_secret_value(),
    )


@lru_cache(maxsize=1)
def get_auth_port() -> AuthPort:
    """Return the validator the MIDDLEWARE uses — exactly one, chosen by configuration.

    CLEARING THIS CACHE ALONE IS NOT ENOUGH, and a test found it the hard way. This
    function is a SELECTOR over two providers that are themselves ``lru_cache``d, so there
    are TWO caches between a configuration change and the adapter handed back:

        get_settings() -> get_idp_token_verifier() -> get_auth_port()

    A test that changed ``OIDC_AUDIENCE`` and cleared only ``get_auth_port`` received an
    adapter built from the PREVIOUS configuration, because the provider underneath was
    still warm. If you change OIDC configuration, clear ``get_settings``, the provider
    (``get_idp_token_verifier`` / ``get_session_token_issuer``) AND this one.

    The decorator stays rather than being dropped for tidiness: ~33 existing call sites
    across four integration test files clear this cache to reset state between tests, and
    every one of them is correct — none changes OIDC config, so a warm inner adapter is
    the same adapter. Dropping it would have been churn in files this change has no
    business touching.

    This is the deployment switch for the IdP flip, and it is NOT the two-validator
    fallback design D6 forbids. The difference matters: a fallback tries one validator
    and then another WITHIN a request, so any token either accepts is accepted. This
    picks ONE at process start, from configuration, and the other form is then rejected
    outright — which is exactly the property D6 asks for.

    - Session signer configured -> the app's own token is the only accepted Bearer.
    - Not configured -> the IdP's ID token, i.e. the behaviour before this change.
      That is what lets the backend ship and run before the five config values flip,
      and what keeps local Keycloak development working meanwhile.

    ``get_current_claims`` branches on the same predicate to decide HOW to resolve
    identity (by email for an ID token, by user id for ours). Both read
    ``session_auth_enabled`` so they cannot disagree about which mode is live.
    """
    if get_settings().session_auth_enabled:
        return get_session_token_issuer()
    return get_idp_token_verifier()


# ---------------------------------------------------------------------------
# Identity resolver (identity-authz-and-areas, design §3/§4)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def get_identity_resolver() -> IdentityResolverPort:
    """Return the SINGLETON ``PostgresIdentityAdapter``.

    Wires the two sessionmakers it needs: ``get_identity_sessionmaker()``
    (``mobeats_identity``, no GUC — step A) and ``get_sessionmaker()``
    (``mobeats_app``, GUC set inside the adapter — step B). Both are
    themselves ``lru_cache``d singletons, so this just composes two already-
    shared engines; it does not open a third pool.

    Tests override this via ``app.dependency_overrides[get_identity_resolver]``.
    """
    return PostgresIdentityAdapter(
        identity_sessionmaker=get_identity_sessionmaker(),
        app_sessionmaker=get_sessionmaker(),
    )


# ---------------------------------------------------------------------------
# DB session dependency (B3.0)
# ---------------------------------------------------------------------------


def _get_claims_from_state(request: Request) -> Claims | None:
    """Read the verified ``Claims`` injected into ``request.state`` by ``get_current_claims``.

    This is an EXPLICIT FastAPI dependency (not a hidden ``getattr`` call).
    It is intentionally NOT the same as ``get_current_claims`` — that function
    performs full JWT verification and raises 401 on failure; this one only reads
    what was already verified and stored in request state by a prior auth step.

    WHY a separate function (B3.0 finding 4):
      ``get_db_session`` must receive claims as a declared dependency so the FastAPI
      DI container makes the data-flow visible and auditable. The previous
      ``getattr(request.state, 'claims', None)`` was invisible to the DI graph.

    NOTE: For protected endpoints, ``get_current_claims`` (via ``require(permission)``,
      B3.2) is always declared as a sibling or ancestor dependency, guaranteeing
      that ``request.state.claims`` is populated before ``get_db_session`` runs.
      For public endpoints (no auth required) this returns ``None`` and the GUC
      is not set (fail-safe: RLS returns 0 rows).
    """
    return getattr(request.state, "claims", None)


async def get_db_session(
    claims: Claims | None = Depends(_get_claims_from_state),
) -> AsyncIterator[AsyncSession]:
    """One transaction per request, with the tenant GUC set BEFORE any query (B3.0).

    ORDER IS NON-NEGOTIABLE (design §0.1):
      1. Open AsyncSession + BEGIN transaction
      2. Receive claims from the EXPLICIT Depends(_get_claims_from_state) parameter
         — NOT from a hidden getattr call. This makes the data flow visible to the
         FastAPI DI container and to code reviewers.
      3. If claims is not None: call set_tenant_guc(conn, claims)
         → SET LOCAL app.current_org_id + app.current_user_id
         → the GUC lives only inside this transaction (is_local=True)
         → discarded at COMMIT/ROLLBACK — never leaks to the pool
      4. yield session — the endpoint runs its queries inside this transaction
      5. COMMIT on normal exit, ROLLBACK if the handler raises

    WHY inside session.begin() and NOT in an ASGI middleware:
      SET LOCAL requires an active transaction. The dependency guarantees that
      the GUC is set in the SAME transaction that the handler's queries run in.
      An ASGI middleware would need to manage the transaction lifecycle itself
      (fragile) or set a session-global GUC (→ pool leak, R7).

    FAIL-SAFE: if claims is None (public endpoint or auth not yet run),
      the GUC is NOT set → RLS returns 0 rows → never another org's data.
      This is intentionally safe: 0 rows is correct for a no-context session.
    """
    sessionmaker = get_sessionmaker()

    async with sessionmaker() as session:
        async with session.begin():
            if claims is not None:
                conn = await session.connection()
                await set_tenant_guc(conn, claims)
            yield session
            # COMMIT on normal exit; ROLLBACK if an exception propagates out


# ---------------------------------------------------------------------------
# Storage port (B3.5)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def get_drive_port() -> DrivePort:
    """Return the SINGLETON ``HttpDriveAdapter`` over Workload Identity Federation.

    Memoized for the same reason ``get_storage_port`` is: the adapter owns an
    ``httpx.AsyncClient`` and the credential provider caches one impersonated
    access token. One per request would open a connection pool per request and
    mint a token per request.

    UNCONFIGURED IS NOT A SPECIAL CASE, ON PURPOSE
    ----------------------------------------------
    The WIF fields default to empty (same precedent as ``reconciler_database_url``:
    an unwired environment is the expected state, not a startup error). An empty
    configuration fails at the first call as ``DriveCredentialError`` -- "WE are
    broken" -- and never as ``DriveNotFound``, which would have told an Admin
    that a perfectly healthy folder does not exist. That is exactly the
    distinction the exception taxonomy in ``ports/drive_port.py`` exists to keep,
    so there is no ``is it configured?`` branch here to get it wrong.

    Tests override this via ``app.dependency_overrides[get_drive_port]``.
    """
    settings = get_settings()
    return HttpDriveAdapter(
        WifDriveCredentials(
            DriveWifConfig(
                project_number=settings.drive_wif_project_number,
                pool_id=settings.drive_wif_pool_id,
                provider_id=settings.drive_wif_provider_id,
                service_account_email=settings.drive_service_account_email,
            )
        )
    )


@lru_cache(maxsize=1)
def get_storage_port() -> StoragePort:
    """Return the SINGLETON ``S3StorageAdapter`` (one session, reused per call).

    Memoized: the same instance is returned on every call. The adapter holds an
    ``aioboto3.Session`` that is cheap to create and reuse — one per process.

    Swap MinIO ↔ AWS S3 by changing Settings only (zero code change):
        MinIO:   STORAGE_ENDPOINT_URL=http://mobeats-kb-minio:9000
        AWS S3:  STORAGE_ENDPOINT_URL=  (unset → None → aioboto3 default S3 endpoint)

    Tests override this via ``app.dependency_overrides[get_storage_port]``.
    """
    settings = get_settings()
    return S3StorageAdapter(
        endpoint_url=settings.storage_endpoint_url,
        access_key=settings.storage_access_key,
        secret_key=settings.storage_secret_key,
        region=settings.storage_region,
        bucket_raw=settings.storage_bucket_raw,
    )


# ---------------------------------------------------------------------------
# Parser registry (web-source-upload-and-delete, design.md D3/MF-03)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def get_parser_factory() -> ParserFactory:
    """Return the SINGLETON ``ParserFactory`` — ONE composition root for the
    parser registry, mirroring ``get_storage_port`` (:238-239 above).

    ``ParserFactory`` is stateless and thin (it wraps the module-level
    ``_REGISTRY`` dict in infrastructure/parsers/parser_factory.py), so a
    single shared instance is safe and avoids re-constructing it per request.

    WHY this exists (MF-03): before this provider, ``ParserFactory()`` was
    constructed inline wherever the registry was needed — NOT overridable via
    ``app.dependency_overrides``. Both the formats endpoint's derivation and
    the upload endpoint's 415 check depend on this SAME provider so a test can
    inject a fake registry (tests/unit/test_formats_endpoint.py); the REAL
    registry itself is covered by tests/unit/test_formats_contract.py.

    Tests override this via ``app.dependency_overrides[get_parser_factory]``.
    """
    return ParserFactory()


# ---------------------------------------------------------------------------
# LLM, Embedding, Search singletons (F6 — RAG pipeline composition root)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def get_llm_adapter() -> LLMPort:
    """Return the SINGLETON ``ClaudeAdapter`` (one client, reused per request).

    Memoized: the same Anthropic AsyncAnthropic client is reused across requests,
    preserving the in-memory prompt cache and avoiding redundant client construction.

    Provider switch (zero code change):
        LLM_PROVIDER=claude   (default) → ClaudeAdapter (Anthropic, needs ANTHROPIC_API_KEY)
        LLM_PROVIDER=ollama            → OllamaLLMAdapter (free, local, no key/billing)
        LLM_PROVIDER=vertex_gemini     → VertexGeminiAdapter (Gemini via Vertex, GCP billing)
        LLM_PROVIDER=bedrock           → BedrockAdapter (Claude on Bedrock, AWS IAM/IRSA, no key)

    Claude settings:
        LLM_MODEL=claude-sonnet-4-6  (default)
        LLM_MAX_TOKENS=2048          (default)
        ANTHROPIC_API_KEY=<secret>   (required, K8s Secret)

    Ollama settings (LLM_PROVIDER=ollama):
        OLLAMA_BASE_URL=http://mobeats-kb-ollama:11434  (default)
        OLLAMA_CHAT_MODEL=qwen2.5                       (default; must be pulled in Ollama)
        OLLAMA_CHAT_TIMEOUT_SECONDS=300                 (default; CPU inference is slow)

    Bedrock settings (LLM_PROVIDER=bedrock):
        BEDROCK_REGION=us-east-1                              (default)
        BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-...      (default; override per account)
        (no key — auth via the AWS credential chain: IRSA on EKS / instance profile / env)

    Tests override this via ``app.dependency_overrides[get_llm_adapter]``.
    """
    settings = get_settings()
    if settings.llm_provider == "ollama":
        return OllamaLLMAdapter(
            base_url=settings.ollama_base_url,
            model=settings.ollama_chat_model,
            max_tokens=settings.llm_max_tokens,
            timeout_s=float(settings.ollama_chat_timeout_seconds),
        )
    if settings.llm_provider == "bedrock":
        return BedrockAdapter(
            region=settings.bedrock_region,
            model=settings.bedrock_model_id,
            max_tokens=settings.llm_max_tokens,
        )
    if settings.llm_provider == "vertex_gemini":
        import base64
        import json

        creds_info = None
        if settings.gcp_key_base64 is not None:
            creds_info = json.loads(base64.b64decode(settings.gcp_key_base64.get_secret_value()))
        return VertexGeminiAdapter(
            project_id=settings.gcp_project_id,
            location=settings.gcp_region,
            model=settings.gcp_model_id,
            max_tokens=settings.llm_max_tokens,
            credentials_info=creds_info,
        )
    if settings.anthropic_api_key is None:
        raise ValueError(
            "LLM_PROVIDER=claude requires ANTHROPIC_API_KEY to be set. "
            "Set it in the environment, or use LLM_PROVIDER=ollama for a free local model."
        )
    return ClaudeAdapter(
        api_key=settings.anthropic_api_key.get_secret_value(),
        model=settings.llm_model,
        max_tokens=settings.llm_max_tokens,
    )


@lru_cache(maxsize=1)
def get_fast_llm_adapter() -> LLMPort:
    """Return the cheaper "fast" LLM adapter for high-volume nodes (query_analyzer + generator).

    Cost optimization (per-node models): when ``LLM_PROVIDER=bedrock`` AND
    ``BEDROCK_FAST_MODEL_ID`` is set, returns a ``BedrockAdapter`` bound to that cheaper
    model (e.g. Claude Haiku 4.5) while the strict nodes keep using the primary
    ``get_llm_adapter`` (e.g. Claude Sonnet 4.6). When the fast model is unset — or the
    provider is not bedrock — it falls back to ``get_llm_adapter`` (no split; zero cost
    or behaviour change).

    NOTE: non-bedrock providers (claude / ollama / vertex_gemini) intentionally IGNORE
    ``bedrock_fast_model_id`` — the fast split is bedrock-only for now (AWS = bedrock,
    local = claude/ollama). A future per-provider fast tier should add a generic
    fast-model resolver, NOT more provider branches bolted onto this function.

    Tests override this via ``app.dependency_overrides[get_fast_llm_adapter]``.
    """
    settings = get_settings()
    if settings.llm_provider == "bedrock" and settings.bedrock_fast_model_id:
        return BedrockAdapter(
            region=settings.bedrock_region,
            model=settings.bedrock_fast_model_id,
            max_tokens=settings.llm_max_tokens,
        )
    return get_llm_adapter()


@lru_cache(maxsize=1)
def get_embedding_adapter() -> EmbeddingPort:
    """Return the SINGLETON embedding adapter (one per process, memoized).

    Provider switch (zero code change — B8):
        EMBEDDING_PROVIDER=ollama  (default) → OllamaEmbeddingAdapter (local bge-m3, free)
        EMBEDDING_PROVIDER=bedrock           → BedrockEmbeddingAdapter (Cohere on Bedrock,
                                               pay-per-use, AWS IAM/IRSA — no Ollama 24/7)
    Both produce 1024-dim vectors → the pgvector(1024) index is unchanged either way.

    Ollama settings (EMBEDDING_PROVIDER=ollama):
        OLLAMA_BASE_URL=http://mobeats-kb-ollama:11434  (default)
        EMBEDDING_MODEL=bge-m3                          (default, 1024 dims D1)
        OLLAMA_TIMEOUT_SECONDS=30                       (default, D7)

    Bedrock settings (EMBEDDING_PROVIDER=bedrock):
        BEDROCK_REGION=us-east-1                        (default; shared with the LLM adapter)
        BEDROCK_EMBEDDING_MODEL=cohere.embed-multilingual-v3  (default)
        (no key — auth via the AWS credential chain: IRSA on EKS / instance profile / env)

    Tests override this via ``app.dependency_overrides[get_embedding_adapter]``.
    """
    settings = get_settings()
    if settings.embedding_provider == "bedrock":
        # FAIL-FAST throttling policy: a user is waiting on this query, so 2 quick retries
        # (worst case with jitter ~1.7 s) and then the RFC 7807 503. The worker injects a
        # patient policy of its own; the two must never share one.
        return BedrockEmbeddingAdapter(
            region=settings.bedrock_region,
            model=settings.bedrock_embedding_model,
            retry_policy=ThrottlingRetryPolicy(waits_s=(0.5, 1.0)),
        )
    return OllamaEmbeddingAdapter(
        base_url=settings.ollama_base_url,
        model=settings.embedding_model,
        timeout_s=float(settings.ollama_timeout_seconds),
    )


@lru_cache(maxsize=1)
def get_search_adapter() -> SearchPort:
    """Return the SINGLETON ``OpenSearchSearchAdapter`` (one AsyncOpenSearch client).

    Memoized: the opensearch-py AsyncOpenSearch client holds a connection pool
    (aiohttp session). One adapter per process is correct — per-request construction
    would leak connections (same pattern as the auth/storage adapters).

    Settings (zero code change for provider swap):
        OPENSEARCH_URL       (default http://opensearch-master:9200)
        OPENSEARCH_USE_SSL / OPENSEARCH_AUTH_MODE / OPENSEARCH_AWS_REGION (AWS: TLS + SigV4)

    Tests override this via ``app.dependency_overrides[get_search_adapter]``.
    """
    settings = get_settings()
    return OpenSearchSearchAdapter(
        base_url=settings.opensearch_url,
        use_ssl=settings.opensearch_use_ssl,
        auth_mode=settings.opensearch_auth_mode,
        aws_region=settings.opensearch_aws_region,
    )


@lru_cache(maxsize=1)
def get_query_tuning() -> QueryTuningPort:
    """Return the SINGLETON ``QueryTuningPort`` (streaming-e-hilo-de-conversacion, D7).

    THE ONLY SEAM FOR A TURN'S TUNABLES. A handler depends on this, calls
    ``await port.for_org(claims.org_id)`` ONCE per request and passes the
    resulting ``QueryTuning`` down as a value: no node and no adapter reads
    settings on its own. Today the port is the environment
    (``EnvQueryTuningProvider``); the persisted per-org settings screen will
    replace it here without touching a caller.

    Memoized like ``get_settings()``: the value only changes with a restart.
    Tests override this via ``app.dependency_overrides[get_query_tuning]``.
    """
    return EnvQueryTuningProvider.from_settings(get_settings())


def get_in_flight_turns(request: Request) -> InFlightTurns:
    """Return the app's ``InFlightTurns`` registry (streaming-e-hilo-de-conversacion, D4).

    The producer of a turn is a task the request does NOT own; the registry holds
    the strong reference and is what the lifespan drains on shutdown. Lives on
    ``app.state``, created by the lifespan in ``api/main.py``, so one registry per
    process and it is the one drained on shutdown.

    An app that never ran the lifespan has no registry: that is a wiring error, and
    it fails loudly here rather than falling back to a registry nothing drains.
    """
    try:
        registry: InFlightTurns = request.app.state.in_flight_turns
    except AttributeError as exc:
        raise RuntimeError(
            "app.state.in_flight_turns is missing: the in-flight turn registry is "
            "created by the application lifespan, and this app was started without "
            "it. Run the app with its lifespan (or install a registry in the test "
            "harness) so turns in flight are drained on shutdown."
        ) from exc
    return registry


@lru_cache(maxsize=1)
def get_drive_sync_event_log() -> DriveSyncEventLogPort:
    """Return the SINGLETON reader of the Drive sync log (drive-sync-event-log, D4/D10).

    BUILT ON THE APP ENGINE, AND THAT IS THE AUTHORIZATION BOUNDARY
    ----------------------------------------------------------------
    ``mobeats_app`` holds only ``SELECT`` on the two log tables (migration
    ``d3e4f5a6b7c8``): ``UPDATE``/``DELETE`` belong to nobody and ``INSERT``
    only to ``mobeats_drive_sync``. So the object this returns CANNOT write
    even if a future handler asked it to — append-only is a privilege, not a
    convention (D10). The writer side of the same class lives in the worker,
    constructed with the sweep engine.

    Memoized for the same reason every other adapter here is: the engine owns a
    connection pool, and one per request would open a pool per request.

    Tests override this via
    ``app.dependency_overrides[get_drive_sync_event_log]``.
    """
    return PostgresDriveSyncEventLogRepository(get_engine())


@lru_cache(maxsize=1)
def get_invitation_mailer() -> InvitationMailerPort:
    """Return the SINGLETON invitation mailer (usuarios-invitacion-y-borrado, D7).

    The flag decides, and OFF is the shipped default: ``NullInvitationMailer``
    (``enabled=False``), so no path sends and ``POST /users`` reports
    ``invitation.status="disabled"``. ON builds the SES adapter; its configuration
    was already checked at boot by ``Settings._require_coherent_invitation_email``,
    so there is no "is it configured?" branch here to get wrong.

    Memoized: the SES adapter owns one ``aioboto3.Session`` per process (clients
    are per call). Tests override this via
    ``app.dependency_overrides[get_invitation_mailer]`` and clear the cache
    (``get_invitation_mailer.cache_clear()``) when they change the flag.
    """
    settings = get_settings()
    if not settings.invitation_email_enabled:
        return NullInvitationMailer()
    return SesInvitationMailer(
        region=settings.ses_region,
        sender=settings.invitation_sender,
        sender_name=settings.invitation_sender_name,
        configuration_set=settings.ses_configuration_set,
    )
