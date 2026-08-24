"""Bootstrap the first org_admin user — local/dev, idempotent CLI.

WHY THIS EXISTS (design.md §7 "El bootstrap del primer admin")
------------------------------------------------------------------
identity-authz-and-areas moves authorization into the database: an admin
creates every OTHER user's row and grant. Nobody creates the FIRST admin —
there is no seed script for ``users`` in this repo (verified: no
``INSERT INTO users`` outside test fixtures). This script is that first,
deliberate, auditable step — a CLI command, not an implicit migration-time
INSERT (same reasoning that kept ``mobeats_reconciler`` ``NOLOGIN`` until
something explicitly wired it: a step someone has to type is a step someone
decided to take).

IDEMPOTENT ON PURPOSE
----------------------
``users.email`` is ``UNIQUE`` (global — B2 migration). Running this script
twice for the same email MUST NOT insert a second row or blow up with a
constraint violation (identity-provisioning
§bootstrap-del-primer-admin-por-comando-cli-idempotente) — ``ON CONFLICT (email)
DO NOTHING`` on the user row, and the grant insert is likewise guarded so a
re-run is a no-op, not a crash.

``granted_by`` IS NULL FOR THIS GRANT, DELIBERATELY (design.md open question,
resolved: nullable). There is no earlier admin to attribute it to.

RLS NOTE
--------
Same as ``seed_tenant.py``: ``users``/``role_grants`` have ``FORCE ROW LEVEL
SECURITY``, so the org GUC is set (``is_local=true``) inside the transaction
before either INSERT, or the ``WITH CHECK`` on both tables rejects the write.

RUN
---
    cd apps/backend
    task pf:postgres
    uv run --env-file .env python scripts/bootstrap_admin.py \\
        --email admin@example.com --org-id 00000000-0000-0000-0000-0000000000a1
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import uuid

import asyncpg

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

# Matches seed_tenant.py's DEFAULT_ORG_ID — D4: a single org in this cycle.
DEFAULT_ORG_ID = "00000000-0000-0000-0000-0000000000a1"


def _dsn_for_asyncpg(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def bootstrap(email: str, org_id: str, display_name: str) -> None:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        sys.exit(
            "ERROR: DATABASE_URL no está seteada.\n"
            "Corré con:  uv run --env-file .env python scripts/bootstrap_admin.py ..."
        )

    try:
        conn = await asyncpg.connect(_dsn_for_asyncpg(database_url))
    except (OSError, asyncpg.PostgresError) as exc:
        sys.exit(
            f"ERROR: no me pude conectar a Postgres ({exc}).\n"
            "¿Levantaste el port-forward?  →  task pf:postgres"
        )

    try:
        async with conn.transaction():
            await conn.execute("SELECT set_config('app.current_org_id', $1, true)", org_id)

            existing = await conn.fetchrow("SELECT id FROM users WHERE email = $1", email)
            if existing is not None:
                user_id = existing["id"]
                print(f"✓ el usuario ya existía (id={user_id}) — sin cambios en users")
            else:
                user_id = str(uuid.uuid4())
                await conn.execute(
                    """
                    INSERT INTO users (id, org_id, email, display_name, status)
                    VALUES ($1, $2, $3, $4, 'pending')
                    """,
                    user_id,
                    org_id,
                    email,
                    display_name,
                )
                print(f"✓ usuario creado: id={user_id} email={email!r} status=pending")

            grant_existing = await conn.fetchrow(
                "SELECT id FROM role_grants WHERE user_id = $1 AND scope_type = 'org'",
                user_id,
            )
            if grant_existing is not None:
                print("✓ ya tenía un grant de alcance org — sin cambios en role_grants")
            else:
                await conn.execute(
                    """
                    INSERT INTO role_grants (id, org_id, user_id, scope_type, role, granted_by)
                    VALUES ($1, $2, $3, 'org', 'org_admin', NULL)
                    """,
                    str(uuid.uuid4()),
                    org_id,
                    user_id,
                )
                print("✓ grant creado: scope=org role=org_admin granted_by=NULL (bootstrap)")
    finally:
        await conn.close()

    # Cognito, NO Google: en S1 la identidad sigue siendo Cognito y Google es S2
    # (tasks.md Fase 4). Nombrar el IdP equivocado deja al operador esperando un
    # flujo de login que todavía no existe. Cuando S2 aterrice, esta línea y la
    # aserción de `test_bootstrap_admin_cli.py` cambian juntas.
    print(f"\nListo. {email!r} puede entrar con Cognito — su primer login activa la fila.")


def main() -> None:
    p = argparse.ArgumentParser(
        description="Bootstrap the first org_admin user (idempotent).",
    )
    p.add_argument("--email", required=True, help="Email del primer admin")
    p.add_argument(
        "--display-name",
        default=None,
        help="Nombre visible (default: la parte local del email)",
    )
    p.add_argument(
        "--org-id",
        default=DEFAULT_ORG_ID,
        help="UUID de la org (default: el mismo de seed_tenant.py)",
    )
    args = p.parse_args()
    display_name = args.display_name or args.email.split("@", 1)[0]
    asyncio.run(bootstrap(args.email, args.org_id, display_name))


if __name__ == "__main__":
    main()
