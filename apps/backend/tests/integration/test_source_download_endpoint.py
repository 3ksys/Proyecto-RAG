"""Integration tests: GET /sources/{source_id}/download (B4, unit 4.6).

Real Postgres (RLS on, the ``mobeats_app`` role) and a real MinIO. The two doubles that remain
are the rate limiter (always allowing, so the limit does not interfere) and a spy around the
REAL storage adapter that records which operations the route asked for.

Spec: ``source-download`` (all requirements) and ``api-endpoints
§get-sources-download-esta-fuera-de-la-superficie-de-gestion-de-fuentes``. Design D16-D21.

A DENIAL TEST IS ONLY WORTH ITS POSITIVE CONTROL
------------------------------------------------
"404 for the stranger" passes with a route that answers 404 to everybody. Every denial here sits
next to the same request made by someone granted, in the same test, asserting that the file
really arrives byte for byte.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import get_auth_port, get_rate_limiter, get_storage_port
from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.rate_limit_port import RateLimitDecision, RateLimitPort
from mobeats_kb.ports.storage_port import StoragePort, StorageUnavailableError, StoredObject
from tests.conftest import make_auth_override, make_claims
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

_ORG = str(uuid.uuid4())
_OTHER_ORG = str(uuid.uuid4())
_AREA = str(uuid.uuid4())
_COL_PUBLICO = str(uuid.uuid4())
_COL_RESTRINGIDO = str(uuid.uuid4())
_COL_CONFIDENCIAL = str(uuid.uuid4())
_COL_OTHER_ORG = str(uuid.uuid4())
_RAW_BUCKET = get_settings().storage_bucket_raw
_BEARER = {"Authorization": "Bearer test-token"}
_PDF = "application/pdf"

_ALL_THREE = (_COL_PUBLICO, _COL_RESTRINGIDO, _COL_CONFIDENCIAL)


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------


async def _seed_tenants(owner_url: str) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            for org, name in ((_ORG, "Org Download"), (_OTHER_ORG, "Other Org")):
                await conn.execute(
                    sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
                )
                await conn.execute(
                    sa.text(
                        "INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"
                    ),
                    {"id": org, "n": name},
                )
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG}
            )
            await conn.execute(
                sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, 'Comercial')"),
                {"id": _AREA, "o": _ORG},
            )
            for col, sensitivity in (
                (_COL_PUBLICO, "publico_interno"),
                (_COL_RESTRINGIDO, "restringido"),
                (_COL_CONFIDENCIAL, "confidencial"),
            ):
                await conn.execute(
                    sa.text(
                        "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
                        "VALUES (:id, :o, :n, :a, :s)"
                    ),
                    {"id": col, "o": _ORG, "n": f"col-{sensitivity}", "a": _AREA, "s": sensitivity},
                )
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _OTHER_ORG}
            )
            await conn.execute(
                sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :o, 'other')"),
                {"id": _COL_OTHER_ORG, "o": _OTHER_ORG},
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
        asyncio.run(_seed_tenants(owner_url))
        yield endpoint


@pytest.fixture(scope="module")
def owner_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.owner_url()


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


async def _insert_source(
    owner_url: str,
    *,
    org: str = _ORG,
    collection: str,
    storage_key: str | None,
    filename: str | None = None,
    content_type: str | None = _PDF,
    deleted: bool = False,
    source_id: str | None = None,
) -> str:
    sid = source_id or str(uuid.uuid4())
    config: dict[str, Any] = {"type": "manual"}
    if filename is not None:
        config["filename"] = filename
    if content_type is not None:
        config["content_type"] = content_type
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type, config, "
                    "status, storage_key, deleted_at) "
                    "VALUES (:id, :org, :col, 'Documento', 'manual', CAST(:cfg AS jsonb), "
                    "'completed', :sk, CASE WHEN :deleted THEN now() END)"
                ),
                {
                    "id": sid,
                    "org": org,
                    "col": collection,
                    "cfg": json.dumps(config),
                    "sk": storage_key,
                    "deleted": deleted,
                },
            )
    finally:
        await engine.dispose()
    return sid


# ---------------------------------------------------------------------------
# Storage (REAL MinIO) and the doubles around it
# ---------------------------------------------------------------------------


class _SpyStorage(StoragePort):
    """The real S3 adapter, recording what the route asked of it."""

    def __init__(self, real: S3StorageAdapter) -> None:
        self._real = real
        self.open_calls: list[str] = []
        self.get_calls: list[str] = []
        self.open_error: Exception | None = None

    async def put_object(
        self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        await self._real.put_object(bucket, key, data, content_type)

    async def get_object(self, bucket: str, key: str) -> bytes:
        self.get_calls.append(key)
        return await self._real.get_object(bucket, key)

    async def delete_object(self, bucket: str, key: str) -> None:
        await self._real.delete_object(bucket, key)

    async def open_object(self, bucket: str, key: str) -> StoredObject:
        self.open_calls.append(key)
        if self.open_error is not None:
            raise self.open_error
        return await self._real.open_object(bucket, key)


class _AllowAll(RateLimitPort):
    async def hit(
        self, *, scope: str, org_id: str, subject_id: str, windows: Any
    ) -> RateLimitDecision:
        return RateLimitDecision(allowed=True, retry_after_s=0)


class _Env:
    """One test's wiring: the app, the spy storage and the helpers that seed both stores."""

    def __init__(self, app: Any, storage: _SpyStorage, owner_url: str, engine_url: str) -> None:
        self.app = app
        self.storage = storage
        self.owner_url = owner_url
        self.engine_url = engine_url
        self.client = TestClient(app, raise_server_exceptions=False)
        self.as_user()

    def as_user(
        self,
        *,
        collections: tuple[str, ...] = _ALL_THREE,
        sub: str = "user-1",
        org: str = _ORG,
        role: str = "viewer",
    ) -> None:
        claims = make_claims(org, collections, sub=sub, roles=dict.fromkeys(collections, role))
        self.app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)

    async def seed(
        self,
        *,
        collection: str = _COL_PUBLICO,
        name: str = "informe.pdf",
        body: bytes | None = None,
        content_type: str | None = _PDF,
        deleted: bool = False,
        org: str = _ORG,
        put: bool = True,
    ) -> tuple[str, bytes]:
        sid = str(uuid.uuid4())
        key = f"{org}/{sid}/{name}"
        payload = body if body is not None else os.urandom(1024)
        if put:
            await self.storage.put_object(_RAW_BUCKET, key, payload, content_type or _PDF)
        await _insert_source(
            self.owner_url,
            org=org,
            collection=collection,
            storage_key=key,
            content_type=content_type,
            deleted=deleted,
            source_id=sid,
        )
        return sid, payload

    def get(self, source_id: str, *, headers: dict[str, str] | None = None, **kwargs: Any) -> Any:
        return self.client.get(
            f"/sources/{source_id}/download", headers={**_BEARER, **(headers or {})}, **kwargs
        )


