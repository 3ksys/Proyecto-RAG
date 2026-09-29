"""Unit: un cambio de la UNIDAD compartida no aborta la corrida del corpus.

Cambio ``drive-sync-cambios-de-la-unidad`` (2026-09-29). Desde las 13:50 de ese
día todas las corridas del corpus fallaban con::

    DriveError: Drive returned 400 for /files/: "Invalid field selection id"
    drive_sync: run FAILED ...; the cursor did not advance

El feed ``changes.list`` de Drive v3 trae dos tipos de cambio (``changeType``):
``file`` y ``drive``. El segundo es sobre la unidad misma —nombre, miembros,
configuración— y no trae ``fileId`` ni ``file``. El motor lo trataba como un
cambio de archivo con id vacío, pedía ``/files/`` (el endpoint de listado),
Drive rechazaba el ``fields`` y la corrida entera abortaba sin avanzar el
cursor: el mismo cambio volvía en cada tick y el despacho nunca corría.

Dos niveles de prueba, a propósito:

- Con el doble del puerto (``FakeDrive``): la DECISIÓN del motor —saltear lo que
  no es un cambio de archivo, terminar OK, avanzar el cursor—.
- Con el adapter HTTP REAL detrás de un ``MockTransport`` que contesta el 400
  real para ``/files/``: la reproducción del incidente de punta a punta, que el
  doble del puerto no puede dar porque no sabe qué hace Drive con un id vacío.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx
import pytest

from mobeats_kb.application.use_cases.sync_drive_corpus import SyncRunResult
from mobeats_kb.infrastructure.adapters.drive.http_drive_adapter import HttpDriveAdapter
from mobeats_kb.ports.drive_port import ChangePage, DriveChange, DriveError
from tests.support.drive_sync_doubles import (
    DOCX_MIME,
    DRIVE,
    LINKED_FOLDER,
    ORG,
    FakeDrive,
    FakeQueue,
    FakeSyncRepository,
    build_use_case,
    doc,
    folder,
    seed_cursor,
    seed_linked_folder,
)

#: El error que devuelve Drive para ``/files/`` con la selección de un archivo.
_BAD_REQUEST = DriveError(
    'Drive returned 400 for /files/: "Invalid field selection id" '
    "(reason invalidParameter, location fields)"
)


def _drive_with(change: DriveChange) -> FakeDrive:
    """Una página: el cambio no-de-archivo PRIMERO y después un archivo nuevo."""
    nuevo = doc("f1")
    drive = FakeDrive(
        files={"f1": nuevo, LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")},
        pages=[
            ChangePage(
                changes=(change, DriveChange(file_id="f1", removed=False, file=nuevo)),
                new_start_page_token="t1",
            )
        ],
        content={"f1": b"contenido"},
    )
    # Lo que Drive contesta de verdad si el motor pide el id vacío.
    drive.errors[""] = _BAD_REQUEST
    drive.errors["  "] = _BAD_REQUEST
    return drive


async def _run_or_fail(
    drive: FakeDrive, repository: FakeSyncRepository, queue: FakeQueue | None = None
) -> SyncRunResult:
    """Corre el sync; una corrida abortada es un FALLO DE ASERCIÓN, no un error.

    Así el rojo dice lo que pasó en producción —la corrida abortó— en vez de
    salir como una excepción que no distingue un bug del test de uno del motor.
    """
    try:
        return await build_use_case(drive=drive, repository=repository, queue=queue).run(ORG, DRIVE)
    except DriveError as exc:
        pytest.fail(f"la corrida abortó por un cambio que no es de archivo: {exc}")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [
        pytest.param(
            DriveChange(file_id="", removed=False, change_type="drive"),
            id="cambio-de-la-unidad",
        ),
        pytest.param(
            DriveChange(file_id="", removed=True, change_type="drive"),
            id="unidad-removida-del-feed",
        ),
        pytest.param(
            DriveChange(file_id="  ", removed=False, change_type="file"),
            id="archivo-sin-fileId",
        ),
        pytest.param(
            DriveChange(file_id="", removed=True, change_type="file"),
            id="removido-sin-fileId",
        ),
    ],
)
async def test_a_shared_drive_change_does_not_abort_the_run_and_the_cursor_advances(
    change: DriveChange,
) -> None:
    """La corrida termina OK, el cursor avanza y el archivo de la página se procesa.

    Cubre las dos vías por las que un id vacío llegaba a Drive: ``get_file``
    (cambio sin ``file``) y ``_on_removed_signal`` (``removed=True``).
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    drive = _drive_with(change)
    queue = FakeQueue()

    result = await _run_or_fail(drive, repository, queue)

    assert repository.cursors[(ORG, DRIVE)].page_token == "t1"
    assert result.drained == 1
    assert (ORG, DRIVE, "f1") in repository.file_states
    assert [file_id for name, file_id in drive.calls if not file_id.strip()] == []


