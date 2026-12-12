"""SEV-001 proof: the upload endpoint enforces the size cap on the RAW ASGI
stream — never by resolving `request.form()` first (web-source-upload-and-delete,
design.md D7/I-1).

WHY THIS TEST HAS NO REPO PRECEDENT
------------------------------------
A plain "413 on a body of limit+1 bytes, measured via TestClient" PASSES even
with the cap enforced in the WRONG place (e.g. `file: UploadFile = File(...)`,
which lets FastAPI/Starlette spool the ENTIRE body via
`await request.form()` before any application code runs, then a
`len(await file.read())` check after the fact still returns 413 for a body
that size). That shape is the exact SEV-001 bug: for a much larger body it
would spool unboundedly to disk before ever producing a response.

The only way to distinguish "cap enforced on the raw stream" from "cap
enforced after the fact" is to measure BYTES ACTUALLY HANDED TO THE APP by a
hand-written ASGI `receive()`, and assert the app stops asking for more input
once the cap is exceeded — that is what `_drive_asgi` below does. No existing
fixture in this repo drives an ASGI app below the TestClient/httpx layer, so
this harness is written from scratch per design.md's instructions.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any
from unittest.mock import AsyncMock

import pytest
import starlette.formparsers as formparsers_module

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_parser_factory,
    get_queue_port,
    get_storage_port,
)
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.ports.auth_port import AuthPort, Claims
from mobeats_kb.ports.queue_port import QueuePort
from mobeats_kb.ports.storage_port import StoragePort, StoredObject

_ORG_ID = str(uuid.uuid4())
_PROJECT_ID = str(uuid.uuid4())
_ONE_MIB = 1024 * 1024


# ---------------------------------------------------------------------------
# Hand-written ASGI harness — drives `app` at the RAW ASGI level.
# ---------------------------------------------------------------------------


def _http_scope(path: str, headers: list[tuple[bytes, bytes]]) -> dict[str, Any]:
    return {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("testclient", 12345),
        "server": ("testserver", 80),
        "state": {},
    }


async def _drive_asgi(
    app: Any,
    *,
    path: str,
    headers: list[tuple[bytes, bytes]],
    chunks: list[bytes],
) -> tuple[int, int]:
    """Drive `app` directly at the ASGI level, feeding `chunks` ONE AT A TIME via
    a hand-written `receive()`. Returns (status_code, bytes_handed_to_the_app).

    `bytes_handed_to_the_app` is the load-bearing measurement: it counts ONLY
    what `receive()` actually returned to the app, proving how much of the
    stream the app asked for before responding — not how much we PREPARED.
    """
    scope = _http_scope(path, headers)
    consumed = 0
    index = 0

    async def receive() -> dict[str, Any]:
        nonlocal consumed, index
        if index >= len(chunks):
            # Starve the app rather than fabricating more data. A correctly
            # bounded implementation must never reach this branch for an
            # oversize body — it raises from chunks already delivered.
            await asyncio.sleep(0)
            return {"type": "http.disconnect"}
        chunk = chunks[index]
        index += 1
        consumed += len(chunk)
        more_body = index < len(chunks)
        return {"type": "http.request", "body": chunk, "more_body": more_body}

    status_code = 0

    async def send(message: dict[str, Any]) -> None:
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]

    await app(scope, receive, send)
    return status_code, consumed


def _chunks_of(total_bytes: int, chunk_size: int = _ONE_MIB) -> list[bytes]:
    """Return enough `chunk_size`-byte chunks to cover `total_bytes`."""
    full, remainder = divmod(total_bytes, chunk_size)
    chunks = [b"x" * chunk_size for _ in range(full)]
    if remainder:
        chunks.append(b"x" * remainder)
    return chunks


def _make_claims() -> Claims:
    # `org_admin` -> the Admin subject (tests/conftest.py::_legacy_access_profile).
    # The upload is Admin-only (api-endpoints §multipart-upload-manual-source); a
    # Member would get 403 before a single byte is read and the cap would never
    # be exercised.
    return Claims(
        sub="user-1",
        org_id=_ORG_ID,
        project_ids=(_PROJECT_ID,),
        roles={_PROJECT_ID: "org_admin"},
        jti="jti-1",
        exp=9_999_999_999,
    )


class _UnusedStorage(StoragePort):
    """Never legitimately called in these tests — every request is rejected
    before reaching storage. Raising loudly makes any accidental call visible.
    """

    async def put_object(self, bucket: str, key: str, data: bytes, content_type: str = "") -> None:
        raise AssertionError("put_object must NOT be called for an oversize upload")

    async def get_object(self, bucket: str, key: str) -> bytes:
        raise AssertionError("get_object must NOT be called in this test")

    async def open_object(self, bucket: str, key: str) -> StoredObject:
        raise NotImplementedError("open_object is not used by this test double")

    async def delete_object(self, bucket: str, key: str) -> None:
        raise AssertionError("delete_object must NOT be called in this test")


class _UnusedQueue(QueuePort):
    async def enqueue(self, task_name: str, payload: dict[str, Any], queue: str = "default") -> str:
        raise AssertionError("enqueue must NOT be called for an oversize upload")

    async def get_status(self, job_id: str) -> dict[str, Any]:
        raise AssertionError("get_status must NOT be called in this test")

    # `QueuePort.depth` es abstracto desde D16 (drive-shared-drive-sync): sin
    # el metodo, este doble ni siquiera se puede instanciar. Devuelve 0 porque
    # ninguna ruta de este test lee la profundidad; si alguna empezara a
    # leerla, el 0 seria una respuesta y no un olvido, asi que el dia que eso
    # pase el assert que falle va a apuntar aca.
    async def depth(self, queue: str = "default") -> int:
        return 0


@pytest.fixture
def _app_with_overrides(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Real api.main.app with auth/RBAC/storage/queue overridden so the request
    reaches the router's bounded-read code without touching real infra.
    """
    from mobeats_kb.api.main import app

    mock_auth = AsyncMock(spec=AuthPort)
    mock_auth.verify_token.return_value = _make_claims()

    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_rbac_service] = lambda: RbacService()
    app.dependency_overrides[get_queue_port] = lambda: _UnusedQueue()
    app.dependency_overrides[get_storage_port] = lambda: _UnusedStorage()

    class _FakeParsers:
        def list_supported_types(self) -> list[str]:
            return ["application/pdf"]

    app.dependency_overrides[get_parser_factory] = lambda: _FakeParsers()

    try:
        yield app
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# (a) + (b): 413 fires, and bytes consumed <= cap + one chunk
# ---------------------------------------------------------------------------


