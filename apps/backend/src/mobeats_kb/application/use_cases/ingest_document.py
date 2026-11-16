"""Use case: Ingest a document from a Source into the knowledge base.

Orchestrates: storage retrieval -> raw save -> parse -> chunk -> persist.
Depends ONLY on ports and domain — never on infrastructure directly.

Design §7.1 / Fase 10 (B3.7).
Re-ingestion logic added in Fase 11 / B3.10 (ADR-021/G2, design §8.1).

RECONCILIATION (config.text vs storage_key):
  The original spec ingestion-pipeline described config={type:manual, text:"..."} where
  the text was inline. Fase 4 reconciled ManualConfig to {filename, content_type} (no
  inline text). The raw bytes travel via MinIO: the endpoint uploads the file to MinIO
  (or the test pre-populates it), and the worker downloads it via storage_key (design §4.3).
  This use case implements the storage_key flow — the raw is obtained from StoragePort
  using storage_key, NOT from config.text.

RE-INGESTION FLOW (design §8.1, atomic single txn):
  Detected when source already has active chunks (has_active_chunks=True).
  1. soft_delete_active_chunks(source_id)  — UPDATE deleted_at=now() (NEVER DELETE)
  2. bump_source_version(source_id)        — version=N+1, status='processing'
  3. get_source_version(source_id)         — read N+1
  4. persist_chunks(chunks, version=N+1)   — INSERT new tanda
  5. update_source_status('completed')
"""

from __future__ import annotations

import dataclasses
import logging
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from mobeats_kb.application.services.chunking import ChunkingService
from mobeats_kb.application.services.text_sanitization import sanitize_text
from mobeats_kb.application.services.upload_policy import build_raw_storage_key
from mobeats_kb.domain.entities.chunk import Chunk
from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import ChunkId, CollectionId, OrgId, SourceId
from mobeats_kb.ports.chunk_repository_port import ChunkRepositoryPort
from mobeats_kb.ports.search_port import COLLECTION_FILTER_FIELD, DEFAULT_INDEX
from mobeats_kb.ports.storage_port import StoragePort

if TYPE_CHECKING:
    from mobeats_kb.ports.embedding_port import EmbeddingPort
    from mobeats_kb.ports.search_port import SearchPort

# TRANSCRIPT/VIDEO source types — these are enqueued but NOT parsed in B3 (G7 decision).
# The worker sets status='pending_transcription' and returns without invoking any parser.
_PENDING_TRANSCRIPTION_TYPES: frozenset[str] = frozenset({"transcript", "video"})

# Raw bucket name — matches the MinIO / S3 bucket created in the migration fixtures.
_RAW_BUCKET = "mobeats-kb-raw"

# Shared OpenSearch index name (design §3 / D8). web-source-upload-and-delete
# (READ-003 + RELIABILITY-002 correction): this used to be an independently
# redeclared private literal here; it is now the SAME object imported from
# ports/search_port.DEFAULT_INDEX that infrastructure/adapters/search/
# opensearch_adapter.py (and the DELETE route) also import — a single
# authority, so the two can never silently diverge again.

# web-source-upload-and-delete (D8/SEV-003): sentinel returned by execute()
# when either delete-fence trips. The worker (infrastructure/workers/ingest.py)
# maps this to {"status": "aborted_source_deleted"} WITHOUT raising — arq must
# NOT retry an abort that is not a failure.
ABORTED_SOURCE_DELETED_STATUS = "aborted_source_deleted"

# sources-debt-paydown (D7, task 3.6): prefix written onto `config->>'error'`
# when a parser raises (ParseError/UnsupportedFormatError). This is what lets
# `api/routers/sources.py::_failure_code` classify a corrupt/unreadable file as
# `parse_failed` from the CLOSED sentinel set — without it, the single
# highest-value failure class is unclassifiable, because the raw `str(exc)`
# stored below is otherwise an arbitrary, unbounded string. `_failure_code` is
# imported directly from here (api -> application, the allowed import-linter
# direction) so the sentinel can never silently drift between the two sides.
PARSE_FAILURE_PREFIX = "parse_failed: "