@pytest.fixture
def env(minio_container: dict, owner_url: str, app_engine_url: str) -> Iterator[_Env]:
    from mobeats_kb.api.main import app

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    storage = _SpyStorage(
        S3StorageAdapter(
            endpoint_url=minio_container["endpoint_url"],
            access_key=minio_container["access_key"],
            secret_key=minio_container["secret_key"],
            region="us-east-1",
            bucket_raw=_RAW_BUCKET,
        )
    )
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    app.dependency_overrides[get_storage_port] = lambda: storage
    app.dependency_overrides[get_rate_limiter] = lambda: _AllowAll()
    try:
        yield _Env(app, storage, owner_url, app_engine_url)
    finally:
        app.dependency_overrides.pop(get_sessionmaker, None)
        app.dependency_overrides.pop(get_storage_port, None)
        app.dependency_overrides.pop(get_rate_limiter, None)
        app.dependency_overrides.pop(get_auth_port, None)
        asyncio.run(engine.dispose())


class _RootCapture(logging.Handler):
    """The REAL root logger (never ``caplog``: a ``.info`` -> ``.debug`` mutant must not survive)."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)

    def audit_lines(self) -> list[str]:
        return [
            r.getMessage() for r in self.records if r.getMessage().startswith("source_downloaded")
        ]


@pytest.fixture
def root_capture() -> Iterator[_RootCapture]:
    handler = _RootCapture()
    root = logging.getLogger()
    previous = root.level
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    try:
        yield handler
    finally:
        root.removeHandler(handler)
        root.setLevel(previous)


# ---------------------------------------------------------------------------
# 200: the raw object, byte for byte, for every granted sensitivity
# ---------------------------------------------------------------------------


async def test_download_returns_the_raw_object_for_every_granted_sensitivity(env: _Env) -> None:
    sources = {}
    for collection in _ALL_THREE:
        # 200 KiB: more than three 64 KiB blocks, so the body really crosses block boundaries.
        sources[collection] = await env.seed(collection=collection, body=os.urandom(200 * 1024))

    for collection, (sid, payload) in sources.items():
        resp = env.get(sid)
        assert resp.status_code == 200, (collection, resp.text)
        assert resp.content == payload
        assert resp.headers["content-length"] == str(len(payload))
        assert resp.headers["content-disposition"].startswith("attachment;")
        assert resp.headers["x-content-type-options"] == "nosniff"

    # Control: without the grant of the restricted folder, THAT one is refused and the other two
    # still download: the 200 above is the grant at work, not a route open to everybody.
    env.as_user(collections=(_COL_PUBLICO, _COL_CONFIDENCIAL))
    assert env.get(sources[_COL_RESTRINGIDO][0]).status_code == 404
    assert env.get(sources[_COL_PUBLICO][0]).status_code == 200
    assert env.get(sources[_COL_CONFIDENCIAL][0]).status_code == 200


# ---------------------------------------------------------------------------
# 404: one response for every cause
# ---------------------------------------------------------------------------


async def test_every_download_denial_is_the_same_404(env: _Env) -> None:
    live, payload = await env.seed(collection=_COL_PUBLICO)
    not_granted, _ = await env.seed(collection=_COL_RESTRINGIDO)
    deleted, _ = await env.seed(collection=_COL_PUBLICO, deleted=True)
    other_org, _ = await env.seed(collection=_COL_OTHER_ORG, org=_OTHER_ORG)
    revoked, _ = await env.seed(collection=_COL_PUBLICO)
    missing_object, _ = await env.seed(collection=_COL_PUBLICO, put=False)

    env.as_user(collections=(_COL_PUBLICO,))

    # The 200 FIRST: the grant being revoked below must change a 200 into the 404.
    assert env.get(revoked).status_code == 200
    # Control: a granted, live source really downloads.
    control = env.get(live)
    assert control.status_code == 200 and control.content == payload

    causes: dict[str, tuple[str, Callable[[], None]]] = {
        "not-a-uuid": ("no-es-uuid", lambda: None),
        "unknown-id": (str(uuid.uuid4()), lambda: None),
        "other-org": (other_org, lambda: None),
        "deleted": (deleted, lambda: None),
        "collection-not-granted": (not_granted, lambda: None),
        "grant-revoked": (revoked, lambda: env.as_user(collections=())),
        "raw-object-missing": (missing_object, lambda: None),
    }

    seen: dict[str, tuple[int, bytes, tuple[tuple[str, str], ...]]] = {}
    for cause, (source_id, before) in causes.items():
        before()
        resp = env.get(source_id)
        body = resp.content.replace(f"/sources/{source_id}/download".encode(), b"<instance>")
        headers = tuple(
            sorted((k, v) for k, v in resp.headers.items() if k.lower() != "content-length")
        )
        seen[cause] = (resp.status_code, body, headers)
        if cause == "grant-revoked":
            env.as_user(collections=(_COL_PUBLICO,))

    assert set(seen) == set(causes) and len(seen) == 7
    assert {status for status, _b, _h in seen.values()} == {404}, seen.keys()
    assert len({b for _s, b, _h in seen.values()}) == 1, "the 404 bodies differ between causes"
    assert len({h for _s, _b, h in seen.values()}) == 1, "the 404 headers differ between causes"
    body = json.loads(next(iter(seen.values()))[1])
    assert set(body) == {"type", "title", "status", "detail", "instance"}

    # A 404 caused by the missing object must not have asked storage BEFORE authorizing: the
    # denied causes that are decided in the database never reach storage at all.
    asked = set(env.storage.open_calls)
    for cause_source in (deleted, not_granted, other_org):
        assert not any(cause_source in key for key in asked), cause_source


# ---------------------------------------------------------------------------
# Grants, not the selected scope
# ---------------------------------------------------------------------------


async def test_download_uses_full_grants_not_the_selected_scope(env: _Env) -> None:
    from mobeats_kb.api.main import app

    source_a, _ = await env.seed(collection=_COL_PUBLICO)
    source_b, payload_b = await env.seed(collection=_COL_RESTRINGIDO)

    # The user holds A and B. Whatever a conversation selected (say, only A) is not an input of
    # this route: B downloads.
    env.as_user(collections=(_COL_PUBLICO, _COL_RESTRINGIDO))
    resp = env.get(source_b)
    assert resp.status_code == 200 and resp.content == payload_b

    # Structural: the route reads no scope. No scope dependency, no scope/conversation parameter.
    route = next(r for r in app.routes if getattr(r, "path", "") == "/sources/{source_id}/download")
    names = {p.name for p in route.dependant.query_params} | {
        p.name for p in route.dependant.path_params
    }
    assert names == {"source_id"}
    stack = list(route.dependant.dependencies)
    qualnames: set[str] = set()
    while stack:
        dep = stack.pop()
        qualnames.add(getattr(getattr(dep, "call", None), "__qualname__", ""))
        stack.extend(dep.dependencies)
    assert not any("scope" in q.lower() or "conversation" in q.lower() for q in qualnames), (
        qualnames
    )

    # Control: a user with A only is refused B (the grants are what decides).
    env.as_user(collections=(_COL_PUBLICO,))
    assert env.get(source_b).status_code == 404
    assert env.get(source_a).status_code == 200


async def test_shared_conversation_reader_downloads_with_own_grants(env: _Env) -> None:
    """The link of a shared answer carries only a ``source_id``; the reader's OWN grants decide."""
    source_id, payload = await env.seed(collection=_COL_CONFIDENCIAL)

    env.as_user(collections=(_COL_PUBLICO,), sub="reader-without-grant")
    assert env.get(source_id).status_code == 404

    env.as_user(collections=(_COL_CONFIDENCIAL,), sub="reader-with-grant")
    resp = env.get(source_id)
    assert resp.status_code == 200 and resp.content == payload


