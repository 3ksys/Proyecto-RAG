"""Renderers of the access report: ``text`` (default, neutral Spanish) and ``json``.

COMPACTION IS A RULE, NOT A HEURISTIC
-------------------------------------
A subject that holds ``P`` in EVERY area of the organization prints it once, as
"P en todas las áreas", followed only by the areas where it holds MORE than ``P``.
Any other subject prints every area it reaches. The JSON output is never
compacted: it carries the full per-area folders.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Sequence

from mobeats_kb.infrastructure.ops.access_report.core import AccessReport, SubjectAccess

PUBLIC_EVERYWHERE = "P en todas las áreas"
NOTHING = "(nada)"


def format_folders(access: SubjectAccess, area_names: Sequence[str]) -> str:
    """One subject's folders on one line, compacted per the rule above."""
    with_public = {f.area for f in access.folders if "P" in f.sensitivities}
    if area_names and set(area_names) <= with_public:
        extra = [
            f"{f.area}:{''.join(f.sensitivities)}"
            for f in access.folders
            if f.sensitivities != ("P",)
        ]
        return f"{PUBLIC_EVERYWHERE} + {'; '.join(extra)}" if extra else PUBLIC_EVERYWHERE
    listed = "; ".join(f"{f.area}:{''.join(f.sensitivities)}" for f in access.folders)
    return listed or NOTHING


def _table(rows: Sequence[Sequence[str]]) -> list[str]:
    if not rows:
        return ["  (ninguno)"]
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return [
        "  " + "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip()
        for row in rows
    ]


def render_text(report: AccessReport) -> str:
    lines = [
        f"Reporte de accesos — organización {report.org_id}",
        "Sensibilidades: P = Público interno, R = Restringido, C = Confidencial.",
        "docs = documentos indexados que el sujeto puede consultar.",
        "",
        "== 1. Colecciones (área / sensibilidad / fuentes activas / indexadas)",
    ]
    lines += _table(
        [
            (
                c.area or "(sin área)",
                c.sensitivity or "-",
                c.name,
                f"activas={c.active_sources}",
                f"indexadas={c.indexed_sources}",
            )
            for c in report.collections
        ]
    )

    lines += ["", "== 2. Matriz configurada (Área + Nivel -> carpetas habilitadas)"]
    lines += _table(
        [
            (
                f"{m.subject} ({m.alias})" if m.alias else m.subject,
                "->",
                format_folders(m.access, report.area_names),
                f"docs={m.access.indexed_docs}",
            )
            for m in report.matrix
        ]
    )

    lines += ["", "== 3. Usuarios (nombre / estado / sujeto -> lo que alcanza)"]
    lines += _table(
        [
            (
                u.display_name,
                u.status,
                u.subject,
                "->",
                format_folders(u.access, report.area_names),
                f"docs={u.access.indexed_docs}",
            )
            for u in report.users
        ]
    )

    lines += ["", "== Observaciones"]
    if report.flags:
        lines += [f"  - {flag.message}" for flag in report.flags]
    else:
        lines.append("  (ninguna)")
    return "\n".join(lines) + "\n"


def render_json(report: AccessReport) -> str:
    payload = dataclasses.asdict(report)
    del payload["area_names"]  # an input of the compaction, not part of the contract
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
