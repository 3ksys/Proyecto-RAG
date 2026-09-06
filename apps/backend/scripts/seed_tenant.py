"""Seed the local tenant (org + collection) into Postgres — local dev only.

NOMBRE HEREDADO: los flags siguen diciendo ``--project-id`` / ``--project-name``
porque son los mismos ids que el realm de Keycloak pone en el token de
``analyst-local``, y renombrar el flag sin renombrar el realm rompe el enlace.
La TABLA si se renombro (``projects`` -> ``collections``, Migracion 1): el
INSERT de abajo apuntaba a una tabla inexistente desde ese rename.

WHY THIS EXISTS
---------------
The Keycloak realm seeds the USER (``analyst-local``) with ``org_id`` / ``project_ids``
claims baked into its JWT, but NOTHING seeds the matching rows in Postgres. The
``sources`` table has FKs to ``orgs(id)`` and ``collections(id, org_id)`` — so without
these rows the very first ``POST /sources`` fails with a ForeignKeyViolationError.
This script closes that gap. It is IDEMPOTENT (ON CONFLICT) — safe to re-run.

THE IDs ARE FIXED, NOT FREE
---------------------------
``--org-id`` / ``--project-id`` MUST match the values the Keycloak realm puts in the
``analyst-local`` token (``charts/mobeats-kb/realm/mobeats-realm.json``). Change them
and the RLS GUC won't match the token → the user is locked out of its own data.
Only the human-readable ``--org-name`` / ``--project-name`` are free.

RLS NOTE
--------
``orgs`` / ``collections`` have ``FORCE ROW LEVEL SECURITY``, so even the table owner is
filtered. We set the tenant GUC (``app.current_org_id``) via ``set_config(..., is_local=true)``
inside the transaction so the INSERT passes the ``WITH CHECK`` policy (id/org_id = GUC).

RUN
---
    cd apps/backend
    task pf:postgres          # in another terminal — needs Postgres on localhost:5432
    uv run --env-file .env python scripts/seed_tenant.py \
        --org-name "Tekiio" --project-name "Knowledge Base"

    # or via Taskfile:
    task backend:seed:tenant
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

import asyncpg

from mobeats_kb.infrastructure.persistence.postgres.dsn import (
    HOW_TO_ENCODE,
    credentials_encoding_refusal,
    dsn_for_asyncpg,
)

# Windows consoles default to cp1252, which raises UnicodeEncodeError on non-ASCII
# output. Force UTF-8 so prints never crash the script.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

# IDs from the Keycloak realm (analyst-local token). DO NOT change unless you also
# change the realm — they MUST match or RLS locks the user out of its own data.
DEFAULT_ORG_ID = "00000000-0000-0000-0000-0000000000a1"
DEFAULT_PROJECT_ID = "00000000-0000-0000-0000-0000000000b1"


async def seed(org_id: str, project_id: str, org_name: str, project_name: str) -> None:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        sys.exit(
            "ERROR: DATABASE_URL no está seteada.\n"
            "Corré con:  uv run --env-file .env python scripts/seed_tenant.py ..."
        )

    # ANTES de conectar, no en un `except`: con un `@` crudo en la password el
    # fallo es `socket.gaierror`, que ES un `OSError`, asi que el bloque de abajo
    # ya lo atrapaba y contestaba "¿Levantaste el port-forward?" — mandando a
    # mirar la red cuando el problema es el DSN. Ver el docstring de `dsn.py`.
    refusal = credentials_encoding_refusal(database_url)
    if refusal:
        sys.exit(refusal)

    try:
        conn = await asyncpg.connect(dsn_for_asyncpg(database_url))
    except ValueError as exc:
        # `ValueError` NO es `OSError` ni `PostgresError`: sin esta rama, un `?`
        # en la password sale como traceback crudo de `parse_qs`. Es el fallo
        # real de `reset:dev-seed` contra dev el 2026-09-05.
        sys.exit(f"ERROR: DATABASE_URL no se pudo parsear como DSN ({exc}).\n\n{HOW_TO_ENCODE}\n")
    except (OSError, asyncpg.PostgresError) as exc:
        sys.exit(
            f"ERROR: no me pude conectar a Postgres ({exc}).\n"
            "¿Levantaste el port-forward?  →  task pf:postgres"
        )

    try:
        async with conn.transaction():
            # Set the tenant GUC (txn-local) so FORCE RLS WITH CHECK passes on INSERT.
            await conn.execute("SELECT set_config('app.current_org_id', $1, true)", org_id)

            await conn.execute(
                """
                INSERT INTO orgs (id, name) VALUES ($1, $2)
                ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name
                """,
                org_id,
                org_name,
            )
            await conn.execute(
                """
                INSERT INTO collections (id, org_id, name) VALUES ($1, $2, $3)
                ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name
                """,
                project_id,
                org_id,
                project_name,
            )
    finally:
        await conn.close()

    print("✓ Tenant sembrado en Postgres (idempotente — re-ejecutá sin miedo):")
    print(f"    org      id={org_id}   name={org_name!r}")
    print(f"    project  id={project_id}   org={org_id}   name={project_name!r}")
    print("\nEstos IDs matchean el token de analyst-local. Ya podés correr:")
    print("    uv run --env-file .env python scripts/seed_source.py <archivos...>")


def main() -> None:
    p = argparse.ArgumentParser(
        description="Seed org + project (tenant) into Postgres for local dev (idempotent).",
    )
    p.add_argument(
        "--org-name", default="Tekiio", help="Nombre legible de la org (default: Tekiio)"
    )
    p.add_argument(
        "--project-name",
        default="Knowledge Base",
        help="Nombre legible del project (default: 'Knowledge Base')",
    )
    p.add_argument(
        "--org-id",
        default=DEFAULT_ORG_ID,
        help="(avanzado) UUID de la org — DEBE matchear el realm de Keycloak",
    )
    p.add_argument(
        "--project-id",
        default=DEFAULT_PROJECT_ID,
        help="(avanzado) UUID del project — DEBE matchear el realm de Keycloak",
    )
    args = p.parse_args()
    asyncio.run(seed(args.org_id, args.project_id, args.org_name, args.project_name))


if __name__ == "__main__":
    main()
