"""VertexGeminiAdapter — implements LLMPort via Google Vertex AI Gemini (google-genai).

Confinement rule (import-linter): ``google.genai`` / ``google.oauth2`` are ONLY
imported here, inside ``infrastructure/adapters/llm/``. No other layer (domain,
application, ports, rag/) may import a vendor SDK.

This is a third LLMPort implementation alongside ClaudeAdapter (Anthropic direct)
and OllamaLLMAdapter (local). It targets Gemini models served through Vertex AI,
authenticated with a GCP service account (billing goes through GCP — no Anthropic
account/credits needed).

Method mapping (Anthropic-shaped port → Gemini):
- ``generate()``     → ``models.generate_content`` → ``response.text``.
- ``stream()``       → ``models.generate_content_stream`` → yield each chunk.text.
- ``generate_tool()``→ Gemini function calling. The Anthropic tool ``input_schema``
  is JSON Schema, passed verbatim to ``FunctionDeclaration.parameters_json_schema``.
  ``tool_choice={"type":"tool","name":X}`` is mapped to function-calling mode=ANY
  with ``allowed_function_names=[X]`` (forces the model to call that function).
  Returns the ``.args`` dict of the first function call; raises ``LLMResponseError``
  if no function call is present.

Error mapping (fail-explicit, never fail-open):
    APIError with code in {408,429,500,502,503,504} → LLMUnavailableError
    other APIError                                  → LLMResponseError
    httpx timeout / connection errors               → LLMUnavailableError
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from typing import Any

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from google.oauth2 import service_account
from opentelemetry import trace

from mobeats_kb.ports.llm_port import LLMPort, LLMResponseError, LLMUnavailableError

_TRACER_NAME = "mobeats_kb.llm.vertex_gemini"
_SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]
# HTTP status codes that mean "retry later / transient" → LLMUnavailableError.
_TRANSIENT_CODES = frozenset({408, 429, 500, 502, 503, 504})


class VertexGeminiAdapter(LLMPort):
    """Google Vertex AI Gemini adapter for the LLMPort ABC.

    Args:
        project_id: GCP project id (e.g. "atlantic-dev-465423").
        location: Vertex region (e.g. "us-central1").
        model: Gemini model id (e.g. "gemini-2.5-flash", "gemini-3-flash-preview").
        max_tokens: Default maximum output tokens.
        credentials_info: Parsed service-account JSON dict. When None, the client
            falls back to Application Default Credentials (ADC).
        timeout_s: Per-request HTTP timeout in seconds.
    """

    def __init__(
        self,
        *,
        project_id: str,
        location: str,
        model: str = "gemini-2.5-flash",
        max_tokens: int = 2048,
        credentials_info: dict[str, Any] | None = None,
        timeout_s: float = 120.0,
    ) -> None:
        credentials = None
        if credentials_info is not None:
            credentials = service_account.Credentials.from_service_account_info(  # type: ignore[no-untyped-call]
                credentials_info, scopes=_SCOPES
            )
        # google-genai HttpOptions.timeout is in MILLISECONDS.
        http_options = types.HttpOptions(timeout=int(timeout_s * 1000))
        self._client = genai.Client(
            vertexai=True,
            project=project_id,
            location=location,
            credentials=credentials,
            http_options=http_options,
        )
        self._model = model
        self._max_tokens = max_tokens

    # ---------------------------------------------------------------------- #
    # Internal helpers                                                         #
    # ---------------------------------------------------------------------- #

    @staticmethod
    def _to_contents(messages: list[dict[str, str]]) -> list[types.Content]:
        """Map [{role, content}] → Gemini Content list. assistant→model, else→user."""
        contents: list[types.Content] = []
        for m in messages:
            role = "model" if m.get("role") == "assistant" else "user"
            contents.append(
                types.Content(role=role, parts=[types.Part.from_text(text=m["content"])])
            )
        return contents

    @staticmethod
    def _map_error(exc: Exception) -> Exception:
        """Translate a vendor exception into the port's error contract."""
        if isinstance(exc, genai_errors.APIError):
            code = getattr(exc, "code", None)
            if code in _TRANSIENT_CODES:
                return LLMUnavailableError(str(exc))
            return LLMResponseError(str(exc))
        if isinstance(
            exc, (httpx.TimeoutException, httpx.ConnectError, httpx.TransportError)
        ):
            return LLMUnavailableError(str(exc))
        return LLMResponseError(str(exc))

    # ---------------------------------------------------------------------- #
    # LLMPort surface                                                          #
    # ---------------------------------------------------------------------- #

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> str:
        """Generate a text completion; returns the concatenated response text."""
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("llm.generate") as span:
            span.set_attribute("llm.model", self._model)
            t0 = time.perf_counter()
            config = types.GenerateContentConfig(
                system_instruction=system,
                temperature=temperature,
                max_output_tokens=max_tokens if max_tokens is not None else self._max_tokens,
            )
            try:
                resp = await self._client.aio.models.generate_content(
                    model=self._model,
                    contents=self._to_contents(messages),  # type: ignore[arg-type]
                    config=config,
                )
            except Exception as exc:
                span.record_exception(exc)
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
                raise self._map_error(exc) from exc
            usage = getattr(resp, "usage_metadata", None)
            if usage is not None:
                span.set_attribute("llm.input_tokens", getattr(usage, "prompt_token_count", 0) or 0)
                span.set_attribute(
                    "llm.output_tokens", getattr(usage, "candidates_token_count", 0) or 0
                )
            span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
            return resp.text or ""

    async def stream(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
    ) -> AsyncIterator[str]:
        """Stream a text completion chunk by chunk."""
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("llm.generate") as span:
            span.set_attribute("llm.model", self._model)
            t0 = time.perf_counter()
            config = types.GenerateContentConfig(
                system_instruction=system,
                max_output_tokens=max_tokens,
            )
            try:
                stream = await self._client.aio.models.generate_content_stream(
                    model=self._model,
                    contents=self._to_contents(messages),  # type: ignore[arg-type]
                    config=config,
                )
                async for chunk in stream:
                    if chunk.text:
                        yield chunk.text
            except Exception as exc:
                span.record_exception(exc)
                raise self._map_error(exc) from exc
            finally:
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any,
    ) -> dict[str, Any]:
        """Generate structured output via Gemini function calling.

        Returns the ``.args`` dict of the first function call in the response.
        Raises ``LLMResponseError`` if the response contains no function call.
        """
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("llm.generate") as span:
            span.set_attribute("llm.model", self._model)
            t0 = time.perf_counter()

            # Anthropic tool dicts → Gemini FunctionDeclarations. input_schema is
            # JSON Schema → passed verbatim via parameters_json_schema.
            declarations = [
                types.FunctionDeclaration(
                    name=t["name"],
                    description=t.get("description", ""),
                    parameters_json_schema=t["input_schema"],
                )
                for t in tools
            ]
            # tool_choice {"type":"tool","name":X} → force that function (mode=ANY).
            allowed: list[str] | None = None
            if isinstance(tool_choice, dict) and tool_choice.get("name"):
                allowed = [tool_choice["name"]]
            tool_config = types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(
                    mode=types.FunctionCallingConfigMode.ANY,
                    allowed_function_names=allowed,
                )
            )
            config = types.GenerateContentConfig(
                system_instruction=system,
                temperature=0.0,
                max_output_tokens=self._max_tokens,
                tools=[types.Tool(function_declarations=declarations)],
                tool_config=tool_config,
            )
            try:
                resp = await self._client.aio.models.generate_content(
                    model=self._model,
                    contents=self._to_contents(messages),  # type: ignore[arg-type]
                    config=config,
                )
            except Exception as exc:
                span.record_exception(exc)
                span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)
                raise self._map_error(exc) from exc

            span.set_attribute("llm.latency_ms", (time.perf_counter() - t0) * 1000)

            function_calls = resp.function_calls
            if function_calls:
                # .args is a dict-like of the structured output.
                return dict(function_calls[0].args or {})

            raise LLMResponseError(
                "generate_tool: no function_call in Gemini response. "
                f"Got text: {(resp.text or '')[:120]!r}"
            )
