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
política y sus grants. Tiene UNA pérdida declarada y UNA negativa explícita:

  1. **Pérdida declarada.** Las filas de ``project_roles`` no se pueden
     recuperar — la tabla se dropea en ``upgrade()``. Es la misma clase de
     pérdida declarada en ``20260824_0003:158-160``.
  2. **Negativa explícita.** ``conversations.collection_id`` vuelve a
     ``NOT NULL``, y una conversación sin colección no tiene representación en
     el esquema viejo. El downgrade **se niega**: cuenta las filas con
     ``collection_id IS NULL`` y, si hay alguna, levanta con un mensaje que
     dice cuántas son y qué hacer. No borra nada.

POR QUE SE NIEGA Y NO BORRA — LA PREMISA VIEJA CADUCO EN ESTE MISMO CAMBIO
----------------------------------------------------------------------------
Este paso ejecutaba ``DELETE FROM conversations WHERE collection_id IS NULL``,
autorizado por una premisa que decía *"hoy no puede haber ninguna (nada las
escribe hasta PR3)"*. **Esa premisa dejó de ser cierta en esta misma rama.**
Desde PR3c, ``api/routers/query.py`` construye toda conversación nueva con
``project_id=None`` SIN CONDICION —ese campo del dominio es la columna
``collection_id``— y no existe ``POST /conversations`` por diseño (D2). O sea
que ``collection_id IS NULL`` pasó de no matchear ninguna fila a ser el estado
de TODAS las que el producto crea. La ruta de compartir (``share_as_copy``)
copia el ``collection_id`` del origen, así que propaga el NULL en vez de
acotarlo.

Y el argumento que autorizaba el DELETE —*"sin él, el ``SET NOT NULL`` fallaría
a mitad de camino y dejaría el downgrade sin completar, que es peor que una
pérdida declarada"*— no sobrevive por DOS razones independientes, las dos
medidas y no razonadas:

  * **Su premisa de atomicidad era falsa.** ``env.py`` envuelve
    ``run_migrations()`` en UN solo ``context.begin_transaction()`` y nunca fija
    ``transaction_per_migration``, así que la corrida ENTERA es una transacción
    y Alembic lo dice en su propio log (*"Will assume transactional DDL"*).
    Un ``SET NOT NULL`` que falla no puede dejar el esquema a mitad de camino:
    Postgres revierte la corrida completa. La disyuntiva nunca fue "perder datos
    o quedar a medias"; era "perder datos o abortar limpio".
    ``test_a_refused_downgrade_rolls_back_the_whole_run`` lo verifica POR
    EJECUCION, y su sonda discriminante es ``personal_projects``: la crea la
    ULTIMA migración de la cadena, cuyo ``downgrade()`` corre ANTES que este y
    la dropea. Que siga existiendo después de una corrida fallida es lo único
    que distingue una transacción por corrida de una por migración.
  * **El DELETE causaba exactamente lo que decía evitar.**
    ``conversation_messages`` referencia ``conversations`` por FK compuesta SIN
    ``ON DELETE CASCADE`` (``20260820_0001:165-166``), y ``/query`` persiste el
    primer turno en la MISMA transacción que crea la conversación. Así que el
    DELETE nunca borró nada: levantaba ``ForeignKeyViolationError`` sobre
    ``conversation_messages_conversation_id_org_id_owner_sub_fkey`` y abortaba
    la corrida. Medido, no deducido. El paso que existía para que el downgrade
    completara era el que impedía que completara.

LAS OTRAS DOS SALIDAS, Y POR QUE NINGUNA SIRVE
------------------------------------------------
* **Seguir borrando.** No es el statu quo: hoy NO funciona. Para que borrara
  habría que AGREGAR un ``DELETE FROM conversation_messages``, es decir ampliar
  deliberadamente el radio de daño para volver posible la destrucción total del
  historial y de todos sus turnos. Una vía de recuperación cuya condición de
  éxito es "no quedó nada del usuario" no es una vía de recuperación, y no hay
  dump del que volver.
* **Representarlas con un centinela** (una colección "sin colección" a la que
  apuntar). Es la *fila mentirosa* que ``ADR-040`` rechazó, y este eje ya la
  rechazó por su cuenta: el comentario de ``query.py`` sobre este mismo campo
  dice que elegir un valor para que el predicado cierre *"would be the 'lying
  row' ADR-040 rejected"*. Además el centinela tendría que ser una fila REAL de
  ``collections`` (la FK es compuesta), así que el downgrade CREARIA datos para
  satisfacer una constraint, y el próximo ``upgrade`` no tendría forma de
  distinguir pertenencia-centinela de pertenencia real. Convierte una negativa
  detectable en corrupción silenciosa y permanente.

Un downgrade que se niega es recuperable: el operador ve cuántas filas lo
bloquean, decide, y reintenta. Uno que borra no admite reintento.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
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

#: Marcador del mensaje de negativa. Existe para que un test pueda distinguir
#: "esta migración se negó" de "la base tiró un error cualquiera": la version
#: anterior de este paso TAMBIEN fallaba acá (por FK), y Alembic imprime el SQL
#: ofensor en el traceback, así que buscar el predicado ``collection_id IS
#: NULL`` en la salida daba verde sin que existiera ninguna guarda. Medido.
_REFUSAL_MARKER = "REFUSING TO DOWNGRADE"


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


def _refuse_if_any_conversation_has_no_collection() -> None:
    """Abortar el downgrade si hay conversaciones que el esquema viejo no puede representar.

    Va PRIMERO y antes de tocar nada. La corrida es atómica igual (ver el
    docstring), así que el orden no cambia la seguridad — cambia el diagnóstico:
    fallar antes de escribir deja un log donde la causa es lo primero que se lee.
    """
    orphaned = (
        op.get_bind()
        .execute(sa.text("SELECT count(*) FROM conversations WHERE collection_id IS NULL"))
        .scalar_one()
    )
    if not orphaned:
        return
    # El mensaje NO trae SQL listo para pegar, y es deliberado en las dos
    # direcciones: `ruff` marca S608 sobre un literal con forma de query aunque
    # sea prosa, y —lo que importa más— una sentencia copiable invita a
    # ejecutarla sin leerla, que es exactamente la decisión que esta guarda
    # existe para forzar.
    raise RuntimeError(
        f"{_REFUSAL_MARKER} a4b5c6d7e8f9: {orphaned} conversation(s) have no collection "
        "and have no representation in the pre-rename schema, where that column is "
        "NOT NULL.\n"
        "\n"
        "These are the General-mode conversations that /query creates; since PR3c that "
        "is every conversation the product writes, so this is almost certainly the whole "
        "history, not a leftover.\n"
        "\n"
        "This migration will NOT delete them. Nothing has been modified — the entire "
        "downgrade run was rolled back. To proceed, decide explicitly and then re-run:\n"
        "  * give each of those rows a collection, or\n"
        "  * remove them yourself, their turns first — conversation_messages has no "
        "cascade — after taking a dump."
    )


def downgrade() -> None:
    # La negativa va antes que todo. No borra, no repara y no adivina: ver
    # "POR QUE SE NIEGA Y NO BORRA" en el docstring.
    _refuse_if_any_conversation_has_no_collection()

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
    # Sin DELETE. La guarda de arriba ya garantizó que no queda ninguna fila con
    # `collection_id IS NULL`, así que este `SET NOT NULL` no puede fallar por
    # esa causa — y si alguna vez falla, es señal de que la guarda dejó de
    # cubrir el predicado, no una invitación a borrar filas.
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