async def test_a_member_with_the_grant_downloads_outside_the_admin_sources_surface(
    env: _Env,
) -> None:
    from mobeats_kb.api.main import app
    from tests.unit.test_sources_routes_require_admin_subject import (
        find_offenders,
        surface_routes,
    )

    source_id, payload = await env.seed(collection=_COL_PUBLICO)

    # `viewer` translates to a Member with the content set and ZERO platform permissions: no
    # Admin, no named permission. It downloads.
    env.as_user(collections=(_COL_PUBLICO,), role="viewer")
    resp = env.get(source_id)
    assert resp.status_code == 200 and resp.content == payload

    # And the guard of the Admin-only surface neither includes this route nor reports it.
    surface = surface_routes(app)
    assert len(surface) >= 7, "anti-vacuity: the guard must see the sources surface"
    assert "/sources/{source_id}/download" not in {path for _m, path, _f in surface}
    assert find_offenders(app) == []

    # Control: the SAME member is refused by the Admin-only sources surface.
    refused = env.client.delete(f"/collections/{_COL_PUBLICO}/sources/{source_id}", headers=_BEARER)
    assert refused.status_code == 403


# ---------------------------------------------------------------------------
# Delivery
# ---------------------------------------------------------------------------


async def test_download_streams_and_never_redirects(env: _Env) -> None:
    sid, payload = await env.seed(collection=_COL_PUBLICO, body=os.urandom(200 * 1024))

    resp = env.get(sid, follow_redirects=False)

    assert resp.status_code == 200
    assert not (300 <= resp.status_code < 400)
    assert "location" not in {k.lower() for k in resp.headers}
    assert not any(
        "x-amz" in k.lower() or "signature" in v.lower() for k, v in resp.headers.items()
    )
    assert resp.content == payload
    # Streamed through open_object, never read whole into memory.
    assert env.storage.open_calls and env.storage.get_calls == []


