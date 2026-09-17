"""drive-shared-drive-sync (correccion del review, C-1) — el barrido puede VER
las carpetas que quedaron `pendiente`.

Revision ID: c2d3e4f5a6b7
Revises: b1c2d3e4f5a6
Create Date: 2026-09-17

POR QUE HACE FALTA UNA SEGUNDA LECTURA CROSS-TENANT
----------------------------------------------------
Hasta aca el cron descubria trabajo de UNA sola forma: barriendo
``drive_sync_cursor`` (policy ``drive_sync_read_cursors``, D20). Y el cursor de
un corpus lo crea ``run_initial_sync``. O sea que una carpeta que nunca llego a
sincronizar por primera vez **no tiene cursor**, y por lo tanto es invisible para
el barrido: ``list_cursors`` devuelve la lista vacia y no hay corpus que visitar.

Eso convierte en falso el backstop que tres caminos prometen ("la carpeta queda
pendiente y el cron la recoge"), y el peor de los tres es la secuencia normal de
rollout: con ``DRIVE_SYNC_ENABLED`` apagado se vincula una carpeta —el ``PUT``
persiste identidad y deja ``pendiente``, pero no encola nada— se prende el flag,
y esa carpeta no sincroniza NUNCA.

El rescate no puede colgarse de los cursores, porque el caso que hay que rescatar
es justamente el que no tiene cursor. Tiene que preguntar por
``collections.drive_sync_state``, y esa pregunta es cross-tenant por la misma
razon que la de los cursores: el cron no tiene un org, tiene que descubrirlos.

QUE SE LE ABRE AL ROL, Y QUE SIGUE CERRADO
-------------------------------------------
La policy es la mas angosta que la pregunta admite, en las DOS dimensiones:

* **por filas**: solo las que estan ``pendiente`` CON identidad resuelta. Una
  carpeta ``activa``, una sin vincular y una "vinculada legacy" (D13) siguen
  siendo invisibles para este rol.
* **por columnas**: el ``GRANT`` nombra cinco (``id``, ``org_id``, ``drive_id``,
  ``drive_folder_id``, ``drive_sync_state``). ``name`` y ``sensitivity`` NO
  estan: el rol no puede leer como se llama una carpeta ni que tan restringida
  es, ni siquiera de las filas que su policy le deja ver. Un ``SELECT *`` de este
  rol contra ``collections`` responde ``permission denied``.

  ``drive_sync_state`` figura porque en Postgres el privilegio por columna
  alcanza a TODA referencia de la consulta, ``WHERE`` incluido: sin el, el propio
  filtro por ``= 'pendiente'`` da ``permission denied`` y la lectura no se puede
  escribir. (La expresion de la policy no necesita el grant —la evalua el motor—
  pero la del usuario si.) Es el estado de listado de una carpeta, no contenido.

Sigue sin poder escribir nada: ``tenant_isolation_collections`` no lleva clausula
``TO``, asi que aplica tambien a este rol y su ``WITH CHECK`` rechaza cualquier
escritura fuera del org nombrado por el GUC — que este rol nunca setea.

Las policies PERMISIVAS se combinan con OR, asi que esta se suma a
``tenant_isolation_collections`` sin debilitarla: para ``mobeats_app`` el
predicado de tenant sigue siendo el unico que matchea, porque la clausula ``TO``
de esta limita su alcance a ``mobeats_drive_sync``.

CONTRATO DE ROLLBACK
--------------------
``downgrade()`` borra la policy y revoca el grant. No toca datos ni el rol.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "c2d3e4f5a6b7"
down_revision: str = "b1c2d3e4f5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_POLICY = "drive_sync_read_pending_folders"
_COLUMNS = "id, org_id, drive_id, drive_folder_id, drive_sync_state"


def upgrade() -> None:
    op.execute(f"GRANT SELECT ({_COLUMNS}) ON collections TO mobeats_drive_sync")
    op.execute(
        f"""
        CREATE POLICY {_POLICY} ON collections FOR SELECT
            TO mobeats_drive_sync
            USING (
                drive_sync_state = 'pendiente'
                AND drive_id IS NOT NULL
                AND drive_folder_id IS NOT NULL
            )
        """
    )


def downgrade() -> None:
    op.execute(f"DROP POLICY IF EXISTS {_POLICY} ON collections")
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mobeats_drive_sync') THEN
                EXECUTE 'REVOKE ALL ON collections FROM mobeats_drive_sync';
            END IF;
        END
        $$
        """
    )
