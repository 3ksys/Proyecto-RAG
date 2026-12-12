"""The operator CLI: ``python -m mobeats_kb.infrastructure.ops.evaluate_intents``.

Runs the real ``fast_llm`` (the model the analyzer uses in production) over the labeled
inventory question set and prints the verdict. Run it from the pod, like
``evaluate_answers``: that is where the LLM provider credentials are. It reads and writes
no database and no file; the output holds the question TEXT of the shipped set only.

Exit codes: 0 accepted, 1 rejected by the criterion, 2 usage or tool error.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, TextIO

from mobeats_kb.infrastructure.ops.evaluate_intents.dataset import (
    InvalidQuestionsError,
    load_questions,
)
from mobeats_kb.infrastructure.ops.evaluate_intents.runner import evaluate

if TYPE_CHECKING:
    from mobeats_kb.ports.llm_port import LLMPort

PROG = "python -m mobeats_kb.infrastructure.ops.evaluate_intents"
DEFAULT_RUNS = 3
EXIT_ACCEPTED = 0
EXIT_REJECTED = 1
EXIT_ERROR = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description=(
            "Scores the query_analyzer's inventory routing on the labeled question set "
            "with the real fast_llm. Exit codes: 0 accepted, 1 rejected, 2 tool error."
        ),
    )
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS, help="Runs (>= 1, default 3)")
    parser.add_argument(
        "--questions", type=Path, default=None, help="Alternative question JSON (same format)"
    )
    return parser


def _default_llm() -> LLMPort:
    # Imported only now: the API composition root reads and validates settings on import.
    from mobeats_kb.api.dependencies import get_fast_llm_adapter

    return get_fast_llm_adapter()


def main(
    argv: Sequence[str] | None = None,
    *,
    llm_factory: Callable[[], LLMPort] | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:  # argparse: --help exits 0, a usage error exits 2
        return exc.code if isinstance(exc.code, int) else EXIT_ERROR
    if args.runs < 1:
        print("error: --runs must be >= 1", file=err)
        return EXIT_ERROR
    try:
        questions = load_questions(args.questions)
    except InvalidQuestionsError as exc:
        print(f"error: invalid question set: {exc}", file=err)
        return EXIT_ERROR
    try:
        llm = (llm_factory or _default_llm)()
        result = asyncio.run(evaluate(questions, llm, runs=args.runs))
    except Exception as exc:  # noqa: BLE001 — a tool error before any verdict: exit 2
        print(f"error: {type(exc).__name__}: {exc}", file=err)
        return EXIT_ERROR

    print(f"runs: {result.runs}, questions: {len(questions)}", file=out)
    print(f"negatives classified inventory: {len(result.false_inventory)}", file=out)
    for text in result.false_inventory:
        print(f"  FALSE INVENTORY: {text}", file=out)
    print(f"report positives missed: {len(result.must_pass_failures)}", file=out)
    for text in result.must_pass_failures:
        print(f"  MISSED: {text}", file=out)
    print(f"other positives rate: {result.other_positive_rate:.2f} (minimum 0.80)", file=out)
    print("ACCEPTED" if result.accepted else "REJECTED", file=out)
    return EXIT_ACCEPTED if result.accepted else EXIT_REJECTED
