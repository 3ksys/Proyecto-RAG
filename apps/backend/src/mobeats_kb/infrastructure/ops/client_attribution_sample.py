"""Measure the precision of the client attribution, by hand, for an operator.

Export a reproducible random sample of links for a human to label::

    python -m mobeats_kb.infrastructure.ops.client_attribution_sample \
        --org-id <uuid> --n 100 --seed 7 [--out sample.csv]

then fill the last column (``correcto``: ``si`` / ``no``) and score it::

    python -m mobeats_kb.infrastructure.ops.client_attribution_sample --score sample.csv

Spec: client-catalog-extraction §medicion-de-precision-antes-de-cerrar. Design: Precision.

CLOSING CRITERION (product decision 6): a point estimate >= 0.90 on a sample of 100 links,
reported WITH its Wilson 95% interval and tied to the ``extractor_version`` that was measured.
With n=100 and p=0.90 the interval is about [0.83; 0.94]: n=100 proves the point estimate,
not a bound. A link is INCORRECT when the "client" is Tekiio, a vendor, a placeholder, or the
document is not about that client.

WHY THE SAMPLE IS REPRODUCIBLE
------------------------------
The population is sorted by ``(source_id, client_id)`` BEFORE sampling, so the same seed
over the same catalog gives the same sample whatever order the database returned the rows
in. The CSV carries evidence, mention and the folder path: it is an operator artifact and
never an HTTP response, an SSE event or a span attribute.

THE POPULATION IS WHAT THE INVENTORY LISTS
------------------------------------------
Only links whose source has a ``done`` extraction written by the current
``EXTRACTOR_VERSION`` at the same ``source_version`` as the link are sampled — the same
condition as ``PostgresClientInventoryReader``. Links left by an older extractor, or kept
after the current extractor failed on the source, are neither shown nor measured, and the
exported ``extractor_version`` is the one that actually wrote each sampled link.

ISOLATION. Runs with the app role (``get_engine``: ``mobeats_app``, NOBYPASSRLS); the
transaction arms ``app.current_org_id`` and every query also filters by ``org_id``
explicitly. Only live sources are sampled (``deleted_at IS NULL``).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import io
import math
import random
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, TextIO

import sqlalchemy as sa

from mobeats_kb.application.use_cases.extract_source_clients import EXTRACTOR_VERSION

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from sqlalchemy.ext.asyncio import AsyncEngine

#: The acceptance threshold of the closing criterion (a POINT estimate).
ACCEPTANCE_PRECISION = 0.90

_Z_95 = 1.959963984540054

CSV_COLUMNS = (
    "source_id",
    "client_id",
    "documento",
    "ruta",
    "mencion",
    "evidencia",
    "canonico",
    "extractor_version",
    "correcto",
)

_YES = frozenset({"si", "sí", "s", "1", "true", "yes", "y", "correcto"})
_NO = frozenset({"no", "n", "0", "false", "incorrecto"})

_SET_ORG = sa.text("SELECT set_config('app.current_org_id', :org, true)")

_FETCH_LINKS = sa.text(
    """
    SELECT sc.source_id::text AS source_id,
           sc.client_id::text AS client_id,
           s.name AS document,
           COALESCE((SELECT d.relative_path FROM drive_file_state d
                      WHERE d.source_id = s.id AND d.org_id = s.org_id
                      ORDER BY d.relative_path LIMIT 1), '') AS path,
           sc.mention, sc.evidence, c.canonical_name,
           ce.extractor_version
      FROM source_clients sc
      JOIN sources s ON s.id = sc.source_id AND s.org_id = sc.org_id
      JOIN clients c ON c.id = sc.client_id AND c.org_id = sc.org_id
      JOIN client_extractions ce ON ce.source_id = sc.source_id AND ce.org_id = sc.org_id
                                AND ce.source_version = sc.source_version
                                AND ce.status = 'done'
                                AND ce.extractor_version = :extractor_version
     WHERE sc.org_id = CAST(:org AS uuid) AND s.deleted_at IS NULL
     ORDER BY sc.source_id, sc.client_id
    """
)


@dataclass(frozen=True, slots=True)
class LinkRow:
    source_id: str
    client_id: str
    document: str
    path: str
    mention: str
    evidence: str
    canonical: str
    extractor_version: str


@dataclass(frozen=True, slots=True)
class Label:
    correct: bool | None
    extractor_version: str


@dataclass(frozen=True, slots=True)
class PrecisionReport:
    n: int
    correct: int
    precision: float
    low: float
    high: float
    extractor_versions: tuple[str, ...]
    unlabeled: int = 0


def sample_links(rows: Sequence[LinkRow], n: int, *, seed: int) -> list[LinkRow]:
    """``n`` links drawn without replacement, reproducibly for a given ``seed``."""
    population = sorted(rows, key=lambda r: (r.source_id, r.client_id))
    rng = random.Random(seed)  # noqa: S311 - reproducible sampling, not cryptography
    return rng.sample(population, min(n, len(population)))


#: Leading characters a spreadsheet treats as the start of a formula (OWASP CSV injection).
_FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r")
_GUARD = "'"


def _neutralise(cell: str) -> str:
    """Prefix a cell that a spreadsheet would run as a formula; export only.

    The cells come from documents (name, path, mention, evidence) and are opened by a human
    in Excel/Sheets to be labeled. The guard is undone by ``_restore`` where a value is
    read back (``extractor_version``); ``--score`` reads no other exported cell.
    """
    return _GUARD + cell if cell.startswith(_FORMULA_TRIGGERS) else cell


def _restore(cell: str) -> str:
    """Undo ``_neutralise``: a guard followed by a trigger is the guard, never real content."""
    if cell.startswith(_GUARD) and cell[1:].startswith(_FORMULA_TRIGGERS):
        return cell[1:]
    return cell


def write_sample_csv(rows: Sequence[LinkRow], out: TextIO) -> None:
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for row in rows:
        writer.writerow(
            (
                _neutralise(row.source_id),
                _neutralise(row.client_id),
                _neutralise(row.document),
                _neutralise(row.path),
                _neutralise(row.mention),
                _neutralise(row.evidence),
                _neutralise(row.canonical),
                _neutralise(row.extractor_version),
                "",
            )
        )


def read_labels(source: TextIO) -> list[Label]:
    """Parse a labeled CSV. A blank ``correcto`` is unlabeled; anything unknown is an error."""
    labels: list[Label] = []
    for record in csv.DictReader(source):
        raw = (record.get("correcto") or "").strip().casefold()
        if not raw:
            correct: bool | None = None
        elif raw in _YES:
            correct = True
        elif raw in _NO:
            correct = False
        else:
            raise ValueError(f"unrecognised label {raw!r} for source {record.get('source_id')}")
        version = _restore(record.get("extractor_version") or "")
        labels.append(Label(correct=correct, extractor_version=version))
    return labels


def wilson_interval(successes: int, n: int, z: float = _Z_95) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion (95% by default)."""
    if n <= 0:
        raise ValueError("Wilson interval needs at least one label")
    p = successes / n
    z2 = z * z
    denominator = 1 + z2 / n
    center = (p + z2 / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denominator
    return max(0.0, center - half), min(1.0, center + half)


def precision_report(
    labels: Sequence[bool], *, extractor_versions: Collection[str], unlabeled: int = 0
) -> PrecisionReport:
    n = len(labels)
    correct = sum(1 for label in labels if label)
    low, high = wilson_interval(correct, n)
    return PrecisionReport(
        n=n,
        correct=correct,
        precision=correct / n,
        low=low,
        high=high,
        extractor_versions=tuple(sorted(extractor_versions)),
        unlabeled=unlabeled,
    )


def render_report(report: PrecisionReport) -> str:
    versions = ", ".join(report.extractor_versions) or "(unknown)"
    lines = [
        "Client attribution precision (Wilson 95% interval)",
        f"extractor_version: {versions}",
    ]
    if len(report.extractor_versions) > 1:
        lines.append(
            "WARNING: MIXED extractor versions in the sample — it measures none of them; "
            "re-sample after re-running the backfill with a single version."
        )
    lines += [
        f"labeled links: {report.n} (unlabeled: {report.unlabeled})",
        f"correct: {report.correct}",
        f"precision: {report.precision:.2f}",
        f"interval: [{report.low:.2f}; {report.high:.2f}]",
        (
            f"acceptance (point estimate >= {ACCEPTANCE_PRECISION:.2f}): "
            f"{'MET' if report.precision >= ACCEPTANCE_PRECISION else 'NOT MET'}"
        ),
    ]
    return "\n".join(lines)


async def fetch_links(engine: AsyncEngine, org_id: str) -> list[LinkRow]:
    async with engine.begin() as conn:
        await conn.execute(_SET_ORG, {"org": org_id})
        rows = (
            await conn.execute(
                _FETCH_LINKS, {"org": org_id, "extractor_version": EXTRACTOR_VERSION}
            )
        ).fetchall()
    return [
        LinkRow(
            source_id=str(r.source_id),
            client_id=str(r.client_id),
            document=str(r.document),
            path=str(r.path),
            mention=str(r.mention),
            evidence=str(r.evidence),
            canonical=str(r.canonical_name),
            extractor_version=str(r.extractor_version),
        )
        for r in rows
    ]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m mobeats_kb.infrastructure.ops.client_attribution_sample",
        description="Export a reproducible sample of client links, or score a labeled one.",
    )
    parser.add_argument("--org-id", dest="org_id")
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", help="CSV path (default: stdout)")
    parser.add_argument("--score", metavar="LABELED_CSV", help="score a labeled sample")
    return parser


