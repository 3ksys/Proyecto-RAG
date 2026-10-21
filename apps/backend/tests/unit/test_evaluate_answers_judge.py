"""Tests for the optional LLM judge of the answer evaluation (``evaluate_answers.judge``).

Spec: rag-evaluation §metricas-juzgadas-por-llm-opcionales.

The judge scores through ``LLMPort.generate_tool`` (structured output). A score that
is missing, not a number or outside [0, 1] is a ``judge_error`` on that turn -- never
rounded into range. The judge's model defaults to the PRIMARY model, and the report
flags when that coincides with the generating one (self-grading).
"""

from __future__ import annotations

import io
from types import SimpleNamespace
from typing import Any

import pytest

from mobeats_kb.infrastructure.ops.evaluate_answers.dataset import EvalTurn
from mobeats_kb.infrastructure.ops.evaluate_answers.judge import (
    ANSWER_CORRECTNESS,
    ANSWER_RELEVANCE,
    FAITHFULNESS,
    Judge,
    build_judge,
    judge_result,
    resolve_model_ids,
)
from mobeats_kb.infrastructure.ops.evaluate_answers.runner import (
    CaseOutcome,
    EvaluationResult,
    RunOutcome,
    TurnOutcome,
)
from mobeats_kb.ports.llm_port import LLMResponseError
from mobeats_kb.ports.query_tuning_port import QueryTuning


class _ScriptedJudgeLLM:
    """Records every ``generate_tool`` call; answers ``replies`` in order (or one
    reply for all). Every other LLM method is absent on purpose."""

    def __init__(self, *replies: Any) -> None:
        self._replies = list(replies)
        self.calls: list[dict[str, Any]] = []

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any,
    ) -> dict[str, Any]:
        self.calls.append(
            {"system": system, "messages": messages, "tools": tools, "tool_choice": tool_choice}
        )
        reply = self._replies.pop(0) if len(self._replies) > 1 else self._replies[0]
        if isinstance(reply, Exception):
            raise reply
        return dict(reply)

    def prompt(self, index: int) -> str:
        call = self.calls[index]
        return call["system"] + "\n" + "\n".join(m["content"] for m in call["messages"])


class _ExplodingLLM:
    async def generate_tool(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        raise AssertionError("the judge was invoked")


def _turn(
    *,
    question: str = "How do I register?",
    answer: str | None = "You register at the front desk [source: synthetic-a.md].",
    texts: tuple[tuple[str, str], ...] = (("synthetic-a.md", "Registration is at the desk."),),
    reference: str | None = None,
    error: str | None = None,
) -> TurnOutcome:
    return TurnOutcome(
        turn=EvalTurn(
            question=question,
            expected_sources=("synthetic-a.md",),
            reference_answer=reference,
        ),
        answer=answer,
        sources=tuple({"source_url": url, "chunk_index": 0, "text": text} for url, text in texts),
        retrieval_question=question,
        error=error,
    )


def _result(*turns: TurnOutcome) -> EvaluationResult:
    return EvaluationResult(
        tuning=QueryTuning(),
        runs=(RunOutcome(run_index=0, cases=(CaseOutcome(case_id="a", turns=turns),)),),
    )


# ---------------------------------------------------------------------------
# What the judge sees, and through which method
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_judge_scores_faithfulness_against_the_retrieved_source_texts() -> None:
    llm = _ScriptedJudgeLLM({"score": 0.9})
    turn = _turn(
        texts=(
            ("synthetic-a.md", "FRAGMENT-ALPHA: registration happens at the front desk."),
            ("synthetic-b.md", "FRAGMENT-BETA: bring an id."),
        )
    )

    scores = await Judge(llm).score_turn(turn)  # type: ignore[arg-type]

    assert scores is not None and scores.error is None
    assert scores.scores[FAITHFULNESS] == pytest.approx(0.9)
    assert scores.scores[ANSWER_RELEVANCE] == pytest.approx(0.9)
    # No reference answer: correctness is not asked for.
    assert scores.scores[ANSWER_CORRECTNESS] is None
    assert len(llm.calls) == 2, "faithfulness and relevance, one structured call each"
    faithfulness_prompt = llm.prompt(0)
    assert "FRAGMENT-ALPHA" in faithfulness_prompt and "FRAGMENT-BETA" in faithfulness_prompt
    assert turn.answer is not None and turn.answer in faithfulness_prompt
    # Structured output: a forced tool call, and the score is read from its input.
    for call in llm.calls:
        (tool,) = call["tools"]
        assert call["tool_choice"] == {"type": "tool", "name": tool["name"]}
        assert "score" in tool["input_schema"]["properties"]
    # Relevance judges the answer against the QUESTION, not the sources.
    relevance_prompt = llm.prompt(1)
    assert "How do I register?" in relevance_prompt
    assert "FRAGMENT-ALPHA" not in relevance_prompt


@pytest.mark.asyncio
async def test_judge_asks_correctness_only_with_a_reference_and_faithfulness_only_with_sources() -> (
    None
):
    llm = _ScriptedJudgeLLM({"score": 0.4}, {"score": 0.6}, {"score": 0.8})
    with_reference = _turn(reference="REFERENCE-ANSWER-TEXT")

    scores = await Judge(llm).score_turn(with_reference)  # type: ignore[arg-type]

    assert scores is not None
    assert scores.scores == {
        FAITHFULNESS: pytest.approx(0.4),
        ANSWER_RELEVANCE: pytest.approx(0.6),
        ANSWER_CORRECTNESS: pytest.approx(0.8),
    }
    assert "REFERENCE-ANSWER-TEXT" in llm.prompt(2)

    no_sources = _ScriptedJudgeLLM({"score": 0.7})
    scores = await Judge(no_sources).score_turn(_turn(texts=()))  # type: ignore[arg-type]
    assert scores is not None
    assert scores.scores[FAITHFULNESS] is None, "null when nothing was retrieved"
    assert scores.scores[ANSWER_RELEVANCE] == pytest.approx(0.7)
    assert len(no_sources.calls) == 1


@pytest.mark.asyncio
async def test_a_turn_without_an_answer_or_with_an_error_is_not_judged() -> None:
    llm = _ExplodingLLM()
    judge = Judge(llm)  # type: ignore[arg-type]

    assert await judge.score_turn(_turn(answer=None)) is None
    assert await judge.score_turn(_turn(answer="   ")) is None
    assert await judge.score_turn(_turn(error="RuntimeError: boom")) is None


# ---------------------------------------------------------------------------
# Invalid output: recorded, never rounded into range
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reply",
    [
        {"score": 1.4},
        {"score": -0.1},
        {},
        {"score": "0.9"},
        {"score": True},
        {"score": float("nan")},
        LLMResponseError("no tool_use block"),
    ],
    ids=["above-1", "below-0", "missing", "string", "bool", "nan", "raises"],
)
async def test_invalid_judge_output_is_recorded_as_a_judge_error(reply: Any) -> None:
    # Relevance is valid, faithfulness is not: only the invalid metric is lost.
    llm = _ScriptedJudgeLLM(reply, {"score": 0.5})

    scores = await Judge(llm).score_turn(_turn())  # type: ignore[arg-type]

    assert scores is not None
    assert scores.scores[FAITHFULNESS] is None, "an invalid score is never clamped or kept"
    assert scores.scores[ANSWER_RELEVANCE] == pytest.approx(0.5)
    assert scores.error is not None and FAITHFULNESS in scores.error
    assert ANSWER_RELEVANCE not in scores.error


