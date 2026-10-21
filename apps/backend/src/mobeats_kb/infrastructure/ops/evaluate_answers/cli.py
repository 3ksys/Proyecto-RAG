"""The operator CLI: ``python -m mobeats_kb.infrastructure.ops.evaluate_answers``.

Spec: rag-evaluation §evaluacion-por-herramienta-de-operador,
      §reporte-json-comparable-fuera-del-repo, §thresholds-objetivo-prd-6-1,
      §aislamiento-offline-no-hot-path.

Run from the pod (like ``reingest_letter_spaced_pdfs``): that is where Postgres,
OpenSearch and the LLM provider are (Bedrock by IRSA in dev; no API key assumed).
No CI job and no Taskfile task runs it.

EVERY GUARD RUNS BEFORE ANY PORT EXISTS
---------------------------------------
Arguments (required ones, ``--runs >= 1``, ``--top-k`` in 1..100, UUID ids), ``--out``
outside any Git work tree, and the whole dataset are validated FIRST; only then are
the ports built (``RunnerPorts.from_api_factories``), so a rejected invocation opens
no session and builds no LLM. All of them exit 2.

``--out`` is refused when it resolves inside a Git work tree (any ancestor directory
holding ``.git``, file or directory): the report holds answers generated from real
documents, and ``source_url`` values can be personal data too.

``--judge-model`` is NOT offered: the judge runs on the primary adapter
(``get_llm_adapter()``), and judging with another model id would duplicate the
adapter composition of ``api/dependencies``. See the runbook.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, TextIO

from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.ops.evaluate_answers.dataset import (
    EvalDataset,
    InvalidDatasetError,
    load_dataset,
)
from mobeats_kb.infrastructure.ops.evaluate_answers.judge import (
    Judge,
    build_judge,
    judge_result,
    resolve_model_ids,
)
from mobeats_kb.infrastructure.ops.evaluate_answers.report import (
    EXIT_INCOMPLETE,
    RunConfig,
    build_report,
    exit_code,
    git_sha_from_env,
    write_report,
)

if TYPE_CHECKING:
    from mobeats_kb.infrastructure.ops.evaluate_answers.runner import RunnerPorts

PROG = "python -m mobeats_kb.infrastructure.ops.evaluate_answers"

DEFAULT_RUNS = 2
#: The same default as ``QueryRequest.top_k``.
DEFAULT_TOP_K = 10
TOP_K_RANGE = (1, 100)


def _settings() -> Any:
    """The API's settings (patched in tests): only the model ids are read from them."""
    return get_settings()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description=(
            "Offline answer evaluation over a conversation dataset, composed like a query "
            "turn and writing nothing to the database. Own metrics, NOT RAGAS metrics. "
            "Exit codes: 0 pass, 1 a mapped PRD threshold failed, 2 tool error/incomplete."
        ),
    )
    parser.add_argument("--org-id", required=True, help="Org (UUID) whose GUC scopes the reads")
    parser.add_argument(
        "--dataset", required=True, type=Path, help="Dataset JSON, OUTSIDE the repo"
    )
    parser.add_argument(
        "--collection-id",
        required=True,
        action="append",
        dest="collection_ids",
        help="Collection (UUID) to retrieve from; repeatable, at least one",
    )
    parser.add_argument(
        "--out", required=True, type=Path, help="Report JSON path, OUTSIDE any Git work tree"
    )
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS, help="Runs (>= 1, default 2)")
    parser.add_argument(
        "--top-k",
        type=int,
        default=DEFAULT_TOP_K,
        help="Retrieval top_k, also the k of hit@k/recall@k (1..100)",
    )
    parser.add_argument(
        "--judge",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="LLM-judged metrics on the primary model (default: on)",
    )
    return parser


def inside_git_work_tree(path: Path) -> bool:
    """``True`` when ``path`` resolves inside a Git work tree (``.git`` in ANY ancestor)."""
    resolved = path.expanduser().resolve()
    return any((directory / ".git").exists() for directory in (resolved, *resolved.parents))


def _validate(args: argparse.Namespace) -> str | None:
    """The first argument error, or ``None``."""
    if args.runs < 1:
        return "--runs must be >= 1"
    low, high = TOP_K_RANGE
    if not low <= args.top_k <= high:
        return f"--top-k must be between {low} and {high}"
    for name, value in [("--org-id", args.org_id)] + [
        ("--collection-id", c) for c in args.collection_ids
    ]:
        try:
            uuid.UUID(value)
        except ValueError:
            return f"{name} must be a UUID, got {value!r}"
    if inside_git_work_tree(args.out):
        return (
            "--out resolves inside a Git work tree: the report holds answers from real "
            "documents. Write it outside the repo and outside shared volumes."
        )
    return None


def main(
    argv: Sequence[str] | None = None,
    *,
    ports_factory: Callable[[], RunnerPorts] | None = None,
    stderr: TextIO | None = None,
) -> int:
    err = stderr if stderr is not None else sys.stderr
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:  # argparse: --help exits 0, a usage error exits 2
        return exc.code if isinstance(exc.code, int) else EXIT_INCOMPLETE
    problem = _validate(args)
    if problem is not None:
        print(f"error: {problem}", file=err)
        return EXIT_INCOMPLETE
    try:
        dataset = load_dataset(args.dataset)
    except InvalidDatasetError as exc:
        print(f"error: invalid dataset: {exc}", file=err)
        return EXIT_INCOMPLETE
    try:
        # Imported only now: the runner pulls the API composition root, whose import
        # reads (and validates) settings -- --help and every guard above need none.
        from mobeats_kb.infrastructure.ops.evaluate_answers.runner import RunnerPorts

        ports = (ports_factory or RunnerPorts.from_api_factories)()
        settings = _settings()
        model_ids = resolve_model_ids(settings)
        judge: Judge | None = None
        if args.judge:
            judge, model_ids = build_judge(settings, ports.llm, warn=err)
        return asyncio.run(_evaluate(args, dataset, ports, judge, model_ids, err))
    except Exception as exc:  # noqa: BLE001 — a tool error before any result: exit 2
        print(f"error: {type(exc).__name__}: {exc}", file=err)
        return EXIT_INCOMPLETE


async def _evaluate(
    args: argparse.Namespace,
    dataset: EvalDataset,
    ports: RunnerPorts,
    judge: Judge | None,
    model_ids: Any,
    err: TextIO,
) -> int:
    from mobeats_kb.infrastructure.ops.evaluate_answers.runner import EvaluationRunner

    config = RunConfig(
        org_id=args.org_id,
        collection_ids=tuple(args.collection_ids),
        top_k=args.top_k,
        runs=args.runs,
        judge=judge is not None,
    )
    runner = EvaluationRunner(
        ports=ports, org_id=config.org_id, collection_ids=config.collection_ids, top_k=config.top_k
    )
    result = await runner.run(dataset, runs=config.runs)
    judgements = await judge_result(result, judge) if judge is not None else None
    report = build_report(
        result=result,
        dataset=dataset,
        config=config,
        model_ids=model_ids,
        judgements=judgements,
        git_sha=git_sha_from_env(),
    )
    write_report(report, args.out)
    code = exit_code(report)
    print(
        f"evaluate_answers: exit {code}, complete={report['complete']}, "
        f"turn_errors={report['errors']['turn_errors']}, "
        f"judge_errors={report['errors']['judge_errors']}; report: {args.out}",
        file=err,
    )
    return code
