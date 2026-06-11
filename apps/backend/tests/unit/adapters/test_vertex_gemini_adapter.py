"""Unit tests for VertexGeminiAdapter (Gemini via Google Vertex AI / google-genai).

Strict TDD. Mocks the google-genai async client (no real Vertex, no network) and
the service-account credentials. Verifies the LLMPort contract: text generation,
function-calling structured output, the Anthropic→Gemini tool translation, and the
error mapping (transient APIError / httpx errors → LLMUnavailableError).
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from google.genai import errors as genai_errors

from mobeats_kb.infrastructure.adapters.llm.vertex_gemini_adapter import VertexGeminiAdapter
from mobeats_kb.ports.llm_port import LLMPort, LLMResponseError, LLMUnavailableError

_TOOL: dict[str, Any] = {
    "name": "analyze_query",
    "description": "Classify intent.",
    "input_schema": {
        "type": "object",
        "properties": {"intent": {"type": "string", "enum": ["query", "validate"]}},
        "required": ["intent"],
    },
}


class _FakeAPIError(genai_errors.APIError):
    """APIError subclass with a trivial init (the real one needs an httpx response)."""

    def __init__(self, code: int) -> None:
        self.code = code
        self.message = f"err {code}"

    def __str__(self) -> str:
        return self.message


def _adapter() -> VertexGeminiAdapter:
    """Build the adapter with genai.Client patched (no ADC / no network on init)."""
    with patch("mobeats_kb.infrastructure.adapters.llm.vertex_gemini_adapter.genai.Client"):
        return VertexGeminiAdapter(
            project_id="p", location="us-central1", model="gemini-2.5-flash", credentials_info=None
        )


def test_implements_llm_port() -> None:
    assert issubclass(VertexGeminiAdapter, LLMPort)


@pytest.mark.anyio
async def test_generate_returns_text_and_passes_system() -> None:
    a = _adapter()
    resp = MagicMock()
    resp.text = "hola mundo"
    resp.usage_metadata = None
    a._client.aio.models.generate_content = AsyncMock(return_value=resp)

    out = await a.generate(system="sys", messages=[{"role": "user", "content": "q"}])

    assert out == "hola mundo"
    cfg = a._client.aio.models.generate_content.call_args.kwargs["config"]
    assert cfg.system_instruction == "sys"
    assert cfg.temperature == 0.0


@pytest.mark.anyio
async def test_generate_maps_roles_to_contents() -> None:
    a = _adapter()
    resp = MagicMock()
    resp.text = "ok"
    resp.usage_metadata = None
    a._client.aio.models.generate_content = AsyncMock(return_value=resp)

    await a.generate(
        system="s",
        messages=[
            {"role": "user", "content": "u1"},
            {"role": "assistant", "content": "a1"},
        ],
    )
    contents = a._client.aio.models.generate_content.call_args.kwargs["contents"]
    assert [c.role for c in contents] == ["user", "model"]


@pytest.mark.anyio
async def test_generate_tool_returns_function_call_args() -> None:
    a = _adapter()
    fc = MagicMock()
    fc.args = {"intent": "query"}
    resp = MagicMock()
    resp.function_calls = [fc]
    a._client.aio.models.generate_content = AsyncMock(return_value=resp)

    out = await a.generate_tool(
        system="s",
        messages=[{"role": "user", "content": "q"}],
        tools=[_TOOL],
        tool_choice={"type": "tool", "name": "analyze_query"},
    )

    assert out == {"intent": "query"}


@pytest.mark.anyio
async def test_generate_tool_translates_schema_and_forces_function() -> None:
    a = _adapter()
    fc = MagicMock()
    fc.args = {"intent": "validate"}
    resp = MagicMock()
    resp.function_calls = [fc]
    a._client.aio.models.generate_content = AsyncMock(return_value=resp)

    await a.generate_tool(
        system="s",
        messages=[{"role": "user", "content": "q"}],
        tools=[_TOOL],
        tool_choice={"type": "tool", "name": "analyze_query"},
    )

    cfg = a._client.aio.models.generate_content.call_args.kwargs["config"]
    fd = cfg.tools[0].function_declarations[0]
    assert fd.name == "analyze_query"
    # Anthropic input_schema (JSON Schema) is passed verbatim to Gemini.
    assert fd.parameters_json_schema == _TOOL["input_schema"]
    # tool_choice {"type":"tool","name":X} → forced function calling.
    fcc = cfg.tool_config.function_calling_config
    assert fcc.allowed_function_names == ["analyze_query"]


@pytest.mark.anyio
async def test_generate_tool_no_function_call_raises_response_error() -> None:
    a = _adapter()
    resp = MagicMock()
    resp.function_calls = []
    resp.text = "no tool used"
    a._client.aio.models.generate_content = AsyncMock(return_value=resp)

    with pytest.raises(LLMResponseError):
        await a.generate_tool(
            system="s",
            messages=[{"role": "user", "content": "q"}],
            tools=[_TOOL],
            tool_choice={"type": "tool", "name": "analyze_query"},
        )


@pytest.mark.anyio
async def test_stream_yields_text_chunks() -> None:
    a = _adapter()

    async def _agen() -> Any:
        for t in ["foo", "bar"]:
            chunk = MagicMock()
            chunk.text = t
            yield chunk

    a._client.aio.models.generate_content_stream = AsyncMock(return_value=_agen())

    pieces = [p async for p in a.stream(system="s", messages=[{"role": "user", "content": "q"}])]
    assert pieces == ["foo", "bar"]


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (_FakeAPIError(429), LLMUnavailableError),
        (_FakeAPIError(503), LLMUnavailableError),
        (_FakeAPIError(500), LLMUnavailableError),
        (_FakeAPIError(400), LLMResponseError),
        (_FakeAPIError(404), LLMResponseError),
        (httpx.ConnectError("down"), LLMUnavailableError),
        (httpx.ReadTimeout("slow"), LLMUnavailableError),
        (ValueError("weird"), LLMResponseError),
    ],
)
def test_map_error(exc: Exception, expected: type[Exception]) -> None:
    assert isinstance(VertexGeminiAdapter._map_error(exc), expected)


@pytest.mark.anyio
async def test_generate_propagates_transient_as_unavailable() -> None:
    a = _adapter()
    a._client.aio.models.generate_content = AsyncMock(side_effect=_FakeAPIError(429))
    with pytest.raises(LLMUnavailableError):
        await a.generate(system="s", messages=[{"role": "user", "content": "q"}])
