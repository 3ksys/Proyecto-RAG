"""Router for GET /sources/{source_id}/download (inventario-documentos-por-cliente, D16-D21).

THIS IS A NEW WAY OUT FOR DATA. It hands the ORIGINAL file of a source to the caller, and the
sources it can reach include restricted and confidential ones whenever the caller's grants
allow it. Every guarantee below is a property 4R is asked to try to refute:

1. No path gives a 200 without ``deleted_at IS NULL`` AND ``collection_id`` in the caller's
   CURRENT resolved set, both evaluated under the GUC of the token's org
   (``RbacService.can_read_source_content``). The conversation's selected scope plays no part.
2. EVERY denial is the same 404 (unknown id, id that does not parse, another org, soft-deleted,
   collection not granted, no raw object): one exception, one body, one set of headers. Storage
   is never asked before the row has been authorized.
3. The storage key comes from the authorized ROW (``resolve_raw_storage_key``, shared with
   ``delete_source``), never from the request.
4. The headers cannot inject (the name is sanitized and RFC 5987-encoded) nor render inline
   (``attachment`` + ``nosniff``; ``Content-Type`` only from a closed set).
5. One ``source_downloaded`` audit line when the stream ends, with no name and no path.

STREAMING, AND WHY THE DATABASE CONNECTION IS GONE BEFORE IT STARTS
-------------------------------------------------------------------
The body goes through the API in 64 KiB blocks (``StoragePort.open_object``): no presigned
URL (a bearer capability that outlives the check) and no redirect. The transaction that
authorizes is opened and closed inside ``_read_source_row``, so the pooled connection is back
in the pool BEFORE the first byte is requested from storage; a slow client cannot pin it.

THE RATE LIMIT COMES FIRST
--------------------------
Counted before anything else that costs, and counting every authenticated request, 404s
included: enumerating ids is exactly the traffic it bounds. Over the limit -> 429 with
``Retry-After``, and neither the database nor storage is touched. If Valkey is down the
request goes through (WARNING + ``source.download.ratelimit_degraded``): the limiter is depth
of defence, not the boundary.
"""

from __future__ import annotations

import logging
import re
import unicodedata
import uuid
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import quote

import anyio
from fastapi import APIRouter, Depends, HTTPException
from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from mobeats_kb.api.dependencies import get_rate_limiter, get_storage_port
from mobeats_kb.api.dependencies.rbac import (
    AuthorizedContentReader,
    get_rbac_service,
    require_content_reader,
)
from mobeats_kb.api.schemas.formats import _FORMAT_META
from mobeats_kb.api.schemas.problem import ProblemDetail
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.application.services.upload_policy import resolve_raw_storage_key
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.source_content_reader import (
    SQLASourceContentReader,
)
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.rate_limit_port import (
    RateLimiterUnavailableError,
    RateLimitPort,
    RateWindow,
)
from mobeats_kb.ports.source_content_reader_port import SourceContentRef
from mobeats_kb.ports.storage_port import (
    StorageKeyNotFoundError,
    StoragePort,
    StorageUnavailableError,
    StoredObject,
)

logger = logging.getLogger("mobeats_kb.source_download")

# The audit line goes to the SAME logger as ``admin_role_changed`` so one filter routes all
# audit lines (precedent: application/services/admin_role_audit.py).
_audit_logger = logging.getLogger("mobeats_kb.audit")

_TRACER_NAME = "mobeats_kb.source_download"

#: Counter scope in Valkey; part of the key.
_RATE_SCOPE = "source_download"

_DEFAULT_CONTENT_TYPE = "application/octet-stream"
_FALLBACK_FILENAME = "download"
_MAX_FILENAME_CHARS = 255

# The two texts below are EXACTLY the generic ones of ``api/error_handlers.py``
# (``_GENERIC_HTTP_DETAIL``): the handler logs a WARNING for any other ``detail``, and a
# warning per denial would be a per-denial record, which the design refuses to keep.
_NOT_FOUND_DETAIL = "The requested resource was not found."
_TOO_MANY_DETAIL = "Too many requests. Please retry later."

# C0 and C1 controls (CR and LF included) plus the Unicode line/paragraph separators.
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f-\x9f  ]")
_ASCII_UNSAFE_RE = re.compile(r"[^A-Za-z0-9._ ()\[\]-]")

router = APIRouter()


