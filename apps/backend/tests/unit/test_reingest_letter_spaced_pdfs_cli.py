"""Operator CLI guards of the letter-spaced PDF reingest (spec pdf-letter-spaced-reingest).

No database here: these two contracts must hold BEFORE anything touches one.
"""

from __future__ import annotations

import importlib
from types import ModuleType
from typing import Any

import pytest

from mobeats_kb.infrastructure.parsers import pdf_parser
from tests.support.letter_spaced_pdf import make_letter_spaced_pdf, make_plain_pdf

_MODULE = "mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs"


def _reingest() -> ModuleType:
    # Imported at call time so a missing module fails the test, not the collection.
    return importlib.import_module(_MODULE)


def test_reingest_detection_uses_the_parser_extraction_and_rejoin() -> None:
    """One definition, imported — a copy would drift from what the parser fixes."""
    module = _reingest()
    assert module.extract_page_texts is pdf_parser.extract_page_texts
    assert module.rejoin_letter_spaced_lines is pdf_parser.rejoin_letter_spaced_lines


def test_file_is_letter_spaced_only_when_the_parser_fix_changes_it() -> None:
    is_spaced = _reingest().file_is_letter_spaced

    assert is_spaced(make_letter_spaced_pdf("y realizo el analisis")) is True
    assert is_spaced(make_plain_pdf("y realizo el analisis")) is False


def test_reingest_main_forwards_limit_exclusions_and_storage_to_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = _reingest()
    seen: dict[str, Any] = {}
    storage = object()

    async def _fake_run(**kwargs: Any) -> int:
        seen.update(kwargs)
        return 0

    monkeypatch.setattr(module, "get_sessionmaker", lambda: "sessionmaker")
    monkeypatch.setattr(module, "_build_storage", lambda: (storage, "raw-bucket"))
    monkeypatch.setattr(module, "run", _fake_run)

    code = module.main(["--org-id", "o", "--limit", "3", "--exclude-source-id", "x"])

    assert code == 0
    assert seen["limit"] == 3
    assert seen["exclude_source_ids"] == ["x"]
    assert seen["storage"] is storage
    assert seen["raw_bucket"] == "raw-bucket"
    assert seen["apply"] is False


def test_reingest_rejects_a_limit_below_one(capsys: pytest.CaptureFixture[str]) -> None:
    assert _reingest().main(["--org-id", "o", "--limit", "0"]) == 2
    assert "--limit" in capsys.readouterr().err


def test_reingest_cli_accepts_repeated_exclude_source_id() -> None:
    args, _unknown = (
        _reingest()
        .build_parser()
        .parse_known_args(["--org-id", "o", "--exclude-source-id", "a", "--exclude-source-id", "b"])
    )

    assert vars(args).get("exclude_source_ids") == ["a", "b"]


def test_letter_spaced_run_threshold_is_strict() -> None:
    has_run = _reingest().has_letter_spaced_run

    assert has_run("x y r e a l i z o") is True
    assert has_run("dijo y r e a l z") is True, "six in a row is more than five"
    assert has_run("dijo y r e a l") is False, "five in a row is not more than five"


def test_letter_spaced_run_is_found_in_a_minority_of_a_long_chunk() -> None:
    """RESILIENCE-002: a stored chunk is one line; the share of letter-spaced text is moot."""
    ordinary = " ".join(["palabra"] * 60)
    chunk = f"{ordinary} y r e a l i z o e l a n a l i s i s {ordinary}"

    assert _reingest().has_letter_spaced_run(chunk) is True


def test_rejoined_date_header_no_longer_has_a_letter_spaced_run() -> None:
    """SCOPED-001 convergence: the parser output must stop matching the run predicate."""
    date_header = "F e c h a :  A g o s t o  2 0 2 6"
    has_run = _reingest().has_letter_spaced_run

    assert has_run(date_header) is True, "precondition: the raw header is a candidate"
    assert has_run(pdf_parser.rejoin_letter_spaced_lines(date_header)) is False


def test_letter_spaced_run_breaks_on_digits_and_counts_accented_letters() -> None:
    has_run = _reingest().has_letter_spaced_run

    assert has_run("a b c 1 d e f") is False
    assert has_run("a n á l i s i s") is True
    assert has_run("y a la casa o a e u la puerta") is False


def test_reingest_requires_explicit_org_ids(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = _reingest()

    def _no_database() -> None:
        raise AssertionError("the database must not be touched without --org-id")

    monkeypatch.setattr(module, "get_sessionmaker", _no_database)

    exit_code = module.main([])

    assert exit_code != 0
    err = capsys.readouterr().err
    assert "--org-id" in err
    assert "RLS" in err, "the message must explain why orgs are not enumerated from the DB"
