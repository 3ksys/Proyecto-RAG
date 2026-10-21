"""The comparable JSON report, and the exit code it decides.

Spec: rag-evaluation §reporte-json-comparable-fuera-del-repo,
      §thresholds-objetivo-prd-6-1,
      §metricas-deterministicas-de-retrieval-citas-y-latencia.

THE METRICS ARE NOT RAGAS METRICS
---------------------------------
Every metric here is defined in this module (and the report repeats the definition):
no number is comparable with an external RAGAS benchmark, and none carries a RAGAS
name.

AGGREGATES ARE ACROSS RUNS
--------------------------
A run's value of a metric is the mean over its turns that have a value (a failed turn,
a turn without an expected source for the ranking metrics, an unjudged turn: no
value). The aggregate is ``mean``/``min``/``max``/``stdev``/``n`` over those per-run
values; ``n < 3`` is flagged ``anecdotal`` (the repo's rule: fewer than three
measurements are an anecdote). Turns without an expected source are counted per run
in ``excluded_turns`` of each ranking metric.

PRD §6.1: ONLY DEFENSIBLE MAPPINGS DECIDE
-----------------------------------------
``faithfulness_judged`` (>= 0.85) and ``answer_relevance_judged`` (>= 0.80) are mapped:
same question as the PRD's, other instrument. Their MEAN across runs is compared,
``>=`` (on the threshold passes). Not computed (``--no-judge``, no judged turn) is
``not_evaluated``, never ``pass``. Every other metric is ``unmapped``: no threshold,
no PASS/FAIL, and it never decides the exit code.

EXIT CODES
----------
0 every mapped and evaluated metric passes; 1 some mapped metric fails; 2 the report
is incomplete (a turn error or a judge error). 2 WINS over 1: an aggregate over
incomplete data is not a comparable FAIL.

The report never carries the dataset's path (only its SHA-256) nor the server-only
``source_collection_ids``.
"""

from __future__ import annotations

import json
import os
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mobeats_kb.infrastructure.ops.evaluate_answers.dataset import EvalDataset
from mobeats_kb.infrastructure.ops.evaluate_answers.judge import (
    ANSWER_CORRECTNESS,
    ANSWER_RELEVANCE,
    FAITHFULNESS,
    JUDGED_METRICS,
    JudgeScores,
    ModelIds,
    TurnKey,
)
from mobeats_kb.infrastructure.ops.evaluate_answers.metrics import (
    citation_validity,
    declined,
    distinct_source_urls,
    retrieval_metrics,
)

if TYPE_CHECKING:  # the runner pulls the API composition root: types only
    from mobeats_kb.infrastructure.ops.evaluate_answers.runner import (
        EvaluationResult,
        TurnOutcome,
    )

REPORT_FORMAT_VERSION = 1

#: The environment variable the report reads ``git_sha`` from (``null`` when unset).
GIT_SHA_ENV = "GIT_SHA"

#: Fewer runs than this and an aggregate is an anecdote.
ANECDOTAL_BELOW_RUNS = 3

STATUS_PASS = "pass"  # noqa: S105 — a status label, not a secret
STATUS_FAIL = "fail"
STATUS_NOT_EVALUATED = "not_evaluated"
STATUS_UNMAPPED = "unmapped"

EXIT_PASS = 0
EXIT_THRESHOLD_FAILED = 1
EXIT_INCOMPLETE = 2

RANKING_METRICS = ("hit_at_k", "mrr", "recall_at_k")

METRICS_NOTE = (
    "These metrics are defined by this tool. They are NOT RAGAS metrics and no value is "
    "comparable with an external RAGAS benchmark."
)


@dataclass(frozen=True)
class _MetricSpec:
    definition: str
    prd_target: str | None
    threshold: float | None


_RETRIEVAL_UNMAPPED = (
    "UNMAPPED. PRD 6.1 Context Precision >= 0.75 / Context Recall >= 0.70 measure other "
    "things (precision over every pertinent chunk; recall over the reference answer's "
    "claims): expected_sources lists the NECESSARY files, not every pertinent one."
)