@pytest.mark.asyncio
async def test_the_change_type_alone_decides_and_not_the_id_the_adapter_mapped() -> None:
    """Un ``changeType: "drive"`` se saltea aunque traiga un id no vacío.

    El contrato del puerto es ``change_type``; que hoy el adapter deje el id
    vacío en esos cambios es un detalle suyo. Si un adapter futuro mapeara el
    ``driveId`` al ``file_id``, el motor pediría la unidad como si fuera un
    archivo.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    drive = _drive_with(DriveChange(file_id=DRIVE, removed=False, change_type="drive"))
    drive.errors[DRIVE] = _BAD_REQUEST

    await _run_or_fail(drive, repository)

    assert ("get_file", DRIVE) not in drive.calls
    assert repository.cursors[(ORG, DRIVE)].page_token == "t1"


@pytest.mark.asyncio
async def test_a_skipped_shared_drive_change_is_logged_at_info_with_its_change_type(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Saltear no es invisible: una línea INFO con el ``changeType`` y el corpus."""
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    drive = _drive_with(DriveChange(file_id="", removed=False, change_type="drive"))

    with caplog.at_level(logging.INFO, logger="mobeats_kb.application.use_cases.sync_drive_corpus"):
        await _run_or_fail(drive, repository)

    skipped = [r for r in caplog.records if "drive_sync_change_skipped" in r.getMessage()]
    assert len(skipped) == 1
    assert skipped[0].levelno == logging.INFO
    assert "change_type=drive" in skipped[0].getMessage()
    assert f"drive_id={DRIVE}" in skipped[0].getMessage()


# --------------------------------------------------------------------------- #
# Reproducción de punta a punta con el adapter HTTP real.
# --------------------------------------------------------------------------- #


class _StaticCredentials:
    async def access_token(self) -> str:
        return "ya29.test-token"


def _drive_api(requests: list[httpx.Request]) -> httpx.MockTransport:
    """Drive v3 simulado: el feed trae un cambio de la unidad y un archivo nuevo."""
    nuevo = {
        "id": "f1",
        "name": "acuerdo.docx",
        "mimeType": DOCX_MIME,
        "parents": [LINKED_FOLDER],
    }
    carpeta = {
        "id": LINKED_FOLDER,
        "name": "Confidencial",
        "mimeType": "application/vnd.google-apps.folder",
        "parents": [],
    }
    feed = {
        "changes": [
            {"changeType": "drive", "driveId": DRIVE, "removed": False, "drive": {"id": DRIVE}},
            {"changeType": "file", "fileId": "f1", "removed": False, "file": nuevo},
        ],
        "newStartPageToken": "t1",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        path = request.url.path
        if path.endswith("/changes"):
            return httpx.Response(200, content=json.dumps(feed))
        if path.endswith("/files/"):
            # Lo que contestó Drive en producción: el endpoint de LISTADO no
            # acepta la selección de campos de un archivo.
            body: dict[str, Any] = {
                "error": {
                    "code": 400,
                    "message": "Invalid field selection id",
                    "errors": [{"reason": "invalidParameter", "location": "fields"}],
                }
            }
            return httpx.Response(400, content=json.dumps(body))
        if path.endswith("/files/f1"):
            if request.url.params.get("alt") == "media":
                return httpx.Response(
                    200, content=b"contenido", headers={"content-type": DOCX_MIME}
                )
            return httpx.Response(200, content=json.dumps(nuevo))
        if path.endswith(f"/files/{LINKED_FOLDER}"):
            return httpx.Response(200, content=json.dumps(carpeta))
        return httpx.Response(404, content=json.dumps({"error": {"code": 404}}))

    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_a_shared_drive_change_through_the_real_adapter_never_requests_the_listing() -> None:
    """El incidente del 2026-09-29, reproducido contra el adapter HTTP real."""
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    requests: list[httpx.Request] = []
    adapter = HttpDriveAdapter(credentials=_StaticCredentials(), transport=_drive_api(requests))

    try:
        await build_use_case(
            drive=adapter,  # type: ignore[arg-type]
            repository=repository,
        ).run(ORG, DRIVE)
    except DriveError as exc:
        pytest.fail(f"la corrida abortó como en producción: {exc}")
    finally:
        await adapter.aclose()

    assert [r.url.path for r in requests if r.url.path.endswith("/files/")] == []
    assert repository.cursors[(ORG, DRIVE)].page_token == "t1"
    assert (ORG, DRIVE, "f1") in repository.file_states
