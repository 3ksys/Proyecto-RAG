"""DrivePort - abstract interface for reading a Google Shared Drive.

Adapter: ``infrastructure/adapters/drive/http_drive_adapter.py`` (httpx against
the Drive v3 REST API, credentials by Workload Identity Federation). The
application layer NEVER imports ``google``/``httpx``/``boto3`` — import-linter
forbids it (``pyproject.toml`` forbidden_modules) and
``test_drive_use_cases_depend_only_on_the_drive_port`` pins it from pytest.

WHY THE EXCEPTIONS LIVE HERE
----------------------------
Same reason ``storage_port.StorageError`` does: callers in ``application/`` have
to distinguish the failure modes WITHOUT importing anything from
``infrastructure``. And for Drive the distinction is not cosmetic — it decides
whether content gets soft-deleted:

- ``DriveNotFound``  (HTTP 404) -> the file really is gone. Soft-delete is legal.
- ``DriveAccessDenied`` (HTTP 403) -> we lost READ ACCESS. Deleting anything here
  would destroy a corpus over a permission change (proposal R1). NEVER delete.
- ``DriveCredentialError`` -> we could not even build a credential. This is NOT
  "the file is missing": spec ``drive-connector`` requires that a credential
  failure never propagate as absent content.
- ``DriveLinkNotParseable`` -> the user's string carries no folder id; no network
  call is made at all.
- ``DriveUnavailable`` -> 5xx / timeout / quota. INDETERMINATE: enables no action
  on content, the decision is deferred to the next run (D10).

The distinction lives in the TYPE, never in a flag or in ``str(exc)``, so a
caller cannot confuse a 403 with a 404 by being careless.

None of these subclasses another leaf: ``except DriveNotFound`` is incapable of
swallowing a ``DriveAccessDenied``.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field


class DriveError(Exception):
    """Base class for every Drive-related domain error."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class DriveNotFound(DriveError):
    """HTTP 404 - the file or folder does not exist for this credential.

    Semantics: GONE. This is the ONLY signal that authorises a soft-delete of
    the ingested chunks (the raw copy in S3 is still kept - policy R2).
    """


class DriveAccessDenied(DriveError):
    """HTTP 403 - the service account lost read access.

    Semantics: ACCESS LOST, NOT deleted. Callers MUST NOT delete, soft-delete or
    suspend anything on this error (proposal R1 / D10).
    """


class DriveCredentialError(DriveError):
    """The credential could not be obtained or impersonation failed.

    Semantics: WE are broken, not the content. Spec ``drive-connector``:
    "un fallo de credencial MUST NOT propagarse como ausencia de contenido".
    """


class DriveLinkNotParseable(DriveError):
    """The provided string carries no Drive folder identifier.

    Raised BEFORE any network call, which is what the spec scenario
    "un link no parseable se rechaza sin llamar a Drive" requires.
    """


class DriveUnavailable(DriveError):
    """5xx, timeout or quota - the answer is unknown, not negative.

    Semantics: INDETERMINATE. Enables no action over the content; the decision
    is postponed to the next run (D10).
    """


class DriveExportTooLarge(DriveError):
    """``files.export`` refused the file because it exceeds the export ceiling."""


class DriveInvalidFileId(DriveError):
    """A per-file call was asked for an empty or blank id. NO request is made.

    ``/files/{id}`` with an empty id is ``/files/`` — the LISTING endpoint —
    and Drive answers 400 because the per-file ``fields`` selection is invalid
    there. That 400 aborted every run of a corpus (2026-09-29), so the adapter
    refuses the call before building the URL instead of letting Drive decide.
    """


@dataclass(frozen=True, slots=True)
class DriveTarget:
    """Resolved identity of a linked folder (D13).

    Persisted on ``collections`` so the corpus identity stops being re-derived
    from the link text on every use.
    """

    drive_id: str
    folder_id: str
    name: str