def validate_args(args: argparse.Namespace) -> str | None:
    if args.score:
        return None
    if not args.org_id:
        return "--org-id is required to export a sample (or use --score <labeled.csv>)."
    try:
        uuid.UUID(args.org_id)
    except ValueError:
        return f"--org-id is not a UUID: {args.org_id!r}"
    if args.n < 1:
        return "--n must be at least 1."
    return None


def score(path: str, out: TextIO) -> int:
    with open(path, encoding="utf-8", newline="") as fh:
        labels = read_labels(fh)
    labeled = [label for label in labels if label.correct is not None]
    if not labeled:
        print("No labeled rows: fill the `correcto` column (si/no) first.", file=sys.stderr)
        return 2
    report = precision_report(
        [bool(label.correct) for label in labeled],
        extractor_versions={label.extractor_version for label in labeled},
        unlabeled=len(labels) - len(labeled),
    )
    print(render_report(report), file=out)
    return 0


def _write_sample_file(path: str, sample: Sequence[LinkRow]) -> None:
    buffer = io.StringIO()
    write_sample_csv(sample, buffer)
    Path(path).write_text(buffer.getvalue(), encoding="utf-8", newline="")


async def _export(args: argparse.Namespace) -> int:
    from mobeats_kb.infrastructure.persistence.postgres.session import get_engine

    rows = await fetch_links(get_engine(), args.org_id)
    sample = sample_links(rows, args.n, seed=args.seed)
    if args.out:
        await asyncio.to_thread(_write_sample_file, args.out, sample)
    else:
        write_sample_csv(sample, sys.stdout)
    print(
        f"exported {len(sample)} of {len(rows)} links (seed={args.seed})",
        file=sys.stderr,
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    error = validate_args(args)
    if error is not None:
        print(error, file=sys.stderr)
        return 2
    if args.score:
        return score(args.score, sys.stdout)
    return asyncio.run(_export(args))


if __name__ == "__main__":
    sys.exit(main())
