"""Unit tests for OllamaLLMAdapter (free local LLM via Ollama /api/chat).

Strict TDD. Mocks Ollama via pytest-httpx (no real Ollama, no network).
Mirrors the OllamaEmbeddingAdapter test style (@pytest.mark.anyio + httpx_mock).
"""

from __future__ import annotations

import json

import httpx
import pytest
from pytest_httpx import HTTPXMock

from mobeats_kb.infrastructure.adapters.llm.ollama_llm_adapter import OllamaLLMAdapter
from mobeats_kb.ports.llm_port import LLMPort, LLMResponseError, LLMUnavailableError

_BASE_URL = "http://fake-ollama:11434"
_CHAT_URL = f"{_BASE_URL}/api/chat"
_MODEL = "qwen2.5"

_TOOL: dict = {
    "name": "analyze_query",
    "description": "Classify intent.",
    "input_schema": {
        "type": "object",
        "properties": {"intent": {"type": "string", "enum": ["query", "validate"]}},
        "required": ["intent"],
    },
}


def _adapter() -> OllamaLLMAdapter:
    return OllamaLLMAdapter(base_url=_BASE_URL, model=_MODEL, timeout_s=5.0)


def test_implements_llm_port() -> None:
    assert issubclass(OllamaLLMAdapter, LLMPort)


@pytest.mark.anyio
async def test_generate_returns_content_and_sends_system(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="POST",
        url=_CHAT_URL,
        json={
            "message": {"role": "assistant", "content": "hola mundo"},
            "prompt_eval_count": 12,
            "eval_count": 3,
            "done": True,
        },
    )
    out = await _adapter().generate(system="sys", messages=[{"role": "user", "content": "q"}])
    assert out == "hola mundo"

    body = json.loads(httpx_mock.get_request().content)  # type: ignore[union-attr]
    assert body["stream"] is False
    assert body["model"] == _MODEL
    assert body["messages"][0] == {"role": "system", "content": "sys"}
    assert body["messages"][1] == {"role": "user", "content": "q"}


@pytest.mark.anyio
async def test_generate_tool_uses_schema_and_parses_json(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="POST",
        url=_CHAT_URL,
        json={
            "message": {
                "role": "assistant",
                "content": json.dumps({"intent": "query", "filters": {}}),
            },
            "done": True,
        },
    )
    result = await _adapter().generate_tool(
        system="s",
        messages=[{"role": "user", "content": "q"}],
        tools=[_TOOL],
        tool_choice={"type": "tool", "name": "analyze_query"},
    )
    assert result == {"intent": "query", "filters": {}}

    body = json.loads(httpx_mock.get_request().content)  # type: ignore[union-attr]
    assert body["format"] == _TOOL["input_schema"]  # structured output constraint
    assert body["stream"] is False


@pytest.mark.anyio
async def test_generate_tool_raises_when_the_output_is_truncated(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="POST",
        url=_CHAT_URL,
        json={
            "message": {"content": json.dumps({"clients": []})},
            "done": True,
            "done_reason": "length",
        },
    )
    with pytest.raises(LLMResponseError, match="truncated at max_tokens"):
        await _adapter().generate_tool(
            system="s",
            messages=[{"role": "user", "content": "q"}],
            tools=[_TOOL],
            tool_choice={"type": "tool", "name": "analyze_query"},
        )


@pytest.mark.anyio
async def test_generate_tool_invalid_json_raises(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="POST", url=_CHAT_URL, json={"message": {"content": "not json {"}, "done": True}
    )
    with pytest.raises(LLMResponseError):
        await _adapter().generate_tool(
            system="s",
            messages=[{"role": "user", "content": "q"}],
            tools=[_TOOL],
            tool_choice={"type": "tool", "name": "analyze_query"},
        )


@pytest.mark.anyio
async def test_generate_tool_non_object_raises(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        method="POST",
        url=_CHAT_URL,
        json={"message": {"content": json.dumps([1, 2, 3])}, "done": True},
    )
    with pytest.raises(LLMResponseError):
        await _adapter().generate_tool(
            system="s",
            messages=[{"role": "user", "content": "q"}],
            tools=[_TOOL],
            tool_choice="auto",
        )


@pytest.mark.anyio
async def test_generate_tool_missing_schema_raises() -> None:
    # Schema resolution fails BEFORE any HTTP call → no httpx_mock needed.
    with pytest.raises(LLMResponseError):
        await _adapter().generate_tool(
            system="s",
            messages=[{"role": "user", "content": "q"}],
            tools=[{"name": "x", "description": "y"}],
            tool_choice="auto",
        )


@pytest.mark.anyio
async def test_missing_message_content_raises(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="POST", url=_CHAT_URL, json={"done": True})
    with pytest.raises(LLMResponseError):
        await _adapter().generate(system="s", messages=[{"role": "user", "content": "q"}])


@pytest.mark.anyio
async def test_http_500_raises_response_error(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(method="POST", url=_CHAT_URL, status_code=500, text="boom")
    with pytest.raises(LLMResponseError):
        await _adapter().generate(system="s", messages=[{"role": "user", "content": "q"}])


@pytest.mark.anyio
async def test_timeout_raises_unavailable(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_exception(httpx.ReadTimeout("timed out"))
    with pytest.raises(LLMUnavailableError):
        await _adapter().generate(system="s", messages=[{"role": "user", "content": "q"}])


@pytest.mark.anyio
async def test_connect_error_raises_unavailable(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_exception(httpx.ConnectError("connection refused"))
    with pytest.raises(LLMUnavailableError):
        await _adapter().generate(system="s", messages=[{"role": "user", "content": "q"}])
