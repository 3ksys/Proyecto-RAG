"""Unit: la PROYECCION del estado interno de archivo al `SyncStatus` publicado.

Clúster G, tareas 3.4 / 3.4b / 3.4c. Todo es una funcion pura de dos strings, y
eso es deliberado: el rotulo que el Admin lee es una decision, no un renderizado.
Probada sin dobles, sin FastAPI y sin base de datos, para que la tarea 4.5 pueda
MUTARLA contra el codigo que se embarca.

`drive_file_state.state` (interno, design) y `SyncStatus` (publicado, spec) son
CAPAS DISTINTAS, no dos nombres de lo mismo (tasks §0). La tabla de §0.1 es el
contrato y este archivo la fija fila por fila.
"""

from __future__ import annotations

import pytest

from mobeats_kb.api.schemas.sources import (
    SYNC_STATUSES,
    project_sync_status,
)
from mobeats_kb.application.services.drive_file_transitions import LIVE_STATES

# --------------------------------------------------------------------------- #
# El conjunto cerrado
# --------------------------------------------------------------------------- #


def test_sync_status_closed_set_has_exactly_the_seven_published_values() -> None:
    """Siete, no cinco: `not_synced` y `removed_in_drive` son C1 + el "como minimo".

    El conjunto se asierta ENTERO y ordenado, no por pertenencia: agregar un
    octavo valor sin decidirlo explicitamente tiene que romper acá antes de
    llegar a una UI que no lo contempla.
    """
    assert SYNC_STATUSES == (
        "not_synced",
        "pending",
        "synced",
        "suspended_by_move",
        "removed_in_drive",
        "access_lost",
        "ingestion_error",
    )


def test_every_live_internal_state_has_a_published_projection() -> None:
    """Un estado vivo nuevo en la maquina de E MUST romper acá, no degradar callado.

    `LIVE_STATES` es de `drive_file_transitions`, o sea la maquina misma: si
    alguien agrega un sexto estado vivo y no decide como se publica, este test
    falla en vez de dejar que la proyeccion lo mande a `not_synced`.
    """
    for state in LIVE_STATES:
        published = project_sync_status(file_state=state, ingestion_status="completed")
        assert published in SYNC_STATUSES
        assert published != "not_synced", (
            f"el estado vivo {state!r} se publica como 'not_synced', "
            "o sea que la proyeccion no lo contempla"
        )


# --------------------------------------------------------------------------- #
# La tabla de §0.1, fila por fila
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("file_state", "expected"),
    [
        ("pending", "pending"),
        ("ingested", "synced"),
        ("suspended", "suspended_by_move"),
        ("removed", "removed_in_drive"),
        ("access_lost", "access_lost"),
    ],
)
def test_sync_status_projects_each_internal_state_to_its_published_value(
    file_state: str, expected: str
) -> None:
    """tasks §0.1, tabla de estados de archivo."""
    assert project_sync_status(file_state=file_state, ingestion_status="completed") == expected


def test_sync_status_of_a_source_with_no_drive_row_is_not_synced() -> None:
    """spec `api-endpoints`: una fuente que no proviene de Drive reporta un valor
    del MISMO conjunto cerrado, nunca `null` ni texto libre."""
    assert project_sync_status(file_state=None, ingestion_status="completed") == "not_synced"


def test_sync_status_of_a_failed_source_with_no_drive_row_is_still_not_synced() -> None:
    """Una fuente manual fallida NO reporta `ingestion_error` en la columna de SYNC.

    Su fallo de ingesta ya lo nombra la columna `Estado`. Publicarlo tambien acá
    seria empacar dos hechos en una columna — exactamente el defecto que separar
    `Estado` de `Sincronización` existe para cerrar (tasks §0.4 C2).
    """
    assert project_sync_status(file_state=None, ingestion_status="failed") == "not_synced"


# --------------------------------------------------------------------------- #
# 3.4b — C1, LOAD-BEARING
# --------------------------------------------------------------------------- #


def test_sync_status_distinguishes_removed_in_drive_from_suspended_by_move() -> None:
    """C1: un 404 y un movimiento NUNCA publican el mismo valor.

    Bajo R2 la copia cruda se conserva en los DOS casos, asi que el estado es lo
    unico que los separa, y piden acciones distintas del Admin: "se borro en
    Drive y nosotros conservamos la copia" contra "alguien lo movio de carpeta".
    Plegarlos repetiria, en el mismo ciclo que lo arregla, el defecto de un
    rotulo que no nombra su dato.
    """
    removed = project_sync_status(file_state="removed", ingestion_status="completed")
    moved = project_sync_status(file_state="suspended", ingestion_status="completed")

    assert removed == "removed_in_drive"
    assert moved == "suspended_by_move"
    assert removed != moved


# --------------------------------------------------------------------------- #
# 3.4c — el orden de precedencia completo (§0.1 nota 4)
# --------------------------------------------------------------------------- #


def test_sync_status_projection_prefers_the_governance_state_over_a_stale_ingestion_failure() -> (
    None
):
    """Un archivo cuya ULTIMA ingesta fallo y que despues fue MOVIDO se publica
    `suspended_by_move`, no `ingestion_error`.

    Los tres estados de gobierno describen la situacion ACTUAL del documento;
    `failed` describe el ultimo intento de ingesta, que ya no es la informacion
    accionable.
    """
    assert (
        project_sync_status(file_state="suspended", ingestion_status="failed")
        == "suspended_by_move"
    )


@pytest.mark.parametrize("file_state", ["suspended", "removed", "access_lost"])
def test_sync_status_governance_states_win_over_ingestion_error(file_state: str) -> None:
    """Los TRES, no solo el que se le ocurrio al que escribio el test."""
    published = project_sync_status(file_state=file_state, ingestion_status="failed")
    assert published != "ingestion_error"


@pytest.mark.parametrize("file_state", ["pending", "ingested"])
def test_sync_status_ingestion_error_wins_over_synced_and_pending(file_state: str) -> None:
    """§0.1 nota 2: sin esta regla una fuente fallida se publicaria sincronizada."""
    assert project_sync_status(file_state=file_state, ingestion_status="failed") == (
        "ingestion_error"
    )


def test_sync_status_of_a_tombstoned_row_is_not_synced() -> None:
    """`tombstoned` no tiene proyeccion: el humano borro la fuente y la fila no
    se renderiza (§0.1). La funcion igual es TOTAL — devuelve el valor que no
    afirma ningun hecho de gobierno, nunca `None` ni una excepcion.
    """
    assert project_sync_status(file_state="tombstoned", ingestion_status="completed") == (
        "not_synced"
    )