def test_oversize_upload_stops_draining_at_the_cap(_app_with_overrides: Any) -> None:
    """A body far larger than the cap MUST be rejected with 413 having consumed
    AT MOST cap + one chunk of bytes — not the whole body.

    This is the assertion that FAILS under a `File(...)`/`Form(...)`-based
    implementation: FastAPI would resolve `request.form()` (and thus drain the
    ENTIRE stream) before the handler's own body ever runs, so `consumed` would
    equal the full oversize body, not cap + one chunk.
    """
    settings = get_settings()
    cap = settings.upload_max_bytes
    total = cap + 10 * _ONE_MIB  # comfortably over the cap
    chunks = _chunks_of(total)

    headers = [
        (b"authorization", b"Bearer test-token"),
        (b"content-type", b"multipart/form-data; boundary=----test-boundary"),
    ]

    status_code, consumed = asyncio.run(
        _drive_asgi(
            _app_with_overrides,
            path=f"/collections/{_PROJECT_ID}/sources/upload",
            headers=headers,
            chunks=chunks,
        )
    )

    assert status_code == 413, f"Expected 413, got {status_code}"
    assert consumed <= cap + _ONE_MIB, (
        f"Bounded read must stop at ~cap: consumed={consumed}, cap={cap}, "
        f"allowed slack={_ONE_MIB} (one chunk)"
    )


# ---------------------------------------------------------------------------
# (c): starlette.formparsers.SpooledTemporaryFile is NEVER instantiated
# ---------------------------------------------------------------------------


