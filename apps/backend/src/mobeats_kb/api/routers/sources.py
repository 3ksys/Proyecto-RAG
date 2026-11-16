"""Router for POST /collections/{collection_id}/sources (B3.2 + B3.11, design §2.2).

Entrypoint for source ingestion:
  1. Authorize the Admin subject on the collection (require_admin_subject();
     admin-acceso-completo-y-shell, api-endpoints
     §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin).
  2. Generate a source_id (UUID) and build the Source domain entity.
  3. Persist the Source row via SourceRepositoryPort (status='queued').
  4. Enqueue the ingest_source job via QueuePort.
  5. Return 201 Created with {source_id, job_id, status="queued"}.

The endpoint persists the Source row BEFORE enqueuing so the worker can UPDATE
sources.status and INSERT chunks (FK: chunks.(source_id, org_id) REFERENCES
sources(id, org_id)) without a ForeignKeyViolationError.

HEXAGONAL BOUNDARY (deuda #1 refactor):
  The raw INSERT lived inline here as sa.text(...). It now lives behind
  SourceRepositoryPort (SQLASourceRepository) — the SAME pattern the worker uses
  with ChunkRepositoryPort/SQLAChunkRepository. This router no longer knows the
  sources table schema; it speaks the domain (Source entity) + a port. The router
  remains the composition root for the request: it owns the transaction and sets
  the tenant GUC, exactly as the worker owns its own transaction.

TRANSACTION DESIGN (B3.11):
  The INSERT is committed in its OWN atomic transaction (a single
  ``async with sessionmaker().begin()`` block) BEFORE queue.enqueue(). This
  guarantees:
  - In production: the worker (async, later) sees the committed row.
  - In E2E tests with InlineExecutingQueuePort: the worker runs synchronously
    during the request, but after the INSERT transaction has already committed,
    so it sees the row under READ COMMITTED isolation.
  Using a yield dependency that commits after the endpoint returns would NOT work
  for the inline queue case (the INSERT would still be uncommitted when the
  worker runs).

Queue adapter (ArqQueueAdapter) connects to Valkey (Fase 6 / B3.4).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect

from mobeats_kb.api.dependencies import (
    get_parser_factory,
    get_queue_port,
    get_search_adapter,
    get_storage_port,
)
from mobeats_kb.api.dependencies.rbac import require_admin_subject
from mobeats_kb.api.schemas.formats import (
    _FORMAT_META,
    SupportedFormat,
    SupportedFormatsResponse,
    label_for_content_type,
    resolve_max_bytes,
)
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.schemas.source_config import ManualConfig
from mobeats_kb.api.schemas.sources import (
    CreateSourceRequest,
    CreateSourceResponse,
    ListSourcesResponse,
    SourceSummary,
    project_sync_status,
    strip_sensitivity_segment,
)
from mobeats_kb.api.settings import Settings, get_settings
from mobeats_kb.application.services.source_naming import (
    DuplicateSourceNameError,
    StaleOverwriteConflictError,
    resolve_overwrite_target,
    suggest_available_name,
)
from mobeats_kb.application.services.upload_policy import (
    UploadTooLargeError,
    assert_within_limit,
    build_raw_storage_key,
    sanitize_filename,
)
from mobeats_kb.application.use_cases.ingest_document import (
    EMBEDDING_THROTTLED_PREFIX,
    ORPHANED_FAILURE_PREFIX,
    PARSE_FAILURE_PREFIX,
    PERSISTENCE_FAILURE_PREFIX,
    STORAGE_FAILURE_PREFIX,
    TIMEOUT_FAILURE_PREFIX,
)
from mobeats_kb.application.use_cases.sync_drive_corpus import (
    DRIVE_FETCH_FAILURE_PREFIX,
    DRIVE_TOO_LARGE_FAILURE_PREFIX,
)
from mobeats_kb.domain.entities.source import Source
from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import CollectionId, OrgId, SourceId
from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import DEFAULT_INDEX
from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import (
    SQLAChunkRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.source_repository import (
    SQLASourceRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.queue_port import QueuePort
from mobeats_kb.ports.search_port import SearchPort
from mobeats_kb.ports.source_repository_port import SourceLockTimeoutError
from mobeats_kb.ports.storage_port import StoragePort

logger = logging.getLogger("mobeats_kb.sources")

router = APIRouter()


@router.post(
    "/collections/{collection_id}/sources",
    status_code=201,
    response_model=CreateSourceResponse,
    summary="Ingest a new source into a project",
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": "Forbidden — insufficient role or not a member",
        },
        409: {
            "model": ProblemDetail,
            "description": "Duplicate source name — see the conflict contract "
            "(existing_source_id, existing_source_type, overwrite_available, "
            "suggested_name). overwrite_available is ALWAYS false on this "
            "JSON endpoint (design.md D6).",
        },
        422: {"model": ProblemDetail, "description": "Invalid request body"},
    },
)
async def create_source(
    collection_id: str,
    body: CreateSourceRequest,
    claims: Claims = Depends(require_admin_subject()),
    queue: QueuePort = Depends(get_queue_port),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> CreateSourceResponse:
    """Create a new ingestion source for a project (B3.11).

    1. Validate body + RBAC (the Admin subject, with collection_id in its set).
    2. Build the Source domain entity (source_id generated here).
    3. Persist it via SourceRepositoryPort in an immediately-committed atomic
       transaction with the tenant GUC set (design §0.1 invariant).
    4. Enqueue the ingest_source background job (QueuePort).
    5. Return 201 Created {source_id, job_id, status="queued"}.

    Security:
      - org_id ALWAYS from claims (never from the request body).
      - collection_id from the URL path; RBAC already validated membership.
      - The queue payload carries the tenant context (claims.org_id/project_ids)
        so the worker can set the tenant GUC in its own transaction.
      - source_type comes from body.config.type (discriminated union).

    WHY persist before enqueue (in its own committed transaction):
      The worker's IngestDocumentUseCase calls persist_chunks which INSERT INTO
      chunks with a FK (source_id, org_id) REFERENCES sources(id, org_id).
      Without the sources row the worker fails with ForeignKeyViolationError.

      The INSERT MUST be in its own committed transaction (not a yield
      dependency) because InlineExecutingQueuePort (E2E test) runs the worker
      synchronously during the request — if the INSERT were still open
      (uncommitted), the worker's READ COMMITTED session would not see it. In
      production, Arq picks up the job AFTER the request transaction commits.

    Duplicate name (source-duplicate-detection, D3/D6): before INSERT, the
    SAME transaction runs ``find_active_by_name``. A conflict raises
    ``DuplicateSourceNameError`` — caught by a dedicated handler
    (``api/error_handlers.py``), never persisted, transaction rolls back.
    ``overwrite_available`` is HARDCODED ``False`` here — this JSON endpoint
    never transports bytes, so there is no new content to overwrite with
    (design.md D6, decision 4). A resolution is a normal re-submit with
    ``name`` already set to the server-suggested free name; there is no
    request-level "confirm overwrite" field for this endpoint to honor.
    """
    source_id = str(uuid.uuid4())

    # config is opaque to the domain (dict[str, object]); model_dump() once,
    # reuse for both the entity and the queue payload so the worker/domain never
    # receive a Pydantic model (requirement: config-opaco-en-la-entidad, design §6).
    config_dict = body.config.model_dump()

    # Build the domain entity. org_id ALWAYS from claims (security invariant);
    # collection_id from the URL path (RBAC already validated membership).
    source = Source(
        id=SourceId(source_id),
        org_id=OrgId(claims.org_id),
        project_id=CollectionId(collection_id),
        name=body.name,
        source_type=SourceType(body.config.type),
        config=config_dict,
        created_at=datetime.now(UTC),
    )

    # Persist the Source via the repository port, inside an immediately-committed
    # atomic transaction. The GUC is SET LOCAL inside the same transaction (design
    # §0.1: GUC before any SQL, cleared after commit). The repo owns NO transaction
    # and sets NO GUC — this router is the composition root, like the worker.
    async with sm() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)
            repo = SQLASourceRepository(conn)

            # source-duplicate-detection (D1/D3): duplicate check BEFORE
            # insert, same transaction. A hit raises — nothing is persisted,
            # the transaction rolls back (the `async with session.begin()`
            # block exits via exception).
            conflicting = await repo.find_active_by_name(collection_id, body.name)
            if conflicting is not None:
                suggested_name = await suggest_available_name(repo, collection_id, body.name)
                raise DuplicateSourceNameError(
                    existing_source_id=conflicting.id,
                    existing_source_type=conflicting.source_type,
                    # ALWAYS false on this JSON endpoint — no bytes transported,
                    # so there is no new content to overwrite with, EVEN for a
                    # manual/manual conflict (design.md D6, decision 4).
                    overwrite_available=False,
                    suggested_name=suggested_name,
                )

            await repo.insert(source)
        # session.begin() auto-commits here — the row is visible to other connections

    # Enqueue the ingestion job with tenant context.
    # Payload contract (design §4.3): {org_id, project_ids, source_id, source_type,
    # config, storage_key}. storage_key=None means the worker derives the key as
    # {org_id}/{source_id}/{filename}. org_id ALWAYS from claims.
    job_id = await queue.enqueue(
        "ingest_source",
        {
            "org_id": claims.org_id,
            # PR2b: LA coleccion en la que se ingesta, no el conjunto entero
            # del llamante. La ingesta de una fuente scopea a una coleccion --la
            # que `require_admin_subject()` acaba de autorizar-- y
            # el resto del conjunto nunca tuvo nada que hacer en este payload.
            # Tras 2b.4 `claims.project_ids` queda en () para todo el mundo, y
            # esto habria mandado un contexto de tenant VACIO al worker.
            "project_ids": [collection_id],
            "source_id": source_id,
            "source_type": body.config.type,
            "config": config_dict,
            "storage_key": None,
        },
    )

    return CreateSourceResponse(source_id=source_id, job_id=job_id, status="queued")


# ---------------------------------------------------------------------------
# GET /collections/{collection_id}/sources — Phase 2, T2-02/T2-03, R-GS-01..R-GS-07
# ---------------------------------------------------------------------------

_LIST_SOURCES_SQL = text(
    """
    SELECT
        s.name,
        s.source_type,
        s.status,
        COUNT(c.id) FILTER (WHERE c.deleted_at IS NULL) AS chunk_count,
        s.id::text,
        s.config->>'error',
        s.config->>'content_type',
        dfs.state,
        dfs.relative_path
    FROM sources s
    LEFT JOIN chunks c ON c.source_id = s.id AND c.org_id = s.org_id
    LEFT JOIN LATERAL (
        SELECT f.state, f.relative_path
        FROM drive_file_state f
        WHERE f.source_id = s.id AND f.org_id = s.org_id
        ORDER BY f.last_seen_at DESC
        LIMIT 1
    ) dfs ON TRUE
    WHERE s.collection_id = :pid
      AND s.deleted_at IS NULL
    GROUP BY s.id, s.name, s.source_type, s.status, dfs.state, dfs.relative_path
    ORDER BY s.created_at DESC
    """
)
"""The list-sources query. `s.id::text` (index 4, web-source-upload-and-delete)
keeps row[0..3]'s exact prior meaning. `s.config->>'error'` (index 5,
sources-debt-paydown, task 3.4) is appended AFTER it, so the index-4 `id` pin
(tests/integration/test_list_sources_rls.py) is unaffected. It selects ONLY the
`error` JSONB key — NEVER the whole `config` blob, which also holds `api_key`
for `openproject` sources (PRD §11.3, design.md U1) — so a credential can never
reach this query's result in the first place. The raw value is read into the
API process solely so `_failure_code` below can classify it; it is never placed
on a response model. `s.config->>'content_type'` (index 6, product addition —
"format" column requested during the dev smoke test, not in the Figma frame)
is appended AFTER `error`, so indices 0..5 (including the index-4 `id` pin and
the index-5 `error` pin) are unaffected. Selects ONLY that one JSONB key, for
the same reason as `error` — never the whole `config` blob. Read into the API
process solely so `label_for_content_type` below can map it to a display
label; the raw MIME is not sensitive, but the same "select the one key you
need, never the blob" discipline is kept regardless. Imported directly by
tests/integration/test_list_sources_rls.py instead of being re-declared there,
so that real-Postgres suite always covers the SQL actually shipped.

