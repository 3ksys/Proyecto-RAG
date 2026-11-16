"""Unit tests: the CLI contract of the re-enqueue command (no database, no queue).

The behaviour against real rows (selection, the conditional ``failed -> queued`` flip,
the restore on a failed enqueue) lives in
``tests/integration/test_reenqueue_failed_sources.py``: a SQL predicate can only be
proven against Postgres.

Spec: ingestion-pipeline §comando-de-reencolado-de-fuentes-fallidas.
"""

from __future__ import annotations

import pytest

from mobeats_kb.infrastructure.ops.reenqueue_failed_sources import (
    build_ingest_payload,
    build_parser,
    main,
    validate_args,
)


def _validate(argv: list[str]) -> str | None:
    return validate_args(build_parser().parse_args(argv))


def test_reenqueue_requires_org_id_and_exits_2_without_touching_anything(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["--source-id", "33333333-3333-3333-3333-333333333333"]) == 2
    assert "--org-id is required" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        ["--org-id", "o"],
        ["--org-id", "o", "--source-id", "s", "--collection-id", "c"],
        ["--org-id", "o", "--source-id", "s", "--failure-code", "embedding_throttled"],
    ],
    ids=["no-selector", "both-selectors", "failure-code-without-collection"],
)
def test_reenqueue_rejects_an_ambiguous_selection(argv: list[str]) -> None:
    assert _validate(argv) is not None


@pytest.mark.parametrize(
    "argv",
    [
        ["--org-id", "o", "--source-id", "s1", "--source-id", "s2", "--dry-run"],
        ["--org-id", "o", "--collection-id", "c", "--failure-code", "embedding_throttled"],
    ],
    ids=["repeated-source-id", "collection-with-code"],
)
def test_reenqueue_accepts_each_documented_selector(argv: list[str]) -> None:
    assert _validate(argv) is None


def test_reenqueue_payload_leaves_the_stored_diagnostic_out() -> None:
    from mobeats_kb.infrastructure.ops.reenqueue_failed_sources import SourceRow

    row = SourceRow(
        id="s",
        org_id="o",
        collection_id="c",
        name="doc.txt",
        source_type="google_drive",
        status="failed",
        config={"type": "google_drive", "file_id": "f", "error": "embedding_throttled: x"},
        storage_key="o/s/doc.txt",
    )

    assert build_ingest_payload(row) == {
        "org_id": "o",
        "project_ids": ["c"],
        "source_id": "s",
        "source_type": "google_drive",
        "config": {"type": "google_drive", "file_id": "f"},
        "storage_key": "o/s/doc.txt",
    }
    assert row.failure_code == "embedding_throttled"
