"""Unit: the attribution sample export and the precision report (design: Precision).

Spec: client-catalog-extraction §medicion-de-precision-antes-de-cerrar
  - the same seed gives the same sample;
  - 90 correct labels out of 100 give precision 0.90 and a Wilson 95% interval of about
    [0.83; 0.94], and the report names the ``extractor_version`` it measured.
"""

from __future__ import annotations

import io
import random

import pytest

from mobeats_kb.infrastructure.ops.client_attribution_sample import (
    CSV_COLUMNS,
    LinkRow,
    precision_report,
    read_labels,
    render_report,
    sample_links,
    wilson_interval,
    write_sample_csv,
)


def _rows(count: int = 300) -> list[LinkRow]:
    return [
        LinkRow(
            source_id=f"00000000-0000-0000-0000-{i:012d}",
            client_id=f"11111111-1111-1111-1111-{i % 40:012d}",
            document=f"doc-{i}.pdf",
            path=f"Clientes/Area/{i % 7}/doc-{i}.pdf",
            mention=f"Cliente {i % 40}",
            evidence=f"BRD de Cliente {i % 40}",
            canonical=f"Cliente {i % 40}",
            extractor_version="v1",
        )
        for i in range(count)
    ]


def test_attribution_sample_is_reproducible_by_seed() -> None:
    rows = _rows()
    shuffled = list(rows)
    random.Random(99).shuffle(shuffled)

    first = sample_links(rows, 100, seed=7)
    second = sample_links(rows, 100, seed=7)
    from_shuffled_input = sample_links(shuffled, 100, seed=7)
    other_seed = sample_links(rows, 100, seed=8)

    assert len(first) == 100 and len({r.source_id for r in first}) == 100
    assert first == second
    assert first == from_shuffled_input, "the sample must not depend on the order rows arrive in"
    assert first != other_seed

    def export(sample: list[LinkRow]) -> str:
        buffer = io.StringIO()
        write_sample_csv(sample, buffer)
        return buffer.getvalue()

    assert export(first) == export(second)


def test_attribution_sample_never_exceeds_the_population() -> None:
    rows = _rows(12)
    assert len(sample_links(rows, 100, seed=1)) == 12
    assert sample_links([], 100, seed=1) == []


def test_the_sample_csv_round_trips_into_labels() -> None:
    sample = sample_links(_rows(10), 4, seed=3)
    buffer = io.StringIO()
    write_sample_csv(sample, buffer)
    lines = buffer.getvalue().splitlines()
    assert lines[0].split(",")[-1] == "correcto", "the human fills the last column"
    assert len(lines) == 1 + 4

    labeled = "\n".join(
        [lines[0]] + [line + ("si" if i % 2 == 0 else "no") for i, line in enumerate(lines[1:])]
    )
    labels = read_labels(io.StringIO(labeled))
    assert [label.correct for label in labels] == [True, False, True, False]
    assert {label.extractor_version for label in labels} == {"v1"}


def test_attribution_precision_reports_wilson_interval() -> None:
    labels = [True] * 90 + [False] * 10

    report = precision_report(labels, extractor_versions={"v1"})

    assert report.n == 100 and report.correct == 90
    assert report.precision == pytest.approx(0.90)
    assert report.low == pytest.approx(0.826, abs=0.001)
    assert report.high == pytest.approx(0.945, abs=0.001)
    text = render_report(report)
    assert "0.90" in text and "[0.83; 0.94]" in text
    assert "v1" in text, "the report must name the extractor_version it measured"
    assert "100" in text


def test_wilson_interval_edges() -> None:
    low, high = wilson_interval(10, 10)
    assert low == pytest.approx(0.7224, abs=0.001) and high == pytest.approx(1.0)
    low, high = wilson_interval(0, 10)
    assert low == pytest.approx(0.0) and high == pytest.approx(0.2776, abs=0.001)
    with pytest.raises(ValueError, match="at least one label"):
        wilson_interval(0, 0)


def test_precision_report_flags_a_mixed_extractor_version_sample() -> None:
    report = precision_report([True, False], extractor_versions={"v1", "v2"})

    assert "v1" in render_report(report) and "v2" in render_report(report)
    assert "MIXED" in render_report(report), "a sample over two versions measures neither"


def test_unrecognised_label_is_an_error_not_a_silent_skip() -> None:
    header = (
        "source_id,client_id,documento,ruta,mencion,evidencia,canonico,extractor_version,correcto\n"
    )
    row = "s,c,d,r,m,e,k,v1,quizas\n"
    with pytest.raises(ValueError, match="quizas"):
        read_labels(io.StringIO(header + row))


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


@pytest.mark.parametrize("prefix", _FORMULA_PREFIXES)
def test_the_sample_csv_neutralises_formula_cells(prefix: str) -> None:
    """Document-derived cells starting with a formula trigger are prefixed with ``'``."""
    import csv

    row = LinkRow(
        source_id="00000000-0000-0000-0000-000000000001",
        client_id="11111111-1111-1111-1111-000000000001",
        document=f"{prefix}HYPERLINK(1).pdf",
        path=f"{prefix}path",
        mention=f"{prefix}mention",
        evidence=f"{prefix}evidence",
        canonical=f"{prefix}canonical",
        extractor_version="v1",
    )
    buffer = io.StringIO()
    write_sample_csv([row], buffer)

    cells = list(csv.reader(io.StringIO(buffer.getvalue(), newline=""), strict=True))[1]
    exported = dict(zip(CSV_COLUMNS, cells, strict=True))
    for column, original in (
        ("documento", row.document),
        ("ruta", row.path),
        ("mencion", row.mention),
        ("evidencia", row.evidence),
        ("canonico", row.canonical),
    ):
        assert exported[column] == "'" + original, column
    assert exported["extractor_version"] == "v1", "a benign cell is untouched"


def test_the_sample_csv_leaves_ordinary_cells_untouched() -> None:
    import csv

    buffer = io.StringIO()
    write_sample_csv(_rows(1), buffer)
    cells = next(csv.reader(io.StringIO(buffer.getvalue().split("\n", 1)[1])))
    assert cells[2:7] == [
        "doc-0.pdf",
        "Clientes/Area/0/doc-0.pdf",
        "Cliente 0",
        "BRD de Cliente 0",
        "Cliente 0",
    ]


def test_neutralised_cells_do_not_corrupt_the_labels_read_back() -> None:
    """Round trip: the operator labels the exported CSV and ``--score`` still reads it right."""
    import csv

    row = LinkRow(
        source_id="s",
        client_id="c",
        document="=cmd|' /C calc'!A0",
        path="+p",
        mention="-m",
        evidence="@e",
        canonical="=c",
        extractor_version="=v2",
    )
    buffer = io.StringIO()
    write_sample_csv([row, row], buffer)
    records = list(csv.reader(io.StringIO(buffer.getvalue())))
    records[1][-1], records[2][-1] = "si", "no"
    labeled = io.StringIO()
    csv.writer(labeled, lineterminator="\n").writerows(records)

    labels = read_labels(io.StringIO(labeled.getvalue()))

    assert [label.correct for label in labels] == [True, False]
    assert {label.extractor_version for label in labels} == {"=v2"}, "the guard prefix is undone"