`dfs.state` (index 7) and `dfs.relative_path` (index 8) are appended LAST
(drive-shared-drive-sync, task 3.4), so indices 0..6 — including the index-4
`id` pin and the index-5 `error` pin — are unaffected again.

WHY A `LEFT JOIN LATERAL ... LIMIT 1` AND NOT A PLAIN `LEFT JOIN`. Nothing in
the schema makes `drive_file_state.source_id` unique: its index
(`ix_drive_file_state_source`) is non-unique, and the row's real uniqueness is
`(org_id, drive_id, file_id)`. A plain join would therefore FAN OUT on a source
referenced by two file-state rows and DOUBLE this query's `chunk_count`, which
is aggregated in the same statement — a silent wrong number in an existing
column, produced by adding a new one. The lateral bounds it to at most one row
by construction, so the aggregate cannot change. `ORDER BY f.last_seen_at DESC`
makes the pick deterministic rather than whatever the planner returned first.

`f.org_id = s.org_id` is not redundant with RLS: RLS decides which rows are
VISIBLE, the predicate decides which row is JOINED, and the composite
`(source_id, org_id)` FK on `drive_file_state` is what makes the pair the real
key. Same discipline as the `chunks` join right above it."""


# ---------------------------------------------------------------------------
# sources-debt-paydown (D7, task 3.4): closed-set classification of the raw
# `config->>'error'` diagnostic. Total pure function — every input maps to
# either a code from the CLOSED set below or None; the raw string itself
# NEVER crosses into the return value or onto any response model (U1). An
# unrecognized failure degrades to "unknown", never to a passthrough of `raw`.
#
# R2-008 (review correction): this function is the PRODUCER half of a
# matched pair split across the backend/frontend boundary. The CONSUMER is
# `FAILURE_REASON_COPY` in
# `apps/frontend/components/molecules/SourceList.tsx` — adding a new
# sentinel here requires adding a matching key there too, or the frontend
# silently degrades any new code to its generic fallback copy. Nothing
# enforces this pairing automatically.
# ---------------------------------------------------------------------------


def _failure_code(status: str, raw: str | None) -> str | None:
    """Classify a source's raw diagnostic into a closed-set failure code.

    Returns ``None`` unless ``status == "failed"``, and ``None`` again for a
    ``failed`` row that carries no ``error`` key at all (``raw is None`` — a
    legacy row from before this diagnostic existed). Otherwise matches one of
    the sentinels written by the known failure sites (design.md D7 table), or
    ``"unknown"`` for any other raw text — never the raw text itself.
    """
    if status != "failed" or raw is None:
        return None
    if raw.startswith(PARSE_FAILURE_PREFIX):
        return "parse_failed"
    # ingest-nul-sanitization-and-worker-logging (task 3.3, design D5/D6).
    # Produced in `infrastructure/workers/ingest.py` — NOT in the use case:
    # the transaction is opened by the worker (`ingest.py:196-197`), so an
    # `except` inside `IngestDocumentUseCase` that returns would COMMIT rather
    # than roll back (see the Fence B comment, `ingest_document.py:291-301`),
    # and after a failed INSERT asyncpg leaves the transaction aborted so an
    # inner `update_source_status` would raise `InFailedSQLTransaction`.
    # `ingest.py` already logs, opens an independent transaction and re-raises
    # to the dead-letter: the only site with a clean connection.
    #
    # PAIRED WITH `FAILURE_REASON_COPY` in
    # `apps/frontend/components/molecules/SourceList.tsx` — nothing enforces
    # that pairing, so adding a code here REQUIRES adding its copy there.
    if raw.startswith(PERSISTENCE_FAILURE_PREFIX):
        return "persistence_failed"
    # RELI-001 correction: a failure raised while RETRIEVING the raw object
    # (any `StorageError` — AccessDenied, NoSuchKey, NoSuchBucket, endpoint
    # unreachable) happens BEFORE parsing, so it MUST NOT reuse
    # `persistence_failed`, whose copy asserts the file was read and instructs a
    # re-upload that cannot fix a bucket-permission defect. Produced by the
    # dedicated `except StorageError` branch in
    # `infrastructure/workers/ingest.py`, which sits ABOVE the generic handler.
    #
    # PAIRED WITH `FAILURE_REASON_COPY` in SourceList.tsx — same manual pairing
    # warning as above applies to this code too.
    if raw.startswith(STORAGE_FAILURE_PREFIX):
        return "storage_failed"
    # Written by ingest.py's `except asyncio.CancelledError` branch — arq's
    # `job_timeout` firing. Before that branch existed the row was never updated
    # at all and stayed `queued` forever (observed 2026-08-16, an 8 h 29 m job).
    #
    # Its own code rather than `persistence_failed`: nothing was persisted and
    # possibly nothing was even read, so that copy's "Leímos el archivo" would be
    # false — the same defect RELI-001 closed for storage errors. The recovery
    # advice differs too: a timeout means the document is too big for the budget,
    # not that an unchanged retry is worth attempting.
    #
    # PAIRED WITH `FAILURE_REASON_COPY` in SourceList.tsx — same manual pairing
    # warning as the codes above.
    if raw.startswith(TIMEOUT_FAILURE_PREFIX):
        return "timeout_failed"
    # Escrito por el reconciliador, fuera del job. Distinto de `timeout_failed`
    # porque el consejo cambia: un huerfano suele venir de un evento de
    # infraestructura, asi que reintentar el mismo archivo puede funcionar.
    #
    # EMPAREJADO con `FAILURE_REASON_COPY` en SourceList.tsx — mismo aviso de
    # emparejamiento manual que los codigos de arriba.
    if raw.startswith(ORPHANED_FAILURE_PREFIX):
        return "orphaned"
    # resiliencia-throttling-embeddings: written by ingest.py's
    # `except EmbeddingThrottledError` branch on the FINAL try, after the adapter's
    # backoff and the job-level deferred retries both ran out. Before that branch
    # existed, saturation fell into the generic handler as `persistence_failed`,
    # whose copy sends the user to «Sobrescribir» — impossible for a Drive source.
    #
    # PAIRED WITH `FAILURE_REASON_COPY` in SourceList.tsx — same manual pairing
    # warning as the codes above.
    if raw.startswith(EMBEDDING_THROTTLED_PREFIX):
        return "embedding_throttled"
    # drive-shared-drive-sync (task 3.14): Drive refused to hand over the
    # file CONTENT (an export over the ceiling). Written by the sync engine,
    # never by `ingest.py`: by the time the ingest job runs, the raw object is
    # already in storage, so this class of failure cannot reach it.
    #
    # Its own code rather than `storage_failed`: that copy says the problem is
    # ours (the bucket), and here the object never existed because DRIVE would
    # not produce it. The recovery path differs too — it is a Drive-side action.
    #
    # PAIRED WITH `FAILURE_REASON_COPY` in SourceList.tsx — same manual pairing
    # warning as the codes above.
    if raw.startswith(DRIVE_FETCH_FAILURE_PREFIX):
        return "drive_fetch_failed"
    # drive-shared-drive-sync, review correction C-2: the engine REFUSED to
    # materialize the file because it exceeds the ingestion ceiling of its
    # destination format. Drive answered fine; we are the ones saying no.
    #
    # Its own code rather than `drive_fetch_failed`: that copy tells the user to
    # upload the file by hand, and the manual path enforces the SAME cap
    # (`resolve_max_bytes`), so the advice could not work — the exact defect
    # RELI-001 closed for `storage_failed`.
    #
    # PAIRED WITH `FAILURE_REASON_COPY` in SourceList.tsx — same manual pairing
    # warning as the codes above.
    if raw.startswith(DRIVE_TOO_LARGE_FAILURE_PREFIX):
        return "drive_too_large"
    if raw == "No text extracted from document":
        return "no_text_extracted"
    if raw == "Failed to enqueue ingestion job after upload.":
        return "enqueue_failed"
    if raw.startswith("run_ingest_source: project_ids is empty"):
        return "invalid_job_payload"
    return "unknown"


@router.get(
    "/collections/{collection_id}/sources",
    response_model=ListSourcesResponse,
    summary="List ingested sources for a project (read-only)",
    tags=["sources"],
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": "Forbidden — insufficient role or not a member",
        },
    },
)
async def list_sources(
    collection_id: str,
    claims: Claims = Depends(require_admin_subject()),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> ListSourcesResponse:
    """Return a read-only list of sources for a project with their chunk counts (R-GS-01..07).

    Security:
      - RBAC: require_admin_subject() — the collection in the caller's resolved
        set AND the Admin subject (admin-acceso-completo-y-shell).
      - RLS: tenant GUC (app.current_org_id) set via SET LOCAL inside the transaction.
        After COMMIT on a pooled connection the GUC resets to '' → RLS sees NULLIF('',
        '')::uuid = NULL → 0 rows (fail-safe). Cross-tenant queries return [].

    Query design:
      - LEFT JOIN chunks so sources with 0 active chunks appear with chunk_count=0.
      - COUNT FILTER (WHERE c.deleted_at IS NULL) excludes soft-deleted chunks.
      - WHERE s.deleted_at IS NULL excludes soft-deleted sources.
      - GROUP BY s.id so each source appears exactly once regardless of chunk count.

    Response shape (web-source-upload-and-delete + sources-debt-paydown +
    a product addition — 4 fields became 5, then 6, now 7):
      {sources: [{name, type, status, chunk_count, id, failure_code, format_label}]}
      Field 'type' is populated from the source_type DB column via Pydantic alias.
      Field 'id' is the source's unique identifier, so a specific row can be
      targeted for deletion (DELETE /collections/{collection_id}/sources/{source_id},
      below). Field 'failure_code' (sources-debt-paydown) is the CLOSED-set
      classification of a `failed` source's raw diagnostic — see `_failure_code`
      above; the raw diagnostic itself never reaches this response (design.md U1).
      Field 'format_label' (product addition, dev smoke test — NOT in the Figma
      frame for this table) is the human-readable label for the source's
      ingested file format, derived from `s.config->>'content_type'` via
      `label_for_content_type` (api/schemas/formats.py) — the SAME `_FORMAT_META`
      table `GET .../sources/formats` already serves labels from. `None` for a
      source with no recorded content_type (every connector type — only
      `ManualConfig` carries the field).
    """
    async with sm() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)
            result = await conn.execute(_LIST_SOURCES_SQL, {"pid": collection_id})
            rows = result.fetchall()

    sources = [
        SourceSummary(
            name=row[0],
            type=row[1],  # field name 'type'; alias 'source_type' used for dict construction
            status=row[2],
            chunk_count=int(row[3]),
            id=row[4],
            failure_code=_failure_code(row[2], row[5]),
            format_label=label_for_content_type(row[6]),
            # Index 7 is the INTERNAL `drive_file_state.state`; it never reaches
            # the response. What is published is its projection onto the closed
            # `SyncStatus` set (tasks 0.1), decided by a pure function so the
            # precedence rule is mutatable without a database.
            sync_status=project_sync_status(file_state=row[7], ingestion_status=row[2]),
            # Index 8 is the COMPLETE stored path. The first segment is the
            # sensitivity folder and is dropped HERE, on the way out (D19).
            relative_path=strip_sensitivity_segment(row[8]),
        )
        for row in rows
    ]
    return ListSourcesResponse(sources=sources)


# ---------------------------------------------------------------------------
# GET /collections/{collection_id}/sources/formats — web-source-upload-and-delete, D3
# ---------------------------------------------------------------------------


def _build_supported_formats(parsers: ParserFactory, settings: Settings) -> list[SupportedFormat]:
    """Derive the formats list from the INJECTED registry — never hardcoded.

    Degrades gracefully for a registered content_type with no ``_FORMAT_META``
    entry: ``label = content_type``, ``extensions = []`` (never a 500). The
    drift gate that keeps a REAL gap from hiding behind this degrade is
    ``tests/unit/test_formats_contract.py`` (runs over the live registry).

    ``max_bytes`` per entry (review Unit 2, RESIL-001): ``resolve_max_bytes``
    returns the global cap for a format with no format-specific bound, and
    the STRICTER of the two otherwise (e.g. application/json's own
    ``json_max_input_bytes``).
    """
    formats: list[SupportedFormat] = []
    for content_type in parsers.list_supported_types():
        label, extensions = _FORMAT_META.get(content_type, (content_type, ()))
        formats.append(
            SupportedFormat(
                content_type=content_type,
                label=label,
                extensions=list(extensions),
                max_bytes=resolve_max_bytes(content_type, settings),
            )
        )
    return formats


@router.get(
    "/collections/{collection_id}/sources/formats",
    response_model=SupportedFormatsResponse,
    summary="List supported upload formats and the size cap",
    tags=["sources"],
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": "Forbidden — insufficient role or not a member",
        },
    },
)
async def get_supported_formats(
    collection_id: str,
    claims: Claims = Depends(require_admin_subject()),
    parsers: ParserFactory = Depends(get_parser_factory),
) -> SupportedFormatsResponse:
    """Return the currently supported upload formats plus the size cap (D3).

    Security: require_admin_subject() — its only consumer is the upload flow,
    which is Admin-only (admin-acceso-completo-y-shell). Collection-scoped (rather
    than a bare, unscoped route) so the guardrail
    ``test_no_protected_endpoint_allows_optional_project_id`` covers it for
    free — an unscoped route would either be public (leaking the ingestion
    surface) or the app's first auth-without-RBAC route.

    The ``formats`` list is DERIVED from the injected parser registry
    (never hardcoded here or anywhere else — spec text-parsers
    §registry-enumeration-is-the-single-source-of-truth). ``max_bytes``
    single-sources the upload cap so the frontend never hardcodes it either.
    """
    settings = get_settings()
    return SupportedFormatsResponse(
        formats=_build_supported_formats(parsers, settings),
        max_bytes=settings.upload_max_bytes,
    )


# ---------------------------------------------------------------------------
# POST /collections/{collection_id}/sources/upload — web-source-upload-and-delete
# design.md D4/D7/D9/D10/D12, invariants I-1/I-2, carry-forwards CF-1/CF-5.
# ---------------------------------------------------------------------------


async def _once(data: bytes) -> AsyncGenerator[bytes, None]:
    """Single-chunk async generator handing MultiPartParser the ALREADY-BOUNDED
    body (design.md D7). ``MultiPartParser.parse()`` does
    ``async for chunk in self.stream: parser.write(chunk)`` then finalizes once
    the generator is exhausted (starlette/formparsers.py) — one chunk suffices.
    """
    yield data


async def _put_raw_object(
    storage: StoragePort,
    *,
    bucket: str,
    key: str,
    data: bytes,
    content_type: str,
    org_id: str,
    source_id: str,
) -> None:
    """``put_object`` + its two log lines, shared by BOTH upload branches.

    Extracted so the create branch (S3 first, D4) and the overwrite branch
    (repoint first, SEV-S3-RESURRECTION) can order the write differently
    without duplicating the logging. RESIL-003: this write has a real side
    effect with no DB row change to make it discoverable if it fails partway,
    so both outcomes are logged — metadata ONLY, never ``data``.
    """
    try:
        await storage.put_object(bucket, key, data, content_type)
    except Exception:
        logger.error(
            "upload_source: put_object FAILED org_id=%s source_id=%s bucket=%s key=%s",
            org_id,
            source_id,
            bucket,
            key,
        )
        raise
    logger.info(
        "upload_source: put_object OK org_id=%s source_id=%s bucket=%s key=%s",
        org_id,
        source_id,
        bucket,
        key,
    )


@router.post(
    "/collections/{collection_id}/sources/upload",
    status_code=201,
    response_model=CreateSourceResponse,
    summary="Upload a document file as a manual source",
    tags=["sources"],
    responses={
        400: {"model": ProblemDetail, "description": "Malformed multipart body"},
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": "Forbidden — insufficient role or not a member",
        },
        409: {
            "model": ProblemDetail,
            "description": "Duplicate source name — see the conflict contract "
            "(existing_source_id, existing_source_type, overwrite_available, "
            "suggested_name). overwrite_available is true only when the "
            "conflicting source is also manual (design.md D6/D7). A stale or "
            "invalid overwrite_source_id (D7) returns a DIFFERENT 409 contract "
            "(type=.../duplicate-source-conflict-stale, no suggested_name).",
        },
        413: {"model": ProblemDetail, "description": "File exceeds the configured size limit"},
        415: {"model": ProblemDetail, "description": "Unsupported content_type"},
        422: {"model": ProblemDetail, "description": "Missing or invalid multipart part"},
    },
    # FastAPI cannot auto-generate the multipart body schema — the route
    # declares NO File(...)/Form(...) params on purpose (D7/SEV-001, see the
    # handler docstring). Supply it manually so the OpenAPI contract still
    # documents the 3 expected parts.
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "content_type": {"type": "string"},
                            "file": {"type": "string", "format": "binary"},
                        },
                        "required": ["name", "content_type", "file"],
                    }
                }
            },
        }
    },
)
async def upload_source(
    collection_id: str,
    request: Request,
    claims: Claims = Depends(require_admin_subject()),
    queue: QueuePort = Depends(get_queue_port),
    storage: StoragePort = Depends(get_storage_port),
    parsers: ParserFactory = Depends(get_parser_factory),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> CreateSourceResponse:
    """Create a ``manual`` source from an uploaded file (additive to POST /sources).

    MUST NOT declare ``File(...)``/``Form(...)`` anywhere on this signature
    (D7/SEV-001): FastAPI only resolves ``request.form()`` when the route has a
    declared body field (``fastapi/routing.py`` gates that behind
    ``if body_field:``) — with none declared here, the body is NEVER touched by
    FastAPI itself, and this handler is the ONLY code that ever reads it.

    Ordering (D4, non-negotiable): validate -> bounded read -> parse ->
    ``put_object`` -> INSERT (create) / repoint (overwrite) -> enqueue. The
    accepted failure mode is an ORPHANED S3 OBJECT (storage succeeds, a later
    step fails) — never an orphaned row or a job for a missing object. Do NOT
    reorder to INSERT/repoint-first.

    Duplicate name (source-duplicate-detection, I-DUP-2): the check runs in
    its OWN short read-only transaction between reading ``name`` and calling
    ``file_value.read()`` — a conflict is detected having read ZERO bytes of
    the file, so the response costs no storage I/O. ``DuplicateSourceNameError``
    propagates to the dedicated 409 handler (``api/error_handlers.py``).
    ``overwrite_available`` is ``True`` only when the conflicting source is
    also ``manual`` (design.md D6) — the router computes it from
    ``conflicting.source_type``, never hardcoded.

    Overwrite (source-duplicate-detection, D7/D8/D9/D10, I-DUP-1): an
    ``overwrite_source_id`` multipart part (read via ``form.get(...)``, NEVER
    ``Form(...)`` — same D7/SEV-001 reasoning as the rest of this handler's
    body-reading) confirms replacing the EXISTING ``manual`` source's payload
    rather than creating a new row.

    a. ``resolve_overwrite_target`` (D7) independently verifies the raw
       client-supplied id against the SAME ``conflicting`` row
       ``find_active_by_name`` already returned in the SAME transaction —
       never trusts the client's string alone. Any mismatch (non-canonical
       UUID, wrong project, wrong type, or no active row at all) raises
       ``StaleOverwriteConflictError`` — a 409 that never falls back to
       creating a new row (fail-closed, I-DUP-4).
    b. The new bytes are uploaded to a storage key derived from the EXISTING
       ``source_id`` (never a fresh ``uuid.uuid4()``) — same-filename
       overwrites are byte-identical keys (S3 versioning handles it,
       ``build_raw_storage_key``); a filename change produces a NEW key and
       the OLD object is RETAINED, never purged (D9 — PRD §4.3's golden rule,
       no cleanup code in this change).
    c. ``repoint_manual_payload`` (D8) — the SECOND, commit-time validation —
       UPDATEs ``storage_key``/``config``/``status`` on the EXISTING row,
       guarded by ``deleted_at IS NULL AND source_type = 'manual'``. Zero rows
       (a DELETE won the race between step (a) and here) raises
       ``StaleOverwriteConflictError`` and enqueues NOTHING.
    d. ``ingest_source`` is enqueued with the EXISTING ``source_id`` — the
       worker's ALREADY-TESTED re-ingestion branch (``ingest_document.py``,
       behind Fence A/B) does the soft-delete-old-chunks + bump-version work;
       this router NEVER writes ``chunks`` or ``sources.version`` (I-DUP-1).
    e. RBAC: the Admin subject — the same gate as the upload it runs inside
       (admin-acceso-completo-y-shell; source-duplicate-detection
       §overwrite-mismo-tipo-y-tier-write). Before that change it was
       ``gestionar_fuentes_propias``, deliberately NOT escalated; now upload,
       overwrite and delete are all the Admin's. Retiring old chunk content stays
       mitigated: the old chunks are soft-deleted, not physically removed, and
       the raw S3 object survives per D9.

    1. Pre-reject on a DECLARED Content-Length (non-authoritative — a lying
       header must never bypass the bounded drain below).
    2. Drain ``request.stream()`` into a ``bytearray``, asserting the cap
       (``assert_within_limit``, I-1) after EVERY chunk -> 413 past the limit.
    3. Parse the ALREADY-BOUNDED bytes via
       ``starlette.formparsers.MultiPartParser`` directly (CF-5 — drop the
       drain buffer, then the whole-body copy, before the file part is read
       back, keeping peak RAM near ~2x the cap instead of ~3x: drain buffer,
       the ``bytes(buf)`` copy handed to the parser, and the file part's own
       ``read()`` result never all coexist).
    4. CF-1: calling the parser directly BYPASSES Starlette's own
       ``MultiPartException`` -> HTTP 400 translation (that conversion lives
       ONLY in ``Request._get_form``) — wrap ``parse()`` and map it to 400
       ourselves, or a missing ``boundary=`` / an oversize non-file text part
       would otherwise hit the catch-all 500.
    5. Missing/typo'd part -> 422. Unsupported ``content_type`` (checked
       against the INJECTED parser registry, never a hardcoded list) -> 415.
    6. D10/I-2: the SANITIZED basename (``sanitize_filename``) is the ONLY
       filename that ever reaches ``config`` — via the SAME ``ManualConfig``
       schema class the JSON route uses, byte-unchanged — so ``storage_key``
       stays byte-identical to ``ingest_document.py``'s ``canonical_key`` and
       ``workers/ingest.py``'s legacy derivation. A mismatch here would mean
       DELETE purges one S3 object while the other survives.
    7. The two branches order the S3 write DIFFERENTLY, on purpose:
       - create: ``put_object`` -> INSERT (via ``SourceRepositoryPort``, same
         composition as ``create_source`` above) -> ``enqueue`` (D4 — no
         orphaned ROW is possible).
       - overwrite: ``repoint_manual_payload`` -> ``put_object`` ->
         ``enqueue`` (SEV-S3-RESURRECTION — no byte may be written for an
         overwrite whose target a concurrent DELETE already purged).
       See the inline comment at that branch for the full rationale. Do NOT
       unify the two orderings.
    8. D12/MF-07: if ``enqueue`` raises AFTER the INSERT already committed, the
       row is stuck at ``status='queued'`` FOREVER
       (``source_repository.py`` hardcodes that status) — indistinguishable
       from a slow queue. Compensate by marking the row ``failed`` in a
       SECOND, independently committed transaction, then re-raise (-> 500).
       FIXD-1: the SAME compensation applies to a ``put_object`` that fails
       after the overwrite branch's ``repoint_manual_payload`` committed —
       that UPDATE also sets ``status = 'queued'``, so the row would be just
       as permanently stuck, pointing at an object that never landed. Both
       committed-then-failed paths compensate; the create branch's
       ``put_object`` does NOT, because no row exists yet to compensate.

    Security: ``org_id`` ALWAYS from claims (never the request body); the
    storage key prefix is ``{org_id}/...`` and ``sanitize_filename`` rejects
    path segments, so no cross-org key is reachable (threat matrix: path
    traversal). RBAC: ``require_admin_subject()``.
    """
    settings = get_settings()
    limit = settings.upload_max_bytes

    # 1. Pre-reject on a DECLARED Content-Length — NEVER authoritative on its
    # own (a client can lie); the bounded drain below is the real enforcement.
    declared_length = request.headers.get("content-length")
    if declared_length is not None:
        try:
            if int(declared_length) > limit:
                raise HTTPException(413, detail="Upload exceeds the configured size limit.")
        except ValueError:
            pass  # malformed header — fall through to the bounded read

    # 2. Bounded drain of the RAW ASGI stream (I-1). Asserting after EVERY
    # chunk means a body far larger than the cap is rejected having consumed
    # at most cap + one chunk — never the whole body (SEV-001 proof test).
    buf = bytearray()
    try:
        async for chunk in request.stream():
            buf += chunk
            try:
                assert_within_limit(len(buf), limit)
            except UploadTooLargeError as exc:
                raise HTTPException(
                    413, detail="Upload exceeds the configured size limit."
                ) from exc
    except ClientDisconnect as exc:
        # RESIL-001: the client disconnecting mid-drain raises starlette's
        # ClientDisconnect out of `request.stream()`. A disconnect is not a
        # server failure — map it to a 4xx instead of letting it reach the
        # generic 500 catch-all (whose response the client cannot receive
        # anyway, but which would otherwise log a scary, misleading stack
        # trace for ordinary client behaviour).
        raise HTTPException(400, detail="Client disconnected before the upload finished.") from exc
    body_bytes = bytes(buf)
    del buf  # CF-5 — drop the mutable drain buffer once the immutable copy exists

    try:
        form = await MultiPartParser(request.headers, _once(body_bytes)).parse()
    except (MultiPartException, KeyError) as exc:
        # CF-1 — see handler docstring point 4. RESIL-002/RELIABILITY-001
        # (CF-1's sibling): `MultiPartParser.parse()` FIRST does
        # `self.headers["Content-Type"]` (starlette/formparsers.py) — a body
        # with NO Content-Type header at all raises a bare KeyError there,
        # before boundary parsing ever runs, so `MultiPartException` alone did
        # not cover this path and it fell through to the 500 catch-all.
        raise HTTPException(400, detail="Malformed multipart body.") from exc
    finally:
        del body_bytes  # CF-5 — drop the whole-body copy before the file read-back

    try:
        try:
            name_value = form["name"]
            content_type_value = form["content_type"]
            file_value = form["file"]
        except KeyError as exc:
            raise HTTPException(
                422, detail=f"Missing required multipart part: {exc.args[0]!r}."
            ) from exc

        if not isinstance(file_value, UploadFile):
            raise HTTPException(422, detail="The 'file' part must be an uploaded file.")

        name = str(name_value)
        content_type = str(content_type_value)

        # 5b. content_type validated against the INJECTED registry — the SOLE
        # authority (spec text-parsers §registry-enumeration-is-the-single-
        # source-of-truth), never a hardcoded list in this endpoint.
        if content_type not in parsers.list_supported_types():
            raise HTTPException(415, detail="Unsupported content_type.")

        # source-duplicate-detection (I-DUP-2): duplicate check BEFORE any
        # byte of the file is read — a short, own read-only transaction so a
        # conflict costs zero storage I/O. `overwrite_source_id` is read with
        # `form.get(...)` — NEVER `Form(...)` (D7/SEV-001, see the handler
        # docstring's opening note: declaring a body field would make FastAPI
        # itself resolve `request.form()`, which this handler must be the
        # ONLY code to ever touch). D1b: `overwrite_available` is now REAL —
        # `conflicting.source_type == "manual"` (Commit B hardcoded False on
        # both call sites; the JSON endpoint above still does, by design D6).
        overwrite_source_id_raw = form.get("overwrite_source_id")
        target_id: str | None = None
        async with sm() as dup_session:
            async with dup_session.begin():
                dup_conn = await dup_session.connection()
                await set_tenant_guc(dup_conn, claims)
                dup_repo = SQLASourceRepository(dup_conn)
                conflicting = await dup_repo.find_active_by_name(collection_id, name)
                if overwrite_source_id_raw is not None:
                    # D7: fail-closed validation of the CLIENT-supplied id —
                    # never trusted, independently confirmed against the
                    # authoritative row `find_active_by_name` just returned.
                    # Any mismatch raises StaleOverwriteConflictError (409),
                    # caught by its own dedicated handler — NEVER falls
                    # through to a normal create (I-DUP-4).
                    target_id = resolve_overwrite_target(conflicting, str(overwrite_source_id_raw))
                elif conflicting is not None:
                    suggested_name = await suggest_available_name(dup_repo, collection_id, name)
                    raise DuplicateSourceNameError(
                        existing_source_id=conflicting.id,
                        existing_source_type=conflicting.source_type,
                        overwrite_available=(conflicting.source_type == "manual"),
                        suggested_name=suggested_name,
                    )
                # else: conflicting is None and no overwrite requested — a
                # genuinely free name, fall through to the normal create path.

        raw_bytes = await file_value.read()

        # review Unit 2 (RESIL-001): some content_types have a format-specific
        # ingestion cap STRICTER than the global upload_max_bytes (e.g. JSON's
        # json_max_input_bytes, sized for the parser's own memory bound, not
        # transport) — see api/schemas/formats.py's resolve_max_bytes. Without
        # this check, a body between the format's own cap and the global cap
        # uploaded successfully (201), got enqueued, and only THEN failed in
        # the worker with a `parse_failed` message that falsely reads
        # "corrupted or unsupported format" — a silent-rejection window that
        # retries forever. Checked BEFORE any DB row or S3 write (no
        # compensation needed, unlike D12/FIXD-1's post-commit failures).
        format_cap = resolve_max_bytes(content_type, settings)
        if len(raw_bytes) > format_cap:
            raise HTTPException(
                413,
                detail=(f"Upload exceeds the size limit for {content_type} ({format_cap} bytes)."),
            )

        safe_name = sanitize_filename(file_value.filename or "upload")
        is_overwrite = target_id is not None
        source_id = target_id if target_id is not None else str(uuid.uuid4())
        storage_key = build_raw_storage_key(claims.org_id, source_id, safe_name)

        # D10/I-2 — see handler docstring point 6. ManualConfig is REUSED
        # unmodified (frozen decision 2 / backward compatibility).
        config_dict = ManualConfig(
            type="manual", filename=safe_name, content_type=content_type
        ).model_dump()

        # SOLO la rama CREATE consume esta entidad (`repo.insert(source)` más
        # abajo). En la rama de SOBRESCRITURA se descarta: ahí no se inserta una
        # fila nueva, se repunta la existente con `repoint_manual_payload`, que
        # es exactamente lo que D8 exige (la fila NO se reemplaza entera).
        #
        # R2-013: se construye antes del branch por simetría con `config_dict`,
        # que sí usan las dos ramas — pero sin esta nota se lee como si la fila
        # se reemplazara de cuajo en ambos caminos, que es justo lo prohibido.
        # No se mueve dentro del `else` a propósito: `source_id` y `storage_key`
        # se derivan arriba y agrupar su uso acá mantiene visible de dónde salen.
        source = Source(
            id=SourceId(source_id),
            org_id=OrgId(claims.org_id),
            project_id=CollectionId(collection_id),
            name=name,
            source_type=SourceType.MANUAL,
            config=config_dict,
            created_at=datetime.now(UTC),
            storage_key=storage_key,
        )

        # 7. The two branches have DELIBERATELY OPPOSITE orderings, each for its
        # own reason. Do NOT "unify" them (SEV-S3-RESURRECTION).
        if is_overwrite:
            # OVERWRITE: repoint FIRST, put_object only after it succeeds.
            #
            # design.md D8: the repoint is the SECOND, commit-time validation
            # and the router's ONLY write to `sources` on this path — I-DUP-1
            # forbids it from touching `chunks` or bumping `sources.version`;
            # that stays exclusively the worker's re-ingestion branch, behind
            # Fence B (ingest_document.py). `deleted_at IS NULL` guards against
            # a DELETE that committed between D7's validation (above) and this
            # UPDATE: 0 rows -> the row died in between -> 409 stale, no
            # enqueue.
            #
            # WHY THIS BRANCH INVERTS D4's S3-FIRST ORDERING
            # (SEV-S3-RESURRECTION, review lens `review-resilience`):
            # with put_object first, a DELETE that commits AND purges inside the
            # window between D7 and the S3 write made the overwrite RE-CREATE
            # the raw object at the very key that DELETE had just purged. The
            # repoint then correctly returned 0 rows -> 409, so the net state
            # was: row soft-deleted, index purged, chunks soft-deleted — and the
            # deleted document's bytes back in the bucket, referenced by
            # NOTHING. That is NOT "the same as D4's ordinary orphan" (as an
            # earlier comment here claimed): D4's create-path orphan belongs to
            # a row that never existed and against which no purge contract was
            # ever made, whereas this one DEFEATS an already-completed,
            # user-visible (204) delete-and-purge contract. It is also
            # PERMANENT, not 30-day bounded: bucket versioning is ON
            # (infra/terraform/modules/data/s3.tf), so the DELETE writes a
            # delete MARKER and the resurrected object becomes the CURRENT
            # version, which `expire-noncurrent-versions` never reaches.
            #
            # Repoint-first closes that window BY CONSTRUCTION rather than
            # narrowing it: no byte is ever written for an overwrite whose
            # target did not survive. A `deleted_at IS NULL` re-check under a
            # row lock immediately before put_object was the alternative, but it
            # would have to HOLD that lock across an S3 round trip to actually
            # close the window — the exact latency hazard
            # `source_repository_port.py`'s `repoint_manual_payload` docstring
            # already documents for concurrent overwrites.
            #
            # D4's S3-first ordering exists to avoid an orphaned ROW (a `sources`
            # row whose bytes never landed, permanently stuck 'queued'). An
            # earlier version of this comment argued that "this branch INSERTS NO
            # ROW, so that rationale does not bind it" — that was a CATEGORY
            # ERROR (FIXD-1). D4 guards against a row whose bytes never landed,
            # and a REPOINTED row whose bytes never landed is the SAME hazard on
            # an UPDATE instead of an INSERT: `repoint_manual_payload` sets
            # `status = 'queued'` and COMMITS, so the row is left exactly as
            # stuck as D4's orphan would be — and worse in one respect, since the
            # committed repoint has already discarded the pointer to the PREVIOUS
            # payload, making the old version unreachable through the row. The
            # create path below keeps D4 unchanged.
            #
            # The failure mode is therefore COMPENSATED, not accepted: a
            # put_object that fails after a successful repoint marks the row
            # `failed` in a SECOND, independently committed transaction and
            # re-raises (-> 500), exactly as the enqueue path does below
            # (D12/MF-07, handler docstring point 8). Leaving it at 'queued'
            # would be indistinguishable from a slow queue forever
            # (`SourceList.tsx` paints `queued` as ordinary processing), which
            # this very handler already declares unacceptable. The enqueue never
            # runs, so the worker never reads the missing key, and a re-upload
            # repoints it again. What repoint-first buys remains intact: no byte
            # is ever written for an overwrite whose target a concurrent DELETE
            # already purged.
            async with sm() as session:
                async with session.begin():
                    conn = await session.connection()
                    await set_tenant_guc(conn, claims)
                    repointed_id = await SQLASourceRepository(conn).repoint_manual_payload(
                        source_id, collection_id, storage_key, config_dict
                    )
            if repointed_id is None:
                # SEV-OVERWRITE-UNOBSERVABLE: WARNING, not INFO — `mobeats_kb.*`
                # INFO records are dropped in this process (no handler is
                # configured in `apps/backend/src`), so an INFO line here would
                # be invisible in production. `storage_key` is included on
                # purpose: it is the key an operator would need if this branch
                # ever DID leave something behind.
                logger.warning(
                    "upload_source: overwrite went stale at the D8 repoint (0 rows) — "
                    "no bytes were written and no job was enqueued "
                    "org_id=%s source_id=%s bucket=%s key=%s",
                    claims.org_id,
                    source_id,
                    settings.storage_bucket_raw,
                    storage_key,
                )
                raise StaleOverwriteConflictError(stage="d8-repoint", storage_key=storage_key)
            try:
                await _put_raw_object(
                    storage,
                    bucket=settings.storage_bucket_raw,
                    key=storage_key,
                    data=raw_bytes,
                    content_type=content_type,
                    org_id=claims.org_id,
                    source_id=source_id,
                )
            except Exception:
                # FIXD-1 — the repoint above ALREADY COMMITTED `storage_key`,
                # `config` and `status = 'queued'`. Without this branch the row
                # would stay 'queued' forever while pointing at an object that
                # does not exist: indistinguishable from a slow queue, and with
                # the previous payload's pointer already discarded. Same
                # compensation shape as the enqueue path below (D12/MF-07): a
                # SECOND, independently committed transaction, then re-raise.
                # `storage_key` is logged on purpose — it is what an operator
                # needs to locate the inconsistency (`_put_raw_object` already
                # logs at ERROR, but this line records the DB-side consequence).
                logger.exception(
                    "upload_source: put_object failed after the overwrite repoint "
                    "committed — marking source failed (org_id=%s source_id=%s "
                    "bucket=%s key=%s)",
                    claims.org_id,
                    source_id,
                    settings.storage_bucket_raw,
                    storage_key,
                )
                async with sm() as put_fail_session:
                    async with put_fail_session.begin():
                        put_fail_conn = await put_fail_session.connection()
                        await set_tenant_guc(put_fail_conn, claims)
                        await SQLAChunkRepository(put_fail_conn).update_source_status(
                            source_id,
                            "failed",
                            error_message=(
                                "Failed to upload the raw object after the source was "
                                "repointed to the new payload; the stored storage_key "
                                "has no object behind it. Re-upload to repoint it again."
                            ),
                        )
                raise
        else:
            # CREATE: D4 ordering — put_object BEFORE the row exists. A failure
            # here propagates to the 500 catch-all with ZERO rows created, so
            # there is never a `sources` row whose bytes never landed. The
            # accepted failure mode is the mirror image: an orphaned S3 object
            # belonging to no row (RESIL-003 — logged, metadata only, never
            # raw_bytes). Do NOT reorder this branch (see the overwrite branch
            # above for why the two differ).
            await _put_raw_object(
                storage,
                bucket=settings.storage_bucket_raw,
                key=storage_key,
                data=raw_bytes,
                content_type=content_type,
                org_id=claims.org_id,
                source_id=source_id,
            )
            async with sm() as session:
                async with session.begin():
                    conn = await session.connection()
                    await set_tenant_guc(conn, claims)
                    await SQLASourceRepository(conn).insert(source)
                # session.begin() auto-commits here — the row is visible to
                # other connections BEFORE enqueue runs (mirrors create_source
                # above).

        try:
            job_id = await queue.enqueue(
                "ingest_source",
                {
                    "org_id": claims.org_id,
                    # PR2b: idem create_source -- LA coleccion del path.
                    "project_ids": [collection_id],
                    "source_id": source_id,
                    "source_type": "manual",
                    "config": config_dict,
                    "storage_key": storage_key,
                },
            )
        except Exception:
            # 8. D12/MF-07 — see handler docstring point 8.
            logger.exception(
                "upload_source: enqueue failed after commit — marking source "
                "failed (org_id=%s source_id=%s)",
                claims.org_id,
                source_id,
            )
            async with sm() as fail_session:
                async with fail_session.begin():
                    fail_conn = await fail_session.connection()
                    await set_tenant_guc(fail_conn, claims)
                    await SQLAChunkRepository(fail_conn).update_source_status(
                        source_id,
                        "failed",
                        error_message="Failed to enqueue ingestion job after upload.",
                    )
            raise
    finally:
        await form.close()

    return CreateSourceResponse(source_id=source_id, job_id=job_id, status="queued")


# ---------------------------------------------------------------------------
# DELETE /collections/{collection_id}/sources/{source_id} — web-source-upload-and-delete
# design.md D6/D8/D9/D13, invariants I-2/I-3, carry-forward CF-2.
# ---------------------------------------------------------------------------


@router.delete(
    "/collections/{collection_id}/sources/{source_id}",
    status_code=204,
    summary="Delete a source: soft-delete its chunks and purge the search index + raw object",
    tags=["sources"],
    responses={
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {
            "model": ProblemDetail,
            "description": (
                "Forbidden — requires the ADMIN subject (declared hole: none of the "
                "11 named permissions covers deleting a foreign source)"
            ),
        },
        404: {"model": ProblemDetail, "description": "Source not found in this project"},
        409: {
            "model": ProblemDetail,
            "description": "Timed out waiting for a concurrent ingest job's row lock",
        },
    },
)
async def delete_source(
    collection_id: str,
    source_id: str,
    claims: Claims = Depends(require_admin_subject()),
    search: SearchPort = Depends(get_search_adapter),
    storage: StoragePort = Depends(get_storage_port),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
) -> Response:
    """Soft-delete a source and purge every trace of its raw object (design.md D6).

    RBAC: ``require_admin_subject()`` — the DECLARED, REVERSIBLE HOLE of the
    new model. None of the 11 named permissions of the requirement covers
    deleting a source somebody else uploaded: the 5 platform ones reach
    "add/deactivate one's OWN sources" ("deactivate" is not "delete", "own" is
    not "foreign") and the 6 admin ones never mention sources at all.
    ``api-endpoints`` §delete-source-action-delete-tier resolves it with an
    explicit assumption — restricted to the Admin subject, and MUST NOT be
    grantable to an Area+Nivel subject. Opening it later is one permission and
    one grant; closing it later would be a leak. See
    ``RbacService.authorize_admin_subject``.

    Ordering is NON-NEGOTIABLE (D6): DB transaction (soft-delete the source row
    + its chunks) -> OpenSearch purge -> S3 purge. DB-first keeps the purge
    behind RLS + ``collection_id`` (closes an IDOR on ``delete_by_term`` — a
    caller can only ever purge an index/object that a row THEY own actually
    referenced). Do NOT reorder.

    Idempotency (D6): ``soft_delete()`` uses
    ``deleted_at = COALESCE(deleted_at, now())`` — deliberately WITHOUT
    ``AND deleted_at IS NULL`` — so a repeat DELETE on an already-deleted
    source returns the SAME ref (the original timestamp is preserved) and
    204 again, and BOTH purges re-run. This is also the recovery path for a
    purge that failed after the first call's DB commit (D13): re-issuing the
    same DELETE needs only the id the caller already holds, not a row that is
    still listed (soft-deleted sources are hidden by
    ``WHERE s.deleted_at IS NULL`` in ``list_sources`` above).

    CF-2: Fence B (``ChunkRepositoryPort.is_source_deleted(lock=True)``, in
    ``IngestDocumentUseCase.execute()``) holds a ``FOR UPDATE`` row lock
    through the tail of a concurrent ingest transaction. ``soft_delete()``
    bounds the wait via ``Settings.delete_lock_timeout_ms`` (``SET LOCAL
    lock_timeout``) and raises ``SourceLockTimeoutError`` on expiry, mapped
    here to 409 — distinguishable from D13's 500.

    MF-06: a purge failure AFTER the DB commit propagates (never swallowed —
    unlike the ingest pipeline's best-effort OpenSearch degrade). BM25 hits are
    served straight from OpenSearch's ``_source`` (never re-hydrated from
    Postgres), so a failed OpenSearch purge would otherwise leave retrievable
    CONTENT behind a 204, not merely stale metadata.

    MF-01: there is NO ``sources.filename`` column. The legacy (``storage_key``
    IS NULL) fallback key is derived from ``config->>'filename'`` — the RAW,
    never-sanitized value — so it stays byte-identical to
    ``infrastructure/workers/ingest.py``'s derivation.

    RISK-001: BOTH purges are anchored to the ROW's canonical id
    (``ref.id``, read back by ``soft_delete()``'s own ``RETURNING``), never to
    the raw ``source_id`` path parameter — asyncpg normalizes a UUID string
    CLIENT-SIDE before the DB comparison (accepts upper-case hex, tolerates
    missing hyphens), so a non-canonical alias of a real id would otherwise
    still match the row while a purge built from that SAME raw string would
    miss the canonical-lower-case OpenSearch term and derive a legacy S3 key
    that never existed — a 204 that leaves content retrievable via BM25. In
    ADDITION (defense in depth), the path parameter itself is parsed and
    canonicalized via ``uuid.UUID(...)`` before it is used at all; anything
    unparseable is a 404 (not 422 — indistinguishable from "no such source",
    preserving the existing no-leak posture).
    """
    # RISK-001 (edge normalization): reject a source_id that does not even
    # parse as a UUID BEFORE touching the database. `source_id` is typed
    # `str` (not `UUID`) deliberately so FastAPI never 422s here — an
    # unparseable id is treated exactly like an unknown one.
    try:
        canonical_source_id = str(uuid.UUID(source_id))
    except ValueError as exc:
        raise HTTPException(404, detail="Source not found.") from exc

    settings = get_settings()
    async with sm() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)
            try:
                ref = await SQLASourceRepository(conn).soft_delete(
                    canonical_source_id, collection_id
                )
            except SourceLockTimeoutError as exc:
                raise HTTPException(
                    409, detail="Timed out waiting for a concurrent operation to finish."
                ) from exc
            if ref is None:
                raise HTTPException(404, detail="Source not found.")
            # RISK-001 (row-derived defense): ref.id — NOT canonical_source_id,
            # and NEVER the raw path parameter — anchors every downstream
            # operation from here on, so purges are keyed off what the
            # database actually matched.
            await SQLAChunkRepository(conn).soft_delete_active_chunks(ref.id)
        # session.begin() commits here — the soft-delete is durable BEFORE
        # either purge below runs (D6: DB txn first, behind RLS + collection_id).

    key = ref.storage_key
    if key is None and ref.legacy_filename:
        # MF-01: legacy (pre-storage_key) row — derive the fallback key from
        # the RAW config->>'filename' via the SAME named function the upload
        # endpoint uses (READ-004), byte-identical to
        # infrastructure/workers/ingest.py's derivation (the sanitizer is NOT
        # in that derivation path — build_raw_storage_key does not sanitize).
        key = build_raw_storage_key(claims.org_id, ref.id, ref.legacy_filename)

    # D6/MF-06: OpenSearch next. LEAK-CRITICAL — deliberately NOT wrapped in a
    # try/except like the ingest pipeline's best-effort degrade
    # (ingest_document.py). A raise here propagates to the 500 catch-all;
    # re-issuing the same DELETE is the recovery path (D13, idempotent by D6).
    # RESIL-003: this is the irreversible destructive path — log both branches
    # (ids/counts only, never chunk content) so an operator has a signal.
    # RISK-001 note: the term uses ref.id — the ROW's canonical id.
    try:
        purged_docs = await search.delete_by_term(DEFAULT_INDEX, "source_id", ref.id)
    except Exception:
        logger.error(
            "delete_source: OpenSearch purge FAILED (leak risk) org_id=%s source_id=%s index=%s",
            claims.org_id,
            ref.id,
            DEFAULT_INDEX,
        )
        raise
    # Stop discarding the signal: delete_by_term's int return is the ONLY
    # observable proof a purge actually matched documents — log it so a
    # 0-document purge on a source that had chunks is visible, not silent.
    logger.info(
        "delete_source: OpenSearch purge OK org_id=%s source_id=%s index=%s docs_deleted=%d",
        claims.org_id,
        ref.id,
        DEFAULT_INDEX,
        purged_docs,
    )

    # D6: S3 last. delete_object is silently idempotent on a miss (ports/
    # storage_port.py) — exactly why storage_key is persisted (D1): a
    # key-derivation drift would otherwise orphan the object with no error.
    if key is not None:
        try:
            await storage.delete_object(settings.storage_bucket_raw, key)
        except Exception:
            logger.error(
                "delete_source: S3 purge FAILED org_id=%s source_id=%s bucket=%s key=%s",
                claims.org_id,
                ref.id,
                settings.storage_bucket_raw,
                key,
            )
            raise
        logger.info(
            "delete_source: S3 purge OK org_id=%s source_id=%s bucket=%s key=%s",
            claims.org_id,
            ref.id,
            settings.storage_bucket_raw,
            key,
        )
    else:
        logger.warning(
            "delete_source: no storage_key and no legacy filename for source_id=%s — "
            "skipping the S3 purge (nothing to purge).",
            ref.id,
        )

    return Response(status_code=204)
