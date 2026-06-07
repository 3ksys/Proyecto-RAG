"""LLM adapter exception hierarchy — B5.1 (llm-generation).

These exceptions are INDEPENDENT of the anthropic SDK. The nodes of the RAG
graph and the use cases catch ``LLMError`` (or its subclasses) — they never
see ``anthropic.*`` exceptions, which are confined to this package.

Hierarchy:
    LLMError(Exception)                  # base
      LLMUnavailableError(LLMError)      # rate limit, timeout, network
      LLMResponseError(LLMError)         # invalid / unexpected response
"""

from __future__ import annotations


class LLMError(Exception):
    """Base exception for all LLM adapter failures."""


class LLMUnavailableError(LLMError):
    """The LLM service is temporarily unavailable.

    Raised on: ``anthropic.RateLimitError``, ``anthropic.APITimeoutError``,
    and other transient connection/availability failures.
    """


class LLMResponseError(LLMError):
    """The LLM returned an unexpected or invalid response.

    Raised on: ``anthropic.APIError`` (generic), or when a ``generate_tool``
    call returns a response with no ``tool_use`` block.
    """
