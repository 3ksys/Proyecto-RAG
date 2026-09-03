"""Bootstrap the first administrator — local/dev, idempotent CLI.

DOS EJES A LA VEZ, MIENTRAS DURE LA CADENA
-------------------------------------------
Marca `users.is_admin` (el sujeto del modelo MVP1, PR2a) **y** crea el grant
`('org', NULL, 'org_admin')` (el eje viejo, que sigue siendo la autoridad de los
13 endpoints con `require()` hasta PR2b). Los dos, no uno: retirar el grant
antes de que esos endpoints migren dejaria al primer administrador sin acceso.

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

            # LA MARCA DE SUJETO ADMIN — areas-niveles-proyectos-mvp1, PR2a.
            #
            # Va en un UPDATE incondicional y no dentro del INSERT de arriba a
            # proposito: la rama "el usuario ya existía" NO pasa por el INSERT,
            # asi que marcarlo solo ahi dejaria sin marca a toda fila creada
            # antes de este cambio — o sea a todo entorno ya bootstrapeado, que
            # es justamente donde hace falta.
            #
            # `level_id`/`subarea_id` quedan NULL: §3 declara los tipos de
            # sujeto mutuamente excluyentes, y `users_subject_shape` lo hace
            # imposible de todos modos.
            #
            # POR QUE ADEMAS DEL GRANT `org_admin` Y NO EN SU LUGAR: en PR2a
            # `role_grants` sigue siendo la autoridad de los 13 endpoints con
            # `require()`. Sacarle el grant hoy dejaria al primer administrador
            # sin acceso a nada a cambio de nada. El grant se retira en PR2b,
            # con el mismo commit que migra esos endpoints al modelo nuevo.
            #
            # Este script gana importancia con el cambio: como el
            # aprovisionamiento self-service ya no concede nada (unidad 2a.6),
            # es el UNICO camino para que exista el primer sujeto con capacidad
            # de asignar sujetos. Antes era una conveniencia; ahora es el
            # arranque en frio.
            await conn.execute(
                "UPDATE users SET is_admin = true WHERE id = $1 AND is_admin IS DISTINCT FROM true",
                user_id,
            )
            # SIN ACENTOS, y no es descuido. `test_bootstrap_admin_cli.py` lee
            # este stdout con `subprocess.run(text=True)`, que decodifica con la
            # codificacion local: en Windows es cp1252, donde el byte 0x81 NO
            # existe. La "A" con tilde se codifica en UTF-8 como C3 81, asi que
            # la decodificacion falla y subprocess devuelve `stdout=None` — con
            # `returncode=0`. Medido: el test murio con
            # `TypeError: argument of type 'NoneType' is not iterable`, que no
            # nombra la causa por ningun lado. El "OK" en vez del tilde de
            # verificacion sigue la misma regla.
            print("OK marcado como sujeto Admin (is_admin=true, sin Area ni Nivel)")

            grant_existing = await conn.fetchrow(
                "SELECT id FROM role_grants WHERE user_id = $1 AND scope_type = 'org'",
                user_id,
            )
            if grant_existing is not None:
                print("✓ ya tenía un grant de alcance org — sin cambios en role_grants")
            else:
                # `granted_via` va EXPLÍCITO y no por el DEFAULT de la columna.
                #
                # self-service-tekiio-provisioning agregó
                # `granted_via text NOT NULL DEFAULT 'admin' CHECK (IN ('admin','bootstrap',
                # 'self_service'))` para que, el día que se acote el alcance del grant por
                # defecto, alguien pueda encontrar EXACTAMENTE los auto-creados sin tocar los
                # que un admin dio a mano.
                #
                # Dejarlo al default rompía eso de dos maneras a la vez: cada corrida futura
                # de este script crearía un grant etiquetado `'admin'` —que es justo lo que NO
                # es—, y el valor `'bootstrap'` del enum quedaría muerto sin haberse usado
                # nunca. La línea de abajo ya imprimía "(bootstrap)", así que el mensaje y la
                # columna se habrían contradicho.
                #
                # Distinto del mislabel que el diseño SÍ aceptó (D3): ése es la fila que ya
                # existe, y no se puede corregir porque un `UPDATE` de migración corre bajo
                # FORCE RLS sin GUC de org y afecta cero filas en silencio. Esto es un
                # escritor que todavía puede escribir bien.
                await conn.execute(
                    """
                    INSERT INTO role_grants
                        (id, org_id, user_id, scope_type, role, granted_by, granted_via)
                    VALUES ($1, $2, $3, 'org', 'org_admin', NULL, 'bootstrap')
                    """,
                    str(uuid.uuid4()),
                    org_id,
                    user_id,
                )
                print(
                    "✓ grant creado: scope=org role=org_admin granted_by=NULL granted_via=bootstrap"
                )
    finally:
        await conn.close()

    # Google, NO Cognito. La versión anterior de estas líneas decía lo contrario y
    # tenía razón cuando se escribió: en S1 el IdP era Cognito. **S2 aterrizó el
    # 2026-08-27** — Google Workspace vivo en dev, Cognito queda sólo como bloque
    # comentado de rollback en `values-dev.yaml` — así que la advertencia que ese
    # comentario dejaba ("cuando S2 aterrice, esta línea y la aserción de
    # test_bootstrap_admin_cli.py cambian juntas") venció, y cambian acá juntas.
    #
    # Nombrar el IdP equivocado no es un detalle de copy: deja al operador esperando
    # un flujo de login que ya no existe.
    print(f"\nListo. {email!r} puede entrar con Google — su primer login activa la fila.")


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
