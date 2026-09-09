"""Chunk entity — a text fragment of a source document."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import ChunkId, CollectionId, OrgId, SourceId


@dataclass(frozen=True)
class Chunk:
    """A text chunk produced by the chunking service.

    org_id and project_id are first-class citizens for multi-tenant isolation.
    Embedding is optional at creation time (set after the embedding worker runs).
    """

    id: ChunkId
    source_id: SourceId
    project_id: CollectionId
    org_id: OrgId
    text: str
    embedding: Embedding | None
    source_type: SourceType
    source_url: str
    chunk_index: int
    language: str
    created_at: datetime
