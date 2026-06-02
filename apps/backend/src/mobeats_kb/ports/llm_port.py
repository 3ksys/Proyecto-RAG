"""LLMPort - abstract interface for language model completions.

Local/AWS: Claude API or Bedrock. Protocol: Claude Messages API.
"""

from __future__ import annotations

import abc
from collections.abc import AsyncIterator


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