@dataclass(frozen=True, slots=True)
class DriveFile:
    """Metadata of one Drive item.

    ``parents`` is a list because the API returns one, even though a Shared
    Drive item has exactly one parent. ``trashed`` matters: a trashed file is
    still readable by ``files.get`` and MUST NOT be confused with a 404.
    """

    file_id: str
    name: str
    mime_type: str
    parents: tuple[str, ...] = ()
    modified_time: str | None = None
    size: int | None = None
    trashed: bool = False
    md5_checksum: str | None = None


@dataclass(frozen=True, slots=True)
class DriveChange:
    """One entry of the ``changes.list`` feed.

    ``removed=True`` is AMBIGUOUS by construction - it covers "deleted",
    "trashed" and "we lost access". Resolving it needs a ``files.get`` (D10);
    that is why this DTO carries the raw signal and no verdict.

    ``change_type`` is Drive's ``changeType``: ``"file"`` or ``"drive"``. A
    ``"drive"`` change is about the SHARED DRIVE itself (rename, members,
    settings) and carries neither ``fileId`` nor ``file``; the sync engine
    skips it. The default keeps every existing constructor meaning "file".
    """

    file_id: str
    removed: bool
    file: DriveFile | None = None
    change_type: str = "file"


@dataclass(frozen=True, slots=True)
class ChangePage:
    """One page of the change feed.

    ``new_start_page_token`` is only present on the LAST page; while
    ``next_page_token`` is set the cursor MUST NOT advance.
    """

    changes: tuple[DriveChange, ...] = ()
    next_page_token: str | None = None
    new_start_page_token: str | None = None


@dataclass(frozen=True, slots=True)
class FilePage:
    """One page of a folder listing."""

    files: tuple[DriveFile, ...] = field(default=())
    next_page_token: str | None = None


class DrivePort(abc.ABC):
    """Abstract read-only interface over a Google Shared Drive.

    Every implementation MUST request shared-drive support on every call
    (``supportsAllDrives``, plus ``includeItemsFromAllDrives`` where the API
    requires it) - without it the API silently answers as if My Drive were the
    only corpus.
    """

    @abc.abstractmethod
    async def resolve_link(self, link: str) -> DriveTarget:
        """Parse a user-provided link and prove EFFECTIVE read access to it.

        Raises ``DriveLinkNotParseable`` (no network call), ``DriveNotFound``
        (404) or ``DriveAccessDenied`` (403). A well-formed URL is NOT a verdict.
        """
        ...

    @abc.abstractmethod
    async def get_start_page_token(self, drive_id: str) -> str:
        """Return the cursor to start reading changes from, for a shared drive."""
        ...

    @abc.abstractmethod
    async def list_changes(self, drive_id: str, page_token: str) -> ChangePage:
        """Return one page of the change feed of a shared drive."""
        ...

    @abc.abstractmethod
    async def list_folder_children(
        self, drive_id: str, folder_id: str, page_token: str | None = None
    ) -> FilePage:
        """Return one page of the DIRECT children of a folder.

        Drive offers no recursive ``q``: ``'<id>' in parents`` is one level
        deep. Recursion is the caller's (breadth-first, bounded) job.
        """
        ...

    @abc.abstractmethod
    async def get_file(self, file_id: str) -> DriveFile:
        """Return the metadata of one file."""
        ...

    @abc.abstractmethod
    async def get_parents(self, file_id: str) -> list[str]:
        """Return the parent ids of one item (one hop of ancestor resolution)."""
        ...

    @abc.abstractmethod
    async def download(self, file_id: str) -> tuple[bytes, str]:
        """Download binary content. Returns ``(bytes, content_type)``."""
        ...

    @abc.abstractmethod
    async def export(self, file_id: str, export_mime: str) -> tuple[bytes, str]:
        """Export a Google-native file to ``export_mime``. Returns ``(bytes, mime)``."""
        ...
