"""Unit tests for BedrockAdapter — Claude on Amazon Bedrock (B8 / AWS).

Strict TDD RED cycle: all tests are written BEFORE the adapter exists.

BedrockAdapter is the AWS-native sibling of ClaudeAdapter: it speaks the SAME
Anthropic Messages API (content blocks, tool_use, usage, ephemeral prompt cache)
via ``anthropic.AsyncAnthropicBedrock`` instead of ``AsyncAnthropic``. The only
differences are construction (IAM/IRSA auth + ``aws_region`` instead of an API
key) and the model id format (Bedrock model id / inference profile).

They test the full LLMPort contract for BedrockAdapter:
  - generate(): concatenates text blocks, ignores tool_use, respects max_tokens,
    passes system with cache_control ephemeral.
  - generate_tool(): returns the .input dict of the first tool_use block;
    raises LLMResponseError if no tool_use block.
  - Error mapping: RateLimitError/APITimeoutError → LLMUnavailableError;
    generic APIError → LLMResponseError.
  - stream_with_usage(): native SDK stream, deltas in order, usage of the final
    message (error mapping and closing: test_anthropic_stream_adapters.py).

The anthropic SDK is mocked via AsyncMock — no real Bedrock calls, no network,
no AWS credentials.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

# These imports will fail RED until the adapter is created.
from mobeats_kb.infrastructure.adapters.llm.bedrock_adapter import BedrockAdapter
from mobeats_kb.ports.llm_port import (
    LLMDelta,
    LLMError,
    LLMPort,
    LLMResponseError,
    LLMResult,
    LLMUnavailableError,
)
from tests.support.anthropic_stream import FakeRawStream, fake_messages_stream, text_events

# ---------------------------------------------------------------------------
# Helpers for building fake SDK response objects (mirror the Anthropic SDK shapes;
# Bedrock returns the SAME Messages API objects).
# ---------------------------------------------------------------------------


def _text_block(text: str) -> SimpleNamespace:
    """Build a fake text content block (mimics anthropic ContentBlock)."""
    return SimpleNamespace(type="text", text=text)


def _tool_use_block(
    tool_name: str = "analyze_query",
    input_data: dict[str, Any] | None = None,
    call_id: str = "call_1",
) -> SimpleNamespace:
    """Build a fake tool_use content block (mimics anthropic ToolUseBlock)."""
    return SimpleNamespace(
        type="tool_use",
        id=call_id,
        name=tool_name,
        input=input_data if input_data is not None else {},
    )


def _fake_response(*blocks: Any) -> SimpleNamespace:
    """Wrap blocks in a fake anthropic Messages response object."""
    return SimpleNamespace(content=list(blocks))


def _fake_request() -> httpx.Request:
    return httpx.Request("POST", "https://bedrock-runtime.us-east-1.amazonaws.com/")


def _fake_http_response(status_code: int = 429) -> httpx.Response:
    return httpx.Response(status_code, request=_fake_request())


# ---------------------------------------------------------------------------
# Fixture: a default BedrockAdapter with a patched AsyncAnthropicBedrock client.
# ---------------------------------------------------------------------------


@pytest.fixture
def adapter_and_mock():
    """Return (BedrockAdapter, mock_messages_create) with AsyncAnthropicBedrock patched.

    The patch targets anthropic.AsyncAnthropicBedrock so the adapter constructs the
    client internally (barrier of infra — client NOT injected from outside). No AWS
    credentials are touched: the SDK client is fully mocked.
    """
    mock_create = AsyncMock()
    # The mock returns a default single-text response; individual tests override it.
    mock_create.return_value = _fake_response(_text_block("default"))

    with patch(
        "mobeats_kb.infrastructure.adapters.llm.bedrock_adapter.AsyncAnthropicBedrock"
    ) as mock_cls:
        # The constructor call (AsyncAnthropicBedrock(aws_region=...)) returns an
        # instance whose .messages.create is our AsyncMock.
        instance = MagicMock()
        instance.messages.create = mock_create
        mock_cls.return_value = instance

        adapter = BedrockAdapter(
            region="us-east-1",
            model="anthropic.claude-3-5-sonnet-20241022-v2:0",
            max_tokens=512,
        )
        yield adapter, mock_create, mock_cls


# ===========================================================================
# Requirement: bedrock-adapter-implementa-llm-port
# ===========================================================================


def test_bedrock_adapter_is_subclass_of_llm_port():
    """BedrockAdapter satisface el contrato del puerto."""
    assert issubclass(BedrockAdapter, LLMPort)


def test_bedrock_adapter_constructs_client_with_aws_region():
    """El adapter construye AsyncAnthropicBedrock con la region AWS (auth IAM/IRSA, sin api_key)."""
    with patch(
        "mobeats_kb.infrastructure.adapters.llm.bedrock_adapter.AsyncAnthropicBedrock"
    ) as mock_cls:
        BedrockAdapter(region="eu-west-1", model="m", max_tokens=128)

    mock_cls.assert_called_once()
    call_kwargs = mock_cls.call_args.kwargs
    assert call_kwargs.get("aws_region") == "eu-west-1"
    # Nunca se pasa una API key — Bedrock autentica por la cadena de credenciales AWS.
    assert "api_key" not in call_kwargs


# ===========================================================================
# Requirement: jerarquia-de-errores-del-adaptador-llm (compartida con el puerto)
# ===========================================================================


def test_llm_error_hierarchy():
    """LLMUnavailableError y LLMResponseError son subclases de LLMError."""
    assert issubclass(LLMUnavailableError, LLMError)
    assert issubclass(LLMResponseError, LLMError)


# ===========================================================================
# Requirement: generate-retorna-texto-concatenado-de-bloques
# ===========================================================================


@pytest.mark.asyncio
async def test_generate_returns_concatenated_text_blocks(adapter_and_mock):
    """generate retorna el texto concatenado de multiples bloques text."""
    adapter, mock_create, _ = adapter_and_mock
    mock_create.return_value = _fake_response(_text_block("Hola "), _text_block("mundo"))

    result = await adapter.generate(
        system="system prompt",
        messages=[{"role": "user", "content": "pregunta"}],
    )

    assert result == "Hola mundo"
    mock_create.assert_called_once()
    call_kwargs = mock_create.call_args.kwargs
    assert call_kwargs["model"] == "anthropic.claude-3-5-sonnet-20241022-v2:0"
    assert call_kwargs["temperature"] == 0.0
    assert call_kwargs["max_tokens"] == 512


@pytest.mark.asyncio
async def test_generate_single_text_block(adapter_and_mock):
    """generate con un solo bloque text retorna el texto directamente."""
    adapter, mock_create, _ = adapter_and_mock
    mock_create.return_value = _fake_response(_text_block("Respuesta completa"))

    result = await adapter.generate(system="sys", messages=[{"role": "user", "content": "q"}])

    assert result == "Respuesta completa"


@pytest.mark.asyncio
async def test_generate_ignores_non_text_blocks(adapter_and_mock):
    """generate ignora bloques que no son text (tool_use, etc.)."""
    adapter, mock_create, _ = adapter_and_mock
    mock_create.return_value = _fake_response(
        _tool_use_block("some_tool", {}, "x"),
        _text_block("texto util"),
    )

    result = await adapter.generate(system="sys", messages=[{"role": "user", "content": "q"}])

    assert result == "texto util"


@pytest.mark.asyncio
async def test_generate_returns_empty_string_when_no_text_blocks(adapter_and_mock):
    """generate sin bloques text retorna string vacio sin lanzar excepcion."""
    adapter, mock_create, _ = adapter_and_mock
    mock_create.return_value = _fake_response(_tool_use_block("some_tool", {"key": "val"}, "x"))

    result = await adapter.generate(system="sys", messages=[{"role": "user", "content": "q"}])

    assert result == ""


@pytest.mark.asyncio
async def test_generate_overrides_max_tokens_from_argument(adapter_and_mock):
    """generate respeta el max_tokens del argumento sobre el default del adapter."""
    adapter, mock_create, _ = adapter_and_mock
    mock_create.return_value = _fake_response(_text_block("ok"))

    await adapter.generate(system="sys", messages=[], max_tokens=256)

    call_kwargs = mock_create.call_args.kwargs
    assert call_kwargs["max_tokens"] == 256


@pytest.mark.asyncio
async def test_generate_passes_system_with_ephemeral_cache_control(adapter_and_mock):
    """generate pasa el system como lista con cache_control: {type: ephemeral}."""
    adapter, mock_create, _ = adapter_and_mock
    mock_create.return_value = _fake_response(_text_block("ok"))

    system_text = "instrucciones largas de grounding"
    await adapter.generate(system=system_text, messages=[])

    call_kwargs = mock_create.call_args.kwargs
    system_arg = call_kwargs["system"]
    assert isinstance(system_arg, list)
    assert any(
        isinstance(block, dict)
        and block.get("type") == "text"
        and block.get("text") == system_text
        and block.get("cache_control") == {"type": "ephemeral"}
        for block in system_arg
    ), f"Expected ephemeral cache_control block in system, got: {system_arg}"


# ===========================================================================
# Requirement: generate-tool-retorna-dict-del-tool-use-input
# ===========================================================================


@pytest.mark.asyncio
async def test_generate_tool_returns_tool_use_input_dict(adapter_and_mock):
    """generate_tool retorna el input del bloque tool_use."""
    adapter, mock_create, _ = adapter_and_mock
    mock_create.return_value = _fake_response(
        _tool_use_block("analyze_query", {"intent": "query", "filters": {}}, "call_1")
    )
    tools = [{"name": "analyze_query", "description": "...", "input_schema": {}}]
    tool_choice = {"type": "tool", "name": "analyze_query"}

    result = await adapter.generate_tool(
        system="sys",
        messages=[{"role": "user", "content": "q"}],
        tools=tools,
        tool_choice=tool_choice,
    )

    assert result == {"intent": "query", "filters": {}}
    call_kwargs = mock_create.call_args.kwargs
    assert call_kwargs["tools"] == tools
    assert call_kwargs["tool_choice"] == tool_choice


@pytest.mark.asyncio
async def test_generate_tool_returns_first_tool_use_block(adapter_and_mock):
    """generate_tool toma el primer bloque tool_use si hay multiples."""
    adapter, mock_create, _ = adapter_and_mock
    mock_create.return_value = _fake_response(
        _tool_use_block("t1", {"resultado": "primero"}, "c1"),
        _tool_use_block("t2", {"resultado": "segundo"}, "c2"),
    )

    result = await adapter.generate_tool(system="sys", messages=[], tools=[], tool_choice={})

    assert result == {"resultado": "primero"}


@pytest.mark.asyncio
async def test_generate_tool_raises_on_missing_tool_use_block(adapter_and_mock):
    """generate_tool sin bloque tool_use lanza LLMResponseError."""
    adapter, mock_create, _ = adapter_and_mock
    mock_create.return_value = _fake_response(_text_block("respuesta inesperada en texto"))

    with pytest.raises(LLMResponseError):
        await adapter.generate_tool(system="sys", messages=[], tools=[], tool_choice={})


@pytest.mark.asyncio
async def test_generate_tool_raises_when_the_output_is_truncated_at_max_tokens(adapter_and_mock):
    """Con stop_reason=max_tokens el SDK entrega input={}: debe fallar nombrando el truncamiento."""
    adapter, mock_create, *_ = adapter_and_mock
    response = _fake_response(_tool_use_block("record_clients", {}, "c1"))
    response.stop_reason = "max_tokens"
    mock_create.return_value = response

    with pytest.raises(LLMResponseError, match="truncated at max_tokens"):
        await adapter.generate_tool(system="sys", messages=[], tools=[], tool_choice={})


@pytest.mark.asyncio
async def test_generate_tool_returns_the_input_when_the_stop_reason_is_tool_use(adapter_and_mock):
    """Un tool_use completo (stop_reason=tool_use) sigue retornando el input, aun vacio."""
    adapter, mock_create, *_ = adapter_and_mock
    response = _fake_response(_tool_use_block("record_clients", {"clients": []}, "c1"))
    response.stop_reason = "tool_use"
    mock_create.return_value = response

    result = await adapter.generate_tool(system="sys", messages=[], tools=[], tool_choice={})

    assert result == {"clients": []}


@pytest.mark.asyncio
async def test_generate_tool_passes_tools_and_tool_choice_to_sdk(adapter_and_mock):
    """generate_tool pasa tools y tool_choice al SDK exactamente."""
    adapter, mock_create, _ = adapter_and_mock
    tools = [{"name": "analyze_query", "description": "...", "input_schema": {"type": "object"}}]
    tool_choice = {"type": "tool", "name": "analyze_query"}
    mock_create.return_value = _fake_response(
        _tool_use_block("analyze_query", {"intent": "query"}, "call_1")
    )

    await adapter.generate_tool(system="sys", messages=[], tools=tools, tool_choice=tool_choice)

    call_kwargs = mock_create.call_args.kwargs
    assert call_kwargs["tools"] == tools
    assert call_kwargs["tool_choice"] == tool_choice


# ===========================================================================
# Requirement: errores-del-sdk-mapeados-a-jerarquia-llm-error
# ===========================================================================


@pytest.mark.asyncio
async def test_generate_maps_rate_limit_error_to_llm_unavailable(adapter_and_mock):
    """RateLimitError del SDK se mapea a LLMUnavailableError."""
    import anthropic

    adapter, mock_create, _ = adapter_and_mock
    mock_create.side_effect = anthropic.RateLimitError(
        "rate limit", response=_fake_http_response(429), body=None
    )

    with pytest.raises(LLMUnavailableError):
        await adapter.generate(system="sys", messages=[])


@pytest.mark.asyncio
async def test_generate_maps_timeout_error_to_llm_unavailable(adapter_and_mock):
    """APITimeoutError del SDK se mapea a LLMUnavailableError."""
    import anthropic

    adapter, mock_create, _ = adapter_and_mock
    mock_create.side_effect = anthropic.APITimeoutError(_fake_request())

    with pytest.raises(LLMUnavailableError):
        await adapter.generate(system="sys", messages=[])


@pytest.mark.asyncio
async def test_generate_maps_api_error_to_llm_response_error(adapter_and_mock):
    """APIError generico del SDK se mapea a LLMResponseError."""
    import anthropic

    adapter, mock_create, _ = adapter_and_mock
    mock_create.side_effect = anthropic.APIError("fallo inesperado", _fake_request(), body=None)

    with pytest.raises(LLMResponseError):
        await adapter.generate(system="sys", messages=[])


@pytest.mark.asyncio
async def test_generate_tool_maps_rate_limit_error_to_llm_unavailable(adapter_and_mock):
    """RateLimitError en generate_tool tambien se mapea a LLMUnavailableError."""
    import anthropic

    adapter, mock_create, _ = adapter_and_mock
    mock_create.side_effect = anthropic.RateLimitError(
        "rate limit", response=_fake_http_response(429), body=None
    )

    with pytest.raises(LLMUnavailableError):
        await adapter.generate_tool(system="sys", messages=[], tools=[], tool_choice={})


@pytest.mark.asyncio
async def test_generate_tool_maps_timeout_error_to_llm_unavailable(adapter_and_mock):
    """APITimeoutError en generate_tool se mapea a LLMUnavailableError."""
    import anthropic

    adapter, mock_create, _ = adapter_and_mock
    mock_create.side_effect = anthropic.APITimeoutError(_fake_request())

    with pytest.raises(LLMUnavailableError):
        await adapter.generate_tool(system="sys", messages=[], tools=[], tool_choice={})


@pytest.mark.asyncio
async def test_generate_tool_maps_api_error_to_llm_response_error(adapter_and_mock):
    """APIError generico en generate_tool se mapea a LLMResponseError."""
    import anthropic

    adapter, mock_create, _ = adapter_and_mock
    mock_create.side_effect = anthropic.APIError("fallo inesperado", _fake_request(), body=None)

    with pytest.raises(LLMResponseError):
        await adapter.generate_tool(system="sys", messages=[], tools=[], tool_choice={})


# ===========================================================================
# Requirement: generate-with-usage-retorna-llm-result-con-tokens
# ===========================================================================


def _fake_response_with_usage(
    *blocks: Any, input_tokens: int = 10, output_tokens: int = 20
) -> SimpleNamespace:
    """Wrap blocks in a fake anthropic Messages response with usage info."""
    return SimpleNamespace(
        content=list(blocks),
        usage=SimpleNamespace(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_input_tokens=0,
        ),
    )


@pytest.mark.asyncio
async def test_generate_with_usage_returns_llm_result_with_text_and_tokens(adapter_and_mock):
    """generate_with_usage retorna LLMResult con texto concatenado, tokens y model."""
    from mobeats_kb.ports.llm_port import LLMResult

    adapter, mock_create, _ = adapter_and_mock
    mock_create.return_value = _fake_response_with_usage(
        _text_block("Hola "),
        _text_block("mundo"),
        input_tokens=150,
        output_tokens=42,
    )

    result = await adapter.generate_with_usage(
        system="sys",
        messages=[{"role": "user", "content": "q"}],
    )

    assert isinstance(result, LLMResult)
    assert result.text == "Hola mundo"
    assert result.input_tokens == 150
    assert result.output_tokens == 42
    assert result.model == "anthropic.claude-3-5-sonnet-20241022-v2:0"


@pytest.mark.asyncio
async def test_generate_with_usage_without_usage_returns_none_tokens(adapter_and_mock):
    """generate_with_usage con respuesta SIN usage → input/output_tokens en None."""
    from mobeats_kb.ports.llm_port import LLMResult

    adapter, mock_create, _ = adapter_and_mock
    # _fake_response() does NOT include a usage attribute
    mock_create.return_value = _fake_response(_text_block("sin uso"))

    result = await adapter.generate_with_usage(
        system="sys",
        messages=[{"role": "user", "content": "q"}],
    )

    assert isinstance(result, LLMResult)
    assert result.text == "sin uso"
    assert result.input_tokens is None
    assert result.output_tokens is None


@pytest.mark.asyncio
async def test_generate_with_usage_maps_rate_limit_error_to_llm_unavailable(adapter_and_mock):
    """RateLimitError en generate_with_usage se mapea a LLMUnavailableError."""
    import anthropic

    adapter, mock_create, _ = adapter_and_mock
    mock_create.side_effect = anthropic.RateLimitError(
        "rate limit", response=_fake_http_response(429), body=None
    )

    with pytest.raises(LLMUnavailableError):
        await adapter.generate_with_usage(system="sys", messages=[])


@pytest.mark.asyncio
async def test_generate_delegates_to_generate_with_usage(adapter_and_mock):
    """generate() delega a generate_with_usage() — una sola fuente de verdad."""
    from unittest.mock import AsyncMock

    from mobeats_kb.ports.llm_port import LLMResult

    adapter, _, _ = adapter_and_mock
    # Reemplazamos generate_with_usage con un mock para verificar la delegacion
    adapter.generate_with_usage = AsyncMock(
        return_value=LLMResult(text="delegado", model="m", input_tokens=5, output_tokens=3)
    )

    result = await adapter.generate(system="sys", messages=[{"role": "user", "content": "q"}])

    assert result == "delegado"
    adapter.generate_with_usage.assert_called_once_with(
        system="sys",
        messages=[{"role": "user", "content": "q"}],
        max_tokens=None,
        temperature=0.0,
    )


# ===========================================================================
# Requirement: stream-with-usage-entrega-texto-incremental-y-usage-al-final
# ===========================================================================


@pytest.mark.asyncio
async def test_bedrock_stream_with_usage_yields_deltas_then_result_with_usage(adapter_and_mock):
    """Native Bedrock stream: deltas in order, then the LLMResult with the final usage."""
    adapter, mock_create, _ = adapter_and_mock
    raw = FakeRawStream(
        text_events("Hola ", "mundo", input_tokens=120, output_tokens=8, cache_read_input_tokens=40)
    )
    adapter._client.messages.stream = fake_messages_stream(raw)

    items = [
        item
        async for item in adapter.stream_with_usage(
            system="sys", messages=[{"role": "user", "content": "q"}], max_tokens=99
        )
    ]

    assert items == [
        LLMDelta(text="Hola "),
        LLMDelta(text="mundo"),
        LLMResult(
            text="Hola mundo",
            model="anthropic.claude-3-5-sonnet-20241022-v2:0",
            input_tokens=120,
            output_tokens=8,
        ),
    ]
    kwargs = adapter._client.messages.stream.call_args.kwargs
    assert kwargs["model"] == "anthropic.claude-3-5-sonnet-20241022-v2:0"
    assert kwargs["system"] == [
        {"type": "text", "text": "sys", "cache_control": {"type": "ephemeral"}}
    ]
    assert kwargs["max_tokens"] == 99
    assert kwargs["temperature"] == 0.0
    mock_create.assert_not_called()
    assert raw.closed
