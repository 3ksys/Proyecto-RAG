"""HttpDriveAdapter — DrivePort over the Drive v3 REST API with httpx (D11).

NO vendor SDK. ``googleapiclient`` is not in the image and ``config.yaml:7``
fixes "standard protocols, NO vendor SDKs"; the probe already verified against
dev that ``httpx`` + ``google-auth`` is enough. Zero new dependencies.

ANTI-SSRF GUARD (design §Threat matrix — the only new outbound boundary)
------------------------------------------------------------------------
``resolve_link`` receives a string typed by a user. The adapter MUST NOT use it
as a request destination: it EXTRACTS an identifier and then talks to the FIXED
host ``www.googleapis.com``. The two halves of the guard are:

1. ``_parse_folder_id`` refuses any host other than ``drive.google.com`` and any
   scheme other than http/https, so a look-alike URL never even yields an id.
2. Every request URL in this module is built from ``_DRIVE_API_BASE``; the
   user's string is never concatenated into a host or a scheme.

SHARED DRIVES
-------------
``supportsAllDrives=true`` goes on EVERY call and ``includeItemsFromAllDrives``
on the two collection endpoints. Omitting them does not error — the API answers
as if My Drive were the only corpus, i.e. an empty, successful-looking response.
Silent wrong answers are why the flags are centralised in ``_params`` instead of
written per call site.

ERROR TRANSLATION (the reason the types exist)
----------------------------------------------
404 -> ``DriveNotFound`` · 403 -> ``DriveAccessDenied`` (or
``DriveExportTooLarge`` when Drive says the export exceeded its ceiling) ·
401 -> ``DriveCredentialError`` · 429/5xx/timeouts -> ``DriveUnavailable``
(INDETERMINATE: enables no action on content). Anything raised while obtaining
the credential becomes ``DriveCredentialError`` and never a "not found".
"""

from __future__ import annotations

import re
from types import TracebackType
from typing import Any, Protocol
from urllib.parse import parse_qs, urlparse

import httpx

from mobeats_kb.ports.drive_port import (
    ChangePage,
    DriveAccessDenied,
    DriveChange,
    DriveCredentialError,
    DriveError,
    DriveExportTooLarge,
    DriveFile,
    DriveInvalidFileId,
    DriveLinkNotParseable,
    DriveNotFound,
    DrivePort,
    DriveTarget,
    DriveUnavailable,
    FilePage,
)

# Fixed destination. Never derived from user input — see the module docstring.
DRIVE_API_HOST = "www.googleapis.com"
_DRIVE_API_BASE = f"https://{DRIVE_API_HOST}/drive/v3"

# The only host whose links we accept as Drive links.
_DRIVE_UI_HOSTS = frozenset({"drive.google.com"})
_ALLOWED_SCHEMES = frozenset({"http", "https"})

# Drive ids are URL-safe base64-ish. 6 is deliberately permissive: the real
# verdict is the API call, not the regex.
_DRIVE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,}$")

_FILE_FIELDS = "id,name,mimeType,parents,modifiedTime,size,trashed,md5Checksum"
_TARGET_FIELDS = "id,driveId,name,mimeType"

_DEFAULT_TIMEOUT_SECONDS = 30.0


class DriveCredentialsProvider(Protocol):
    """Anything that can hand out a bearer token for the Drive API."""

    async def access_token(self) -> str: ...


def _parse_folder_id(link: str) -> str:
    """Extract a folder id from a Drive UI link, or refuse without any network.

    Accepted shapes (all produced by the Drive web UI):
      ``/drive/folders/<id>``, ``/drive/u/<n>/folders/<id>``, ``/open?id=<id>``,
      each with or without a query string and a trailing slash.

    Raises ``DriveLinkNotParseable`` for everything else, INCLUDING a foreign
    host with a Drive-shaped path — keying off the path shape alone would leave
    the anti-SSRF guard resting on the HTTP layer only.
    """
    candidate = (link or "").strip()
    if not candidate:
        raise DriveLinkNotParseable("the link is empty")

    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in _ALLOWED_SCHEMES:
        raise DriveLinkNotParseable(f"unsupported scheme: {parsed.scheme!r}")
    if parsed.hostname is None or parsed.hostname.lower() not in _DRIVE_UI_HOSTS:
        raise DriveLinkNotParseable(f"not a Drive host: {parsed.hostname!r}")

    segments = [segment for segment in parsed.path.split("/") if segment]
    if "folders" in segments:
        index = segments.index("folders")
        if index + 1 < len(segments):
            folder_id = segments[index + 1]
            if _DRIVE_ID_RE.match(folder_id):
                return folder_id

    for value in parse_qs(parsed.query).get("id", []):
        if _DRIVE_ID_RE.match(value):
            return value

    raise DriveLinkNotParseable("the link carries no Drive folder identifier")