class _ControlledAsgi:
    """Drive the ASGI app by hand so a response can be held MID-BODY.

    ``TestClient`` and ``httpx.ASGITransport`` run the app to completion before returning, so
    neither can show a request that is still streaming while another one is served.
    """

    def __init__(self, app: Any) -> None:
        self._app = app

    async def get(
        self,
        source_id: str,
        *,
        before_body: Callable[[int], Any] | None = None,
        spec_version: str = "2.4",
    ) -> tuple[int, bytes]:
        path = f"/sources/{source_id}/download"
        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": spec_version},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "root_path": "",
            "headers": [(b"host", b"testserver"), (b"authorization", b"Bearer test-token")],
            "client": ("127.0.0.1", 50000),
            "server": ("testserver", 80),
        }
        status = 0
        body = bytearray()
        body_messages = 0

        async def receive() -> dict[str, Any]:
            await asyncio.Event().wait()  # no more request body, and no disconnect
            return {"type": "http.disconnect"}

        async def send(message: dict[str, Any]) -> None:
            nonlocal status, body_messages
            if message["type"] == "http.response.start":
                status = message["status"]
            elif message["type"] == "http.response.body":
                if before_body is not None:
                    await before_body(body_messages)
                body_messages += 1
                body.extend(message.get("body", b""))

        await self._app(scope, receive, send)
        return status, bytes(body)


