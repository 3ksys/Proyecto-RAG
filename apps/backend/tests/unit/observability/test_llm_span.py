"""Tests RED→GREEN para el span LLM en ClaudeAdapter (B7 F2, tarea 2.2/2.3).

Cubre:
- generate() emite span llm.generate con model, tokens y latency.
- generate() setea llm.latency_ms incluso si messages.create lanza.
- generate() NO setea cache_read_input_tokens si el campo no viene en usage.
- generate_tool() emite span llm.generate con tokens.
- generate() sin TracerProvider no lanza (no-op, R3).
- stream_with_usage() (Claude y Bedrock): span llm.generate abierto con start_span
  (NO como span actual) y cerrado en finally, con tokens del usage final, TTFT y
  latencia; cerrado también si el consumidor abandona, y con estado de error si
  el proveedor falla a mitad.

Fixture span_exporter provisto por tests/unit/observability/conftest.py.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from opentelemetry import trace
from opentelemetry.trace import StatusCode

from mobeats_kb.infrastructure.adapters.llm.bedrock_adapter import BedrockAdapter
from mobeats_kb.infrastructure.adapters.llm.claude_adapter import ClaudeAdapter
from mobeats_kb.ports.llm_port import LLMDelta, LLMUnavailableError
from tests.support.anthropic_stream import (
    FakeRawStream,
    fake_messages_stream,
    overloaded_error,
    text_events,
)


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


# ---------------------------------------------------------------------------
# stream_with_usage() — Claude y Bedrock comparten la implementación
# ---------------------------------------------------------------------------


def _streaming_claude() -> Any:
    with patch("mobeats_kb.infrastructure.adapters.llm.claude_adapter.AsyncAnthropic"):
        return ClaudeAdapter(api_key="test-key", model="claude-sonnet-4-6")


def _streaming_bedrock() -> Any:
    with patch("mobeats_kb.infrastructure.adapters.llm.bedrock_adapter.AsyncAnthropicBedrock"):
        return BedrockAdapter(region="us-east-1", model="bedrock-model")


_STREAMING = pytest.mark.parametrize(
    "make_adapter", [_streaming_claude, _streaming_bedrock], ids=["claude", "bedrock"]
)


def _llm_spans(exporter: Any) -> list[Any]:
    return [s for s in exporter.get_finished_spans() if s.name == "llm.generate"]


def _the_llm_span(exporter: Any) -> Any:
    spans = _llm_spans(exporter)
    assert len(spans) == 1, f"expected one finished llm.generate span, got {len(spans)}"
    return spans[0]


@pytest.mark.asyncio
@_STREAMING
async def test_stream_with_usage_emits_llm_span_with_tokens_and_ttft(
    span_exporter: Any, make_adapter: Callable[[], Any]
) -> None:
    """20 ms before the first fragment, usage 300/50 at the end: tokens, TTFT and latency."""
    adapter = make_adapter()
    raw = FakeRawStream(
        text_events(
            "Hola ", "mundo", input_tokens=300, output_tokens=50, cache_read_input_tokens=25
        ),
        delay_before_first_text_s=0.02,
    )
    adapter._client.messages.stream = fake_messages_stream(raw)

    _ = [item async for item in adapter.stream_with_usage(system="s", messages=[])]

    span = _the_llm_span(span_exporter)
    attrs = span.attributes
    assert attrs["llm.model"] == adapter._model
    assert attrs["llm.input_tokens"] == 300
    assert attrs["llm.output_tokens"] == 50
    assert attrs["llm.cache_read_input_tokens"] == 25
    assert attrs["llm.ttft_ms"] >= 20
    assert attrs["llm.latency_ms"] >= attrs["llm.ttft_ms"]
    assert span.status.status_code != StatusCode.ERROR


@pytest.mark.asyncio
@_STREAMING
async def test_stream_with_usage_span_omits_ttft_and_cache_when_absent(
    span_exporter: Any, make_adapter: Callable[[], Any]
) -> None:
    """Triangulation: no text fragment -> no llm.ttft_ms; no cache read -> no cache attribute."""
    adapter = make_adapter()
    raw = FakeRawStream(text_events(input_tokens=7, output_tokens=0))
    adapter._client.messages.stream = fake_messages_stream(raw)

    _ = [item async for item in adapter.stream_with_usage(system="s", messages=[])]

    span = _the_llm_span(span_exporter)
    assert span.attributes["llm.input_tokens"] == 7
    assert "llm.ttft_ms" not in span.attributes
    assert "llm.cache_read_input_tokens" not in span.attributes
    assert span.attributes["llm.latency_ms"] >= 0


@pytest.mark.asyncio
@_STREAMING
async def test_stream_with_usage_span_records_a_mid_stream_error(
    span_exporter: Any, make_adapter: Callable[[], Any]
) -> None:
    """A provider failure mid-stream leaves the span closed, in error, with the exception."""
    adapter = make_adapter()
    events = text_events("Hola ", "mundo", input_tokens=5, output_tokens=2)
    raw = FakeRawStream(events, fail_after=3, error=overloaded_error())
    adapter._client.messages.stream = fake_messages_stream(raw)

    with pytest.raises(LLMUnavailableError):
        async for _item in adapter.stream_with_usage(system="s", messages=[]):
            pass

    span = _the_llm_span(span_exporter)
    assert span.status.status_code == StatusCode.ERROR
    assert any(event.name == "exception" for event in span.events)
    assert "llm.output_tokens" not in span.attributes
    assert span.attributes["llm.latency_ms"] >= 0


@pytest.mark.asyncio
@_STREAMING
async def test_stream_with_usage_span_closes_when_the_consumer_abandons_it(
    span_exporter: Any, make_adapter: Callable[[], Any], caplog: pytest.LogCaptureFixture
) -> None:
    """One fragment taken here, the iterator closed from ANOTHER task: span ends, no detach error.

    A span made current across a ``yield`` would be detached from a different
    context here, which OTel reports as "Failed to detach context".
    """
    adapter = make_adapter()
    raw = FakeRawStream(text_events("a", "b", input_tokens=1, output_tokens=2))
    adapter._client.messages.stream = fake_messages_stream(raw)

    stream = adapter.stream_with_usage(system="s", messages=[])
    with caplog.at_level(logging.ERROR):
        assert await anext(stream) == LLMDelta(text="a")
        assert _llm_spans(span_exporter) == []  # still open while the consumer holds it
        await asyncio.create_task(stream.aclose())

    assert len(_llm_spans(span_exporter)) == 1
    assert raw.closed
    assert not [r for r in caplog.records if "detach" in r.getMessage().lower()]


@pytest.mark.asyncio
@_STREAMING
async def test_a_span_opened_by_the_consumer_between_deltas_is_not_a_child_of_llm_generate(
    span_exporter: Any, make_adapter: Callable[[], Any]
) -> None:
    """llm.generate nests under the span current when the stream opens, and never becomes current.

    The consumer's own spans, opened while it handles each delta, stay children of
    the consumer's span: the LLM span does not leak into the consumer's context.
    """
    adapter = make_adapter()
    raw = FakeRawStream(text_events("a", "b", input_tokens=1, output_tokens=2))
    adapter._client.messages.stream = fake_messages_stream(raw)
    tracer = trace.get_tracer("test.consumer")

    with tracer.start_as_current_span("consumer") as consumer:
        async for item in adapter.stream_with_usage(system="s", messages=[]):
            if isinstance(item, LLMDelta):
                with tracer.start_as_current_span("consumer.child"):
                    pass

    consumer_id = consumer.get_span_context().span_id
    llm_span = _the_llm_span(span_exporter)
    children = [s for s in span_exporter.get_finished_spans() if s.name == "consumer.child"]
    assert len(children) == 2
    assert all(child.parent.span_id == consumer_id for child in children)
    assert llm_span.parent.span_id == consumer_id
