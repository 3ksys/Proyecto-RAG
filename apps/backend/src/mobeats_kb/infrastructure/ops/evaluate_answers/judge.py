"""The optional LLM judge: three scores in [0, 1] per answered turn.

Spec: rag-evaluation §metricas-juzgadas-por-llm-opcionales.

These are NOT RAGAS metrics (the names say ``_judged`` on purpose): each is one
question put to an LLM through ``LLMPort.generate_tool`` -- a forced tool call, so
the score is structured output, never parsed out of prose.

- ``faithfulness_judged``: is what the answer states supported by the TEXTS of the
  retrieved ``sources`` (what the generator saw)? ``None`` when nothing was retrieved.
- ``answer_relevance_judged``: does the answer address the turn's question?
- ``answer_correctness_judged``: does it agree with ``reference_answer``? Only asked
  when the turn has one.

A turn with no answer (failed, declined, blank) is not judged at all.

INVALID OUTPUT IS AN ERROR, NOT A NUMBER
----------------------------------------
A score that is missing, not a real number (a string, a bool), not finite, or outside
[0, 1] is recorded as that turn's ``judge_error`` and the metric is ``None``. It is
NEVER clamped or rounded into range: a judge drifting out of its contract would
otherwise produce plausible numbers indistinguishable from real ones. A provider
error on one metric loses that metric only; the run goes on, and the report ends
``complete: false`` (exit 2).

WHICH MODEL JUDGES
------------------
The judge runs on the PRIMARY model (``get_llm_adapter()``; Sonnet in dev) while the
turns are generated on the FAST one (``get_fast_llm_adapter()``; Haiku in dev), so the
model does not grade itself. When there is no split (provider ``claude``, or
``bedrock`` without ``bedrock_fast_model_id``) the two coincide: the report flags
``judge_is_generator_model: true`` and :func:`build_judge` warns on stderr. The model
ids here are resolved from EXPLICIT settings (not through the ``lru_cache`` of the
adapter factories), mirroring the provider branches of ``api/dependencies``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TextIO, TypeGuard

from mobeats_kb.ports.llm_port import LLMPort

if TYPE_CHECKING:  # the runner pulls the API composition root: types only
    from mobeats_kb.infrastructure.ops.evaluate_answers.runner import (
        EvaluationResult,
        TurnOutcome,
    )

FAITHFULNESS = "faithfulness_judged"
ANSWER_RELEVANCE = "answer_relevance_judged"
ANSWER_CORRECTNESS = "answer_correctness_judged"
JUDGED_METRICS = (FAITHFULNESS, ANSWER_RELEVANCE, ANSWER_CORRECTNESS)

#: (run index, case index, turn index) -- a turn's position in an ``EvaluationResult``.
TurnKey = tuple[int, int, int]

_REPR_LIMIT = 200

_TOOL_NAME = "record_score"
_SCORE_TOOL: dict[str, Any] = {
    "name": _TOOL_NAME,
    "description": "Record the evaluation score of the answer.",
    "input_schema": {
        "type": "object",
        "properties": {
            "score": {
                "type": "number",
                "minimum": 0,
                "maximum": 1,
                "description": "0 = not at all, 1 = completely.",
            },
            "rationale": {"type": "string", "description": "One short sentence."},
        },
        "required": ["score"],
    },
}

_SYSTEM = (
    "You are a strict evaluator of answers produced by a retrieval-augmented assistant. "
    "Score exactly one property, from 0 (not at all) to 1 (completely), and record it "
    "with the record_score tool. Judge only what is asked; ignore style and language."
)

_QUESTIONS = {
    FAITHFULNESS: (
        "PROPERTY: faithfulness. What fraction of what the ANSWER states is supported by "
        "the SOURCE TEXTS below? Statements not found in the source texts count against it, "
        "even if they are true."
    ),
    ANSWER_RELEVANCE: (
        "PROPERTY: relevance. Does the ANSWER address the QUESTION that was asked? "
        "Do not judge whether it is correct."
    ),
    ANSWER_CORRECTNESS: (
        "PROPERTY: correctness. Does the ANSWER agree with the REFERENCE ANSWER on the facts "
        "the question asks for?"
    ),
}


@dataclass(frozen=True)
class JudgeScores:
    """The judged metrics of one turn; ``error`` set => at least one was invalid."""

    scores: Mapping[str, float | None] = field(default_factory=dict)
    error: str | None = None


@dataclass(frozen=True)
class ModelIds:
    """The model ids the report names (the generator's is ALSO taken from ``usage``)."""

    judge: str
    generator: str
    embedding: str

    @property
    def judge_is_generator_model(self) -> bool:
        return self.judge == self.generator


class Judge:
    """Scores answered turns through ``LLMPort.generate_tool``."""

    def __init__(self, llm: LLMPort) -> None:
        self._llm = llm

    async def score_turn(self, outcome: TurnOutcome) -> JudgeScores | None:
        """The turn's three judged metrics, or ``None`` when it has no answer to judge."""
        if outcome.error is not None or not outcome.answer or not outcome.answer.strip():
            return None
        answer = outcome.answer
        question = outcome.turn.question
        prompts: dict[str, str | None] = {
            FAITHFULNESS: _faithfulness_prompt(answer, outcome.sources)
            if outcome.sources
            else None,
            ANSWER_RELEVANCE: f"QUESTION:\n{question}\n\nANSWER:\n{answer}",
            ANSWER_CORRECTNESS: (
                f"QUESTION:\n{question}\n\nREFERENCE ANSWER:\n{outcome.turn.reference_answer}"
                f"\n\nANSWER:\n{answer}"
            )
            if outcome.turn.reference_answer
            else None,
        }
        scores: dict[str, float | None] = {}
        errors: list[str] = []
        for metric in JUDGED_METRICS:
            prompt = prompts[metric]
            if prompt is None:
                scores[metric] = None
                continue
            score, error = await self._ask(metric, prompt)
            scores[metric] = score
            if error is not None:
                errors.append(error)
        return JudgeScores(scores=scores, error="; ".join(errors) if errors else None)

    async def _ask(self, metric: str, prompt: str) -> tuple[float | None, str | None]:
        try:
            output = await self._llm.generate_tool(
                system=_SYSTEM,
                messages=[{"role": "user", "content": f"{_QUESTIONS[metric]}\n\n{prompt}"}],
                tools=[_SCORE_TOOL],
                tool_choice={"type": "tool", "name": _TOOL_NAME},
            )
        except Exception as exc:  # noqa: BLE001 — recorded on the turn; the run goes on
            return None, f"{metric}: {type(exc).__name__}: {exc}"
        score = output.get("score")
        if not _is_valid_score(score):
            return None, f"{metric}: invalid judge output {repr(output)[:_REPR_LIMIT]}"
        return float(score), None


def _is_valid_score(score: object) -> TypeGuard[float]:
    """A real, finite number in [0, 1]. ``bool`` is an ``int`` subclass: rejected."""
    if isinstance(score, bool) or not isinstance(score, int | float):
        return False
    return math.isfinite(score) and 0.0 <= score <= 1.0


def _faithfulness_prompt(answer: str, sources: tuple[dict[str, Any], ...]) -> str:
    texts = "\n\n".join(f"[source: {s.get('source_url')}]\n{s.get('text') or ''}" for s in sources)
    return f"SOURCE TEXTS:\n{texts}\n\nANSWER:\n{answer}"


def resolve_model_ids(settings: Any) -> ModelIds:
    """Judge (primary), generator (fast, bedrock-only split) and embedding model ids.

    Mirrors the provider branches of ``get_llm_adapter``/``get_fast_llm_adapter``/
    ``get_embedding_adapter`` (``api/dependencies``) -- names only, no adapter is built.
    """
    primary = _primary_model_id(settings)
    generator = (
        settings.bedrock_fast_model_id
        if settings.llm_provider == "bedrock" and settings.bedrock_fast_model_id
        else primary
    )
    embedding = (
        settings.bedrock_embedding_model
        if settings.embedding_provider == "bedrock"
        else settings.embedding_model
    )
    return ModelIds(judge=primary, generator=generator, embedding=embedding)


def _primary_model_id(settings: Any) -> str:
    provider = settings.llm_provider
    if provider == "bedrock":
        return str(settings.bedrock_model_id)
    if provider == "ollama":
        return str(settings.ollama_chat_model)
    if provider == "vertex_gemini":
        return str(settings.gcp_model_id)
    return str(settings.llm_model)


def build_judge(settings: Any, llm: LLMPort, *, warn: TextIO) -> tuple[Judge, ModelIds]:
    """The judge over ``llm`` (the PRIMARY adapter), and the model ids it reports.

    Warns on ``warn`` when the judge would grade its own model.
    """
    ids = resolve_model_ids(settings)
    if ids.judge_is_generator_model:
        print(
            f"WARNING: the judge model ({ids.judge}) is also the generating model: "
            "the answers are self-graded (no fast-model split configured).",
            file=warn,
        )
    return Judge(llm), ids


async def judge_result(result: EvaluationResult, judge: Judge) -> dict[TurnKey, JudgeScores | None]:
    """Every turn of every run, judged in order; ``None`` for a turn with no answer."""
    judgements: dict[TurnKey, JudgeScores | None] = {}
    for run_index, run in enumerate(result.runs):
        for case_index, case in enumerate(run.cases):
            for turn_index, turn in enumerate(case.turns):
                key = (run_index, case_index, turn_index)
                judgements[key] = await judge.score_turn(turn)
    return judgements
