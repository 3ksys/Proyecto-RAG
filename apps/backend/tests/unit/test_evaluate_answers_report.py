"""Tests for the comparable JSON report and the exit codes (``evaluate_answers.report``).

Spec: rag-evaluation §reporte-json-comparable-fuera-del-repo,
      §thresholds-objetivo-prd-6-1,
      §metricas-deterministicas-de-retrieval-citas-y-latencia (aggregate exclusion).

The report is built from the runner's RAW outcomes plus the judge's scores. Mapped
metrics are compared against the PRD §6.1 threshold on the MEAN across runs; the
retrieval metrics are reported ``unmapped`` and never decide the exit code. Exit 2
(incomplete) wins over exit 1 (a mapped metric below its threshold).
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from mobeats_kb.infrastructure.ops.evaluate_answers.dataset import (
    EvalCase,
    EvalDataset,
    EvalTurn,
    load_dataset,
)
from mobeats_kb.infrastructure.ops.evaluate_answers.judge import (
    ANSWER_CORRECTNESS,
    ANSWER_RELEVANCE,
    FAITHFULNESS,
    JudgeScores,
    ModelIds,
    TurnKey,
)
from mobeats_kb.infrastructure.ops.evaluate_answers.report import (
    RunConfig,
    build_report,
    exit_code,
    write_report,
)
from mobeats_kb.infrastructure.ops.evaluate_answers.runner import (
    CaseOutcome,
    EvaluationResult,
    EvaluationRunner,
    RunOutcome,
    TurnOutcome,
)
from mobeats_kb.ports.query_tuning_port import QueryTuning
from tests.support.evaluate_answers import ScriptedUseCase, fake_ports, scripted_use_case

_ORG = str(uuid.uuid4())
_COLLECTION = str(uuid.uuid4())
_SYNTHETIC = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eval" / "synthetic_conversations.json"
)
_IDS = ModelIds(judge="primary-P", generator="fast-F", embedding="embed-E")
_RAGAS_NAMES = {"faithfulness", "answer_relevancy", "context_precision", "context_recall"}


def _config(*, runs: int = 1, judge: bool = True) -> RunConfig:
    return RunConfig(org_id=_ORG, collection_ids=(_COLLECTION,), top_k=5, runs=runs, judge=judge)


def _dataset(*turns: EvalTurn) -> EvalDataset:
    return EvalDataset(format_version=1, cases=(EvalCase(id="a", turns=turns),), sha256="ab" * 32)


def _turn(question: str = "q1", expected: tuple[str, ...] = ("synthetic-a.md",)) -> EvalTurn:
    return EvalTurn(question=question, expected_sources=expected)


def _outcome(
    turn: EvalTurn,
    *,
    answer: str | None = "Answer [source: synthetic-a.md].",
    urls: tuple[str, ...] = ("synthetic-a.md",),
    retrieval_question: str | None = None,
    error: str | None = None,
) -> TurnOutcome:
    if error is not None:
        return TurnOutcome(turn=turn, error=error)
    return TurnOutcome(
        turn=turn,
        answer=answer,
        sources=tuple({"source_url": u, "chunk_index": 0, "text": "t"} for u in urls),
        retrieval_question=retrieval_question or turn.question,
        confidence=0.5,
        usage={"input_tokens": 5, "output_tokens": 3, "cost_usd": 0.001, "model": "fake-gen"},
        ttft_ms=300.0,
        total_latency_ms=900.0,
        source_collection_ids=("server-only-collection",),
    )


def _result(*runs: tuple[TurnOutcome, ...]) -> EvaluationResult:
    return EvaluationResult(
        tuning=QueryTuning(),
        runs=tuple(
            RunOutcome(run_index=i, cases=(CaseOutcome(case_id="a", turns=turns),))
            for i, turns in enumerate(runs)
        ),
    )


def _scores(
    faithfulness: float | None = 0.9,
    relevance: float | None = 0.9,
    correctness: float | None = None,
    error: str | None = None,
) -> JudgeScores:
    return JudgeScores(
        scores={
            FAITHFULNESS: faithfulness,
            ANSWER_RELEVANCE: relevance,
            ANSWER_CORRECTNESS: correctness,
        },
        error=error,
    )


def _judged(result: EvaluationResult, *per_run: JudgeScores | None) -> dict[TurnKey, Any]:
    """The same judgement for every turn of run i (``per_run[i]``)."""
    return {
        (r, c, t): per_run[r]
        for r, run in enumerate(result.runs)
        for c, case in enumerate(run.cases)
        for t in range(len(case.turns))
    }


def _report(
    result: EvaluationResult,
    dataset: EvalDataset,
    judgements: dict[TurnKey, Any] | None,
    *,
    runs: int = 1,
) -> dict[str, Any]:
    return build_report(
        result=result,
        dataset=dataset,
        config=_config(runs=runs, judge=judgements is not None),
        model_ids=_IDS,
        judgements=judgements,
        git_sha=None,
    )


# ---------------------------------------------------------------------------
# Contents
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_report_contains_config_models_dataset_hash_and_per_turn_metrics(
    tmp_path: Path,
) -> None:
    import hashlib

    dataset = load_dataset(_SYNTHETIC)
    fake = ScriptedUseCase(sources={})
    runner = EvaluationRunner(
        ports=fake_ports(), org_id=_ORG, collection_ids=(_COLLECTION,), top_k=5
    )
    with scripted_use_case(fake):
        result = await runner.run(dataset, runs=2)
    judgements = _judged(result, _scores(), _scores())
    report = build_report(
        result=result,
        dataset=dataset,
        config=_config(runs=2),
        model_ids=_IDS,
        judgements=judgements,
        git_sha="abc1234",
    )
    out = tmp_path / "report.json"
    write_report(report, out)
    text = out.read_text(encoding="utf-8")
    written = json.loads(text)

    assert written == report, "the file is the report, round-trippable"
    assert written["format_version"] == 1
    assert written["complete"] is True
    assert written["config"]["org_id"] == _ORG
    assert written["config"]["collection_ids"] == [_COLLECTION]
    assert written["config"]["top_k"] == 5
    assert written["config"]["runs"] == 2
    assert written["config"]["judge"] is True
    assert written["config"]["tuning"]["history_turns"] == QueryTuning().history_turns
    assert written["models"]["generator"] == ["fake-generator"], "as usage.model reports it"
    assert written["models"]["judge"] == "primary-P"
    assert written["models"]["embedding"] == "embed-E"
    assert written["models"]["judge_is_generator_model"] is False
    assert written["dataset_sha256"] == hashlib.sha256(_SYNTHETIC.read_bytes()).hexdigest()
    assert written["dataset_cases"] == 3
    assert written["dataset_turns"] == 6
    assert written["git_sha"] == "abc1234"
    # Never the dataset's path (nor its file name), never the server-only provenance.
    assert str(_SYNTHETIC) not in text and _SYNTHETIC.name not in text
    assert "source_collection_ids" not in text and "server-only-collection" not in text
    # Per run and per turn.
    assert len(written["runs"]) == 2
    turn = written["runs"][1]["cases"][1]["turns"][1]
    assert turn["question"] == "And what does the second step require?"
    assert turn["answer"] == "answer to And what does the second step require?"
    assert turn["retrieval_question"] == turn["question"]
    assert turn["rewritten"] is False
    assert turn["retrieved_source_urls"] == ["synthetic-a.md"]
    assert turn["usage"]["model"] == "fake-generator"
    assert set(turn["metrics"]) >= {
        "hit_at_k",
        "mrr",
        "recall_at_k",
        "citation_validity",
        "declined",
        "ttft_ms",
        "total_latency_ms",
        FAITHFULNESS,
        ANSWER_RELEVANCE,
        ANSWER_CORRECTNESS,
    }
    assert turn["metrics"]["hit_at_k"] == 0.0, "expected the guide, retrieved synthetic-a.md"
    assert turn["metrics"][FAITHFULNESS] == 0.9


def test_report_records_the_retrieval_question_of_each_turn() -> None:
    first, second = _turn("How do I onboard?"), _turn("And the second step?")
    result = _result(
        (
            _outcome(first),
            _outcome(second, retrieval_question="second step of supplier onboarding"),
        )
    )

    report = _report(result, _dataset(first, second), None)

    turns = report["runs"][0]["cases"][0]["turns"]
    assert turns[0]["retrieval_question"] == "How do I onboard?"
    assert turns[0]["rewritten"] is False
    assert turns[1]["retrieval_question"] == "second step of supplier onboarding"
    assert turns[1]["rewritten"] is True


def test_report_metric_names_are_not_ragas_names_and_carry_definitions() -> None:
    turn = _turn()
    result = _result((_outcome(turn),))

    report = _report(result, _dataset(turn), _judged(result, _scores()))

    metric_names = set(report["metrics"]) | set(
        report["runs"][0]["cases"][0]["turns"][0]["metrics"]
    )
    assert metric_names, "control: there are metrics to check"
    assert not metric_names & _RAGAS_NAMES
    for name, metric in report["metrics"].items():
        assert isinstance(metric["definition"], str) and len(metric["definition"]) > 20, name
    assert "RAGAS" in report["metrics_note"]


# ---------------------------------------------------------------------------
# Aggregates across runs; exclusion of turns without an expected source
# ---------------------------------------------------------------------------


def test_report_aggregates_mean_and_spread_and_flags_anecdotal_runs() -> None:
    turn = _turn()
    two = _result((_outcome(turn),), (_outcome(turn),))

    report = _report(two, _dataset(turn), _judged(two, _scores(0.8), _scores(0.9)), runs=2)

    aggregate = report["metrics"][FAITHFULNESS]["aggregate"]
    assert aggregate["mean"] == pytest.approx(0.85)
    assert aggregate["min"] == pytest.approx(0.8)
    assert aggregate["max"] == pytest.approx(0.9)
    assert aggregate["stdev"] == pytest.approx(0.0707106781)
    assert aggregate["n"] == 2
    assert aggregate["anecdotal"] is True

    three = _result((_outcome(turn),), (_outcome(turn),), (_outcome(turn),))
    report = _report(
        three, _dataset(turn), _judged(three, _scores(0.8), _scores(0.9), _scores(1.0)), runs=3
    )
    aggregate = report["metrics"][FAITHFULNESS]["aggregate"]
    assert aggregate["n"] == 3
    assert aggregate["mean"] == pytest.approx(0.9)
    assert aggregate["anecdotal"] is False


def test_a_run_value_is_the_mean_of_its_turns() -> None:
    first, second = _turn("q1"), _turn("q2")
    result = _result((_outcome(first), _outcome(second)))
    judgements = {(0, 0, 0): _scores(0.6), (0, 0, 1): _scores(1.0)}

    report = _report(result, _dataset(first, second), judgements)

    aggregate = report["metrics"][FAITHFULNESS]["aggregate"]
    assert aggregate["mean"] == pytest.approx(0.8)
    assert aggregate["n"] == 1
    assert aggregate["stdev"] is None, "no spread with a single run"


def test_turns_without_expected_sources_are_excluded_from_retrieval_aggregates_and_counted() -> (
    None
):
    expected = _turn("q1", ("synthetic-a.md",))
    unexpected = _turn("q2", ())
    result = _result((_outcome(expected), _outcome(unexpected, urls=("synthetic-z.md",))))

    report = _report(result, _dataset(expected, unexpected), None)

    turns = report["runs"][0]["cases"][0]["turns"]
    assert turns[1]["metrics"]["hit_at_k"] is None
    assert turns[1]["metrics"]["mrr"] is None
    assert turns[1]["metrics"]["recall_at_k"] is None
    for name in ("hit_at_k", "mrr", "recall_at_k"):
        metric = report["metrics"][name]
        # Counted as 0 it would drag the mean to 0.5.
        assert metric["aggregate"]["mean"] == pytest.approx(1.0), name
        assert metric["excluded_turns"] == 1, name


# ---------------------------------------------------------------------------
# Mapping to PRD §6.1 and exit codes
# ---------------------------------------------------------------------------


def test_exit_code_is_0_when_mapped_thresholds_pass() -> None:
    turn = _turn()
    result = _result((_outcome(turn),))

    report = _report(result, _dataset(turn), _judged(result, _scores(0.90, 0.85)))

    assert report["metrics"][FAITHFULNESS]["status"] == "pass"
    assert report["metrics"][ANSWER_RELEVANCE]["status"] == "pass"
    assert exit_code(report) == 0

    # EXACTLY on the threshold passes: it is ``>=``, not ``>``.
    report = _report(result, _dataset(turn), _judged(result, _scores(0.85, 0.80)))
    assert report["metrics"][FAITHFULNESS]["status"] == "pass"
    assert report["metrics"][ANSWER_RELEVANCE]["status"] == "pass"
    assert exit_code(report) == 0


def test_exit_code_is_1_when_a_mapped_threshold_fails() -> None:
    turn = _turn()
    result = _result((_outcome(turn),))

    report = _report(result, _dataset(turn), _judged(result, _scores(0.70, 0.90)))

    faithfulness = report["metrics"][FAITHFULNESS]
    assert faithfulness["status"] == "fail"
    assert faithfulness["threshold"] == 0.85
    assert faithfulness["aggregate"]["mean"] == pytest.approx(0.70)
    assert report["metrics"][ANSWER_RELEVANCE]["status"] == "pass"
    assert exit_code(report) == 1

    report = _report(result, _dataset(turn), _judged(result, _scores(0.90, 0.79)))
    assert report["metrics"][ANSWER_RELEVANCE]["threshold"] == 0.80
    assert exit_code(report) == 1


def test_unmapped_metrics_never_fail_the_run() -> None:
    turn = _turn(expected=("synthetic-expected.md",))
    # Retrieved something else: recall@k = 0 and MRR = 0.
    result = _result((_outcome(turn, urls=("synthetic-other.md",)),))

    report = _report(result, _dataset(turn), _judged(result, _scores(0.95, 0.95, 0.1)))

    assert report["metrics"]["recall_at_k"]["aggregate"]["mean"] == 0.0
    assert report["metrics"]["mrr"]["aggregate"]["mean"] == 0.0
    for name in ("hit_at_k", "mrr", "recall_at_k", ANSWER_CORRECTNESS, "citation_validity"):
        assert report["metrics"][name]["status"] == "unmapped", name
        assert report["metrics"][name]["threshold"] is None, name
    assert exit_code(report) == 0


def test_no_judge_reports_mapped_metrics_as_not_evaluated() -> None:
    turn = _turn()
    result = _result((_outcome(turn),))

    report = _report(result, _dataset(turn), None)

    for name in (FAITHFULNESS, ANSWER_RELEVANCE):
        assert report["metrics"][name]["status"] == "not_evaluated", name
        assert report["metrics"][name]["aggregate"]["n"] == 0, name
    assert report["config"]["judge"] is False
    assert report["models"]["judge"] is None
    assert exit_code(report) == 0


def test_a_turn_error_makes_the_report_incomplete_and_exit_2_wins_over_a_fail() -> None:
    first, second = _turn("q1"), _turn("q2")
    result = _result((_outcome(first), _outcome(second, error="RuntimeError: boom on q2")))

    # The answered turn is BELOW the faithfulness threshold: 1 and 2 concur.
    report = _report(result, _dataset(first, second), _judged(result, _scores(0.5)))

    assert report["complete"] is False
    assert report["metrics"][FAITHFULNESS]["status"] == "fail", "control: a FAIL concurs"
    turns = report["runs"][0]["cases"][0]["turns"]
    assert turns[1]["error"] == "RuntimeError: boom on q2"
    assert report["errors"]["turn_errors"] == 1
    assert exit_code(report) == 2


def test_a_judge_error_makes_the_report_incomplete() -> None:
    turn = _turn()
    result = _result((_outcome(turn),))
    invalid = _scores(None, 0.9, error="faithfulness_judged: invalid judge output {}")

    report = _report(result, _dataset(turn), _judged(result, invalid))

    assert report["complete"] is False
    assert report["errors"]["judge_errors"] == 1
    turn_report = report["runs"][0]["cases"][0]["turns"][0]
    assert turn_report["judge_error"] == "faithfulness_judged: invalid judge output {}"
    assert turn_report["metrics"][FAITHFULNESS] is None
    assert exit_code(report) == 2


def test_with_the_judge_on_but_nothing_judged_mapped_metrics_are_not_evaluated() -> None:
    turn = _turn()
    result = _result((_outcome(turn, answer=None),))

    report = _report(result, _dataset(turn), _judged(result, None))

    assert report["metrics"][FAITHFULNESS]["status"] == "not_evaluated"
    assert report["metrics"][ANSWER_RELEVANCE]["status"] == "not_evaluated"
    assert report["runs"][0]["cases"][0]["turns"][0]["metrics"]["declined"] == 1.0
    assert exit_code(report) == 0


def test_git_sha_comes_from_the_environment_or_is_null() -> None:
    from mobeats_kb.infrastructure.ops.evaluate_answers.report import git_sha_from_env

    assert git_sha_from_env({"GIT_SHA": "deadbeef"}.get) == "deadbeef"
    assert git_sha_from_env({"GIT_SHA": ""}.get) is None
    assert git_sha_from_env({}.get) is None
