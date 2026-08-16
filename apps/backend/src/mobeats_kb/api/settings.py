"""Application settings — typed configuration from the environment (B2.4).

These values are NOT hardcoded in the composition root (``api/dependencies.py``):
the OIDC ``issuer``/``jwks_uri``/``audience`` and the Valkey ``redis_url`` come
from the environment (ConfigMap ``mobeats-kb-*-config`` + Secret in K8s, ``.env``
in local dev). The canonical ``audience`` is ``mobeats-backend`` end-to-end
(realm clientId == ``auth.audience`` in values == this default) — see tasks.md
header. Swapping Keycloak (local) → Cognito (AWS, B8) is a values change only:
``issuer``/``jwks_uri`` point at the IdP, zero code (design §0/§7, R6).

B3.1 cleanup: ``get_settings()`` lives HERE (not in ``api/dependencies.py`` or
``infrastructure/persistence/postgres/session.py``). Both callers import from this
module, so there is ONE canonical singleton and no circular-import risk
(``settings.py`` has no local imports from other mobeats_kb modules).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, populated from environment variables.

    Env var names are derived from the field names (``oidc_issuer`` →
    ``OIDC_ISSUER``). Defaults target the LOCAL Keycloak realm so dev works
    out-of-the-box; production overrides them via the K8s ConfigMap/Secret.
    """

    model_config = SettingsConfigDict(env_prefix="", case_sensitive=False, extra="ignore")

    # --- OIDC / JWT validation (consumed by OIDCAuthAdapter) ----------------- #
    oidc_issuer: str = "http://mobeats-kb-keycloak:8080/realms/mobeats"
    oidc_jwks_uri: str = (
        "http://mobeats-kb-keycloak:8080/realms/mobeats/protocol/openid-connect/certs"
    )
    # CANONICAL audience — must equal the confidential client's clientId in the
    # realm and ``auth.audience`` in the Helm values (tasks.md header).
    oidc_audience: str = "mobeats-backend"
    # JWKS in-memory cache TTL (seconds). Default 1h (design §2.2 point 5).
    oidc_jwks_cache_ttl: int = 3600

    # --- Valkey / Redis blacklist (consumed by ValkeyBlacklistAdapter) ------- #
    # B1 pattern: REDIS_URL from the ConfigMap ``mobeats-kb-valkey-config`` +
    # the password from the Secret ``mobeats-kb-valkey-secret``.
    redis_url: str = "redis://mobeats-kb-valkey:6379/0"

    # --- Postgres / RLS (Alembic env.py + persistence layer) ----------------- #
    # B1 pattern: the CloudNativePG Service ``mobeats-kb-postgres-rw`` and base
    # ``mobeats_kb``. The async driver (``postgresql+asyncpg``) is used both by
    # the Alembic ``env.py`` (migrations, owner role) and at runtime. Tests
    # override this via the ``DATABASE_URL`` env var to point at a testcontainer.
    # NOTE: migrations run as the OWNER role (``mobeats_kb``); the app runtime
    # connects as ``mobeats_app`` (no BYPASSRLS) — different roles, same DB.
    database_url: str = "postgresql+asyncpg://mobeats_kb@mobeats-kb-postgres-rw:5432/mobeats_kb"

    # --- Runtime app database URL (B3.0) ------------------------------------- #
    # DISTINCT from ``database_url`` (owner/Alembic). This URL connects as
    # ``mobeats_app`` (no BYPASSRLS) — the role the API uses at runtime.
    # Tests override this via the ``APP_DATABASE_URL`` env var to point at a
    # testcontainer. Production sets it from the Secret mobeats-kb-postgres-secret.
    app_database_url: str = (
        "postgresql+asyncpg://mobeats_app:mobeats_app_local@mobeats-kb-postgres-rw:5432/mobeats_kb"
    )

    # --- Reconciliador de fuentes huerfanas ---------------------------------- #
    # Conecta como `mobeats_reconciler`, el unico rol que puede barrer entre
    # tenants (migracion e6f7a8b9c0d1). VACIO POR DEFECTO A PROPOSITO: ese rol se
    # crea NOLOGIN, asi que un entorno sin cablear es el estado esperado y el
    # barrido simplemente no corre. Produccion lo setea desde el secrets manager.
    reconciler_database_url: str = ""

    # Cuanto tiempo sin tocar convierte a una fuente no-terminal en huerfana.
    # 7200s = 2h, MAS estricto que el piso de 1h que la propia policy impone: el
    # piso es el limite de seguridad contra un llamador con bugs, esto es el
    # umbral operativo. Cualquier valor por debajo del piso no ve ninguna fila.
    #
    # Holgado a proposito contra `job_timeout` (1800s): un job que bloquea el
    # event loop puede pasarse del timeout —lo vimos, 8h29m— y marcarlo fallido
    # mientras sigue vivo es un badge equivocado transitorio, pero evitable.
    reconcile_stale_after_seconds: int = 7200

    # --- Ollama embeddings (B4.1) -------------------------------------------- #
    # Swap local (in-cluster mobeats-kb-ollama) ↔ AWS (SageMaker / managed Ollama)
    # by changing OLLAMA_BASE_URL in the ConfigMap — zero code changes (design §8, D7).
    ollama_base_url: str = "http://mobeats-kb-ollama:11434"
    # BGE-m3 is 1024 dims (D1 — NOT 768, that was a copy-paste from BGE-base/large).
    embedding_model: str = "bge-m3"
    # HTTP timeout for embed_batch calls (D7: aggressive, rollback-on-timeout).
    ollama_timeout_seconds: int = 30
    # Embedding provider switch (B8): "ollama" (default, local bge-m3, free) | "bedrock"
    # (Cohere Embed Multilingual v3 on Amazon Bedrock, pay-per-use, AWS-native — NO Ollama
    # node group running 24/7). Both are 1024-dim → the pgvector(1024) index is unchanged.
    # The composition root (get_embedding_adapter) and the worker startup branch on this.
    embedding_provider: str = "ollama"
    # Chat/instruct model for the OllamaLLMAdapter (LLM_PROVIDER=ollama). Must be pulled
    # in Ollama (e.g. `ollama pull qwen2.5`). Distinct from embedding_model (bge-m3).
    ollama_chat_model: str = "qwen2.5"
    # HTTP timeout for Ollama chat generation. Generous — CPU inference is slow and the
    # cold first token can take tens of seconds (distinct from the 30s embedding timeout).
    ollama_chat_timeout_seconds: int = 300

    # --- Frontend CORS origin (B6 — additive) -------------------------------- #
    # Allow the frontend dev server (http://localhost:3000) by default.
    # In production, override with FRONTEND_ORIGIN pointing to the real domain.
    # See design §7 and AD-B6-6.
    frontend_origin: str = "http://localhost:3000"

    # --- Anthropic / LLM (B5.1) ---------------------------------------------- #
    # ``anthropic_api_key`` is OPTIONAL: required ONLY when ``llm_provider`` is
    # "claude" — the composition root ``get_llm_adapter`` enforces that. With
    # ``llm_provider="ollama"`` the app runs with no Anthropic account at all.
    # In production set it via the K8s Secret ``mobeats-kb-anthropic-secret`` /
    # ``ANTHROPIC_API_KEY``. ``SecretStr`` ensures the value is never logged.
    anthropic_api_key: SecretStr | None = None
    # Model to use for generation. Swap to a newer model by changing this env var
    # only — zero code changes (design §2 D-llm, swappable to Bedrock).
    llm_model: str = "claude-sonnet-4-6"
    # Maximum tokens in the LLM response. Overridable per request in generate().
    llm_max_tokens: int = 2048
    # LLM provider switch: "claude" (default, Anthropic) | "ollama" (free, local) |
    # "vertex_gemini" (Google Vertex AI Gemini, billed via GCP — no Anthropic account) |
    # "bedrock" (Claude on Amazon Bedrock, AWS-native, auth via IAM/IRSA — no API key).
    # The composition root (get_llm_adapter) branches on this.
    llm_provider: str = "claude"

    # --- Amazon Bedrock / Claude (LLM_PROVIDER=bedrock, B8 / AWS) ------------- #
    # Claude served through Amazon Bedrock. Speaks the SAME Anthropic Messages API
    # as the direct Anthropic path, so it reuses the Claude adapter shape via
    # AsyncAnthropicBedrock. Authentication is the AWS credential chain (IRSA on
    # EKS / instance profile / AWS_PROFILE locally) — NO API key. The pod's IAM
    # role needs bedrock:InvokeModel (+ ...WithResponseStream for stream()).
    #   BEDROCK_REGION   : AWS region serving the model (e.g. "us-east-1").
    #   BEDROCK_MODEL_ID : Bedrock model id / inference profile. Override per the
    #                      models enabled in your account ("request model access").
    #                      For Claude 4.x use a regional inference profile such as
    #                      "us.anthropic.claude-sonnet-4-...". The default targets
    #                      Claude 3.5 Sonnet v2 (stable, widely available).
    bedrock_region: str = "us-east-1"
    bedrock_model_id: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"
    # Optional cheaper "fast" model for the high-volume nodes (query_analyzer + generator).
    # When set (provider=bedrock), those nodes run on this model (e.g. Claude Haiku 4.5)
    # while the validator stays on bedrock_model_id (the strict safety-net). None → no
    # split: every node uses bedrock_model_id (zero cost/behaviour change). See
    # get_fast_llm_adapter + build_graph per-node wiring.
    #   BEDROCK_FAST_MODEL_ID : e.g. "us.anthropic.claude-haiku-4-5"
    bedrock_fast_model_id: str | None = None
    # Embedding model on Bedrock (EMBEDDING_PROVIDER=bedrock). Cohere Embed Multilingual v3
    # is 1024-dim (matches bge-m3 → no pgvector change) and strong in Spanish. The pod's IAM
    # role needs bedrock:InvokeModel; enable "model access" for Cohere in the Bedrock console.
    bedrock_embedding_model: str = "cohere.embed-multilingual-v3"

    # --- Google Vertex AI / Gemini (LLM_PROVIDER=vertex_gemini) --------------- #
    # Gemini served through Vertex AI, authenticated with a GCP service account.
    # Billing goes through GCP — no Anthropic credits needed.
    #   GCP_PROJECT_ID : GCP project hosting Vertex (e.g. "atlantic-dev-465423").
    #   GCP_REGION     : Vertex region (e.g. "us-central1").
    #   GCP_MODEL_ID   : Gemini model id (e.g. "gemini-2.5-flash").
    #   GCP_KEY_BASE64 : base64 of the service-account JSON key. SecretStr → never logged.
    #                    When unset, the client falls back to ADC (gcloud auth ...).
    gcp_project_id: str = ""
    gcp_region: str = "us-central1"
    gcp_model_id: str = "gemini-2.5-flash"
    gcp_key_base64: SecretStr | None = None

    # --- OpenSearch (B4.5) --------------------------------------------------- #
    # opensearch-master is the default Service name from the OpenSearch chart
    # (confirmed in values-local.yaml: opensearch.enabled=true).
    opensearch_url: str = "http://opensearch-master:9200"
    # B8 / AWS: managed OpenSearch is HTTPS-only + IAM. Defaults = local plaintext
    # (security.disabled). In AWS (values-dev) set OPENSEARCH_USE_SSL=true,
    # OPENSEARCH_AUTH_MODE=sigv4, OPENSEARCH_AWS_REGION=us-east-1 — auth via the
    # pod's IRSA role (SigV4, boto default chain, NO static keys). Same swap-by-config
    # pattern as the S3 adapter. See b8-pre-deploy-checklist #10.
    opensearch_use_ssl: bool = False
    opensearch_auth_mode: str = "none"  # none (local) | sigv4 (AWS managed domain)
    opensearch_aws_region: str = "us-east-1"

    # --- OpenTelemetry / observabilidad (B7) --------------------------------- #
    # OTEL_ENABLED=false desactiva TODO el bootstrap (rollback nivel 1 + tests sin
    # colector). configure_otel() hace short-circuit en la primera línea.
    otel_enabled: bool = False
    # Endpoint OTLP gRPC del collector (puerto 4317, AD-B7-4). El ConfigMap K8s usa
    # el nombre estándar OTEL_EXPORTER_OTLP_ENDPOINT → alias aquí.
    otel_otlp_endpoint: str = Field(
        default="http://mobeats-kb-otel-collector:4317",
        validation_alias="OTEL_EXPORTER_OTLP_ENDPOINT",
    )
    # service.name del Resource. Difiere por deployment (api/worker/rag) → en K8s
    # llega como env inline OTEL_SERVICE_NAME por workload (AD-B7-7).
    otel_service_name: str = Field(
        default="mobeats-kb-api",
        validation_alias="OTEL_SERVICE_NAME",
    )
    # deployment.environment del Resource (local / aws / test). Reutiliza APP_ENV.
    environment: str = Field(
        default="local",
        validation_alias="APP_ENV",
    )
    # Nivel del logger root configurado por `configure_logging()` (capability
    # logging-bootstrap, distinta de configure_otel pero mismo bloque de Settings
    # de bootstrap de observabilidad por convención). Default "INFO" — coincide
    # con el default de `arq` y de `uvicorn`, así los tres namespaces se
    # comportan igual sin configuración adicional. Sin alias explícito: env var
    # derivada del nombre de campo, `LOG_LEVEL`.
    log_level: str = "INFO"

    # --- Object storage / S3 (B3.5) ----------------------------------------- #
    # Swap MinIO (local/dev) <-> AWS S3 (production) by changing these values only.
    # Code path: endpoint_url=None → aioboto3 targets AWS S3 real; str → MinIO.
    # Local: set STORAGE_ENDPOINT_URL=http://mobeats-kb-minio:9000 via ConfigMap
    #        (same pattern as DATABASE_URL/REDIS_URL — no hardcoded URL in code).
    # Production AWS: omit STORAGE_ENDPOINT_URL → None → boto uses default S3 endpoint.
    # IAM/IRSA: omit STORAGE_ACCESS_KEY/STORAGE_SECRET_KEY → None → boto default chain.
    storage_endpoint_url: str | None = None
    storage_access_key: str | None = None
    storage_secret_key: str | None = None
    storage_region: str = "us-east-1"
    storage_bucket_raw: str = "mobeats-kb-raw"

    # --- Upload cap (web-source-upload-and-delete, D7/I-1) ------------------- #
    # Enforced by a BOUNDED READ of the raw ASGI stream in the upload router —
    # never by trusting the client-declared Content-Length (design §D7). Default
    # 25 MiB (26_214_400 bytes). Read INLINE via get_settings() in the router
    # (MF-13) — tests/conftest.py already clears the get_settings lru_cache
    # (autouse), so `monkeypatch.setenv("UPLOAD_MAX_BYTES", "512")` works with
    # zero extra fixture plumbing.
    upload_max_bytes: int = 26_214_400

    # --- Delete row-lock wait bound (web-source-upload-and-delete, D6/CF-2) -- #
    # Fence B (ChunkRepositoryPort.is_source_deleted(lock=True)) holds a
    # FOR UPDATE row lock through the tail of a concurrent ingest transaction
    # (embeddings + the OpenSearch index loop) — Postgres row locks block
    # INDEFINITELY by default. SQLASourceRepository.soft_delete() sets this as
    # a per-transaction `SET LOCAL lock_timeout` (never session-global) before
    # its UPDATE; exceeding it raises SourceLockTimeoutError, which the DELETE
    # router maps to 409 (distinct from D13's 500). Default 5s.
    delete_lock_timeout_ms: int = 5000

    # --- OOXML decompression bound (ingest-markdown-json-and-decompression-bound,
    # design.md D1/D4, closes RISK-002-CAP) ------------------------------------ #
    # Cumulative-across-members cap on bytes ACTUALLY produced while inflating a
    # zip-container (DOCX today; XLSX/PPTX would reuse the same helper). Flat
    # bytes, not a ratio — a ratio cap is arithmetically dilutable (design.md D1).
    # Default 100 MiB = 4x upload_max_bytes; measured worst-case legitimate
    # expansion at the time of writing (46.4x on a text-heavy DOCX, 3.11 MiB
    # absolute) left ~32x headroom. That ~32x figure is a SNAPSHOT, not a
    # guarantee — tests/unit/test_ooxml_expansion_headroom.py (MG-1)
    # re-measures the corpus live on every run and asserts only that headroom
    # stays >= 4x (the MG-1 minimum); it does not assert or guarantee 32x. If
    # the corpus regresses below 4x headroom, MG-1 fails and the default here
    # must be revisited.
    # Settings (not a module constant) for testability: tests/conftest.py already
    # clears the get_settings lru_cache (autouse), so
    # monkeypatch.setenv("OOXML_MAX_DECOMPRESSED_BYTES", "4096") shrinks the cap
    # with zero fixture plumbing — otherwise the bound's own tests would need
    # 100 MiB fixtures to cross it.
    ooxml_max_decompressed_bytes: int = 104_857_600
    # A byte cap alone does not stop a zip with millions of zero-byte entries,
    # each of which still allocates a decompressor. Real DOCX packages hold
    # ~10-20 parts plus one per embedded medium — 1024 is generous headroom.
    ooxml_max_members: int = 1024

    # --- JSON ingestion memory bound (ingest-json-source-type, design.md D1/D4/D5) --- #
    # Four independent caps, one per enumerated allocation site (json.loads' own
    # tree, flatten-time prefix construction, leaf count, output bytes) — the root
    # defect of a prior attempt was budgeting only the VISIBLE costs (leaves,
    # output) instead of enumerating every allocation. See design.md D4 for the
    # full re-derivation table and D5 for the 300 MiB declared ceiling arithmetic
    # these five values are jointly re-derived from (NOT independently chosen).
    #
    # Pre-parse cap: json.loads materialises the WHOLE parse tree before any
    # budget below can see it — and NEITHER json_max_depth NOR any
    # FlattenBudget counter can bound that cost, because json_max_depth is
    # only checked in `_flatten`, which runs strictly AFTER json.loads has
    # already built the entire tree (review Unit 1, RISK-001: the guard that
    # would bound nesting lives downstream of the cost it was assumed to
    # bound).
    #
    # The worst-case amplification is a STRUCTURAL ceiling, not a measured
    # empirical maximum — this distinction matters because the previous two
    # values in this field's history (25 MiB, then 8 MiB) were each set by
    # measuring the shapes someone thought to try, and each was defeated by a
    # shape nobody had tried. The cheapest possible JSON container is a
    # nested empty list: `[` + `]` = 2 raw bytes, paying NO separator (unlike
    # a flat sibling array, where every element after the first pays a `,`).
    # CPython allocates a real list object per level regardless:
    # `sys.getsizeof([[]])` = 64 bytes for the header + one item slot alone.
    # The ratio of those two numbers — not any single tried payload — is the
    # ceiling: measured directly (a chain of ~990-level single-element list
    # nesting, repeated as array siblings to fill the input cap) at 44.97x,
    # peak 282,819,327 bytes (269.7 MiB) at THIS cap. The prior 25.1x figure
    # (`[[0],[0],...]`, a SIBLING-heavy shape) was real but was never the
    # structural worst case — nesting was simply never in that corpus.
    #
    # 6 MiB is chosen so `6_291_456 x ~45 = 283_115_520 B = 270.0 MiB` stays under the D5
    # 300 MiB ceiling with ~30 MiB of margin; the previous 8 MiB
    # (`8_388_608 x ~45 = 377_487_360 B = 360.0 MiB`, measured) does not — see
    # tests/unit/test_json_memory_ceiling.py's `nested-lists-deep-990` case,
    # which fails at the old 8 MiB value and passes at this one.
    json_max_input_bytes: int = 6_291_456
    # Depth guard: checked ON ENTRY to a container, before descending. Reachable
    # independent of the other caps — 1-byte keys at depth 100 charge only ~10 KB
    # of prefix, far under json_max_prefix_bytes, so the prefix cap alone cannot
    # replace this guard for a narrow-but-deep document. NOTE: this guard is
    # NOT a defense against the json_max_input_bytes derivation above — it
    # only ever runs post-json.loads, on the ALREADY-BUILT tree (RISK-001).
    json_max_depth: int = 100
    # Lowered from a prior 1,000,000 (design.md D4): `[0,0,...]`-shaped input at
    # the 6 MiB cap can reach at most 3,145,727 leaves (`2n+1` bytes per
    # leaf), so 500,000 stays reachable while fitting the D5 ceiling budget
    # (64 B/leaf x 500,000 = ~30.5 MiB of flatten-time leaf/str overhead).
    json_max_leaves: int = 500_000
    # Lowered from a prior 26_214_400 (design.md D4): originally re-coupled to
    # 2x the input cap that shipped at the time (8_388_608) rather than the
    # now-stale upload_max_bytes — a JSON document cannot legitimately need to
    # produce much more flattened text than twice its own raw size. Left
    # UNCHANGED by review Unit 1's json_max_input_bytes correction: this cap's
    # own reachability and D5 ceiling contribution (below) are fixed numbers,
    # not derived at runtime from json_max_input_bytes, so lowering the input
    # cap does not by itself require moving this one; it is simply no longer
    # an exact 2x of the CURRENT input cap. Counted twice in the D5 ceiling
    # (rendered lines list + the final "\n".join(...) duplicate) = 32 MiB.
    json_max_output_bytes: int = 16_777_216
    # New cap (design.md D2/D3): charges the projected UTF-8 byte length of every
    # recursively-constructed key-path prefix AS IT IS BUILT — closes the
    # escalated defect where prefix construction amplified input by (D+1)/2 =
    # 50.5x at depth 100 with NEITHER json_max_leaves (1 leaf) nor
    # json_max_output_bytes (output <= input for that shape) able to see it. Set
    # to 2x json_max_output_bytes because legitimate deep-but-narrow documents
    # can legitimately charge up to ~D/2 x their own output bytes.
    json_max_prefix_bytes: int = 33_554_432
    # NOTE (updated by review Unit 1, RISK-001): design.md D5's 300 MiB
    # declared ceiling is a per-shape MAXIMUM across four INDEPENDENT
    # worst-case shapes — never a SUM for one request, because no single
    # shape maximizes all four terms at once. The nested-list shape that
    # maximizes the json.loads-tree term (269.7 MiB = 282_819_327 B at this 6 MiB cap) has
    # ZERO leaves/output bytes/prefix bytes; the many-tiny-leaves shape that
    # maximizes the leaf/str term (~30.5 MiB) has a near-input-sized tree,
    # not an amplified one. The output-text/join-duplicate (32 MiB) and live
    # prefix-bytes (32 MiB) terms are each independently reachable maxima for
    # yet other shapes. Every term individually stays <= 314_572_800; this is
    # asserted PER-SHAPE (never summed) directly in
    # tests/unit/test_json_memory_ceiling.py's corpus, not a Settings field.

    @field_validator("storage_endpoint_url", mode="before")
    @classmethod
    def _coerce_empty_endpoint_to_none(cls, v: Any) -> Any:
        """Coerce STORAGE_ENDPOINT_URL='' to None.

        boto3.client('s3', endpoint_url='') raises ValueError: Invalid endpoint.
        An empty string means 'not set' — treat the same as None (→ AWS S3 real).
        """
        if v == "":
            return None
        return v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide :class:`Settings` singleton.

    Memoized with ``lru_cache(maxsize=1)`` so the Settings object is constructed
    ONCE per process (reads environment variables at construction time). This is
    the CANONICAL singleton — both ``api/dependencies.py`` and
    ``infrastructure/persistence/postgres/session.py`` import from here to avoid
    duplicating the singleton pattern and the associated cache-clear calls in tests.

    Tests must call ``get_settings.cache_clear()`` before overriding env vars, and
    ``get_settings.cache_clear()`` again in teardown to restore the default.
    """
    return Settings()
