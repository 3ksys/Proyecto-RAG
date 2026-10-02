"""Why an Area cannot be deleted — the closed set of reasons (areas-eliminar-y-ordenar, D1).

Spec: api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso.

``DELETE /areas/{area_id}`` is fail-closed: any real link blocks it, and the
409 says WHICH kind of link with a ``code`` from this closed set. The set is
the contract the frontend switches on, so it lives in one place.

The grants of ``level_area_access`` are NOT a reason (areas-accesos-no-bloquean-
borrado): they are configuration, not content, so the delete takes them along
instead of refusing. ``acceso_propio`` and ``acceso_cruzado`` no longer exist.

Pure on purpose: no ``infrastructure`` and no ``api`` imports. The router owns
the SQL that evaluates the axes and the handler owns the HTTP shape; this module
owns only the vocabulary, the priority and the constraint-name mapping.
"""

from __future__ import annotations

from enum import StrEnum


class AreaInUseCode(StrEnum):
    """The ``code`` extension member of the area-in-use 409."""

    USUARIO_ASIGNADO = "usuario_asignado"
    SUBAREA_CON_USUARIOS = "subarea_con_usuarios"
    CARPETA_DRIVE = "carpeta_drive"
    DOCUMENTOS = "documentos"
    SINCRONIZACION = "sincronizacion"
    CONVERSACIONES = "conversaciones"
    #: Fallback, not an axis: a foreign-key violation the evaluation did not
    #: foresee. It keeps the "never a 500" promise without naming a constraint.
    EN_USO = "en_uso"


#: The six axes in the spec's order. When more than one applies, the FIRST
#: one wins. The router's single evaluation query is built from this tuple, so
#: the order has exactly one source.
AREA_IN_USE_PRIORITY: tuple[AreaInUseCode, ...] = (
    AreaInUseCode.USUARIO_ASIGNADO,
    AreaInUseCode.SUBAREA_CON_USUARIOS,
    AreaInUseCode.CARPETA_DRIVE,
    AreaInUseCode.DOCUMENTOS,
    AreaInUseCode.SINCRONIZACION,
    AreaInUseCode.CONVERSACIONES,
)

#: The foreign key from a conversation's scope to an Area that can stop the
#: delete. consulta-multi-area-coleccion (design D7): ``a6b7c8d9e0f1`` dropped
#: ``conversations.area_id`` and ``conversations.collection_id`` with their two
#: FKs, and a selection names its areas through ``conversation_scope_entries``,
#: whose area FK is declared WITH this exact name. The integration test that
#: deletes an Area referenced by another owner's conversation is what proves it
#: matches the real database.
_CONVERSATION_FOREIGN_KEYS = frozenset({"conversation_scope_entries_area_id_org_id_fkey"})


class AreaInUseError(Exception):
    """The Area is linked to other data; the delete changed nothing."""

    def __init__(self, code: AreaInUseCode) -> None:
        super().__init__(code.value)
        self.code = code


def reason_for_violated_constraint(name: str | None) -> AreaInUseCode:
    """Map the foreign key that stopped the ``DELETE`` to a reason.

    Conversations are visible only to their owner under RLS, so the evaluation
    cannot see another user's conversation; the foreign key is what catches it,
    and it must still read as ``conversaciones``. Any other name, or no name,
    is ``en_uso``. Exact match by name: the name is an identifier this repo
    controls, the message text is Postgres prose.
    """
    if name in _CONVERSATION_FOREIGN_KEYS:
        return AreaInUseCode.CONVERSACIONES
    return AreaInUseCode.EN_USO
