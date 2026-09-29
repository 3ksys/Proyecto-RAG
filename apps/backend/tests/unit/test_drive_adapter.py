"""Unit tests for ``HttpDriveAdapter`` (spec ``drive-connector``).

No network: every test drives a real ``httpx.AsyncClient`` through an
``httpx.MockTransport`` that CAPTURES the outgoing request. Capturing rather
than stubbing is the point — the requirements under test are about what the
adapter *sends* (shared-drive flags, fixed hosts) and about which typed error it
raises for each status code.

Strict TDD: written BEFORE ``infrastructure/adapters/drive/`` existed.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from mobeats_kb.infrastructure.adapters.drive.http_drive_adapter import (
    DRIVE_API_HOST,
    HttpDriveAdapter,
)
from mobeats_kb.ports.drive_port import (
    DriveAccessDenied,
    DriveError,
    DriveInvalidFileId,
    DriveLinkNotParseable,
    DriveNotFound,
    DriveUnavailable,
)


class _StaticCredentials:
    """Credential provider that always yields the same access token."""

    def __init__(self, token: str = "ya29.test-token") -> None:
        self._token = token

    async def access_token(self) -> str:
        return self._token


class _Recorder:
    """Captures every request and replays a scripted response per path."""

    def __init__(self, routes: dict[str, httpx.Response]) -> None:
        self.routes = routes
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        for fragment, response in self.routes.items():
            if fragment in request.url.path:
                return response
        return httpx.Response(200, json={})

    @property
    def params(self) -> list[dict[str, str]]:
        return [dict(r.url.params) for r in self.requests]


def _json(payload: dict[str, Any], status: int = 200) -> httpx.Response:
    return httpx.Response(status, content=json.dumps(payload), headers={"x-test": "1"})


def _adapter(recorder: _Recorder) -> HttpDriveAdapter:
    return HttpDriveAdapter(
        credentials=_StaticCredentials(),
        transport=httpx.MockTransport(recorder),
    )


async def test_drive_adapter_always_requests_shared_drive_support() -> None:
    """Listing, metadata and changes all declare shared-drive support.

    Without ``supportsAllDrives`` the Drive API answers as if only My Drive
    existed — an empty, perfectly successful-looking response. That failure is
    silent, which is why the flag is asserted on EVERY call rather than spot
    checked on one.
    """
    recorder = _Recorder(
        {
            "/files/file-1": _json({"id": "file-1", "name": "doc", "mimeType": "text/plain"}),
            "/files": _json({"files": [{"id": "f", "name": "n", "mimeType": "text/plain"}]}),
            "/changes/startPageToken": _json({"startPageToken": "tok-1"}),
            "/changes": _json({"changes": [], "newStartPageToken": "tok-2"}),
        }
    )
    adapter = _adapter(recorder)

    await adapter.list_folder_children("0AFdrive", "folder-1")  # listado
    await adapter.get_file("file-1")  # metadatos
    await adapter.get_start_page_token("0AFdrive")  # arranque de cambios
    await adapter.list_changes("0AFdrive", "tok-1")  # cambios

    assert len(recorder.requests) == 4
    for request, params in zip(recorder.requests, recorder.params, strict=True):
        assert params.get("supportsAllDrives") == "true", request.url
        assert request.url.host == DRIVE_API_HOST
        assert request.headers["Authorization"] == "Bearer ya29.test-token"

    # `includeItemsFromAllDrives` only exists on the two collection endpoints;
    # asserting it on all four would be asserting a parameter the API ignores.
    listing, _metadata, _start, changes = recorder.params
    assert listing["includeItemsFromAllDrives"] == "true"
    assert listing["corpora"] == "drive"
    assert listing["driveId"] == "0AFdrive"
    assert changes["includeItemsFromAllDrives"] == "true"
    assert changes["driveId"] == "0AFdrive"
    assert changes["includeRemoved"] == "true"


async def test_drive_adapter_never_requests_a_host_outside_the_fixed_allowlist() -> None:
    """Anti-SSRF: the user's URL is an input to the PARSER, never a destination.

    ``resolve_link`` receives an attacker-controllable string. If the adapter
    ever fetched it, the link endpoint would be a server-side request forgery
    primitive against anything the pod can reach (design §Threat matrix).
    """
    recorder = _Recorder({"/files": _json({"id": "folder-1", "name": "F", "driveId": "0AFdrive"})})
    adapter = _adapter(recorder)

    await adapter.resolve_link(
        "https://drive.google.com/drive/folders/folder-1?redirect=http://169.254.169.254/latest"
    )

    assert len(recorder.requests) == 1
    assert recorder.requests[0].url.host == DRIVE_API_HOST
    assert "169.254.169.254" not in str(recorder.requests[0].url)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (404, DriveNotFound),
        (403, DriveAccessDenied),
        (503, DriveUnavailable),
        (429, DriveUnavailable),
    ],
)
async def test_drive_adapter_translates_http_status_into_a_typed_domain_error(
    status: int, expected: type[Exception]
) -> None:
    """404 / 403 / transient are three different types, never a flag.

    The whole suspension machine hangs off this distinction: a 403 translated as
    a 404 would soft-delete a corpus over a permission change (R1).
    """
    recorder = _Recorder({"/files": _json({"error": {"message": "nope"}}, status=status)})
    adapter = _adapter(recorder)

    with pytest.raises(expected):
        await adapter.get_file("file-1")


async def test_drive_adapter_reads_file_metadata_into_the_port_dto() -> None:
    """The adapter maps the API payload onto ``DriveFile``, parents included.

    ``parents`` is what ancestor resolution walks; dropping it would make every
    nested file unattributable while every other assertion stayed green.
    """
    recorder = _Recorder(
        {
            "/files/file-1": _json(
                {
                    "id": "file-1",
                    "name": "Acta.docx",
                    "mimeType": (
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    ),
                    "parents": ["folder-1"],
                    "modifiedTime": "2026-09-16T10:00:00.000Z",
                    "size": "2048",
                    "trashed": False,
                    "md5Checksum": "abc",
                }
            )
        }
    )
    adapter = _adapter(recorder)

    drive_file = await adapter.get_file("file-1")

    assert drive_file.file_id == "file-1"
    assert drive_file.name == "Acta.docx"
    assert drive_file.parents == ("folder-1",)
    assert drive_file.size == 2048
    assert drive_file.trashed is False
    assert drive_file.md5_checksum == "abc"
    assert await adapter.get_parents("file-1") == ["folder-1"]


async def test_drive_adapter_reads_a_change_page_with_its_cursor() -> None:
    """A change page carries both the entries and the next cursor.

    ``removed`` is kept RAW: the adapter does not decide what it means, because
    deciding needs a second call (D10). A page that still has
    ``nextPageToken`` MUST NOT hand out a new start token.
    """
    recorder = _Recorder(
        {
            "/changes": _json(
                {
                    "changes": [
                        {"fileId": "f1", "removed": True},
                        {
                            "fileId": "f2",
                            "removed": False,
                            "file": {"id": "f2", "name": "n2", "mimeType": "text/plain"},
                        },
                    ],
                    "nextPageToken": "tok-next",
                }
            )
        }
    )
    adapter = _adapter(recorder)

    page = await adapter.list_changes("0AFdrive", "tok-1")

    assert len(page.changes) == 2
    assert page.changes[0].file_id == "f1"
    assert page.changes[0].removed is True
    assert page.changes[0].file is None
    assert page.changes[1].removed is False
    assert page.changes[1].file is not None
    assert page.changes[1].file.name == "n2"
    assert page.next_page_token == "tok-next"
    assert page.new_start_page_token is None


async def test_drive_accessibility_check_returns_drive_id_and_folder_id() -> None:
    """A readable link resolves to the identity the caller has to persist (D13).

    ``driveId`` is requested explicitly in ``fields``: the API omits it unless
    asked, and a link that resolved without it would leave the corpus
    unidentifiable.
    """
    recorder = _Recorder(
        {"/files": _json({"id": "folder-1", "name": "Tekiio", "driveId": "0AFdrive"})}
    )
    adapter = _adapter(recorder)

    target = await adapter.resolve_link("https://drive.google.com/drive/folders/folder-1?usp=share")

    assert target.folder_id == "folder-1"
    assert target.drive_id == "0AFdrive"
    assert target.name == "Tekiio"
    assert recorder.params[0]["fields"] == "id,driveId,name,mimeType"
    assert recorder.params[0]["supportsAllDrives"] == "true"


async def test_drive_accessibility_check_rejects_a_well_formed_but_unreadable_link() -> None:
    """A syntactically perfect URL is NOT a verdict: 403 means inaccessible.

    Spec ``verificacion-de-accesibilidad-es-lectura-efectiva``: "accesible" is
    EFFECTIVE read access, so the existence of the folder proves nothing.
    """
    recorder = _Recorder({"/files": _json({"error": {"message": "forbidden"}}, status=403)})
    adapter = _adapter(recorder)

    with pytest.raises(DriveAccessDenied):
        await adapter.resolve_link("https://drive.google.com/drive/folders/folder-1")

    assert len(recorder.requests) == 1


async def test_drive_accessibility_check_rejects_a_missing_folder_as_not_found() -> None:
    """404 is its own cause, distinct from 403 — the third of the three verdicts."""
    recorder = _Recorder({"/files": _json({"error": {"message": "notFound"}}, status=404)})
    adapter = _adapter(recorder)

    with pytest.raises(DriveNotFound):
        await adapter.resolve_link("https://drive.google.com/drive/u/0/folders/folder-1")


@pytest.mark.parametrize(
    "link",
    [
        "",
        "   ",
        "not a link at all",
        "https://example.com/drive/folders/folder-1",
        "https://drive.google.com/drive/my-drive",
        "ftp://drive.google.com/drive/folders/folder-1",
    ],
)
async def test_drive_accessibility_check_rejects_an_unparseable_link_without_network(
    link: str,
) -> None:
    """No folder id in the string => verdict WITHOUT touching the network.

    The negative cases include a look-alike host on purpose: accepting
    ``example.com/drive/folders/x`` would mean the parser keys off the path
    shape, and the anti-SSRF guard would then rest on the HTTP layer alone.
    """
    recorder = _Recorder({})
    adapter = _adapter(recorder)

    with pytest.raises(DriveLinkNotParseable):
        await adapter.resolve_link(link)

    assert recorder.requests == []


@pytest.mark.parametrize(
    ("link", "folder_id"),
    [
        ("https://drive.google.com/drive/folders/1AbC-dEfG_hIjK", "1AbC-dEfG_hIjK"),
        ("https://drive.google.com/drive/u/0/folders/1AbC-dEfG_hIjK", "1AbC-dEfG_hIjK"),
        ("https://drive.google.com/drive/folders/1AbC-dEfG_hIjK?usp=drive_link", "1AbC-dEfG_hIjK"),
        ("https://drive.google.com/open?id=1AbC-dEfG_hIjK", "1AbC-dEfG_hIjK"),
        ("  https://drive.google.com/drive/folders/1AbC-dEfG_hIjK/  ", "1AbC-dEfG_hIjK"),
    ],
)
async def test_drive_link_parser_accepts_the_shapes_the_drive_ui_hands_out(
    link: str, folder_id: str
) -> None:
    """Every shape the Drive UI produces resolves to the SAME folder id.

    Triangulation over the parser: one accepted shape could be satisfied by
    "take the last path segment", which breaks on ``?usp=`` and on ``open?id=``.
    """
    recorder = _Recorder({"/files": _json({"id": folder_id, "name": "F", "driveId": "0AFdrive"})})
    adapter = _adapter(recorder)

    target = await adapter.resolve_link(link)

    assert target.folder_id == folder_id
    assert recorder.requests[0].url.path.endswith(f"/files/{folder_id}")


# --------------------------------------------------------------------------- #
# drive-sync-cambios-de-la-unidad — un cambio de la unidad compartida no es un
# cambio de archivo, y ninguna llamada por archivo sale con un id vacío.
# --------------------------------------------------------------------------- #

#: La respuesta de Drive para ``/files/`` (el endpoint de LISTADO) cuando se le
#: pide la selección de campos de un archivo. Es la del log de producción del
#: 2026-09-29.
_INVALID_FIELD_SELECTION = _json(
    {
        "error": {
            "code": 400,
            "message": "Invalid field selection id",
            "errors": [{"reason": "invalidParameter", "location": "fields"}],
        }
    },
    status=400,
)


async def test_drive_adapter_marks_a_shared_drive_change_and_requests_its_change_type() -> None:
    """``changeType: "drive"`` llega al DTO marcado, sin ``fileId`` y sin archivo.

    Un cambio de la unidad compartida (nombre, miembros, configuración) no trae
    ``fileId`` ni ``file``. Sin pedir ``changeType`` el adapter no lo puede
    distinguir de un cambio de archivo con id vacío, que es lo que abortaba
    todas las corridas del corpus.
    """
    recorder = _Recorder(
        {
            "/changes": _json(
                {
                    "changes": [
                        {
                            "changeType": "drive",
                            "driveId": "0AFdrive",
                            "removed": False,
                            "drive": {"id": "0AFdrive", "name": "Unidad"},
                        },
                        {
                            "changeType": "file",
                            "fileId": "f2",
                            "removed": False,
                            "file": {"id": "f2", "name": "n2", "mimeType": "text/plain"},
                        },
                        {"changeType": "file", "fileId": "f3", "removed": True},
                    ],
                    "newStartPageToken": "tok-2",
                }
            )
        }
    )
    adapter = _adapter(recorder)

    page = await adapter.list_changes("0AFdrive", "tok-1")

    assert "changeType" in recorder.params[0]["fields"]
    assert [change.change_type for change in page.changes] == ["drive", "file", "file"]
    assert page.changes[0].file_id == ""
    assert page.changes[0].file is None
    assert page.changes[1].file_id == "f2"
    assert page.changes[2].file_id == "f3"
    assert page.changes[2].removed is True
    assert page.new_start_page_token == "tok-2"


@pytest.mark.parametrize("file_id", ["", "  "])
@pytest.mark.parametrize("call", ["get_file", "get_parents", "download", "export"])
async def test_drive_adapter_refuses_a_blank_file_id_without_any_request(
    call: str, file_id: str
) -> None:
    """Un id vacío o en blanco NUNCA se convierte en un pedido a ``/files/``.

    El doble HTTP contesta el 400 real de Drive para ``/files/``: sin la guarda
    la llamada llega a la red y sale el ``DriveError`` genérico del log de
    producción, no el error propio, y la aserción de tipo lo delata.
    """
    recorder = _Recorder({"/files": _INVALID_FIELD_SELECTION})
    adapter = _adapter(recorder)
    method = getattr(adapter, call)
    args: tuple[str, ...] = (file_id, "text/plain") if call == "export" else (file_id,)

    with pytest.raises(DriveError) as raised:
        await method(*args)

    assert isinstance(raised.value, DriveInvalidFileId), str(raised.value)
    assert recorder.requests == []