def test_oversize_upload_never_instantiates_spooled_temp_file(
    _app_with_overrides: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CF-3: patch `starlette.formparsers.SpooledTemporaryFile` (the module-local
    binding Starlette actually calls, formparsers.py:6/209) — NOT
    `tempfile.SpooledTemporaryFile`, which is never intercepted and would make
    this assertion pass VACUOUSLY even under a broken implementation.
    """
    calls = {"n": 0}
    original = formparsers_module.SpooledTemporaryFile

    def _counting(*args: Any, **kwargs: Any) -> Any:
        calls["n"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(formparsers_module, "SpooledTemporaryFile", _counting)

    settings = get_settings()
    cap = settings.upload_max_bytes
    total = cap + 5 * _ONE_MIB
    chunks = _chunks_of(total)
    headers = [
        (b"authorization", b"Bearer test-token"),
        (b"content-type", b"multipart/form-data; boundary=----test-boundary"),
    ]

    status_code, _consumed = asyncio.run(
        _drive_asgi(
            _app_with_overrides,
            path=f"/collections/{_PROJECT_ID}/sources/upload",
            headers=headers,
            chunks=chunks,
        )
    )

    assert status_code == 413
    assert calls["n"] == 0, (
        "starlette.formparsers.SpooledTemporaryFile must NEVER be instantiated "
        "for a body that never passes the bounded-read cap — the body must "
        "never reach Starlette's own multipart spooling."
    )


# ---------------------------------------------------------------------------
# Content-Length is a NON-AUTHORITATIVE pre-reject only — a LYING (small)
# Content-Length over a large real body must still hit the cap.
# ---------------------------------------------------------------------------


def test_lying_content_length_does_not_bypass_the_cap(_app_with_overrides: Any) -> None:
    """Content-Length: 1 declared, but the REAL body is 10 MiB over the cap.

    A pre-reject that trusted Content-Length would let this through (1 byte is
    way under any cap); the bounded drain must still catch it from the actual
    bytes received.
    """
    settings = get_settings()
    cap = settings.upload_max_bytes
    total = cap + 10 * _ONE_MIB
    chunks = _chunks_of(total)
    headers = [
        (b"authorization", b"Bearer test-token"),
        (b"content-type", b"multipart/form-data; boundary=----test-boundary"),
        (b"content-length", b"1"),  # LIES — the real body is far larger
    ]

    status_code, consumed = asyncio.run(
        _drive_asgi(
            _app_with_overrides,
            path=f"/collections/{_PROJECT_ID}/sources/upload",
            headers=headers,
            chunks=chunks,
        )
    )

    assert status_code == 413, f"A lying Content-Length must NOT bypass the cap — got {status_code}"
    assert consumed <= cap + _ONE_MIB


# ---------------------------------------------------------------------------
# RESIL-001 — a client disconnect mid-drain must be a 4xx, never a 500.
# ---------------------------------------------------------------------------


async def _drive_asgi_with_receive(
    app: Any,
    *,
    path: str,
    headers: list[tuple[bytes, bytes]],
    receive: Any,
) -> int:
    """Like ``_drive_asgi`` but the caller supplies a custom ``receive()`` —
    used for disconnect/edge-case simulations that don't fit the chunked-list
    shape ``_drive_asgi`` was built for.
    """
    scope = _http_scope(path, headers)
    status_code = 0

    async def send(message: dict[str, Any]) -> None:
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]

    await app(scope, receive, send)
    return status_code


def test_client_disconnect_mid_drain_returns_4xx_not_500(_app_with_overrides: Any) -> None:
    """RESIL-001: `request.stream()` raises `starlette.requests.ClientDisconnect`
    when `receive()` reports `http.disconnect` before the body is complete
    (starlette/requests.py). The handler previously let this propagate
    uncaught to the generic 500 catch-all — a disconnect is not a server
    failure and must not be reported as one.
    """
    headers = [
        (b"authorization", b"Bearer test-token"),
        (b"content-type", b"multipart/form-data; boundary=----test-boundary"),
    ]

    async def _disconnect_immediately() -> dict[str, Any]:
        return {"type": "http.disconnect"}

    status_code = asyncio.run(
        _drive_asgi_with_receive(
            _app_with_overrides,
            path=f"/collections/{_PROJECT_ID}/sources/upload",
            headers=headers,
            receive=_disconnect_immediately,
        )
    )

    assert status_code != 500, f"a client disconnect must not surface as 500, got {status_code}"
    assert 400 <= status_code < 500, f"expected a 4xx, got {status_code}"


# ---------------------------------------------------------------------------
# RESIL-002 / RELIABILITY-001 — a body with NO Content-Type header at all
# must be a 4xx (CF-1's sibling), never a 500.
# ---------------------------------------------------------------------------


def test_missing_content_type_header_returns_4xx_not_500(_app_with_overrides: Any) -> None:
    """`MultiPartParser.parse()` FIRST does `self.headers["Content-Type"]`
    (starlette/formparsers.py) — starlette's `Headers.__getitem__` raises a
    bare `KeyError` when the header is absent entirely, BEFORE boundary
    parsing (which is what translates a present-but-malformed Content-Type
    into `MultiPartException`) ever runs. The handler previously caught only
    `MultiPartException`, so this reached the 500 catch-all.
    """
    headers = [
        (b"authorization", b"Bearer test-token"),
        # Deliberately NO content-type header at all.
    ]

    status_code, _consumed = asyncio.run(
        _drive_asgi(
            _app_with_overrides,
            path=f"/collections/{_PROJECT_ID}/sources/upload",
            headers=headers,
            chunks=[b"irrelevant body bytes, never parsed as multipart"],
        )
    )

    assert status_code != 500, f"a missing Content-Type must not surface as 500, got {status_code}"
    assert 400 <= status_code < 500, f"expected a 4xx, got {status_code}"
