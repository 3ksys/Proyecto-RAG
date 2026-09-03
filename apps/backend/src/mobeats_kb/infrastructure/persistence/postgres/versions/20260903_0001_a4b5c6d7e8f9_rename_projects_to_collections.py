"""areas-niveles-proyectos-mvp1 — PR1: projects -> collections, en un solo paso.

Revision ID: a4b5c6d7e8f9
Revises: f3a4b5c6d7e8
Create Date: 2026-09-03

DDL escrito a mano (sin autogenerate). ``env.py`` tiene ``target_metadata=None``.

POR QUE EXISTE
--------------
La palabra "proyecto" pasa a significar otra cosa. Hasta hoy ``projects`` es el
agrupador de contenido que ``chunks``, ``sources`` y ``conversations``
referencian; en el MVP1 un Proyecto es un agrupador ESTRICTAMENTE PERSONAL de
conversaciones (capability ``personal-projects``) y el agrupador de contenido
pasa a llamarse ``collections``. Dos cosas distintas con el mismo nombre es la
clase de defecto que ``20260824_0001`` ya arregló una vez: un nombre que dejó de
describir lo que guarda se renombra en la misma revisión que le cambia el
significado, no después.

El rename va en UNA SOLA migración, sin expand-contract ni vistas de
compatibilidad, porque no hay datos productivos (``openspec/config.yaml:14``).

QUE PRESERVA POSTGRES SOLO — Y QUE NO
--------------------------------------
Esta migración depende de una propiedad concreta del motor, y por eso PR1 trae
un test que la verifica POR EJECUCION (``test_composite_fks_survive_rename``) en
vez de asumirla:

  * ``ALTER TABLE ... RENAME TO`` preserva las 5 FKs compuestas que apuntan a
    ``projects(id, org_id)`` (``chunks``, ``sources``, ``conversations``,
    ``role_grants``) porque una FK liga el OID de la relación, no su nombre.
  * ``ALTER TABLE ... RENAME COLUMN`` preserva CHECKs, FKs e índices que
    nombran esa columna: Postgres los sigue por ``attnum``.
  * Lo que NO se renombra solo son los NOMBRES de índices, constraints y
    políticas. Quedan diciendo ``projects_*`` sobre una tabla que ya no se
    llama así. Se renombran acá, explícitamente, por la misma razón que la
    tabla: un nombre que miente es deuda que nadie ve.

``ADR-040:97-99`` decía que había que recrear las constraints compuestas. No hay
que hacerlo, y recrearlas abriría una ventana sin FK que hoy no existe.

LAS POLITICAS SE RENOMBRAN, NO SE RECREAN
-------------------------------------------
Al revés que ``20260824_0001``, que las dropeó y recreó: allá el predicado
mencionaba la COLUMNA renombrada como texto literal, así que había que
reescribirlo. Acá el predicado es ``org_id = NULLIF(current_setting(
'app.current_org_id', true), '')::uuid`` y no nombra ni la tabla ni una columna
que cambie, así que ``ALTER POLICY ... RENAME TO`` es suficiente y no deja
ninguna ventana sin política.

EL INDICE DE ACTIVIDAD SE RECREA POR SU CLAVE, NO POR EL RENAME
----------------------------------------------------------------
``ix_conversations_owner_activity`` era ``(org_id, owner_user_id, project_id,
updated_at DESC)``, donde ``project_id`` era el agrupador de contenido. El
rename por sí solo NO lo tocaría (Postgres lo reescribe con el nombre nuevo).
Se recrea porque su CLAVE cambia: el historial del MVP1 es por PERSONA, y el
detalle de un Proyecto personal es por persona + proyecto. Son dos índices, y
se crean acá EN SU FORMA FINAL para que PR4 no tenga que recrearlos una segunda
vez.

``conversations.project_id`` nace acá sin FK a propósito: la tabla ``projects``
del agrupador personal se crea en PR4. La columna existe desde ahora únicamente
para que el índice parcial pueda tener su forma definitiva; hasta PR4 es NULL en
todas las filas y el índice parcial (``WHERE project_id IS NOT NULL``) está
vacío. La FK compuesta ``(project_id, org_id)`` se agrega junto con la tabla.

``project_roles`` SE RETIRA
-----------------------------
No tiene consumidor de producción (ADR-040 Enmienda 1): la autoridad de
autorización vigente es ``role_grants``, que carga las MISMAS FKs compuestas.
Los 6 tests dedicados de ``test_rls_multitenancy.py`` se reapuntan a
``role_grants``, no se borran.

CONTRATO DE ROLLBACK
----------------------
``downgrade()`` revierte los renames y recrea ``project_roles`` vacía con su
política y sus grants. DESTRUCTIVO Y DECLARADO en dos puntos:

  1. Las filas de ``project_roles`` no se pueden recuperar — la tabla se dropea
     en ``upgrade()``. Es la misma clase de pérdida declarada en
     ``20260824_0003:158-160``.
  2. ``conversations.collection_id`` vuelve a ``NOT NULL``, así que el
     downgrade borra primero las conversaciones sin colección. Hoy no puede
     haber ninguna (nada las escribe hasta PR3), pero el DELETE va explícito:
     sin él, el ``SET NOT NULL`` fallaría a mitad de camino y dejaría el
     downgrade sin completar, que es peor que una pérdida declarada.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "a4b5c6d7e8f9"
down_revision: str = "f3a4b5c6d7e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Los nombres que Postgres generó al crear `projects` (20260603_0001) y al
# ampliarla con `area_id` (20260824_0003). Se renombran EXPLICITAMENTE y sin
# `IF EXISTS`: un rename que no matchea nada se ve igual que uno que funcionó, y
# acá preferimos que la migración falle ruidosamente a que deje un nombre viejo.
_CONSTRAINT_RENAMES: tuple[tuple[str, str], ...] = (
    ("projects_pkey", "collections_pkey"),
    ("projects_id_org_id_key", "collections_id_org_id_key"),
    ("projects_org_id_fkey", "collections_org_id_fkey"),
    ("projects_area_id_org_id_fkey", "collections_area_id_org_id_fkey"),
)

_ACTIVITY_INDEX = "ix_conversations_owner_activity"
_PROJECT_ACTIVITY_INDEX = "ix_conversations_project_activity"


def upgrade() -> None:
    # ---- 1. projects -> collections ---------------------------------------- #
    op.execute("ALTER TABLE projects RENAME TO collections")
    op.execute(
        "ALTER POLICY tenant_isolation_projects ON collections "
        "RENAME TO tenant_isolation_collections"
    )
    op.execute("ALTER INDEX projects_area_idx RENAME TO collections_area_idx")
    for old, new in _CONSTRAINT_RENAMES:
        op.execute(f"ALTER TABLE collections RENAME CONSTRAINT {old} TO {new}")

    # ---- 2. conversations: el eje de contenido pasa a llamarse collection --- #
    # RENAME COLUMN arrastra la FK compuesta y el índice de actividad; solo el
    # NOMBRE de la constraint queda viejo, y se corrige abajo.
    op.execute("ALTER TABLE conversations RENAME COLUMN project_id TO collection_id")
    op.execute(
        "ALTER TABLE conversations RENAME CONSTRAINT "
        "conversations_project_id_org_id_fkey TO conversations_collection_id_org_id_fkey"
    )
    # Una conversación en modo General (PR3) no pertenece a ninguna colección.
    op.execute("ALTER TABLE conversations ALTER COLUMN collection_id DROP NOT NULL")
    # El agrupador PERSONAL. Sin FK hasta PR4 — ver el docstring.
    op.execute("ALTER TABLE conversations ADD COLUMN project_id uuid NULL")

    # ---- 3. los dos índices de actividad, en su forma FINAL ---------------- #
    op.execute(f"DROP INDEX {_ACTIVITY_INDEX}")
    op.execute(
        f"""
        CREATE INDEX {_ACTIVITY_INDEX}
            ON conversations (org_id, owner_user_id, updated_at DESC)
        """
    )
    # Parcial: hasta PR4 no hay ninguna fila con project_id, así que el índice
    # no ocupa nada. `WHERE project_id IS NOT NULL` también es lo que impide que
    # la lista de un proyecto tenga que descartar las conversaciones sueltas.
    op.execute(
        f"""
        CREATE INDEX {_PROJECT_ACTIVITY_INDEX}
            ON conversations (org_id, owner_user_id, project_id, updated_at DESC)
            WHERE project_id IS NOT NULL
        """
    )

    # ---- 4. project_roles se retira ---------------------------------------- #
    op.execute("DROP POLICY IF EXISTS tenant_isolation_project_roles ON project_roles")
    op.execute("DROP TABLE project_roles")


def downgrade() -> None:
    # ---- 4'. project_roles vuelve, VACIA (pérdida declarada) --------------- #
    op.execute(
        """
        CREATE TABLE project_roles (
            user_id     uuid NOT NULL,
            project_id  uuid NOT NULL,
            org_id      uuid NOT NULL REFERENCES orgs(id),
            role        text NOT NULL CHECK (role IN
                          ('org_admin','project_manager','analyst','qa','viewer','none')),
            granted_at  timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, project_id),
            FOREIGN KEY (user_id, org_id) REFERENCES users(id, org_id),
            FOREIGN KEY (project_id, org_id) REFERENCES collections(id, org_id)
        )
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON project_roles TO mobeats_app")
    op.execute("ALTER TABLE project_roles ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE project_roles FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation_project_roles ON project_roles
            FOR ALL
            USING      (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        """
    )

    # ---- 3'. el índice de actividad vuelve a llevar el eje de contenido ---- #
    op.execute(f"DROP INDEX IF EXISTS {_PROJECT_ACTIVITY_INDEX}")
    op.execute(f"DROP INDEX IF EXISTS {_ACTIVITY_INDEX}")

    # ---- 2'. conversations ------------------------------------------------- #
    op.execute("ALTER TABLE conversations DROP COLUMN project_id")
    # DESTRUCTIVO Y DECLARADO: sin colección no hay fila representable en el
    # esquema viejo. Ver el contrato de rollback en el docstring.
    op.execute("DELETE FROM conversations WHERE collection_id IS NULL")
    op.execute("ALTER TABLE conversations ALTER COLUMN collection_id SET NOT NULL")
    op.execute("ALTER TABLE conversations RENAME COLUMN collection_id TO project_id")
    op.execute(
        "ALTER TABLE conversations RENAME CONSTRAINT "
        "conversations_collection_id_org_id_fkey TO conversations_project_id_org_id_fkey"
    )
    op.execute(
        f"""
        CREATE INDEX {_ACTIVITY_INDEX}
            ON conversations (org_id, owner_user_id, project_id, updated_at DESC)
        """
    )

    # ---- 1'. collections -> projects --------------------------------------- #
    for old, new in _CONSTRAINT_RENAMES:
        op.execute(f"ALTER TABLE collections RENAME CONSTRAINT {new} TO {old}")
    op.execute("ALTER INDEX collections_area_idx RENAME TO projects_area_idx")
    op.execute(
        "ALTER POLICY tenant_isolation_collections ON collections "
        "RENAME TO tenant_isolation_projects"
    )
    op.execute("ALTER TABLE collections RENAME TO projects")