# ingest-nul-sanitization-and-worker-logging (design D5/D6): prefix written
# onto `config->>'error'` when the pipeline fails AFTER a successful parse —
# persist_chunks, a non-saturation embedding error (saturation has its own
# EMBEDDING_THROTTLED_PREFIX below), or the best-effort OpenSearch index call, i.e.
# anything caught by infrastructure/workers/ingest.py's outer `except
# Exception` (`:260-288`). Written from ingest.py, NOT from this use case:
# the worker owns the transaction (`session.begin()`, ingest.py:196-197), so
# an inner `except` here that returned would COMMIT instead of rolling back
# (see the Fence B comment above), and after a failed INSERT asyncpg leaves
# the transaction aborted, so an inner status write would raise
# InFailedSQLTransaction. ingest.py:270-288 already opens an independent,
# clean transaction to mark the source failed — that is the only correct
# production site for this prefix. The constant lives here so `_failure_code`
# (api -> application, the allowed import-linter direction) and ingest.py
# import the SAME literal and can never silently drift apart, mirroring
# PARSE_FAILURE_PREFIX above.
PERSISTENCE_FAILURE_PREFIX = "persistence_failed: "

# ingest-nul-sanitization-and-worker-logging, RELI-001 correction: prefix
# written onto `config->>'error'` when the pipeline fails while RETRIEVING the
# raw object — i.e. any `StorageError` (see ports/storage_port.py: AccessDenied,
# NoSuchKey, NoSuchBucket, endpoint unreachable) escaping the use case.
#
# WHY THIS EXISTS AS A SEPARATE CODE: the `try` in
# infrastructure/workers/ingest.py opens BEFORE parsing — it wraps
# `set_tenant_guc`, the S3 `get_object` (`ingest_document.py:200`) and the
# canonical `put_object`, while `parse` runs at `:230`. So the single
# PERSISTENCE_FAILURE_PREFIX applied to that whole block labelled a download
# failure as a persistence failure, and the copy paired with
# `persistence_failed` asserts "Leímos el archivo" and instructs a re-upload.
# For an `AccessDenied` that claim is FALSE (nothing was read) and the
# instruction is FUTILE (the re-upload fails on the same bucket permission).
#
# `StorageError` is a distinct exception type, so ingest.py classifies it in a
# dedicated `except StorageError` branch ABOVE the generic one — no
# "how far did the pipeline get" marker is needed. `persistence_failed` keeps
# its original, narrower meaning: the pipeline broke AFTER a successful parse.
STORAGE_FAILURE_PREFIX = "storage_failed: "

# arq cancels the job task when `job_timeout` elapses. The cancellation arrives as
# `asyncio.CancelledError`, which inherits from BaseException — so `ingest.py`'s
# `except Exception` never saw it and NO status was ever written. On 2026-08-16 a
# job cancelled after 8 h 29 m left its Source at `queued` forever: arq recorded
# `j_failed=1` and moved on, while the row kept claiming it was waiting in line.
#
# A distinct prefix rather than reusing `persistence_failed`: nothing was
# persisted and nothing was necessarily read, so that copy's "Leímos el archivo"
# would be false in the same way RELI-001 described for storage errors. And the
# recovery advice differs — a timeout is about the document being too big for the
# budget, not about a transient write failure worth retrying unchanged.
TIMEOUT_FAILURE_PREFIX = "timeout_failed: "

# Escrito por el reconciliador (infrastructure/workers/reconcile_orphaned_sources.py),
# NO por el pipeline: es el unico centinela que nace fuera del job que fallo. Marca la
# clase que ningun `except` puede cubrir — un OOMKill (SIGKILL no ejecuta handlers) o
# arq agotando max_tries y soltando el job.
#
# Codigo propio y no `timeout_failed`: un timeout dice "el archivo es muy grande,
# partilo", y para un huerfano eso puede ser falso — la causa tipica es un evento de
# infraestructura, asi que reintentar EL MISMO archivo si puede funcionar. Prometer lo
# contrario mandaria al usuario a partir un archivo que no tenia nada de malo.
ORPHANED_FAILURE_PREFIX = "orphaned: "

# resiliencia-throttling-embeddings: written by infrastructure/workers/ingest.py on the
# FINAL try of a job whose embeddings provider stayed saturated (EmbeddingThrottledError)
# after both the adapter's backoff and the job-level deferred retries. Earlier tries do
# not write it: they leave the source `queued` and re-enqueue the job.
#
# Its own code rather than `persistence_failed`: nothing was persisted, and that copy's
# «Sobrescribir» advice is impossible for a Drive source. Saturation is transient, so the
# path back is to reprocess the same file once the provider has headroom.
EMBEDDING_THROTTLED_PREFIX = "embedding_throttled: "

