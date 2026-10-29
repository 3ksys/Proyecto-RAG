"""tabular_formats — closed set of MIME content types considered tabular.

Design D2: tabularity comes from ``sources.config->>'content_type'``, the SAME
key that selects the parser at ingest (`parser_factory._REGISTRY`). This module
is pure (no `infrastructure` import — `rag/` MUST NOT import `infrastructure`,
where the real registry lives) and MUST be kept in sync with that registry by
a dedicated tripwire test (`tests/unit/rag/test_tabular_formats.py`) that
imports the real registry and fails if a new entry is neither listed here nor
explicitly excluded there.

Hexagonal rule: MUST NOT import mobeats_kb.infrastructure or any vendor SDK.
"""

from __future__ import annotations

TABULAR_CONTENT_TYPES: frozenset[str] = frozenset(
    {
        # JSON: flattens to `key.path: value` lines — one row-equivalent per leaf.
        "application/json",
        # XLSX: one spreadsheet row projected per rendered line (ingest-xlsx-source-type).
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        # CSV: one row projected per rendered line, same C1 shape as XLSX
        # (ingest-csv-source-type). Product decision P1 (NOT user-confirmed):
        # the aggregation guard declines aggregate-style queries over CSV
        # sources, consistent with JSON and XLSX.
        "text/csv",
        # XLS: legacy Excel projected row by row in the XLSX C1 format, byte for
        # byte (ingesta-xls), so it is tabular for the same reason as XLSX.
        "application/vnd.ms-excel",
    }
)
