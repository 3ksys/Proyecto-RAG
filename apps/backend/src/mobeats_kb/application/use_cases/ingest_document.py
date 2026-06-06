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

import uuid
from datetime import datetime, timezone

from mobeats_kb.application.services.chunking import ChunkingService
from mobeats_kb.domain.entities.chunk import Chunk
from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import ChunkId, OrgId, ProjectId, SourceId
from mobeats_kb.ports.chunk_repository_port import ChunkRepositoryPort
from mobeats_kb.ports.storage_port import StoragePort

# TRANSCRIPT/VIDEO source types — these are enqueued but NOT parsed in B3 (G7 decision).
# The worker sets status='pending_transcription' and returns without invoking any parser.
_PENDING_TRANSCRIPTION_TYPES: frozenset[str] = frozenset({"transcript", "video"})

# Raw bucket name — matches the MinIO / S3 bucket created in the migration fixtures.
_RAW_BUCKET = "mobeats-kb-raw"


class IngestDocumentUseCase:
    """Ingest a document and store its text chunks in the knowledge base.

    Flow (design §7.1):
    1. If source_type in {transcript, video}: set status=pending_transcription, return.
    2. Download raw bytes from StoragePort by storage_key.
    3. StoragePort.put_object(bucket=mobeats-kb-raw, key={org_id}/{source_id}/{filename})
       — saves a canonical copy in the raw bucket BEFORE parsing.
    4. ParserFactory.get_parser(content_type).parse(raw) -> text.
       Empty text "" -> Source failed ("No text extracted from document"), no chunks.
    5. ChunkingService.chunk(text, language) -> list[str].
    6. Materialise Chunk entities (embedding=None) and persist via ChunkRepositoryPort.
    7. Source status="completed".

    On ANY parser error (ParseError) or empty-text: status="failed", no crash.
    Callers (the worker) must NOT catch exceptions from this use case that are not
    ParseError / empty-text — those propagate so the dead-letter wrapper can fire.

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
    ) -> None:
        self._storage = storage
        self._parser_factory = parser_factory
        self._chunking = chunking_service
        self._chunk_repo = chunk_repo
        self._raw_bucket = raw_bucket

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
    ) -> None:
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
        """
        # Step 1 — transcript/video: mark pending_transcription, do NOT parse.
        if source_type in _PENDING_TRANSCRIPTION_TYPES:
            await self._chunk_repo.update_source_status(
                source_id, "pending_transcription"
            )
            return

        # Step 2 — download raw from storage
        # Import-linter: calling ONLY the port interface, never boto directly.
        raw: bytes = await self._storage.get_object(
            bucket=self._raw_bucket, key=storage_key
        )

        # Step 3 — save canonical raw copy under {org_id}/{source_id}/{filename}
        canonical_key = f"{org_id}/{source_id}/{filename}"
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
            await self._chunk_repo.update_source_status(
                source_id, "failed", error_message=str(exc)
            )
            return

        if not text or not text.strip():
            await self._chunk_repo.update_source_status(
                source_id,
                "failed",
                error_message="No text extracted from document",
            )
            return

        # Step 5 — chunk
        chunk_texts: list[str] = self._chunking.chunk(text, language)

        # Step 6 — materialise Chunk entities (embedding=None in B3)
        now = datetime.now(tz=timezone.utc)
        org_id_vo = OrgId(value=org_id)
        project_id_vo = ProjectId(value=project_id)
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

        # Step 6b — re-ingestion detection (design §8.1 / Fase 11 ADR-021):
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

        # Step 7 — mark source completed
        await self._chunk_repo.update_source_status(source_id, "completed")
