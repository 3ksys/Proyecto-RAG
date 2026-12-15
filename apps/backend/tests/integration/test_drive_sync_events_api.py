"""Integration: the sync log read THROUGH THE ENDPOINT, against real Postgres.

``drive-sync-event-log``, cluster 5 (units **5.2** and **5.3**). Design **D4**
(keyset) and **D12** (collection scope, no named permission). Spec:
``api-endpoints`` §``get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset``.

WHY THESE TWO CANNOT BE UNIT TESTS
-----------------------------------
Both assert something a double would simply be told:

- **5.2** needs the REAL keyset page — rows written by ``now()``, ordered by the
  real index, and a continuation cursor the server produced and the client then
  sends back over the wire.
- **5.3** is the important one. The collection scope has TWO independent
  mechanisms and a test that exercises only one leaves the other's mutant alive:
  the authorization dependency (today ``require_admin_subject_many()``) decides
  whether the caller may ask about those collections, and the per-branch
  predicate of the listing decides what comes back. A double would answer
  whatever it was handed, so the predicate mutant would survive.

Since bitacora-seleccion-multiple the route is ``GET /drive-sync-events`` with
the selection as a repeated ``collection_id`` query parameter (D1). The tests of
one collection below were reapointed WITHOUT touching their assertions: with one
collection the pages are the ones the retired route answered.

TWO COLLECTIONS OF THE **SAME** ORG, AND THAT IS THE WHOLE POINT
------------------------------------------------------------------
With two orgs, RLS alone filters the rows and the collection ``WHERE`` could be
deleted with every test still green — the classic test that cannot fail. Both
collections below belong to ONE org, so the only thing standing between the
caller and the other collection's events is the predicate this test exists to
protect.

THESE TESTS DO NOT RUN WITHOUT DOCKER::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_drive_sync_events_api.py --no-cov

reporting ``2 passed / 0 skipped``, or do not read it as a result at all: a
skipped integration test is indistinguishable from one that passes.

Strict TDD: written BEFORE ``api/routers/drive_sync_events.py`` was registered
(RED -> GREEN).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_drive_sync_event_log,
    get_identity_resolver,
)
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.drive_sync_schedule import (
    DRIVE_SYNC_CRON_MINUTES,
    drive_sync_is_scheduled,
)
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.infrastructure.persistence.postgres.drive_sync_event_log_repository import (
    PostgresDriveSyncEventLogRepository,
)
from mobeats_kb.ports.drive_sync_event_log_port import DriveSyncEvent
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity
from tests.conftest import make_auth_override, make_claims
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential
_SWEEP_USER = "mobeats_drive_sync"
_SWEEP_PASSWORD = "drive_sync_dev"  # noqa: S105 - throwaway test container credential

_BEARER = {"Authorization": "Bearer test-token"}

ORG = str(uuid.uuid4())
DRIVE_ID = "0AFbitacoraApi"


# ---------------------------------------------------------------------------
# Container, roles and engines
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture(scope="module")
async def seeded_org(pg_container: PostgresEndpoint) -> str:
    """One org, plus a LOGIN for the sweep role that ships ``NOLOGIN``."""
    engine = create_async_engine(pg_container.owner_url())
    async with engine.begin() as conn:
        await conn.execute(
            sa.text(f"ALTER ROLE {_SWEEP_USER} LOGIN PASSWORD '{_SWEEP_PASSWORD}'")  # noqa: S608
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
            {"id": ORG, "n": "Org bitacora API"},
        )
    await engine.dispose()
    return ORG


@pytest.fixture
async def app_engine(pg_container: PostgresEndpoint, seeded_org: str) -> AsyncIterator[AsyncEngine]:
    """The READING role: ``mobeats_app`` holds ``SELECT`` and nothing else."""
    assert seeded_org
    engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    yield engine
    await engine.dispose()


@pytest.fixture
async def writer(
    pg_container: PostgresEndpoint, seeded_org: str
) -> AsyncIterator[PostgresDriveSyncEventLogRepository]:
    """The WRITING role: only ``mobeats_drive_sync`` may append to the log."""
    assert seeded_org
    engine = create_async_engine(
        pg_container.async_url(_SWEEP_USER, _SWEEP_PASSWORD), poolclass=sa.pool.NullPool
    )
    yield PostgresDriveSyncEventLogRepository(engine)
    await engine.dispose()


async def _seed_collection(pg_container: PostgresEndpoint, name: str) -> str:
    collection_id = str(uuid.uuid4())
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG}
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name, drive_id, drive_folder_id) "
                    "VALUES (:id, :org, :n, :drive, :folder)"
                ),
                {
                    "id": collection_id,
                    "org": ORG,
                    "n": name,
                    "drive": DRIVE_ID,
                    "folder": f"folder-{collection_id[:8]}",
                },
            )
    finally:
        await engine.dispose()
    return collection_id


def _event(collection_id: str, run_id: str, file_id: str) -> DriveSyncEvent:
    return DriveSyncEvent(
        org_id=ORG,
        run_id=run_id,
        code="dispatched",
        severity="info",
        collection_id=collection_id,
        file_id=file_id,
        payload={"file_name": f"{file_id}.docx"},
    )


# ---------------------------------------------------------------------------
# The caller: an identity whose resolved scope is EXACTLY one collection
# ---------------------------------------------------------------------------


class _ScopedReader:
    """Identity resolution without Postgres identity, scoped to the given collections.

    Overriding the resolver is not a shortcut: ``get_current_claims`` otherwise
    builds ``PostgresIdentityAdapter`` from the PRODUCTION settings DSN, so every
    request would try to reach a host that does not exist from a developer
    machine. Identity resolution has its own suite; what this file tests is the
    scope of the listing.
    """

    def __init__(self, *, user_id: str, collection_ids: tuple[str, ...]) -> None:
        self._user_id = user_id
        self._collection_ids = collection_ids

    def _identity(self) -> ResolvedIdentity:
        return ResolvedIdentity(
            user_id=self._user_id,
            org_id=ORG,
            status="active",
            email="drive-sync-log@test.invalid",
            display_name="Drive Sync Log Reader",
            # The Admin subject: the sources listing and the sync log are
            # Admin-only (admin-acceso-completo-y-shell, api-endpoints
            # §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin).
            access=AccessProfile(is_admin=True, collection_ids=self._collection_ids),
        )

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return self._identity()

    async def resolve_by_user_id(self, *, user_id: str, iat: int | None) -> ResolvedIdentity:
        del user_id, iat
        return self._identity()


def _make_client(app_engine: AsyncEngine, *, scoped_to: str | Sequence[str]) -> TestClient:
    from mobeats_kb.api.main import app

    scope = (scoped_to,) if isinstance(scoped_to, str) else tuple(scoped_to)
    user_id = str(uuid.uuid4())
    claims = make_claims(ORG, scope, sub=user_id)
    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
    app.dependency_overrides[get_identity_resolver] = lambda: _ScopedReader(
        user_id=user_id, collection_ids=scope
    )
    app.dependency_overrides[get_rbac_service] = lambda: RbacService()
    app.dependency_overrides[get_drive_sync_event_log] = lambda: (
        PostgresDriveSyncEventLogRepository(app_engine)
    )
    return TestClient(app, raise_server_exceptions=False)


def _cleanup() -> None:
    from mobeats_kb.api.main import app

    app.dependency_overrides.clear()


_PATH = "/drive-sync-events"


def _params(*collection_ids: str, **extra: Any) -> list[tuple[str, Any]]:
    """The selection as a REPEATED query parameter, then the rest of the query."""
    return [("collection_id", c) for c in collection_ids] + list(extra.items())


# ---------------------------------------------------------------------------
# 5.2 — the first keyset page, over HTTP
# ---------------------------------------------------------------------------


async def test_list_drive_sync_events_returns_the_first_keyset_page(
    pg_container: PostgresEndpoint,
    app_engine: AsyncEngine,
    writer: PostgresDriveSyncEventLogRepository,
) -> None:
    """spec api-endpoints, scenario "la primera pagina devuelve el tope pedido".

    Three events, a page of two, and the continuation cursor travels back over
    the WIRE — which is the part no repository test covers: the token the client
    returns is the token the server produced, percent-encoding and all.
    """
    collection_id = await _seed_collection(pg_container, "Bitacora paginada")
    run_id = str(uuid.uuid4())
    await writer.emit([_event(collection_id, run_id, f"pagina-{index}") for index in range(3)])

    client = _make_client(app_engine, scoped_to=collection_id)
    try:
        first = client.get(_PATH, params=_params(collection_id, limit=2), headers=_BEARER)
        assert first.status_code == 200, first.text
        page = first.json()
        assert len(page["events"]) == 2, page
        assert page["next_cursor"], "three rows and a page of two leaves a continuation"
        assert {event["code"] for event in page["events"]} == {"dispatched"}

        second = client.get(
            _PATH,
            params=_params(collection_id, limit=2, before=page["next_cursor"]),
            headers=_BEARER,
        )
        assert second.status_code == 200, second.text
        rest = second.json()
        assert len(rest["events"]) == 1, rest
        assert rest["next_cursor"] is None, "nothing follows the last row"

        seen = [event["file_id"] for event in (*page["events"], *rest["events"])]
        assert sorted(seen) == ["pagina-0", "pagina-1", "pagina-2"], seen
        assert len(set(seen)) == len(seen), f"a row came back twice: {seen}"
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# 5.3 — the scope of the caller's collection, with BOTH mechanisms exercised
# ---------------------------------------------------------------------------


async def test_drive_sync_events_are_scoped_to_the_callers_collection(
    pg_container: PostgresEndpoint,
    app_engine: AsyncEngine,
    writer: PostgresDriveSyncEventLogRepository,
) -> None:
    """spec api-endpoints, scenario "una coleccion fuera del alcance ... no devuelve eventos".

    TWO collections of the SAME org, which is what makes this test able to fail:
    with two orgs RLS would filter the rows on its own and the ``WHERE
    collection_id`` could be deleted with this still green.

    It kills two mutants, each by a different assertion:

    - **the ``WHERE`` filter of the listing**: the caller asks about its own
      collection and the neighbour's events MUST NOT be in the answer. Without
      the predicate both collections come back, because RLS only bounds the org;
    - **the authorization dependency**: asking about the neighbour's collection
      MUST be 403. With ``require_admin_subject_many()`` swapped for plain
      authentication the request succeeds and returns the neighbour's events.
    """
    mine = await _seed_collection(pg_container, "Mia")
    neighbour = await _seed_collection(pg_container, "Del vecino")
    run_id = str(uuid.uuid4())
    await writer.emit(
        [
            _event(mine, run_id, "mio-1"),
            _event(mine, run_id, "mio-2"),
            _event(neighbour, run_id, "ajeno-1"),
        ]
    )

    client = _make_client(app_engine, scoped_to=mine)
    try:
        allowed = client.get(_PATH, params=_params(mine), headers=_BEARER)
        assert allowed.status_code == 200, allowed.text
        events = allowed.json()["events"]

        # Non-vacuity: if the listing came back empty, every assertion below
        # would hold for the wrong reason.
        assert len(events) == 2, f"the two events of this collection must be there: {events}"
        assert sorted(event["file_id"] for event in events) == ["mio-1", "mio-2"]
        assert all(event["collection_id"] == mine for event in events), events
        assert "ajeno-1" not in allowed.text, (
            "the neighbour's event crossed the collection boundary"
        )

        refused = client.get(_PATH, params=_params(neighbour), headers=_BEARER)
        assert refused.status_code == 403, refused.text
        assert "ajeno-1" not in refused.text
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# bitacora-seleccion-multiple — the selection over HTTP and the real adapter
# ---------------------------------------------------------------------------


async def test_a_foreign_collection_id_in_the_list_returns_403_without_events(
    pg_container: PostgresEndpoint,
    app_engine: AsyncEngine,
    writer: PostgresDriveSyncEventLogRepository,
) -> None:
    """spec api-endpoints, scenario "un id ajeno en la lista es 403, no un recorte".

    The Admin asks for its own collection AND a neighbour's, of the SAME org.
    The answer is 403 and carries NO event, not even of its own collection: a
    silent intersection would return ``mio-1`` and report success. Also with
    ``unattributed=true``, whose query does not read the selection but whose
    selection is still authorized in full. The control request, its own
    collection alone, is 200 with its event -- so the 403 is the foreign id.
    """
    mine = await _seed_collection(pg_container, "Mia, en la seleccion")
    neighbour = await _seed_collection(pg_container, "Del vecino, en la seleccion")
    run_id = str(uuid.uuid4())
    await writer.emit([_event(mine, run_id, "mio-1"), _event(neighbour, run_id, "ajeno-1")])

    client = _make_client(app_engine, scoped_to=mine)
    try:
        control = client.get(_PATH, params=_params(mine), headers=_BEARER)
        assert control.status_code == 200, control.text
        assert [event["file_id"] for event in control.json()["events"]] == ["mio-1"]

        for query in (_params(mine, neighbour), _params(neighbour, mine)):
            for extra in ((), (("unattributed", "true"),)):
                refused = client.get(_PATH, params=[*query, *extra], headers=_BEARER)
                assert refused.status_code == 403, (query, extra, refused.text)
                assert "mio-1" not in refused.text, "a silent intersection leaked the rest"
                assert "ajeno-1" not in refused.text

        empty = client.get(_PATH, headers=_BEARER)
        assert empty.status_code == 403, f"an empty selection is 403, not 422: {empty.text}"
    finally:
        _cleanup()


async def test_a_repeated_collection_id_returns_each_event_once(
    pg_container: PostgresEndpoint,
    app_engine: AsyncEngine,
    writer: PostgresDriveSyncEventLogRepository,
) -> None:
    """spec api-endpoints, scenario "un id repetido devuelve cada evento una vez".

    Against the REAL adapter, because that is where the mutant lives: the
    adapter does not deduplicate, so a handler that passed the raw query
    (``[a, a]``) instead of the authorized set would list each event of ``a``
    once per repetition. Two collections, one of them repeated and interleaved,
    so the merged sequence is also checked for order.
    """
    first = await _seed_collection(pg_container, "Repetida")
    second = await _seed_collection(pg_container, "Acompanante")
    run_id = str(uuid.uuid4())
    await writer.emit([_event(first, run_id, "rep-1"), _event(first, run_id, "rep-2")])
    await writer.emit([_event(second, run_id, "otra-1")])

    client = _make_client(app_engine, scoped_to=(first, second))
    try:
        response = client.get(_PATH, params=_params(first, second, first, first), headers=_BEARER)
        assert response.status_code == 200, response.text
        events = response.json()["events"]
    finally:
        _cleanup()

    seen = [event["file_id"] for event in events]
    assert sorted(seen) == ["otra-1", "rep-1", "rep-2"], seen
    assert len(set(seen)) == len(seen), f"a repeated id listed an event twice: {seen}"
    stamps = [event["occurred_at"] for event in events]
    assert stamps == sorted(stamps, reverse=True), "one sequence, newest first"


async def test_more_than_fifty_ids_are_422_only_after_the_selection_is_authorized(
    pg_container: PostgresEndpoint,
    app_engine: AsyncEngine,
    writer: PostgresDriveSyncEventLogRepository,
) -> None:
    """D3 over the real stack: 51 authorized ids -> 422; 50 -> 200; 51 foreign -> 403."""
    del writer
    mine = await _seed_collection(pg_container, "Tope")
    foreign = await _seed_collection(pg_container, "Tope ajeno")

    client = _make_client(app_engine, scoped_to=mine)
    try:
        over = client.get(_PATH, params=_params(*[mine] * 51), headers=_BEARER)
        assert over.status_code == 422, over.text
        assert "collection_id" in over.text

        at_ceiling = client.get(_PATH, params=_params(*[mine] * 50), headers=_BEARER)
        assert at_ceiling.status_code == 200, at_ceiling.text

        foreign_over = client.get(_PATH, params=_params(*[foreign] * 51), headers=_BEARER)
        assert foreign_over.status_code == 403, foreign_over.text
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# bitacora-nombres-y-scroll-del-chat — the two added facts, over the WIRE
# ---------------------------------------------------------------------------


async def test_the_wire_carries_each_file_name_and_the_sync_schedule(
    pg_container: PostgresEndpoint,
    app_engine: AsyncEngine,
    writer: PostgresDriveSyncEventLogRepository,
) -> None:
    """`file_name` per event (payload first, then state) and `sync_schedule` per page.

    The repository tests pin the precedence; this one pins that the resolved
    name and the schedule reach the JSON under the names the frontend reads.
    """
    collection_id = await _seed_collection(pg_container, "Bitacora con nombres")
    owner = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with owner.begin() as conn:
        await conn.execute(
            sa.text(
                "INSERT INTO drive_file_state "
                "(org_id, drive_id, file_id, collection_id, state, relative_path) "
                "VALUES (CAST(:org AS uuid), 'drive-cable', 'viejo', CAST(:c AS uuid), "
                "'ingested', 'Carpeta/plan.pdf')"
            ),
            {"org": ORG, "c": collection_id},
        )
    await owner.dispose()
    run_id = str(uuid.uuid4())
    await writer.emit([_event(collection_id, run_id, "nombrado")])
    await writer.emit(
        [
            DriveSyncEvent(
                org_id=ORG,
                run_id=run_id,
                code="dispatched",
                severity="info",
                collection_id=collection_id,
                file_id="viejo",
                payload={},
            )
        ]
    )

    client = _make_client(app_engine, scoped_to=collection_id)
    try:
        response = client.get(_PATH, params=_params(collection_id), headers=_BEARER)
        assert response.status_code == 200, response.text
        body = response.json()
    finally:
        _cleanup()

    names = {event["file_id"]: event["file_name"] for event in body["events"]}
    assert names == {"nombrado": "nombrado.docx", "viejo": "plan.pdf"}
    settings = get_settings()
    assert body["sync_schedule"] == {
        "enabled": drive_sync_is_scheduled(
            enabled=settings.drive_sync_enabled, sweep_dsn=settings.drive_sync_database_url
        ),
        "minutes_past_hour": sorted(DRIVE_SYNC_CRON_MINUTES),
    }