METRICS: dict[str, _MetricSpec] = {
    "hit_at_k": _MetricSpec(
        "1 if any expected source is among the first k DISTINCT source_url of the "
        "retrieved sources, in order of first appearance; else 0. Null without expected "
        "sources.",
        _RETRIEVAL_UNMAPPED,
        None,
    ),
    "mrr": _MetricSpec(
        "1/rank of the first distinct retrieved source_url that is expected (over the whole "
        "ranking); 0 if none. Null without expected sources.",
        _RETRIEVAL_UNMAPPED,
        None,
    ),
    "recall_at_k": _MetricSpec(
        "|expected sources among the first k distinct source_url| / |expected sources|. "
        "Null without expected sources.",
        _RETRIEVAL_UNMAPPED,
        None,
    ),
    "citation_validity": _MetricSpec(
        "Fraction of the distinct [source: X] markers of the answer whose X is a retrieved "
        "source_url. Null when the answer cites nothing.",
        None,
        None,
    ),
    "declined": _MetricSpec(
        "1 if nothing was retrieved or the answer is null/blank, else 0 (a LOWER bound: a "
        "generator that says it lacks information while having sources is not counted).",
        None,
        None,
    ),
    "ttft_ms": _MetricSpec(
        "Milliseconds from invoking the use case stream to its first Delta; null without "
        "deltas. NOT comparable with rag.stream.ttft_ms, timed from the HTTP turn.",
        None,
        None,
    ),
    "total_latency_ms": _MetricSpec(
        "Milliseconds from invoking the use case stream to Completed.",
        None,
        None,
    ),
    FAITHFULNESS: _MetricSpec(
        "LLM-judged score in [0, 1]: how much of what the answer states is supported by "
        "the TEXTS of the retrieved sources. Null when nothing was retrieved.",
        "Faithfulness >= 0.85 (same question, other instrument)",
        0.85,
    ),
    ANSWER_RELEVANCE: _MetricSpec(
        "LLM-judged score in [0, 1]: whether the answer addresses the turn's question.",
        "Answer Relevancy >= 0.80 (same question, other instrument)",
        0.80,
    ),
    ANSWER_CORRECTNESS: _MetricSpec(
        "LLM-judged score in [0, 1]: agreement with the turn's reference_answer. Only for "
        "turns that carry one.",
        None,
        None,
    ),
}


@dataclass(frozen=True)
class RunConfig:
    """What the operator asked for (the dataset is named by hash only, elsewhere)."""

    org_id: str
    collection_ids: tuple[str, ...]
    top_k: int
    runs: int
    judge: bool


def build_report(
    *,
    result: EvaluationResult,
    dataset: EvalDataset,
    config: RunConfig,
    model_ids: ModelIds,
    judgements: Mapping[TurnKey, JudgeScores | None] | None,
    git_sha: str | None,
) -> dict[str, Any]:
    """The whole report. ``judgements is None`` means ``--no-judge``."""
    runs: list[dict[str, Any]] = []
    turn_errors = 0
    judge_errors = 0
    generators: set[str] = set()
    for run_index, run in enumerate(result.runs):
        cases = []
        for case_index, case in enumerate(run.cases):
            turns = []
            for turn_index, outcome in enumerate(case.turns):
                judged = (judgements or {}).get((run_index, case_index, turn_index))
                turn_errors += outcome.error is not None
                judge_errors += judged is not None and judged.error is not None
                if outcome.usage and outcome.usage.get("model"):
                    generators.add(str(outcome.usage["model"]))
                turns.append(_turn_entry(turn_index, outcome, judged, k=config.top_k))
            cases.append({"case_id": case.case_id, "turns": turns})
        runs.append({"run_index": run.run_index, "cases": cases})

    excluded_per_run = sum(1 for c in dataset.cases for t in c.turns if not t.expected_sources)
    return {
        "format_version": REPORT_FORMAT_VERSION,
        "complete": turn_errors == 0 and judge_errors == 0,
        "config": {
            "org_id": config.org_id,
            "collection_ids": list(config.collection_ids),
            "top_k": config.top_k,
            "runs": config.runs,
            "judge": config.judge,
            "tuning": asdict(result.tuning),
        },
        "models": {
            "generator": sorted(generators),
            "judge": model_ids.judge if config.judge else None,
            "embedding": model_ids.embedding,
            "judge_is_generator_model": model_ids.judge_is_generator_model
            if config.judge
            else None,
        },
        "dataset_sha256": dataset.sha256,
        "dataset_cases": len(dataset.cases),
        "dataset_turns": sum(len(c.turns) for c in dataset.cases),
        "git_sha": git_sha,
        "errors": {"turn_errors": turn_errors, "judge_errors": judge_errors},
        "metrics_note": METRICS_NOTE,
        "metrics": {
            name: _metric_entry(name, runs, judged=config.judge, excluded=excluded_per_run)
            for name in METRICS
        },
        "runs": runs,
    }


