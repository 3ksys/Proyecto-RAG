"""The labeled inventory question set and the operator tool that scores the analyzer on it.

Spec: client-document-inventory §el-ruteo-al-inventario-se-acepta-con-un-set-etiquetado.
The real ``fast_llm`` run is an operator step (it depends on the model); what is pinned here
is the SHAPE of the set and the acceptance arithmetic, with the real analyzer node on a
scripted LLM.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest

from mobeats_kb.ports.llm_port import LLMPort

_POSITIVES = (
    "¿Qué documentos de clientes tenés disponibles?",
    "¿Qué documentación tenemos del proyecto Ripio?",
    "Listame los documentos de López Hermanos",
    "¿Qué clientes tienen documentación?",
    "¿Hay documentos de Ripio?",
)
_NEGATIVES = (
    "¿Cómo se configuró el límite de crédito para López Hermanos?",
    "¿Cuál es el proceso de onboarding de un nuevo cliente?",
    "¿Tenemos algo armado sobre conciliación bancaria?",
    "¿Qué dice el BRD de Ripio sobre aprobaciones?",
    "Resumime la documentación de Ripio",
)


def _dataset() -> Any:
    from mobeats_kb.infrastructure.ops.evaluate_intents.dataset import load_questions

    return load_questions()


def test_inventory_question_set_has_the_required_shape() -> None:
    questions = _dataset()

    positives = [q for q in questions if q.label == "inventory"]
    negatives = [q for q in questions if q.label == "query"]
    assert len(positives) >= 15
    assert len(negatives) >= 15
    assert len(questions) == len(positives) + len(negatives)

    by_text = {q.question: q.label for q in questions}
    assert len(by_text) == len(questions), "no question appears twice"
    for text in _POSITIVES:
        assert by_text[text] == "inventory", text
    for text in _NEGATIVES:
        assert by_text[text] == "query", text

    # The two questions of the original report MUST pass in every run.
    assert {q.question for q in questions if q.must_pass} == set(_POSITIVES[:2])


def test_the_question_file_is_plain_json_with_a_format_version() -> None:
    from mobeats_kb.infrastructure.ops.evaluate_intents import dataset

    raw = json.loads(Path(dataset.DEFAULT_QUESTIONS_PATH).read_text(encoding="utf-8"))

    assert raw["format_version"] == 1
    assert all(set(item) <= {"question", "label", "must_pass"} for item in raw["questions"])


def test_load_questions_rejects_a_malformed_file(tmp_path: Path) -> None:
    from mobeats_kb.infrastructure.ops.evaluate_intents.dataset import (
        InvalidQuestionsError,
        load_questions,
    )

    bad = tmp_path / "q.json"
    for payload in (
        "not json",
        json.dumps({"format_version": 2, "questions": []}),
        json.dumps({"format_version": 1, "questions": [{"question": "x", "label": "maybe"}]}),
        json.dumps({"format_version": 1, "questions": [{"question": "", "label": "query"}]}),
        json.dumps(
            {
                "format_version": 1,
                "questions": [
                    {"question": "x", "label": "query"},
                    {"question": "x", "label": "inventory"},
                ],
            }
        ),
        json.dumps(
            {
                "format_version": 1,
                "questions": [{"question": "x", "label": "query", "must_pass": 1}],
            }
        ),
    ):
        bad.write_text(payload, encoding="utf-8")
        with pytest.raises(InvalidQuestionsError):
            load_questions(bad)


def _llm_answering(inventory_questions: set[str]) -> AsyncMock:
    """A scripted analyzer LLM: ``inventory`` for the given questions, else ``query``."""
    llm = AsyncMock(spec=LLMPort)

    async def _generate_tool(*, system: str, messages: list[dict[str, str]], **_: Any) -> dict:
        question = messages[0]["content"]
        return {"intent": "inventory" if question in inventory_questions else "query"}

    llm.generate_tool.side_effect = _generate_tool
    return llm


@pytest.mark.asyncio
async def test_a_perfect_classifier_meets_the_acceptance_criterion() -> None:
    from mobeats_kb.infrastructure.ops.evaluate_intents.runner import evaluate

    questions = _dataset()
    llm = _llm_answering({q.question for q in questions if q.label == "inventory"})

    result = await evaluate(questions, llm, runs=3)

    assert llm.generate_tool.await_count == len(questions) * 3
    assert result.accepted
    assert result.false_inventory == ()
    assert result.must_pass_failures == ()
    assert result.other_positive_rate == 1.0


@pytest.mark.asyncio
async def test_one_negative_classified_inventory_in_any_run_fails_the_criterion() -> None:
    from mobeats_kb.infrastructure.ops.evaluate_intents.runner import evaluate

    questions = _dataset()
    inventory = {q.question for q in questions if q.label == "inventory"} | {_NEGATIVES[4]}

    result = await evaluate(questions, _llm_answering(inventory), runs=3)

    assert not result.accepted
    assert result.false_inventory == (_NEGATIVES[4],)


@pytest.mark.asyncio
async def test_a_report_positive_missed_once_fails_even_if_the_rest_is_perfect() -> None:
    from mobeats_kb.infrastructure.ops.evaluate_intents.runner import evaluate

    questions = _dataset()
    calls = {"n": 0}
    inventory = {q.question for q in questions if q.label == "inventory"}
    llm = AsyncMock(spec=LLMPort)

    async def _generate_tool(*, messages: list[dict[str, str]], **_: Any) -> dict:
        question = messages[0]["content"]
        if question == _POSITIVES[0]:
            calls["n"] += 1
            if calls["n"] == 2:
                return {"intent": "query"}
        return {"intent": "inventory" if question in inventory else "query"}

    llm.generate_tool.side_effect = _generate_tool

    result = await evaluate(questions, llm, runs=3)

    assert not result.accepted
    assert result.must_pass_failures == (_POSITIVES[0],)
    assert result.false_inventory == ()


@pytest.mark.asyncio
async def test_the_other_positives_need_a_rate_of_at_least_point_eight() -> None:
    from mobeats_kb.infrastructure.ops.evaluate_intents.runner import evaluate

    questions = _dataset()
    others = [q.question for q in questions if q.label == "inventory" and not q.must_pass]
    # Miss every positive in exactly one of five runs: rate 0.8 passes; two of five: 0.6 fails.
    seen: dict[str, int] = {}
    llm = AsyncMock(spec=LLMPort)

    def _script(misses_per_question: int) -> Any:
        async def _generate_tool(*, messages: list[dict[str, str]], **_: Any) -> dict:
            question = messages[0]["content"]
            if question in others:
                seen[question] = seen.get(question, 0) + 1
                return {"intent": "query" if seen[question] <= misses_per_question else "inventory"}
            return {"intent": "inventory" if question in _POSITIVES[:2] else "query"}

        return _generate_tool

    llm.generate_tool.side_effect = _script(1)
    at_limit = await evaluate(questions, llm, runs=5)
    seen.clear()
    llm.generate_tool.side_effect = _script(2)
    below = await evaluate(questions, llm, runs=5)

    assert at_limit.other_positive_rate == pytest.approx(0.8)
    assert at_limit.accepted
    assert below.other_positive_rate == pytest.approx(0.6)
    assert not below.accepted


def test_cli_exit_codes_and_report_never_print_the_tool_result_of_a_failure() -> None:
    from mobeats_kb.infrastructure.ops.evaluate_intents.cli import main

    questions = _dataset()
    good = _llm_answering({q.question for q in questions if q.label == "inventory"})
    bad = _llm_answering(set())
    out, err = io.StringIO(), io.StringIO()

    assert main(["--runs", "3"], llm_factory=lambda: good, stdout=out, stderr=err) == 0
    assert "ACCEPTED" in out.getvalue()

    out = io.StringIO()
    assert main(["--runs", "3"], llm_factory=lambda: bad, stdout=out, stderr=err) == 1
    assert "REJECTED" in out.getvalue()
    assert main(["--runs", "0"], llm_factory=lambda: good, stdout=out, stderr=err) == 2
