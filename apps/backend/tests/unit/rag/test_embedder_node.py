"""Unit tests for the embedder node — make_embedder() factory (query-latency-baseline, unidad C).

Spec: rag-graph §embedder-calcula-el-vector-de-la-pregunta.

The node exists so the question's embedding can run CONCURRENTLY with the
query_analyzer's LLM call instead of after it (inside the retriever). It does
one thing: embed ``state["question"]`` once and hand the vector to the state.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.domain.value_objects.embedding import Embedding

_VECTOR: tuple[float, ...] = tuple(float(i) / 1024 for i in range(1024))


class _EmbedFailedError(Exception):
    """Test-local failure: the node must let ANY embed error through untouched."""


async def test_embedder_returns_question_embedding_as_partial_update() -> None:
    """Returns ONLY ``{"query_embedding": <the vector>}`` and embeds the question once."""
    from mobeats_kb.rag.nodes.embedder import make_embedder

    embedding_value = Embedding(values=_VECTOR)
    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=embedding_value)
    state: dict[str, Any] = {
        "question": "q",
        "retrieval_question": "q",
        "collection_ids": ("c1",),
        "org_id": "o",
        "top_k": 5,
        "intent": "query",  # pre-existing key — must NOT be echoed back
    }

    result = await make_embedder(embedding)(state)  # type: ignore[arg-type]

    assert set(result) == {"query_embedding"}
    assert result["query_embedding"] is embedding_value.values
    assert list(result["query_embedding"]) == pytest.approx(list(_VECTOR), rel=1e-6)
    embedding.embed.assert_awaited_once_with("q")


async def test_embedder_propagates_embedding_errors() -> None:
    """An embedding failure propagates untransformed — same degradation as before."""
    from mobeats_kb.rag.nodes.embedder import make_embedder

    embedding = MagicMock()
    embedding.embed = AsyncMock(side_effect=_EmbedFailedError("embed timed out"))

    with pytest.raises(_EmbedFailedError, match="embed timed out"):
        await make_embedder(embedding)({"question": "q"})  # type: ignore[arg-type]


async def test_embedder_embeds_the_retrieval_question() -> None:
    """A follow-up's rewrite is what gets embedded, not the question as typed."""
    from mobeats_kb.rag.nodes.embedder import make_embedder

    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=Embedding(values=_VECTOR))

    await make_embedder(embedding)(
        {"question": "¿y el segundo?", "retrieval_question": "segundo paso del alta"}  # type: ignore[arg-type]
    )

    embedding.embed.assert_awaited_once_with("segundo paso del alta")


async def test_embedder_falls_back_to_the_question_without_a_retrieval_question() -> None:
    """A caller that never set ``retrieval_question`` still embeds the question."""
    from mobeats_kb.rag.nodes.embedder import make_embedder

    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=Embedding(values=_VECTOR))

    await make_embedder(embedding)({"question": "¿qué es?"})  # type: ignore[arg-type]

    embedding.embed.assert_awaited_once_with("¿qué es?")
