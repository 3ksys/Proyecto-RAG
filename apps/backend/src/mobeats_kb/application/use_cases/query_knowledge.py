"""Use case: Query the knowledge base with a natural language question.

Orchestrates: embedding generation, vector/lexical search, LLM synthesis.
Depends only on ports and domain.
"""

from __future__ import annotations

from mobeats_kb.domain.value_objects.ids import OrgId, ProjectId
from mobeats_kb.ports.embedding_port import EmbeddingPort
from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.ports.search_port import SearchPort


class QueryKnowledgeUseCase:
    """Retrieve relevant chunks and synthesize an answer via the LLM.

    Flow:
    1. Embed the query (EmbeddingPort).
    2. Vector + lexical search (SearchPort).
    3. Rerank results.
    4. Generate answer (LLMPort) with citations.
    """

    def __init__(
        self,
        embedding: EmbeddingPort,
        search: SearchPort,
        llm: LLMPort,
    ) -> None:
        self._embedding = embedding
        self._search = search
        self._llm = llm

    async def execute(
        self,
        org_id: OrgId,
        project_id: ProjectId,
        question: str,
        top_k: int = 10,
    ) -> dict[str, object]:
        """Execute a RAG query.

        Args:
            org_id: Organization identifier.
            project_id: Project to search within.
            question: Natural language question.
            top_k: Number of chunks to retrieve.

        Returns:
            Dict with keys: answer, sources, confidence.
        """
        pass  # Implementation in B4
        return {}
