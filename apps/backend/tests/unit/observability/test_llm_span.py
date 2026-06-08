"""Tests RED→GREEN para el span LLM en ClaudeAdapter (B7 F2, tarea 2.2/2.3).

Cubre:
- generate() emite span llm.generate con model, tokens y latency.
- generate() setea llm.latency_ms incluso si messages.create lanza.
- generate() NO setea cache_read_input_tokens si el campo no viene en usage.
- generate_tool() emite span llm.generate con tokens.
- generate() sin TracerProvider no lanza (no-op, R3).

Fixture span_exporter provisto por tests/unit/observability/conftest.py.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mobeats_kb.infrastructure.adapters.llm.claude_adapter import ClaudeAdapter
from mobeats_kb.ports.llm_port import LLMUnavailableError


def _make_adapter() -> ClaudeAdapter:
    """ClaudeAdapter con api_key fake para tests unitarios."""
    return ClaudeAdapter(api_key="test-key", model="claude-sonnet-4-6")


def _make_usage(
    input_tokens: int = 150,
    output_tokens: int = 42,
    cache_read: int | None = 30,
) -> MagicMock:
    """Mock de resp.usage."""
    usage = MagicMock()
    usage.input_tokens = input_tokens
    usage.output_tokens = output_tokens
    if cache_read is not None:
        usage.cache_read_input_tokens = cache_read
    else:
        # Eliminar el atributo para que getattr devuelva None
        if hasattr(usage, "cache_read_input_tokens"):
            del usage.cache_read_input_tokens
        # Usar spec para que el atributo no exista
    return usage


def _make_resp(
    text: str = "ok",
    input_tokens: int = 150,
    output_tokens: int = 42,
    cache_read: int | None = 30,
) -> MagicMock:
    """Mock de la respuesta completa de messages.create."""
    resp = MagicMock()
    resp.usage = _make_usage(input_tokens, output_tokens, cache_read)
    block = MagicMock()
    block.type = "text"
    block.text = text
    resp.content = [block]
    return resp


def _make_tool_resp(
    input_tokens: int = 200,
    output_tokens: int = 10,
) -> MagicMock:
    """Mock de respuesta tool_use."""
    resp = MagicMock()
    usage = MagicMock()
    usage.input_tokens = input_tokens
    usage.output_tokens = output_tokens
    usage.cache_read_input_tokens = None
    resp.usage = usage
    block = MagicMock()
    block.type = "tool_use"
    block.input = {"intent": "query"}
    resp.content = [block]
    return resp


# ---------------------------------------------------------------------------
# test_generate_emits_llm_span_with_tokens_and_model
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_emits_llm_span_with_tokens_and_model(span_exporter: Any) -> None:
    """generate() emite span llm.generate con model, input/output/cache tokens y latency."""
    adapter = _make_adapter()
    resp = _make_resp(
        text="answer",
        input_tokens=150,
        output_tokens=42,
        cache_read=30,
    )

    with patch.object(adapter._client.messages, "create", new=AsyncMock(return_value=resp)):
        await adapter.generate(system="sys", messages=[{"role": "user", "content": "q"}])

    spans = span_exporter.get_finished_spans()
    llm_spans = [s for s in spans if s.name == "llm.generate"]
    assert len(llm_spans) == 1, f"Esperaba 1 span llm.generate, got {[s.name for s in spans]}"

    span = llm_spans[0]
    assert span.attributes["llm.model"] == "claude-sonnet-4-6"
    assert span.attributes["llm.input_tokens"] == 150
    assert span.attributes["llm.output_tokens"] == 42
    assert span.attributes["llm.cache_read_input_tokens"] == 30
    latency = span.attributes.get("llm.latency_ms")
    assert latency is not None and latency >= 0


# ---------------------------------------------------------------------------
# test_generate_emits_latency_even_on_error
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_emits_latency_even_on_error(span_exporter: Any) -> None:
    """generate() setea llm.latency_ms incluso cuando messages.create lanza."""
    import anthropic as _anthropic

    adapter = _make_adapter()

    # RateLimitError requiere parámetros específicos en anthropic SDK
    rate_limit_exc = _anthropic.RateLimitError(
        message="rate limit",
        response=MagicMock(status_code=429, headers={}),
        body={},
    )

    with patch.object(
        adapter._client.messages,
        "create",
        new=AsyncMock(side_effect=rate_limit_exc),
    ):
        with pytest.raises(LLMUnavailableError):
            await adapter.generate(system="sys", messages=[{"role": "user", "content": "q"}])

    spans = span_exporter.get_finished_spans()
    llm_spans = [s for s in spans if s.name == "llm.generate"]
    assert len(llm_spans) == 1, (
        f"Esperaba 1 span llm.generate cerrado, got {[s.name for s in spans]}"
    )

    span = llm_spans[0]
    latency = span.attributes.get("llm.latency_ms")
    assert latency is not None and latency >= 0


# ---------------------------------------------------------------------------
# test_generate_skips_cache_tokens_when_absent
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_skips_cache_tokens_when_absent(span_exporter: Any) -> None:
    """generate() NO setea llm.cache_read_input_tokens si el campo no viene en usage."""
    adapter = _make_adapter()

    # usage sin cache_read_input_tokens
    resp = MagicMock()
    usage = MagicMock(spec=["input_tokens", "output_tokens"])  # sin cache_read_input_tokens
    usage.input_tokens = 100
    usage.output_tokens = 20
    resp.usage = usage
    block = MagicMock()
    block.type = "text"
    block.text = "answer"
    resp.content = [block]

    with patch.object(adapter._client.messages, "create", new=AsyncMock(return_value=resp)):
        await adapter.generate(system="sys", messages=[{"role": "user", "content": "q"}])

    spans = span_exporter.get_finished_spans()
    llm_spans = [s for s in spans if s.name == "llm.generate"]
    assert len(llm_spans) == 1

    span = llm_spans[0]
    assert "llm.cache_read_input_tokens" not in span.attributes


# ---------------------------------------------------------------------------
# test_generate_tool_emits_llm_span_with_tokens
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_tool_emits_llm_span_with_tokens(span_exporter: Any) -> None:
    """generate_tool() emite span llm.generate con input/output tokens y model."""
    adapter = _make_adapter()
    resp = _make_tool_resp(input_tokens=200, output_tokens=10)

    with patch.object(adapter._client.messages, "create", new=AsyncMock(return_value=resp)):
        await adapter.generate_tool(
            system="sys",
            messages=[{"role": "user", "content": "q"}],
            tools=[{"name": "test_tool", "input_schema": {"type": "object", "properties": {}}}],
            tool_choice={"type": "tool", "name": "test_tool"},
        )

    spans = span_exporter.get_finished_spans()
    llm_spans = [s for s in spans if s.name == "llm.generate"]
    assert len(llm_spans) == 1

    span = llm_spans[0]
    assert span.attributes["llm.input_tokens"] == 200
    assert span.attributes["llm.output_tokens"] == 10
    assert "llm.model" in span.attributes


# ---------------------------------------------------------------------------
# test_generate_works_without_tracer_provider
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_works_without_tracer_provider() -> None:
    """generate() sin TracerProvider registrado no lanza — los spans son no-op (R3)."""
    adapter = _make_adapter()
    resp = _make_resp(text="answer", input_tokens=10, output_tokens=5, cache_read=None)

    with patch.object(adapter._client.messages, "create", new=AsyncMock(return_value=resp)):
        result = await adapter.generate(system="sys", messages=[{"role": "user", "content": "q"}])

    assert result == "answer"
