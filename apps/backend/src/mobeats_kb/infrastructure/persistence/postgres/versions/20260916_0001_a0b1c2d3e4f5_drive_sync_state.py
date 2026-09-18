"""drive-shared-drive-sync — estado del sync de Drive: 3 tablas, columnas y rol.

Revision ID: a0b1c2d3e4f5
Revises: f9a0b1c2d3e4
Create Date: 2026-09-16

QUE AGREGA
----------
1. ``drive_sync_cursor``  — un cursor de ``changes.list`` por (org, unidad).
2. ``drive_folder_map``   — carpeta de Drive -> collection, con la arista al
   padre para poder invalidar descendientes cuando una carpeta se mueve.
3. ``drive_file_state``   — la maquina de estados por archivo (D9).
4. ``collections`` += la identidad resuelta del vinculo (D13) y el estado de
   listado de la carpeta (D23).
5. El rol ``mobeats_drive_sync``, NOBYPASSRLS, con UNA policy angosta (D20).

Hand-written DDL (no autogenerate). ``env.py`` tiene ``target_metadata=None``.

POR QUE LAS TRES TABLAS REPITEN EL PATRON B2 AL PIE DE LA LETRA
---------------------------------------------------------------
``org_id uuid NOT NULL REFERENCES orgs(id)``, ``UNIQUE (id, org_id)``, FKs
COMPUESTAS hacia ``collections``/``sources``, ``ENABLE`` **y** ``FORCE ROW LEVEL
SECURITY``, y una policy ``tenant_isolation_*`` con ``USING`` **y** ``WITH
CHECK`` sobre ``NULLIF(current_setting('app.current_org_id', true), '')::uuid``.

El ``NULLIF`` no es adorno: en una conexion del pool el GUC devuelve cadena
vacia despues del reset del COMMIT, y ``''::uuid`` es un cast que revienta (500).
``NULLIF`` lo mapea a NULL, ``org_id = NULL`` es falso, y la tabla devuelve 0
filas — fail-closed, que es lo que el spec ``rls-multitenancy`` exige
textualmente para estas tablas.

La FK compuesta tampoco es adorno: la validacion de una FK **no** pasa por RLS,
asi que sin ``(collection_id, org_id)`` una fila del org A podria apuntar a una
collection del org B y ninguna policy lo impediria.

LO QUE ESTA MIGRACION **NO** HACE, Y ES DELIBERADO
---------------------------------------------------
* **No amplia el ``CHECK`` de ``sources.status`` con ``'suspended'``** (tasks
  §0.4 C2, resuelto a favor del spec). Cuando un documento se suspende la
  INGESTA si se completo: los chunks se cortaron por una decision de nivel sync.
  Meter ese hecho en la columna de ingesta reintroduce el defecto que separar
  ``Estado`` de ``Sincronización`` existe para cerrar. La suspension vive en
  ``drive_file_state.state``. El diagrama 3 de ``design.md`` todavia escribe
  ``sources.status='suspended'`` y esta desactualizado.
* **No backfillea la identidad de Drive de los links ya guardados** (D13):
  requeriria red dentro de Alembic. ``drive_link IS NOT NULL AND drive_id IS
  NULL`` significa *vinculado legacy, no sincronizable*, y se resuelve al
  re-guardar el link.

CONTRATO DE ROLLBACK
--------------------
``downgrade()`` borra las tres tablas, las cuatro columnas y los privilegios del
rol. Es **aditiva en el otro sentido**: no toca ``sources`` ni ``chunks``, asi
que **no destruye contenido ingerido** — es la palanca de rollback que declara
el proposal. El ROL NO SE BORRA, por la misma razon que ``mobeats_reconciler``:
los roles son de CLUSTER y los privilegios son por base, asi que un ``DROP ROLE``
falla mientras el rol tenga privilegios en cualquier otra base del mismo cluster
(la suite clona ``kb_test_template``, o sea que siempre los tiene en dos).
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "a0b1c2d3e4f5"
down_revision: str = "f9a0b1c2d3e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# El predicado B2 endurecido, escrito UNA vez. Repetirlo a mano en seis lugares
# es como se cuela un `current_setting` sin `NULLIF` en la septima policy.
_TENANT_PREDICATE = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"

# Los estados internos de archivo (tasks §0.1). Son los nombres INTERNOS; el
# conjunto cerrado que la API publica (`SyncStatus`) es una proyeccion de estos,
# no un renombre, y se resuelve en el serializador (clúster G).
_FILE_STATES = ("pending", "ingested", "suspended", "removed", "access_lost", "tombstoned")

# Los estados de carpeta son ESPAÑOL porque el spec los nombra y el spec es
# autoritativo sobre nombres de estado; los de archivo son ingles porque el spec
# no los nombra. La mezcla esta declarada en tasks §0.2, no es un descuido.
_FOLDER_SYNC_STATES = ("pendiente", "listando", "activa")

_TABLES = ("drive_file_state", "drive_folder_map", "drive_sync_cursor")


def _in_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    # ---- 1. cursor por (org, unidad) --------------------------------------- #
    # Sin FK a `collections`: el cursor es del CORPUS (la unidad compartida), no
    # de una carpeta. Varias carpetas vinculadas de la misma unidad comparten
    # este cursor, que es justo por lo que el listado inicial no puede pisarlo
    # (D23) — lo pisaria con el resultado de un listado parcial.
    op.execute(
        """
        CREATE TABLE drive_sync_cursor (
            id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            org_id               uuid NOT NULL REFERENCES orgs(id),
            drive_id             text NOT NULL,
            page_token           text NOT NULL,
            last_drained_at      timestamptz,
            last_dispatched_at   timestamptz,
            consecutive_failures integer NOT NULL DEFAULT 0,
            created_at           timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, org_id),
            UNIQUE (org_id, drive_id)
        )
        """
    )

    # ---- 2. mapa carpeta -> collection ------------------------------------- #
    # `parent_folder_id` es la ARISTA hacia arriba. Existe para que mover una
    # carpeta pueda invalidar sus descendientes cacheados: sin ella, un archivo
    # anidado seguiria resolviendo a la sensibilidad vieja indefinidamente.
    op.execute(
        """
        CREATE TABLE drive_folder_map (
            id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            org_id           uuid NOT NULL REFERENCES orgs(id),
            folder_id        text NOT NULL,
            collection_id    uuid NOT NULL,
            parent_folder_id text,
            resolved_at      timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, org_id),
            UNIQUE (org_id, folder_id),
            FOREIGN KEY (collection_id, org_id) REFERENCES collections(id, org_id)
        )
        """
    )

    # ---- 3. estado por archivo --------------------------------------------- #
    # `source_id` es NULL mientras la fila esta `pending`: la intencion se
    # escribe antes de que exista la fuente (D15, etapa de drenar).
    #
    # `suspended_from_collection_id` guarda de DONDE salio el documento. Una
    # suspension NUNCA muta `sources.collection_id` (eso seria la
    # reclasificacion automatica M2, fuera de alcance), asi que el dato tiene
    # que vivir en algun lado para que el levantado sepa contra que comparar.
    #
    # `relative_path` se almacena COMPLETO, con el primer segmento clasificado
    # incluido (D19). El recorte ocurre en el serializador de respuesta, no aca:
    # otros lectores (exportes, citas) consumen esta misma fila.
    op.execute(
        f"""
        CREATE TABLE drive_file_state (
            id                            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            org_id                        uuid NOT NULL REFERENCES orgs(id),
            drive_id                      text NOT NULL,
            file_id                       text NOT NULL,
            collection_id                 uuid NOT NULL,
            source_id                     uuid,
            state                         text NOT NULL DEFAULT 'pending'
                                            CHECK (state IN ({_in_list(_FILE_STATES)})),
            content_hash                  text,
            relative_path                 text NOT NULL DEFAULT '',
            export_mime                   text,
            last_seen_at                  timestamptz NOT NULL DEFAULT now(),
            suspended_from_collection_id  uuid,
            created_at                    timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, org_id),
            UNIQUE (org_id, drive_id, file_id),
            FOREIGN KEY (collection_id, org_id) REFERENCES collections(id, org_id),
            FOREIGN KEY (source_id, org_id) REFERENCES sources(id, org_id),
            FOREIGN KEY (suspended_from_collection_id, org_id)
                REFERENCES collections(id, org_id)
        )
        """
    )

    # El indice que usa la etapa de DESPACHAR (D15): "dame los pendientes de
    # esta unidad". Parcial porque `pending` es una minoria transitoria de la
    # tabla en regimen — el resto esta `ingested`.
    op.execute(
        "CREATE INDEX ix_drive_file_state_pending ON drive_file_state (org_id, drive_id) "
        "WHERE state = 'pending'"
    )
    # La correspondencia fuente -> archivo de Drive, que la reingesta necesita
    # recorrer al reves (ADR-021: el mismo `source_id` se reingesta, no se
    # duplica).
    op.execute(
        "CREATE INDEX ix_drive_file_state_source ON drive_file_state (source_id) "
        "WHERE source_id IS NOT NULL"
    )

    # ---- 4. identidad del vinculo en `collections` (D13) -------------------- #
    # Las cuatro NULLABLE: "carpeta sin vincular" y "vinculada legacy" son
    # estados VALIDOS, no defaults que haya que sustituir. Mismo razonamiento
    # que `sensitivity` y que `drive_link` en sus propias migraciones.
    op.execute("ALTER TABLE collections ADD COLUMN drive_id text NULL")
    op.execute("ALTER TABLE collections ADD COLUMN drive_folder_id text NULL")
    op.execute("ALTER TABLE collections ADD COLUMN drive_link_verified_at timestamptz NULL")
    op.execute(
        "ALTER TABLE collections ADD COLUMN drive_sync_state text NULL "
        f"CHECK (drive_sync_state IS NULL OR drive_sync_state IN "
        f"({_in_list(_FOLDER_SYNC_STATES)}))"
    )

    # ---- 5. GRANTs al rol de app (NOBYPASSRLS, creado por B2) --------------- #
    for table in _TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO mobeats_app")

    # ---- 6. ENABLE **y** FORCE RLS ----------------------------------------- #
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")

    # ---- 7. policies de aislamiento por org -------------------------------- #
    for table in _TABLES:
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_{table} ON {table} FOR ALL
                USING      ({_TENANT_PREDICATE})
                WITH CHECK ({_TENANT_PREDICATE})
            """
        )

    # ---- 8. el rol del barrido cross-tenant (D20) -------------------------- #
    # Mismo molde que `mobeats_reconciler`: creacion idempotente y re-afirmacion
    # INCONDICIONAL de los atributos. Un rol pre-creado fuera de banda CON
    # BYPASSRLS es exactamente la fuga que R7 existe para cerrar, asi que los
    # atributos se re-aplican en vez de asumirse.
    #
    # NOLOGIN Y SIN PASSWORD: publicar una credencial que funciona para un rol
    # que todavia nadie consume es todo el riesgo y ninguno de los beneficios.
    # Cuando el cron se despliegue, quien lo despliega hace
    # `ALTER ROLE mobeats_drive_sync LOGIN PASSWORD ...` desde el secrets
    # manager y cablea DRIVE_SYNC_DATABASE_URL. Paso deliberado y auditable.
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mobeats_drive_sync') THEN
                CREATE ROLE mobeats_drive_sync NOLOGIN NOINHERIT NOCREATEROLE NOCREATEDB;
            END IF;
            ALTER ROLE mobeats_drive_sync NOINHERIT NOCREATEROLE NOCREATEDB;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = current_user AND rolsuper) THEN
                ALTER ROLE mobeats_drive_sync NOSUPERUSER NOBYPASSRLS NOREPLICATION;
            END IF;
        END
        $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO mobeats_drive_sync")

    # LA lectura cross-tenant, y es UNA sola tabla: tokens de pagina e ids de
    # unidad, cero contenido. Estrictamente menor que la del reconciler, que lee
    # `sources`.
    op.execute("GRANT SELECT ON drive_sync_cursor TO mobeats_drive_sync")
    op.execute(
        """
        CREATE POLICY drive_sync_read_cursors ON drive_sync_cursor FOR SELECT
            TO mobeats_drive_sync
            USING (true)
        """
    )

    # Las escrituras del barrido siguen atadas al GUC: `tenant_isolation_*` no
    # lleva clausula TO, asi que aplica tambien a este rol, y sin GUC su
    # predicado no matchea ninguna fila. O sea que el poder cross-tenant de este
    # rol se limita a MIRAR cursores — un bug en un WHERE no puede escribir
    # fuera del org que nombro.
    for table in _TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON {table} TO mobeats_drive_sync")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS drive_sync_read_cursors ON drive_sync_cursor")
    for table in _TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")

    # DROP OWNED BY, no una lista de REVOKEs: barre todo privilegio que el rol
    # tenga en ESTA base de una sola vez, y es inmune a que alguien agregue un
    # GRANT arriba y se olvide del revoke de aca. Guardado por si el rol no
    # existe (una base que nunca vio el upgrade).
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mobeats_drive_sync') THEN
                EXECUTE 'DROP OWNED BY mobeats_drive_sync';
            END IF;
        END
        $$
        """
    )

    op.execute("DROP INDEX IF EXISTS ix_drive_file_state_source")
    op.execute("DROP INDEX IF EXISTS ix_drive_file_state_pending")
    # Orden de dependencia de FKs: primero la que referencia, despues las
    # referenciadas. Aca ninguna de las tres se referencia entre si, pero el
    # orden se conserva explicito para que agregar una FK interna no rompa el
    # downgrade en silencio.
    for table in _TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table}")

    for column in ("drive_sync_state", "drive_link_verified_at", "drive_folder_id", "drive_id"):
        op.execute(f"ALTER TABLE collections DROP COLUMN IF EXISTS {column}")
