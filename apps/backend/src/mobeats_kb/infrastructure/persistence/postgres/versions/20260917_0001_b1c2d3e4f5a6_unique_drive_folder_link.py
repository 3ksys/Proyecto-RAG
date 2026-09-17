"""drive-shared-drive-sync (correccion del review, RISK-004) — una carpeta de
Drive vinculada a UNA sola collection por org.

Revision ID: b1c2d3e4f5a6
Revises: a0b1c2d3e4f5
Create Date: 2026-09-17

QUE AGREGA, Y POR QUE ES UNA CORRECCION Y NO UNA MEJORA
-------------------------------------------------------
``_SELECT_LINKED_COLLECTION`` —la condicion de PARADA de la caminata de
ancestros, o sea quien decide a que collection pertenece un archivo— resolvia
con ``LIMIT 1`` y SIN ``ORDER BY``, contra una tabla que no tenia ninguna
restriccion de unicidad sobre ``(org_id, drive_folder_id)``.

Con la misma carpeta vinculada a dos collections, la SENSIBILIDAD de cada
archivo de esa carpeta quedaba a criterio del planner: dos corridas del mismo
motor podian atribuir el mismo archivo a dos audiencias distintas, y ninguna de
las dos seria "un bug" reproducible. El indice convierte ese estado en
imposible, que es mas fuerte que hacerlo determinista.

El ``ORDER BY`` se agrega igual, en el mismo cambio: es defensa en profundidad
—vale aunque alguien borre este indice— y cuesta nada.

PARCIAL SOBRE ``drive_folder_id IS NOT NULL``
----------------------------------------------
"Carpeta sin vincular" es un estado VALIDO y mayoritario: sin el ``WHERE``, dos
collections sin vincular colisionarian entre si. En Postgres varios NULL no
colisionan en un UNIQUE comun, pero el indice parcial ademas lo hace explicito y
lo mantiene chico.

QUE PASA SI YA HAY DUPLICADOS
------------------------------
La creacion FALLA y la migracion se detiene. Es deliberado: la alternativa
—desvincular una de las dos automaticamente— destruiria en silencio un vinculo
que alguien configuro, y cual de los dos sobra es una decision de producto, no de
una migracion. Hoy el riesgo es teorico: las cuatro columnas de identidad de
Drive nacieron en ``a0b1c2d3e4f5`` (2026-09-16) y el sync nunca corrio con el
flag prendido.

CONTRATO DE ROLLBACK
--------------------
``downgrade()`` borra el indice y nada mas. No toca datos.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "b1c2d3e4f5a6"
down_revision: str = "a0b1c2d3e4f5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_INDEX = "ux_collections_drive_folder"


def upgrade() -> None:
    op.execute(
        f"CREATE UNIQUE INDEX {_INDEX} ON collections (org_id, drive_folder_id) "
        "WHERE drive_folder_id IS NOT NULL"
    )


def downgrade() -> None:
    op.execute(f"DROP INDEX IF EXISTS {_INDEX}")