# ---------------------------------------------------------------------------
# Header construction (pure)
# ---------------------------------------------------------------------------


def sanitize_download_filename(raw: str) -> str:
    """Return a file name that cannot inject into a header (D19).

    Takes the basename (the key's last ``/`` segment), then removes every control character
    (CR and LF among them), double quotes and backslashes, and trims the ends. The result is
    never empty and at most 255 characters (the extension is kept when the name is cut).
    """
    name = raw.rsplit("/", 1)[-1]
    name = _CONTROL_CHARS_RE.sub("", name)
    name = name.replace('"', "").replace("\\", "")
    name = name.strip()
    if not name or not name.strip("."):
        return _FALLBACK_FILENAME
    if len(name) > _MAX_FILENAME_CHARS:
        stem, dot, ext = name.rpartition(".")
        if dot and stem and len(ext) < 20:
            name = stem[: _MAX_FILENAME_CHARS - len(ext) - 1] + "." + ext
        else:
            name = name[:_MAX_FILENAME_CHARS]
    return name


def _ascii_fallback(name: str) -> str:
    """ASCII-only twin of ``name`` for the legacy ``filename=`` parameter."""
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    safe = _ASCII_UNSAFE_RE.sub("_", folded).strip()
    return safe if safe.strip("._ ") else _FALLBACK_FILENAME


def build_content_disposition(raw_filename: str) -> str:
    """``attachment; filename="<ASCII>"; filename*=UTF-8''<pct-encoded>`` (RFC 6266 / 5987).

    ``attachment`` makes the browser save instead of render; the name is sanitized FIRST and
    both forms are derived from the sanitized value, so neither can carry what the
    sanitizer removed.
    """
    name = sanitize_download_filename(raw_filename)
    return (
        f"attachment; filename=\"{_ascii_fallback(name)}\"; filename*=UTF-8''{quote(name, safe='')}"
    )


def resolve_download_content_type(content_type: str | None) -> str:
    """The source's ``content_type`` if it belongs to the closed set of supported formats,
    else ``application/octet-stream``: the row's value is never echoed blindly (a stored
    ``text/html`` must not become an inline page of this origin)."""
    if content_type is not None and content_type in _FORMAT_META:
        return content_type
    return _DEFAULT_CONTENT_TYPE


# ---------------------------------------------------------------------------
# Telemetry and audit
# ---------------------------------------------------------------------------


class _Telemetry:
    """The ``source.download`` span: outcome, bytes, ``denied`` and ``ratelimit_degraded``.

    NO actor id, NO collection id, NO source id, NO reason for a denial: a reason in the
    telemetry would give back the distinction the single 404 exists to remove
    (design D20, and the rule of ``query_turn.py`` about ids in spans). The span is started
    when the request arrives and ended by ``finish``, which may run after the handler has
    returned (end of the stream).
    """

    def __init__(self) -> None:
        self._span = trace.get_tracer(_TRACER_NAME).start_span("source.download")
        self.degraded = False
        self._done = False

    def finish(self, outcome: str, *, denied: bool = False, byte_count: int | None = None) -> None:
        if self._done:
            return
        self._done = True
        self._span.set_attribute("source.download.outcome", outcome)
        self._span.set_attribute("source.download.denied", denied)
        self._span.set_attribute("source.download.ratelimit_degraded", self.degraded)
        if byte_count is not None:
            self._span.set_attribute("source.download.bytes", byte_count)
        self._span.end()


class _DownloadStream:
    """The body of a granted download and the bookkeeping that closes it out.

    ``blocks`` yields what storage yields and counts it. ``finalize`` runs when the response
    is over, however it ended (complete, client gone, storage failure): it closes the storage
    body, writes the ONE audit line and ends the span. ``complete`` requires the iteration to
    have ended AND the byte count to match the object's length: a storage stream that stops
    short without an error is an ``aborted`` download, not a complete one.
    """

    def __init__(
        self,
        stored: StoredObject,
        *,
        org_id: str,
        actor_id: str,
        source_id: str,
        collection_id: str,
        telemetry: _Telemetry,
    ) -> None:
        self._stored = stored
        self._org_id = org_id
        self._actor_id = actor_id
        self._source_id = source_id
        self._collection_id = collection_id
        self._telemetry = telemetry
        self._sent = 0
        self._exhausted = False
        self._finalized = False

    async def blocks(self) -> AsyncIterator[bytes]:
        async for block in self._stored.chunks:
            self._sent += len(block)
            yield block
        self._exhausted = True

    async def finalize(self) -> None:
        if self._finalized:
            return
        self._finalized = True
        try:
            await self._stored.close()
        except Exception:
            logger.warning("source_download: closing the storage body failed", exc_info=True)
        complete = self._exhausted and self._sent == self._stored.content_length
        outcome = "complete" if complete else "aborted"
        # Ids and counters only: never the file name, the key or the sensitivity.
        _audit_logger.info(
            "source_downloaded: org_id=%s actor_id=%s source_id=%s collection_id=%s "
            "bytes=%d outcome=%s",
            self._org_id,
            self._actor_id,
            self._source_id,
            self._collection_id,
            self._sent,
            outcome,
        )
        self._telemetry.finish(outcome, byte_count=self._sent)


