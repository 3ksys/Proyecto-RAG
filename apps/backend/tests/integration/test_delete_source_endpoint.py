"""Integration tests: DELETE /collections/{collection_id}/sources/{source_id}
(web-source-upload-and-delete).

Real Postgres (module-scoped pg_container, same pattern as
test_upload_source_endpoint.py) + recording fakes for search/storage injected
via app.dependency_overrides (MF-12 — a shared mock sessionmaker cannot prove
"chunks soft-deleted, index purged, bucket empty" ordering; these fixtures can).

Covers design.md D6 (ordering: DB txn -> OpenSearch -> S3, idempotent repeat
DELETE re-runs both purges), D13 (a post-commit purge failure surfaces as a
non-2xx, never a silent 204), MF-01 (there is NO sources.filename column — the
legacy fallback key is derived from config->>'filename', RAW/unsanitized),
delete-source-action-delete-tier (Action.DELETE, first router use — WRITE-only
roles are refused), CF-2 (a lock-timeout maps to 409, distinct from D13's 500).

CF-2's real cross-connection lock contention is proven at the repository level
in tests/integration/test_source_repository.py
(test_soft_delete_raises_lock_timeout_under_real_contention) — the endpoint
test here proves only the router's exception-to-409 WIRING via a targeted
monkeypatch of SQLASourceRepository.soft_delete, deliberately not re-deriving
genuine concurrency through TestClient's threading model a second time.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncConnection, async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_search_adapter,
    get_storage_port,
)
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import DEFAULT_INDEX
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.search_port import SearchPort
from mobeats_kb.ports.storage_port import StoragePort, StoredObject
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

_ORG_ID = str(uuid.uuid4())
_PROJECT_ID = str(uuid.uuid4())
_RAW_BUCKET = get_settings().storage_bucket_raw  # SAME symbol the router imports (MF-05)

_BEARER = {"Authorization": "Bearer test-token"}


async def _seed_tenant(owner_url: str) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": _ORG_ID, "n": "Org Delete"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": _PROJECT_ID, "org": _ORG_ID, "n": "Project Delete"},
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


async def _seed_source(
    conn: AsyncConnection,
    *,
    source_id: str,
    name: str = "Doc",
    source_type: str = "manual",
    storage_key: str | None,
    filename: str | None = None,
    status: str = "completed",
) -> None:
    config: dict[str, Any] = {"type": source_type}
    if filename is not None:
        config["filename"] = filename
        config["content_type"] = "application/pdf"
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        await conn.execute(
            sa.text(
                "INSERT INTO sources "
                "(id, org_id, collection_id, name, source_type, config, status, storage_key) "
                "VALUES (:id, :org, :proj, :name, :stype, CAST(:config AS jsonb), :status, :sk)"
            ),
            {
                "id": source_id,
                "org": _ORG_ID,
                "proj": _PROJECT_ID,
                "name": name,
                "stype": source_type,
                "config": json.dumps(config),
                "status": status,
                "sk": storage_key,
            },
        )


async def _seed_active_chunk(conn: AsyncConnection, *, chunk_id: str, source_id: str) -> None:
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        await conn.execute(
            sa.text(
                "INSERT INTO chunks "
                "(id, org_id, collection_id, source_id, text, source_type, chunk_index) "
                "VALUES (:id, :org, :proj, :src, :text, :stype, 0)"
            ),
            {
                "id": chunk_id,
                "org": _ORG_ID,
                "proj": _PROJECT_ID,
                "src": source_id,
                "text": "chunk text",
                "stype": "manual",
            },
        )


async def _fetch_source(conn: AsyncConnection, source_id: str) -> Any:
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        return (
            await conn.execute(
                sa.text("SELECT deleted_at FROM sources WHERE id = :id"), {"id": source_id}
            )
        ).fetchone()


async def _count_active_chunks(conn: AsyncConnection, source_id: str) -> int:
    async with conn.begin():
        await _set_org(conn, _ORG_ID)
        return (
            await conn.execute(
                sa.text("SELECT count(*) FROM chunks WHERE source_id = :id AND deleted_at IS NULL"),
                {"id": source_id},
            )
        ).scalar_one()


# ---------------------------------------------------------------------------
# Recording fakes — LIST/RECORD state, never just "a call happened" (MF-12)
# ---------------------------------------------------------------------------


class _RecordingSearch(SearchPort):
    def __init__(self, *, raise_on_delete_by_term: bool = False) -> None:
        self.delete_by_term_calls: list[tuple[str, str, Any]] = []
        self._raise_on_delete_by_term = raise_on_delete_by_term

    async def index(self, index_name: str, doc_id: str, document: dict[str, Any]) -> None:
        pass

    async def lexical_search(
        self,
        index_name: str,
        query: str,
        size: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return []

    async def delete(self, index_name: str, doc_id: str) -> None:
        pass

    async def delete_by_term(self, index_name: str, field: str, value: Any) -> int:
        self.delete_by_term_calls.append((index_name, field, value))
        if self._raise_on_delete_by_term:
            raise RuntimeError("OpenSearch unreachable (simulated, D13)")
        return 1


class _RecordingStorage(StoragePort):
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.delete_calls: list[tuple[str, str]] = []

    async def put_object(
        self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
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


# ---------------------------------------------------------------------------
# Client fixture — project_manager (Action.DELETE positive case, Phase 8/MF-11)
# ---------------------------------------------------------------------------


@pytest.fixture
def delete_client(app_engine_url: str):
    """Yields (TestClient, storage_fake, search_fake) wired against a REAL sessionmaker.

    Claims default to ``org_admin`` — el caso POSITIVO del borrado.

    PR2b: era ``project_manager``. El borrado de una fuente ajena no lo cubre
    ninguno de los 11 ``permission_key`` del requerimiento, asi que el endpoint
    exige el SUJETO Admin (hueco declarado y reversible, ver
    ``RbacService.authorize_admin_subject``), y ``org_admin`` es el unico rol
    viejo que la traduccion de ``tests/conftest.py`` mapea a ese sujeto.
    ``project_manager`` PIERDE esta capacidad, y es la consecuencia declarada de
    cerrar el hueco en la direccion segura.
    """
    from mobeats_kb.api.main import app

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    storage = _RecordingStorage()
    search = _RecordingSearch()

    pm_claims = make_claims(_ORG_ID, (_PROJECT_ID,), roles={_PROJECT_ID: "org_admin"})

    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(pm_claims)
    app.dependency_overrides[get_rbac_service] = lambda: RbacService()
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    app.dependency_overrides[get_storage_port] = lambda: storage
    app.dependency_overrides[get_search_adapter] = lambda: search

    client = TestClient(app, raise_server_exceptions=False)
    try:
        yield client, storage, search
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def _delete(client: TestClient, source_id: str) -> Any:
    return client.delete(f"/collections/{_PROJECT_ID}/sources/{source_id}", headers=_BEARER)


# ---------------------------------------------------------------------------
# 204 happy path — chunks soft-deleted, index purged, bucket empty (D6)
# ---------------------------------------------------------------------------


async def test_delete_success_returns_204_and_purges_everything(
    delete_client: Any, app_conn: AsyncConnection
) -> None:
    client, storage, search = delete_client
    source_id = str(uuid.uuid4())
    key = f"{_ORG_ID}/{source_id}/report.pdf"
    storage.objects[(_RAW_BUCKET, key)] = b"raw bytes"
    await _seed_source(app_conn, source_id=source_id, storage_key=key)
    await _seed_active_chunk(app_conn, chunk_id=str(uuid.uuid4()), source_id=source_id)

    resp = _delete(client, source_id)
    assert resp.status_code == 204, resp.text
    assert resp.content == b""

    row = await _fetch_source(app_conn, source_id)
    assert row is not None and row._mapping["deleted_at"] is not None

    assert await _count_active_chunks(app_conn, source_id) == 0

    assert search.delete_by_term_calls == [(DEFAULT_INDEX, "source_id", source_id)]
    assert storage.keys_in(_RAW_BUCKET) == [], "raw object must be purged"


# ---------------------------------------------------------------------------
# Repeat DELETE is idempotent and re-runs BOTH purges (D6)
# ---------------------------------------------------------------------------


async def test_repeat_delete_is_idempotent_and_reruns_both_purges(
    delete_client: Any, app_conn: AsyncConnection
) -> None:
    client, storage, search = delete_client
    source_id = str(uuid.uuid4())
    key = f"{_ORG_ID}/{source_id}/report.pdf"
    storage.objects[(_RAW_BUCKET, key)] = b"raw bytes"
    await _seed_source(app_conn, source_id=source_id, storage_key=key)

    first = _delete(client, source_id)
    assert first.status_code == 204, first.text
    row_after_first = await _fetch_source(app_conn, source_id)
    first_deleted_at = row_after_first._mapping["deleted_at"]

    second = _delete(client, source_id)
    assert second.status_code == 204, second.text
    row_after_second = await _fetch_source(app_conn, source_id)
    assert row_after_second._mapping["deleted_at"] == first_deleted_at, (
        "repeat DELETE must preserve the ORIGINAL deleted_at timestamp"
    )

    assert search.delete_by_term_calls == [
        (DEFAULT_INDEX, "source_id", source_id),
        (DEFAULT_INDEX, "source_id", source_id),
    ], "both purges must RE-RUN on the repeat call"
    assert len(storage.delete_calls) == 2


# ---------------------------------------------------------------------------
# 404 — unknown source
# ---------------------------------------------------------------------------


def test_delete_unknown_source_returns_404(delete_client: Any) -> None:
    client, _storage, _search = delete_client
    resp = _delete(client, str(uuid.uuid4()))
    assert resp.status_code == 404, resp.text
    assert "application/problem+json" in resp.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# RBAC — delete-source-action-delete-tier: Action.DELETE, not WRITE (spec)
# ---------------------------------------------------------------------------


def test_delete_analyst_returns_403(delete_client: Any, app_conn: AsyncConnection) -> None:
    """Un sujeto Area+Nivel es rechazado, aunque tenga los 5 permisos.

    (Reapuntado: probaba que ``analyst`` tenia ``WRITE`` y no ``DELETE``. La
    propiedad es mas fuerte ahora — no hay orden entre permisos, asi que no es
    "un tier mas abajo" sino "el eje equivocado": ninguna cantidad de permisos
    de plataforma alcanza el sujeto Admin.)
    """
    from mobeats_kb.api.main import app

    client, _storage, _search = delete_client
    analyst_claims = make_claims(_ORG_ID, (_PROJECT_ID,), roles={_PROJECT_ID: "analyst"})
    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(analyst_claims)

    resp = _delete(client, str(uuid.uuid4()))
    assert resp.status_code == 403, resp.text


def test_delete_viewer_returns_403(delete_client: Any) -> None:
    from mobeats_kb.api.main import app

    client, _storage, _search = delete_client
    viewer_claims = make_claims(_ORG_ID, (_PROJECT_ID,), roles={_PROJECT_ID: "viewer"})
    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(viewer_claims)

    resp = _delete(client, str(uuid.uuid4()))
    assert resp.status_code == 403, resp.text


def test_delete_no_auth_returns_401(delete_client: Any) -> None:
    from mobeats_kb.api.main import app

    client, _storage, _search = delete_client
    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(None)

    resp = _delete(client, str(uuid.uuid4()))
    assert resp.status_code == 401, resp.text


# ---------------------------------------------------------------------------
# MF-01 — legacy storage_key IS NULL: fallback key byte-identical to
# infrastructure/workers/ingest.py:155-160's derivation (sanitizer NOT here)
# ---------------------------------------------------------------------------


async def test_delete_legacy_storage_key_null_derives_byte_identical_key(
    delete_client: Any, app_conn: AsyncConnection
) -> None:
    client, storage, _search = delete_client
    source_id = str(uuid.uuid4())
    # A real-world RAW filename with diacritics, a space, and parentheses —
    # deliberately UNSANITIZED, exactly as workers/ingest.py:112 reads it
    # (`str(config.get("filename", "document"))`, no sanitize_filename call).
    raw_filename = "3ksys - Moova - Documento BRD Técnico (BRD-DEV-006).pdf"
    expected_key = f"{_ORG_ID}/{source_id}/{raw_filename}"
    storage.objects[(_RAW_BUCKET, expected_key)] = b"raw bytes"
    await _seed_source(app_conn, source_id=source_id, storage_key=None, filename=raw_filename)

    resp = _delete(client, source_id)
    assert resp.status_code == 204, resp.text

    assert storage.delete_calls == [(_RAW_BUCKET, expected_key)], (
        f"legacy fallback key must be byte-identical to workers/ingest.py's derivation, "
        f"got {storage.delete_calls!r}, expected [{(_RAW_BUCKET, expected_key)!r}]"
    )


# ---------------------------------------------------------------------------
# D13 — a purge failure AFTER the DB commit surfaces as non-2xx, never 204
# ---------------------------------------------------------------------------


async def test_opensearch_purge_failure_surfaces_as_500_not_204(
    delete_client: Any, app_conn: AsyncConnection
) -> None:
    from mobeats_kb.api.main import app

    client, storage, _search = delete_client
    raising_search = _RecordingSearch(raise_on_delete_by_term=True)
    app.dependency_overrides[get_search_adapter] = lambda: raising_search

    source_id = str(uuid.uuid4())
    key = f"{_ORG_ID}/{source_id}/report.pdf"
    storage.objects[(_RAW_BUCKET, key)] = b"raw bytes"
    await _seed_source(app_conn, source_id=source_id, storage_key=key)

    resp = _delete(client, source_id)
    assert resp.status_code >= 500, (
        f"a purge failure after commit must be a 5xx, not {resp.status_code}: {resp.text}"
    )
    assert resp.status_code != 204

    # D6 ordering proof: the DB commit already happened (deleted_at IS set)
    # even though the request as a whole failed — this is the state D13's
    # documented recovery path (re-issue the same idempotent DELETE) relies on.
    row = await _fetch_source(app_conn, source_id)
    assert row is not None and row._mapping["deleted_at"] is not None

    # S3 purge runs AFTER OpenSearch (D6) — since OpenSearch raised, S3 must
    # NEVER have been called.
    assert storage.delete_calls == [], "S3 purge must not run when the OpenSearch purge raised"


# ---------------------------------------------------------------------------
# CF-2 — a lock-timeout (SourceLockTimeoutError) maps to 409, not 500
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# RISK-001 — purges must be anchored to the ROW's canonical id, never the raw
# (possibly non-canonical) path parameter. asyncpg normalizes a UUID string
# CLIENT-SIDE (accepts upper-case hex, tolerates missing hyphens) so a
# non-canonical alias of a real id still matches the row in the WHERE clause
# — the fix must not rely on that DB match alone.
# ---------------------------------------------------------------------------


async def test_delete_with_uppercase_source_id_purges_canonical_term_and_key(
    delete_client: Any, app_conn: AsyncConnection
) -> None:
    client, storage, search = delete_client
    source_id = str(uuid.uuid4())  # canonical: lower-case, hyphenated
    key = f"{_ORG_ID}/{source_id}/report.pdf"
    storage.objects[(_RAW_BUCKET, key)] = b"raw bytes"
    await _seed_source(app_conn, source_id=source_id, storage_key=key)

    resp = _delete(client, source_id.upper())
    assert resp.status_code == 204, resp.text

    row = await _fetch_source(app_conn, source_id)
    assert row is not None and row._mapping["deleted_at"] is not None

    assert search.delete_by_term_calls == [(DEFAULT_INDEX, "source_id", source_id)], (
        "the OpenSearch term must be the CANONICAL lower-case id even though "
        "the client sent an upper-case path parameter — a term built from the "
        "raw path string would match 0 documents against the keyword-mapped "
        "(always lower-case) index"
    )
    assert storage.delete_calls == [(_RAW_BUCKET, key)], (
        "the S3 purge must target the SAME key the object was stored under, "
        "not a key re-derived from the non-canonical path string"
    )


async def test_delete_with_hyphenless_source_id_purges_canonical_term_and_key(
    delete_client: Any, app_conn: AsyncConnection
) -> None:
    client, storage, search = delete_client
    source_id = str(uuid.uuid4())
    key = f"{_ORG_ID}/{source_id}/report.pdf"
    storage.objects[(_RAW_BUCKET, key)] = b"raw bytes"
    await _seed_source(app_conn, source_id=source_id, storage_key=key)

    hyphenless = source_id.replace("-", "")
    resp = _delete(client, hyphenless)
    assert resp.status_code == 204, resp.text

    assert search.delete_by_term_calls == [(DEFAULT_INDEX, "source_id", source_id)], (
        "the OpenSearch term must be the CANONICAL (hyphenated) id even though "
        "the client omitted every hyphen from the path parameter"
    )
    assert storage.delete_calls == [(_RAW_BUCKET, key)]


async def test_delete_with_uppercase_source_id_legacy_key_uses_canonical_id(
    delete_client: Any, app_conn: AsyncConnection
) -> None:
    """Same proof for the LEGACY (storage_key IS NULL) fallback-key derivation
    path — build_raw_storage_key(org_id, ref.id, legacy_filename) must use the
    row's canonical id, not the raw upper-case path parameter.
    """
    client, storage, _search = delete_client
    source_id = str(uuid.uuid4())
    filename = "legacy.pdf"
    expected_key = f"{_ORG_ID}/{source_id}/{filename}"
    storage.objects[(_RAW_BUCKET, expected_key)] = b"raw bytes"
    await _seed_source(app_conn, source_id=source_id, storage_key=None, filename=filename)

    resp = _delete(client, source_id.upper())
    assert resp.status_code == 204, resp.text

    assert storage.delete_calls == [(_RAW_BUCKET, expected_key)], (
        f"legacy key must be derived from the CANONICAL id, got {storage.delete_calls!r}, "
        f"expected [{(_RAW_BUCKET, expected_key)!r}]"
    )


def test_delete_malformed_source_id_returns_404_not_500(delete_client: Any) -> None:
    """RISK-001 edge normalization: a source_id that does not even parse as a
    UUID must be a 404 (indistinguishable from "unknown"), never a 500 from an
    uncaught DB type-coercion error and never a 422 (that would leak that the
    path SHAPE is being validated, a distinct oracle from "does it exist").
    """
    client, _storage, _search = delete_client
    resp = _delete(client, "not-a-uuid-at-all")
    assert resp.status_code == 404, resp.text


def test_lock_timeout_surfaces_as_409(delete_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Router wiring proof: SourceLockTimeoutError -> HTTPException(409).

    Genuine cross-connection lock contention is proven separately in
    test_source_repository.py::test_soft_delete_raises_lock_timeout_under_real_contention
    (module docstring explains why it is not re-derived here).
    """
    from mobeats_kb.infrastructure.persistence.postgres import source_repository as repo_module
    from mobeats_kb.ports.source_repository_port import SourceLockTimeoutError

    async def _raise_lock_timeout(self: Any, source_id: str, project_id: str) -> Any:
        raise SourceLockTimeoutError("simulated lock timeout (CF-2)")

    monkeypatch.setattr(repo_module.SQLASourceRepository, "soft_delete", _raise_lock_timeout)

    client, _storage, _search = delete_client
    resp = _delete(client, str(uuid.uuid4()))
    assert resp.status_code == 409, resp.text
    assert resp.status_code != 500
