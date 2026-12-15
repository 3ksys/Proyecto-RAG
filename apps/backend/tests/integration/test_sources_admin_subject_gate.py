"""Integration: la superficie de fuentes y la bitacora exigen el sujeto Admin.

Spec: ``api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin``
(y los MODIFIED de ``post-collections-sources``, ``multipart-upload-manual-source``,
``supported-formats-endpoint``, ``get-bitacora-...``). Design D2, D3, D6.

EL NEGATIVO DISCRIMINANTE ES UN MIEMBRO **CON** LOS 5 PERMISOS
---------------------------------------------------------------
Un Miembro sin permisos recibia 403 tambien con el gate viejo
(``require("gestionar_fuentes_propias")``) en dos de las seis rutas, asi que no
distingue el gate de sujeto del gate de permiso. El sujeto de estos tests tiene
la coleccion en su conjunto resuelto **y** los 5 permisos de plataforma: pasaba
las seis rutas antes de este cambio y no pasa ninguna despues.

El sujeto se declara con un resolver propio (``_ProfileResolver``), no con la
traduccion de roles viejos de ``tests/conftest.py``: lo que este archivo mide es
la forma del sujeto, y tiene que decirla explicitamente.

Contra Postgres real porque el Admin tiene que LLEGAR: listar fuentes y subir
leen y escriben ``sources`` bajo RLS. La bitacora usa un puerto doble que
registra si fue alcanzado: para un Miembro no MUST llegar ninguna lectura.

Strict TDD: escrito ANTES de cambiar las dependencias de las rutas (RED -> GREEN).
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_drive_sync_event_log,
    get_identity_resolver,
    get_parser_factory,
    get_queue_port,
    get_storage_port,
)
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.value_objects.access import PLATFORM_PERMISSION_KEYS
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.drive_sync_event_log_port import (
    CorpusRunHealth,
    DriveSyncEventLogPort,
    DriveSyncEventPage,
)
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity
from mobeats_kb.ports.queue_port import QueuePort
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

_ORG = str(uuid.uuid4())
_COLLECTION = str(uuid.uuid4())
_OUTSIDE = str(uuid.uuid4())  # existe en la org, pero NO esta en el conjunto resuelto
_BEARER = {"Authorization": "Bearer test-token"}
_PROBLEM = "application/problem+json"


# --------------------------------------------------------------------------- #
# Andamiaje
# --------------------------------------------------------------------------- #


async def _seed(owner_url: str) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'Org Sources Gate')"),
                {"id": _ORG},
            )
            for collection_id, name in ((_COLLECTION, "En alcance"), (_OUTSIDE, "Fuera")):
                await conn.execute(
                    sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :o, :n)"),
                    {"id": collection_id, "o": _ORG, "n": name},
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
        run_alembic_upgrade(endpoint.owner_url())
        asyncio.run(_seed(endpoint.owner_url()))
        yield endpoint


_MEMBER = AccessProfile(
    is_admin=False,
    collection_ids=(_COLLECTION,),
    platform_permissions=PLATFORM_PERMISSION_KEYS,
)
_ADMIN = AccessProfile(is_admin=True, collection_ids=(_COLLECTION,))


class _ProfileResolver:
    """El sujeto que el test declara, sin pasar por la identidad de Postgres."""

    def __init__(self, profile: AccessProfile) -> None:
        self._profile = profile

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return ResolvedIdentity(
            user_id="user-sources-gate",
            org_id=_ORG,
            status="active",
            email="sources-gate@test.invalid",
            display_name="Sources Gate",
            access=self._profile,
        )


class _Storage(StoragePort):
    def __init__(self) -> None:
        self.puts: list[tuple[str, str]] = []

    async def put_object(
        self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> None:
        self.puts.append((bucket, key))

    async def get_object(self, bucket: str, key: str) -> bytes:
        raise AssertionError("not used")

    async def open_object(self, bucket: str, key: str) -> StoredObject:
        raise NotImplementedError("open_object is not used by this test double")

    async def delete_object(self, bucket: str, key: str) -> None:
        raise AssertionError("not used")


class _Queue(QueuePort):
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def enqueue(self, task_name: str, payload: dict[str, Any], queue: str = "default") -> str:
        self.calls.append(task_name)
        return f"job-{uuid.uuid4()}"

    async def get_status(self, job_id: str) -> dict[str, Any]:
        return {"status": "queued", "job_id": job_id}

    async def depth(self, queue: str = "default") -> int:
        return 0


class _Parsers:
    def list_supported_types(self) -> list[str]:
        return ["text/plain", "application/pdf"]


class _RecordingLog(DriveSyncEventLogPort):
    """La bitacora vacia, que registra si alguien llego a leerla."""

    def __init__(self) -> None:
        self.reads: list[dict[str, Any]] = []
        self.health_reads: list[dict[str, Any]] = []

    async def emit(self, events: Any) -> None:
        raise AssertionError("the API never writes the log")

    async def record_run(self, run: Any) -> None:
        raise AssertionError("the API never writes the log")

    async def list_events(self, **kwargs: Any) -> DriveSyncEventPage:
        self.reads.append(kwargs)
        return DriveSyncEventPage(events=(), next_cursor=None)

    async def corpus_run_health(self, **kwargs: Any) -> tuple[CorpusRunHealth, ...]:
        self.health_reads.append(kwargs)
        return ()

    async def corpus_failure_streak(self, **kwargs: Any) -> CorpusRunHealth | None:
        raise AssertionError("the streak is the worker's read, not the API's")


@pytest.fixture
def make_client(pg_container: PostgresEndpoint) -> Iterator[Any]:
    from mobeats_kb.api.main import app

    engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    sm = async_sessionmaker(engine, expire_on_commit=False)

    def _make(profile: AccessProfile) -> tuple[TestClient, _RecordingLog, _Queue]:
        log, queue = _RecordingLog(), _Queue()
        claims = make_claims(_ORG, (_COLLECTION,), sub="user-sources-gate")
        app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
        app.dependency_overrides[get_identity_resolver] = lambda: _ProfileResolver(profile)
        app.dependency_overrides[get_rbac_service] = lambda: RbacService()
        app.dependency_overrides[get_sessionmaker] = lambda: sm
        app.dependency_overrides[get_storage_port] = lambda: _Storage()
        app.dependency_overrides[get_queue_port] = lambda: queue
        app.dependency_overrides[get_parser_factory] = lambda: _Parsers()
        app.dependency_overrides[get_drive_sync_event_log] = lambda: log
        return TestClient(app, raise_server_exceptions=False), log, queue

    try:
        yield _make
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def _upload_kwargs() -> dict[str, Any]:
    return {
        "data": {"name": f"Gate {uuid.uuid4().hex[:8]}", "content_type": "text/plain"},
        "files": {"file": ("gate.txt", b"hello gate", "text/plain")},
    }


def _call(client: TestClient, route: str, collection_id: str = _COLLECTION) -> Any:
    """Las siete rutas de la tabla del requirement, con un cuerpo VALIDO en cada una."""
    base = f"/collections/{collection_id}"
    if route == "list_sources":
        return client.get(f"{base}/sources", headers=_BEARER)
    if route == "create_source":
        return client.post(
            f"{base}/sources",
            json={
                "name": f"Gate {uuid.uuid4().hex[:8]}",
                "config": {
                    "type": "manual",
                    "filename": "a.pdf",
                    "content_type": "application/pdf",
                },
            },
            headers=_BEARER,
        )
    if route == "upload_source":
        return client.post(f"{base}/sources/upload", headers=_BEARER, **_upload_kwargs())
    if route == "formats":
        return client.get(f"{base}/sources/formats", headers=_BEARER)
    if route == "delete_source":
        return client.delete(f"{base}/sources/{uuid.uuid4()}", headers=_BEARER)
    if route == "retry_source":
        return client.post(f"{base}/sources/{uuid.uuid4()}/retry", headers=_BEARER)
    if route == "drive_sync_events":
        # bitacora-seleccion-multiple D1: bare, the selection in the query.
        return client.get(
            "/drive-sync-events", params={"collection_id": collection_id}, headers=_BEARER
        )
    raise AssertionError(route)


_SEVEN_ROUTES = (
    "list_sources",
    "create_source",
    "upload_source",
    "formats",
    "delete_source",
    "retry_source",
    "drive_sync_events",
)


# --------------------------------------------------------------------------- #
# El Miembro con los 5 permisos es rechazado en las siete
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("route", _SEVEN_ROUTES)
def test_a_member_is_refused_on_every_sources_and_drive_sync_route(
    make_client: Any, route: str
) -> None:
    client, log, queue = make_client(_MEMBER)
    resp = _call(client, route)
    assert resp.status_code == 403, f"{route}: expected 403, got {resp.status_code}: {resp.text}"
    assert _PROBLEM in resp.headers.get("content-type", ""), resp.headers
    assert log.reads == [], f"{route}: the log was read for a Member"
    assert queue.calls == [], f"{route}: something was enqueued for a Member"


# --------------------------------------------------------------------------- #
# El Admin llega, incluida la subida manual
# --------------------------------------------------------------------------- #


def test_the_admin_subject_reaches_every_sources_and_drive_sync_route(make_client: Any) -> None:
    """200, 200, 201 y 200. La subida es el caso que hoy da 403 al Admin: el Admin
    nunca ejerce claves de plataforma (``access_resolution.py``)."""
    client, log, queue = make_client(_ADMIN)

    listed = _call(client, "list_sources")
    assert listed.status_code == 200, listed.text
    formats = _call(client, "formats")
    assert formats.status_code == 200, formats.text
    uploaded = _call(client, "upload_source")
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()["status"] == "queued"
    assert len(queue.calls) == 1
    events = _call(client, "drive_sync_events")
    assert events.status_code == 200, events.text
    assert len(log.reads) == 1


def test_the_admin_subject_is_refused_on_a_collection_outside_its_resolved_set(
    make_client: Any,
) -> None:
    """Conjuntivo: ser Admin no concede nada, solo restringe."""
    client, _log, _queue = make_client(_ADMIN)
    resp = _call(client, "list_sources", collection_id=_OUTSIDE)
    assert resp.status_code == 403, resp.text


# --------------------------------------------------------------------------- #
# El bucket sin coleccion ya no se le entrega a un Miembro
# --------------------------------------------------------------------------- #


def test_the_unattributed_bucket_is_refused_to_a_member(make_client: Any) -> None:
    client, log, _queue = make_client(_MEMBER)
    path = "/drive-sync-events"
    selection = {"collection_id": _COLLECTION}
    with_bucket = client.get(path, params={**selection, "unattributed": "true"}, headers=_BEARER)
    without_bucket = client.get(path, params=selection, headers=_BEARER)
    assert with_bucket.status_code == 403, with_bucket.text
    assert without_bucket.status_code == 403, without_bucket.text
    assert log.reads == [], "the unattributed bucket reached the port for a Member"
