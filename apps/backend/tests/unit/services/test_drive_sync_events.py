"""Guard de import-time del vocabulario cerrado de eventos de sync de Drive.

drive-sync-event-log, clúster 1 (unidades 1.1 y 1.3). Requirement del spec:
`vocabulario-cerrado-de-eventos-verificado-en-tres-capas`, pie 1 — "un código
sin severidad declarada o sin sus claves de payload declaradas MUST hacer que el
módulo **no importe** (`RuntimeError`), o sea que el proceso no arranca".

POR QUÉ ESTE TEST EJECUTA UNA COPIA DOCTOREADA DE LA FUENTE
-----------------------------------------------------------
`tasks.md` 1.1 prescribía `monkeypatch` sobre `EVENT_SEVERITY` + `importlib.reload`.
**Ese mecanismo no puede funcionar acá y se reporta en vez de acomodarse**: los
tres mapas viven en ESTE mismo módulo, y `importlib.reload` vuelve a ejecutar la
fuente, así que reconstruye los mapas reales y descarta el parche. El mold que la
tarea cita (`api/schemas/sources.py`) sí es parcheable porque su guard deriva de
`LIVE_STATES`, que se importa de OTRO módulo.

Lo que se hace en su lugar es estrictamente más fuerte: se lee la fuente, se la
doctorea con un reemplazo **verificado por `assert`** (un `.replace()` que no
matchea se ve igual que uno exitoso) y se la **ejecuta como módulo**. Eso prueba
la propiedad que el spec pide —que el fallo ocurre al IMPORTAR, no al llamar a
una función— y no sólo que una función pura levanta.

EL GUARD COMPARA CONTRA LA LISTA, NUNCA CONTRA UN ENTERO
---------------------------------------------------------
No hay ni un `len(EVENT_CODES) == 25` en este archivo ni en el módulo. Un guard
atado a un entero falla contra código CORRECTO en cuanto alguien agrega un código
legítimo, y la reacción natural frente a ese rojo es borrar el código en vez de
tocar el número — que es exactamente el defecto que D13 ya cometió un dígito más
atrás (su encabezado decía 24 y su tabla enumeraba 25). El conjunto de 25 se
assertea abajo **enumerándolo por familia**, que es una lista revisable y no un
número mágico.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from mobeats_kb.application.services import drive_sync_events

MODULE_PATH = Path(drive_sync_events.__file__)


def _source() -> str:
    return MODULE_PATH.read_text(encoding="utf-8")


def _replace_once(source: str, old: str, new: str) -> str:
    """Reemplazo con `assert` sobre el match.

    Un `.replace()` que no matcheó devuelve la fuente intacta, el módulo importa
    bien y el `pytest.raises` de abajo falla con un mensaje que apunta al guard en
    vez de apuntar al patrón. El assert convierte eso en un error que se lee.
    """
    assert source.count(old) == 1, f"el patrón no matcheó exactamente una vez: {old!r}"
    return source.replace(old, new, 1)


def _import_doctored(source: str) -> None:
    """Ejecutar la fuente doctoreada COMO MÓDULO, no llamar a una función."""
    namespace: dict[str, object] = {"__name__": "drive_sync_events_doctored"}
    exec(compile(source, str(MODULE_PATH), "exec"), namespace)


def test_event_vocabulary_import_guard_rejects_a_code_without_severity() -> None:
    doctored = _replace_once(_source(), '    "unattributed": "warning",\n', "")

    with pytest.raises(RuntimeError) as err:
        _import_doctored(doctored)

    assert "unattributed" in str(err.value)


def test_event_vocabulary_import_guard_rejects_a_code_without_payload_keys() -> None:
    doctored = _replace_once(
        _source(), '    "unattributed": frozenset({"file_name", "parents"}),\n', ""
    )

    with pytest.raises(RuntimeError) as err:
        _import_doctored(doctored)

    assert "unattributed" in str(err.value)


@pytest.mark.parametrize(
    ("anchor", "extra"),
    [
        ("EVENT_SEVERITY: dict[str, Severity] = {\n", '    "ghost_code": "info",\n'),
        (
            "EVENT_PAYLOAD_KEYS: dict[str, frozenset[str]] = {\n",
            '    "ghost_code": frozenset(),\n',
        ),
    ],
    ids=["severity", "payload_keys"],
)
def test_event_vocabulary_import_guard_rejects_a_key_the_code_list_does_not_have(
    anchor: str, extra: str
) -> None:
    """La otra mitad del guard: un mapa con una clave SOBRANTE.

    Sin esta aserción el guard sólo cubre "falta declarar"; una clave que sobra
    —un código renombrado en `EVENT_CODES` y no en los mapas— dejaría copy y
    severidad colgando de un identificador que nadie emite, sin ningún síntoma.
    """
    doctored = _replace_once(_source(), anchor, anchor + extra)

    with pytest.raises(RuntimeError) as err:
        _import_doctored(doctored)

    assert "ghost_code" in str(err.value)


def test_event_vocabulary_import_guard_rejects_a_duplicated_code() -> None:
    """Un duplicado en la tupla se come a sí mismo al pasar por `set()`.

    Sin este control, `EVENT_CODES` podría listar 26 entradas con una repetida y
    los dos chequeos de arriba seguirían verdes, porque comparan CONJUNTOS.
    """
    doctored = _replace_once(
        _source(), '    "chunks_purged",\n', '    "chunks_purged",\n    "chunks_purged",\n'
    )

    with pytest.raises(RuntimeError) as err:
        _import_doctored(doctored)

    assert "chunks_purged" in str(err.value)


def test_the_doctoring_helper_is_not_vacuous() -> None:
    """Anti-vacuidad del instrumento, no del sujeto.

    Los cuatro tests de arriba pasarían igual si `_import_doctored` levantara
    `RuntimeError` por cualquier motivo (por ejemplo, si la fuente no compilara).
    Acá se fija que la fuente SIN doctorear importa limpio: si el módulo real
    estuviera roto, este test es el que lo dice.
    """
    _import_doctored(_source())


def test_event_vocabulary_is_the_twenty_six_codes_of_the_spec_by_family() -> None:
    """El conjunto cerrado v1, enumerado — no contado.

    Esta es la aserción que fija "exactamente 26" sin escribir un 26 en ningún
    lado: la lista de abajo es la misma tabla del requirement
    `vocabulario-cerrado-de-eventos-verificado-en-tres-capas`, familia por
    familia. Agregar un código legítimo obliga a editar ESTA lista, que es un
    cambio revisable en el diff; un `== 26` sólo habría obligado a mover un
    dígito.

    `change_isolated` (drive-sync-aislar-cambio-y-alertar) closes the "Fallo
    terminal" family, right after `too_large`.
    """
    assert drive_sync_events.EVENT_CODES == (
        # Descubrimiento
        "discovered_initial",
        "discovered_feed",
        "unattributed",
        "tombstoned_skipped",
        # Carpeta
        "folder_listing",
        "folder_active",
        "folder_listing_failed",
        "folder_deferred_lock",
        # Despacho
        "dispatched",
        "skipped_same_hash",
        "repoint_failed",
        "name_collision",
        "budget_starved",
        # Gobierno
        "suspended",
        "lifted",
        "removed_in_drive",
        "access_lost",
        "undetermined",
        "cursor_held",
        "cut_deferred_in_flight",
        # Fallo terminal
        "fetch_failed",
        "export_unsupported",
        "too_large",
        "change_isolated",
        # Chunks
        "chunks_archived",
        "chunks_purged",
    )


def test_event_severities_are_the_ones_the_spec_table_declares() -> None:
    """Las cinco severidades que el spec resalta en negrita, y el resto por defecto.

    `unattributed` es **warning** y `access_lost` es **error** en la tabla del
    requirement; las dos son las que un `info` uniforme volvería invisibles.
    """
    severity = drive_sync_events.EVENT_SEVERITY
    assert severity["unattributed"] == "warning"
    assert severity["access_lost"] == "error"
    assert severity["folder_listing_failed"] == "error"
    assert severity["fetch_failed"] == "error"
    assert severity["export_unsupported"] == "error"
    assert severity["too_large"] == "error"
    assert severity["change_isolated"] == "error"
    assert severity["discovered_initial"] == "info"

    assert set(severity.values()) <= {"info", "warning", "error"}


def test_exactly_the_file_event_codes_declare_file_name() -> None:
    """spec `drive-sync-event-log` §todo-evento-de-archivo-guarda-el-nombre-...

    The 20 codes emitted with a `file_id`, enumerated by family as the spec
    table lists them — not counted — and the six without a file that MUST NOT
    carry the key. Both sides are asserted against the declaration, so a code
    that gains or loses `file_name` in `EVENT_PAYLOAD_KEYS` without the other
    map following fails here.
    """
    file_codes = {
        # Descubrimiento
        "discovered_initial",
        "discovered_feed",
        "unattributed",
        "tombstoned_skipped",
        # Despacho
        "dispatched",
        "skipped_same_hash",
        "repoint_failed",
        "name_collision",
        # Gobierno
        "suspended",
        "lifted",
        "removed_in_drive",
        "access_lost",
        "undetermined",
        "cut_deferred_in_flight",
        # Fallo terminal
        "fetch_failed",
        "export_unsupported",
        "too_large",
        "change_isolated",
        # Chunks
        "chunks_archived",
        "chunks_purged",
    }
    assert drive_sync_events.FILE_EVENT_CODES == file_codes

    declaring = {
        code for code, keys in drive_sync_events.EVENT_PAYLOAD_KEYS.items() if "file_name" in keys
    }
    assert declaring == file_codes
    assert set(drive_sync_events.EVENT_CODES) - declaring == {
        "folder_listing",
        "folder_active",
        "folder_listing_failed",
        "folder_deferred_lock",
        "budget_starved",
        "cursor_held",
    }


def test_the_isolation_diagnostics_cover_exactly_their_two_stages() -> None:
    """spec `drive-sync-event-log` §el-evento-change-isolated-publica-un-diagnostico-cerrado.

    One closed diagnostic per stage and nothing else: the published `message`
    of `change_isolated` comes from this map, never from `str(error)`, because
    a Drive error carries up to 300 bytes of Google's body verbatim. The copy
    is asserted verbatim so a placeholder that could interpolate the error
    cannot slip in. The payload declaration is pinned next to it: `stage` and
    `error_class` are what tell the operator which call failed and how.
    """
    assert drive_sync_events.ISOLATION_DIAGNOSTICS == {
        "fetch": "Drive no entrego el archivo; el cambio se omite hasta que vuelva a cambiar.",
        "attribution": (
            "No se pudo resolver la carpeta del archivo; "
            "el cambio se omite hasta que vuelva a cambiar."
        ),
    }
    assert drive_sync_events.EVENT_PAYLOAD_KEYS["change_isolated"] == frozenset(
        {"file_name", "stage", "error_class"}
    )


@pytest.mark.parametrize(
    ("payload", "state_relative_path", "expected"),
    [
        ({"file_name": "viejo.docx"}, "Carpeta/nuevo.docx", "viejo.docx"),
        ({}, "Carpeta/Sub/plan.pdf", "plan.pdf"),
        ({}, "", None),
        ({}, None, None),
        ({"file_name": ""}, "Carpeta/plan.pdf", "plan.pdf"),
        ({"file_name": 42}, "Carpeta/plan.pdf", "plan.pdf"),
        ({}, "Carpeta/", None),
    ],
    ids=[
        "payload-wins-over-state",
        "state-last-segment",
        "empty-path-is-null",
        "no-state-is-null",
        "empty-payload-name-falls-to-state",
        "non-string-payload-name-falls-to-state",
        "trailing-slash-has-no-name",
    ],
)
def test_event_file_name_precedence_is_payload_then_state_then_null(
    payload: dict[str, object], state_relative_path: str | None, expected: str | None
) -> None:
    """spec `api-endpoints` §la-bitacora-publica-el-nombre-de-cada-archivo.

    The name AT THE MOMENT of the event wins; the state's CURRENT name only
    reaches events written before the name was recorded; and nothing is never
    replaced by the `file_id` — the client shows the ID on its own.
    """
    assert drive_sync_events.resolve_event_file_name(payload, state_relative_path) == expected
