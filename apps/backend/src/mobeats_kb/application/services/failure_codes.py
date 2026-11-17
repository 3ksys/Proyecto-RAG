"""Closed-set classification of a source's failure diagnostic, and the retry allowlist.

Spec: ``ingestion-pipeline`` §reintento-de-fuente-fallida-con-lista-cerrada-de-codigos.

The classifier used to live in ``api/routers/sources.py`` as ``_failure_code``. It moved
here (reintentar-fuentes-fallidas) because it now has three consumers in three layers:
the list endpoint (to serve ``failure_code``), the retry use case (to decide whether a
source may be retried) and the operator command
``infrastructure/ops/reenqueue_failed_sources.py``, which must not import from ``api/``.
One classifier and one allowlist, so the endpoint and the command can never disagree on
which sources are retryable.
"""

from __future__ import annotations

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

#: Every code ``failure_code`` can return for a ``failed`` source — the closed set of
#: ``sources-management`` §failed-source-shows-reason-and-correlation-id.
FAILURE_CODES: frozenset[str] = frozenset(
    {
        "parse_failed",
        "persistence_failed",
        "storage_failed",
        "timeout_failed",
        "orphaned",
        "embedding_throttled",
        "drive_fetch_failed",
        "drive_too_large",
        "no_text_extracted",
        "enqueue_failed",
        "invalid_job_payload",
        "unknown",
    }
)

#: The codes a retry may re-enqueue. Owned by the backend; the frontend mirrors it
#: (``RETRYABLE_FAILURE_CODES`` in ``SourceList.tsx``) only to decide whether to OFFER
#: the button — the server decides.
#:
#: Every other code is NOT retryable, and a code added to ``FAILURE_CODES`` enters as
#: non-retryable until a change adds it here:
#:
#: * ``parse_failed`` and ``no_text_extracted`` are deterministic: the same bytes fail
#:   the same way.
#: * ``drive_fetch_failed`` and ``drive_too_large`` are written by the Drive sync engine.
#:   Such a source may have NO raw object (``storage_key`` is null, so the worker derives
#:   a legacy key and ends in a misleading ``storage_failed``) or keep the key of an
#:   OLDER version of the file (the worker would re-index stale bytes and mark the source
#:   ``completed``). Their path back is the sync, not a retry.
#: * ``invalid_job_payload`` and ``unknown`` say nothing about whether a retry can work.
RETRYABLE_FAILURE_CODES: frozenset[str] = frozenset(
    {
        "embedding_throttled",
        "orphaned",
        "persistence_failed",
        "enqueue_failed",
        "storage_failed",
        "timeout_failed",
    }
)


def is_retryable(code: str | None) -> bool:
    """Whether a failure code belongs to the retry allowlist. ``None`` never does."""
    return code is not None and code in RETRYABLE_FAILURE_CODES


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


def failure_code(status: str, raw: str | None) -> str | None:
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
