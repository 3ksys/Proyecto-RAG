"""Unit: the closed set of reasons an Area cannot be deleted (areas-eliminar-y-ordenar, B1).

Spec: api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso.

Pure module: no database. The integration file
``tests/integration/test_area_deletion.py`` is what proves that the two
constraint names below are the ones Postgres actually assigned; this file only
pins the mapping and the order.
"""

from __future__ import annotations

import pytest

from mobeats_kb.application.services.area_deletion import (
    AREA_IN_USE_PRIORITY,
    AreaInUseCode,
    AreaInUseError,
    reason_for_violated_constraint,
)


def test_area_in_use_priority_lists_the_six_axes_in_spec_order() -> None:
    """areas-accesos-no-bloquean-borrado: the two level-access axes are gone.

    A grant of ``level_area_access`` is configuration, not content: it is
    deleted with the Area instead of blocking it. So neither ``acceso_propio``
    nor ``acceso_cruzado`` may exist as a value of the 409 at all -- not as an
    axis and not as a dormant enum member the frontend would still have to map.
    """
    assert AREA_IN_USE_PRIORITY == (
        AreaInUseCode.USUARIO_ASIGNADO,
        AreaInUseCode.SUBAREA_CON_USUARIOS,
        AreaInUseCode.CARPETA_DRIVE,
        AreaInUseCode.DOCUMENTOS,
        AreaInUseCode.SINCRONIZACION,
        AreaInUseCode.CONVERSACIONES,
    )
    # The wire values are the contract the frontend switches on.
    assert [code.value for code in AREA_IN_USE_PRIORITY] == [
        "usuario_asignado",
        "subarea_con_usuarios",
        "carpeta_drive",
        "documentos",
        "sincronizacion",
        "conversaciones",
    ]
    # `en_uso` is the fallback, never an axis.
    assert AreaInUseCode.EN_USO not in AREA_IN_USE_PRIORITY
    # The closed set is exactly the six axes plus `en_uso`: seven values.
    assert {code.value for code in AreaInUseCode} == {
        *(code.value for code in AREA_IN_USE_PRIORITY),
        "en_uso",
    }
    assert len(AreaInUseCode) == 7
    assert not {"acceso_propio", "acceso_cruzado"} & {code.value for code in AreaInUseCode}


@pytest.mark.parametrize(
    "constraint_name",
    # consulta-multi-area-coleccion (design D7): since `a6b7c8d9e0f1` the ONLY
    # foreign key from a conversation to an Area is the scope entry's. The two
    # `conversations_*` names below were dropped with their columns.
    ["conversation_scope_entries_area_id_org_id_fkey"],
)
def test_conversation_foreign_keys_map_to_conversaciones(constraint_name: str) -> None:
    assert reason_for_violated_constraint(constraint_name) is AreaInUseCode.CONVERSACIONES


@pytest.mark.parametrize(
    "constraint_name",
    [
        None,
        "",
        "drive_file_state_collection_id_org_id_fkey",
        "sources_collection_id_org_id_fkey",
        # A near miss must not match: the mapping is by exact name.
        "conversations_project_id_org_id_fkey",
        "CONVERSATIONS_AREA_ID_ORG_ID_FKEY",
        # Dropped by `a6b7c8d9e0f1`: a name that no longer exists must not keep
        # a mapping that would hide a real, different violation behind it.
        "conversations_collection_id_org_id_fkey",
        "conversations_area_id_org_id_fkey",
        "CONVERSATION_SCOPE_ENTRIES_AREA_ID_ORG_ID_FKEY",
    ],
)
def test_any_other_or_missing_constraint_maps_to_en_uso(constraint_name: str | None) -> None:
    assert reason_for_violated_constraint(constraint_name) is AreaInUseCode.EN_USO


def test_area_in_use_error_carries_its_code() -> None:
    error = AreaInUseError(AreaInUseCode.DOCUMENTOS)
    assert error.code is AreaInUseCode.DOCUMENTOS
