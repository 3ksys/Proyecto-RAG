"""Fakes for the report and CLI tests of ``evaluate_answers``.

The runner's own tests keep their recording fakes (statements, GUC order); these are
the minimum to run whole datasets through the REAL runner without a database: a
session that does nothing, a tuning port, and a scripted use case patched in place of
``QueryKnowledgeUseCase``.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any
from unittest.mock import AsyncMock, patch

from mobeats_kb.application.use_cases.query_knowledge import Completed, Delta, Sources
from mobeats_kb.infrastructure.ops.evaluate_answers import runner as runner_module
from mobeats_kb.infrastructure.ops.evaluate_answers.runner import RunnerPorts
from mobeats_kb.ports.query_tuning_port import QueryTuning, QueryTuningPort


class _NullConn:
    async def execute(self, *_args: Any, **_kwargs: Any) -> Any:
        return None


class _NullSession:
    async def __aenter__(self) -> _NullSession:
        return self

    async def __aexit__(self, *_exc: Any) -> None:
        return None

    async def connection(self) -> _NullConn:
        return _NullConn()

    async def rollback(self) -> None:
        return None


@dataclass
class CountingSessionmaker:
    """Counts how many sessions were opened (a CLI guard must open none)."""

    opened: int = 0

    def __call__(self) -> _NullSession:
        self.opened += 1
        return _NullSession()


@dataclass
class FakeTuning(QueryTuningPort):
    tuning: QueryTuning = field(default_factory=QueryTuning)

    async def for_org(self, org_id: str) -> QueryTuning:
        return self.tuning


def fake_ports(
    sessionmaker: CountingSessionmaker | None = None, tuning: QueryTuning | None = None
) -> RunnerPorts:
    """Ports whose LLM/embedding/search are inert mocks: the scripted use case never
    calls them, and an accidental call would return a mock, not a crash."""
    llm = AsyncMock()
    return RunnerPorts(
        sessionmaker=sessionmaker or CountingSessionmaker(),  # type: ignore[arg-type]
        embedding=AsyncMock(),
        search=AsyncMock(),
        llm=llm,
        fast_llm=llm,
        tuning=FakeTuning(tuning or QueryTuning()),
    )


@dataclass
class ScriptedUseCase:
    """Stands in for ``QueryKnowledgeUseCase``. Per question: the answer
    (default ``"answer to {q}"``), the retrieved source urls (default
    ``["synthetic-a.md"]``) and the retrieval question (default: the question).
    ``fail_on`` raises for a question; ``constructed`` counts the constructions;
    ``streamed`` records the scope (org, collections, top_k) of every ``stream`` call."""

    answers: dict[str, str | None] = field(default_factory=dict)
    sources: dict[str, list[str]] = field(default_factory=dict)
    rewrites: dict[str, str] = field(default_factory=dict)
    fail_on: frozenset[str] = frozenset()
    constructed: int = 0
    streamed: list[dict[str, Any]] = field(default_factory=list)

    def factory(self, **_kwargs: Any) -> ScriptedUseCase:
        self.constructed += 1
        return self

    async def stream(
        self,
        *,
        question: str,
        collection_ids: Sequence[str],
        org_id: str,
        top_k: int = 10,
        history: Sequence[Any] = (),
    ) -> AsyncIterator[Any]:
        self.streamed.append(
            {"collection_ids": tuple(collection_ids), "org_id": org_id, "top_k": top_k}
        )
        if question in self.fail_on:
            raise RuntimeError(f"boom on {question}")
        answer = self.answers.get(question, f"answer to {question}")
        sources = [
            {"source_url": url, "chunk_index": 0, "text": f"text of {url}"}
            for url in self.sources.get(question, ["synthetic-a.md"])
        ]
        yield Sources(sources=sources)
        if answer:
            yield Delta(text=answer)
        yield Completed(
            {
                "answer": answer,
                "sources": sources,
                "source_collection_ids": ("server-only-collection",),
                "confidence": 0.5,
                "usage": {
                    "input_tokens": 5,
                    "output_tokens": 3,
                    "cost_usd": 0.001,
                    "model": "fake-generator",
                },
                "retrieval_question": self.rewrites.get(question, question),
            }
        )


@contextmanager
def scripted_use_case(fake: ScriptedUseCase | None = None) -> Iterator[ScriptedUseCase]:
    """Patch the runner's ``QueryKnowledgeUseCase`` with ``fake`` for the block."""
    fake = fake or ScriptedUseCase()
    with patch.object(runner_module, "QueryKnowledgeUseCase", fake.factory):
        yield fake
