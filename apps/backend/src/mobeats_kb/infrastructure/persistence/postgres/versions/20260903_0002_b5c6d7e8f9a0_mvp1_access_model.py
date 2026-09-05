"""areas-niveles-proyectos-mvp1 — PR2a: areas, niveles, grants y sensibilidad.

Revision ID: b5c6d7e8f9a0
Revises: a4b5c6d7e8f9
Create Date: 2026-09-03

DDL escrito a mano (sin autogenerate). ``env.py`` tiene ``target_metadata=None``.

QUE AGREGA (design.md, "Migracion 2 (PR2a) — areas, niveles, grants")
----------------------------------------------------------------------
1. ``collections.sensitivity`` + el indice unico parcial que hace BIYECTIVO el
   par ``(area_id, sensitivity)`` con una coleccion. Es el eje entero del
   cambio: el chunk ya apunta a la coleccion, asi que la sensibilidad NO agrega
   una dimension a la consulta, convierte la que ya existe de escalar a
   conjunto. Cero columnas nuevas en ``chunks``, cero backfill.
2. ``subareas`` (informativa), ``area_levels`` (los 3 Niveles fijos),
   ``level_area_access`` (la matriz DISPERSA) y ``platform_permission_grants``
   (los ``permission_key`` habilitados).
3. Las columnas de sujeto en ``users`` y las de scope en ``conversations``.

Las 4 tablas nuevas nacen con ``ENABLE`` + ``FORCE ROW LEVEL SECURITY``, su
politica ``tenant_isolation_*`` con el lenguaje exacto de ``20260824_0003`` y
``GRANT`` a ``mobeats_app``.

POR QUE LA MATRIZ ES DISPERSA Y NO DENSA
-----------------------------------------
Fila presente = acceso; ausencia = sin acceso (fail-closed). La matriz real
tiene 85 accesos sobre 729 celdas, asi que un modelo denso escribiria ~88% de
filas inertes — y una fila ``false`` que se pierde es indistinguible de una que
nunca existio, mientras que una fila ausente siempre significa lo mismo.

DOS CORRECCIONES AL DDL DEL DESIGN, LAS DOS OBLIGATORIAS
----------------------------------------------------------
El design escribe ``users_subject_shape CHECK (is_admin <> (level_id IS NOT
NULL))``. Ese predicado es FALSO para un usuario sin sujeto (``is_admin=false``
y ``level_id IS NULL`` dan ``false <> false``), y eso rompe dos cosas a la vez:

  * la migracion misma, que valida el CHECK contra TODA fila existente de
    ``users`` — y toda fila existente entra con ``is_admin=false`` y
    ``level_id NULL``;
  * el requisito de seguridad de esta misma entrega. El delta de
    ``identity-provisioning`` exige que un usuario auto-aprovisionado quede
    "sin Area, sin Nivel y sin marca de administrador". Con el CHECK del design
    ese estado es INEXPRESABLE, o sea que el fail-open del default ``org``/
    ``viewer`` no se podria cerrar.

Lo que §3 exige es que los tipos de sujeto sean mutuamente EXCLUYENTES, no que
todo usuario tenga uno. El predicado que dice exactamente eso es
``NOT (is_admin AND level_id IS NOT NULL)``: prohibe la unica combinacion
contradictoria y deja el usuario sin asignar como estado valido, que es lo que
la pantalla de alta de usuario necesita de todas formas (UC-R1 asigna el sujeto
DESPUES de crear la fila).

La segunda correccion es ``conversations``. ``scope_kind`` entra con DEFAULT
``'area'`` y ``conversations_scope_shape`` exige ``area_id NOT NULL`` cuando el
scope es ``'area'``; como ``area_id`` es una columna RECIEN creada, TODA
conversacion preexistente violaria el CHECK y la migracion fallaria. Las
conversaciones anteriores a este cambio no tienen area —estaban scopeadas a una
coleccion— asi que se marcan ``'general'``, que es literalmente lo que son: sin
area. El backfill va ANTES de agregar el CHECK, nunca despues.

TERCERA DIFERENCIA, ADITIVA: ``conversations.area_id`` LLEVA FK COMPUESTA
--------------------------------------------------------------------------
El design agrega la columna sin FK. Una ``area_id`` sin FK compuesta puede
nombrar un area de OTRA organizacion, que es el vector cross-tenant exacto que
los 2 tests CRITICAL de ``role_grants`` existen para cubrir. Se agrega
``FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id)``.

CONTRATO DE ROLLBACK
---------------------
``downgrade()`` revierte en orden de dependencia de FK: primero las columnas de
``conversations`` y ``users`` (referencian ``area_levels``/``subareas``), luego
``platform_permission_grants`` y ``level_area_access``, despues ``area_levels``
y ``subareas``, y al final la columna/indice de ``collections``.

DESTRUCTIVO Y DECLARADO: bajar borra TODA la configuracion de accesos y
permisos y TODA clasificacion de sensibilidad de las colecciones. Es capability
nueva — no hay nada anterior que preservar — pero la reconfiguracion posterior
es manual. ``scope_kind``/``area_id`` de las conversaciones tambien se pierden;
las conversaciones en si NO se tocan.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "b5c6d7e8f9a0"
down_revision: str = "a4b5c6d7e8f9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Los tres literales de sensibilidad. Se REPITEN aca a proposito en vez de
# importarse de `domain/value_objects/access.py`: una migracion es historia
# inmutable y debe seguir corriendo igual aunque el codigo de dominio cambie
# manana. Lo que ata las dos copias es un test, no un import.
_SENSITIVITY_LITERALS = "'publico_interno','restringido','confidencial'"

#: Las 4 tablas nuevas de tenant. Recorrida una sola vez para RLS + politica +
#: GRANT, de modo que agregar una tabla al DDL y olvidarle la politica exija
#: dos omisiones y no una.
_NEW_TENANT_TABLES = (
    "subareas",
    "area_levels",
    "level_area_access",
    "platform_permission_grants",
)


def _harden(table: str) -> None:
    """RLS ENABLE + FORCE + politica por ``org_id`` + GRANT al rol de app.

    El predicado es el de ``20260824_0003`` palabra por palabra: ``NULLIF(...,
    '')::uuid`` convierte el GUC ausente o vacio en ``NULL``, y ``org_id =
    NULL`` es ``NULL`` — o sea que sin GUC no matchea NINGUNA fila y la lectura
    devuelve 0 en vez de lanzar. Fail-closed sin ruido.
    """
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE  ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY tenant_isolation_{table} ON {table}
            FOR ALL
            USING      (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        """
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO mobeats_app")


