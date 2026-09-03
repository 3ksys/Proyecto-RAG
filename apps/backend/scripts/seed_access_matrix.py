"""Sembrar la configuracion inicial de Areas/Niveles/accesos desde la matriz.

Spec: level-access-grants §grants-de-contenido-dispersos-por-sujeto-area-sensibilidad
Fuente: ``docs/requirements/matriz-roles-permisos-por-area-tekiio-v1.0.0.json``.

QUE ESCRIBE
-----------
9 Areas, sus 3 Niveles y sus 3 carpetas cada una, las **85** filas de acceso de
contenido de la matriz (una por celda concedida, ninguna por celda negada), las
27 filas del sujeto Admin (todas las areas x P/R/C, §6.5.6) y los 6 permisos de
administracion.

NO escribe permisos de plataforma para los Niveles: la matriz no trae ese eje y
tildarlos por nuestra cuenta seria conceder capacidades que nadie pidio. Quedan
en cero, que es fail-closed y reversible.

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


def _dsn_for_asyncpg(url: str) -> str:
    """asyncpg quiere ``postgresql://`` — sin el tag de dialecto de SQLAlchemy."""
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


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

    matrix_path = _REPO_ROOT / MATRIX_JSON_RELATIVE_PATH
    if not matrix_path.is_file():
        sys.exit(f"ERROR: no encuentro la matriz en {matrix_path}")
    payload = json.loads(matrix_path.read_text(encoding="utf-8"))

    try:
        conn = await asyncpg.connect(_dsn_for_asyncpg(database_url))
    except (OSError, asyncpg.PostgresError) as exc:
        sys.exit(
            f"ERROR: no me pude conectar a Postgres ({exc}).\n"
            "¿Levantaste el port-forward?  →  task pf:postgres"
        )

    written = 0
    try:
        async with conn.transaction():
            await conn.execute("SELECT set_config('app.current_org_id', $1, true)", org_id)
            for statement, params in seed_statements(payload=payload, org_id=org_id):
                rendered, values = _to_asyncpg(statement, params)
                await conn.execute(rendered, *values)
                written += 1
    finally:
        await conn.close()

    print(f"✓ Configuración inicial sembrada para org={org_id} ({written} sentencias).")
    print("  Idempotente: re-ejecutá sin miedo, los ids son derivados.")
    print("  Los permisos de PLATAFORMA de cada Nivel quedan en cero a propósito:")
    print("  la matriz no trae ese eje y tildarlos sería conceder lo que nadie pidió.")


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
