"""Integration tests: POST /collections/{collection_id}/sources/upload (web-source-upload-and-delete).

Real Postgres (module-scoped pg_container, same pattern as
test_source_repository.py) + recording fakes for storage/queue/parsers injected
via app.dependency_overrides (MF-12 — the shared mock sessionmaker in
test_api_endpoints.py cannot prove state/ordering; SEV-002's "exactly one S3
key" proof and D12's compensation proof both need real assertions that a mock
never yields).

Covers design.md D4 (ordering: validate -> bounded read -> put_object -> INSERT
-> enqueue), D7/I-1 (bounded read, via the small monkeypatched cap here — exact
boundary cases live in tests/unit/test_upload_policy.py), D10/I-2 (sanitized
filename identity), D12 (enqueue-failure compensation), CF-1 (malformed
multipart -> 4xx, not 500).
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_parser_factory,
    get_queue_port,
    get_storage_port,
)
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.entities.source import Source
from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import CollectionId, OrgId, SourceId
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.source_repository import (
    SQLASourceRepository,
)
from mobeats_kb.ports.auth_port import AuthPort, Claims
from mobeats_kb.ports.queue_port import QueuePort
from mobeats_kb.ports.storage_port import StorageError, StoragePort, StoredObject
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_ORG_ID = str(uuid.uuid4())
_PROJECT_ID = str(uuid.uuid4())
_RAW_BUCKET = get_settings().storage_bucket_raw  # SAME symbol the router imports (MF-05)


async def _seed_tenant(owner_url: str) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": _ORG_ID, "n": "Org Upload"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": _PROJECT_ID, "org": _ORG_ID, "n": "Project Upload"},
            )
    finally:
        await engine.dispose()


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        owner_url = endpoint.owner_url()
        run_alembic_upgrade(owner_url)
        asyncio.run(_seed_tenant(owner_url))
        yield endpoint


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Direct connection (mobeats_app role) for post-hoc assertions on the DB state."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


async def _fetch_source_row(conn: AsyncConnection, source_id: str) -> Any:
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        return (
            await conn.execute(
                sa.text(
                    "SELECT status, storage_key, config->>'filename' AS filename "
                    "FROM sources WHERE id = :id"
                ),
                {"id": source_id},
            )
        ).fetchone()


async def _fetch_source_name(conn: AsyncConnection, source_id: str) -> str:
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        return (
            await conn.execute(
                sa.text("SELECT name FROM sources WHERE id = :id"), {"id": source_id}
            )
        ).scalar_one()


async def _count_sources(conn: AsyncConnection) -> int:
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        return (await conn.execute(sa.text("SELECT count(*) FROM sources"))).scalar_one()


# ---------------------------------------------------------------------------
# Fakes — recording storage / queue, injected via dependency_overrides (MF-12)
# ---------------------------------------------------------------------------


class _RecordingStorage(StoragePort):
    """Records every put_object call and LISTS keys — the I-2 key-identity proof
    needs "exactly one key exists", not "a call happened".
    """

    def __init__(self, *, raise_on_put: bool = False) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.put_calls: list[tuple[str, str]] = []
        # source-duplicate-detection (D9): retention proof needs "zero delete
        # calls happened", not merely "the object is still there" — a
        # delete-then-recreate-with-the-same-key would look identical to "never
        # deleted" if we only inspected `.objects` afterwards.
        self.delete_calls: list[tuple[str, str]] = []
        self._raise_on_put = raise_on_put

    async def put_object(
        self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        self.put_calls.append((bucket, key))
        if self._raise_on_put:
            raise StorageError("MinIO unreachable (simulated)")
        self.objects[(bucket, key)] = data

    async def get_object(self, bucket: str, key: str) -> bytes:
        return self.objects[(bucket, key)]

    async def open_object(self, bucket: str, key: str) -> StoredObject:
        raise NotImplementedError("open_object is not used by this test double")

    async def delete_object(self, bucket: str, key: str) -> None:
        self.delete_calls.append((bucket, key))
        self.objects.pop((bucket, key), None)

    def keys_in(self, bucket: str) -> list[str]:
        return [k for (b, k) in self.objects if b == bucket]


class _RecordingQueue(QueuePort):
    def __init__(self, *, raise_on_enqueue: bool = False) -> None:
        self.calls: list[dict[str, Any]] = []
        self._raise_on_enqueue = raise_on_enqueue

    async def enqueue(self, task_name: str, payload: dict[str, Any], queue: str = "default") -> str:
        self.calls.append({"task_name": task_name, "payload": payload})
        if self._raise_on_enqueue:
            raise RuntimeError("queue backend unreachable (simulated)")
        return f"test-job-{uuid.uuid4()}"

    async def get_status(self, job_id: str) -> dict[str, Any]:
        return {"status": "queued", "job_id": job_id}

    # `QueuePort.depth` es abstracto desde D16 (drive-shared-drive-sync): sin
    # el metodo, este doble ni siquiera se puede instanciar. Devuelve 0 porque
    # ninguna ruta de este test lee la profundidad; si alguna empezara a
    # leerla, el 0 seria una respuesta y no un olvido, asi que el dia que eso
    # pase el assert que falle va a apuntar aca.
    async def depth(self, queue: str = "default") -> int:
        return 0


class _FakeParserFactory:
    def list_supported_types(self) -> list[str]:
        # ingest-markdown-json-and-decompression-bound: text/markdown added
        # here too — the upload endpoint only checks content_type against
        # list_supported_types() (never parses at upload time, see
        # routers/sources.py), so this fake registry proves the 415 -> 201
        # flip without needing real python-docx parsing. ingest-json-source-
        # type: application/json added too (it shipped — see
        # openspec/changes/ingest-json-source-type/tasks.md, all phases
        # complete).
        return ["text/plain", "application/pdf", "text/markdown", "application/json"]


def _make_claims(*, roles: dict[str, str] | None = None) -> Claims:
    # Default: the Admin subject (`org_admin`, tests/conftest.py). The upload is
    # Admin-only (api-endpoints §multipart-upload-manual-source): every contract
    # this file pins -- 201, 413, 415, 409, overwrite -- sits behind that gate, and
    # a Member would stop at 403 and prove the gate instead of the contract.
    r = roles if roles is not None else {_PROJECT_ID: "org_admin"}
    return Claims(
        sub="user-1",
        org_id=_ORG_ID,
        project_ids=(_PROJECT_ID,),
        roles=r,
        jti="jti-1",
        exp=9_999_999_999,
    )


def _make_auth_mock(claims: Claims | None) -> AsyncMock:
    mock = AsyncMock(spec=AuthPort)
    if claims is not None:
        mock.verify_token.return_value = claims
    else:
        from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthError

        mock.verify_token.side_effect = AuthError("no token")
    return mock


@pytest.fixture
def upload_client(app_engine_url: str, monkeypatch: pytest.MonkeyPatch):
    """Yields (TestClient, storage_fake, queue_fake) wired against a REAL sessionmaker.

    Real Postgres (NullPool — one fresh connection per checkout, safe across the
    TestClient's own event loop) + recording storage/queue fakes + a fake parser
    registry (text/plain, application/pdf — no real pypdf/docx dependency needed).
    """
    from mobeats_kb.api.main import app

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    from sqlalchemy.ext.asyncio import async_sessionmaker

    sm = async_sessionmaker(engine, expire_on_commit=False)

    storage = _RecordingStorage()
    queue = _RecordingQueue()

    app.dependency_overrides[get_auth_port] = lambda: _make_auth_mock(_make_claims())
    app.dependency_overrides[get_rbac_service] = lambda: RbacService()
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    app.dependency_overrides[get_storage_port] = lambda: storage
    app.dependency_overrides[get_queue_port] = lambda: queue
    app.dependency_overrides[get_parser_factory] = lambda: _FakeParserFactory()

    monkeypatch.setenv("UPLOAD_MAX_BYTES", "512")
    get_settings.cache_clear()

    client = TestClient(app, raise_server_exceptions=False)
    try:
        yield client, storage, queue
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        asyncio.run(engine.dispose())


def _upload(
    client: TestClient,
    *,
    name: str | None = None,
    content_type: str = "text/plain",
    filename: str = "note.txt",
    content: bytes = b"hello world",
    headers: dict[str, str] | None = None,
    extra_data: dict[str, str] | None = None,
    overwrite_source_id: str | None = None,
) -> Any:
    # source-duplicate-detection: `_PROJECT_ID` and `pg_container` are BOTH
    # module-scoped — every test in this module shares the SAME Postgres
    # project. A fixed literal default name would now collide with whatever
    # an EARLIER test in this module already created (the duplicate check
    # did not exist when this default was written). `name=None` (the new
    # default) generates a fresh, collision-free name per call; tests that
    # deliberately want the SAME name across two calls (to exercise a
    # conflict) still pass `name=` explicitly.
    resolved_name = name if name is not None else f"My Upload {uuid.uuid4().hex[:8]}"
    data = {"name": resolved_name, "content_type": content_type}
    if overwrite_source_id is not None:
        data["overwrite_source_id"] = overwrite_source_id
    if extra_data is not None:
        data = extra_data
    return client.post(
        f"/collections/{_PROJECT_ID}/sources/upload",
        data=data,
        files={"file": (filename, content, content_type)},
        headers=headers or {"Authorization": "Bearer test-token"},
    )


# ---------------------------------------------------------------------------
# 201 + exactly ONE key, storage_key == config->>'filename' derivation (I-2)
# ---------------------------------------------------------------------------


async def test_upload_success_returns_201_and_persists_exactly_one_key(
    upload_client: Any, app_conn: AsyncConnection
) -> None:
    client, storage, queue = upload_client
    resp = _upload(client, filename="Técnico Report (v1).txt")

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "queued"
    assert "source_id" in body and "job_id" in body

    keys = storage.keys_in(_RAW_BUCKET)
    assert len(keys) == 1, f"Expected exactly one raw-bucket key, got {keys!r}"
    key = keys[0]
    assert key.startswith(f"{_ORG_ID}/{body['source_id']}/")

    # NOTE: `app_conn` is opened on pytest-asyncio's fixture loop; this test
    # MUST be `async def` and `await` directly (not `asyncio.run(...)`), which
    # would spin up a SEPARATE loop and crash with "attached to a different
    # loop" the moment it touches this connection.
    row = await _fetch_source_row(app_conn, body["source_id"])
    assert row is not None
    assert row._mapping["status"] == "queued"
    assert row._mapping["storage_key"] == key, "storage_key must equal the actual raw-bucket key"
    # I-2: config->>'filename' MUST be the SANITIZED name, byte-identical to the
    # tail of the storage key (both built from the same safe_name).
    assert key.endswith(row._mapping["filename"])
    assert " " not in row._mapping["filename"]
    assert "é" not in row._mapping["filename"]

    assert len(queue.calls) == 1
    assert queue.calls[0]["payload"]["storage_key"] == key


# ---------------------------------------------------------------------------
# D4 ordering: storage raises -> zero rows (no partial source)
# ---------------------------------------------------------------------------


async def test_storage_failure_leaves_no_partial_source(
    upload_client: Any, app_conn: AsyncConnection
) -> None:
    client, storage, _queue = upload_client
    storage._raise_on_put = True

    before = await _count_sources(app_conn)
    resp = _upload(client)
    after = await _count_sources(app_conn)

    assert resp.status_code == 500, resp.text
    assert after == before, "storage failure must not leave a partial source row"


# ---------------------------------------------------------------------------
# D12: enqueue raises AFTER commit -> source marked failed, 500
# ---------------------------------------------------------------------------


async def test_enqueue_failure_after_commit_marks_source_failed(
    upload_client: Any, app_conn: AsyncConnection
) -> None:
    client, storage, queue = upload_client
    queue._raise_on_enqueue = True

    resp = _upload(client)
    assert resp.status_code == 500, resp.text

    # The row WAS committed (put_object + INSERT happened) — D12 compensates by
    # marking it failed in a SECOND committed txn, rather than leaving 'queued'
    # forever (source_repository.py hardcodes 'queued' on insert).
    keys = storage.keys_in(_RAW_BUCKET)
    assert len(keys) == 1

    # Find the just-created row via its storage key suffix (job/source id is not
    # in the 500 body by contract, so query by the recorded key's source_id segment).
    source_id = keys[0].split("/")[1]
    row = await _fetch_source_row(app_conn, source_id)
    assert row is not None
    assert row._mapping["status"] == "failed", (
        f"D12: enqueue failure must compensate to 'failed', got {row._mapping['status']!r}"
    )


# ---------------------------------------------------------------------------
# ingest-markdown-json-and-decompression-bound (Task 5.1) + ingest-json-
# source-type: markdown and JSON uploads now accepted (previously 415) once
# registered in the registry.
# ---------------------------------------------------------------------------


def test_markdown_upload_now_accepted_returns_201(upload_client: Any) -> None:
    client, _storage, _queue = upload_client
    resp = _upload(
        client,
        content_type="text/markdown",
        filename="notes.md",
        content=b"# Heading\n\nSome **markdown** content.",
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "queued"
    assert "source_id" in body and "job_id" in body


def test_json_upload_now_accepted_returns_201(upload_client: Any) -> None:
    client, _storage, _queue = upload_client
    resp = _upload(
        client,
        content_type="application/json",
        filename="doc.json",
        content=b'{"a": 1}',
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "queued"
    assert "source_id" in body and "job_id" in body


# ---------------------------------------------------------------------------
# review Unit 2 (RESIL-001): application/json has its OWN, stricter cap
# (json_max_input_bytes) than the global upload_max_bytes. A body that fits
# under the global cap (512 bytes in this fixture) but over a
# monkeypatched-small JSON cap must be rejected with 413 AT UPLOAD TIME —
# never accepted, queued, and left to fail downstream in the worker with a
# `parse_failed` message that falsely reads "corrupted or unsupported
# format".
# ---------------------------------------------------------------------------


def test_json_over_its_own_cap_returns_413_even_under_the_global_cap(
    upload_client: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, storage, queue = upload_client
    monkeypatch.setenv("JSON_MAX_INPUT_BYTES", "50")
    get_settings.cache_clear()

    content = b'{"k": "' + b"a" * 100 + b'"}'  # > 50 bytes, well under the 512-byte global cap
    assert 50 < len(content) < 512, "fixture must sit strictly between the two caps"

    resp = _upload(client, content_type="application/json", filename="doc.json", content=content)

    assert resp.status_code == 413, resp.text
    assert len(storage.keys_in(_RAW_BUCKET)) == 0, "must reject before any S3 write"
    assert len(queue.calls) == 0, "must reject before enqueue"


# ---------------------------------------------------------------------------
# 415 — content_type not in the (fake) registry
# ---------------------------------------------------------------------------


def test_unsupported_content_type_returns_415(upload_client: Any) -> None:
    client, _storage, _queue = upload_client
    resp = _upload(client, content_type="audio/mpeg", filename="song.mp3")
    assert resp.status_code == 415, resp.text
    assert "application/problem+json" in resp.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# 413 — oversize body (cap monkeypatched to 512 bytes in the fixture)
# ---------------------------------------------------------------------------


def test_oversize_body_returns_413(upload_client: Any) -> None:
    client, storage, queue = upload_client
    resp = _upload(client, content=b"x" * 5000)
    assert resp.status_code == 413, resp.text
    assert "application/problem+json" in resp.headers.get("content-type", "")
    assert storage.put_calls == [], "must reject before ever calling put_object"
    assert queue.calls == [], "must reject before ever enqueueing"


# ---------------------------------------------------------------------------
# 422 — missing/typo'd part
# ---------------------------------------------------------------------------


def test_missing_content_type_part_returns_422(upload_client: Any) -> None:
    client, _storage, _queue = upload_client
    resp = client.post(
        f"/collections/{_PROJECT_ID}/sources/upload",
        data={"name": "My Upload"},  # content_type field missing
        files={"file": ("note.txt", b"hello", "text/plain")},
        headers={"Authorization": "Bearer test-token"},
    )
    assert resp.status_code == 422, resp.text


def test_missing_file_part_returns_422(upload_client: Any) -> None:
    client, _storage, _queue = upload_client
    resp = client.post(
        f"/collections/{_PROJECT_ID}/sources/upload",
        data={"name": "My Upload", "content_type": "text/plain"},
        # httpx only encodes multipart/form-data when `files=` is present —
        # with `data=` alone it would encode application/x-www-form-urlencoded
        # instead (a DIFFERENT malformed-body case, CF-1, not this one). Force
        # a genuinely valid multipart body that simply has NO 'file' part.
        files={"unrelated": ("placeholder.txt", b"", "text/plain")},
        headers={"Authorization": "Bearer test-token"},
    )
    assert resp.status_code == 422, resp.text


# ---------------------------------------------------------------------------
# CF-1 — malformed multipart body (no boundary=) must be 4xx, NEVER 500
# ---------------------------------------------------------------------------


def test_malformed_multipart_no_boundary_returns_4xx_not_500(upload_client: Any) -> None:
    client, _storage, _queue = upload_client
    resp = client.post(
        f"/collections/{_PROJECT_ID}/sources/upload",
        content=b"garbage-not-multipart-body",
        headers={
            "Authorization": "Bearer test-token",
            "Content-Type": "multipart/form-data",  # NO boundary= param
        },
    )
    assert 400 <= resp.status_code < 500, (
        f"CF-1: malformed multipart (no boundary=) must be a 4xx, got {resp.status_code}: "
        f"{resp.text}"
    )
    assert "application/problem+json" in resp.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# RBAC / auth
# ---------------------------------------------------------------------------


def test_viewer_returns_403(upload_client: Any) -> None:
    """A subject that is not the Admin -> 403, even holding every platform permission.

    ``analyst`` maps to a Member with the 5 platform permissions
    (``tests/conftest.py``), which passed the old gate
    (``require("gestionar_fuentes_propias")``). A ``viewer`` was refused by both
    gates, so it could not tell them apart.
    """
    from mobeats_kb.api.main import app

    client, storage, queue = upload_client
    app.dependency_overrides[get_auth_port] = lambda: _make_auth_mock(
        _make_claims(roles={_PROJECT_ID: "analyst"})
    )
    resp = _upload(client)
    assert resp.status_code == 403, resp.text
    assert storage.put_calls == []
    assert queue.calls == []


def test_no_auth_returns_401(upload_client: Any) -> None:
    from mobeats_kb.api.main import app

    client, _storage, _queue = upload_client
    app.dependency_overrides[get_auth_port] = lambda: _make_auth_mock(None)
    resp = _upload(client)
    assert resp.status_code == 401, resp.text


# ---------------------------------------------------------------------------
# source-duplicate-detection — Commit B: duplicate check before any byte read
# (I-DUP-2), suffix confirmation (design.md D5).
# ---------------------------------------------------------------------------


async def _seed_manual_source(conn: AsyncConnection, *, name: str) -> str:
    """Insert an active `manual` source directly and return its canonical id."""
    source_id = str(uuid.uuid4())
    source = Source(
        id=SourceId(source_id),
        org_id=OrgId(_ORG_ID),
        project_id=CollectionId(_PROJECT_ID),
        name=name,
        source_type=SourceType.MANUAL,
        config={"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"},
        created_at=datetime.now(UTC),
    )
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        await SQLASourceRepository(conn).insert(source)
    return source_id


async def test_upload_source_duplicate_conflict_detected_before_reading_bytes(
    upload_client: Any, app_conn: AsyncConnection
) -> None:
    """A conflict is detected between reading `name` and reading the file's bytes
    (I-DUP-2) — the spy `put_object` MUST see ZERO calls.
    """
    client, storage, queue = upload_client
    existing_id = await _seed_manual_source(app_conn, name="Informe.pdf")

    resp = _upload(client, name="informe.pdf")

    assert resp.status_code == 409, resp.text
    assert "application/problem+json" in resp.headers.get("content-type", "")
    body = resp.json()
    assert body["type"] == "https://mobeats.io/problems/duplicate-source-name"
    assert body["existing_source_id"] == existing_id
    assert body["existing_source_type"] == "manual"
    assert body["overwrite_available"] is True, (
        "D1b makes this real: the conflicting source is `manual` and this is the "
        "multipart endpoint, so overwrite becomes a real option here (design.md D6). "
        "Commit B hardcoded False on both call sites; this assertion tracks the "
        "documented seam becoming conditional, not a regression."
    )
    assert body["suggested_name"] == "informe.pdf (2)"

    assert storage.put_calls == [], "I-DUP-2: zero bytes may be read/written before detection"
    assert queue.calls == [], "a conflict must never enqueue a job"


async def test_upload_source_suffix_confirmation_creates_with_transformed_name(
    upload_client: Any, app_conn: AsyncConnection
) -> None:
    """Confirming the suggested suffix is a normal re-upload with the new name —
    no special server-side flag, same path as any other multipart create.
    """
    client, storage, queue = upload_client
    await _seed_manual_source(app_conn, name="Reporte Suffix")

    conflict = _upload(client, name="Reporte Suffix")
    assert conflict.status_code == 409, conflict.text
    suggested = conflict.json()["suggested_name"]
    assert suggested == "Reporte Suffix (2)"

    resubmit = _upload(client, name=suggested)
    assert resubmit.status_code == 201, resubmit.text
    body = resubmit.json()
    assert body["status"] == "queued"

    row = await _fetch_source_row(app_conn, body["source_id"])
    assert row is not None
    persisted_name = await _fetch_source_name(app_conn, body["source_id"])
    assert persisted_name == suggested
    keys = storage.keys_in(_RAW_BUCKET)
    assert any(body["source_id"] in k for k in keys)
    assert len(queue.calls) == 1


# ---------------------------------------------------------------------------
# source-duplicate-detection — Commit D1b: overwrite branch (design.md D6/D7/
# D8/D9/D10, I-DUP-1). overwrite_available becomes REAL (Commit B hardcoded it
# False on both call sites).
# ---------------------------------------------------------------------------


def _raise_upload_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bump `UPLOAD_MAX_BYTES` back up for overwrite tests.

    The `upload_client` fixture sets it to 512 bytes so `test_oversize_body_
    returns_413` (elsewhere in this file) has a small, fast-to-exceed cap. An
    overwrite request adds a 4th multipart part (`overwrite_source_id`, a
    36-char UUID) on top of `name`/`content_type`/`file` — with realistic test
    names and httpx's boundary overhead, that pushes several of these tests'
    otherwise-tiny bodies past 512 bytes for a reason that has NOTHING to do
    with what they test. Bumping the cap here isolates that from the actual
    behavior under test.
    """
    monkeypatch.setenv("UPLOAD_MAX_BYTES", "8192")
    get_settings.cache_clear()


async def test_manual_multipart_conflict_offers_overwrite_and_suffix(
    upload_client: Any, app_conn: AsyncConnection
) -> None:
    """A manual/manual conflict via multipart offers BOTH actions (design.md D6):
    overwrite (this endpoint, this type) AND suffix.
    """
    client, storage, queue = upload_client
    existing_id = await _seed_manual_source(app_conn, name="Both Actions")

    resp = _upload(client, name="Both Actions")
    assert resp.status_code == 409, resp.text
    body = resp.json()
    assert body["existing_source_id"] == existing_id
    assert body["overwrite_available"] is True
    assert body["suggested_name"] == "Both Actions (2)"
    assert storage.put_calls == [], "I-DUP-2: still zero bytes read before detection"
    assert queue.calls == []


async def test_cross_source_type_conflict_offers_suffix_only(
    upload_client: Any, app_conn: AsyncConnection
) -> None:
    """The EXISTING conflicting source is NOT `manual` (e.g. `google_drive`) —
    overwrite is never offered, even though this is the multipart endpoint
    (design.md D6/D7: overwrite is scoped to manual/manual, never cross-type;
    covers the rejection side of `overwrite-mismo-tipo-y-tier-write`).
    """
    client, storage, queue = upload_client
    name = f"Cross Type {uuid.uuid4().hex[:8]}"
    existing_id = str(uuid.uuid4())
    other_source = Source(
        id=SourceId(existing_id),
        org_id=OrgId(_ORG_ID),
        project_id=CollectionId(_PROJECT_ID),
        name=name,
        source_type=SourceType.GOOGLE_DRIVE,
        config={"type": "google_drive", "folder_id": "abc123"},
        created_at=datetime.now(UTC),
    )
    async with app_conn.begin():
        await _set_org(app_conn, _ORG_ID)
        await SQLASourceRepository(app_conn).insert(other_source)

    resp = _upload(client, name=name)
    assert resp.status_code == 409, resp.text
    body = resp.json()
    assert body["existing_source_id"] == existing_id
    assert body["existing_source_type"] == "google_drive"
    assert body["overwrite_available"] is False, (
        "the conflicting row is google_drive, not manual — overwrite must never be offered"
    )
    assert body["suggested_name"] == f"{name} (2)"
    assert storage.put_calls == []
    assert queue.calls == []


async def test_a_member_with_gestionar_fuentes_propias_can_neither_overwrite_nor_delete(
    upload_client: Any, app_conn: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A non-Admin Member holding ``gestionar_fuentes_propias`` gets 403 on the
    overwrite AND on ``DELETE /sources/{id}``, and the source stays intact.

    RENAMED AND INVERTED (admin-acceso-completo-y-shell, source-duplicate-detection
    §overwrite-mismo-tipo-y-tier-write): was
    ``test_a_member_with_gestionar_fuentes_propias_overwrites_but_cannot_delete``,
    which asserted 201 on the overwrite. The overwrite runs inside
    ``upload_source``, and the upload now demands the Admin subject, so upload,
    overwrite and delete are all the Admin's. The subject still HOLDS the key:
    without it, the 403 would not tell the new gate from the old one.

    What follows is the history of the previous version, kept because the
    reasoning about the shim still applies.

    REWRITTEN (was ``test_analyst_write_tier_can_confirm_overwrite``). THE OLD
    TEST PROVED THE TEST SHIM, NOT THE PRODUCT, on two independent counts:

    1. It rode the bare ``upload_client`` fixture, whose claims carry
       ``roles={_PROJECT_ID: "analyst"}``. ``tests/conftest.py``'s
       ``_legacy_access_profile`` translates ``analyst|qa|project_manager`` into
       a Member holding **all five** platform permissions, so the subject under
       test could not distinguish ``gestionar_fuentes_propias`` from any of the
       other four - nor a named-permission gate from the Admin-subject gate.
    2. The property its name promised - *"WRITE tier, not DELETE tier"* - stopped
       being expressible when PR2b retired the ``Action`` ladder. There are no
       tiers left to order, so "not escalated to the DELETE tier" asserts a
       relation between two things that no longer exist.

    WHAT IT ASSERTS NOW, and why it is still two calls: both routes are behind
    the same gate. The overwrite runs inside ``sources.upload_source`` (its
    ``is_overwrite`` branch) and deleting runs in ``sources.delete_source``, and
    both declare ``require_admin_subject()``. A non-Admin subject gets 403 on
    each, even holding ``gestionar_fuentes_propias``, which is reserved and has
    no effect (design D7). The two calls stay because each one pins its own
    route: asserting only one would stay green if the OTHER were reopened to
    the platform permission.

    The subject is DECLARED via ``kb_access`` rather than inherited from the
    role translation - ``_legacy_access_profile`` gives an explicit profile
    priority over the translation on purpose ("the translation exists so older
    tests keep working, not to beat a test that says what it means to prove").
    """
    from mobeats_kb.api.main import app
    from mobeats_kb.ports.identity_port import AccessProfile

    _raise_upload_cap(monkeypatch)
    client, storage, queue = upload_client
    existing_id = await _seed_manual_source(app_conn, name="Member Overwrite")

    claims = _make_claims()
    object.__setattr__(
        claims,
        "kb_access",
        AccessProfile(
            is_admin=False,
            collection_ids=(_PROJECT_ID,),
            # EXACTLY the one permission the overwrite path names. Not the five:
            # with the full set this test would be back to proving the shim.
            platform_permissions=("gestionar_fuentes_propias",),
        ),
    )
    app.dependency_overrides[get_auth_port] = lambda: _make_auth_mock(claims)

    resp = _upload(
        client,
        name="Member Overwrite",
        overwrite_source_id=existing_id,
        content=b"brand new bytes",
    )
    assert resp.status_code == 403, (
        "a Member holding gestionar_fuentes_propias must NOT be able to overwrite a "
        f"source; got {resp.status_code}: {resp.text}"
    )
    assert storage.put_calls == [], "no byte may be written for a refused overwrite"
    assert queue.calls == [], "no reingestion may be enqueued for a refused overwrite"
    assert await _fetch_source_name(app_conn, existing_id) == "Member Overwrite"

    # The SAME subject, the SAME collection, the SAME source row - refused too:
    # deletion asks for the Admin subject and no platform permission supplies it.
    delete_resp = client.delete(
        f"/collections/{_PROJECT_ID}/sources/{existing_id}",
        headers={"Authorization": "Bearer test-token"},
    )
    assert delete_resp.status_code == 403, (
        "a Member holding gestionar_fuentes_propias must NOT be able to delete a "
        f"source; got {delete_resp.status_code}: {delete_resp.text}"
    )


async def test_overwrite_does_not_insert_new_source_row(
    upload_client: Any, app_conn: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Overwrite reuses the existing row — the sources table row count for
    this name is unchanged (design.md D8, I-DUP-1: no new INSERT).
    """
    _raise_upload_cap(monkeypatch)
    client, storage, queue = upload_client
    existing_id = await _seed_manual_source(app_conn, name="No New Row")

    before = await _count_sources(app_conn)
    resp = _upload(client, name="No New Row", overwrite_source_id=existing_id, content=b"v2 bytes")
    after = await _count_sources(app_conn)

    assert resp.status_code == 201, resp.text
    assert after == before, "overwrite must not insert a new source row"
    assert resp.json()["source_id"] == existing_id


async def test_overwrite_enqueues_with_existing_source_id(
    upload_client: Any, app_conn: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The enqueued `ingest_source` payload carries the EXISTING source_id —
    the worker's re-ingestion branch keys ONLY on source_id (design.md flow)."""
    _raise_upload_cap(monkeypatch)
    client, storage, queue = upload_client
    existing_id = await _seed_manual_source(app_conn, name="Enqueue Existing Id")

    resp = _upload(
        client, name="Enqueue Existing Id", overwrite_source_id=existing_id, content=b"v2 bytes"
    )
    assert resp.status_code == 201, resp.text
    assert len(queue.calls) == 1
    assert queue.calls[0]["payload"]["source_id"] == existing_id
    assert queue.calls[0]["payload"]["source_type"] == "manual"


async def test_upload_source_overwrite_confirmation_reuses_existing_source_id(
    upload_client: Any, app_conn: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Contract test (spec multipart-upload-manual-source): confirming overwrite
    with a NEW file uploads the bytes, enqueues `ingest_source` reusing
    `source_id = S`, and inserts no new row.
    """
    _raise_upload_cap(monkeypatch)
    client, storage, queue = upload_client
    existing_id = await _seed_manual_source(app_conn, name="Contract Overwrite")
    before = await _count_sources(app_conn)

    resp = _upload(
        client,
        name="Contract Overwrite",
        overwrite_source_id=existing_id,
        filename="v2.pdf",
        content_type="application/pdf",
        content=b"%PDF-1.4 new bytes",
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["source_id"] == existing_id
    assert body["status"] == "queued"

    after = await _count_sources(app_conn)
    assert after == before

    assert len(queue.calls) == 1
    assert queue.calls[0]["payload"]["source_id"] == existing_id
    assert storage.put_calls, "the new bytes must actually be uploaded"


async def test_overwrite_same_filename_issues_no_delete_call(
    upload_client: Any, app_conn: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same filename -> the new storage_key is byte-identical to the old one
    (`build_raw_storage_key` = `{org_id}/{source_id}/{filename}`) — S3
    versioning handles the overwrite. No `delete_object` call is ever issued
    (design.md D9 — retention, no cleanup code). Uses a REAL initial upload
    (not `_seed_manual_source`, which writes no storage object) so there is an
    actual OLD object in the fake storage to prove untouched.
    """
    _raise_upload_cap(monkeypatch)
    client, storage, queue = upload_client
    name = f"Same Filename {uuid.uuid4().hex[:8]}"
    first = _upload(client, name=name, filename="report.txt", content=b"v1 bytes")
    assert first.status_code == 201, first.text
    source_id = first.json()["source_id"]
    old_keys = set(storage.keys_in(_RAW_BUCKET))
    assert len(old_keys) == 1
    old_key = next(iter(old_keys))

    resp = _upload(
        client,
        name=name,
        overwrite_source_id=source_id,
        filename="report.txt",  # SAME filename -> byte-identical key (D9)
        content=b"v2 bytes replacing v1",
    )
    assert resp.status_code == 201, resp.text
    assert storage.delete_calls == [], "D9: overwrite must NEVER call delete_object"
    new_keys = set(storage.keys_in(_RAW_BUCKET))
    assert new_keys == old_keys, "same filename -> byte-identical key, S3 just versions it"
    assert storage.objects[(_RAW_BUCKET, old_key)] == b"v2 bytes replacing v1"


async def test_overwrite_filename_change_retains_previous_raw_object(
    upload_client: Any, app_conn: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A filename change means a NEW storage_key — the OLD key's object is
    retained in the fake storage (never purged), matching design.md D9's
    "no cleanup code" decision and the PRD §4.3 golden rule. Uses a REAL
    initial upload so there is an actual OLD object to prove retained.
    """
    _raise_upload_cap(monkeypatch)
    client, storage, queue = upload_client
    name = f"Filename Change {uuid.uuid4().hex[:8]}"
    first = _upload(client, name=name, filename="original.txt", content=b"v1 bytes")
    assert first.status_code == 201, first.text
    source_id = first.json()["source_id"]
    old_keys = set(storage.keys_in(_RAW_BUCKET))
    assert len(old_keys) == 1
    old_key = next(iter(old_keys))

    resp = _upload(
        client,
        name=name,
        overwrite_source_id=source_id,
        filename="brand-new-name.txt",
        content=b"v2 bytes",
    )
    assert resp.status_code == 201, resp.text
    assert storage.delete_calls == [], "D9: overwrite must NEVER call delete_object"

    keys = storage.keys_in(_RAW_BUCKET)
    assert old_key in keys, "the OLD raw object must still exist — D9 retains it, no cleanup"
    new_row = await _fetch_source_row(app_conn, source_id)
    new_key = new_row._mapping["storage_key"]
    assert new_key != old_key
    assert new_key in keys
    assert len(keys) == 2, "both the orphaned old object and the new one must exist"


# ---------------------------------------------------------------------------
# SEV-STALE-409-CONTRACT-UNTESTED (review lens `review-reliability`, RELI-001)
#
# THE GAP THESE TESTS CLOSE: every one of D7's four fail-closed checks, and the
# D8 commit-time check, were exercised ONLY as `pytest.raises` around a direct
# call to the pure `resolve_overwrite_target` (see the block below). NOTHING
# drove a failing `overwrite_source_id` through the REAL endpoint, so the
# `StaleOverwriteConflictError` -> HTTP 409 half of the contract — the status
# code, the stable `type` URI, and the absence of an enqueue — was pinned by no
# test at all. `grep -rn "duplicate-source-conflict-stale" tests/` returned zero
# hits.
#
# WHY THAT MATTERS MORE THAN ORDINARY COVERAGE DEBT: the handler registration
# (`error_handlers.py`'s `add_exception_handler(StaleOverwriteConflictError,
# ...)`) carries `# type: ignore[arg-type]`, so mypy cannot verify it. Delete
# that line, reorder it behind the `Exception` catch-all, or rename/move the
# class, and every stale overwrite silently becomes a 500 via
# `_internal_error_handler`. The frontend discriminates strictly on the `type`
# URI, and a 500 carries `type="about:blank"` — so the user would get the
# committal "No se pudo crear la fuente" copy instead of the actionable
# refresh-and-retry copy. THE FULL BACKEND SUITE WOULD HAVE STAYED GREEN.
#
# The asymmetry is the evidence: the SIBLING handler, registered on the line
# immediately above with the same `# type: ignore`, IS covered over HTTP (see
# `test_upload_source_duplicate_conflict_detected_before_reading_bytes` above
# and `test_api_endpoints.py`'s own assertion on the duplicate-name `type`).
#
# THE `type` URI IS READ FROM THE PRODUCTION SCHEMA, never retyped here — a
# literal copy in the test would drift silently the moment the constant moves,
# which is the very failure mode being pinned.
# ---------------------------------------------------------------------------


def _stale_conflict_type() -> str:
    """The stable `type` URI, read from the PRODUCTION schema's own default."""
    from mobeats_kb.api.schemas.sources import StaleOverwriteConflictProblem

    default = StaleOverwriteConflictProblem.model_fields["type"].default
    assert isinstance(default, str)
    return default


async def test_stale_overwrite_over_http_returns_409_when_target_row_missing(
    upload_client: Any, app_conn: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D7 check 2 over HTTP: no active row matches the name at all, so the
    client's overwrite intention has nothing left to target.

    This is also the MOST LIKELY real-world stale case (RELI-002): the user
    confirmed overwrite against a name that has since become FREE. Fails
    closed — never a silent fall-through to a normal create, which would
    surprise the user with a brand-new row under the name they meant to
    replace.
    """
    _raise_upload_cap(monkeypatch)
    client, storage, queue = upload_client
    before = await _count_sources(app_conn)

    # No source with this name exists — nothing to overwrite.
    resp = _upload(
        client,
        name=f"Never Existed {uuid.uuid4().hex[:8]}",
        overwrite_source_id=str(uuid.uuid4()),
        content=b"bytes that must never be written",
    )

    assert resp.status_code == 409, resp.text
    assert "application/problem+json" in resp.headers.get("content-type", "")
    body = resp.json()
    assert body["type"] == _stale_conflict_type(), (
        "a stale overwrite MUST carry the dedicated stable type URI — the "
        "frontend discriminates on it, and a 500's about:blank would render "
        "committal copy for a request that wrote nothing"
    )
    assert body["status"] == 409
    assert body["overwrite_available"] is False

    # SECURITY (D7/I-DUP-4): the body must NOT echo the client's supplied id
    # back, nor affirm any existing_source_id — this branch runs precisely
    # because that id failed independent verification.
    assert "existing_source_id" not in body
    assert "suggested_name" not in body

    assert queue.calls == [], "a stale overwrite must NEVER enqueue an ingestion job"
    assert await _count_sources(app_conn) == before, (
        "a stale overwrite must never insert a new source row (I-DUP-4: never "
        "silently downgrade to a create)"
    )
    assert storage.put_calls == [], (
        "D7 fails closed BEFORE the row is repointed, so no byte may be written"
    )


async def test_stale_overwrite_over_http_returns_409_when_id_does_not_match_row(
    upload_client: Any, app_conn: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D7 check 4 over HTTP: the name DOES resolve to an active manual row, but
    the client-supplied id names a different one (e.g. a source the user was
    looking at in another project, or a stale id from a cached list).

    Mechanism-distinct from the test above: there `conflicting is None`, here
    `conflicting` is a real row and the ID COMPARISON is what rejects.
    """
    _raise_upload_cap(monkeypatch)
    client, storage, queue = upload_client
    name = f"Wrong Id {uuid.uuid4().hex[:8]}"
    real_id = await _seed_manual_source(app_conn, name=name)
    before = await _count_sources(app_conn)

    wrong_id = str(uuid.uuid4())
    assert wrong_id != real_id
    resp = _upload(client, name=name, overwrite_source_id=wrong_id, content=b"never written")

    assert resp.status_code == 409, resp.text
    body = resp.json()
    assert body["type"] == _stale_conflict_type()
    # The response is UNIFORM across all four D7 checks by design — it is not an
    # oracle for WHICH check tripped. Same body as the missing-row case above.
    assert body["overwrite_available"] is False
    assert "existing_source_id" not in body

    assert queue.calls == []
    assert storage.put_calls == []
    assert await _count_sources(app_conn) == before


async def test_stale_overwrite_over_http_returns_409_when_target_is_not_manual(
    upload_client: Any, app_conn: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D7 check 3 over HTTP: the id matches the authoritative row exactly, but
    that row is not `manual` — overwrite is scoped to manual/manual (D6/D7).

    A caller who forged `overwrite_source_id` from a `google_drive` row's id
    (both are visible via `GET .../sources` at the same RBAC tier) must not be
    able to repoint it through the multipart endpoint.
    """
    _raise_upload_cap(monkeypatch)
    client, storage, queue = upload_client
    name = f"Not Manual {uuid.uuid4().hex[:8]}"
    existing_id = str(uuid.uuid4())
    drive_source = Source(
        id=SourceId(existing_id),
        org_id=OrgId(_ORG_ID),
        project_id=CollectionId(_PROJECT_ID),
        name=name,
        source_type=SourceType.GOOGLE_DRIVE,
        config={"type": "google_drive", "folder_id": "abc123"},
        created_at=datetime.now(UTC),
    )
    async with app_conn.begin():
        await _set_org(app_conn, _ORG_ID)
        await SQLASourceRepository(app_conn).insert(drive_source)
    before = await _count_sources(app_conn)

    # The id is CORRECT — it names exactly the row `find_active_by_name`
    # resolved. Only the `source_type` check rejects it.
    resp = _upload(client, name=name, overwrite_source_id=existing_id, content=b"never written")

    assert resp.status_code == 409, resp.text
    assert resp.json()["type"] == _stale_conflict_type()
    assert queue.calls == []
    assert storage.put_calls == []
    assert await _count_sources(app_conn) == before


async def test_stale_overwrite_over_http_returns_409_when_id_is_not_a_uuid(
    upload_client: Any, app_conn: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D7 check 1 over HTTP: an unparseable `overwrite_source_id`.

    MUST be a 409 stale conflict, NOT a 422 — the part is read with
    `form.get(...)`, never a declared `Form(...)` field, so FastAPI's own
    validation never sees it (D7/SEV-001: this handler must be the ONLY code
    that ever resolves `request.form()`). It must also not be silently ignored
    as "no overwrite requested", which would create a second row under a name
    the client meant to replace.
    """
    _raise_upload_cap(monkeypatch)
    client, storage, queue = upload_client
    name = f"Bad Uuid {uuid.uuid4().hex[:8]}"
    await _seed_manual_source(app_conn, name=name)
    before = await _count_sources(app_conn)

    resp = _upload(
        client, name=name, overwrite_source_id="not-a-uuid-at-all", content=b"never written"
    )

    assert resp.status_code == 409, (
        f"an unparseable overwrite id must fail closed as a stale conflict, "
        f"never 422 and never a silent create — got {resp.status_code}: {resp.text}"
    )
    assert resp.json()["type"] == _stale_conflict_type()
    assert queue.calls == []
    assert storage.put_calls == []
    assert await _count_sources(app_conn) == before


async def test_stale_overwrite_over_http_logs_a_warning_with_the_storage_key(
    upload_client: Any,
    app_conn: AsyncConnection,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """SEV-OVERWRITE-UNOBSERVABLE: a failed overwrite MUST leave a record at
    WARNING or above, carrying the `storage_key`.

    Before this, the handler logged NOTHING (unlike every other non-trivial
    handler in `error_handlers.py`) and the only record of the S3 write was
    `logger.info` — and `mobeats_kb.*` INFO records are DROPPED in this process,
    since nothing under `apps/backend/src` configures a handler. So a
    five-step overwrite could fail after touching S3 and produce zero
    observable output: an operator could not answer "did this ever happen",
    could not count occurrences, and could not enumerate which keys were
    affected. `caplog` is pinned at WARNING deliberately — an INFO-level
    assertion would pass while production stayed blind.
    """
    _raise_upload_cap(monkeypatch)
    client, _storage, _queue = upload_client
    name = f"Warn Log {uuid.uuid4().hex[:8]}"
    await _seed_manual_source(app_conn, name=name)

    with caplog.at_level("WARNING"):
        resp = _upload(
            client, name=name, overwrite_source_id=str(uuid.uuid4()), content=b"never written"
        )

    assert resp.status_code == 409, resp.text
    warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert warnings, (
        "a stale overwrite conflict emitted NOTHING at WARNING or above — it is "
        "invisible in production, since mobeats_kb.* INFO is dropped in this process"
    )
    rendered = " | ".join(r.getMessage() for r in warnings)
    assert "stale overwrite" in rendered.lower(), rendered


async def test_stale_overwrite_at_d8_commit_check_returns_409_over_http(
    upload_client: Any,
    app_conn: AsyncConnection,
    app_engine_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The D8 commit-time branch over HTTP: `repoint_manual_payload` matches
    ZERO rows (a DELETE won the race after D7 validated the row).

    Mechanism-distinct from the four D7 tests above: those all reject BEFORE
    the router's second transaction opens. This one passes D7 and is rejected
    by the repoint's own `WHERE ... AND deleted_at IS NULL`. It reaches the
    SAME handler and MUST produce the same uniform 409 contract.

    The DELETE is simulated by soft-deleting the row through the production
    repository between the two checks, via a sessionmaker whose SECOND checkout
    (the repoint transaction) is preceded by that soft-delete — the same
    window scenario (g) in `test_ingest_delete_race.py` pins, asserted here for
    its HTTP-visible contract rather than its S3 side effects.
    """
    _raise_upload_cap(monkeypatch)
    from mobeats_kb.api.main import app

    client, storage, queue = upload_client
    name = f"D8 Zero Rows {uuid.uuid4().hex[:8]}"
    existing_id = await _seed_manual_source(app_conn, name=name)

    inner_sm = app.dependency_overrides[get_sessionmaker]()
    state = {"calls": 0, "fired": False}

    class _SoftDeleteBetweenChecks:
        """Soft-deletes the target as the router's FIRST (D7) transaction exits,
        so the SECOND (repoint) transaction sees zero matching rows."""

        def __call__(self) -> Any:
            state["calls"] += 1
            fire = state["calls"] == 1 and not state["fired"]
            inner = inner_sm()

            class _Ctx:
                async def __aenter__(self) -> Any:
                    return await inner.__aenter__()

                async def __aexit__(self, *exc: Any) -> Any:
                    result = await inner.__aexit__(*exc)
                    if fire:
                        state["fired"] = True
                        # A FRESH engine/connection: this runs inside the
                        # TestClient's OWN event loop (its portal thread), so
                        # touching `app_conn` here would raise "attached to a
                        # different loop".
                        eng = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
                        try:
                            async with eng.connect() as conn:
                                async with conn.begin():
                                    await _set_org(conn, _ORG_ID)
                                    await SQLASourceRepository(conn).soft_delete(
                                        existing_id, _PROJECT_ID
                                    )
                        finally:
                            await eng.dispose()
                    return result

            return _Ctx()

    # `get_sessionmaker` is a dependency that RETURNS the sessionmaker, so the
    # override must hand back the wrapper itself — not call it.
    wrapper = _SoftDeleteBetweenChecks()
    app.dependency_overrides[get_sessionmaker] = lambda: wrapper
    resp = _upload(client, name=name, overwrite_source_id=existing_id, content=b"v2 bytes")

    assert state["fired"], "the soft-delete never fired — the D8 window was not exercised"
    assert resp.status_code == 409, (
        f"the D8 zero-rows branch MUST reach the stale-conflict handler over "
        f"HTTP, not the 500 catch-all — got {resp.status_code}: {resp.text}"
    )
    body = resp.json()
    assert body["type"] == _stale_conflict_type()
    assert body["overwrite_available"] is False
    assert queue.calls == [], "the D8 branch must NOT enqueue (design.md D8)"
    assert storage.put_calls == [], (
        "repoint-first (SEV-S3-RESURRECTION): a repoint that matched zero rows "
        "must not have written any byte"
    )


# ---------------------------------------------------------------------------
# FIXD-1: the overwrite branch's put_object failure MUST compensate the
# already-committed repoint. Same shape as D12's enqueue compensation above.
# ---------------------------------------------------------------------------


async def test_overwrite_put_object_failure_after_repoint_marks_source_failed(
    upload_client: Any,
    app_conn: AsyncConnection,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """FIXD-1: `put_object` failing AFTER the repoint committed must compensate.

    THE DEFECT THIS PINS. `repoint_manual_payload` sets `storage_key`, `config`
    AND `status = 'queued'` (`source_repository.py`'s
    `_REPOINT_MANUAL_PAYLOAD_SQL`) and its transaction COMMITS. Since the
    overwrite branch was reordered to repoint -> put_object
    (SEV-S3-RESURRECTION), a `put_object` that raises leaves that committed row
    at `status='queued'` pointing at a `storage_key` whose object does not
    exist — and the enqueue-time compensation at the bottom of the handler is
    never reached, because the exception propagates before it.

    WHY THAT IS UNACCEPTABLE, in this file's OWN words: the handler docstring's
    point 8 (D12/MF-07) already states that a row stuck at `status='queued'` is
    "indistinguishable from a slow queue" and MUST be compensated in a second,
    independently committed transaction. The reordering produced exactly that
    state one statement earlier. It is worse here than on the create path in
    one specific respect: the committed repoint has ALREADY discarded the
    pointer to the previous payload, so the old version is unreachable through
    the row — and `SourceList.tsx` paints `queued` as muted/gray, i.e.
    indistinguishable from ordinary processing, forever.

    NOT the same hazard as the create path's D4 ordering, and NOT excused by
    "this branch inserts no row": D4 guards against a row whose bytes never
    landed, and a REPOINTED row whose bytes never landed is that same hazard on
    an UPDATE instead of an INSERT.

    The WARNING record must carry the `storage_key` so an operator can locate
    the inconsistency (`mobeats_kb.*` INFO is dropped in this process).
    """
    _raise_upload_cap(monkeypatch)
    client, storage, queue = upload_client
    name = f"Put Fail After Repoint {uuid.uuid4().hex[:8]}"
    existing_id = await _seed_manual_source(app_conn, name=name)

    before = await _count_sources(app_conn)
    storage._raise_on_put = True

    with caplog.at_level("WARNING"):
        resp = _upload(
            client,
            name=name,
            overwrite_source_id=existing_id,
            filename="v2.txt",
            content=b"v2 bytes that never land",
        )

    assert resp.status_code == 500, resp.text
    assert await _count_sources(app_conn) == before, "overwrite must never INSERT a row"
    assert queue.calls == [], "a failed put_object must never enqueue an ingestion job"

    row = await _fetch_source_row(app_conn, existing_id)
    assert row is not None
    assert row._mapping["status"] == "failed", (
        f"FIXD-1: the repoint committed `status='queued'` and then put_object "
        f"failed, so the row points at a storage_key whose object does not "
        f"exist. It MUST be compensated to 'failed' in a second, independently "
        f"committed transaction (the same remedy the handler docstring's point 8 "
        f"already prescribes for the enqueue path) — got "
        f"{row._mapping['status']!r}, which is indistinguishable from a slow "
        f"queue and stays that way forever"
    )

    records = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert records, "a repointed row whose bytes never landed emitted nothing at WARNING+"
    rendered = " | ".join(r.getMessage() for r in records)
    assert row._mapping["storage_key"] in rendered, (
        f"the WARNING/ERROR record must carry the storage_key so an operator can "
        f"find the inconsistent object; got: {rendered}"
    )


# ---------------------------------------------------------------------------
# source-duplicate-detection — Commit D1a: resolve_overwrite_target fail-closed
# validation (design.md D7). Pure function — no I/O, no HTTP call, no fixture.
# The HTTP-level half of this same contract is pinned by the
# `test_stale_overwrite_over_http_*` block above (SEV-STALE-409-CONTRACT-
# UNTESTED): these prove the CHECKS, those prove the RESPONSE.
# ---------------------------------------------------------------------------


def test_overwrite_stale_conflict_when_id_not_canonical_uuid() -> None:
    """A non-UUID `overwrite_source_id` fails closed — never silently ignored
    or treated as "no overwrite requested" (I-DUP-4: never trust the raw
    client-supplied id).
    """
    from mobeats_kb.application.services.source_naming import (
        StaleOverwriteConflictError,
        resolve_overwrite_target,
    )
    from mobeats_kb.ports.source_repository_port import ActiveSourceRef

    conflicting = ActiveSourceRef(
        id=str(uuid.uuid4()), name="Informe", source_type="manual", status="completed"
    )
    with pytest.raises(StaleOverwriteConflictError):
        resolve_overwrite_target(conflicting, "not-a-uuid-at-all")


def test_overwrite_stale_conflict_when_source_id_from_other_project() -> None:
    """A syntactically valid UUID that does NOT match the authoritative row's
    id (e.g. it names a source in a different project) fails closed — the
    comparison is against the ROW `find_active_by_name` returned, scoped to
    THIS project, never against an independently-parsed id alone.
    """
    from mobeats_kb.application.services.source_naming import (
        StaleOverwriteConflictError,
        resolve_overwrite_target,
    )
    from mobeats_kb.ports.source_repository_port import ActiveSourceRef

    conflicting = ActiveSourceRef(
        id=str(uuid.uuid4()), name="Informe", source_type="manual", status="completed"
    )
    other_project_source_id = str(uuid.uuid4())  # syntactically valid, but the WRONG row
    with pytest.raises(StaleOverwriteConflictError):
        resolve_overwrite_target(conflicting, other_project_source_id)


def test_overwrite_stale_conflict_when_target_not_manual_type() -> None:
    """The authoritative row exists and the id matches, but its `source_type`
    is not `manual` — overwrite is scoped exclusively to manual/manual
    (design.md D6/D7), so this fails closed even on an id match.
    """
    from mobeats_kb.application.services.source_naming import (
        StaleOverwriteConflictError,
        resolve_overwrite_target,
    )
    from mobeats_kb.ports.source_repository_port import ActiveSourceRef

    matching_id = str(uuid.uuid4())
    conflicting = ActiveSourceRef(
        id=matching_id, name="Informe", source_type="google_drive", status="completed"
    )
    with pytest.raises(StaleOverwriteConflictError):
        resolve_overwrite_target(conflicting, matching_id)


def test_overwrite_stale_conflict_when_target_row_missing() -> None:
    """No active row matches the name at all (`conflicting is None`) — the
    client's overwrite intention has nothing left to target. MUST fail closed,
    never silently fall back to a normal create (the prompt's explicit
    invariant: no silent proceed on any D7 check failure).
    """
    from mobeats_kb.application.services.source_naming import (
        StaleOverwriteConflictError,
        resolve_overwrite_target,
    )

    with pytest.raises(StaleOverwriteConflictError):
        resolve_overwrite_target(None, str(uuid.uuid4()))


def test_overwrite_resolves_to_the_rows_canonical_id_on_success() -> None:
    """A valid match returns the ROW's id (never re-derived from the client
    string) — I-DUP-4: everything downstream must anchor on the row's id.
    """
    from mobeats_kb.application.services.source_naming import resolve_overwrite_target
    from mobeats_kb.ports.source_repository_port import ActiveSourceRef

    canonical_id = str(uuid.uuid4())
    conflicting = ActiveSourceRef(
        id=canonical_id, name="Informe", source_type="manual", status="completed"
    )
    # A non-canonical alias of the SAME id (upper-case, no hyphens) must still
    # resolve — uuid.UUID() canonicalizes it before comparison — but the
    # RETURNED value is always the row's own canonical string, never the alias.
    alias = canonical_id.replace("-", "").upper()
    resolved = resolve_overwrite_target(conflicting, alias)
    assert resolved == canonical_id


# ---------------------------------------------------------------------------
# drive-sync 2.29: la subida manual NO se rompe en una collection vinculada
# ---------------------------------------------------------------------------


async def test_manual_upload_still_works_in_a_drive_linked_collection(
    upload_client: Any, app_conn: AsyncConnection
) -> None:
    """spec `drive-sync` §el-sync-opera-solo-sobre-fuentes-de-origen-drive.

    ES UNA GUARDA, NO UN DRIVER, y queda declarado: no tuvo ciclo RED porque el
    motor de sync vive aguas arriba de este endpoint y no lo toca. Justamente por
    eso hace falta el test — la afirmacion "la subida manual sigue funcionando en
    una collection vinculada" no la verifica ningun test del motor, y el unico
    lugar donde puede fallar es este camino HTTP.

    Las cuatro columnas de Drive en `collections` son ADITIVAS (D13): "sin
    vincular", "vinculado legacy" y "vinculada y activa" son los tres estados
    validos de la misma tabla, y ninguno es una precondicion del alta manual.
    """
    linked = {
        "drive_id": "0AFdriveManual",
        "drive_folder_id": "folder-vinculada",
        "drive_sync_state": "activa",
    }
    async with app_conn.begin():
        await _set_org(app_conn, _ORG_ID)
        await app_conn.execute(
            sa.text(
                "UPDATE collections SET drive_link = :l, drive_id = :d, "
                "drive_folder_id = :f, drive_link_verified_at = now(), "
                "drive_sync_state = :s WHERE id = CAST(:c AS uuid)"
            ),
            {
                "l": "https://drive.google.com/drive/folders/folder-vinculada",
                "d": linked["drive_id"],
                "f": linked["drive_folder_id"],
                "s": linked["drive_sync_state"],
                "c": _PROJECT_ID,
            },
        )

    try:
        client, storage, queue = upload_client
        resp = _upload(client, filename="subida-a-mano.txt")

        assert resp.status_code == 201, resp.text
        body = resp.json()
        row = await _fetch_source_row(app_conn, body["source_id"])
        assert row is not None
        assert row._mapping["status"] == "queued"
        assert len(queue.calls) == 1
        assert queue.calls[0]["payload"]["source_type"] == "manual"
        assert storage.keys_in(_RAW_BUCKET), "los bytes crudos aterrizaron igual"
    finally:
        # El estado vinculado es de este test y no del modulo: dejarlo puesto
        # haria que el orden de ejecucion decidiera con que fixture corre el
        # siguiente, que es la clase de acoplamiento que despues nadie encuentra.
        async with app_conn.begin():
            await _set_org(app_conn, _ORG_ID)
            await app_conn.execute(
                sa.text(
                    "UPDATE collections SET drive_link = NULL, drive_id = NULL, "
                    "drive_folder_id = NULL, drive_link_verified_at = NULL, "
                    "drive_sync_state = NULL WHERE id = CAST(:c AS uuid)"
                ),
                {"c": _PROJECT_ID},
            )