class _AuditedStreamingResponse(StreamingResponse):
    """A ``StreamingResponse`` that always runs ``finalize`` when it is over.

    The audit line cannot hang off the body generator: when the client disconnects, Starlette
    raises OUTSIDE the generator, which then stays suspended until the garbage collector
    closes it, so "emitted at stream end" would become "emitted whenever". Wrapping
    ``__call__`` runs it deterministically, shielded so that a cancelled request still
    closes its storage connection and writes its line.
    """

    def __init__(self, stream: _DownloadStream, *, headers: dict[str, str]) -> None:
        super().__init__(stream.blocks(), headers=headers)
        self._stream = stream

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            with anyio.CancelScope(shield=True):
                await self._stream.finalize()


# ---------------------------------------------------------------------------
# Row read: the ONLY place that holds a database connection
# ---------------------------------------------------------------------------


async def _read_source_row(
    sm: async_sessionmaker[AsyncSession], claims: Claims, source_id: str
) -> SourceContentRef | None:
    """Read the source row under the org GUC, then give the connection back.

    The transaction opens and commits inside this function, and the session closes with it:
    by the time the caller holds the row, the pooled connection is already back in the pool.
    Anything the route does afterwards (S3, the client's pace) cannot pin it.
    """
    async with sm() as session:
        async with session.begin():
            conn = await session.connection()
            await set_tenant_guc(conn, claims)
            return await SQLASourceContentReader(conn).find_by_id(source_id)


def _not_found() -> HTTPException:
    """THE 404. Every denial raises this exact exception, built here and nowhere else."""
    return HTTPException(status_code=404, detail=_NOT_FOUND_DETAIL)


# Same text as the whitelist entry (``_GENERIC_HTTP_DETAIL[503]``), for the same reason as the
# two above: any other ``detail`` makes the handler log a WARNING.
_STORAGE_UNAVAILABLE_DETAIL = "Service temporarily unavailable. Please retry later."


def _denied(telemetry: _Telemetry) -> HTTPException:
    telemetry.finish("denied", denied=True)
    return _not_found()


async def _count_hit(limiter: RateLimitPort, claims: Claims, telemetry: _Telemetry) -> None:
    """Count the request; raise the 429 if over the limit; degrade (fail open) if Valkey is down."""
    settings = get_settings()
    windows = (
        RateWindow(name="minute", limit=settings.source_download_limit_per_minute, seconds=60),
        RateWindow(name="hour", limit=settings.source_download_limit_per_hour, seconds=3600),
    )
    try:
        decision = await limiter.hit(
            scope=_RATE_SCOPE, org_id=claims.org_id, subject_id=claims.sub, windows=windows
        )
    except RateLimiterUnavailableError:
        telemetry.degraded = True
        logger.warning("source_download: rate limiter unavailable, failing open")
        return
    if not decision.allowed:
        telemetry.finish("rate_limited")
        raise HTTPException(
            status_code=429,
            detail=_TOO_MANY_DETAIL,
            headers={"Retry-After": str(decision.retry_after_s)},
        )


# ---------------------------------------------------------------------------
# GET /sources/{source_id}/download
# ---------------------------------------------------------------------------


