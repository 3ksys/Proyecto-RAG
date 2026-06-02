"""Use case: Ingest a document from a Source into the knowledge base.

Orchestrates: storage retrieval, chunking, embedding, indexing.
Depends only on ports and domain — never on infrastructure directly.
"""

from __future__ import annotations

from mobeats_kb.domain.value_objects.ids import OrgId, ProjectId, SourceId
from mobeats_kb.ports.embedding_port import EmbeddingPort
from mobeats_kb.ports.queue_port import QueuePort
from mobeats_kb.ports.search_port import SearchPort
from mobeats_kb.ports.storage_port import StoragePort


class IngestDocumentUseCase:
    """Ingest a document and make it queryable in the knowledge base.

    Flow:
    1. Fetch raw content from StoragePort.
    2. Split into chunks (ChunkingService).
    3. Enqueue embedding generation (QueuePort).
    4. Index chunks in search (SearchPort).
    """

    def __init__(
        self,
        storage: StoragePort,
        embedding: EmbeddingPort,
        search: SearchPort,
        queue: QueuePort,
    ) -> None:
        self._storage = storage
        self._embedding = embedding
        self._search = search
        self._queue = queue

    async def execute(
        self,
        org_id: OrgId,
        project_id: ProjectId,
        source_id: SourceId,
        storage_key: str,
    ) -> None:
        """Execute the document ingestion pipeline.

        Args:
            org_id: Organization identifier (multi-tenant isolation).
            project_id: Project identifier.
            source_id: Source the document belongs to.
            storage_key: Object key in storage to fetch.
        """
        pass  # Implementation in B3
