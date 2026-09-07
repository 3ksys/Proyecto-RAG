"""areas-niveles-proyectos-mvp1 — PR6-A-BE.7: ``collections.drive_link``.

Revision ID: f9a0b1c2d3e4
Revises: e8f9a0b1c2d3
Create Date: 2026-09-06

QUE AGREGA Y POR QUE FALTABA
------------------------------
``PUT /areas/{area_id}/folders/{sensitivity}/link`` (spec api-endpoints
§put-carpetas-vincula-o-cambia-el-link-de-drive) vincula o cambia el link de
Drive de una carpeta (una fila de ``collections`` con ``sensitivity`` no
nula). Ninguna migracion anterior agrego una columna para persistirlo: PR2a
(``b5c6d7e8f9a0``) agrego ``sensitivity`` pero ningun campo de vinculo, y
"carpeta sin vincular" (`areas-folders-levels`
§carpeta-sin-vincular-no-es-estado-de-error`) es el estado que hoy
``seed_access_matrix.py`` produce y no hay forma de mutar via API.

NULLABLE A PROPOSITO, mismo razonamiento que ``sensitivity`` en PR2a: una
carpeta sin vincular es un estado VALIDO desde su creacion (§1), no un default
que haya que sustituir. ``drive_link IS NULL`` es el mismo predicado que el
requisito ya usa para "no vinculada", asi que no hace falta una columna
booleana separada que pueda divergir de el.

CONTRATO DE ROLLBACK
---------------------
``downgrade()`` borra la columna. Destructivo y declarado: pierde todos los
links persistidos hasta ese momento; no hay nada anterior que preservar
porque la columna es capability nueva de este PR.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "f9a0b1c2d3e4"
down_revision: str = "e8f9a0b1c2d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE collections ADD COLUMN drive_link text NULL")


def downgrade() -> None:
    op.execute("ALTER TABLE collections DROP COLUMN IF EXISTS drive_link")
