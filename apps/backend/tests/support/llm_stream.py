"""A scripted stand-in for ``LLMPort.stream_with_usage`` in mock-based tests.

The generator node consumes ``stream_with_usage`` (an async iterator), which an
``AsyncMock(spec=LLMPort)`` cannot fake: its child for an async-generator method is a
plain ``MagicMock`` that iterates as EMPTY, so the node would see a stream with no
``LLMResult``. This helper returns a ``MagicMock`` -- so ``call_args``,
``assert_called_once()`` and friends keep working -- whose every call produces a
FRESH async generator following the port contract: the deltas, then the result.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Any
from unittest.mock import MagicMock

from mobeats_kb.ports.llm_port import LLMDelta, LLMResult


def scripted_stream(
    result: LLMResult,
    *,
    deltas: Sequence[str] | None = None,
    error: BaseException | None = None,
) -> MagicMock:
    """A ``stream_with_usage`` mock.

    Args:
        result: The closing ``LLMResult``.
        deltas: The text fragments yielded first; by default the whole
            ``result.text`` as one fragment (what the port's default does).
        error: If given, raised AFTER the deltas, instead of yielding ``result``
            (a provider failure in the middle of the stream).
    """
    fragments = list(deltas) if deltas is not None else ([result.text] if result.text else [])

    async def _stream(*_args: Any, **_kwargs: Any) -> AsyncIterator[LLMDelta | LLMResult]:
        for fragment in fragments:
            yield LLMDelta(text=fragment)
        if error is not None:
            raise error
        yield result

    return MagicMock(side_effect=_stream)