_logger = logging.getLogger(__name__)


class IngestDocumentUseCase:
    """Ingest a document and store its text chunks in the knowledge base.

    Flow (design §7.1; delete-fences added by web-source-upload-and-delete D8):
    0. Fence A — lock-free is_source_deleted() check. Abort (return
       ABORTED_SOURCE_DELETED_STATUS, no status write, no exception) if the
       source was already soft-deleted.
    1. If source_type in {transcript, video}: set status=pending_transcription, return.
    2. Download raw bytes from StoragePort by storage_key.
    3. StoragePort.put_object(bucket=mobeats-kb-raw, key={org_id}/{source_id}/{filename})
       — saves a canonical copy in the raw bucket BEFORE parsing, UNLESS that
       key already equals storage_key (D9 guard — true for every source today).
    4. ParserFactory.get_parser(content_type).parse(raw) -> text.
       Empty text "" -> Source failed ("No text extracted from document"), no chunks.
    5. ChunkingService.chunk(text, language) -> list[str].
    5b. Fence B — is_source_deleted(lock=True) (SELECT ... FOR UPDATE) before
        the FIRST WRITE OF ANY KIND, which means ABOVE the re-ingestion branch,
        not merely before persist_chunks: otherwise a re-ingestion racing an
        in-flight delete still commits soft_delete_active_chunks +
        bump_source_version. Same abort contract as Fence A. See the inline
        comment at the fence for the full reasoning.
    6. Materialise Chunk entities (embedding=None) and persist via ChunkRepositoryPort.
    7. Source status="completed".

    On ANY parser error (ParseError) or empty-text: status="failed", no crash.
    Callers (the worker) must NOT catch exceptions from this use case that are not
    ParseError / empty-text — those propagate so the dead-letter wrapper can fire.
    A fence abort is NOT an exception — see ``execute()``'s return contract.

    This class depends ONLY on ports and the domain — sqlalchemy/boto/pypdf are
    forbidden here (enforced by import-linter).
    """

    def __init__(
        self,
        storage: StoragePort,
        parser_factory: object,  # ParserFactory — typed as object to avoid infra import
        chunking_service: ChunkingService,
        chunk_repo: ChunkRepositoryPort,
        raw_bucket: str = _RAW_BUCKET,
        embedding_port: EmbeddingPort | None = None,
        search_port: SearchPort | None = None,
    ) -> None:
        self._storage = storage
        self._parser_factory = parser_factory
        self._chunking = chunking_service
        self._chunk_repo = chunk_repo
        self._raw_bucket = raw_bucket
        # B4.7: optional ports — None preserves the B3 pipeline unchanged (regression gate).
        # When embedding_port is provided: embed_batch runs BEFORE persist_chunks (D4/D7).
        # When search_port is provided: index() runs AFTER persist_chunks (D8).
        self._embedding_port = embedding_port
        self._search_port = search_port

    async def execute(
        self,
        *,
        org_id: str,
        project_id: str,
        source_id: str,
        source_type: str,
        storage_key: str,
        content_type: str,
        language: str = "en",
        filename: str = "document",
        source_url: str = "",
    ) -> str | None:
        """Execute the document ingestion pipeline.

        Args:
            org_id: Organisation UUID string.
            project_id: Project UUID string.
            source_id: Source UUID string.
            source_type: SourceType value (e.g. 'manual', 'transcript').
            storage_key: Key in the raw bucket to fetch raw bytes from.
            content_type: MIME type of the document (used to select parser).
            language: Language code passed to ChunkingService (default 'en').
            filename: Filename used to build the canonical raw key.
            source_url: Optional URL reference stored with each chunk.

        Returns:
            ``None`` on normal completion (pending_transcription / parse
            failure / empty text / completed). ``ABORTED_SOURCE_DELETED_STATUS``
            if either delete-fence (D8) tripped — the caller (the worker) MUST
            write no status and MUST NOT treat this as a failure.
        """
        # Fence A (D8/SEV-003): lock-free pre-check BEFORE any raw object is
        # touched — the very first thing execute() does, ahead of even the
        # transcript/video short-circuit, so a delete that already committed
        # aborts with NO status write of any kind (spec ingestion-pipeline
        # scenario "un delete commiteado antes de la descarga aborta el
        # pipeline sin efectos").
        if await self._chunk_repo.is_source_deleted(source_id):
            return ABORTED_SOURCE_DELETED_STATUS

        # Step 1 — transcript/video: mark pending_transcription, do NOT parse.
        if source_type in _PENDING_TRANSCRIPTION_TYPES:
            await self._chunk_repo.update_source_status(source_id, "pending_transcription")
            return None

        # Step 2 — download raw from storage
        # Import-linter: calling ONLY the port interface, never boto directly.
        raw: bytes = await self._storage.get_object(bucket=self._raw_bucket, key=storage_key)

        # Step 3 — save canonical raw copy under {org_id}/{source_id}/{filename}.
        # D9 guard (SEV-002 defense in depth): skip the write entirely when the
        # canonical key already equals storage_key — true for every source
        # today (api/routers/sources.py's upload endpoint writes storage_key
        # as this SAME sanitized key; the 4 legacy JSON types derive the same
        # key downstream). A divergent canonical_key would otherwise silently
        # create a SECOND raw object that a later DELETE never purges (I-2).
        # This also means NO worker write of any kind happens before Fence B
        # below — the fence is complete, not partial.
        # READ-004 correction: derive via the SAME named function the upload
        # endpoint and the DELETE fallback use, instead of re-deriving the
        # `{org}/{sid}/{filename}` shape as a local f-string — the key-identity
        # invariant (I-2) is now enforced in code, not only in prose.
        canonical_key = build_raw_storage_key(org_id, source_id, filename)
        if canonical_key != storage_key:
            await self._storage.put_object(
                bucket=self._raw_bucket,
                key=canonical_key,
                data=raw,
                content_type=content_type,
            )

        # Step 4 — parse
        # _parser_factory is typed as object here to satisfy import-linter;
        # the real runtime type is ParserFactory (from infrastructure/parsers/).
        # We call get_parser() via getattr to avoid importing infrastructure here.
        try:
            parser = self._parser_factory.get_parser(content_type)  # type: ignore[attr-defined]
            text: str = parser.parse(raw)
        except Exception as exc:
            # ParseError or UnsupportedFormatError — mark failed, no crash.
            # sources-debt-paydown (D7, task 3.6): prefix with PARSE_FAILURE_PREFIX
            # so the raw diagnostic classifies as `parse_failed` (the closed-set
            # code), not `unknown` — the highest-value failure class otherwise
            # unclassifiable from an arbitrary str(exc).
            # RESIL-003 (review correction): this early return never raises, so
            # it never reaches infrastructure/workers/ingest.py's outer
            # `except Exception` handler — the ONLY other worker log site that
            # carries source_id. Without this line, the correlation id
            # SourceList.tsx advertises ("an operator can use it to find the
            # raw diagnostic") had NO matching log line for this failure class
            # — one of the two most common real-world upload failures.
            _logger.warning("ingest_document: parse_failed for source_id=%s: %s", source_id, exc)
            await self._chunk_repo.update_source_status(
                source_id, "failed", error_message=f"{PARSE_FAILURE_PREFIX}{exc}"
            )
            return None

        # Step 3b — sanitize (design.md D1, I-NUL-1): the ONLY invocation of
        # sanitize_text() in the whole pipeline. MUST sit here — after parse(),
        # before the empty-text guard below and before ChunkingService.chunk()
        # — so that BOTH persist_chunks (Postgres) and _search_port.index
        # (OpenSearch) receive the same NUL-free str for a given chunk. See
        # sanitize_text()'s docstring for why adapter-level sanitization would
        # violate that invariant silently (the OpenSearch write is best-effort
        # and would never surface the divergence).
        text = sanitize_text(text)

        if not text or not text.strip():
            # RESIL-003 (review correction): same observability gap as
            # parse_failed above — this early return is a plain `if`, not an
            # exception, so it ALSO never raises and never reaches
            # ingest.py's outer failure log.
            _logger.warning("ingest_document: no_text_extracted for source_id=%s", source_id)
            await self._chunk_repo.update_source_status(
                source_id,
                "failed",
                error_message="No text extracted from document",
            )
            return None

        # Step 5 — chunk
        chunk_texts: list[str] = self._chunking.chunk(text, language)

        # Step 6 — materialise Chunk entities (embedding=None in B3)
        now = datetime.now(tz=UTC)
        org_id_vo = OrgId(value=org_id)
        project_id_vo = CollectionId(value=project_id)
        source_id_vo = SourceId(value=source_id)
        source_type_vo = SourceType(source_type)

        chunks: list[Chunk] = [
            Chunk(
                id=ChunkId(value=str(uuid.uuid4())),
                org_id=org_id_vo,
                project_id=project_id_vo,
                source_id=source_id_vo,
                text=chunk_text,
                embedding=None,
                source_type=source_type_vo,
                source_url=source_url,
                chunk_index=idx,
                language=language,
                created_at=now,
            )
            for idx, chunk_text in enumerate(chunk_texts)
        ]

        # Step 6b — B4.7 (D7): generate embeddings BEFORE persist_chunks.
        # embed_batch runs inside the worker txn (aggressive timeout via the adapter).
        # If it fails (timeout/dim error/connection), the exception propagates →
        # rollback + Source 'failed' in independent txn (handled by the worker / dead-letter).
        # This covers BOTH initial ingestion AND re-ingestion (R2) — the IF block below
        # operates on the same chunks[] regardless of re-ingestion detection.
        if self._embedding_port is not None:
            embeddings = await self._embedding_port.embed_batch([c.text for c in chunks])
            # strict=True: el contrato de embed_batch garantiza un embedding por texto
            # en el mismo orden (ports/embedding_port). Si un adapter rompe ese 1:1,
            # fallamos explícito (fail-explicit) en vez de truncar en silencio.
            chunks = [
                dataclasses.replace(c, embedding=emb)
                for c, emb in zip(chunks, embeddings, strict=True)
            ]

        # Fence B (D8/SEV-003): row-lock re-check before the FIRST WRITE OF ANY
        # KIND in this transaction — not merely before persist_chunks.
        #
        # WHY IT SITS ABOVE THE RE-INGESTION BRANCH — do not move it back down:
        # design.md placed it "immediately before persist_chunks", but the
        # re-ingestion branch below writes TWICE (soft_delete_active_chunks +
        # bump_source_version). With the fence after those writes, a RE-INGESTION
        # racing a committed DELETE would abort and then COMMIT them anyway,
        # because aborting returns early WITHOUT raising and the caller's
        # session.begin() then commits normally. Taking the lock here cannot
        # weaken anything: a Postgres FOR UPDATE row lock is held until the
        # transaction ends, so moving it earlier only EXTENDS the protected
        # window — at the cost of three extra queries under lock, negligible
        # against the embedding + OpenSearch tail that already runs inside it.
        #
        # READ-001 correction: the invariant is that NO worker write happens
        # UNLESS this check just returned False (source NOT deleted) — NOT that
        # no write happens AFTER this line. persist_chunks, the OpenSearch index
        # loop, and the final status update all run BELOW this check, but every
        # one of them is GATED by it: none of them can execute for a source this
        # fence would have aborted. Combined with the D9 guard above (no S3
        # write before this point either), that gating is what makes the fence
        # COMPLETE rather than partial — for re-ingestion as well as for
        # initial ingestion.
        #
        # CF-2 bounds a concurrent DELETE's wait via lock_timeout on the DELETE
        # side, not here. Abort: return early, write NO status, raise nothing (so
        # arq does not retry) — spec ingestion-pipeline scenario "un delete
        # commiteado entre la descarga y el lock de persistencia aborta sin
        # escrituras".
        if await self._chunk_repo.is_source_deleted(source_id, lock=True):
            return ABORTED_SOURCE_DELETED_STATUS

        # Step 6c — re-ingestion detection (design §8.1 / Fase 11 ADR-021):
        #   If the source already has active chunks, this is a RE-INGESTION.
        #   Soft-delete old chunks + bump version BEFORE inserting the new tanda.
        #   All inside the SAME transaction (caller owns it via session.begin()).
        #   NEVER DELETE — only soft-delete (UPDATE deleted_at = now()).
        is_reingestion = await self._chunk_repo.has_active_chunks(source_id)
        if is_reingestion:
            await self._chunk_repo.soft_delete_active_chunks(source_id)
            await self._chunk_repo.bump_source_version(source_id)

        # Get the version to assign to the new chunks.
        # For initial ingestion the default version=1 is used (column DEFAULT).
        # For re-ingestion we read the bumped version from the sources table.
        chunk_version = await self._chunk_repo.get_source_version(source_id)

        await self._chunk_repo.persist_chunks(chunks, version=chunk_version)

        # Step 6d — B4.7 (D8): index each chunk in OpenSearch AFTER persist_chunks.
        # doc_id = chunk.id (idempotent — reproceso no duplica, D8).
        # Metadata multi-tenant: org_id, collection_id, source_id, chunk_index, language.
        # Fails → propagates → rollback PG + Source 'failed' (same dead-letter as embed).
        if self._search_port is not None:
            # Keep OpenSearch consistent with PG (the source of truth): remove ANY prior
            # docs for this source BEFORE indexing the new tanda. chunk ids are fresh
            # UUIDs per (re-)ingestion, so per-doc_id idempotency is NOT enough — without
            # this, re-ingestion (and a partial/failed prior run) leaves orphaned docs of
            # old versions accumulating in the index (BM25 noise for B5). Idempotent:
            # initial ingestion clears 0 docs; re-ingestion clears the previous version's.
            # B8: OpenSearch (BM25/lexical) es BEST-EFFORT. pgvector (semantic) ya es la fuente de
            # verdad del retrieval y los chunks YA se persistieron arriba (mismo txn). Si OpenSearch
            # falla (p.ej. el bug de firma SigV4 async de opensearch-py), NO tiramos la ingesta:
            # logueamos y seguimos → la source queda 'completed' y la query degrada a semantic-only.
            # (Antes esto propagaba → rollback PG + source 'failed'.)
            try:
                await self._search_port.delete_by_term(DEFAULT_INDEX, "source_id", source_id)
                # `index_bulk`, NO un `for` con `index()` por chunk. Ese bucle emitía
                # un PUT HTTP por chunk: para un JSON de 5,6 MiB fueron 8.485 viajes
                # secuenciales, la latencia se degradó de 0,011s a 0,624s y terminó en
                # un ConnectionTimeout de 10,1s a mitad del indexado (dev, 2026-08-16).
                # Como esta escritura es best-effort, la fuente igual quedó `completed`
                # con el índice a medio escribir — un documento cuyos hits de BM25
                # faltan PARCIALMENTE, que se detecta mucho peor que si faltaran todos.
                await self._search_port.index_bulk(
                    DEFAULT_INDEX,
                    [
                        (
                            str(chunk.id.value),
                            {
                                "text": chunk.text,
                                "org_id": str(chunk.org_id.value),
                                COLLECTION_FILTER_FIELD: str(chunk.project_id.value),
                                "source_id": str(chunk.source_id.value),
                                # B5 F3: index source_url so BM25-only (lexical) hits can
                                # be cited at retrieval time. pgvector chunks carry
                                # source_url in the row; OpenSearch did NOT — a
                                # lexical-only chunk had no URL to cite. Additive field;
                                # chunk.source_url is a plain str.
                                "source_url": chunk.source_url,
                                "chunk_index": chunk.chunk_index,
                                "language": chunk.language,
                            },
                        )
                        for chunk in chunks
                    ],
                )
            except (AttributeError, TypeError):
                # NO se degrada ante un error de PROGRAMACIÓN. `AttributeError` y
                # `TypeError` acá no son "OpenSearch está caído": son un método que
                # no existe o una firma que no coincide. La degradación best-effort
                # de abajo los tragaba, y el resultado era que renombrar un método
                # del puerto apagaba el indexado ENTERO, para todos los documentos,
                # sin que fallara nada ni apareciera un error — sólo un WARNING
                # indistinguible de una caída real de infraestructura.
                #
                # Se descubrió el 2026-08-16 al pasar a `index_bulk`: un fake sin
                # el método nuevo produjo exactamente ese silencio. En producción
                # habría sido cero documentos indexados y una fuente `completed`.
                #
                # Se relanza para que un bug rompa fuerte y temprano. La
                # degradación de abajo queda para lo que fue pensada: fallos de
                # infraestructura, que son los que NO se arreglan reintentando.
                raise
            except Exception as exc:  # noqa: BLE001 — degradación intencional best-effort (B8)
                _logger.warning(
                    "OpenSearch indexing failed for source_id=%s — degrading to pgvector-only "
                    "(chunks persisted, BM25/lexical unavailable until OpenSearch is fixed): %s",
                    source_id,
                    exc,
                )

        # Step 7 — mark source completed
        await self._chunk_repo.update_source_status(source_id, "completed")
        return None