@pytest.mark.asyncio
async def test_the_judge_accepts_the_exact_bounds_of_the_range() -> None:
    llm = _ScriptedJudgeLLM({"score": 0}, {"score": 1})

    scores = await Judge(llm).score_turn(_turn())  # type: ignore[arg-type]

    assert scores is not None and scores.error is None
    assert scores.scores[FAITHFULNESS] == 0.0
    assert scores.scores[ANSWER_RELEVANCE] == 1.0


# ---------------------------------------------------------------------------
# Model selection: primary by default, self-grading flagged
# ---------------------------------------------------------------------------


def _bedrock(fast: str | None) -> SimpleNamespace:
    return SimpleNamespace(
        llm_provider="bedrock",
        bedrock_model_id="primary-P",
        bedrock_fast_model_id=fast,
        llm_model="claude-sonnet-x",
        ollama_chat_model="qwen-x",
        gcp_model_id="gemini-x",
        embedding_provider="bedrock",
        bedrock_embedding_model="cohere-embed-x",
        embedding_model="bge-m3",
    )


def test_judge_model_defaults_to_the_primary_model_and_flags_self_grading() -> None:
    split = resolve_model_ids(_bedrock(fast="fast-F"))
    assert split.judge == "primary-P"
    assert split.generator == "fast-F"
    assert split.judge_is_generator_model is False

    unsplit = resolve_model_ids(_bedrock(fast=None))
    assert unsplit.judge == unsplit.generator == "primary-P"
    assert unsplit.judge_is_generator_model is True

    # The fast split is bedrock-only: any other provider never splits.
    claude = resolve_model_ids(
        SimpleNamespace(**{**vars(_bedrock("fast-F")), "llm_provider": "claude"})
    )
    assert claude.judge == claude.generator == "claude-sonnet-x"
    assert claude.judge_is_generator_model is True

    # Building the judge warns on stderr only when it grades its own model.
    warn = io.StringIO()
    _judge, ids = build_judge(_bedrock(fast="fast-F"), _ExplodingLLM(), warn=warn)  # type: ignore[arg-type]
    assert ids.judge_is_generator_model is False and warn.getvalue() == ""
    warn = io.StringIO()
    _judge, ids = build_judge(_bedrock(fast=None), _ExplodingLLM(), warn=warn)  # type: ignore[arg-type]
    assert ids.judge_is_generator_model is True
    assert "primary-P" in warn.getvalue() and "self" in warn.getvalue().lower()


def test_embedding_model_id_follows_the_embedding_provider() -> None:
    assert resolve_model_ids(_bedrock(fast=None)).embedding == "cohere-embed-x"
    ollama = SimpleNamespace(**{**vars(_bedrock(None)), "embedding_provider": "ollama"})
    assert resolve_model_ids(ollama).embedding == "bge-m3"


# ---------------------------------------------------------------------------
# Over a whole result; and --no-judge makes no call at all
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_judge_result_scores_every_answered_turn_by_its_position() -> None:
    llm = _ScriptedJudgeLLM({"score": 0.75})
    result = _result(_turn(), _turn(answer=None), _turn(error="RuntimeError: x"))

    judgements = await judge_result(result, Judge(llm))  # type: ignore[arg-type]

    assert set(judgements) == {(0, 0, 0), (0, 0, 1), (0, 0, 2)}
    first = judgements[(0, 0, 0)]
    assert first is not None and first.scores[FAITHFULNESS] == pytest.approx(0.75)
    assert judgements[(0, 0, 1)] is None
    assert judgements[(0, 0, 2)] is None
