"""Unit: la POLITICA de verificacion del link, sin HTTP y sin Postgres.

spec `api-endpoints` §put-carpetas-vincula-o-cambia-el-link-de-drive:

    "La verificación MUST poder degradarse a advertencia sin bloquear el
    guardado **por configuración**, sin revertir código. El default MUST ser
    bloquear."

RELACION CON LOS TESTS DE INTEGRACION, declarada para que no se lea como
duplicacion: el ciclo RED->GREEN de la degradacion lo corrio
``test_put_folder_link_degrades_to_a_warning_when_validation_is_not_enforced``
(integracion, contra Postgres real). Estos tests NO repiten esa verificacion:
cubren la propiedad que el camino HTTP no puede observar --que el TIPO de la
excepcion llega intacto al llamador-- porque el router la colapsa a un numero
antes de que el test la vea.
"""

from __future__ import annotations

import logging

import pytest

from mobeats_kb.application.use_cases.verify_drive_link import VerifyDriveLinkUseCase
from mobeats_kb.ports.drive_port import (
    ChangePage,
    DriveAccessDenied,
    DriveError,
    DriveFile,
    DrivePort,
    DriveTarget,
    DriveUnavailable,
    FilePage,
)

_TARGET = DriveTarget(drive_id="0ADrive", folder_id="folder", name="Carpeta")


class _StubDrive(DrivePort):
    """Solo ``resolve_link``. El resto levanta: si el use case empezara a usar
    otra operacion del port, el test tiene que enterarse, no adivinar."""

    def __init__(self, *, error: DriveError | None = None) -> None:
        self._error = error
        self.calls = 0

    async def resolve_link(self, link: str) -> DriveTarget:
        self.calls += 1
        if self._error is not None:
            raise self._error
        return _TARGET

    async def get_start_page_token(self, drive_id: str) -> str:
        raise NotImplementedError

    async def list_changes(self, drive_id: str, page_token: str) -> ChangePage:
        raise NotImplementedError

    async def list_folder_children(
        self, drive_id: str, folder_id: str, page_token: str | None = None
    ) -> FilePage:
        raise NotImplementedError

    async def get_file(self, file_id: str) -> DriveFile:
        raise NotImplementedError

    async def get_parents(self, file_id: str) -> list[str]:
        raise NotImplementedError

    async def download(self, file_id: str) -> tuple[bytes, str]:
        raise NotImplementedError

    async def export(self, file_id: str, export_mime: str) -> tuple[bytes, str]:
        raise NotImplementedError


@pytest.mark.asyncio
async def test_verify_drive_link_returns_the_resolved_identity() -> None:
    drive = _StubDrive()

    target = await VerifyDriveLinkUseCase(drive).execute("https://drive.google.com/drive/folders/x")

    assert target == _TARGET
    assert drive.calls == 1


@pytest.mark.asyncio
async def test_verify_drive_link_blocks_by_default_and_preserves_the_failure_type() -> None:
    """El default MUST ser bloquear, y el TIPO tiene que sobrevivir intacto.

    ``pytest.raises(DriveError)`` NO alcanzaria: pasaria igual si el use case
    reempaquetara todo en un ``DriveError`` generico, que es exactamente la
    perdida de informacion que la taxonomia de ``drive_port`` existe para
    impedir. Por eso se afirma la clase EXACTA -- un 403 y un 5xx tienen que
    seguir siendo distinguibles despues de pasar por aca.
    """
    denied = DriveAccessDenied("403")
    drive = _StubDrive(error=denied)

    with pytest.raises(DriveAccessDenied) as excinfo:
        await VerifyDriveLinkUseCase(drive).execute("https://drive.google.com/drive/folders/x")

    assert excinfo.value is denied, "la excepcion MUST llegar intacta, no reempaquetada"


@pytest.mark.asyncio
async def test_verify_drive_link_degraded_returns_none_and_warns(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Degradado: no bloquea, devuelve ``None`` y deja rastro en WARNING.

    ``None`` no significa "el link esta bien": significa "no pudimos probarlo y
    la politica dice guardar igual". El llamador MUST NOT encolar un sync con
    ese resultado -- no hay identidad de carpeta que el job pueda leer.
    """
    drive = _StubDrive(error=DriveUnavailable("503"))

    with caplog.at_level(logging.WARNING):
        target = await VerifyDriveLinkUseCase(drive, enforced=False).execute(
            "https://drive.google.com/drive/folders/x"
        )

    assert target is None
    assert drive.calls == 1, "degradar no es saltearse la llamada, es no bloquear con su resultado"
    assert any("drive_link_verification_degraded" in r.message for r in caplog.records), (
        "una palanca de rollback que no deja rastro es indistinguible de una rota"
    )
    assert any("DriveUnavailable" in r.getMessage() for r in caplog.records), (
        "el log MUST nombrar la causa concreta: es lo unico que ve quien opera"
    )
