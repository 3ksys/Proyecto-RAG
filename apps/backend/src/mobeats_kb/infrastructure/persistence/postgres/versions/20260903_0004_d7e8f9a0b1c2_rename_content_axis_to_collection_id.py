"""areas-niveles-proyectos-mvp1 — PR3, decision N1: `chunks`/`sources` nombran `collection_id`.

Spec: semantic-retrieval §pgvector-retrieval-adapter-implementa-retrieval-port
      (el SQL normativo pasa a `collection_id = ANY(:cids)`)
Design: `design.md:15-18` da el eje por renombrado; su DDL de Migración 1 no lo
        incluía, y `tasks.md` fila N1 lo asigna explícitamente a PR3.

POR QUÉ ACÁ Y NO EN PR1
------------------------
PR1 renombró la TABLA `projects` a `collections` y la columna
`conversations.project_id` a `collection_id`, pero dejó `chunks.project_id` y
`sources.project_id` con el nombre viejo apuntando a la tabla nueva. El nombre
quedó afirmando una tabla que ya no existe, y ninguna herramienta lo ve: un
`FOREIGN KEY (project_id, org_id) REFERENCES collections(id, org_id)` es una
constraint perfectamente válida, así que el typecheck, el linter y
`test_composite_fks_survive_rename` pasan con las dos ortografías.

La unidad 3.1 escribe `collection_id = ANY(:cids)` contra `chunks`, así que la
línea cambia igual. Renombrar ahora cuesta el mismo diff que dejarla mal.

LAS DOS TABLAS EN LA MISMA MIGRACIÓN, NO UNA
---------------------------------------------
`chunks` y `sources` son la misma familia de FK compuesta hacia
`collections(id, org_id)`. Renombrar solo una deja el esquema con dos
ortografías para un eje, que es peor que dos ortografías viejas: un lector que
ve `sources.project_id` al lado de `chunks.collection_id` concluye que son ejes
DISTINTOS. `sources.project_id` no aparece en ninguna línea que PR3 toque por
otra razón; entra igual porque partir el rename es lo que produce esa lectura.

QUÉ HACE POSTGRES SOLO Y QUÉ NO
--------------------------------
`ALTER TABLE ... RENAME COLUMN` arrastra las FKs, los CHECKs y los índices que
nombran la columna (siguen `attnum`, no el nombre) — la misma propiedad que
`test_composite_fks_survive_rename` ya verificó por ejecución para PR1. Lo que
NO hace es renombrar la CONSTRAINT: `chunks_project_id_org_id_fkey` sigue
llamándose así después del rename de la columna. Ese es el paso que puede no
haberse hecho y verse idéntico a haberse hecho, así que va explícito abajo y
`test_chunks_and_sources_name_the_collection_axis_collection_id` lo cubre por el
lado negativo (ninguna columna `project_id` sobrevive).

SIN PÉRDIDA DE DATOS
---------------------
Un rename de columna no toca ninguna fila. `downgrade()` es exacto y reversible:
vuelve el nombre de la columna y el de la constraint.
"""

from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d7e8f9a0b1c2"
down_revision: str = "c6d7e8f9a0b1"
branch_labels: None = None
depends_on: None = None

# (tabla, constraint vieja, constraint nueva). Los nombres viejos son los que
# Postgres autogeneró en `20260605_0001` a partir de la columna y de `org_id`.
_TABLES: tuple[tuple[str, str, str], ...] = (
    ("chunks", "chunks_project_id_org_id_fkey", "chunks_collection_id_org_id_fkey"),
    ("sources", "sources_project_id_org_id_fkey", "sources_collection_id_org_id_fkey"),
)


def upgrade() -> None:
    for table, old_fk, new_fk in _TABLES:
        op.execute(f"ALTER TABLE {table} RENAME COLUMN project_id TO collection_id")
        # El paso que Postgres NO hace por su cuenta.
        op.execute(f"ALTER TABLE {table} RENAME CONSTRAINT {old_fk} TO {new_fk}")


def downgrade() -> None:
    for table, old_fk, new_fk in _TABLES:
        op.execute(f"ALTER TABLE {table} RENAME CONSTRAINT {new_fk} TO {old_fk}")
        op.execute(f"ALTER TABLE {table} RENAME COLUMN collection_id TO project_id")
