"""Sembrar la configuracion inicial de Areas/Niveles/accesos desde la matriz.

Spec: level-access-grants §grants-de-contenido-dispersos-por-sujeto-area-sensibilidad
Fuente: ``docs/requirements/matriz-roles-permisos-por-area-tekiio-v1.0.0.json``.

QUE ESCRIBE
-----------
9 Areas, sus 3 Niveles y sus 3 carpetas cada una, las **85** filas de acceso de
contenido de la matriz (una por celda concedida, ninguna por celda negada), las
27 filas del sujeto Admin (todas las areas x P/R/C, §6.5.6), los 6 permisos de
administracion y las **135** filas de permisos de PLATAFORMA de los Niveles
(9 areas x 3 Niveles x los 5 de ``PLATFORM_PERMISSION_KEYS``). 316 sentencias.

SI ESCRIBE PERMISOS DE PLATAFORMA PARA LOS NIVELES
--------------------------------------------------
Este parrafo decia lo contrario — "no los escribe, quedan en cero, que es
fail-closed" — y el script lo IMPRIMIA por stdout al terminar, o sea que el
unico artefacto que el operador ve al correr la semilla le mentia sobre la
postura de privilegios que acababa de instalar. Es falso desde que
``seed_statements`` recorre el producto completo ``area x Nivel x permiso``:
TODO Nivel de TODA area recibe los 5, ``crear_proyectos`` y
``compartir_conversaciones`` incluidos.

POR QUE ESTA BIEN QUE LOS ESCRIBA, dicho aca en vez de dejarlo implicito en el
codigo: la matriz no trae el eje de plataforma, pero estos 5 no gobiernan la
LECTURA — eso lo hace ``level_area_access``, celda por celda — sino capacidades
que un Miembro necesita para existir en el producto. Un Nivel sin ninguna celda
concedida igual tiene que poder crear proyectos y ver su consumo.

LO QUE SI QUEDA EN CERO son los 6 de ``ADMIN_PERMISSION_KEYS``: ningun Nivel
los recibe, y ese es el eje que separa Admin de Miembro (§6.4). La postura
fail-closed vive ahi y en ``level_area_access``, no en el eje de plataforma.

IDEMPOTENTE
-----------
Los ids se derivan de ``uuid5(org_id, nombre)``, asi que una segunda corrida
reescribe las MISMAS filas y todos los INSERT caen en ``ON CONFLICT DO
NOTHING``. Un script de configuracion inicial se corre mas de una vez por
definicion — un despliegue reintenta, un operador duda.

RLS
---
``areas``/``area_levels``/``level_area_access``/``platform_permission_grants``
tienen ``FORCE ROW LEVEL SECURITY``, asi que la politica filtra tambien al
owner. Por eso el GUC ``app.current_org_id`` se setea con ``set_config(...,
true)`` DENTRO de la transaccion: sin el, los INSERT fallan el ``WITH CHECK`` y
el mensaje no dice "falta el GUC", dice "new row violates row-level security
policy".

RUN
---
    cd apps/backend
    uv run --env-file .env python scripts/seed_access_matrix.py \\
        --org-id 00000000-0000-0000-0000-0000000000a1
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

import asyncpg

from mobeats_kb.application.services.access_matrix import (
    MATRIX_JSON_RELATIVE_PATH,
    seed_statements,
)
from mobeats_kb.domain.value_objects.access import (
    ADMIN_PERMISSION_KEYS,
    PLATFORM_PERMISSION_KEYS,
)
from mobeats_kb.infrastructure.persistence.postgres.dsn import (
    HOW_TO_ENCODE,
    credentials_encoding_refusal,
    dsn_for_asyncpg,
)

# Las consolas de Windows arrancan en cp1252 y explotan con acentos.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

# `apps/backend/scripts/` -> raiz del repositorio.
_REPO_ROOT = Path(__file__).resolve().parents[3]

# Mismo id que `seed_tenant.py`: DEBE matchear el token del realm de Keycloak o
# el GUC de RLS no coincide y el usuario queda afuera de sus propios datos.
DEFAULT_ORG_ID = "00000000-0000-0000-0000-0000000000a1"


def _to_asyncpg(statement: str, params: dict[str, object]) -> tuple[str, list[object]]:
    """Traducir ``:nombre`` a ``$n`` posicional, que es lo unico que asyncpg acepta.

    Se hace aca y no en el modulo de aplicacion porque es un detalle del DRIVER:
    los tests corren el mismo SQL por SQLAlchemy, que usa la forma con nombre.
    Una sola fuente de sentencias, dos dialectos de placeholder.
    """
    values: list[object] = []
    rendered = statement
    # Del nombre MAS LARGO al mas corto: si existieran `:org` y `:org_id`,
    # reemplazar el corto primero convertiria `:org_id` en `$1_id`. Hoy no hay
    # ningun par asi, y ordenar es lo que hace que siga siendo cierto manana.
    ordered = sorted(params.items(), key=lambda item: len(item[0]), reverse=True)
    for index, (name, value) in enumerate(ordered, start=1):
        rendered = rendered.replace(f":{name}", f"${index}")
        values.append(value)
    return rendered, values


async def seed(org_id: str) -> None:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        sys.exit(
            "ERROR: DATABASE_URL no está seteada.\n"
            "Corré con:  uv run --env-file .env python scripts/seed_access_matrix.py ..."
        )

    # ANTES de conectar, no en un `except`: con un `@` crudo en la password el
    # fallo es `socket.gaierror`, que ES un `OSError`, asi que el bloque de abajo
    # ya lo atrapaba y contestaba "¿Levantaste el port-forward?" — mandando a
    # mirar la red cuando el problema es el DSN. Ver el docstring de `dsn.py`.
    refusal = credentials_encoding_refusal(database_url)
    if refusal:
        sys.exit(refusal)

    matrix_path = _REPO_ROOT / MATRIX_JSON_RELATIVE_PATH
    if not matrix_path.is_file():
        sys.exit(f"ERROR: no encuentro la matriz en {matrix_path}")
    payload = json.loads(matrix_path.read_text(encoding="utf-8"))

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

    written = 0
    # CONTADO, no afirmado. La version anterior de este banner tenia el numero
    # escrito a mano — y decia "cero" mientras el generador concedia 135 filas.
    # Derivarlo del mismo bucle que las inserta es lo que impide que vuelva a
    # desincronizarse con lo que realmente se escribio.
    platform_level_rows = 0
    try:
        async with conn.transaction():
            await conn.execute("SELECT set_config('app.current_org_id', $1, true)", org_id)
            for statement, params in seed_statements(payload=payload, org_id=org_id):
                rendered, values = _to_asyncpg(statement, params)
                await conn.execute(rendered, *values)
                written += 1
                if "INTO platform_permission_grants" in statement and "'level'" in statement:
                    platform_level_rows += 1
    finally:
        await conn.close()

    print(f"✓ Configuración inicial sembrada para org={org_id} ({written} sentencias).")
    print("  Idempotente: re-ejecutá sin miedo, los ids son derivados.")
    print(
        f"  PERMISOS DE PLATAFORMA concedidos a Niveles: {platform_level_rows} filas. "
        f"Cada Nivel de cada"
    )
    print(
        f"  Área recibe los {len(PLATFORM_PERMISSION_KEYS)} de PLATFORM_PERMISSION_KEYS, "
        "entre ellos crear_proyectos y"
    )
    print("  compartir_conversaciones. Revisá que sea la postura que querés para esta org.")
    print(
        f"  Los {len(ADMIN_PERMISSION_KEYS)} permisos de ADMIN no se conceden a ningún "
        "Nivel: ese eje sí queda en cero."
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sembrar Áreas, Niveles y la matriz de accesos (idempotente).",
    )
    parser.add_argument(
        "--org-id",
        default=DEFAULT_ORG_ID,
        help="UUID de la org destino — DEBE existir en `orgs` y matchear el realm",
    )
    args = parser.parse_args()
    asyncio.run(seed(args.org_id))


if __name__ == "__main__":
    main()
