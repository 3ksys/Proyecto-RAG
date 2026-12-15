"""The labeled question set: loading and validation.

The file is plain JSON (``inventory_questions.json``, next to this module):
``{"format_version": 1, "questions": [{"question", "label", "must_pass"?}]}``.

``label`` is what the analyzer SHOULD classify: ``inventory`` (a listing request) or
``query`` (a content or topic question that MUST NOT become an inventory). ``must_pass``
marks the positives of the original report, which the acceptance criterion requires in
EVERY run. A malformed file is refused whole, never partially loaded.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

FORMAT_VERSION = 1
DEFAULT_QUESTIONS_PATH = Path(__file__).with_name("inventory_questions.json")

Label = Literal["inventory", "query"]
_LABELS: tuple[Label, ...] = ("inventory", "query")


class InvalidQuestionsError(ValueError):
    """The question file does not follow the format."""


@dataclass(frozen=True, slots=True)
class LabeledQuestion:
    question: str
    label: Label
    must_pass: bool = False


def _parse(raw: Any) -> tuple[LabeledQuestion, ...]:
    if not isinstance(raw, dict) or raw.get("format_version") != FORMAT_VERSION:
        raise InvalidQuestionsError(f"format_version must be {FORMAT_VERSION}")
    items = raw.get("questions")
    if not isinstance(items, list):
        raise InvalidQuestionsError("questions must be a list")
    questions: list[LabeledQuestion] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise InvalidQuestionsError(f"questions[{index}] must be an object")
        text = item.get("question")
        label = item.get("label")
        must_pass = item.get("must_pass", False)
        if not isinstance(text, str) or not text.strip():
            raise InvalidQuestionsError(f"questions[{index}].question must be a non-blank string")
        if label not in _LABELS:
            raise InvalidQuestionsError(f"questions[{index}].label must be one of {_LABELS}")
        if not isinstance(must_pass, bool):
            raise InvalidQuestionsError(f"questions[{index}].must_pass must be a bool")
        if text in seen:
            raise InvalidQuestionsError(f"questions[{index}] repeats an earlier question")
        seen.add(text)
        questions.append(LabeledQuestion(question=text, label=label, must_pass=must_pass))
    return tuple(questions)


def load_questions(path: Path | None = None) -> tuple[LabeledQuestion, ...]:
    """Load and validate the labeled set (default: the one shipped with the tool)."""
    source = path if path is not None else DEFAULT_QUESTIONS_PATH
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InvalidQuestionsError(f"cannot read {source.name}: {exc}") from exc
    return _parse(raw)