async def test_download_releases_the_pool_connection_before_streaming(
    minio_container: dict, owner_url: str, app_engine_url: str
) -> None:
    from mobeats_kb.api.main import app

    # ONE connection in the pool and no overflow: while the first download is held mid-body,
    # any request that needs the database can only be served if the first gave its connection
    # back before it started to stream.
    engine = create_async_engine(
        app_engine_url, pool_size=1, max_overflow=0, pool_timeout=3, pool_pre_ping=False
    )
    sm = async_sessionmaker(engine, expire_on_commit=False)
    storage = _SpyStorage(
        S3StorageAdapter(
            endpoint_url=minio_container["endpoint_url"],
            access_key=minio_container["access_key"],
            secret_key=minio_container["secret_key"],
            region="us-east-1",
            bucket_raw=_RAW_BUCKET,
        )
    )
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    app.dependency_overrides[get_storage_port] = lambda: storage
    app.dependency_overrides[get_rate_limiter] = lambda: _AllowAll()
    claims = make_claims(_ORG, _ALL_THREE, roles=dict.fromkeys(_ALL_THREE, "viewer"))
    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
    try:
        environment = _Env(app, storage, owner_url, app_engine_url)
        big, big_payload = await environment.seed(
            collection=_COL_PUBLICO, body=os.urandom(300 * 1024)
        )
        small, small_payload = await environment.seed(collection=_COL_PUBLICO, body=b"tiny")

        driver = _ControlledAsgi(app)
        held = asyncio.Event()
        release = asyncio.Event()

        async def hold_after_the_first_block(index: int) -> None:
            if index == 1:  # the second body message: the first block is already out
                held.set()
                await release.wait()

        first = asyncio.create_task(driver.get(big, before_body=hold_after_the_first_block))
        await asyncio.wait_for(held.wait(), timeout=20)

        # The first response is suspended MID-BODY. The second needs the database.
        second_status, second_body = await asyncio.wait_for(driver.get(small), timeout=15)
        assert (second_status, second_body) == (200, small_payload)
        assert not release.is_set() and not first.done(), (
            "the first download must still be streaming"
        )

        release.set()
        first_status, first_body = await asyncio.wait_for(first, timeout=30)
        assert (first_status, first_body) == (200, big_payload)
    finally:
        app.dependency_overrides.pop(get_sessionmaker, None)
        app.dependency_overrides.pop(get_storage_port, None)
        app.dependency_overrides.pop(get_rate_limiter, None)
        app.dependency_overrides.pop(get_auth_port, None)
        await engine.dispose()


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------


