"""areas-niveles-proyectos-mvp1 — PR4: la tabla ``personal_projects``.

Revision ID: e8f9a0b1c2d3
Revises: d7e8f9a0b1c2
Create Date: 2026-09-04

DDL escrito a mano (sin autogenerate). ``env.py`` tiene ``target_metadata=None``.

POR QUE SE LLAMA ``personal_projects`` Y NO ``projects``
--------------------------------------------------------
``a4b5c6d7e8f9`` acaba de LIBERAR el nombre ``projects`` renombrando esa tabla a
``collections``, asi que reusarlo aca parece gratis y no lo es: el ``downgrade()``
de esa misma migracion renombra ``collections`` DE VUELTA a ``projects``. Con una
tabla viva ocupando ese nombre, la cadena de rollback deja de ser reversible y
falla por colision en vez de por una razon que alguien pueda leer.

El nombre largo ademas hace el grep inequivoco: ``projects`` en este repo
significa CARPETA DE CONTENIDO en 47 menciones de ``sources-management`` y en las
cuatro rutas anidadas de ``conversation-endpoints``. Dos cosas distintas con el
mismo nombre es el defecto que ``a4b5c6d7e8f9`` existio para arreglar; no se
reintroduce una revision despues.

LO QUE HACE IMPOSIBLE COMPARTIR UN PROYECTO — LAS TRES COSAS, Y NINGUNA SOLA
-----------------------------------------------------------------------------
El requirement ``el-proyecto-es-estrictamente-personal-y-no-compartible`` dice
*"MUST NOT existir ningun camino —API, UI ni criterio de area o nivel— para
compartirlo"*. "Ningun camino" no lo produce una convencion del handler:

1. **No hay columna de area, nivel ni destinatario.** No existe ningun VALOR que
   escribir para compartir. Es la mitad mas fuerte y la mas barata: cierra la
   idea un nivel antes que cualquier politica.
2. **``WITH CHECK`` identico al ``USING``.** La BASE rechaza escribir una fila
   con dueno ajeno. Sin el, ``USING`` solo ESCONDERIA la fila de un SELECT y un
   bug del handler podria crearla igual.
3. **``FORCE`` ademas de ``ENABLE``.** Sin FORCE el owner de la tabla queda
   exento de sus propias politicas, o sea que la politica sigue PARECIENDO
   presente en una revision mientras no rige para quien corre las migraciones.

EL PIN ES BOOLEANO, Y ESO ES NORMATIVO
---------------------------------------
``fijar-proyecto-es-personal-y-observable`` §7.4 declara FUERA DE ALCANCE el
*"criterio de orden entre fijados"* y dice que MUST NOT inventarse en apply. Un
``pinned_at timestamptz`` seria la mejora obvia y meteria de contrabando
exactamente eso: un orden total entre los fijados, decidido por accidente. Un
booleano no puede expresar ese orden ni queriendo.

LA FK COMPUESTA, Y POR QUE SU LISTA DE COLUMNAS NO ES OPCIONAL
---------------------------------------------------------------
``ON DELETE SET NULL (project_id)``. La lista de columnas es OBLIGATORIA: un
``SET NULL`` pelado nulea TODAS las columnas referenciantes, ``org_id``
incluida, y ``org_id`` es ``NOT NULL`` — o sea que borrar un proyecto abortaria.
La forma con lista es PG15+ y este repo corre PG16.

**Verificado por ejecucion, no por lectura**: es sintaxis reciente y nadie la
habia corrido en este repo. Probado contra PostgreSQL 16.14 antes de escribir
esta migracion (el DELETE nulea ``project_id`` y CONSERVA ``org_id``), y
``test_the_conversations_fk_is_composite_and_nulls_only_the_project_column`` lo
fija en ``confdelsetcols``.

Y la FK lleva ``org_id`` por una razon de seguridad, no de prolijidad: la
validacion de integridad referencial **NO esta sujeta a RLS** —el mecanismo que
``20260820_0001:69-74`` documenta— asi que es el unico camino legitimo que
bypassea la politica. Con una FK simple sobre ``project_id``, borrar un proyecto
de una organizacion podria nulear conversaciones de OTRA por ese camino. Con
``org_id`` adentro, la asociacion cruzada no se puede escribir de entrada.

EL TRIGGER DE ``updated_at`` ES PROPIO, NO SE COMPARTE
-------------------------------------------------------
Misma decision y misma razon que ``20260820_0001`` tomo para ``conversations``:
la funcion de ``sources`` pertenece al contrato de rollback de OTRA migracion, y
compartirla haria que dropearla alla rompiera esta tabla.

``WHEN (pg_trigger_depth() = 0)`` se copia del precedente, y aca ademas tiene un
efecto MEDIDO sobre ``conversations``: el ``SET NULL`` de la FK corre a
profundidad > 0, asi que borrar un proyecto NO toca el ``updated_at`` de sus
conversaciones y el historial no se reordena solo. Medido con su control
discriminante (sin la clausula ``WHEN``, la misma cascada SI lo toca) y fijado
por ``test_deleting_a_project_does_not_reorder_the_owners_history``.

CONTRATO DE ROLLBACK — SIN PERDIDA SILENCIOSA
-----------------------------------------------
``downgrade()`` hace tres cosas en este orden, y las tres son necesarias:

  1. **Dropea la FK de ``conversations``**, que vive en una tabla que esta
     migracion no posee: un ``DROP TABLE`` no se la lleva y dejarla colgada
     haria fallar el proximo ``upgrade`` por nombre duplicado.
  2. **Nulea ``conversations.project_id``.** Sin esto la columna queda
     apuntando a filas de una tabla que el paso 3 dropea, y el proximo
     ``upgrade`` NO PUEDE recrear la FK: falla validandola contra referencias
     colgadas. Medido — el test de reversibilidad fallo exactamente asi antes
     de que este paso existiera.
     **Este paso NO es de la misma clase que el ``DELETE`` que ``a4b5c6d7e8f9``
     tenia** (y que ya no tiene: se reemplazo por una negativa explicita). Lo
     que se pierde aca es el AGRUPAMIENTO —las conversaciones sobreviven
     enteras— mientras que aquel borraba las conversaciones mismas. Que las dos
     cosas se citaran como precedente mutuo es lo que hizo que la premisa
     caducada de alla se leyera como respaldada; no lo estaba.
     **Efecto colateral declarado:** ese ``UPDATE`` corre a profundidad 0, asi
     que SI dispara ``conversations_set_updated_at`` y mueve el ``updated_at``
     de las conversaciones agrupadas. Se acepta: un downgrade no es una accion
     del usuario y el orden del historial no es un dato que haya que preservar
     a traves de un rollback de esquema.
  3. **Dropea la tabla, su politica, su trigger, su indice y la funcion.** Las
     filas de ``personal_projects`` se pierden; las conversaciones sobreviven
     con ``project_id`` NULL, que es exactamente el estado en el que la columna
     nacio en ``a4b5c6d7e8f9``. No hay dump: el agrupamiento es reconstruible
     por el usuario y no hay datos productivos (``openspec/config.yaml:14``).
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "e8f9a0b1c2d3"
down_revision: str = "d7e8f9a0b1c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "personal_projects"
_POLICY = "tenant_owner_isolation_personal_projects"
_TRIGGER = "personal_projects_set_updated_at"
_TRIGGER_FUNCTION = "personal_projects_touch_updated_at"
_ACTIVITY_INDEX = "ix_personal_projects_owner_activity"
#: El nombre que ``a4b5c6d7e8f9`` dejo libre al renombrar la FK vieja de
#: ``conversations`` a ``conversations_collection_id_org_id_fkey``. Vuelve a
#: usarse aca, ahora apuntando al agrupador PERSONAL, que es lo que la columna
#: ``project_id`` significa desde aquel rename.
_FK = "conversations_project_id_org_id_fkey"

#: UNA sola fuente para las dos expresiones de la politica. Escritas dos veces
#: divergirian, y la divergencia peor es la silenciosa: un ``WITH CHECK`` mas
#: laxo que el ``USING`` acepta filas que despues esconde.
_TWO_AXIS_PREDICATE = """(
        org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
    AND owner_user_id = NULLIF(current_setting('app.current_user_id', true), '')
)"""


def upgrade() -> None:
    # ---- 1. la tabla ------------------------------------------------------- #
    # UNIQUE (id, org_id) es lo que hace LEGAL la FK compuesta de abajo:
    # Postgres exige una constraint unica sobre la tupla EXACTA referenciada, y
    # que `id` ya sea la primary key no alcanza. Mismo patron que `collections`.
    op.execute(
        f"""
        CREATE TABLE {_TABLE} (
            id             uuid PRIMARY KEY,
            org_id         uuid NOT NULL REFERENCES orgs(id),
            owner_user_id  text NOT NULL CHECK (owner_user_id <> ''),
            name           text NOT NULL,
            pinned         boolean NOT NULL DEFAULT false,
            created_at     timestamptz NOT NULL DEFAULT now(),
            updated_at     timestamptz NOT NULL DEFAULT now(),
            UNIQUE (id, org_id)
        )
        """
    )

    # ---- 2. el indice del listado ------------------------------------------ #
    # La MISMA clave que `ix_conversations_owner_activity`, porque la consulta
    # es la misma forma: el listado de una PERSONA dentro de una organizacion,
    # ordenado por ultima actualizacion.
    op.execute(
        f"""
        CREATE INDEX {_ACTIVITY_INDEX}
            ON {_TABLE} (org_id, owner_user_id, updated_at DESC)
        """
    )

    # ---- 3. updated_at por trigger, no por cada escritor ------------------- #
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION {_TRIGGER_FUNCTION}() RETURNS trigger AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        f"""
        CREATE TRIGGER {_TRIGGER}
            BEFORE UPDATE ON {_TABLE}
            FOR EACH ROW
            WHEN (pg_trigger_depth() = 0)
            EXECUTE FUNCTION {_TRIGGER_FUNCTION}()
        """
    )

    # ---- 4. grants: los cuatro, DELETE incluido ---------------------------- #
    # Al reves que `20260820_0001`, que retuvo DELETE sobre `conversations`
    # mientras el borrado era una decision de producto ABIERTA. UC-P4 especifica
    # eliminar un proyecto, asi que el grant se abre en LA migracion que crea la
    # tabla y no "por las dudas" en otra.
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {_TABLE} TO mobeats_app")

    # ---- 5. RLS: ENABLE *y* FORCE, dos ejes, WITH CHECK identico ----------- #
    op.execute(f"ALTER TABLE {_TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {_TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {_POLICY} ON {_TABLE} FOR ALL
            USING      {_TWO_AXIS_PREDICATE}
            WITH CHECK {_TWO_AXIS_PREDICATE}
        """
    )

    # ---- 6. la FK que `a4b5c6d7e8f9` dejo pendiente ------------------------ #
    # Aquella migracion creo `conversations.project_id` SIN FK a proposito y
    # escribio por que: la tabla referenciada se crea aca. El indice parcial
    # `ix_conversations_project_activity` ya quedo alla en su forma final, asi
    # que esta migracion no lo toca.
    op.execute(
        f"""
        ALTER TABLE conversations
          ADD CONSTRAINT {_FK}
          FOREIGN KEY (project_id, org_id) REFERENCES {_TABLE}(id, org_id)
          ON DELETE SET NULL (project_id)
        """
    )


