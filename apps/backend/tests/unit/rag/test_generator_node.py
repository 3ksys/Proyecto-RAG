"""Unit tests for the generator RAG node — B5 F4 (generator).

Strict TDD RED cycle: tests written BEFORE the implementation.
Tests verify the make_generator factory and the returned async node.

Node contract:
  - Calls llm.generate() with a grounding system prompt containing "SOLO"
    and "NUNCA inventes"
  - Builds a user message numbering each RetrievedChunk by attribute access
    (NOT dict access)
  - Returns {"answer": str, "sources": list[dict]}
  - sources entries contain "source_url" and "chunk_index" only
  - With empty chunks: still calls generate, sources=[]
  - Propagates LLMResponseError (fail-closed)
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from mobeats_kb.ports.llm_port import LLMPort, LLMResponseError
from mobeats_kb.ports.retrieval_port import RetrievedChunk
from mobeats_kb.rag.state import RAGState


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _chunk(
    chunk_id: str = "c1",
    text: str = "Do mayor: Do, Mi, Sol",
    source_url: str = "/docs/teoria/acordes",
    chunk_index: int = 3,
    score: float = 0.9,
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        text=text,
        source_url=source_url,
        chunk_index=chunk_index,
        score=score,
    )


def _make_state(
    question: str = "¿Qué notas forman el acorde de Do mayor?",
    reranked_chunks: list[RetrievedChunk] | None = None,
) -> RAGState:
    state: RAGState = RAGState(question=question)
    if reranked_chunks is not None:
        state["reranked_chunks"] = reranked_chunks  # type: ignore[assignment]
    return state


def _make_llm(return_value: str = "La respuesta es 42.") -> AsyncMock:
    mock = AsyncMock(spec=LLMPort)
    mock.generate.return_value = return_value
    return mock


# ===========================================================================
# Requirement: make-generator-returns-async-callable
# ===========================================================================


def test_make_generator_returns_async_callable():
    """make_generator returns a coroutine function (async node)."""
    from mobeats_kb.rag.nodes.generator import make_generator

    llm = _make_llm()
    node = make_generator(llm)
    assert asyncio.iscoroutinefunction(node)


# ===========================================================================
# Requirement: generator-returns-answer-and-sources
# ===========================================================================


@pytest.mark.asyncio
async def test_generator_returns_answer_and_sources():
    """Node returns answer string and a sources list with the chunk reference."""
    from mobeats_kb.rag.nodes.generator import make_generator

    answer_text = "Do mayor se forma con Do, Mi y Sol."
    llm = _make_llm(return_value=answer_text)
    node = make_generator(llm)
    chunk = _chunk()
    state = _make_state(reranked_chunks=[chunk])

    result = await node(state)

    assert result["answer"] == answer_text
    assert result["sources"] == [{"source_url": "/docs/teoria/acordes", "chunk_index": 3}]
    llm.generate.assert_called_once()


# ===========================================================================
# Requirement: generator-with-empty-chunks-declares-no-context
# ===========================================================================


@pytest.mark.asyncio
async def test_generator_with_empty_chunks_declares_no_context():
    """With no reranked_chunks, generate is still called and sources is []."""
    from mobeats_kb.rag.nodes.generator import make_generator

    no_context_reply = "No hay informacion suficiente en la base de conocimiento."
    llm = _make_llm(return_value=no_context_reply)
    node = make_generator(llm)
    state = _make_state(reranked_chunks=[])

    result = await node(state)

    assert result["answer"] == no_context_reply
    assert result["sources"] == []
    llm.generate.assert_called_once()


# ===========================================================================
# Requirement: generator-sources-include-source-url-and-chunk-index
# ===========================================================================


@pytest.mark.asyncio
async def test_generator_sources_include_source_url_and_chunk_index():
    """With 3 chunks, sources has 3 dicts with source_url + chunk_index in order."""
    from mobeats_kb.rag.nodes.generator import make_generator

    chunks = [
        _chunk(chunk_id="c1", source_url="/docs/a", chunk_index=1, text="Texto A"),
        _chunk(chunk_id="c2", source_url="/docs/b", chunk_index=5, text="Texto B"),
        _chunk(chunk_id="c3", source_url="/docs/c", chunk_index=9, text="Texto C"),
    ]
    llm = _make_llm(return_value="Respuesta generada.")
    node = make_generator(llm)
    state = _make_state(reranked_chunks=chunks)

    result = await node(state)

    assert result["sources"] == [
        {"source_url": "/docs/a", "chunk_index": 1},
        {"source_url": "/docs/b", "chunk_index": 5},
        {"source_url": "/docs/c", "chunk_index": 9},
    ]


# ===========================================================================
# Requirement: generator-system-prompt-contains-grounding-instruction
# ===========================================================================


@pytest.mark.asyncio
async def test_generator_system_prompt_contains_grounding_instruction():
    """The system prompt passed to generate must contain 'SOLO' and 'NUNCA inventes'."""
    from mobeats_kb.rag.nodes.generator import make_generator

    llm = _make_llm()
    node = make_generator(llm)
    state = _make_state(reranked_chunks=[_chunk()])

    await node(state)

    system_arg = llm.generate.call_args.kwargs.get(
        "system", llm.generate.call_args.args[0] if llm.generate.call_args.args else ""
    )
    assert "SOLO" in system_arg, f"Expected 'SOLO' in system prompt, got: {system_arg!r}"
    assert "NUNCA inventes" in system_arg, (
        f"Expected 'NUNCA inventes' in system prompt, got: {system_arg!r}"
    )


# ===========================================================================
# Requirement: generator-propagates-llm-response-error
# ===========================================================================


@pytest.mark.asyncio
async def test_generator_propagates_llm_response_error():
    """Node lets LLMResponseError bubble up (fail-closed — do NOT catch)."""
    from mobeats_kb.rag.nodes.generator import make_generator

    llm = AsyncMock(spec=LLMPort)
    llm.generate.side_effect = LLMResponseError("unexpected response")
    node = make_generator(llm)
    state = _make_state(reranked_chunks=[_chunk()])

    with pytest.raises(LLMResponseError):
        await node(state)