def upgrade() -> None:
    # ---- collections.sensitivity: el eje entero del cambio ----------------- #
    #
    # NULLABLE a proposito. Una coleccion sin clasificar es un estado real
    # —existe desde antes de este cambio— y el resolver la trata como
    # inalcanzable (`sensitivity IS NOT NULL` en su WHERE). Ponerle un DEFAULT
    # la clasificaria en silencio, que es exactamente el fail-open que esta
    # entrega cierra en el otro extremo.
    op.execute(
        f"""
        ALTER TABLE collections
          ADD COLUMN sensitivity text NULL
          CHECK (sensitivity IN ({_SENSITIVITY_LITERALS}))
        """
    )
    # El indice PARCIAL es lo que hace biyectivo el par (area, sensibilidad):
    # sin `WHERE sensitivity IS NOT NULL` las colecciones sin clasificar
    # colisionarian entre si (NULLs distintos en un UNIQUE ordinario no
    # colisionan, pero el indice quedaria cargando filas que no representan
    # ninguna carpeta).
    op.execute(
        "CREATE UNIQUE INDEX collections_area_sensitivity_uq "
        "ON collections (org_id, area_id, sensitivity) WHERE sensitivity IS NOT NULL"
    )

    # ---- subareas: informativas, no filtran nada (§1, UC-A3) --------------- #
    #
    # `UNIQUE (id, org_id)` NO es decorativo: `users.subarea_id` la referencia
    # con FK compuesta, y Postgres exige un UNIQUE sobre la tupla EXACTA que la
    # FK apunta.
    op.execute(
        """
        CREATE TABLE subareas (
            id         uuid PRIMARY KEY,
            org_id     uuid NOT NULL REFERENCES orgs(id),
            area_id    uuid NOT NULL,
            name       text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, org_id),
            UNIQUE (org_id, area_id, name),
            FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id)
        )
        """
    )

    # ---- area_levels: los 3 Niveles fijos ---------------------------------- #
    #
    # `level_number` es la IDENTIDAD estable del Nivel (§3): el nombre se deriva
    # del numero y es de solo lectura. `alias` es opcional y SIN efecto
    # funcional — nada lo lee para decidir acceso, y el test de
    # `areas-folders-levels` lo fija.
    op.execute(
        """
        CREATE TABLE area_levels (
            id           uuid PRIMARY KEY,
            org_id       uuid NOT NULL REFERENCES orgs(id),
            area_id      uuid NOT NULL,
            level_number smallint NOT NULL CHECK (level_number IN (1,2,3)),
            alias        text NULL,
            created_at   timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, org_id),
            UNIQUE (org_id, area_id, level_number),
            FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id)
        )
        """
    )

    # ---- level_area_access: la matriz dispersa ----------------------------- #
    op.execute(
        f"""
        CREATE TABLE level_area_access (
            id               uuid PRIMARY KEY,
            org_id           uuid NOT NULL REFERENCES orgs(id),
            subject_kind     text NOT NULL CHECK (subject_kind IN ('level','admin')),
            subject_level_id uuid NULL,
            area_id          uuid NOT NULL,
            sensitivity      text NOT NULL CHECK (sensitivity IN ({_SENSITIVITY_LITERALS})),
            granted_at       timestamptz NOT NULL DEFAULT now(),
            granted_by       uuid NULL,
            FOREIGN KEY (subject_level_id, org_id) REFERENCES area_levels (id, org_id),
            FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id),
            CONSTRAINT level_area_access_subject_shape CHECK (
                (subject_kind = 'level' AND subject_level_id IS NOT NULL)
             OR (subject_kind = 'admin' AND subject_level_id IS NULL)
            )
        )
        """
    )
    # Dos indices parciales en vez de uno tolerante a NULL, misma razon que
    # `role_grants_*_uq` en `c0d1e2f3a4b5`: en un UNIQUE ordinario los NULL son
    # distintos entre si, asi que la fila de Admin (subject_level_id NULL) se
    # podria duplicar sin que nada la frene.
    op.execute(
        "CREATE UNIQUE INDEX level_area_access_level_uq ON level_area_access "
        "(subject_level_id, area_id, sensitivity) WHERE subject_level_id IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX level_area_access_admin_uq ON level_area_access "
        "(org_id, area_id, sensitivity) WHERE subject_kind = 'admin'"
    )

    # ---- platform_permission_grants: fila presente = permiso habilitado ---- #
    op.execute(
        """
        CREATE TABLE platform_permission_grants (
            id               uuid PRIMARY KEY,
            org_id           uuid NOT NULL REFERENCES orgs(id),
            subject_kind     text NOT NULL CHECK (subject_kind IN ('level','admin')),
            subject_level_id uuid NULL,
            permission_key   text NOT NULL,
            granted_at       timestamptz NOT NULL DEFAULT now(),
            FOREIGN KEY (subject_level_id, org_id) REFERENCES area_levels (id, org_id),
            CONSTRAINT ppg_subject_shape CHECK (
                (subject_kind = 'level' AND subject_level_id IS NOT NULL)
             OR (subject_kind = 'admin' AND subject_level_id IS NULL)
            )
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX ppg_level_uq ON platform_permission_grants "
        "(subject_level_id, permission_key) WHERE subject_level_id IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX ppg_admin_uq ON platform_permission_grants "
        "(org_id, permission_key) WHERE subject_kind = 'admin'"
    )

    for table in _NEW_TENANT_TABLES:
        _harden(table)

    # ---- users: el sujeto ---------------------------------------------------- #
    #
    # Ver el docstring del modulo: el CHECK NO es el del design. Prohibe solo la
    # combinacion contradictoria (admin CON nivel) y deja valido el usuario sin
    # sujeto, que es el estado que el aprovisionamiento self-service produce
    # despues de esta entrega y el que toda fila preexistente ya tiene.
    op.execute(
        """
        ALTER TABLE users
          ADD COLUMN is_admin   boolean NOT NULL DEFAULT false,
          ADD COLUMN level_id   uuid NULL,
          ADD COLUMN subarea_id uuid NULL,
          ADD FOREIGN KEY (level_id, org_id)   REFERENCES area_levels (id, org_id),
          ADD FOREIGN KEY (subarea_id, org_id) REFERENCES subareas (id, org_id),
          ADD CONSTRAINT users_subject_shape CHECK (NOT (is_admin AND level_id IS NOT NULL))
        """
    )

    # ---- conversations: el scope de la consulta ----------------------------- #
    #
    # EL DEFAULT ES 'general', NO 'area' COMO ESCRIBE EL DESIGN. Medido: con
    # DEFAULT 'area', `conversations_scope_shape` exige `area_id NOT NULL` y
    # TODO INSERT que no nombre las dos columnas nuevas es rechazado — o sea el
    # unico camino de creacion que existe hoy, tanto en produccion
    # (`conversation_repository.py`) como en 56 tests de integracion. El codigo
    # que puebla `scope_kind`/`area_id` es la unidad 3.5, en PR3; hasta que
    # llegue, un DEFAULT 'area' convierte esta migracion en una rotura de la
    # creacion de conversaciones.
    #
    # 'general' ademas es la direccion SEGURA de forma permanente, no solo
    # transitoria: una conversacion cuyo scope nadie declaro no deberia
    # reclamar en silencio un area que no tiene. En General el conjunto puede
    # ser vacio y eso degrada a 0 chunks sin error, que es la degradacion que
    # `general-query-scope` fija. Con 'area' implicito, en cambio, la fila
    # afirmaria pertenecer a un area concreta que nadie eligio.
    op.execute(
        """
        ALTER TABLE conversations
          ADD COLUMN scope_kind text NOT NULL DEFAULT 'general'
              CHECK (scope_kind IN ('area','general')),
          ADD COLUMN area_id uuid NULL,
          ADD FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id)
        """
    )
    # Redundante con el DEFAULT para las filas preexistentes, y aun asi
    # explicito: si alguien vuelve el DEFAULT a 'area' sin leer el comentario
    # de arriba, esta linea es lo que impide que la migracion falle sobre las
    # filas que ya estaban. El backfill va ANTES del CHECK, nunca despues.
    op.execute("UPDATE conversations SET scope_kind = 'general' WHERE area_id IS NULL")
    op.execute(
        """
        ALTER TABLE conversations
          ADD CONSTRAINT conversations_scope_shape CHECK (
              (scope_kind = 'area'    AND area_id IS NOT NULL)
           OR (scope_kind = 'general' AND area_id IS NULL)
          )
        """
    )


def downgrade() -> None:
    # conversations y users primero: referencian area_levels / subareas / areas.
    op.execute("ALTER TABLE conversations DROP CONSTRAINT IF EXISTS conversations_scope_shape")
    op.execute("ALTER TABLE conversations DROP COLUMN IF EXISTS area_id")
    op.execute("ALTER TABLE conversations DROP COLUMN IF EXISTS scope_kind")

    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_subject_shape")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS subarea_id")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS level_id")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS is_admin")

    # Las politicas caen implicitamente con DROP TABLE; se nombran igual para
    # que un lector no tenga que saberlo.
    for table in reversed(_NEW_TENANT_TABLES):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
        op.execute(f"DROP TABLE IF EXISTS {table}")

    op.execute("DROP INDEX IF EXISTS collections_area_sensitivity_uq")
    op.execute("ALTER TABLE collections DROP COLUMN IF EXISTS sensitivity")