def downgrade() -> None:
    # Orden inverso. La FK PRIMERO y explicitamente: vive en `conversations`,
    # que esta migracion no posee, asi que un `DROP TABLE` no se la lleva
    # —dejaria la constraint colgada y el proximo upgrade fallaria por nombre
    # duplicado—. Sin `IF EXISTS`: un drop que no matchea nada se ve igual que
    # uno que funciono, y aca preferimos el ruido.
    op.execute(f"ALTER TABLE conversations DROP CONSTRAINT {_FK}")
    # PERDIDA DECLARADA, Y EXPLICITA: sin esto, `conversations.project_id` queda
    # apuntando a filas de una tabla que la linea de abajo dropea, y el `upgrade`
    # NO PUEDE recrear la FK — falla validandola contra referencias colgadas.
    # O sea que el ciclo downgrade->upgrade dejaria de ser reversible.
    #
    # No es una hipotesis: este UPDATE se agrego DESPUES de que
    # `test_downgrade_removes_everything_and_upgrade_restores` fallara
    # exactamente asi, con `Key (project_id, org_id)=(...) is not present in
    # table "personal_projects"`.
    #
    # Lo que se pierde es el AGRUPAMIENTO, no las conversaciones: quedan como
    # nacieron en `a4b5c6d7e8f9`, con `project_id` NULL y en el historial
    # general. Las filas de `personal_projects` tampoco se recuperan.
    op.execute("UPDATE conversations SET project_id = NULL WHERE project_id IS NOT NULL")
    op.execute(f"DROP TRIGGER {_TRIGGER} ON {_TABLE}")
    op.execute(f"DROP POLICY {_POLICY} ON {_TABLE}")
    op.execute(f"DROP INDEX {_ACTIVITY_INDEX}")
    op.execute(f"DROP TABLE {_TABLE}")
    # La funcion NO se va con la tabla. Es exactamente el residuo que un
    # downgrade "que dropea tablas" deja atras.
    op.execute(f"DROP FUNCTION {_TRIGGER_FUNCTION}()")
