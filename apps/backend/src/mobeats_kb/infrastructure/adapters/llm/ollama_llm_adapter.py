"""OllamaLLMAdapter — implements LLMPort via the Ollama ``/api/chat`` HTTP API.

A FREE, LOCAL alternative to :class:`ClaudeAdapter` — no API key, no billing.
Selected at the composition root when ``settings.llm_provider == "ollama"``.
Reuses the in-cluster Ollama that already serves embeddings (a chat/instruct
model must be pulled separately, e.g. ``ollama pull qwen2.5``).

``httpx`` is imported ONLY inside ``infrastructure/adapters/`` (import-linter
barrier — same rule as :class:`OllamaEmbeddingAdapter`). NO vendor LLM SDK is used.

Method mapping (Ollama ``/api/chat``):
  - ``generate()``      → POST ``/api/chat`` (``stream=false``) → ``message.content``.
  - ``stream()``        → POST ``/api/chat`` (``stream=true``)  → yield ``message.content`` deltas.
  - ``generate_tool()`` → POST ``/api/chat`` with ``format=<tool input_schema>``
        (Ollama **structured outputs**, ≥0.5) → parse ``message.content`` as JSON →
        return the dict. This is the structured-output equivalent of Anthropic's
        ``tool_use`` ``.input``: it does NOT rely on the model's native tool-calling
        (weak in small local models), only on JSON-schema-constrained decoding,
        which instruct models follow reliably. The single tool named by
        ``tool_choice`` (or ``tools[0]``) supplies the schema.

Error mapping (fail-explicit, never fail-open — mirrors :class:`ClaudeAdapter`):
  - httpx timeout                → ``LLMUnavailableError`` (transient)
  - httpx connect/transport      → ``LLMUnavailableError`` (transient)
  - HTTP ≥ 400 / non-JSON / missing field / non-dict tool output → ``LLMResponseError``
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx
from opentelemetry import trace

from mobeats_kb.ports.llm_port import LLMPort, LLMResponseError, LLMUnavailableError

_TRACER_NAME = "mobeats_kb.llm.ollama"


class OllamaLLMAdapter(LLMPort):
    """Ollama ``/api/chat`` adapter for the :class:`LLMPort` ABC.

    Args:
        base_url: Base URL of the Ollama server (e.g. ``http://mobeats-kb-ollama:11434``).
        model: Chat/instruct model name (default ``"qwen2.5"``). Must be pulled in Ollama.
        max_tokens: Default ``num_predict`` cap for responses (default 2048).
        timeout_s: HTTP timeout in seconds. Generous default (300s) because local
            CPU inference is slow — a cold first token can take tens of seconds.
        http_client: Optional injected ``httpx.AsyncClient`` (tests inject the
            pytest-httpx transport). If ``None``, a fresh client is created per call.
    """

    def __init__(
        self,
        *,
        base_url: str,
        model: str = "qwen2.5",
        max_tokens: int = 2048,
        timeout_s: float = 300.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._max_tokens = max_tokens
        self._timeout_s = timeout_s
        self._http_client = http_client

    # ---------------------------------------------------------------------- #
    # LLMPort                                                                  #
    # ---------------------------------------------------------------------- #

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> str:
        """Generate a plain-text completion via ``/api/chat`` (stream=false)."""
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("llm.generate") as span:
            span.set_attribute("llm.model", self._model)
            t0 = time.perf_counter()
            body: dict[str, Any] = {
                "model": self._model,
                "messages": self._messages_with_system(system, messages),
                "stream": False,
                "options": {
                    "temperature": temperature,
                    "num_predict": max_tokens if max_tokens is not None else self._max_tokens,
                },
            }
            data = await self._post_chat(body)
            self._set_usage_attrs(span, data, t0)
            return self._extract_content(data)

    async def stream(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
    ) -> AsyncIterator[str]:
        """Stream a completion token by token via ``/api/chat`` (stream=true, NDJSON)."""
        url = f"{self._base_url}/api/chat"
        body: dict[str, Any] = {
            "model": self._model,
            "messages": self._messages_with_system(system, messages),
            "stream": True,
            "options": {"num_predict": max_tokens},
        }
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("llm.generate") as span:
            span.set_attribute("llm.model", self._model)
            t0 = time.perf_counter()
            client = self._http_client if self._http_client is not None else httpx.AsyncClient()
            owns_client = self._http_client is None
            try:
                async with client.stream(
                    "POST", url, json=body, timeout=httpx.Timeout(self._timeout_s)
                ) as resp:
                    if resp.status_code >= 400:
                        raw = await resp.aread()
                        raise LLMResponseError(
                            f"Ollama returned HTTP {resp.status_code}: "
                            f"{raw.decode('utf-8', 'replace')[:200]}"
                        )
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            chunk = json.loads(line)
                        except (json.JSONDecodeError, ValueError):
                            continue
                        msg = chunk.get("message")
                        if isinstance(msg, dict):
                            piece = msg.get("content")
                            if piece:
                                yield piece
            except httpx.TimeoutException as exc:
                raise LLMUnavailableError(
                    f"Ollama did not respond within {self._timeout_s}s: {exc}"
                ) from exc
            except httpx.TransportError as exc:
                raise LLMUnavailableError(
                    f"Network error communicating with Ollama: {exc}"
                ) from exc
            finally:
                if owns_client:
                    await client.aclose()
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any,
    ) -> dict[str, Any]:
        """Generate structured output via Ollama JSON-schema-constrained decoding.

        Returns the JSON object produced under the chosen tool's ``input_schema``
        — the structured-output equivalent of Anthropic's ``tool_use`` ``.input``.
        Raises ``LLMResponseError`` if the content is not a JSON object.
        """
        schema = self._schema_for(tools, tool_choice)
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("llm.generate") as span:
            span.set_attribute("llm.model", self._model)
            t0 = time.perf_counter()
            body: dict[str, Any] = {
                "model": self._model,
                "messages": self._messages_with_system(system, messages),
                "stream": False,
                "format": schema,  # Ollama structured outputs: constrain to this JSON schema
                "options": {"temperature": 0.0, "num_predict": self._max_tokens},
            }
            data = await self._post_chat(body)
            self._set_usage_attrs(span, data, t0)
            content = self._extract_content(data)
            try:
                parsed: Any = json.loads(content)
            except (json.JSONDecodeError, ValueError) as exc:
                raise LLMResponseError(
                    f"generate_tool: response content is not valid JSON: {exc}"
                ) from exc
            if not isinstance(parsed, dict):
                raise LLMResponseError(
                    f"generate_tool: expected a JSON object, got {type(parsed).__name__}"
                )
            return parsed

    # ---------------------------------------------------------------------- #
    # Internal                                                                 #
    # ---------------------------------------------------------------------- #

    @staticmethod
    def _messages_with_system(system: str, messages: list[dict[str, str]]) -> list[dict[str, str]]:
        """Prepend the system prompt as a ``role=system`` message (Ollama convention)."""
        out: list[dict[str, str]] = []
        if system:
            out.append({"role": "system", "content": system})
        out.extend(messages)
        return out

    @staticmethod
    def _schema_for(tools: list[dict[str, Any]], tool_choice: Any) -> dict[str, Any]:
        """Resolve the JSON schema to constrain output: the tool named by tool_choice."""
        if not tools:
            raise LLMResponseError("generate_tool: no tools provided")
        chosen: dict[str, Any] | None = None
        if isinstance(tool_choice, dict) and tool_choice.get("type") == "tool":
            name = tool_choice.get("name")
            chosen = next((t for t in tools if t.get("name") == name), None)
        if chosen is None:
            chosen = tools[0]
        schema = chosen.get("input_schema")
        if not isinstance(schema, dict):
            raise LLMResponseError(
                f"generate_tool: tool {chosen.get('name')!r} has no dict 'input_schema'"
            )
        return schema

    async def _post_chat(self, body: dict[str, Any]) -> dict[str, Any]:
        """POST ``/api/chat`` (non-stream); map httpx errors to LLMPort exceptions."""
        url = f"{self._base_url}/api/chat"
        timeout = httpx.Timeout(self._timeout_s)
        try:
            if self._http_client is not None:
                resp = await self._http_client.post(url, json=body, timeout=timeout)
            else:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(url, json=body, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise LLMUnavailableError(
                f"Ollama did not respond within {self._timeout_s}s: {exc}"
            ) from exc
        except httpx.TransportError as exc:  # ConnectError + other network errors
            raise LLMUnavailableError(
                f"Network error communicating with Ollama at {self._base_url}: {exc}"
            ) from exc

        if resp.status_code >= 400:
            raise LLMResponseError(f"Ollama returned HTTP {resp.status_code}: {resp.text[:200]}")
        try:
            data: dict[str, Any] = resp.json()
        except (json.JSONDecodeError, ValueError) as exc:
            raise LLMResponseError(f"Ollama response is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise LLMResponseError(
                f"Ollama response is not a JSON object, got {type(data).__name__}"
            )
        return data

    @staticmethod
    def _extract_content(data: dict[str, Any]) -> str:
        """Pull ``message.content`` from a ``/api/chat`` response or raise LLMResponseError."""
        msg = data.get("message")
        if not isinstance(msg, dict) or "content" not in msg:
            raise LLMResponseError(
                f"Ollama response missing 'message.content'. Got keys: {list(data.keys())}"
            )
        content = msg["content"]
        if not isinstance(content, str):
            raise LLMResponseError(
                f"Ollama 'message.content' is not a string, got {type(content).__name__}"
            )
        return content

    @staticmethod
    def _set_usage_attrs(span: Any, data: dict[str, Any], t0: float) -> None:
        """Set llm.* span attributes from Ollama's token counters (best-effort)."""
        prompt_tokens = data.get("prompt_eval_count")
        output_tokens = data.get("eval_count")
        if isinstance(prompt_tokens, int):
            span.set_attribute("llm.input_tokens", prompt_tokens)
        if isinstance(output_tokens, int):
            span.set_attribute("llm.output_tokens", output_tokens)
        span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
