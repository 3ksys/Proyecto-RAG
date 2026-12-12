"""Use case: Validate a test case against project knowledge.

Orchestrates the full RAG pipeline (via build_graph) with intent="validate",
routing the graph through the validator node instead of the generator.

Depends only on ports and rag/ (via build_graph). MUST NOT import infrastructure
or any vendor SDK (anthropic, etc.).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from mobeats_kb.rag.graph import build_graph


class ValidateTestCaseUseCase:
    """Validate a test case against the knowledge base for completeness and accuracy.

    Flow (delegated to build_graph):
    1. query_analyzer — classifies intent (will return "validate" because the question
       describes a test-case validation request).
    2. retriever — hybrid semantic + lexical search for relevant reference chunks.
    3. reranker — Reciprocal Rank Fusion + confidence.
    4. validator — LLM tool call that returns is_valid/issues/suggestions.
    """

    def __init__(
        self,
        embedding: Any,
        search: Any,
        llm: Any,
        retrieval: Any,
        fast_llm: Any | None = None,
    ) -> None:
        self._embedding = embedding
        self._search = search
        self._llm = llm
        self._retrieval = retrieval
        # Cost optimization: the query_analyzer runs on the cheaper fast_llm when provided.
        # The validator (the strict safety-net) ALWAYS stays on the primary llm.
        self._fast_llm = fast_llm if fast_llm is not None else llm

    async def execute(
        self,
        *,
        test_case: dict[str, Any],
        collection_ids: Sequence[str],
        org_id: str,
        top_k: int = 10,
    ) -> dict[str, Any]:
        """Validate a test case.

        Args:
            test_case:      Dict describing the test case (title, steps, assertions).
            collection_ids: The caller's RESOLVED scope — the set of collections
                            the reference context is read from. Required for the
                            same reason as in ``QueryKnowledgeUseCase``: there is
                            no safe default for a scope.
            org_id:         Organization identifier (multi-tenant isolation).
            top_k:          Number of chunks to retrieve for reference context.

        Returns:
            Dict with keys: is_valid (bool|None), issues (list[str]),
                            suggestions (list[str]|None), confidence (float|None).

        Raises:
            TypeError: If test_case is not a dict.
        """
        if not isinstance(test_case, dict):
            raise TypeError(f"test_case must be a dict, got {type(test_case).__name__!r}")

        # Serialize the test case as the retrieval question so the retriever can
        # embed it and find relevant reference chunks.
        question = json.dumps(test_case, ensure_ascii=False)

        state: dict[str, Any] = {
            "question": question,
            "test_case": test_case,
            "collection_ids": tuple(collection_ids),
            "org_id": org_id,
            "top_k": top_k,
        }

        graph = build_graph(
            llm=self._llm,
            embedding=self._embedding,
            search=self._search,
            retrieval=self._retrieval,
            query_analyzer_llm=self._fast_llm,
            # validator_llm intentionally omitted → defaults to llm (strict safety-net).
            # aggregate_guard_enabled=False (post-apply-review W4): this use case never
            # wires a source_format_reader (the validate flow has no aggregate-refusal
            # UX and design never scoped it here). The SHARED analyzer enum now permits
            # "aggregate" for any question, including a validate-flow one; without this
            # flag, a rare "aggregate" misclassification here would arm the guard with a
            # None port, whose AttributeError gets masked by the guard's own fail-open as
            # guard_degraded=True (indistinguishable from a real DB failure). Disabling it
            # restores the exact pre-change failure mode: an unexpected intent value
            # degrades straight to "generator" (is_valid stays None), the same way a
            # "query" misclassification on this endpoint already did before this change.
            aggregate_guard_enabled=False,
            # inventario-documentos-por-cliente: no reader is wired here either, so the
            # inventory path stays off and an "inventory" misclassification degrades to the
            # generator, like the "aggregate" one above.
            inventory_enabled=False,
        )
        result = await graph.ainvoke(state)

        return {
            "is_valid": result.get("is_valid"),
            "issues": result.get("issues", []),
            "suggestions": result.get("suggestions"),
            "confidence": result.get("confidence"),
        }