async def test_download_audit_line_is_emitted_at_stream_end_without_name_or_path(
    env: _Env, root_capture: _RootCapture
) -> None:
    secret_name = "Contrato-Confidencial-ACME.pdf"
    complete_id, payload = await env.seed(
        collection=_COL_CONFIDENCIAL, name=secret_name, body=os.urandom(150 * 1024)
    )
    aborted_id, _ = await env.seed(
        collection=_COL_CONFIDENCIAL, name=secret_name, body=os.urandom(300 * 1024)
    )

    # 1) A download that completes.
    assert env.get(complete_id).status_code == 200

    # 2) A download the client abandons after the first block (a send that fails = disconnect).
    driver = _ControlledAsgi(env.app)

    async def drop_after_one_block(index: int) -> None:
        if index == 1:
            raise OSError("client went away")

    with pytest.raises(Exception):  # noqa: B017,PT011 - Starlette re-raises as ClientDisconnect
        await driver.get(aborted_id, before_body=drop_after_one_block)

    lines = root_capture.audit_lines()
    assert len(lines) == 2, lines
    complete, aborted = lines
    assert "outcome=complete" in complete and f"bytes={len(payload)}" in complete
    assert "outcome=aborted" in aborted
    assert f"source_id={complete_id}" in complete and f"source_id={aborted_id}" in aborted
    assert f"org_id={_ORG}" in complete and "actor_id=user-1" in complete
    assert f"collection_id={_COL_CONFIDENCIAL}" in complete

    for line in lines:
        for forbidden in (
            secret_name,
            "Contrato",
            "ACME",
            ".pdf",
            _RAW_BUCKET,
            "confidencial",
            "/",
        ):
            assert forbidden not in line.replace(_ORG, "").replace(_COL_CONFIDENCIAL, "").replace(
                complete_id, ""
            ).replace(aborted_id, ""), (forbidden, line)

    # The line was written by the dedicated audit logger.
    assert {
        r.name for r in root_capture.records if r.getMessage().startswith("source_downloaded")
    } == {"mobeats_kb.audit"}


# ---------------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------------


async def test_cors_exposes_content_disposition(env: _Env) -> None:
    sid, _ = await env.seed(collection=_COL_PUBLICO, name="Límite de crédito.pdf")
    origin = get_settings().frontend_origin

    resp = env.get(sid, headers={"Origin": origin})

    assert resp.status_code == 200
    exposed = {h.strip().lower() for h in resp.headers["access-control-expose-headers"].split(",")}
    assert "content-disposition" in exposed
    # The 429 toast ("en N segundos") reads `Retry-After` cross-origin; a browser hides it
    # unless it is exposed (verify W2).
    assert "retry-after" in exposed
    assert resp.headers["access-control-allow-origin"] == origin
    assert (
        "filename*=UTF-8''L%C3%ADmite%20de%20cr%C3%A9dito.pdf"
        in resp.headers["content-disposition"]
    )

    # The denial carries the CORS headers too: without them the browser would report an opaque
    # CORS error instead of the 404 (and the frontend could not show its message).
    denied = env.get(str(uuid.uuid4()), headers={"Origin": origin})
    assert denied.status_code == 404
    assert denied.headers["access-control-allow-origin"] == origin


# ---------------------------------------------------------------------------
# Storage unavailable after the authorization (verify W1)
# ---------------------------------------------------------------------------


async def test_download_storage_unavailable_is_a_generic_503_with_cors(env: _Env) -> None:
    sid, payload = await env.seed(collection=_COL_PUBLICO, name="Contrato-ACME.pdf")
    origin = get_settings().frontend_origin
    env.storage.open_error = StorageUnavailableError(f"connect failed to {_RAW_BUCKET}/{sid}")

    resp = env.get(sid, headers={"Origin": origin})

    assert resp.status_code == 503, resp.text
    assert "application/problem+json" in resp.headers["content-type"]
    for leak in ("Contrato", "ACME", _RAW_BUCKET, sid, _ORG, "connect failed"):
        assert leak not in resp.text.replace(f"/sources/{sid}/download", ""), leak
    assert "content-disposition" not in resp.headers
    # Without CORS headers the browser would show an opaque CORS error, not the 503.
    assert resp.headers["access-control-allow-origin"] == origin

    # Control: storage back, the same authorized request downloads the object.
    env.storage.open_error = None
    ok = env.get(sid)
    assert ok.status_code == 200 and ok.content == payload
