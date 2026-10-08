"""Operator CLI guards of the letter-spaced PDF reingest (spec pdf-letter-spaced-reingest).

No database here: these two contracts must hold BEFORE anything touches one.
"""

from __future__ import annotations

import importlib
from types import ModuleType

import pytest

from mobeats_kb.infrastructure.parsers import pdf_parser

_MODULE = "mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs"


def _reingest() -> ModuleType:
    # Imported at call time so a missing module fails the test, not the collection.
    return importlib.import_module(_MODULE)


def test_reingest_predicate_is_the_parser_predicate() -> None:
    """One definition, imported — a copy would drift from what the parser fixes."""
    assert _reingest().is_letter_spaced_line is pdf_parser.is_letter_spaced_line


def test_reingest_cli_accepts_repeated_exclude_source_id() -> None:
    args, _unknown = (
        _reingest()
        .build_parser()
        .parse_known_args(["--org-id", "o", "--exclude-source-id", "a", "--exclude-source-id", "b"])
    )

    assert vars(args).get("exclude_source_ids") == ["a", "b"]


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
