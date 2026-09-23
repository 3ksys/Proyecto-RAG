"""admin-acceso-completo-y-shell — completar los grants de contenido del Admin.

Revision ID: e4f5a6b7c8d9
Revises: d3e4f5a6b7c8
Create Date: 2026-09-23

QUE HACE
--------
Inserta toda fila de sujeto Admin faltante en ``level_area_access`` —area x
sensibilidad— en **todas** las organizaciones (design D1, D8; spec
``level-access-grants §el-completado-inserta-todo-grant-del-admin-faltante-...``).
Es una migracion de DATOS: no cambia el esquema.

Hasta este cambio ``POST /areas`` no sembraba las filas del Admin, asi que toda
area creada por la UI quedaba fuera de su conjunto resuelto (``GET
/collections``, bitacora, chat), contra ``level-access-grants:98``.

POR QUE ``NO FORCE`` + ``row_security = off`` (D8)
--------------------------------------------------
En ``dev`` corre el master de RDS: dueno de las tablas, ``rds_superuser``,
**sin** superusuario ni ``BYPASSRLS``. ``FORCE ROW LEVEL SECURITY`` lo filtra:
sin GUC ve **cero** areas, y un completado ingenuo "completa" cero y sale con
exito. Nombrar cada tenant tampoco alcanza: ``orgs`` tambien tiene ``FORCE`` con
``id = GUC``, y una verificacion bajo el mismo GUC es ciega a la misma falla.

1. ``ALTER TABLE ... NO FORCE`` en ``areas`` y ``level_area_access``: el DUENO
   deja de estar filtrado. ``mobeats_app`` no es dueno, asi que para la app no
   cambia nada (``ENABLE`` sigue). Un rol que NO es dueno falla aca, ruidoso.
2. ``SET LOCAL row_security = off``: si la RLS todavia aplicara al rol, Postgres
   **levanta un error** en vez de filtrar. ``_insert_missing`` y
   ``_assert_no_missing`` ademas exigen ese seteo antes de leer: llamadas fuera
   de ``_without_rls`` levantan, nunca devuelven cero.
3. Se inserta con ``ON CONFLICT ... WHERE subject_kind = 'admin' DO NOTHING``; la
   ``org_id`` sale de la MISMA fila del area, asi que un cruce entre tenants es
   imposible por construccion.
4. Se cuentan los faltantes con la misma visibilidad; si queda alguno, ``raise``.
5. ``row_security = on`` y ``FORCE`` otra vez, en la misma transaccion.

Las tres funciones van separadas para que el test pueda llamar a cada una por
su cuenta y matar al mutante de cada guarda.

IDS DETERMINISTAS Y ROLLBACK EXACTO
-----------------------------------
``uuid5(_BACKFILL_NS, f"{org_id}|{area_id}|{sensitivity}")``: por ``area_id`` y no
por nombre (el nombre es editable), con un namespace PROPIO que ninguna otra
ruta usa (la semilla usa otro, ``POST /areas`` y ``PUT`` usan ``uuid4``).
``downgrade()`` borra solo esos ids: una fila Admin preexistente, sembrada por
``POST /areas`` o re-tildada por ``PUT`` sobrevive. Bajar esta revision
**reabre el defecto** para las areas completadas.

No importa codigo de la app: ``uuid`` es stdlib y los tres literales de
sensibilidad se repiten a proposito, como en ``b5c6d7e8f9a0_mvp1_access_model``.

Decision del usuario con costo (D1): el modelo no distingue una fila
*destildada* de una *nunca sembrada*, asi que esto re-concede un destildado
previo del Admin. Hoy no hay UI para destildarlo.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "e4f5a6b7c8d9"
down_revision: str = "d3e4f5a6b7c8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: Namespace propio de ESTA migracion. Ninguna otra ruta puede producir estos ids.
_BACKFILL_NS = uuid.UUID("5f0c7a3e-9d41-4b8e-a2c6-e4f5a6b7c8d9")

#: Repetidos a proposito (una migracion es historia inmutable): ver el encabezado.
_SENSITIVITIES = ("publico_interno", "restringido", "confidencial")

_RLS_TABLES = ("areas", "level_area_access")

# Hijo de `alembic`: hereda su nivel INFO de `alembic.ini`, asi que el conteo
# por org queda en los logs del Job de migracion.
_log = logging.getLogger("alembic.backfill_admin_area_grants")

_SELECT_AREAS_SQL = sa.text("SELECT org_id, id FROM areas ORDER BY org_id, id")
_EXISTING_ADMIN_SQL = sa.text(
    "SELECT area_id, sensitivity FROM level_area_access WHERE subject_kind = 'admin'"
)
_INSERT_ADMIN_SQL = sa.text(
    "INSERT INTO level_area_access "
    "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
    "VALUES (:id, :org_id, 'admin', NULL, :area_id, :sensitivity) "
    "ON CONFLICT (org_id, area_id, sensitivity) WHERE subject_kind = 'admin' DO NOTHING"
)
_COUNT_MISSING_SQL = sa.text(
    "SELECT count(*) FROM areas a "
    "CROSS JOIN (VALUES ('publico_interno'), ('restringido'), ('confidencial')) AS s(sensitivity) "
    "WHERE NOT EXISTS ("
    "  SELECT 1 FROM level_area_access laa "
    "  WHERE laa.subject_kind = 'admin' AND laa.org_id = a.org_id "
    "  AND laa.area_id = a.id AND laa.sensitivity = s.sensitivity)"
)
_DELETE_BACKFILLED_SQL = sa.text(
    "DELETE FROM level_area_access WHERE subject_kind = 'admin' AND id = ANY(:ids)"
)


def _backfill_id(org_id: str, area_id: str, sensitivity: str) -> str:
    return str(uuid.uuid5(_BACKFILL_NS, f"{org_id}|{area_id}|{sensitivity}"))


@contextmanager
def _without_rls(conn: Any) -> Iterator[None]:
    """Visibilidad sin GUC para el DUENO, y ruptura ruidosa si no alcanza (D8, pasos 1, 2 y 5).

    Sin ``try/finally`` a proposito: si el cuerpo falla, la transaccion unica de
    Alembic se revierte entera —el DDL de Postgres es transaccional— y eso ya
    restaura ``FORCE``. Un ``finally`` que ejecute SQL sobre una transaccion
    abortada taparia el error original con "current transaction is aborted".
    """
    for table in _RLS_TABLES:
        conn.execute(sa.text(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY"))
    conn.execute(sa.text("SET LOCAL row_security = off"))
    yield
    conn.execute(sa.text("SET LOCAL row_security = on"))
    for table in _RLS_TABLES:
        conn.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))


def _require_rls_guard(conn: Any) -> None:
    """Levantar si no corre bajo ``row_security = off``.

    Con ``row_security`` en ``on`` y ``FORCE`` puesto, el dueno sin bypass ve
    cero areas y la operacion "tendria exito" sobre nada: exactamente la falla
    silenciosa que esta migracion existe para impedir.
    """
    setting = conn.execute(sa.text("SELECT current_setting('row_security')")).scalar_one()
    if setting != "off":
        raise RuntimeError(
            f"row_security is {setting!r}: run inside _without_rls, or RLS may hide every "
            "area and the backfill would complete zero rows while reporting success"
        )


def _insert_missing(conn: Any) -> dict[str, int]:
    """Insertar toda fila Admin faltante (area x sensibilidad). Devuelve el conteo por org."""
    _require_rls_guard(conn)
    existing = {(str(a), str(s)) for a, s in conn.execute(_EXISTING_ADMIN_SQL)}
    inserted: dict[str, int] = {}
    for org_id, area_id in conn.execute(_SELECT_AREAS_SQL).fetchall():
        org, area = str(org_id), str(area_id)
        inserted.setdefault(org, 0)
        for sensitivity in _SENSITIVITIES:
            if (area, sensitivity) in existing:
                continue
            result = conn.execute(
                _INSERT_ADMIN_SQL,
                {
                    "id": _backfill_id(org, area, sensitivity),
                    "org_id": org,
                    "area_id": area,
                    "sensitivity": sensitivity,
                },
            )
            inserted[org] += result.rowcount
    return inserted


def _assert_no_missing(conn: Any) -> None:
    """Abortar si queda algun area x sensibilidad sin su fila Admin (D8, paso 4)."""
    _require_rls_guard(conn)
    missing = conn.execute(_COUNT_MISSING_SQL).scalar_one()
    if missing:
        raise RuntimeError(f"{missing} admin area grant(s) still missing after the backfill")


def upgrade() -> None:
    conn = op.get_bind()
    with _without_rls(conn):
        inserted = _insert_missing(conn)
        _assert_no_missing(conn)
    for org, count in sorted(inserted.items()):
        _log.info("admin area grants backfilled: org_id=%s inserted=%d", org, count)
    _log.info("admin area grants backfilled: total=%d", sum(inserted.values()))


def downgrade() -> None:
    """Borrar SOLO lo que este completado inserto, por id determinista (D8)."""
    conn = op.get_bind()
    with _without_rls(conn):
        ids = [
            _backfill_id(str(org_id), str(area_id), sensitivity)
            for org_id, area_id in conn.execute(_SELECT_AREAS_SQL).fetchall()
            for sensitivity in _SENSITIVITIES
        ]
        if ids:
            conn.execute(_DELETE_BACKFILLED_SQL, {"ids": ids})
