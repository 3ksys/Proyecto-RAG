"""The evaluation dataset: format, validation and loading.

Spec: rag-evaluation §dataset-gold-standard-estructura-valida.

A dataset is a JSON object ``{"format_version": 1, "cases": [...]}``. Each case is ONE
conversation: ``id`` (unique in the file) and ``turns``, an ordered non-empty list.
Each turn has a non-empty ``question``, ``expected_sources`` -- the ``source_url``
values (URL or filename, as ingestion stores them; NEVER chunk ids, which change on
re-ingestion) -- and an optional ``reference_answer``. An empty ``expected_sources``
means "no expected source" and leaves that turn's retrieval metrics at ``null``.

The real golden dataset lives OUTSIDE Git and is passed with ``--dataset``: the dev
KB's files, and their names, can be personal data. Only the format and a synthetic
example (``tests/fixtures/eval/synthetic_conversations.json``) live in the repo.

Validation is all-or-nothing and happens before any session or LLM call: an invalid
dataset is rejected whole with an :class:`InvalidDatasetError` naming WHERE it is
invalid. Unknown keys are rejected too: a misspelled ``reference_answer`` would
otherwise silently drop a metric from the report.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FORMAT_VERSION = 1

_TOP_LEVEL_KEYS = frozenset({"format_version", "cases"})
_CASE_KEYS = frozenset({"id", "turns"})
_TURN_KEYS = frozenset({"question", "expected_sources", "reference_answer"})


class InvalidDatasetError(ValueError):
    """The dataset is not valid; the message names the offending location."""


@dataclass(frozen=True)
class EvalTurn:
    """One question of a conversation, with what retrieval is expected to find."""

    question: str
    expected_sources: tuple[str, ...]
    reference_answer: str | None = None


@dataclass(frozen=True)
class EvalCase:
    """One conversation: its turns run in order, each fed the previous answers."""

    id: str
    turns: tuple[EvalTurn, ...]


@dataclass(frozen=True)
class EvalDataset:
    """A validated dataset plus the SHA-256 of its bytes (the report names the hash,
    never the path)."""

    format_version: int
    cases: tuple[EvalCase, ...]
    sha256: str


def load_dataset(path: Path) -> EvalDataset:
    """Read and validate the dataset at ``path``; unreadable is invalid too."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise InvalidDatasetError(f"cannot read the dataset: {exc.strerror or exc}") from exc
    return parse_dataset(raw)


def parse_dataset(raw: bytes) -> EvalDataset:
    """Validate the dataset's bytes and return it, or raise :class:`InvalidDatasetError`."""
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidDatasetError(f"the dataset is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise InvalidDatasetError("top level: must be a JSON object")
    _reject_unknown_keys(payload, _TOP_LEVEL_KEYS, "top level")

    version = payload.get("format_version")
    # bool is an int in Python, and ``True == 1``: excluded explicitly.
    if isinstance(version, bool) or version != FORMAT_VERSION:
        raise InvalidDatasetError(f"format_version: must be {FORMAT_VERSION}, got {version!r}")

    raw_cases = payload.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        raise InvalidDatasetError("cases: must be a non-empty list")

    cases: list[EvalCase] = []
    seen: set[str] = set()
    for index, raw_case in enumerate(raw_cases):
        case = _parse_case(raw_case, f"cases[{index}]")
        if case.id in seen:
            raise InvalidDatasetError(f"cases[{index}].id: {case.id!r} is repeated")
        seen.add(case.id)
        cases.append(case)

    return EvalDataset(
        format_version=FORMAT_VERSION,
        cases=tuple(cases),
        sha256=hashlib.sha256(raw).hexdigest(),
    )


def _parse_case(raw: Any, where: str) -> EvalCase:
    if not isinstance(raw, dict):
        raise InvalidDatasetError(f"{where}: must be an object")
    _reject_unknown_keys(raw, _CASE_KEYS, where)
    case_id = raw.get("id")
    if not isinstance(case_id, str) or not case_id.strip():
        raise InvalidDatasetError(f"{where}.id: must be a non-empty string")
    raw_turns = raw.get("turns")
    if not isinstance(raw_turns, list) or not raw_turns:
        raise InvalidDatasetError(f"{where}.turns: must be a non-empty list")
    turns = tuple(_parse_turn(t, f"{where}.turns[{i}]") for i, t in enumerate(raw_turns))
    return EvalCase(id=case_id, turns=turns)


def _parse_turn(raw: Any, where: str) -> EvalTurn:
    if not isinstance(raw, dict):
        raise InvalidDatasetError(f"{where}: must be an object")
    _reject_unknown_keys(raw, _TURN_KEYS, where)
    question = raw.get("question")
    if not isinstance(question, str) or not question.strip():
        raise InvalidDatasetError(f"{where}.question: must be a non-empty string")
    sources = raw.get("expected_sources")
    if not isinstance(sources, list) or not all(isinstance(s, str) and s for s in sources):
        raise InvalidDatasetError(
            f"{where}.expected_sources: must be a list of non-empty strings (may be empty)"
        )
    reference = raw.get("reference_answer")
    if reference is not None and not isinstance(reference, str):
        raise InvalidDatasetError(f"{where}.reference_answer: must be a string when present")
    return EvalTurn(question=question, expected_sources=tuple(sources), reference_answer=reference)


def _reject_unknown_keys(obj: dict[str, Any], allowed: frozenset[str], where: str) -> None:
    unknown = sorted(set(obj) - allowed)
    if unknown:
        raise InvalidDatasetError(f"{where}: unknown key(s) {unknown}")
