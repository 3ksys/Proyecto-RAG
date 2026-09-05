"""Clasificar una coleccion existente — la remediacion del corpus invisible.

Spec: level-access-grants §grants-de-contenido-dispersos-por-sujeto-area-sensibilidad
Logica y argumentacion: ``mobeats_kb.application.services.collection_classification``.

CUANDO SE CORRE ESTO
--------------------
Cuando el log emite ``empty_corpus_cause=org_has_no_classified_collections``:
la organizacion tiene grants de contenido y NI UNA coleccion con ``area_id`` y
``sensitivity``, asi que todo el mundo —Admins incluidos— recupera 0 chunks
mientras ``/me`` devuelve un perfil de acceso sano. Es el estado que deja el eje
de sensibilidad sobre un entorno que ya tenia colecciones y fuentes.

DOS MODOS
---------
    # 1) Que hay que decidir, y cuanto contenido hay en juego en cada caso.
    cd apps/backend
    uv run --env-file .env python scripts/classify_collection.py \\
        --org-id 00000000-0000-0000-0000-0000000000a1 --report

    # 2) Clasificar UNA, con la decision tomada.
    uv run --env-file .env python scripts/classify_collection.py \\
        --org-id 00000000-0000-0000-0000-0000000000a1 \\
        --collection-id <uuid> --area-id <uuid> --sensitivity C

``--report`` sale con codigo **1** si queda alguna coleccion sin clasificar CON
contenido, para que sirva de chequeo post-despliegue y no solo de listado.

UNA POR INVOCACION, A PROPOSITO
--------------------------------
No hay modo "clasificar todo": no existe ningun dato del que se pueda DERIVAR si
un corpus es ``Confidencial``. Adivinarlo es exactamente el fail-open que la
Migracion 2 evito al no ponerle un ``DEFAULT`` a la columna. Cada invocacion es
una decision humana, y es lenta por diseño porque decide quien ve que.

POR QUE SQLALCHEMY Y NO ASYNCPG COMO LOS OTROS DOS SCRIPTS
------------------------------------------------------------
Las sentencias vienen del modulo puro en el dialecto de parametros con nombre
(``:org``), que es el que los tests ejecutan contra Postgres real. Traducirlas
aca a ``$1``/``$2`` —como hace ``seed_access_matrix.py``, que las genera para si
mismo— haria que el script corriera una cadena que ningun test corrio nunca. La
dependencia ya esta en el proyecto; la traduccion es la que no vale la pena.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.application.services.collection_classification import (
    classification_statement,
    diagnosis_statement,
    parse_sensitivity,
    report_statement,
)

# Las consolas de Windows arrancan en cp1252 y explotan con acentos.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

# Mismo id que `seed_tenant.py` y `seed_access_matrix.py`.
DEFAULT_ORG_ID = "00000000-0000-0000-0000-0000000000a1"

_SET_ORG_GUC = sa.text("SELECT set_config('app.current_org_id', :org, true)")

#: El indice que hace biyectivo `(area, sensibilidad)`. Se nombra para poder
#: distinguir SU violacion de cualquier otra: es el unico rechazo que significa
#: "la carpeta destino ya existe" y no "la escritura estaba mal".
_FOLDER_UNIQUE_INDEX = "collections_area_sensitivity_uq"


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit(
            "ERROR: DATABASE_URL no está seteada.\n"
            "Corré con:  uv run --env-file .env python scripts/classify_collection.py ..."
        )
    return url


async def report(org_id: str) -> int:
    engine = create_async_engine(_database_url(), poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(_SET_ORG_GUC, {"org": org_id})
            sql, params = report_statement(org_id=org_id)
            rows = (await conn.execute(sa.text(sql), params)).fetchall()
    finally:
        await engine.dispose()

    if not rows:
        print(f"✓ org={org_id}: no hay ninguna colección sin clasificar.")
        return 0

    with_content = [row for row in rows if row.source_count > 0]
    print(f"Colecciones que el resolver DESCARTA en org={org_id} ({len(rows)}):\n")
    print(f"{'id':38} {'fuentes':>8}  {'área':38} {'sensibilidad':14} nombre")
    for row in rows:
        area = str(row.area_id) if row.area_id is not None else "— (sin área)"
        sensitivity = row.sensitivity if row.sensitivity is not None else "— (sin clasificar)"
        print(f"{row.id!s:38} {row.source_count:>8}  {area:38} {sensitivity:14} {row.name}")

    print(
        f"\n{len(with_content)} de ellas tienen contenido y hoy son INVISIBLES para todo el "
        "mundo.\nClasificá cada una con --collection-id/--area-id/--sensitivity."
    )
    return 1 if with_content else 0


async def classify(*, org_id: str, collection_id: str, area_id: str, sensitivity: str) -> int:
    parsed = parse_sensitivity(sensitivity)
    engine = create_async_engine(_database_url(), poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(_SET_ORG_GUC, {"org": org_id})
            sql, params = classification_statement(
                org_id=org_id,
                collection_id=collection_id,
                area_id=area_id,
                sensitivity=parsed,
            )
            try:
                updated = (await conn.execute(sa.text(sql), params)).first()
            except IntegrityError as exc:
                if _FOLDER_UNIQUE_INDEX not in str(exc):
                    raise
                print(
                    f"RECHAZADO: el área {area_id} ya tiene su carpeta «{parsed.value}».\n"
                    "  Las 3 carpetas de un área son fijas y el par (área, sensibilidad) es\n"
                    "  único, así que esta colección no puede ADOPTAR una carpeta que ya\n"
                    "  existe. Acá la remediación deja de ser clasificar y pasa a ser MOVER\n"
                    "  su contenido a la carpeta canónica: es una decisión humana sobre\n"
                    "  quién verá ese corpus, no un flag de este script.\n"
                    "  NO dropees `collections_area_sensitivity_uq` para esquivarlo: ese\n"
                    "  índice es lo que hace biyectivo (área, sensibilidad), que es la\n"
                    "  premisa del modelo de acceso entero.",
                    file=sys.stderr,
                )
                return 2

            if updated is None:
                diag_sql, diag_params = diagnosis_statement(
                    org_id=org_id, collection_id=collection_id
                )
                row = (await conn.execute(sa.text(diag_sql), diag_params)).first()
                if row is None:
                    print(
                        f"RECHAZADO: no existe la colección {collection_id} en la "
                        f"organización {org_id}.",
                        file=sys.stderr,
                    )
                else:
                    print(
                        f"RECHAZADO: «{row.name}» ya está clasificada como "
                        f"«{row.sensitivity}» en el área {row.area_id}.\n"
                        "  Reclasificar NO se puede por este camino, y es deliberado: "
                        "bajar una\n  carpeta de Confidencial a Público interno le publica "
                        "el corpus a toda la\n  organización, y `areas-folders-levels` "
                        "declara fijas las 3 carpetas.",
                        file=sys.stderr,
                    )
                return 2
    finally:
        await engine.dispose()

    print(f"✓ «{updated.name}» quedó en el área {area_id} como «{parsed.value}».")
    print(
        "  A partir de ahora la ve TODO sujeto con esa sensibilidad concedida en esa "
        "área.\n  Verificalo con --report y con el `/me` de alguien que NO deba verla."
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Clasificar una colección existente en (área, sensibilidad), o listar las "
            "que el resolver descarta."
        ),
    )
    parser.add_argument("--org-id", default=DEFAULT_ORG_ID, help="UUID de la org destino")
    parser.add_argument(
        "--report",
        action="store_true",
        help="listar las colecciones sin clasificar; sale 1 si alguna tiene contenido",
    )
    parser.add_argument("--collection-id", help="UUID de la colección a clasificar")
    parser.add_argument("--area-id", help="UUID del área a la que pertenece")
    parser.add_argument("--sensitivity", help="P|R|C o el literal (publico_interno, ...)")
    args = parser.parse_args()

    classify_args = (args.collection_id, args.area_id, args.sensitivity)
    if args.report or not any(classify_args):
        sys.exit(asyncio.run(report(args.org_id)))

    if not all(classify_args):
        parser.error("--collection-id, --area-id y --sensitivity van juntos o no van")

    try:
        code = asyncio.run(
            classify(
                org_id=args.org_id,
                collection_id=args.collection_id,
                area_id=args.area_id,
                sensitivity=args.sensitivity,
            )
        )
    except ValueError as exc:
        sys.exit(f"ERROR: {exc}")
    sys.exit(code)


if __name__ == "__main__":
    main()
