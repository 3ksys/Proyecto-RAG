"""Integration tests: the ``/personal-projects`` routes over real Postgres and real RLS.

Spec: personal-projects
  §el-proyecto-es-estrictamente-personal-y-no-compartible
  §quitar-o-eliminar-no-destruye-conversaciones
  §crear-proyecto-nace-personal-y-esta-gateado-por-permiso
  §fijar-proyecto-es-personal-y-observable
  §el-orden-de-la-lista-viaja-en-la-respuesta

Precedent: ``test_conversation_endpoints.py`` — production app, a REAL
sessionmaker against the testcontainer, ``get_auth_port`` mocked and the REAL
``RbacService`` left in place. Mocking RBAC too would make the permission tests
assert their own mock.

WHY THE ROUTE IS ``/personal-projects`` AND NOT ``/collections``
-------------------------------------------------------------------
(UPDATED by ADR-040 rename-restante PR3a: this paragraph originally argued
against mounting under ``/projects``, back when that was still the live
collection prefix. PR3a renamed the collection prefix to ``/collections`` and
the resolver to ``_resolve_collection_id``; the argument is unchanged, only
the names are current.)

``/collections/{collection_id}`` already means COLLECTION: ``_resolve_collection_id``
(``api/dependencies/rbac.py``) reads that segment and hands it to
``rbac.authorize(collection_id=...)``, and the four nested conversation routes
plus every ``sources-management`` route are built on that meaning. A personal
project mounted there would make
``GET /collections/{personal_id}/conversations`` a URL that LOOKS legal and 403s
systematically. The distinct prefix costs zero spec deltas and makes the grep
unambiguous.

WHY ``require_scope()`` PLUS ``_can_create_personal_project``, AND NOTHING ELSE
------------------------------------------------------------------------------
Creating is allowed to the Admin subject OR a Member holding ``crear_proyectos``
(``sesion-multipestana-y-proyectos-admin``, design D5). Not asserted by reading
the source — pinned by two positive controls and one negative, which are the
only instrument that can tell the five candidates apart from outside:

* ``require("crear_proyectos")`` would 403 EVERY caller: ``_resolve_collection_id``
  returns ``None`` on a route with no ``collection_id``, and that is an
  unconditional ``ForbiddenError``. Killed by the Member POSITIVE control.
* ``require_org("crear_proyectos")`` demands the ADMIN subject, and
  ``is_permission_granted`` returns ``not is_admin and ...`` for a platform key —
  so an Admin can never hold ``crear_proyectos`` and a Member is not an Admin.
  403 in both directions. Killed by either POSITIVE control.
* ``require_admin_subject()`` is admin + collection. Killed by either POSITIVE
  control.
* ``require_scope("crear_proyectos")`` — what this route used before D5 —
  lets the Member with the key through and 403s the Admin, by the same
  disjoint-axes rule. Killed by the Admin POSITIVE control
  (``test_an_admin_subject_without_platform_keys_can_create_one``).
* ``require_scope()`` with NO local predicate would let a Member without the
  permission through. Killed by the NEGATIVE control, which also pins that the
  refusal happens before a database session is opened.

THESE TESTS DO NOT RUN WITHOUT DOCKER, AND THAT IS THE POINT OF THE GATE
-----------------------------------------------------------------------
Read this file's result as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_personal_projects_endpoints.py

reporting ``N passed / 0 skipped``, or do not read it as a result at all.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncConnection, async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import get_auth_port
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.ports.auth_port import Claims
from tests.conftest import make_auth_override, make_claims
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_ORG_ID = str(uuid.uuid4())
#: Two collections standing in for two different AREAS' folders, so
#: "un proyecto agrupa conversaciones de distintas áreas" is exercised with rows
#: that really do differ on the content axis instead of with three identical ones.
_TECH_COLLECTION = str(uuid.uuid4())
_MARKETING_COLLECTION = str(uuid.uuid4())

_USER_A = "auth0|pp-endpoints-a"
_USER_B = "auth0|pp-endpoints-b"

_BEARER = {"Authorization": "Bearer some.valid.token"}


# ---------------------------------------------------------------------------
# Container + tenancy
# ---------------------------------------------------------------------------


async def _seed_tenancy(owner_url: str) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
            {"id": _ORG_ID, "n": "Personal projects org"},
        )
        for collection_id, name in (
            (_TECH_COLLECTION, "Tecnologia"),
            (_MARKETING_COLLECTION, "Marketing"),
        ):
            await conn.execute(
                sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": collection_id, "org": _ORG_ID, "n": name},
            )
            # An AREA with the SAME id (a different table, so no clash): since
            # `a6b7c8d9e0f1` a conversation names its content through scope
            # entries on areas, and `_seed_conversation` uses this one.
            await conn.execute(
                sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": collection_id, "org": _ORG_ID, "n": name},
            )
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
        asyncio.run(_seed_tenancy(endpoint.owner_url()))
        yield endpoint


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Direct ``mobeats_app`` connection for seeding and post-hoc assertions."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


def _claims(*, sub: str = _USER_A, can_create: bool = True) -> Claims:
    """A verified identity PLUS the access profile the request authorizes on.

    ``kb_access`` wins over ``tests/conftest.py``'s translation of the retired
    role ladder, by design: the translation exists so older tests keep working,
    not to beat a test that says which subject it means. Here the subject IS the
    thing under test, so it is declared.

    ``can_create=False`` is a Member with the OTHER four platform permissions —
    not an empty subject. A subject with nothing would also 403, but for a
    reason that says nothing about ``crear_proyectos``.
    """
    from mobeats_kb.domain.value_objects.access import PLATFORM_PERMISSION_KEYS
    from mobeats_kb.ports.identity_port import AccessProfile

    collections = (_TECH_COLLECTION, _MARKETING_COLLECTION)
    permissions = tuple(
        key for key in PLATFORM_PERMISSION_KEYS if can_create or key != "crear_proyectos"
    )
    claims = make_claims(_ORG_ID, collections, roles=dict.fromkeys(collections, "analyst"), sub=sub)
    object.__setattr__(
        claims,
        "kb_access",
        AccessProfile(
            is_admin=False,
            collection_ids=collections,
            platform_permissions=permissions,
            area_collection_ids={},
        ),
    )
    return claims


class _AsUser:
    """A ``TestClient`` bound to ONE identity, re-asserted on every request.

    THIS EXISTS BECAUSE THE OBVIOUS FIXTURE LIES, AND IT LIED HERE FIRST.
    ---------------------------------------------------------------------
    The precedent fixture (``test_conversation_endpoints.py``) hands back a
    ``TestClient`` after installing ``app.dependency_overrides[get_auth_port]``.
    That is correct for a test with ONE caller and silently wrong for a test
    with two: ``app`` is a module-level singleton and its overrides are GLOBAL,
    so building the second client REBINDS the first one. Every request through
    the "owner" object after that point actually runs as the intruder.

    The failure mode is the dangerous direction. The negative assertions —
    "B cannot read A's project" — keep passing, because B really is B at that
    moment. What breaks is the POSITIVE control, and a suite without one would
    have gone green while proving nothing: an endpoint that 404s EVERY caller
    satisfies every negative in this file.

    Measured, not hypothesised: the two positive controls in this module failed
    exactly this way on their first run, which is the only reason the defect was
    visible at all.

    Re-installing the override inside every call makes the identity a property
    of the request rather than of an object that another line can quietly
    re-point.
    """

    def __init__(self, app: Any, sm: Any, claims: Claims | None) -> None:
        self._app = app
        self._sm = sm
        self._claims = claims
        self._client = TestClient(app, raise_server_exceptions=False)

    def _bind(self) -> None:
        from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker

        self._app.dependency_overrides[get_auth_port] = lambda: make_auth_override(self._claims)
        self._app.dependency_overrides[get_rbac_service] = RbacService  # the REAL service
        self._app.dependency_overrides[get_sessionmaker] = lambda: self._sm

    def get(self, *args: Any, **kwargs: Any) -> Any:
        self._bind()
        return self._client.get(*args, **kwargs)

    def post(self, *args: Any, **kwargs: Any) -> Any:
        self._bind()
        return self._client.post(*args, **kwargs)

    def patch(self, *args: Any, **kwargs: Any) -> Any:
        self._bind()
        return self._client.patch(*args, **kwargs)

    def put(self, *args: Any, **kwargs: Any) -> Any:
        self._bind()
        return self._client.put(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        self._bind()
        return self._client.delete(*args, **kwargs)

    def close(self) -> None:
        self._client.close()


@pytest.fixture
def client_factory(app_engine_url: str) -> Iterator[Any]:
    """Build an identity-bound client, sharing one real engine per test."""
    from mobeats_kb.api.main import app

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    created: list[_AsUser] = []

    def _build(claims: Claims | None) -> _AsUser:
        client = _AsUser(app, sm, claims)
        created.append(client)
        return client

    try:
        yield _build
    finally:
        app.dependency_overrides.clear()
        for client in created:
            client.close()
        asyncio.run(engine.dispose())


async def _seed_conversation(
    conn: AsyncConnection,
    *,
    owner_user_id: str,
    collection_id: str | None,
    title: str,
) -> str:
    """A conversation on the content axis given, or in GENERAL when ``None``.

    Since ``a6b7c8d9e0f1`` (consulta-multi-area-coleccion D7) there is no
    ``conversations.collection_id``: the content axis is the scope, so a given
    ``collection_id`` becomes an ``[A:toda]`` selection on the area seeded with
    the same id (``_seed_tenancy``), and ``None`` stays General.
    """
    conversation_id = str(uuid.uuid4())
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    await conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await conn.execute(
        sa.text(
            "INSERT INTO conversations "
            "(id, org_id, owner_user_id, title, scope_kind) "
            "VALUES (:id, :org, :owner, :title, :kind)"
        ),
        {
            "id": conversation_id,
            "org": _ORG_ID,
            "owner": owner_user_id,
            "title": title,
            "kind": "general" if collection_id is None else "selection",
        },
    )
    if collection_id is not None:
        await conn.execute(
            sa.text(
                "INSERT INTO conversation_scope_entries "
                "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
                "VALUES (:id, :org, :owner, 0, :area, NULL)"
            ),
            {"id": conversation_id, "org": _ORG_ID, "owner": owner_user_id, "area": collection_id},
        )
    return conversation_id


def _create_project(client: Any, name: str) -> dict[str, Any]:
    response = client.post("/personal-projects", json={"name": name}, headers=_BEARER)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


# ---------------------------------------------------------------------------
# 1 — creation is gated by "Admin OR `crear_proyectos`", and by nothing else
# ---------------------------------------------------------------------------


async def test_create_project_forbidden_when_permission_is_off(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """Spec §Scenario: sin el permiso, la acción no está disponible ni por API.

    403 AND nothing created. The row count is checked separately because "403"
    and "no side effect" are different claims: a handler that writes and then
    fails authorization would satisfy the first and violate the second.
    """
    client = client_factory(_claims(sub=_USER_A, can_create=False))
    response = client.post("/personal-projects", json={"name": "Nope"}, headers=_BEARER)

    assert response.status_code == 403, response.text

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": _USER_A}
        )
        rows = (
            await app_conn.execute(
                sa.text("SELECT 1 FROM personal_projects WHERE name = :n"), {"n": "Nope"}
            )
        ).fetchall()
    assert not rows, "a 403 must not leave a project behind"


def test_a_member_holding_crear_proyectos_can_create_one(client_factory: Any) -> None:
    """THE POSITIVE CONTROL, and it is what pins the authorization factory.

    Without it the negative above passes under ``require()`` and under
    ``require_org()`` too — both of which 403 this caller unconditionally, for
    reasons that have nothing to do with the permission. See the module
    docstring for the four-way elimination.
    """
    client = client_factory(_claims(sub=_USER_A, can_create=True))
    body = _create_project(client, "Mi proyecto")

    assert body["name"] == "Mi proyecto"
    assert body["pinned"] is False, "a project is born unpinned"
    assert uuid.UUID(body["id"])


_ADMIN_SUB = "auth0|pp-endpoints-admin"


def _admin_claims() -> Claims:
    """The Admin SUBJECT with every admin permission and NO platform key.

    ``platform_permissions=()`` is not a convenience, it is the state the
    database produces: an Admin has ``level_id NULL`` and therefore no row in
    ``platform_permission_grants``. So ``is_permission_granted("crear_proyectos")``
    is ``False`` for this subject twice over -- by the disjoint-axes rule AND by
    the data -- and a 201 can only come from the local predicate.
    """
    from mobeats_kb.domain.value_objects.access import ADMIN_PERMISSION_KEYS
    from mobeats_kb.ports.identity_port import AccessProfile

    claims = make_claims(_ORG_ID, (), sub=_ADMIN_SUB)
    object.__setattr__(
        claims,
        "kb_access",
        AccessProfile(
            is_admin=True,
            collection_ids=(),
            platform_permissions=(),
            admin_permissions=ADMIN_PERMISSION_KEYS,
            area_collection_ids={},
        ),
    )
    return claims


async def test_an_admin_subject_without_platform_keys_can_create_one(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """Spec §Scenario: un Admin sin ninguna clave de plataforma crea un proyecto.

    The FIFTH elimination of the module docstring: ``require_scope("crear_proyectos")``
    403s the Admin, because ``is_permission_granted`` is ``not is_admin and ...``
    for a platform key. This positive control is what kills that factory now
    that the Admin is allowed to create.

    The owner is read back from the ROW, under the Admin's own RLS context: the
    requirement is that the project is the Admin's, not merely that a 201 came back.
    """
    client = client_factory(_admin_claims())
    body = _create_project(client, "Proyecto del Admin")

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": _ADMIN_SUB}
        )
        owner = (
            await app_conn.execute(
                sa.text("SELECT owner_user_id FROM personal_projects WHERE id = :id"),
                {"id": body["id"]},
            )
        ).scalar_one()
    assert owner == _ADMIN_SUB, f"the project MUST belong to the Admin, got owner={owner!r}"


class _SessionmakerThatMustNotOpen:
    """A sessionmaker that FAILS the test the moment anybody opens it."""

    def __init__(self) -> None:
        self.opened = 0

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        self.opened += 1
        raise AssertionError("the 403 MUST be decided before any database session is opened")


def test_a_member_without_the_key_is_refused_before_a_session_opens(client_factory: Any) -> None:
    """Design D5: the check is the FIRST line of the handler, before ``sm()``.

    Not named by the spec, a reinforcement of "403 sin que se cree nada": a
    check moved below the ``async with sm()`` would still refuse, and would
    still create nothing (the INSERT is after it), so the row-count assertion of
    ``test_create_project_forbidden_when_permission_is_off`` cannot see the move.
    A sessionmaker that raises when called can.
    """
    sm = _SessionmakerThatMustNotOpen()
    client = client_factory(_claims(sub=_USER_A, can_create=False))
    client._sm = sm  # noqa: SLF001 -- this test's whole point is the injected sessionmaker

    response = client.post("/personal-projects", json={"name": "Nope"}, headers=_BEARER)

    assert response.status_code == 403, response.text
    assert sm.opened == 0, "the handler opened a session before refusing"


# ---------------------------------------------------------------------------
# 2 — the listing, and the field that carries its order
# ---------------------------------------------------------------------------


def test_project_list_exposes_the_ordering_field(client_factory: Any) -> None:
    """Spec §Scenario: el campo de orden está en el payload.

    Two assertions, and the second is the one the requirement is about: *"Un
    orden que el cliente no puede reproducir con los datos recibidos MUST NOT
    considerarse implementado."* So it is not enough that the server sorted —
    the client must be able to RE-DERIVE the same order from the payload alone.
    Re-sorting the received list by the received field and comparing the id
    sequences is exactly that check, and it fails if ``updated_at`` is dropped
    from the projection.
    """
    client = client_factory(_claims(sub=_USER_A))
    created = [_create_project(client, f"Proyecto {i}") for i in range(3)]

    # Touch the FIRST one so the natural order is not the creation order —
    # otherwise a handler with no ORDER BY at all could pass by accident.
    client.patch(f"/personal-projects/{created[0]['id']}", json={"pinned": True}, headers=_BEARER)

    response = client.get("/personal-projects", headers=_BEARER)
    assert response.status_code == 200, response.text
    projects = response.json()["projects"]
    assert len(projects) >= 3

    assert all("updated_at" in p for p in projects), (
        "every element MUST carry the field that sustains the order"
    )
    assert [p["id"] for p in projects] == [
        p["id"] for p in sorted(projects, key=lambda p: p["updated_at"], reverse=True)
    ], "the returned order MUST be reproducible by sorting on the field that was sent"
    assert projects[0]["id"] == created[0]["id"], (
        "the just-touched project must be first — otherwise the ordering is creation "
        "order wearing an updated_at label"
    )


def test_pin_state_is_persisted_and_personal(client_factory: Any) -> None:
    """Spec §Scenario: el estado de fijado es personal y sobrevive a la recarga.

    "Survives the reload" is modelled as a SECOND request on a fresh client:
    the state has to come back out of Postgres, not out of anything the first
    response left in process memory.
    """
    client = client_factory(_claims(sub=_USER_A))
    project = _create_project(client, "Para fijar")

    patched = client.patch(
        f"/personal-projects/{project['id']}", json={"pinned": True}, headers=_BEARER
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["pinned"] is True

    reloaded = client_factory(_claims(sub=_USER_A)).get("/personal-projects", headers=_BEARER)
    assert reloaded.status_code == 200
    pinned = {p["id"]: p["pinned"] for p in reloaded.json()["projects"]}
    assert pinned[project["id"]] is True, "the pin must survive the reload"

    # Personal: user B does not even see the project, so it cannot see its pin.
    other = client_factory(_claims(sub=_USER_B)).get("/personal-projects", headers=_BEARER)
    assert other.status_code == 200
    assert project["id"] not in {p["id"] for p in other.json()["projects"]}


# ---------------------------------------------------------------------------
# 3 — strictly personal
# ---------------------------------------------------------------------------


def test_project_is_not_readable_by_another_user_same_area_and_level(
    client_factory: Any,
) -> None:
    """Spec §Scenario: otro usuario no ve el proyecto ni por API directa.

    B is given the IDENTICAL subject as A — same collections, same platform
    permissions — so the only difference between them is WHO they are. Anything
    less and a 404 could be produced by B lacking access to something else.

    404 and not 403: the requirement accepts either, and 404 is the one that
    does not confirm the id exists.
    """
    owner = client_factory(_claims(sub=_USER_A))
    project = _create_project(owner, "Privado de A")

    intruder = client_factory(_claims(sub=_USER_B))
    read = intruder.get(f"/personal-projects/{project['id']}", headers=_BEARER)
    assert read.status_code in (403, 404), read.text
    assert "Privado de A" not in read.text, "the name must never reach another user"

    renamed = intruder.patch(
        f"/personal-projects/{project['id']}", json={"name": "Robado"}, headers=_BEARER
    )
    assert renamed.status_code in (403, 404), renamed.text

    deleted = intruder.delete(f"/personal-projects/{project['id']}", headers=_BEARER)
    assert deleted.status_code in (403, 404), deleted.text

    # POSITIVE control: the row is alive and readable — by its owner. Without
    # this, all three assertions above would also pass against a project that
    # had simply been destroyed by the first call.
    still_there = owner.get(f"/personal-projects/{project['id']}", headers=_BEARER)
    assert still_there.status_code == 200, still_there.text
    assert still_there.json()["name"] == "Privado de A"


# ---------------------------------------------------------------------------
# 4 — grouping, and un-grouping, never destroy content
# ---------------------------------------------------------------------------


async def test_project_groups_conversations_across_areas_and_general(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """Spec §Scenario: un proyecto agrupa conversaciones de áreas distintas y de General.

    Three conversations that genuinely differ on the CONTENT axis — one per
    collection plus one with ``collection_id IS NULL``. The General one is the
    reason the association route cannot be nested under
    ``/collections/{collection_id}``: a General conversation has no collection, so
    there is no legal value for that segment and it would be unreachable.
    """
    client = client_factory(_claims(sub=_USER_A))
    project = _create_project(client, "Multi-area")

    async with app_conn.begin():
        conversation_ids = [
            await _seed_conversation(
                app_conn, owner_user_id=_USER_A, collection_id=_TECH_COLLECTION, title="Tech"
            ),
            await _seed_conversation(
                app_conn, owner_user_id=_USER_A, collection_id=_MARKETING_COLLECTION, title="Mkt"
            ),
            await _seed_conversation(
                app_conn, owner_user_id=_USER_A, collection_id=None, title="General"
            ),
        ]

    for conversation_id in conversation_ids:
        response = client.put(
            f"/personal-projects/{project['id']}/conversations/{conversation_id}",
            headers=_BEARER,
        )
        assert response.status_code == 204, response.text

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": _USER_A}
        )
        rows = (
            await app_conn.execute(
                sa.text(
                    "SELECT (SELECT e.area_id FROM conversation_scope_entries e "
                    "WHERE e.conversation_id = c.id ORDER BY e.position LIMIT 1) "
                    "FROM conversations c WHERE c.project_id = :p ORDER BY c.title"
                ),
                {"p": project["id"]},
            )
        ).fetchall()

    assert len(rows) == 3, "all three must be grouped"
    assert sum(1 for r in rows if r[0] is None) == 1, "the General one must be in there"
    assert len({str(r[0]) for r in rows if r[0] is not None}) == 2, (
        "the two collection-bound ones must come from DIFFERENT collections — if they "
        "did not, this test would not be about crossing areas at all"
    )


async def test_removing_conversation_from_project_keeps_it_in_history(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """Spec §Scenario: quitar una conversación la deja en el historial general.

    UC-P3. Three in, one out, two left — and the removed one is asserted to be
    reachable through ``GET /conversations``, which is the *historial general
    del usuario* the requirement names as the place it returns to. Asserting
    only that the row still exists would not prove the user can find it again.
    """
    client = client_factory(_claims(sub=_USER_A))
    project = _create_project(client, "Para quitar")

    async with app_conn.begin():
        conversation_ids = [
            await _seed_conversation(
                app_conn,
                owner_user_id=_USER_A,
                collection_id=_TECH_COLLECTION,
                title=f"Quitar {i}",
            )
            for i in range(3)
        ]
    for conversation_id in conversation_ids:
        assert (
            client.put(
                f"/personal-projects/{project['id']}/conversations/{conversation_id}",
                headers=_BEARER,
            ).status_code
            == 204
        )

    removed = conversation_ids[0]
    response = client.delete(
        f"/personal-projects/{project['id']}/conversations/{removed}", headers=_BEARER
    )
    assert response.status_code == 204, response.text

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": _USER_A}
        )
        remaining = (
            await app_conn.execute(
                sa.text("SELECT id FROM conversations WHERE project_id = :p"),
                {"p": project["id"]},
            )
        ).fetchall()
    assert len(remaining) == 2, "the project must be left with exactly two"
    assert removed not in {str(r[0]) for r in remaining}

    history = client.get("/conversations", headers=_BEARER)
    assert history.status_code == 200, history.text
    assert removed in {c["id"] for c in history.json()["conversations"]}, (
        "the removed conversation MUST still be reachable in the general history — "
        "un-grouping undoes the grouping and nothing else"
    )


async def test_deleting_a_project_returns_its_conversations_to_the_history(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """Spec §Scenario: eliminar el proyecto no borra ninguna conversación (API half).

    The database half lives in ``test_personal_projects_migration.py``; this one
    proves the ENDPOINT rides that guarantee instead of doing its own cascade,
    which is what would quietly reintroduce content deletion later.
    """
    client = client_factory(_claims(sub=_USER_A))
    project = _create_project(client, "A eliminar")

    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=_USER_A, collection_id=_TECH_COLLECTION, title="Sobrevive"
        )
    assert (
        client.put(
            f"/personal-projects/{project['id']}/conversations/{conversation_id}",
            headers=_BEARER,
        ).status_code
        == 204
    )

    response = client.delete(f"/personal-projects/{project['id']}", headers=_BEARER)
    assert response.status_code == 204, response.text
    assert client.get(f"/personal-projects/{project['id']}", headers=_BEARER).status_code == 404

    history = client.get("/conversations", headers=_BEARER)
    assert conversation_id in {c["id"] for c in history.json()["conversations"]}


async def test_a_conversation_cannot_be_attached_to_a_colleagues_project(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """The association MUST resolve the project under RLS, not just trust the FK.

    This is the hole the composite FK does NOT close, and it is worth its own
    test because the reasoning is counter-intuitive: foreign-key validation is
    NOT subject to RLS, so ``UPDATE conversations SET project_id = :pid`` with a
    colleague's project id would SUCCEED — the id exists in the same
    organization, which is all the constraint checks.

    Nothing leaks (B could never read A's project, and A could never read B's
    conversation), so this is not a sharing bug. It is a write across the
    personal boundary, and the requirement's *"MUST NOT existir ningún camino"*
    does not carve out writes that happen to be invisible.

    The fix is a single statement whose ``EXISTS`` runs under the caller's own
    policy, so there is no window between checking and writing.
    """
    owner = client_factory(_claims(sub=_USER_A))
    project = _create_project(owner, "De A, otra vez")

    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=_USER_B, collection_id=_TECH_COLLECTION, title="De B"
        )

    intruder = client_factory(_claims(sub=_USER_B))
    response = intruder.put(
        f"/personal-projects/{project['id']}/conversations/{conversation_id}", headers=_BEARER
    )
    assert response.status_code == 404, response.text

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": _USER_B}
        )
        row = (
            await app_conn.execute(
                sa.text("SELECT project_id FROM conversations WHERE id = :id"),
                {"id": conversation_id},
            )
        ).first()
    assert row is not None
    assert row[0] is None, (
        "B's conversation must NOT have been attached to A's project: the handler has to "
        "resolve the project under RLS, because the composite FK only checks the org"
    )

    # POSITIVE control: the same call, from the project's owner, works. Without
    # it, a handler that rejected EVERY association would pass the assertion
    # above while breaking the feature.
    async with app_conn.begin():
        own_conversation = await _seed_conversation(
            app_conn, owner_user_id=_USER_A, collection_id=_TECH_COLLECTION, title="De A"
        )
    assert (
        owner.put(
            f"/personal-projects/{project['id']}/conversations/{own_conversation}",
            headers=_BEARER,
        ).status_code
        == 204
    )


# ---------------------------------------------------------------------------
# 6 - the destruction RADIUS of the two DELETE routes
#     (conversation-endpoints
#      radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva)
# ---------------------------------------------------------------------------


async def _seed_turns(
    conn: AsyncConnection, *, conversation_id: str, owner_user_id: str, how_many: int
) -> None:
    """Seed ``how_many`` turns, base 0, on an already-seeded conversation.

    Turns are what makes "destroys nothing" checkable at all: the conversation
    row surviving while its transcript was cascaded away would be the same loss
    from the user's side, and a test that only counted conversations could not
    tell the two apart.
    """
    for turn_index in range(how_many):
        await conn.execute(
            sa.text(
                "INSERT INTO conversation_messages "
                "(id, org_id, owner_user_id, conversation_id, turn_index, question, answer) "
                "VALUES (:id, :org, :sub, :cid, :idx, :q, :a)"
            ),
            {
                "id": str(uuid.uuid4()),
                "org": _ORG_ID,
                "sub": owner_user_id,
                "cid": conversation_id,
                "idx": turn_index,
                "q": f"pregunta {turn_index}",
                "a": f"respuesta {turn_index}",
            },
        )


async def test_detaching_a_conversation_from_a_project_destroys_nothing(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """Spec conversation-endpoints Scenario: desagrupar no destruye nada.

    ``DELETE /personal-projects/{id}/conversations/{id}`` answers a DELETE and
    destroys NOTHING - its statement is ``UPDATE conversations SET project_id =
    NULL``. That is why the destructive-route inventory
    (``tests/unit/test_destructive_route_authorization.py``) declares it
    ``destroys_rows=False`` and why it MUST NOT be made to demand a deletion
    capability. Without this test that column is prose no assertion holds up.

    Distinct from ``test_removing_conversation_from_project_keeps_it_in_history``
    (personal-projects UC-P3), which proves the conversation is REACHABLE again
    from the general history. This one proves nothing was DESTROYED: the row
    survives, its three turns survive, and the only change is the null
    ``project_id``.
    """
    client = client_factory(_claims(sub=_USER_A))
    project = _create_project(client, "Desagrupar no destruye")

    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn,
            owner_user_id=_USER_A,
            collection_id=_TECH_COLLECTION,
            title="Con tres turnos",
        )
        await _seed_turns(
            app_conn, conversation_id=conversation_id, owner_user_id=_USER_A, how_many=3
        )

    assert (
        client.put(
            f"/personal-projects/{project['id']}/conversations/{conversation_id}",
            headers=_BEARER,
        ).status_code
        == 204
    )

    response = client.delete(
        f"/personal-projects/{project['id']}/conversations/{conversation_id}", headers=_BEARER
    )
    assert response.status_code == 204, response.text

    # Read AFTER the request's transaction closed, so this observes committed
    # state and not something the handler could still roll back.
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": _USER_A}
        )
        rows = (
            await app_conn.execute(
                sa.text("SELECT project_id FROM conversations WHERE id = :cid"),
                {"cid": conversation_id},
            )
        ).fetchall()
        turns = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM conversation_messages WHERE conversation_id = :cid"),
                {"cid": conversation_id},
            )
        ).scalar_one()

    assert len(rows) == 1, (
        "the conversation row MUST still exist - un-grouping destroys nothing, and a route "
        "that deleted it would be a destructive route the inventory declares as non-destructive"
    )
    assert rows[0][0] is None, "the only change MUST be the null project_id"
    assert turns == 3, (
        f"all three turns MUST survive: losing the transcript is the same loss to the user as "
        f"losing the conversation; found {turns}"
    )

    history = client.get("/conversations", headers=_BEARER)
    assert history.status_code == 200, history.text
    assert conversation_id in {c["id"] for c in history.json()["conversations"]}, (
        "and it MUST be reachable in the general history of its owner"
    )


async def test_deleting_a_personal_project_leaves_its_conversations_intact(
    client_factory: Any, app_conn: AsyncConnection
) -> None:
    """Spec conversation-endpoints Scenario: eliminar un proyecto personal no
    destruye sus conversaciones.

    ``DELETE /personal-projects/{id}`` DOES destroy a row - the grouping - and
    the inventory declares exactly that: content is never in its radius. Two
    conversations, not one, because a cascade that took "the last one" would
    survive a single-conversation test.

    Distinct from ``test_deleting_a_project_returns_its_conversations_to_the_history``,
    which asserts the API half of the return-to-history guarantee with one
    conversation and no turns.
    """
    client = client_factory(_claims(sub=_USER_A))
    project = _create_project(client, "Dos adentro")

    async with app_conn.begin():
        conversation_ids = [
            await _seed_conversation(
                app_conn,
                owner_user_id=_USER_A,
                collection_id=_TECH_COLLECTION,
                title=f"Intacta {i}",
            )
            for i in range(2)
        ]
        for conversation_id in conversation_ids:
            await _seed_turns(
                app_conn, conversation_id=conversation_id, owner_user_id=_USER_A, how_many=2
            )

    for conversation_id in conversation_ids:
        assert (
            client.put(
                f"/personal-projects/{project['id']}/conversations/{conversation_id}",
                headers=_BEARER,
            ).status_code
            == 204
        )

    response = client.delete(f"/personal-projects/{project['id']}", headers=_BEARER)
    assert response.status_code == 204, response.text

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": _USER_A}
        )
        projects_left = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM personal_projects WHERE id = :p"),
                {"p": project["id"]},
            )
        ).scalar_one()
        survivors = (
            await app_conn.execute(
                sa.text(
                    "SELECT id::text, project_id FROM conversations "
                    "WHERE id = ANY(CAST(:ids AS uuid[]))"
                ),
                {"ids": conversation_ids},
            )
        ).fetchall()
        turns = (
            await app_conn.execute(
                sa.text(
                    "SELECT count(*) FROM conversation_messages "
                    "WHERE conversation_id = ANY(CAST(:ids AS uuid[]))"
                ),
                {"ids": conversation_ids},
            )
        ).scalar_one()

    assert projects_left == 0, "the project row MUST be gone - that IS what the route destroys"
    assert {row[0] for row in survivors} == set(conversation_ids), (
        f"both conversations MUST survive intact; found {survivors!r}"
    )
    assert all(row[1] is None for row in survivors), (
        f"and each MUST be back in the general history, with a null project_id, by the "
        f"database's ON DELETE SET NULL and not by anything the handler does; found {survivors!r}"
    )
    assert turns == 4, f"and every turn of both MUST survive; found {turns}"

    history = client.get("/conversations", headers=_BEARER)
    assert history.status_code == 200, history.text
    assert set(conversation_ids) <= {c["id"] for c in history.json()["conversations"]}
