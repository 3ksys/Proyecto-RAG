"""Real ingest_source worker implementation (Fase 10 / B3.7).

Replaces the _ingest_source_impl STUB from worker_settings.py.

Design §7.1: ingest_source reconstructs Claims, opens an async session,
sets the tenant GUC inside the transaction, builds the infra adapters/repos,
and calls IngestDocumentUseCase.execute().

The _make_job_wrapper dead-letter logic from worker_settings.py (Fase 6)
continues to wrap this function — it is NOT re-implemented here.

RECONCILIATION decisions documented:
  1. config.text vs storage_key: raw comes from MinIO via storage_key (design §4.3).
     Tests pre-populate MinIO before executing the pipeline.
  2. Worker filename: design ingest.py (chosen) vs spec ingestion_worker.py.
     Using ingest.py per design §7.1. Spec reference updated in reconciliation notes.
  3. transcript/video status: using 'pending_transcription' (table CHECK constraint)
     NOT 'pending_parser' (old spec wording). Source: design §7.1 + migration CHECK.

SCOPE (historical, B3): manual/pdf/docx via storage + transcript/video pending. Embedding
       (B4/B8) and re-ingestion were added later; embedding saturation has its own
       retry branch (resiliencia-throttling-embeddings, see `IngestRetryRequested`).

FINDING-2 FIX (Fase 10 adversarial review):
  StorageError and DB errors previously left source in 'queued' forever because
  exceptions propagated out of the 'async with session.begin()' block causing a
  ROLLBACK — including any update_source_status('failed') that may have been attempted
  inside the same transaction.
  Fix: catch all non-ParseError exceptions in run_ingest_source and open a SEPARATE
  transaction (new session.begin()) to mark the source 'failed'.  That second txn
  is independent — it succeeds even though the first txn was rolled back.

FINDING-3 FIX (Fase 10 adversarial review):
  Using org_id as project_id fallback when project_ids is empty fabricates tenancy
  and produces an FK violation (chunks_project_id_org_id_fkey). Fix: fail explicitly
  with a descriptive error message when project_ids is empty for parseable types.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any

logger = logging.getLogger("mobeats_kb.worker.ingest")

# Deferred wait before the NEXT try when the embeddings provider stays saturated, indexed
# by the try that just failed (1st -> 120 s, 2nd -> 300 s, 3rd -> 600 s). Each one sits on
# top of the adapter's own in-job backoff, so a throttling storm gets ~17 minutes of
# headroom across the job before the source is marked failed.
EMBEDDING_THROTTLED_RETRY_DEFERS_S: tuple[int, ...] = (120, 300, 600)


class IngestRetryRequested(Exception):
    """The ingest job asks the queue to run it again after ``defer_seconds``.

    The worker's own signal, deliberately NOT ``arq.Retry``: ``arq`` may only be imported
    inside ``infrastructure/adapters/queue/`` (``test_arq_not_imported_outside_adapter``).
    The worker decides and writes the source status; ``worker_settings._ingest_source_impl``
    translates this signal into ``arq.Retry(defer=...)``.
    """

    def __init__(self, defer_seconds: int) -> None:
        super().__init__(f"ingest job retry requested in {defer_seconds}s")
        self.defer_seconds = defer_seconds


class _StatusTrackingRepo:
    """Delegates to the chunk repository and remembers the LAST source status it was told to write.

    WHY. ``IngestDocumentUseCase.execute`` returns ``None`` for a completed source and also for
    a parse failure, an empty text and a transcript parked in ``pending_transcription``, and
    ``run_ingest_source`` reports ``ok`` for all four. The client-extraction hook must run only
    for a source that ended ``completed``, so it asks the one place that knows: the status the
    use case last wrote. ``execute()``'s return value is a contract other tests pin, so it is
    not changed to carry this.
    """

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.last_status: str | None = None

    async def update_source_status(
        self, source_id: str, status: str, error_message: str | None = None
    ) -> None:
        self.last_status = status
        await self._inner.update_source_status(source_id, status, error_message=error_message)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


async def _enqueue_client_extraction(ctx: dict[str, Any], *, org_id: str, source_id: str) -> None:
    """Enqueue ``extract_source_clients`` for a source that just completed — NEVER raises.

    Called AFTER the ingest transaction committed and its success was logged, so nothing here
    can undo or fail the ingest: any ``Exception`` is a WARNING (a source whose extraction is
    not enqueued simply stays "pending" for the catalog and is picked up by the backfill).
    ``BaseException`` (cancellation) is deliberately not caught.
    """
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.workers.extract_clients import EXTRACT_CLIENTS_TASK

    try:
        if not get_settings().client_extraction_enabled:
            return
        redis = ctx.get("redis")
        if redis is None:
            logger.warning(
                "client extraction not enqueued (no queue connection in ctx): "
                "org_id=%s source_id=%s",
                org_id,
                source_id,
            )
            return
        from mobeats_kb.infrastructure.adapters.queue.arq_adapter import ArqQueueAdapter

        await ArqQueueAdapter(redis).enqueue(
            EXTRACT_CLIENTS_TASK, {"org_id": org_id, "source_id": source_id}
        )
    except Exception as exc:  # noqa: BLE001 — best effort by design (D6)
        logger.warning(
            "client extraction not enqueued (ingest unaffected): org_id=%s source_id=%s error=%r",
            org_id,
            source_id,
            exc,
        )


def _embedding_throttled_retry_defer_s(job_try: int) -> int:
    """Defer for the retry that follows try ``job_try`` (1-based); the last value repeats."""
    index = min(max(job_try, 1), len(EMBEDDING_THROTTLED_RETRY_DEFERS_S)) - 1
    return EMBEDDING_THROTTLED_RETRY_DEFERS_S[index]


async def run_ingest_source(
    ctx: dict[str, Any],
    *,
    org_id: str,
    project_ids: list[str],
    source_id: str,
    source_type: str,
    config: dict[str, Any],
    storage_key: str | None = None,
    job_try: int = 1,
    max_tries: int = 1,
) -> dict[str, Any]:
    """Execute the real ingestion pipeline for a source.

    Called by the ingest_source job function in worker_settings.py.
    This function IS the real implementation that replaces the STUB.

    Args:
        ctx:         arq worker context — must have 'sessionmaker' and 'storage'.
        org_id:      Tenant org UUID. Required — never inferred (design §4.3).
        project_ids: Tenant project UUIDs. At least one expected.
        source_id:   Source entity UUID to ingest.
        source_type: SourceType string ('manual', 'transcript', 'video', ...).
        config:      Validated source config dict (filename, content_type keys).
        storage_key: Object key in the raw bucket where the file was uploaded.
                     Required for parseable source types (manual, pdf, docx).
                     For transcript/video the pipeline short-circuits to
                     pending_transcription without fetching the object.
        job_try:     1-based number of this attempt (arq's ``ctx["job_try"]``).
        max_tries:   Total attempts the queue allows. The defaults (1/1) make every
                     attempt final, i.e. no job-level retry unless the caller opts in.

    Returns:
        dict with status, source_id, org_id, chunks_count.

    Raises:
        ValueError: If org_id is missing (design §4.3 hard requirement).
        IngestRetryRequested: Embedding saturation on a non-final try — the source
            was left ``queued`` and the job must be re-enqueued after the defer.
        Any storage/DB exception propagates to the dead-letter wrapper.
    """
    if not org_id:
        raise ValueError("run_ingest_source: org_id is required (design §4.3)")

    # Build required objects from context
    sessionmaker = ctx.get("sessionmaker")
    storage = ctx.get("storage")

    if sessionmaker is None:
        raise RuntimeError(
            "run_ingest_source: ctx['sessionmaker'] is None — "
            "worker startup must set it. Check _worker_startup."
        )
    if storage is None:
        raise RuntimeError(
            "run_ingest_source: ctx['storage'] is None — "
            "worker startup must set it. Check _worker_startup."
        )

    # Import infra pieces HERE (inside the worker function, not at module level)
    # to keep the import graph clean for lint-imports at the use case level.
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.application.services.chunking import ChunkingService
    from mobeats_kb.application.services.upload_policy import build_raw_storage_key
    from mobeats_kb.application.use_cases.ingest_document import (
        ABORTED_SOURCE_DELETED_STATUS,
        EMBEDDING_THROTTLED_PREFIX,
        PERSISTENCE_FAILURE_PREFIX,
        STORAGE_FAILURE_PREFIX,
        TIMEOUT_FAILURE_PREFIX,
        IngestDocumentUseCase,
    )
    from mobeats_kb.infrastructure.adapters.embedding.exceptions import EmbeddingThrottledError
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import (
        SQLAChunkRepository,
    )
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims
    from mobeats_kb.ports.storage_port import StorageError

    # Extract content_type and filename from config
    content_type: str = str(config.get("content_type", "application/octet-stream"))
    filename: str = str(config.get("filename", "document"))
    language: str = str(config.get("language", "en"))
    source_url: str = str(config.get("source_url", "") or config.get("filename", ""))

    # FINDING-3 FIX: do NOT fabricate project_id from org_id when project_ids is empty.
    # A missing project_ids is an invalid payload — fail explicitly rather than inventing
    # tenancy that would produce a FK violation or silently associate chunks with the wrong
    # project. For transcript/video the use case short-circuits before inserting chunks so
    # project_id is still needed for the source lookup.
    _NON_PARSEABLE_TYPES = frozenset({"transcript", "video"})
    if not project_ids:
        error_msg = (
            f"run_ingest_source: project_ids is empty for source_id={source_id} "
            f"org_id={org_id} source_type={source_type}. "
            "Cannot ingest without a valid project_id (design §4.3). "
            "Marking source failed — do NOT use org_id as project_id fallback."
        )
        logger.error(error_msg)
        # Mark source failed in a standalone transaction (no chunks txn to roll back yet).
        claims_for_fail = Claims(
            sub="worker",
            org_id=org_id,
            project_ids=(),
            roles={},
            jti="",
            exp=0,
        )
        async with sessionmaker() as session:
            async with session.begin():
                conn = await session.connection()
                await set_tenant_guc(conn, claims_for_fail)
                repo = SQLAChunkRepository(conn)
                await repo.update_source_status(source_id, "failed", error_message=error_msg)
        return {
            "status": "failed",
            "source_id": source_id,
            "org_id": org_id,
            "chunks_count": 0,
            "error": error_msg,
        }

    project_id = project_ids[0]

    # Determine the storage_key to use
    # When storage_key is not provided in the job payload (legacy), derive it.
    effective_storage_key = storage_key
    if not effective_storage_key:
        # READ-004 correction: derive via the SAME named function the upload
        # endpoint and the DELETE fallback use (matches the canonical key
        # pattern; design.md I-2), instead of re-deriving the shape locally.
        effective_storage_key = build_raw_storage_key(org_id, source_id, filename)

    # Reconstruct minimal Claims for the tenant GUC
    claims = Claims(
        sub="worker",
        org_id=org_id,
        project_ids=tuple(project_ids),
        roles={},
        jti="",
        exp=0,
    )

    # Track chunk count for the return value
    chunks_count = 0

    # web-source-upload-and-delete (D8): captures execute()'s fence sentinel.
    # None on normal completion; ABORTED_SOURCE_DELETED_STATUS if a fence tripped.
    execute_result: str | None = None

    # Set inside the pipeline transaction; read after it committed (client-extraction hook).
    completion_tracker: _StatusTrackingRepo | None = None

    # FINDING-2 FIX: wrap the data transaction so that StorageError and DB errors
    # also result in source status='failed' rather than leaving the source 'queued'.
    #
    # The pattern: run the pipeline inside one transaction (session.begin).
    # If ANY exception escapes the use case (StorageError, IntegrityError, etc.),
    # the data txn is rolled back by asyncpg, and we open a SEPARATE transaction
    # to mark the source 'failed'.  The second txn succeeds independently.
    # ParseError/UnsupportedFormatError are already caught INSIDE the use case
    # (it marks failed and returns normally) — they never reach here.
    pipeline_error: Exception | None = None

    async def _mark_failed(diagnostic: str) -> None:
        """Mark the source 'failed' in a NEW, independent transaction.

        The data transaction has already been rolled back by asyncpg when this
        runs, so the session that opened it cannot be reused — a fresh
        `sessionmaker()` call gives a clean connection. Shared by both `except`
        branches below so the two failure classes can differ ONLY in the
        diagnostic they write, never in the transaction handling.
        """
        try:
            async with sessionmaker() as fail_session:
                async with fail_session.begin():
                    fail_conn = await fail_session.connection()
                    await set_tenant_guc(fail_conn, claims)
                    fail_repo = SQLAChunkRepository(fail_conn)
                    await fail_repo.update_source_status(
                        source_id,
                        "failed",
                        error_message=diagnostic,
                    )
        except Exception as mark_exc:  # noqa: BLE001
            # Marking failed itself failed (e.g., DB is completely down).
            # Log but do not suppress — the caller re-raises the original
            # exception so the dead-letter wrapper in worker_settings.py sees
            # the real failure, not this secondary one.
            logger.error(
                "ingest_source: could not mark source failed after pipeline error: %r",
                mark_exc,
            )

    async def _mark_processing() -> None:
        """Move the source `queued` -> `processing` in its OWN committed txn.

        WHY ITS OWN TRANSACTION — this is the entire point. The pipeline below
        runs inside a single `session.begin()`, so a status written in there is
        invisible to every reader until that transaction commits, which is when
        the job is already over. Writing `processing` inside it would produce
        exactly the same useless badge, just from a different line of code.

        WHY IT EXISTS. Only the RE-INGESTION path ever wrote `processing` (via
        `bump_source_version`). A FIRST ingestion went `queued` -> `completed`
        with nothing in between, so the UI showed "En cola" for the entire run
        and a working job was indistinguishable from a lost one. That cost three
        separate round-trips to the cluster logs on 2026-08-16 to answer "is it
        stuck or is it working?" — a question the list should answer by itself.

        BEST-EFFORT ON PURPOSE. This is observability, not correctness: if the
        write fails the ingestion proceeds anyway. Losing the badge is a bad day;
        refusing to ingest because we could not paint it would be worse.

        THE DELETED-SOURCE CHECK IS NOT OPTIONAL. `update_source_status` carries
        no `deleted_at IS NULL` guard, so without the check below this would write
        `processing` onto a source that was soft-deleted between enqueue and
        pickup. design.md D8 (Fence A) requires that a deleted source's status
        column be left EXACTLY as seeded — `test_run_ingest_source_aborts_
        without_raising_when_source_already_deleted` enforces it, and it caught
        this. A first version of this function shipped that write with a comment
        calling the edge "deliberately accepted"; it was not mine to accept, and
        the invariant is older than the badge this function exists to paint.

        `is_source_deleted` is the same lock-free check Fence A performs, so this
        adds no new repository surface and no new failure mode.
        """
        try:
            async with sessionmaker() as proc_session:
                async with proc_session.begin():
                    proc_conn = await proc_session.connection()
                    await set_tenant_guc(proc_conn, claims)
                    proc_repo = SQLAChunkRepository(proc_conn)
                    if await proc_repo.is_source_deleted(source_id):
                        return
                    await proc_repo.update_source_status(source_id, "processing")
        except Exception as proc_exc:  # noqa: BLE001
            logger.warning(
                "ingest_source: could not mark source processing (continuing anyway): %r",
                proc_exc,
            )

    async def _write_status_unless_deleted(status: str, diagnostic: str | None) -> bool:
        """Write ``status`` in a NEW transaction unless the source was soft-deleted.

        Returns ``False`` ONLY when the source is deleted (nothing written); ``True``
        otherwise — including when the write itself failed, which is logged and not
        raised, exactly like ``_mark_failed``: the caller's decision (retry or re-raise)
        must not be replaced by a secondary DB error.

        Same deleted-source fence as ``_mark_processing`` (D8, Fence A): a source deleted
        while the job waited on the embeddings provider keeps its row exactly as the
        delete left it, and gets no retry.
        """
        try:
            async with sessionmaker() as status_session:
                async with status_session.begin():
                    status_conn = await status_session.connection()
                    await set_tenant_guc(status_conn, claims)
                    status_repo = SQLAChunkRepository(status_conn)
                    if await status_repo.is_source_deleted(source_id):
                        return False
                    await status_repo.update_source_status(
                        source_id, status, error_message=diagnostic
                    )
        except Exception as status_exc:  # noqa: BLE001
            logger.error(
                "ingest_source: could not write status=%s after embedding throttling: %r",
                status,
                status_exc,
            )
        return True

    def _aborted_source_deleted() -> dict[str, Any]:
        return {
            "status": ABORTED_SOURCE_DELETED_STATUS,
            "source_id": source_id,
            "org_id": org_id,
            "chunks_count": 0,
        }

    await _mark_processing()

    try:
        async with sessionmaker() as session:
            async with session.begin():
                # Get the underlying connection for set_tenant_guc
                conn = await session.connection()
                await set_tenant_guc(conn, claims)

                repo = SQLAChunkRepository(conn)
                completion_tracker = _StatusTrackingRepo(repo)
                parser_factory = ParserFactory()

                # B4.6: Use BgeTokenCounter from ctx (loaded at startup) or fall back to
                # the CharTokenCounter default.  Design §7 requires the tokenizer to be
                # loaded once in _worker_startup (ctx["token_counter"]).  Per-job loading
                # is NOT done here — if the key is absent the default is used.
                # B8: chunk_size REDUCIDO a 300 tokens (vs el default 512). Cohere Embed v3 en
                # Bedrock limita cada texto a 2048 CARACTERES; a 512 tokens los chunks (español/
                # técnico) daban 2000-3450 chars → ValidationException. A 300 tokens entran cómodos
                # en <2048 chars (y el adapter trunca a 2048 igual, como backstop).
                token_counter = ctx.get("token_counter")
                if token_counter is not None:
                    chunking_service = ChunkingService(chunk_size=300, token_counter=token_counter)
                else:
                    chunking_service = ChunkingService(chunk_size=300)

                # B4.7: Retrieve embedding + search adapters from ctx.
                # _worker_startup (production) sets these from settings.
                # Tests inject specific adapters (or leave them absent for B3 mode).
                # ctx.get(...) returns None when the key is absent → B3 behavior
                # (IngestDocumentUseCase with None ports is identical to B3).
                embedding_port = ctx.get("embedding_port")
                search_port = ctx.get("search_port")

                # B8 FIX: inyectar el bucket raw CONFIGURADO (STORAGE_BUCKET_RAW =
                # mobeats-kb-dev-raw en AWS). Sin esto el use case usa su default hardcodeado
                # "mobeats-kb-raw", que no existe en AWS dev y que la policy IRSA del SA no cubre
                # → get/put_object fallan con NoSuchBucket/AccessDenied y la source queda failed.
                # En tests get_settings() devuelve el default "mobeats-kb-raw", que matchea los
                # fixtures (sin cambio de comportamiento).
                raw_bucket = get_settings().storage_bucket_raw

                use_case = IngestDocumentUseCase(
                    storage=storage,
                    parser_factory=parser_factory,
                    chunking_service=chunking_service,
                    chunk_repo=completion_tracker,  # type: ignore[arg-type]
                    raw_bucket=raw_bucket,
                    embedding_port=embedding_port,
                    search_port=search_port,
                )

                execute_result = await use_case.execute(
                    org_id=org_id,
                    project_id=project_id,
                    source_id=source_id,
                    source_type=source_type,
                    storage_key=effective_storage_key,
                    content_type=content_type,
                    language=language,
                    filename=filename,
                    source_url=source_url,
                )
                # session.begin() commits normally here even when execute()
                # aborted via a fence (D8) — that abort wrote nothing (Fence A)
                # or nothing beyond what D9 already made a no-op (Fence B), so
                # committing is a no-op, never a partial write.
    except StorageError as exc:
        # RELI-001 correction: this branch MUST stay ABOVE the generic one.
        #
        # The `try` above opens BEFORE parsing — it wraps set_tenant_guc (:201),
        # the S3 download `get_object` (ingest_document.py:200) and the canonical
        # `put_object`, while `parse` runs at ingest_document.py:230. A single
        # PERSISTENCE_FAILURE_PREFIX over that whole block labelled a DOWNLOAD
        # failure as a persistence failure, and the copy paired with
        # `persistence_failed` in SourceList.tsx asserts "Leímos el archivo" and
        # instructs a re-upload with «Sobrescribir». For an AccessDenied that
        # claim is FALSE (nothing was read) and the instruction is FUTILE (the
        # re-upload hits the same bucket permission every time).
        #
        # `StorageError` (ports/storage_port.py) is a distinct exception type, so
        # splitting it out needs NO "how far did the pipeline get" marker: the
        # type itself is the evidence that the failure was in retrieval. Its copy
        # points at an operator/infra cause instead of a user retry.
        #
        # Every other detail is IDENTICAL to the generic branch below (log,
        # independent fail transaction, re-raise to the dead-letter wrapper) —
        # only the diagnostic prefix differs.
        pipeline_error = exc
        logger.error(
            "ingest_source FAILED (storage retrieval): org_id=%s source_id=%s "
            "storage_key=%s error=%r",
            org_id,
            source_id,
            effective_storage_key,
            exc,
        )
        await _mark_failed(f"{STORAGE_FAILURE_PREFIX}{exc}")
        raise  # re-raise the original exception to the dead-letter wrapper
    except asyncio.CancelledError:
        # MUST stay above the generic branch, and MUST be its own branch:
        # `CancelledError` inherits from BaseException, so `except Exception`
        # below cannot see it no matter where it sits.
        #
        # This is arq's `job_timeout` firing. Before this branch existed the job
        # unwound with NO status write at all: on 2026-08-16 a job cancelled
        # after 8 h 29 m left its Source at `queued` forever while arq recorded
        # `j_failed=1` and dropped it. Nothing would ever revisit that row.
        #
        # BEST-EFFORT BY CONSTRUCTION. We are already inside a cancellation that
        # `wait_for` is waiting on, so this write gets the unwind window and no
        # more. `suppress` covers the case where the DB call is itself cancelled
        # or fails: a failed cleanup must never replace the CancelledError with a
        # different exception, because arq's retry accounting keys off it.
        #
        # WHAT THIS DOES **NOT** COVER: an OOMKill. SIGKILL runs no handler at
        # all, so the 512Mi incident earlier the same day would still leave a
        # `queued` row. Only an out-of-band reconciler — marking `failed` any
        # source whose job no longer exists in the queue — closes that one. A
        # dying process cannot be relied on to record its own death.
        logger.error(
            "ingest_source CANCELLED by job_timeout: org_id=%s source_id=%s — "
            "the document exceeded the per-job budget",
            org_id,
            source_id,
        )
        with contextlib.suppress(Exception, asyncio.CancelledError):
            await _mark_failed(
                f"{TIMEOUT_FAILURE_PREFIX}job cancelled after exceeding the ingestion time budget"
            )
        raise  # re-raise so arq's cancellation semantics are preserved
    except EmbeddingThrottledError as exc:
        # MUST stay ABOVE the generic branch: `EmbeddingThrottledError` is an
        # `EmbeddingAdapterError`, i.e. an `Exception`, and the generic branch would
        # label it `persistence_failed` — whose copy sends the user to «Sobrescribir»,
        # impossible for a Drive source. That is what happened to 8 sources on
        # 2026-11-12.
        #
        # Saturation is transient and the pipeline is safe to re-run: it runs in ONE
        # transaction (already rolled back here) and embedding precedes every chunk
        # write, so a throttled attempt left no chunks behind.
        pipeline_error = exc
        if job_try < max_tries:
            defer_s = _embedding_throttled_retry_defer_s(job_try)
            # `queued` without a diagnostic: the source is waiting for its retry, not
            # failed. Writing it also renews `updated_at`, so the orphan reconciler does
            # not mark a source `orphaned` while it waits.
            if not await _write_status_unless_deleted("queued", None):
                logger.info(
                    "ingest_source ABORTED (source soft-deleted while throttled): "
                    "org_id=%s source_id=%s",
                    org_id,
                    source_id,
                )
                return _aborted_source_deleted()
            logger.warning(
                "ingest_source THROTTLED, retry requested: org_id=%s source_id=%s "
                "try=%d/%d defer=%ds error=%r",
                org_id,
                source_id,
                job_try,
                max_tries,
                defer_s,
                exc,
            )
            raise IngestRetryRequested(defer_s) from exc
        logger.error(
            "ingest_source FAILED (embedding throttled on the final try): org_id=%s "
            "source_id=%s try=%d/%d error=%r",
            org_id,
            source_id,
            job_try,
            max_tries,
            exc,
        )
        if not await _write_status_unless_deleted("failed", f"{EMBEDDING_THROTTLED_PREFIX}{exc}"):
            return _aborted_source_deleted()
        raise  # re-raise the original exception to the dead-letter wrapper
    except Exception as exc:  # noqa: BLE001
        # The generic branch. `persistence_failed` is the RIGHT name for its
        # DOMINANT class — a failure after a successful parse: `persist_chunks`
        # or a NON-saturation embedding error (dimension, response shape,
        # connection). Embedding SATURATION never lands here: it has its own
        # `except EmbeddingThrottledError` branch above, which retries the job
        # and, on the final try, writes `embedding_throttled`. (The best-effort
        # OpenSearch index call cannot reach here: it is swallowed inside the use
        # case.)
        #
        # BUT THE CLAIM "only after a successful parse" WOULD BE FALSE, so it is
        # not made (FIXVAL-001, scoped fix-delta validator). A residual PRE-parse
        # class still lands here: `session.connection()` / `set_tenant_guc` above,
        # Fence A's `is_source_deleted`, and the `pending_transcription` status
        # write all run before `parse` and raise `DBAPIError` / `OperationalError`
        # / `InFailedSQLTransaction` — none of which is a `StorageError`, so none
        # is caught by the branch above. For those, the copy mapped to
        # `persistence_failed` ("Leímos el archivo … elegí «Sobrescribir»") is
        # inaccurate in the same way RELI-001 described for storage errors.
        #
        # RELI-001 named and closed the `StorageError` path, which was the one
        # reachable from ordinary infra drift (an IRSA/bucket-permission
        # regression). This DB-error residue is a narrower class — it needs the
        # database to fail mid-transaction after the job started — and closing it
        # needs a different mechanism than an exception-type split, since the same
        # `DBAPIError` can be raised before OR after the parse. Recorded here
        # rather than papered over, so the next reader does not trust a
        # guarantee the code does not give.
        pipeline_error = exc
        logger.error(
            "ingest_source FAILED: org_id=%s source_id=%s error=%r",
            org_id,
            source_id,
            exc,
        )
        await _mark_failed(f"{PERSISTENCE_FAILURE_PREFIX}{exc}")
        raise  # re-raise the original exception to the dead-letter wrapper

    if pipeline_error is None:
        if execute_result == ABORTED_SOURCE_DELETED_STATUS:
            # D8/SEV-003: NOT a failure — write no status, no retry. The
            # delete's own transaction (already committed, or about to
            # commit once it acquires the lock this fence just released) is
            # the source of truth for the source's final (deleted) state.
            logger.info(
                "ingest_source ABORTED (source soft-deleted mid-flight): "
                "org_id=%s source_id=%s source_type=%s",
                org_id,
                source_id,
                source_type,
            )
            return {
                "status": ABORTED_SOURCE_DELETED_STATUS,
                "source_id": source_id,
                "org_id": org_id,
                "chunks_count": 0,
            }
        logger.info(
            "ingest_source OK: org_id=%s source_id=%s source_type=%s",
            org_id,
            source_id,
            source_type,
        )
        # D6: AFTER the commit and the success log, and only for a source that ended
        # `completed` (a parse failure / empty text / pending transcription also reach here).
        if completion_tracker is not None and completion_tracker.last_status == "completed":
            await _enqueue_client_extraction(ctx, org_id=org_id, source_id=source_id)

    return {
        "status": "ok",
        "source_id": source_id,
        "org_id": org_id,
        "chunks_count": chunks_count,
    }
