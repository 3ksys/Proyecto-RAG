"""CLI of the access report.

    python -m mobeats_kb.infrastructure.ops.access_report --org-id <uuid> [--format text|json]

Exit codes: 0 report written; 1 the organization has no areas (or does not exist,
which under RLS looks the same); 2 bad arguments.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from collections.abc import Sequence
from typing import TextIO

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.infrastructure.ops.access_report.core import build_report
from mobeats_kb.infrastructure.ops.access_report.loader import load_snapshot
from mobeats_kb.infrastructure.ops.access_report.render import render_json, render_text

FORMATS = ("text", "json")


def _org_id(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"--org-id debe ser un UUID válido: {value!r}") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m mobeats_kb.infrastructure.ops.access_report",
        description=(
            "Reporte de accesos de solo lectura: colecciones, matriz Área + Nivel y "
            "usuarios, con lo que cada uno alcanza."
        ),
    )
    parser.add_argument("--org-id", required=True, type=_org_id, help="UUID de la organización")
    parser.add_argument("--format", choices=FORMATS, default="text", help="text (default) o json")
    return parser


async def run(
    *,
    org_id: str,
    fmt: str,
    sessionmaker: async_sessionmaker[AsyncSession],
    out: TextIO,
    err: TextIO,
) -> int:
    snapshot = await load_snapshot(sessionmaker, org_id)
    if not snapshot.areas:
        print(
            f"La organización {org_id} no tiene áreas (o no existe): no hay accesos que reportar.",
            file=err,
        )
        return 1
    report = build_report(snapshot)
    out.write(render_json(report) if fmt == "json" else render_text(report))
    return 0


async def _main_async(args: argparse.Namespace) -> int:
    # Imported here so `--help` and argument errors need no database settings.
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )

    try:
        return await run(
            org_id=args.org_id,
            fmt=args.format,
            sessionmaker=get_sessionmaker(),
            out=sys.stdout,
            err=sys.stderr,
        )
    finally:
        await get_engine().dispose()


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return asyncio.run(_main_async(args))
