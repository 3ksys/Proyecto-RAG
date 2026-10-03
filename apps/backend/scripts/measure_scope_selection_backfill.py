"""Measure, READ-ONLY, what migration ``a6b7c8d9e0f1`` would do to a real database.

consulta-multi-area-coleccion, unit 2.5 (design "Riesgos" and "Preguntas
abiertas"). Run it against ``dev`` BEFORE merging the migration, and copy the
two numbers into Engram and the PR description:

1. How many legacy turns the Q2 provenance backfill (design D6) would leave
   VISIBLE (every citation resolves to exactly one live collection), WITHOUT
   CITATIONS (``sources = []``, always visible) and HIDDEN as uncertain
   (``NULL``: a citation matching zero or several collections).
2. The maximum number of areas in one organization, against the selection cap
   ``MAX_SCOPE_ENTRIES = 100`` (design D2).

USAGE
-----
    cd apps/backend
    uv run --env-file .env python scripts/measure_scope_selection_backfill.py

    # Only print the SQL (to run it by hand in psql, inside BEGIN READ ONLY):
    uv run python scripts/measure_scope_selection_backfill.py --print-sql

WHAT IT NEVER DOES
------------------
It writes nothing: the whole run is ONE ``READ ONLY`` transaction that is
rolled back. It does NOT reuse the migration's ``NO FORCE`` trick, because that
is DDL. Instead it sets ``row_security = off``: if the connecting role is still
subject to RLS (the ``dev`` RDS master is: owner, no superuser, no
``BYPASSRLS``), Postgres RAISES instead of filtering, and the script exits 2
saying so. A measurement that silently counted ZERO rows under RLS would be the
exact false comfort this unit exists to prevent. Connect with a role that
bypasses RLS (or run the printed SQL as one).

The classification SQL mirrors ``_BACKFILL_PROVENANCE_SQL`` and
``_BACKFILL_NO_CITATIONS_SQL`` of the migration, as a SELECT over the
PRE-migration schema (it reads only ``conversation_messages.sources`` and
``sources``). It must stay in step with them; the migration's own integration
test (``test_migration_backfills_legacy_turn_provenance_with_the_q2_rule``) is
what pins the rule.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

#: The selection cap of the domain (``domain/value_objects/scope.py``), repeated
#: so the script runs without importing the application.
MAX_SCOPE_ENTRIES = 100

CLASSIFY_TURNS_SQL = """
WITH cited AS (
    SELECT m.id AS message_id, m.org_id, c.citation ->> 'source_url' AS url
    FROM conversation_messages m
    CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(m.sources) = 'array' THEN m.sources ELSE '[]'::jsonb END
    ) AS c(citation)
),
resolved AS (
    SELECT ct.message_id,
           (SELECT count(DISTINCT s.collection_id)
              FROM sources s
             WHERE s.org_id = ct.org_id
               AND s.deleted_at IS NULL
               AND s.source_url = ct.url
               AND ct.url <> '') AS matches
    FROM cited ct
),
per_turn AS (
    SELECT message_id, bool_and(matches = 1) AS certain
    FROM resolved
    GROUP BY message_id
)
SELECT
    count(*) FILTER (WHERE p.certain) AS visible,
    count(*) FILTER (
        WHERE jsonb_typeof(m.sources) = 'array' AND jsonb_array_length(m.sources) = 0
    ) AS no_citations,
    count(*) FILTER (
        WHERE NOT coalesce(p.certain, false)
          AND NOT (jsonb_typeof(m.sources) = 'array' AND jsonb_array_length(m.sources) = 0)
    ) AS hidden_uncertain,
    count(*) AS total
FROM conversation_messages m
LEFT JOIN per_turn p ON p.message_id = m.id
"""

MAX_AREAS_PER_ORG_SQL = """
SELECT coalesce(max(n), 0) AS max_areas, count(*) AS orgs_with_areas
FROM (SELECT org_id, count(*) AS n FROM areas GROUP BY org_id) AS per_org
"""


async def _measure(database_url: str) -> int:
    engine = create_async_engine(database_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            try:
                # The connection auto-begins on this first statement, so the
                # READ ONLY applies to the whole measurement (a literal
                # `BEGIN READ ONLY` here would only warn "already in progress").
                await conn.execute(sa.text("SET TRANSACTION READ ONLY"))
                await conn.execute(sa.text("SET LOCAL row_security = off"))
                turns = (await conn.execute(sa.text(CLASSIFY_TURNS_SQL))).one()
                areas = (await conn.execute(sa.text(MAX_AREAS_PER_ORG_SQL))).one()
            except DBAPIError as exc:
                if "row-level security" in str(exc).lower():
                    print(
                        "REFUSED: the connecting role is subject to RLS, so these counts would be "
                        "filtered (likely to zero). Connect with a role that bypasses RLS.",
                        file=sys.stderr,
                    )
                    return 2
                raise
            finally:
                await conn.rollback()
    finally:
        await engine.dispose()

    print(
        f"turns: visible={turns.visible} no_citations={turns.no_citations} "
        f"hidden_uncertain={turns.hidden_uncertain} total={turns.total}"
    )
    print(
        f"areas: max_per_org={areas.max_areas} orgs_with_areas={areas.orgs_with_areas} "
        f"cap={MAX_SCOPE_ENTRIES} within_cap={areas.max_areas <= MAX_SCOPE_ENTRIES}"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--print-sql", action="store_true", help="print the SQL and exit")
    args = parser.parse_args()
    if args.print_sql:
        print("-- run inside: BEGIN READ ONLY; SET LOCAL row_security = off; ... ROLLBACK;")
        print(CLASSIFY_TURNS_SQL.strip() + ";\n")
        print(MAX_AREAS_PER_ORG_SQL.strip() + ";")
        return 0
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is not set (use: uv run --env-file .env ...)", file=sys.stderr)
        return 2
    return asyncio.run(_measure(database_url))


if __name__ == "__main__":
    sys.exit(main())