@router.get(
    "/sources/{source_id}/download",
    summary="Download the original file of a source",
    tags=["sources"],
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "The original file, streamed as an attachment.",
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
            "headers": {
                "Content-Disposition": {
                    "description": "attachment; filename (ASCII) and filename* (RFC 5987, UTF-8).",
                    "schema": {"type": "string"},
                },
                "Content-Length": {
                    "description": "Size of the file in bytes.",
                    "schema": {"type": "integer"},
                },
            },
        },
        401: {"model": ProblemDetail, "description": "Not authenticated"},
        403: {"model": ProblemDetail, "description": "Forbidden (token without a subject)"},
        404: {
            "model": ProblemDetail,
            "description": "No such source for this caller. The same response for every "
            "cause: unknown id, another org, deleted, collection not granted, no raw file.",
        },
        429: {
            "model": ProblemDetail,
            "description": "Too many downloads for this user in the current window.",
            "headers": {
                "Retry-After": {
                    "description": "Seconds until the window that denied the request closes.",
                    "schema": {"type": "integer"},
                }
            },
        },
        503: {
            "model": ProblemDetail,
            "description": "Storage is temporarily unavailable. Generic problem: no key, "
            "bucket or cause. Retry later.",
        },
    },
)
async def download_source(
    source_id: str,
    reader: AuthorizedContentReader = Depends(require_content_reader()),
    limiter: RateLimitPort = Depends(get_rate_limiter),
    storage: StoragePort = Depends(get_storage_port),
    sm: async_sessionmaker[AsyncSession] = Depends(get_sessionmaker),
    rbac: RbacService = Depends(get_rbac_service),
) -> Any:
    """Stream the original file of ``source_id`` to a caller authorized to read it.

    Authorization is ``require_content_reader()`` (who the caller is and which collections
    they may read RIGHT NOW) plus ``RbacService.can_read_source_content`` (the row is live and
    its collection is in that set). It requires NO admin and NO named permission, and it is
    deliberately NOT under ``/collections/{id}/sources``: that prefix is the Admin-only
    surface, and a collection in the path would turn "not granted" into a 403 that tells it
    apart from "no such source".

    Order: rate limit, parse the id, read the row (connection returned to the pool), decide,
    derive the key from the row, open storage, stream. Any failure of the decision ends in
    ``_denied``: the same 404 for all of them.
    """
    claims = reader.claims
    telemetry = _Telemetry()
    try:
        await _count_hit(limiter, claims, telemetry)

        # RISK-001 (edge normalization, same criterion as delete_source): an id that does not
        # parse is treated exactly like an unknown one. `source_id` is typed `str` so FastAPI
        # never answers 422 for it.
        try:
            canonical_source_id = str(uuid.UUID(source_id))
        except ValueError:
            raise _denied(telemetry) from None

        ref = await _read_source_row(sm, claims, canonical_source_id)
        if ref is None or not rbac.can_read_source_content(
            authorized_collection_ids=reader.collection_ids, source=ref
        ):
            raise _denied(telemetry)

        # The key comes from the AUTHORIZED ROW, never from the request (RISK-001).
        key = resolve_raw_storage_key(
            org_id=claims.org_id,
            source_id=ref.id,
            storage_key=ref.storage_key,
            legacy_filename=ref.legacy_filename,
        )
        if key is None:
            raise _denied(telemetry)

        try:
            stored = await storage.open_object(get_settings().storage_bucket_raw, key)
        except StorageKeyNotFoundError:
            raise _denied(telemetry) from None
        except StorageUnavailableError:
            # Storage is down AFTER the authorization and nothing has been sent yet: the
            # status can still be honest. The generic 503 problem (no key, bucket or
            # cause; the cause is logged) lets the client say "try again" instead of
            # reporting an unexpected error. A MID-stream failure cannot get here: the
            # headers are already on the wire, see `_DownloadStream.finalize`.
            logger.warning("source_download: storage unavailable when opening the object")
            telemetry.finish("storage_unavailable")
            raise HTTPException(status_code=503, detail=_STORAGE_UNAVAILABLE_DETAIL) from None
    except HTTPException:
        raise
    except BaseException:
        telemetry.finish("error")
        raise

    stream = _DownloadStream(
        stored,
        org_id=claims.org_id,
        actor_id=claims.sub,
        source_id=ref.id,
        collection_id=ref.collection_id,
        telemetry=telemetry,
    )
    return _AuditedStreamingResponse(
        stream,
        headers={
            "content-type": resolve_download_content_type(ref.content_type),
            "content-length": str(stored.content_length),
            "content-disposition": build_content_disposition(key),
            "x-content-type-options": "nosniff",
            "cache-control": "private, no-store",
        },
    )