def _turn_entry(
    turn_index: int, outcome: TurnOutcome, judged: JudgeScores | None, *, k: int
) -> dict[str, Any]:
    return {
        "turn_index": turn_index,
        "question": outcome.turn.question,
        "answer": outcome.answer,
        "retrieval_question": outcome.retrieval_question,
        "rewritten": None
        if outcome.retrieval_question is None
        else outcome.retrieval_question != outcome.turn.question,
        "retrieved_source_urls": distinct_source_urls(outcome.sources),
        "confidence": outcome.confidence,
        "usage": outcome.usage,
        "error": outcome.error,
        "judge_error": judged.error if judged is not None else None,
        "metrics": _turn_metrics(outcome, judged, k=k),
    }


def _turn_metrics(
    outcome: TurnOutcome, judged: JudgeScores | None, *, k: int
) -> dict[str, float | None]:
    judged_scores = {name: (judged.scores.get(name) if judged else None) for name in JUDGED_METRICS}
    if outcome.error is not None:
        # A failed turn has no measurement at all (its absence is the error count).
        return dict.fromkeys(METRICS)
    ranking = retrieval_metrics(
        outcome.sources, expected_sources=outcome.turn.expected_sources, k=k
    )
    return {
        "hit_at_k": ranking.hit_at_k,
        "mrr": ranking.mrr,
        "recall_at_k": ranking.recall_at_k,
        "citation_validity": citation_validity(outcome.answer, outcome.sources),
        "declined": 1.0 if declined(outcome.answer, outcome.sources) else 0.0,
        "ttft_ms": outcome.ttft_ms,
        "total_latency_ms": outcome.total_latency_ms,
        **judged_scores,
    }


def _metric_entry(
    name: str, runs: Sequence[Mapping[str, Any]], *, judged: bool, excluded: int
) -> dict[str, Any]:
    spec = METRICS[name]
    per_run = [value for value in (_run_value(name, run) for run in runs) if value is not None]
    aggregate = _aggregate(per_run)
    entry: dict[str, Any] = {
        "definition": spec.definition,
        "prd_target": spec.prd_target,
        "threshold": spec.threshold,
        "status": _status(spec, aggregate, judged=judged or name not in JUDGED_METRICS),
        "aggregate": aggregate,
    }
    if name in RANKING_METRICS:
        entry["excluded_turns"] = excluded
    return entry


def _run_value(name: str, run: Mapping[str, Any]) -> float | None:
    values = [
        turn["metrics"][name]
        for case in run["cases"]
        for turn in case["turns"]
        if turn["metrics"][name] is not None
    ]
    return statistics.fmean(values) if values else None


def _aggregate(values: Sequence[float]) -> dict[str, Any]:
    n = len(values)
    return {
        "mean": statistics.fmean(values) if values else None,
        "min": min(values) if values else None,
        "max": max(values) if values else None,
        "stdev": statistics.stdev(values) if n >= 2 else None,
        "n": n,
        "anecdotal": n < ANECDOTAL_BELOW_RUNS,
    }


def _status(spec: _MetricSpec, aggregate: Mapping[str, Any], *, judged: bool) -> str:
    if spec.threshold is None:
        return STATUS_UNMAPPED
    mean = aggregate["mean"]
    if not judged or mean is None:
        return STATUS_NOT_EVALUATED
    return STATUS_PASS if mean >= spec.threshold else STATUS_FAIL


def exit_code(report: Mapping[str, Any]) -> int:
    """0 pass / 1 a mapped metric failed / 2 incomplete -- and 2 wins."""
    if not report["complete"]:
        return EXIT_INCOMPLETE
    statuses = (metric["status"] for metric in report["metrics"].values())
    return EXIT_THRESHOLD_FAILED if STATUS_FAIL in statuses else EXIT_PASS


def git_sha_from_env(getenv: Callable[[str], str | None] = os.environ.get) -> str | None:
    """``git_sha`` if the environment provides one (``GIT_SHA``), else ``None``."""
    return getenv(GIT_SHA_ENV) or None


def write_report(report: Mapping[str, Any], path: Path) -> None:
    """Write the report as UTF-8 JSON, creating the parent directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