def _file_path(file_id: str, suffix: str = "") -> str:
    """``/files/{id}{suffix}``, refusing an empty or blank id BEFORE any request.

    An empty id turns ``/files/{id}`` into ``/files/``, the LISTING endpoint.
    Drive answers 400 there ("Invalid field selection id") and that 400 aborted
    every run of a corpus on 2026-09-29. Refusing here, with a type of its own,
    means no caller can reach the listing endpoint by accident.
    """
    if not file_id or not file_id.strip():
        raise DriveInvalidFileId(f"refusing a Drive call for a blank file id: {file_id!r}")
    return f"/files/{file_id}{suffix}"


class HttpDriveAdapter(DrivePort):
    """Read-only Drive v3 client.

    Args:
        credentials: provider of the impersonated bearer token (WIF in prod).
        transport: injected httpx transport — the tests pass a ``MockTransport``
            that captures the outgoing request, so the shared-drive flags and
            the fixed host are asserted on the real request the adapter builds.
        timeout: per-request timeout in seconds.
    """

    def __init__(
        self,
        credentials: DriveCredentialsProvider,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = _DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._credentials = credentials
        self._client = httpx.AsyncClient(transport=transport, timeout=timeout)

    async def __aenter__(self) -> HttpDriveAdapter:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    # ---- request plumbing -------------------------------------------------- #

    @staticmethod
    def _params(**extra: Any) -> dict[str, str]:
        """Every call declares shared-drive support. One place, no exceptions."""
        params: dict[str, str] = {"supportsAllDrives": "true"}
        for key, value in extra.items():
            if value is not None:
                params[key] = str(value)
        return params

    async def _token(self) -> str:
        """Obtain the bearer token, mapping ANY failure to a credential error.

        Blanket translation on purpose: whatever the provider raises, it is a
        statement about OUR credential, never about the presence of content.
        """
        try:
            return await self._credentials.access_token()
        except DriveCredentialError:
            raise
        except Exception as exc:
            raise DriveCredentialError(f"could not obtain a Drive credential: {exc}") from exc

    async def _request(self, path: str, params: dict[str, str]) -> httpx.Response:
        token = await self._token()
        url = f"{_DRIVE_API_BASE}{path}"
        try:
            response = await self._client.get(
                url, params=params, headers={"Authorization": f"Bearer {token}"}
            )
        except httpx.TimeoutException as exc:
            raise DriveUnavailable(f"Drive timed out on {path}: {exc}") from exc
        except httpx.TransportError as exc:
            raise DriveUnavailable(f"Drive is unreachable on {path}: {exc}") from exc
        if response.status_code >= 400:
            raise self._translate(response, path)
        return response

    @staticmethod
    def _translate(response: httpx.Response, path: str) -> DriveError:
        """Map an HTTP status onto the typed domain error the callers branch on."""
        status = response.status_code
        body = response.text[:300]
        if status == 404:
            return DriveNotFound(f"Drive returned 404 for {path}: {body}")
        if status == 403:
            if "exportSizeLimitExceeded" in response.text:
                return DriveExportTooLarge(f"export exceeded Drive's ceiling for {path}")
            return DriveAccessDenied(f"Drive returned 403 for {path}: {body}")
        if status == 401:
            return DriveCredentialError(f"Drive rejected the credential for {path}: {body}")
        if status == 429 or status >= 500:
            return DriveUnavailable(f"Drive returned {status} for {path}: {body}")
        return DriveError(f"Drive returned {status} for {path}: {body}")

    # ---- mapping ----------------------------------------------------------- #

    @staticmethod
    def _to_file(payload: dict[str, Any]) -> DriveFile:
        raw_size = payload.get("size")
        return DriveFile(
            file_id=str(payload.get("id", "")),
            name=str(payload.get("name", "")),
            mime_type=str(payload.get("mimeType", "")),
            parents=tuple(payload.get("parents", []) or ()),
            modified_time=payload.get("modifiedTime"),
            size=int(raw_size) if raw_size is not None else None,
            trashed=bool(payload.get("trashed", False)),
            md5_checksum=payload.get("md5Checksum"),
        )

    # ---- DrivePort --------------------------------------------------------- #

    async def resolve_link(self, link: str) -> DriveTarget:
        """Prove EFFECTIVE read access on the folder the link names (D5).

        Parsing happens first and without the network, so an unparseable link is
        a verdict, not a round trip. ``driveId`` is requested explicitly: the API
        omits it otherwise, and the caller has to persist it (D13).
        """
        folder_id = _parse_folder_id(link)
        response = await self._request(_file_path(folder_id), self._params(fields=_TARGET_FIELDS))
        payload = response.json()
        return DriveTarget(
            drive_id=str(payload.get("driveId", "")),
            folder_id=str(payload.get("id", folder_id)),
            name=str(payload.get("name", "")),
        )

    async def get_start_page_token(self, drive_id: str) -> str:
        response = await self._request("/changes/startPageToken", self._params(driveId=drive_id))
        return str(response.json().get("startPageToken", ""))

    async def list_changes(self, drive_id: str, page_token: str) -> ChangePage:
        """One page of the change feed, with ``removed`` kept RAW.

        The adapter does not decide what ``removed`` means: resolving it needs a
        second ``files.get`` (D10), and that decision belongs to the sync engine.
        """
        response = await self._request(
            "/changes",
            self._params(
                driveId=drive_id,
                pageToken=page_token,
                includeRemoved="true",
                includeItemsFromAllDrives="true",
                pageSize=100,
                fields=(
                    "nextPageToken,newStartPageToken,"
                    f"changes(changeType,driveId,fileId,removed,file({_FILE_FIELDS}))"
                ),
            ),
        )
        payload = response.json()
        changes = tuple(
            DriveChange(
                file_id=str(entry.get("fileId", "")),
                removed=bool(entry.get("removed", False)),
                file=self._to_file(entry["file"]) if entry.get("file") else None,
                change_type=str(entry.get("changeType", "file")),
            )
            for entry in payload.get("changes", [])
        )
        return ChangePage(
            changes=changes,
            next_page_token=payload.get("nextPageToken"),
            new_start_page_token=payload.get("newStartPageToken"),
        )

    async def list_folder_children(
        self, drive_id: str, folder_id: str, page_token: str | None = None
    ) -> FilePage:
        """Direct children of ``folder_id``. One level — Drive has no recursive ``q``."""
        response = await self._request(
            "/files",
            self._params(
                corpora="drive",
                driveId=drive_id,
                includeItemsFromAllDrives="true",
                q=f"'{folder_id}' in parents and trashed = false",
                pageToken=page_token,
                pageSize=100,
                fields=f"nextPageToken,files({_FILE_FIELDS})",
            ),
        )
        payload = response.json()
        return FilePage(
            files=tuple(self._to_file(entry) for entry in payload.get("files", [])),
            next_page_token=payload.get("nextPageToken"),
        )

    async def get_file(self, file_id: str) -> DriveFile:
        response = await self._request(_file_path(file_id), self._params(fields=_FILE_FIELDS))
        return self._to_file(response.json())

    async def get_parents(self, file_id: str) -> list[str]:
        response = await self._request(_file_path(file_id), self._params(fields="id,parents"))
        return list(response.json().get("parents", []) or [])

    async def download(self, file_id: str) -> tuple[bytes, str]:
        response = await self._request(_file_path(file_id), self._params(alt="media"))
        content_type = response.headers.get("content-type", "application/octet-stream")
        return response.content, content_type

    async def export(self, file_id: str, export_mime: str) -> tuple[bytes, str]:
        response = await self._request(
            _file_path(file_id, "/export"), self._params(mimeType=export_mime)
        )
        return response.content, export_mime
