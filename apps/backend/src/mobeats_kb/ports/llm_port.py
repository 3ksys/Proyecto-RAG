"""LLMPort - abstract interface for language model completions.

Local/AWS: Claude API or Bedrock. Protocol: Claude Messages API.
"""

from __future__ import annotations

import abc
from collections.abc import AsyncIterator
from typing import Any


class LLMPort(abc.ABC):
    """Abstract interface for language model text generation."""

    @abc.abstractmethod
    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        """Generate a text completion."""
        ...

    @abc.abstractmethod
    async def stream(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
    ) -> AsyncIterator[str]:
        """Stream a text completion token by token."""
        ...

    @abc.abstractmethod
    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any,
    ) -> dict[str, Any]:
        """Generate a structured output via tool use.

        Returns the ``input`` dict of the first ``tool_use`` block in the
        response. Raises ``LLMResponseError`` (from
        ``infrastructure.adapters.llm.exceptions``) if the response contains
        no ``tool_use`` block.

        Used by: ``rag/nodes/query_analyzer`` and ``rag/nodes/validator``.
        The nodes depend on this PORT method (not on the concrete adapter),
        so it MUST be declared here in the ABC.
        """
        ...
