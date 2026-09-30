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

RLS NOTE
--------
Same as ``seed_tenant.py``: ``users`` has ``FORCE ROW LEVEL SECURITY``, so the
org GUC is set (``is_local=true``) inside the transaction before the INSERT, or
the ``WITH CHECK`` rejects the write. (Decia ``users``/``role_grants``: PR2b
dropeo esa tabla y este script ya no la escribe.)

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

from mobeats_kb.api.logging_config import configure_logging
from mobeats_kb.application.services.admin_role_audit import (
    log_admin_role_change,
    revocation_floor,
)
from mobeats_kb.infrastructure.persistence.postgres.dsn import (
    HOW_TO_ENCODE,
    credentials_encoding_refusal,
    dsn_for_asyncpg,
)

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

# Matches seed_tenant.py's DEFAULT_ORG_ID — D4: a single org in this cycle.
DEFAULT_ORG_ID = "00000000-0000-0000-0000-0000000000a1"


async def bootstrap(email: str, org_id: str, display_name: str) -> None:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        sys.exit(
            "ERROR: DATABASE_URL no está seteada.\n"
            "Corré con:  uv run --env-file .env python scripts/bootstrap_admin.py ..."
        )

    # ESTE es el script que una persona corre A MANO, con port-forward y un
    # `export DATABASE_URL=...` tipeado en su terminal — el unico camino que
    # ningun template del chart cubre. La guarda va ANTES de conectar, no en un
    # `except`: con un `@` crudo en la password el fallo es `socket.gaierror`,
    # que ES un `OSError`, asi que el bloque de abajo ya lo atrapaba y contestaba
    # "¿Levantaste el port-forward?" — mandando a mirar la red cuando el problema
    # es el DSN. Ver el docstring de `dsn.py`.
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
            await conn.execute("SELECT set_config('app.current_org_id', $1, true)", org_id)

            # El "antes" de la linea de auditoria, leido con la fila BLOQUEADA:
            # entre este SELECT y el UPDATE nadie puede cambiar el tipo.
            existing = await conn.fetchrow(
                "SELECT id, is_admin, level_id::text AS level_id, "
                "subarea_id::text AS subarea_id FROM users WHERE email = $1 FOR UPDATE",
                email,
            )
            if existing is not None:
                user_id = str(existing["id"])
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
            # `level_id`/`subarea_id` se ponen en NULL EXPLICITAMENTE: §3
            # declara los tipos de sujeto mutuamente excluyentes. No alcanza
            # con suponer que ya lo estan: la rama "el usuario ya existía"
            # puede ser un Miembro con Nivel, que es justo el candidato cuando
            # este script se usa para RECUPERAR una organizacion sin Admins
            # (RESILIENCE-003 del 4R de asignar-rol-administrador). Sin limpiar
            # `level_id`, `users_subject_shape` rechaza el UPDATE y el camino de
            # recuperacion falla; la Sub-area no la cubre el CHECK, asi que la
            # limpia el script, igual que `PUT /users/{user_id}/admin`. El WHERE
            # tambien cubre a un Admin con Sub-area residual.
            #
            # `is_admin = true` es AHORA la marca completa, no una mitad. En
            # PR2a convivia con un grant `org_admin` en `role_grants` porque esa
            # tabla era la autoridad de los 13 endpoints; 2b.4 la dropea y este
            # UPDATE queda como el unico escritor del sujeto Admin.
            #
            # Este script gana importancia con el cambio: como el
            # aprovisionamiento self-service ya no concede nada (unidad 2a.6),
            # es el UNICO camino para que exista el primer sujeto con capacidad
            # de asignar sujetos. Antes era una conveniencia; ahora es el
            # arranque en frio.
            #
            # EL PISO DE REVOCACION, SOLO SI `is_admin` CAMBIA DE VERDAD
            # (drive-sync-aislar-cambio-y-alertar, D11). Un Miembro promovido
            # conservaba su token viejo con los claims de Miembro: es el mismo
            # agujero que `PUT /users/{user_id}/admin` cierra con su piso, y el
            # piso es el MISMO (`revocation_floor`, reloj de la app, nunca
            # `now()` de Postgres). La limpieza de una Sub-area residual de un
            # Admin sigue entrando por el WHERE, pero no es un cambio de tipo:
            # no escribe piso (no desloguea a nadie) ni deja linea de auditoria.
            # `floor_written` es None cuando el WHERE no matchea (re-corrida).
            floor_written = await conn.fetchval(
                "UPDATE users SET is_admin = true, level_id = NULL, subarea_id = NULL, "
                "tokens_valid_from = CASE WHEN is_admin IS DISTINCT FROM true "
                "THEN $2::timestamptz ELSE tokens_valid_from END "
                "WHERE id = $1 AND (is_admin IS DISTINCT FROM true OR subarea_id IS NOT NULL) "
                "RETURNING (tokens_valid_from = $2::timestamptz) AS floor_written",
                user_id,
                revocation_floor(),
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

            # PR2b (2b.4): SALIO EL GRANT `('org', NULL, 'org_admin')`.
            #
            # Lo escribia este script porque `role_grants` era la autoridad de
            # los 13 endpoints con `require()`, y sin el el primer administrador
            # no llegaba a nada. Esa razon caduco: la unidad 2b.1 migro los 13 al
            # `AccessProfile`, y lo que hace administrador al primer usuario es
            # `users.is_admin = true`, que el UPDATE de arriba ya escribe. La
            # tabla se dropea en esta misma unidad, asi que el INSERT tampoco
            # podria correr.
            #
            # Es el punto N4 de "lo que PR2a no cerro, con destino": el delta de
            # `identity-provisioning` ya declaraba este retiro, y PR2a lo dejo
            # explicitamente para el commit que migrara los endpoints.
            #
            # Lo que NO cambia: este script sigue siendo el ARRANQUE EN FRIO. El
            # aprovisionamiento self-service no concede nada (2a.6), asi que es
            # el unico camino para que exista el primer sujeto con capacidad de
            # asignar sujetos.
    finally:
        await conn.close()

    # DESPUES DEL COMMIT, y solo si el tipo cambio: una linea por un cambio que
    # se revierte, o por una re-corrida que no cambio nada, seria un registro
    # de auditoria falso. `actor_id=None` -> `none`: no hay sujeto autenticado,
    # y no se fabrica uno (ni el objetivo ni un usuario de sistema).
    if floor_written:
        log_admin_role_change(
            org_id=org_id,
            actor_id=None,
            target_id=user_id,
            before_is_admin=None if existing is None else bool(existing["is_admin"]),
            after_is_admin=True,
            before_level_id=None if existing is None else existing["level_id"],
            before_subarea_id=None if existing is None else existing["subarea_id"],
            via="bootstrap_cli",
        )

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
    # Sin esto no hay handler en root: el INFO de `mobeats_kb.audit` cae en
    # `logging.lastResort`, que solo emite WARNING o mas, y la linea de
    # auditoria se pierde sin ningun aviso.
    configure_logging()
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
