"""Tests for the evaluation dataset format (``evaluate_answers.dataset``).

Spec: rag-evaluation §dataset-gold-standard-estructura-valida (MODIFIED).

The real golden dataset lives OUTSIDE Git (it names files of the dev KB, which can be
personal data); the repo only carries the format and a synthetic example, validated
here with the very loader the tool uses.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from mobeats_kb.infrastructure.ops.evaluate_answers.dataset import (
    InvalidDatasetError,
    load_dataset,
    parse_dataset,
)

_SYNTHETIC = (
    Path(__file__).resolve().parents[1] / "fixtures" / "eval" / "synthetic_conversations.json"
)


def _valid() -> dict[str, Any]:
    return {
        "format_version": 1,
        "cases": [
            {
                "id": "case-a",
                "turns": [
                    {
                        "question": "q1",
                        "expected_sources": ["synthetic-a.md"],
                        "reference_answer": "r1",
                    },
                    {"question": "q2", "expected_sources": []},
                ],
            }
        ],
    }


def _encode(payload: Any) -> bytes:
    return json.dumps(payload).encode("utf-8")


def test_synthetic_dataset_example_matches_the_format() -> None:
    dataset = load_dataset(_SYNTHETIC)

    turn_counts = [len(case.turns) for case in dataset.cases]
    assert 1 in turn_counts, "at least one single-turn case"
    assert any(n >= 2 for n in turn_counts), "at least one case of two or more turns"
    assert dataset.format_version == 1
    assert dataset.sha256 == hashlib.sha256(_SYNTHETIC.read_bytes()).hexdigest()


def test_synthetic_dataset_example_uses_only_synthetic_sources() -> None:
    dataset = load_dataset(_SYNTHETIC)

    sources = [s for case in dataset.cases for turn in case.turns for s in turn.expected_sources]
    assert sources, "control: the example names expected sources at all"
    assert all(s.startswith("synthetic-") for s in sources), sources


def test_dataset_loader_parses_turns_in_order_with_optional_reference() -> None:
    dataset = parse_dataset(_encode(_valid()))

    (case,) = dataset.cases
    assert case.id == "case-a"
    assert [t.question for t in case.turns] == ["q1", "q2"]
    assert case.turns[0].expected_sources == ("synthetic-a.md",)
    assert case.turns[0].reference_answer == "r1"
    assert case.turns[1].expected_sources == ()
    assert case.turns[1].reference_answer is None


def _mutated(path: str, value: Any) -> dict[str, Any]:
    """``_valid()`` with one field replaced; ``...`` as value deletes it."""
    payload = _valid()
    target: Any = payload
    keys = path.split(".")
    for key in keys[:-1]:
        target = target[int(key)] if key.isdigit() else target[key]
    last = keys[-1]
    if value is ...:
        del target[last]
    else:
        target[int(last) if last.isdigit() else last] = value
    return payload


@pytest.mark.parametrize(
    ("payload", "where"),
    [
        (_mutated("format_version", 2), "format_version"),
        (_mutated("format_version", True), "format_version"),
        (_mutated("format_version", ...), "format_version"),
        (_mutated("cases", []), "cases"),
        (_mutated("cases.0.turns", []), "cases[0].turns"),
        (_mutated("cases.0.turns", ...), "cases[0].turns"),
        (_mutated("cases.0.id", ""), "cases[0].id"),
        (_mutated("cases.0.turns.0.question", "   "), "cases[0].turns[0].question"),
        (_mutated("cases.0.turns.0.question", ...), "cases[0].turns[0].question"),
        (_mutated("cases.0.turns.0.expected_sources", "synthetic-a.md"), "expected_sources"),
        (_mutated("cases.0.turns.0.expected_sources", [1]), "expected_sources"),
        (_mutated("cases.0.turns.0.expected_sources", ...), "expected_sources"),
        (_mutated("cases.0.turns.0.reference_answer", 3), "reference_answer"),
        (_mutated("cases.0.turns.0.expected_source", ["x"]), "expected_source"),
        ([], "top level"),
    ],
)
def test_dataset_loader_rejects_each_violation_with_its_location(payload: Any, where: str) -> None:
    with pytest.raises(InvalidDatasetError) as raised:
        parse_dataset(_encode(payload))

    assert where in str(raised.value)


def test_dataset_loader_rejects_a_repeated_case_id() -> None:
    payload = _valid()
    payload["cases"].append(json.loads(json.dumps(payload["cases"][0])))

    with pytest.raises(InvalidDatasetError, match="case-a"):
        parse_dataset(_encode(payload))


def test_dataset_loader_rejects_bytes_that_are_not_json() -> None:
    with pytest.raises(InvalidDatasetError, match="JSON"):
        parse_dataset(b"{not json")


def test_dataset_loader_reports_an_unreadable_file_as_invalid(tmp_path: Path) -> None:
    with pytest.raises(InvalidDatasetError):
        load_dataset(tmp_path / "missing.json")
