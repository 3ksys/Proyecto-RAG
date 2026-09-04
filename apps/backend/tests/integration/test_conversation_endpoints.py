"""Integration tests: the four conversation routes over real Postgres and real RLS.

Spec: conversation-endpoints
  §guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion (connection-level half)
  §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad
  §detalle-de-conversacion-con-turnos-acotados-por-limit
  §renombrado-autoriza-con-action-read-desvio-declarado
  §conversacion-invisible-por-rls-responde-404-no-403
  §handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio

Precedents: ``test_delete_source_endpoint.py`` (production app + a REAL
sessionmaker against the testcontainer, with ``get_auth_port`` mocked and the
REAL ``RbacService`` left in place) and ``test_list_sources_rls.py`` (module
container, ``mobeats_app`` role).

WHY THE REAL ``RbacService`` AND A MOCKED ``AuthPort``
-----------------------------------------------------
The claims are what a verified token WOULD produce, so no JWT machinery is
needed; authorization itself stays real, which is the only way
``test_conversation_route_with_foreign_project_id_returns_403`` can prove
anything. Mocking RBAC too would make that test assert its own mock.

WHAT IS HERE AND WHAT IS IN THE UNIT FILE
-----------------------------------------
Here: RLS actually hiding another owner's row, real activity ordering, the
most-recent-window scenario, the rename lifting a conversation, and the
statement-level corroboration of the empty-``sub`` guard. All of it needs
Postgres.

In ``tests/unit/test_conversations_endpoint.py``: route nesting, the OpenAPI
error contract, the ``limit``/``title`` bounds, the response models' inability to
carry ``owner_user_id``/``org_id``, the GUC-before-SQL ordering, and the 404-not-403
MAPPING. Those are decidable without a container and therefore cannot skip
themselves away.

THESE TESTS DO NOT RUN WITHOUT DOCKER, AND THAT IS THE POINT OF THE GATE
-----------------------------------------------------------------------
``tests/support/integration_gate.py`` prints an always-on summary line when
integration tests skip and, with ``KB_REQUIRE_INTEGRATION=1``, turns the skip
into a failure that names every node id. Read this file's result as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_conversation_endpoints.py

reporting ``N passed / 0 skipped``, or do not read it as a result at all.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy import event as sa_event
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

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_ORG_ID = str(uuid.uuid4())
_PROJECT_ID = str(uuid.uuid4())
_OTHER_PROJECT_ID = str(uuid.uuid4())
_FOREIGN_PROJECT_ID = str(uuid.uuid4())

_OWNER_A = "auth0|endpoints-owner-a"
_OWNER_B = "auth0|endpoints-owner-b"

_BEARER = {"Authorization": "Bearer some.valid.token"}
_PROBLEM_CT = "application/problem+json"
_RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}


# ---------------------------------------------------------------------------
# Container + tenancy
# ---------------------------------------------------------------------------


async def _seed_tenancy(owner_url: str) -> None:
    """One organization, three projects. ``_FOREIGN_PROJECT_ID`` exists but is
    never in anybody's claims — that is what makes the 403 test a real
    membership check rather than a check against a non-existent id."""
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": _ORG_ID, "n": "Endpoints Org"},
        )
        for project_id, name in (
            (_PROJECT_ID, "Endpoints Project"),
            (_OTHER_PROJECT_ID, "Endpoints Other Project"),
            (_FOREIGN_PROJECT_ID, "Endpoints Foreign Project"),
        ):
            await conn.execute(
                sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": project_id, "org": _ORG_ID, "n": name},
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


def _claims(
    *,
    sub: str = _OWNER_A,
    role: str = "analyst",
    project_ids: tuple[str, ...] = (_PROJECT_ID, _OTHER_PROJECT_ID),
) -> Claims:
    return make_claims(
        _ORG_ID,
        project_ids,
        roles=dict.fromkeys(project_ids, role),
        sub=sub,
    )


@pytest.fixture
def client_factory(app_engine_url: str) -> Iterator[Any]:
    """Build a ``TestClient`` for arbitrary claims, sharing one real engine.

    The engine is created once per test and disposed in teardown, so each test
    gets its own pool and a leaked ``SET LOCAL`` from one test cannot influence
    the next.
    """
    from mobeats_kb.api.main import app

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    created: list[TestClient] = []

    def _build(claims: Claims | None) -> TestClient:
        from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker

        app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
        app.dependency_overrides[get_rbac_service] = RbacService  # the REAL service
        app.dependency_overrides[get_sessionmaker] = lambda: sm
        tc = TestClient(app, raise_server_exceptions=False)
        created.append(tc)
        return tc

    try:
        yield _build
    finally:
        app.dependency_overrides.clear()
        for tc in created:
            tc.close()
        asyncio.run(engine.dispose())


# ---------------------------------------------------------------------------
# Seed helpers (raw SQL: these fixtures need explicit turn indexes and
# explicit updated_at values, which the adapter deliberately does not allow)
# ---------------------------------------------------------------------------


async def _seed_conversation(
    conn: AsyncConnection,
    *,
    owner_user_id: str,
    project_id: str = _PROJECT_ID,
    title: str = "Seeded conversation",
    updated_at: datetime | None = None,
) -> str:
    conversation_id = str(uuid.uuid4())
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    await conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    if updated_at is None:
        await conn.execute(
            sa.text(
                "INSERT INTO conversations (id, org_id, collection_id, owner_user_id, title) "
                "VALUES (:id, :org, :proj, :sub, :title)"
            ),
            {
                "id": conversation_id,
                "org": _ORG_ID,
                "proj": project_id,
                "sub": owner_user_id,
                "title": title,
            },
        )
    else:
        await conn.execute(
            sa.text(
                "INSERT INTO conversations "
                "(id, org_id, collection_id, owner_user_id, title, created_at, updated_at) "
                "VALUES (:id, :org, :proj, :sub, :title, :ts, :ts)"
            ),
            {
                "id": conversation_id,
                "org": _ORG_ID,
                "proj": project_id,
                "sub": owner_user_id,
                "title": title,
                "ts": updated_at,
            },
        )
    return conversation_id


async def _seed_general_conversation(
    conn: AsyncConnection,
    *,
    owner_user_id: str,
    title: str = "General conversation",
) -> str:
    """Seed a conversation in GENERAL mode: ``collection_id IS NULL``.

    Raw SQL and not ``_seed_conversation(project_id=None)``: the two rows differ
    in ``scope_kind`` too, and the CHECK added by ``b5c6d7e8f9a0`` ties the pair
    (``general`` requires ``area_id IS NULL``). Writing it out here keeps the
    shape of a General row explicit at the seed, so a test reading NULL never
    has to wonder whether the fixture merely forgot the collection.

    Unit 3.5 is what will make the PRODUCT create these rows. Until then this
    fixture is the only writer, and that is on purpose: the axis move must be
    verifiable BEFORE the feature that depends on it exists, or it ships blind.
    """
    conversation_id = str(uuid.uuid4())
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    await conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await conn.execute(
        sa.text(
            "INSERT INTO conversations "
            "(id, org_id, collection_id, owner_user_id, title, scope_kind, area_id) "
            "VALUES (:id, :org, NULL, :sub, :title, 'general', NULL)"
        ),
        {"id": conversation_id, "org": _ORG_ID, "sub": owner_user_id, "title": title},
    )
    return conversation_id


async def _seed_turn(
    conn: AsyncConnection,
    *,
    owner_user_id: str,
    conversation_id: str,
    turn_index: int,
    question: str,
    answer: str | None = "an answer",
    confidence: float | None = 0.78,
    retrieval_agreement: float | None = 0.78,
) -> str:
    """Seed ONE turn at an EXPLICIT ``turn_index``.

    Explicit indexes matter for the window scenario: the spec numbers its three
    turns 1/2/3 while the adapter numbers from 0, and mixing the two numberings
    makes the most important scenario of the phase ambiguous. Seeding by raw SQL
    fixes the values, and the assertions then talk about "the two most recent of
    the three seeded" rather than about absolute numbers.
    """
    message_id = str(uuid.uuid4())
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    await conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await conn.execute(
        sa.text(
            "INSERT INTO conversation_messages "
            "(id, org_id, owner_user_id, conversation_id, turn_index, question, answer, "
            "confidence, retrieval_agreement) "
            "VALUES (:id, :org, :sub, :cid, :idx, :q, :a, :c, :ra)"
        ),
        {
            "id": message_id,
            "org": _ORG_ID,
            "sub": owner_user_id,
            "cid": conversation_id,
            "idx": turn_index,
            "q": question,
            "a": answer,
            "c": confidence,
            "ra": retrieval_agreement,
        },
    )
    return message_id


def _assert_problem_json(resp: Any, expected_status: int) -> dict[str, Any]:
    assert resp.status_code == expected_status, (
        f"expected {expected_status}, got {resp.status_code}. Body: {resp.text}"
    )
    assert _PROBLEM_CT in resp.headers.get("content-type", "")
    body = resp.json()
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"RFC 7807 body MUST have EXACTLY {_RFC7807_KEYS}, got {set(body.keys())!r}"
    )
    return body


def _list_path(project_id: str = _PROJECT_ID) -> str:
    return f"/projects/{project_id}/conversations"


def _person_list_path(collection_id: str | None = None, project_id: str | None = None) -> str:
    """The listing whose axis is the PERSON, with TWO optional, independent filters.

    Both ``None`` returns the caller's whole history -- including the General
    conversations, whose ``collection_id`` is NULL and which therefore appear in
    no listing of any collection at all.

    The query string is assembled from whichever filters were asked for rather
    than emitting empty parameters: ``?project_id=`` is a present-but-blank
    value, which is a different request from an absent filter and would let a
    422 or a silent no-op masquerade as "no filter".
    """
    params = [
        f"{name}={value}"
        for name, value in (("collection_id", collection_id), ("project_id", project_id))
        if value is not None
    ]
    return "/conversations" + ("?" + "&".join(params) if params else "")


def _ids(resp: Any) -> list[str]:
    assert resp.status_code == 200, resp.text
    return [item["id"] for item in resp.json()["conversations"]]


def _detail_path(conversation_id: str, project_id: str = _PROJECT_ID) -> str:
    return f"/projects/{project_id}/conversations/{conversation_id}"


# ---------------------------------------------------------------------------
# 5.7 — listing
# ---------------------------------------------------------------------------


async def test_list_conversations_returns_narrow_projection_ordered_by_updated_at_desc(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: listado devuelve la proyección angosta ordenada por actividad.

    Three conversations with EXPLICIT, distinct ``updated_at`` values, so the
    expected order is unambiguous rather than a function of insert timing. Each
    element must carry exactly the FIVE projection keys — no more, which is where
    an identity leak would show up, and no fewer, which is what #2b-2 depends on.

    Body modified (same property, fifth key): the projection grew ``project_id``,
    the personal grouper UC-P3 needs. The equality is what makes this a contract
    assertion instead of a smoke test, so it had to move with the contract.
    """
    project = str(uuid.uuid4())
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, 'Ordered')"),
            {"id": project, "org": _ORG_ID},
        )
        oldest = await _seed_conversation(
            app_conn,
            owner_user_id=_OWNER_A,
            project_id=project,
            title="oldest",
            updated_at=datetime(2026, 8, 1, 9, 0, tzinfo=UTC),
        )
        middle = await _seed_conversation(
            app_conn,
            owner_user_id=_OWNER_A,
            project_id=project,
            title="middle",
            updated_at=datetime(2026, 8, 10, 9, 0, tzinfo=UTC),
        )
        newest = await _seed_conversation(
            app_conn,
            owner_user_id=_OWNER_A,
            project_id=project,
            title="newest",
            updated_at=datetime(2026, 8, 20, 9, 0, tzinfo=UTC),
        )
        await _seed_turn(
            app_conn,
            owner_user_id=_OWNER_A,
            conversation_id=middle,
            turn_index=0,
            question="one turn on the middle conversation",
        )

    client = client_factory(_claims(project_ids=(project, _PROJECT_ID, _OTHER_PROJECT_ID)))
    resp = client.get(_list_path(project), headers=_BEARER)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert list(body) == ["conversations"], f"unexpected top-level keys: {list(body)!r}"
    ids = [item["id"] for item in body["conversations"]]
    assert ids == [newest, middle, oldest], (
        f"the list MUST be updated_at DESC; got {ids!r} for "
        f"newest={newest!r} middle={middle!r} oldest={oldest!r}"
    )
    for item in body["conversations"]:
        assert set(item) == {"id", "title", "updated_at", "message_count", "project_id"}, (
            f"each element MUST carry exactly the five projection keys; got {sorted(item)!r}"
        )
        assert "collection_id" not in item, (
            "collection_id is declared OUT OF SCOPE for this projection; adding it for symmetry "
            "with project_id would be inert structure"
        )
    counts = {item["id"]: item["message_count"] for item in body["conversations"]}
    assert counts[middle] == 1, f"the middle conversation has one turn; got {counts[middle]}"
    assert counts[newest] == 0, (
        f"a conversation with no turns MUST still appear with message_count 0; got {counts[newest]}"
    )


async def test_list_conversations_collection_filter_returns_only_that_collection(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el filtro por colección devuelve sólo las de esa colección.

    Reapuntado desde ``test_list_conversations_is_scoped_per_project``. The
    property it pinned -- that the collection axis ACTUALLY NARROWS -- is kept;
    what stops being asserted is that the collection PARTITIONS the history. It
    does not: a personal project groups conversations from different areas, and a
    General one belongs to no collection at all, so a history partitioned by
    collection could return neither anywhere.

    A fresh owner per run: the container is module scoped and this listing is now
    keyed by PERSON, so a shared subject would make the result depend on which
    other tests already ran.
    """
    owner = f"auth0|filter-{uuid.uuid4()}"
    async with app_conn.begin():
        in_first = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_PROJECT_ID, title="in collection one"
        )
        in_second = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_OTHER_PROJECT_ID, title="in collection two"
        )

    client = client_factory(_claims(sub=owner))
    first_ids = set(_ids(client.get(_person_list_path(_PROJECT_ID), headers=_BEARER)))
    second_ids = set(_ids(client.get(_person_list_path(_OTHER_PROJECT_ID), headers=_BEARER)))

    assert first_ids == {in_first}, (
        f"the filtered list MUST contain exactly that collection's; got {sorted(first_ids)!r}"
    )
    assert second_ids == {in_second}, (
        f"the filtered list MUST contain exactly that collection's; got {sorted(second_ids)!r}"
    )
    assert first_ids & second_ids == set(), (
        f"no conversation may appear in both; both contained {sorted(first_ids & second_ids)!r}"
    )


async def test_a_general_conversation_appears_in_its_owners_list(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: una conversación General aparece en el listado de su dueño.

    THE TEST THAT MAKES UNIDAD 3.5 OPERABLE, AND THE ONE THAT WAS MISSING.
    A General conversation has ``collection_id IS NULL``, and the listing used to
    filter ``c.collection_id = :collection_id`` unconditionally -- ``= NULL`` is
    never true in SQL, so such a row appeared in NO listing of ANY collection.
    ``/query`` in General mode would create a conversation the owner loses the
    moment the page reloads, and every other test in this suite would stay green
    while that happened.

    The negative control is the load-bearing half: the SAME id MUST be absent
    from the collection-filtered listing. Without it, an implementation that
    ignored the filter entirely would pass the positive assertion and destroy the
    filter for everyone.

    The detail, rename and delete round trip is asserted too, because the
    requirement says the id must RESOLVE there as well and those handlers carry
    their own copies of the identity predicate -- a listing that finds the row
    while the detail 404s is a half-fixed feature.
    """
    owner = f"auth0|general-listed-{uuid.uuid4()}"
    async with app_conn.begin():
        general = await _seed_general_conversation(
            app_conn, owner_user_id=owner, title="A General conversation"
        )
        in_collection = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_PROJECT_ID, title="In a collection"
        )

    client = client_factory(_claims(sub=owner))

    unfiltered = _ids(client.get(_person_list_path(), headers=_BEARER))
    assert general in unfiltered, (
        "a General conversation (collection_id IS NULL) MUST appear in its owner's history; "
        f"got {unfiltered!r}. This is the row the owner would otherwise lose on reload"
    )
    assert in_collection in unfiltered, (
        "the unfiltered history MUST also contain the collection-bound ones"
    )

    filtered = _ids(client.get(_person_list_path(_PROJECT_ID), headers=_BEARER))
    assert general not in filtered, (
        "the General row MUST NOT leak into a collection's list -- it belongs to no "
        f"collection; got {filtered!r}. Without this assertion an implementation that "
        "ignored the filter would pass the one above"
    )

    detail = client.get(_detail_path(general), headers=_BEARER)
    assert detail.status_code == 200, (
        f"the same id MUST resolve in the detail; got {detail.status_code}: {detail.text}"
    )
    renamed = client.patch(
        _detail_path(general), json={"title": "Renamed General"}, headers=_BEARER
    )
    assert renamed.status_code == 200, (
        f"the same id MUST resolve in the rename; got {renamed.status_code}: {renamed.text}"
    )
    deleted = client.delete(_detail_path(general), headers=_BEARER)
    assert deleted.status_code == 204, (
        f"the same id MUST resolve in the delete; got {deleted.status_code}: {deleted.text}"
    )
    assert general not in _ids(client.get(_person_list_path(), headers=_BEARER))


async def test_unfiltered_list_is_a_strict_superset_of_the_filtered_one(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el listado sin filtro es un superconjunto estricto del filtrado.

    Positive control of the filter test. Without it, an implementation that
    IGNORES the filter and one that ALWAYS applies it both pass the disjointness
    scenario by different routes, and neither is distinguishable from the correct
    one. Strictness is what separates them: the unfiltered list must contain
    something the filtered one does not.
    """
    owner = f"auth0|superset-{uuid.uuid4()}"
    async with app_conn.begin():
        in_one = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_PROJECT_ID, title="col-1"
        )
        in_two = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_OTHER_PROJECT_ID, title="col-2"
        )
        general = await _seed_general_conversation(app_conn, owner_user_id=owner)

    client = client_factory(_claims(sub=owner))
    unfiltered = set(_ids(client.get(_person_list_path(), headers=_BEARER)))
    filtered = set(_ids(client.get(_person_list_path(_PROJECT_ID), headers=_BEARER)))

    assert unfiltered == {in_one, in_two, general}, (
        f"the unfiltered history MUST contain ALL three, General included; got {sorted(unfiltered)!r}"
    )
    assert filtered == {in_one}, (
        f"the filtered list MUST contain only col-1's; got {sorted(filtered)!r}"
    )
    assert filtered < unfiltered, (
        "the filtered list MUST be a STRICT subset -- equal sets would mean the filter did "
        f"nothing; filtered={sorted(filtered)!r} unfiltered={sorted(unfiltered)!r}"
    )


async def test_nested_route_matches_the_person_list_filtered_by_that_collection(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: la ruta anidada es el listado filtrado, no una implementación aparte.

    The requirement is a MUST about IMPLEMENTATION and not merely about results:
    *"MUST NOT ser una implementacion distinta: dos caminos con la misma promesa
    son dos lugares donde divergir."* The router makes that true by construction
    (one shared function), and this asserts it end to end, over Postgres, with the
    SAME limit -- because two statements that agree today are exactly what
    diverges later.

    Compared as whole BODIES and not as id sets: ``message_count`` and
    ``updated_at`` are part of the projection, and a second implementation could
    return the same ids with a different count.
    """
    owner = f"auth0|nested-vs-person-{uuid.uuid4()}"
    async with app_conn.begin():
        first = await _seed_conversation(
            app_conn,
            owner_user_id=owner,
            project_id=_PROJECT_ID,
            title="older",
            updated_at=datetime(2026, 8, 1, 9, 0, tzinfo=UTC),
        )
        await _seed_conversation(
            app_conn,
            owner_user_id=owner,
            project_id=_PROJECT_ID,
            title="newer",
            updated_at=datetime(2026, 8, 5, 9, 0, tzinfo=UTC),
        )
        await _seed_turn(
            app_conn,
            owner_user_id=owner,
            conversation_id=first,
            turn_index=0,
            question="a turn, so message_count is not uniformly zero",
        )
        # A row in ANOTHER collection and a General one, so "identical" is not
        # satisfied by both routes returning the caller's entire history.
        await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_OTHER_PROJECT_ID, title="elsewhere"
        )
        await _seed_general_conversation(app_conn, owner_user_id=owner)

    client = client_factory(_claims(sub=owner))
    nested = client.get(f"{_list_path(_PROJECT_ID)}?limit=7", headers=_BEARER)
    person = client.get(f"{_person_list_path(_PROJECT_ID)}&limit=7", headers=_BEARER)

    assert nested.status_code == 200, nested.text
    assert person.status_code == 200, person.text
    assert nested.json() == person.json(), (
        "the nested route MUST be the person listing filtered by its path collection, "
        f"byte for byte; nested={nested.json()} person={person.json()}"
    )
    assert len(nested.json()["conversations"]) == 2, (
        "the fixture must actually exercise the filter -- otherwise the comparison above "
        f"could pass over two empty lists; got {nested.json()}"
    )


async def test_list_conversations_excludes_other_owners_same_org(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el listado no incluye conversaciones de otro dueño de la misma organización.

    The org axis agrees for both callers, so only ``owner_user_id`` can separate
    them. Each caller's own row is asserted present FIRST, so "does not see the
    other" cannot be satisfied by an empty list.
    """
    project = str(uuid.uuid4())
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, 'Two owners')"),
            {"id": project, "org": _ORG_ID},
        )
        a_conversation = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, project_id=project, title="A's"
        )
        b_conversation = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_B, project_id=project, title="B's"
        )

    pids = (project, _PROJECT_ID)
    client_a = client_factory(_claims(sub=_OWNER_A, project_ids=pids))
    a_ids = {
        item["id"]
        for item in client_a.get(_list_path(project), headers=_BEARER).json()["conversations"]
    }

    client_b = client_factory(_claims(sub=_OWNER_B, project_ids=pids))
    b_ids = {
        item["id"]
        for item in client_b.get(_list_path(project), headers=_BEARER).json()["conversations"]
    }

    assert a_conversation in a_ids, "owner A must see its own conversation"
    assert b_conversation in b_ids, "owner B must see its own conversation"
    assert b_conversation not in a_ids, "owner A saw owner B's conversation in the same org"
    assert a_conversation not in b_ids, "owner B saw owner A's conversation in the same org"


def test_list_conversations_without_token_returns_401(client_factory: Any) -> None:
    """spec §Scenario: sin token responde 401.

    401, not 403 and not an empty 200: no credentials at all is an authentication
    failure, and an empty list would be indistinguishable from "you have no
    conversations".
    """
    client = client_factory(None)
    _assert_problem_json(client.get(_list_path(), headers=_BEARER), 401)


# ---------------------------------------------------------------------------
# 5.7 — detail
# ---------------------------------------------------------------------------


async def test_get_conversation_detail_returns_turns_ordered_by_turn_index_asc(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el detalle devuelve los turnos en orden ascendente.

    Seeded OUT of order on purpose (2, 0, 1), so a handler that simply echoed
    insertion order would fail. Note this scenario CANNOT fail for the window
    reason — with three turns and the default limit of 50 both ASC and DESC+
    reverse return the same thing. That property has its own scenario below.
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, title="ordered turns"
        )
        for turn_index, question in ((2, "third"), (0, "first"), (1, "second")):
            await _seed_turn(
                app_conn,
                owner_user_id=_OWNER_A,
                conversation_id=conversation_id,
                turn_index=turn_index,
                question=question,
            )

    client = client_factory(_claims())
    resp = client.get(_detail_path(conversation_id), headers=_BEARER)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [turn["turn_index"] for turn in body["turns"]] == [0, 1, 2]
    assert [turn["question"] for turn in body["turns"]] == ["first", "second", "third"]


async def test_detail_window_is_the_most_recent_turns_not_the_oldest(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: la ventana acotada es la más reciente, no la más vieja (task 5.8a).

    THE scenario that distinguishes the two implementations. Three turns, an
    explicit ``limit=2``: the answer MUST be the two MOST RECENT of the three
    seeded, in ascending order, and MUST NOT include the oldest. An
    ``ORDER BY turn_index ASC LIMIT 2`` implementation returns the two OLDEST and
    fails here — that is the whole reason the scenario exists.

    Fixture numbering is fixed EXPLICITLY (1, 2, 3 by raw SQL) and the assertions
    are written positionally against those seeded values, because the spec numbers
    its turns from 1 while the adapter numbers from 0
    (``COALESCE(MAX(m.turn_index) + 1, 0)``) and mixing the two numberings would
    make this scenario ambiguous.

    ``limit=2`` over three seeded turns rather than 51 turns with the default: the
    property that matters is ``turns > limit``, not an absolute count, and a
    51-row fixture is slow for no extra proof.
    """
    seeded_indexes = (1, 2, 3)
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, title="window scenario"
        )
        for turn_index in seeded_indexes:
            await _seed_turn(
                app_conn,
                owner_user_id=_OWNER_A,
                conversation_id=conversation_id,
                turn_index=turn_index,
                question=f"turn {turn_index}",
            )

    client = client_factory(_claims())
    resp = client.get(f"{_detail_path(conversation_id)}?limit=2", headers=_BEARER)

    assert resp.status_code == 200, resp.text
    returned = [turn["turn_index"] for turn in resp.json()["turns"]]
    expected = list(seeded_indexes[-2:])  # the two MOST RECENT of the three seeded
    assert returned == expected, (
        f"?limit=2 over turns {list(seeded_indexes)!r} MUST return the two most recent, ascending: "
        f"expected {expected!r}, got {returned!r}. Returning {list(seeded_indexes[:2])!r} means the "
        f"page is ORDER BY turn_index ASC LIMIT and opens the conversation at its oldest turns."
    )
    assert seeded_indexes[0] not in returned, (
        f"the oldest seeded turn ({seeded_indexes[0]}) MUST NOT be in the page; got {returned!r}"
    )


async def test_detail_before_cursor_pages_backwards_through_the_turns(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §detalle-de-conversacion-con-turnos-acotados-por-limit — the ``before`` cursor.

    W6: ``before`` is a documented, public query parameter of this route and it had
    NO coverage at all — no test passed it a value, and the textual guard over
    ``_LIST_TURNS_SQL`` only checked ``DESC`` and ``LIMIT``, so deleting the
    NULL-tolerant predicate left the whole suite green. All four behaviours are
    pinned in one test because they are one contract over one fixture.

    ``turn_index`` is base 0, so ``before=0`` is a legitimate EMPTY page rather
    than an error: it means "strictly below the first turn there is". The header
    still comes back, because an empty page of an existing conversation is a 200
    and not a 404 — only an invisible conversation is a 404.

    The ``before`` + ``limit`` case is the one a real client depends on: the window
    must be the most recent turns BELOW the cursor. An implementation that applied
    the cursor AFTER the LIMIT satisfies both edges and fails there.
    """
    seeded = (0, 1, 2, 3)
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, title="before cursor"
        )
        for turn_index in seeded:
            await _seed_turn(
                app_conn,
                owner_user_id=_OWNER_A,
                conversation_id=conversation_id,
                turn_index=turn_index,
                question=f"turn {turn_index}",
            )

    client = client_factory(_claims())
    path = _detail_path(conversation_id)

    # 1. before omitted (None) — the full most-recent window, nothing filtered out.
    full = client.get(path, headers=_BEARER)
    assert full.status_code == 200, full.text
    assert [t["turn_index"] for t in full.json()["turns"]] == list(seeded), (
        f"with no cursor the page MUST be every seeded turn, ascending; got "
        f"{[t['turn_index'] for t in full.json()['turns']]!r}"
    )

    # 2. a mid value — STRICTLY below it, so the cursor turn itself is excluded.
    mid = client.get(f"{path}?before=2", headers=_BEARER)
    assert mid.status_code == 200, mid.text
    returned = [t["turn_index"] for t in mid.json()["turns"]]
    assert returned == [0, 1], (
        f"before=2 MUST return only the turns strictly below 2; got {returned!r}. Including 2 means "
        f"the cursor is inclusive; including 3 means it is not applied at all"
    )

    # 3. before + limit — the most recent window BELOW the cursor, not the oldest.
    windowed = client.get(f"{path}?before=3&limit=2", headers=_BEARER)
    assert windowed.status_code == 200, windowed.text
    returned = [t["turn_index"] for t in windowed.json()["turns"]]
    assert returned == [1, 2], (
        f"before=3&limit=2 MUST return the two most recent turns below 3, ascending; got "
        f"{returned!r}. Getting [0, 1] means the cursor was applied after the LIMIT"
    )

    # 4. before=0 — an empty page, and the header is still there.
    empty = client.get(f"{path}?before=0", headers=_BEARER)
    assert empty.status_code == 200, empty.text
    body = empty.json()
    assert body["turns"] == [], (
        f"turn_index is base 0, so before=0 is an empty page by definition; got {body['turns']!r}"
    )
    assert body["id"] == conversation_id, "the header MUST survive an empty page"
    assert body["title"] == "before cursor", "the header MUST survive an empty page"


async def test_detail_turn_emits_both_confidence_and_retrieval_agreement(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: cada turno emite confidence y retrieval_agreement.

    ``confidence`` is deprecated and still cannot be dropped: an already-open tab
    reads an absent field as ``undefined``, the ``confidence !== null`` guard is
    then true, and ``confidence.toFixed(2)`` throws. Both keys must be PRESENT
    (asserted separately from their value, because a missing key and a null value
    are different failures) and carry the same number.
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, title="confidence"
        )
        await _seed_turn(
            app_conn,
            owner_user_id=_OWNER_A,
            conversation_id=conversation_id,
            turn_index=0,
            question="a question",
            confidence=0.78,
            retrieval_agreement=0.78,
        )

    client = client_factory(_claims())
    turn = client.get(_detail_path(conversation_id), headers=_BEARER).json()["turns"][0]

    assert "confidence" in turn, f"the deprecated field MUST still be emitted: {sorted(turn)!r}"
    assert "retrieval_agreement" in turn
    assert turn["confidence"] == pytest.approx(0.78)
    assert turn["retrieval_agreement"] == pytest.approx(0.78)


async def test_detail_includes_failed_turn_with_null_answer(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: un turno fallido aparece con answer nulo (Q4).

    Present with ``answer: null``, NOT omitted, and keeping its place in the
    sequence: a visibly failed turn the user can retry beats losing it silently,
    which is what happens today.
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(app_conn, owner_user_id=_OWNER_A, title="failed")
        await _seed_turn(
            app_conn,
            owner_user_id=_OWNER_A,
            conversation_id=conversation_id,
            turn_index=0,
            question="answered",
        )
        await _seed_turn(
            app_conn,
            owner_user_id=_OWNER_A,
            conversation_id=conversation_id,
            turn_index=1,
            question="generation failed",
            answer=None,
            confidence=None,
            retrieval_agreement=None,
        )

    client = client_factory(_claims())
    turns = client.get(_detail_path(conversation_id), headers=_BEARER).json()["turns"]

    assert len(turns) == 2, f"the failed turn MUST NOT be omitted; got {turns!r}"
    failed = turns[1]
    assert failed["turn_index"] == 1, "the failed turn keeps its place in the sequence"
    assert failed["answer"] is None
    assert failed["confidence"] is None
    assert failed["retrieval_agreement"] is None
    assert failed["question"] == "generation failed"


# ---------------------------------------------------------------------------
# 5.7 — rename
# ---------------------------------------------------------------------------


async def test_patch_conversation_title_returns_200_with_new_title(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: renombrar la conversación propia devuelve 200 con el título nuevo.

    ``updated_at`` must also have advanced, written by the trigger without the
    handler ever naming the column, and reported by ``RETURNING`` — which
    reflects the row AFTER before-triggers ran.
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn,
            owner_user_id=_OWNER_A,
            title="before",
            updated_at=datetime(2026, 8, 1, 9, 0, tzinfo=UTC),
        )

    client = client_factory(_claims())
    resp = client.patch(
        _detail_path(conversation_id), json={"title": "Onboarding RRHH"}, headers=_BEARER
    )

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["title"] == "Onboarding RRHH"
    # The rename body is THE SAME projection as a listing row, so it carries the
    # fifth key too. Asserted as an EQUALITY, not a superset: a rename that
    # started emitting a field the listing does not is the drift this pins.
    assert set(body) == {"id", "title", "updated_at", "message_count", "project_id"}
    assert body["updated_at"] > "2026-08-01T09:00:00", (
        f"the trigger must have advanced updated_at; got {body['updated_at']!r}"
    )

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": _OWNER_A}
        )
        stored = (
            await app_conn.execute(
                sa.text("SELECT title FROM conversations WHERE id = :cid"),
                {"cid": conversation_id},
            )
        ).scalar_one()
    assert stored == "Onboarding RRHH", f"the row itself must have changed; stored {stored!r}"


async def test_patch_conversation_title_with_viewer_role_returns_200(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: un viewer puede renombrar su propia conversación.

    Exactly the capability ``Action.READ`` preserves and ``Action.WRITE`` would
    have denied (Q1/D5). A viewer can query, so a viewer accumulates
    conversations; gating the title behind WRITE would leave it holding threads it
    cannot name, for no security benefit — the real boundary is ``owner_user_id`` and
    the database enforces it.
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, title="viewer's own"
        )

    client = client_factory(_claims(role="viewer"))
    resp = client.patch(
        _detail_path(conversation_id), json={"title": "Renamed by a viewer"}, headers=_BEARER
    )

    assert resp.status_code == 200, (
        f"a viewer MUST be able to rename its own conversation (Action.READ, Q1/D5): {resp.text}"
    )
    assert resp.json()["title"] == "Renamed by a viewer"


async def test_rename_lifts_conversation_to_top_of_activity_order(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: renombrar sube la conversación al tope — ACCEPTED, not a bug (task 5.8b).

    The ``BEFORE UPDATE`` trigger cannot tell WHICH column changed, so a title
    ``PATCH`` moves ``updated_at`` exactly as a new turn does and the renamed
    conversation jumps to the top of the ``updated_at DESC`` order.

    Accepted because suppressing it would mean disabling the trigger for this one
    statement — precisely the "every writer has to remember" failure mode the
    trigger exists to prevent. Pinned by this scenario because without it the
    behaviour looks like a defect: whoever builds the sidebar in a later batch
    will see an old conversation jump to the top after a rename with no way to
    know it was intentional.
    """
    project = str(uuid.uuid4())
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, 'Rename lift')"),
            {"id": project, "org": _ORG_ID},
        )
        conv_a = await _seed_conversation(
            app_conn,
            owner_user_id=_OWNER_A,
            project_id=project,
            title="A (older)",
            updated_at=datetime(2026, 8, 1, 9, 0, tzinfo=UTC),
        )
        conv_b = await _seed_conversation(
            app_conn,
            owner_user_id=_OWNER_A,
            project_id=project,
            title="B (newer)",
            updated_at=datetime(2026, 8, 10, 9, 0, tzinfo=UTC),
        )

    client = client_factory(_claims(project_ids=(project, _PROJECT_ID)))

    before = [
        item["id"]
        for item in client.get(_list_path(project), headers=_BEARER).json()["conversations"]
    ]
    assert before == [conv_b, conv_a], f"the fixture must start as [B, A]; got {before!r}"

    patch = client.patch(
        _detail_path(conv_a, project), json={"title": "A renamed"}, headers=_BEARER
    )
    assert patch.status_code == 200, patch.text

    after = [
        item["id"]
        for item in client.get(_list_path(project), headers=_BEARER).json()["conversations"]
    ]
    assert after == [conv_a, conv_b], (
        f"a rename MUST lift the conversation to the top (accepted trigger consequence); got "
        f"{after!r}"
    )


# ---------------------------------------------------------------------------
# 5.7 — 404 versus 403
# ---------------------------------------------------------------------------


async def test_other_owner_conversation_returns_404_on_get_and_patch(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: la conversación de otro dueño responde 404.

    404, never 403: a 403 would confirm the row exists and turn the endpoint into
    an existence oracle over other people's conversations. The ``PATCH`` is also
    asserted NOT to have changed owner B's title — a write that "failed" with a
    404 while still landing would be worse than either status code.
    """
    async with app_conn.begin():
        b_conversation = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_B, title="B's private title"
        )

    client = client_factory(_claims(sub=_OWNER_A))
    _assert_problem_json(client.get(_detail_path(b_conversation), headers=_BEARER), 404)
    _assert_problem_json(
        client.patch(_detail_path(b_conversation), json={"title": "hijacked"}, headers=_BEARER),
        404,
    )

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": _OWNER_B}
        )
        stored = (
            await app_conn.execute(
                sa.text("SELECT title FROM conversations WHERE id = :cid"),
                {"cid": b_conversation},
            )
        ).scalar_one()
    assert stored == "B's private title", f"owner B's title changed despite the 404: {stored!r}"


async def test_nonexistent_and_foreign_conversation_are_indistinguishable(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: inexistente y ajena son indistinguibles.

    Compared field by field except ``instance``, which echoes the request path and
    therefore differs by construction. A discriminating ``detail`` string would BE
    the leak this scenario exists to prevent.
    """
    async with app_conn.begin():
        foreign = await _seed_conversation(app_conn, owner_user_id=_OWNER_B, title="B's")
    unknown = str(uuid.uuid4())

    client = client_factory(_claims(sub=_OWNER_A))
    foreign_body = _assert_problem_json(client.get(_detail_path(foreign), headers=_BEARER), 404)
    unknown_body = _assert_problem_json(client.get(_detail_path(unknown), headers=_BEARER), 404)

    foreign_body.pop("instance")
    unknown_body.pop("instance")
    assert foreign_body == unknown_body, (
        f"a foreign conversation and an unknown one MUST be indistinguishable apart from the "
        f"echoed path; got {foreign_body!r} vs {unknown_body!r}"
    )


def test_malformed_conversation_id_returns_404_not_500_on_get_and_patch(
    client_factory: Any,
) -> None:
    """C1: a ``conversation_id`` that does not even parse as a UUID is a 404.

    Never a 500 from an uncaught DB type-coercion error (the value binds into
    ``WHERE id = :conversation_id`` against a ``uuid`` column, so a malformed
    string is SQLSTATE 22P02) and never a 422 — that would leak that the path
    SHAPE is being validated, a distinct oracle from "does it exist". Exactly the
    contract this repo already fixed for ``source_id``
    (``test_delete_source_endpoint.py::test_delete_malformed_source_id_returns_404_not_500``),
    and the reason both path parameters are typed ``str`` rather than ``UUID``.

    The asymmetry with ``POST /query`` is INTENDED and must stay: there
    ``conversation_id`` is a BODY field with a ``field_validator``, so 422 is
    conventional and leaks no path-shape oracle. Only the two PATH routes answer
    404 here.
    """
    malformed = "not-a-uuid-at-all"
    client = client_factory(_claims())

    _assert_problem_json(client.get(_detail_path(malformed), headers=_BEARER), 404)
    _assert_problem_json(
        client.patch(_detail_path(malformed), json={"title": "whatever"}, headers=_BEARER),
        404,
    )


def test_conversation_route_with_foreign_project_id_returns_403(client_factory: Any) -> None:
    """spec §Scenario: un project_id fuera de los claims sigue respondiendo 403.

    The rule from ``api-endpoints`` does NOT change, and the two rules coexist
    because they protect different resources: ``project_id`` membership is
    resolved from the claims BEFORE the database is touched, and answering 404
    there would leak whether projects of other organizations exist. A
    ``conversation_id`` invisible under RLS is 404 because 403 would confirm the
    row exists.

    ``_FOREIGN_PROJECT_ID`` is a project that really EXISTS and is simply not in
    the caller's claims, so this is a membership check and not a check against a
    non-existent id. The REAL ``RbacService`` is in play; a mocked one would make
    this test assert its own mock.
    """
    client = client_factory(_claims())
    _assert_problem_json(client.get(_list_path(_FOREIGN_PROJECT_ID), headers=_BEARER), 403)


# ---------------------------------------------------------------------------
# 5.7 — tenancy comes from the claims, and the edge guard
# ---------------------------------------------------------------------------


async def test_conversation_handlers_ignore_client_supplied_org_id(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el org_id de la respuesta nunca proviene del cliente.

    A request that tries to force ``org_id`` and ``owner_user_id`` through the query
    string gets a response identical to the same request without them. The values
    that reach the GUCs come from the verified claims, full stop.
    """
    async with app_conn.begin():
        await _seed_conversation(app_conn, owner_user_id=_OWNER_A, title="tenancy from claims")

    client = client_factory(_claims())
    plain = client.get(_list_path(), headers=_BEARER)
    forged = client.get(
        f"{_list_path()}?org_id={uuid.uuid4()}&owner_user_id={_OWNER_B}", headers=_BEARER
    )

    assert plain.status_code == 200, plain.text
    assert forged.status_code == 200, forged.text
    assert plain.json() == forged.json(), (
        f"a client-supplied org_id/owner_user_id changed the response: {plain.json()!r} vs "
        f"{forged.json()!r}"
    )
    assert plain.json()["conversations"], (
        "the comparison must not be over two empty lists — the fixture seeded a conversation"
    )


async def test_non_empty_sub_claim_passes_the_edge_guard(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: un sub presente no es afectado por la guarda.

    Triangulation for the guard: it must reject ONLY the empty subject. Without
    this, a guard that rejected everything would satisfy the 403 test below.
    """
    async with app_conn.begin():
        await _seed_conversation(app_conn, owner_user_id=_OWNER_A, title="normal caller")

    client = client_factory(_claims())
    resp = client.get(_list_path(), headers=_BEARER)
    assert resp.status_code == 200, resp.text


# ---------------------------------------------------------------------------
# 5.8 — connection-level corroboration of the empty-sub guard
# ---------------------------------------------------------------------------


async def test_empty_sub_claim_returns_403_before_opening_transaction(
    app_engine_url: str, app_conn: AsyncConnection
) -> None:
    """spec §guarda-de-sub-vacio-en-el-borde — the STATEMENT-level corroboration.

    The PRIMARY assertion for this requirement is the unit test of the same name
    in ``tests/unit/test_require_dependency.py``, which spies the SESSION FACTORY:
    that proves literally what the scenario name says (*before opening
    transaction*), it is unitary, and it cannot skip itself away. This one adds
    the other half over all FIVE routes — the four conversation routes and
    ``POST /query`` — against a real engine: not one business statement reached
    PostgreSQL.

    conversation-hard-delete extends this to the DELETE route with the extra
    obligation the spec names for it: not merely "no business SQL", but "no
    row removed from either table" — a real conversation with a real turn,
    seeded BEFORE the request and re-read AFTER it, under the OWNER's own GUCs
    (never the empty-sub caller's, which would just see nothing under RLS
    either way and prove nothing).

    The ``before_cursor_execute`` listener is INLINE, copied from
    ``tests/integration/test_guc_runtime_wiring.py`` (the same shape appears
    inline in ``test_reingestion.py`` and ``test_source_repository.py``). No
    shared fixture is introduced: three inline precedents already exist and a new
    shared fixture would add a file to a ledger this change deliberately keeps
    closed.
    """
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker

    async with app_conn.begin():
        delete_target = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, title="untouched by the empty-sub guard"
        )
        await _seed_turn(
            app_conn,
            owner_user_id=_OWNER_A,
            conversation_id=delete_target,
            turn_index=0,
            question="does the empty-sub guard destroy this?",
        )

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    captured: list[str] = []

    @sa_event.listens_for(engine.sync_engine, "before_cursor_execute")
    def _capture(
        con: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        captured.append(statement.strip())

    empty_sub_claims = make_claims(
        _ORG_ID,
        (_PROJECT_ID,),
        roles={_PROJECT_ID: "analyst"},
        sub="",  # the whole point
    )

    try:
        app.dependency_overrides[get_auth_port] = lambda: make_auth_override(empty_sub_claims)
        app.dependency_overrides[get_rbac_service] = RbacService
        app.dependency_overrides[get_sessionmaker] = lambda: sm
        client = TestClient(app, raise_server_exceptions=False)

        conversation_id = str(uuid.uuid4())
        responses = {
            "list": client.get(_list_path(), headers=_BEARER),
            "detail": client.get(_detail_path(conversation_id), headers=_BEARER),
            "rename": client.patch(
                _detail_path(conversation_id), json={"title": "x"}, headers=_BEARER
            ),
            "delete": client.delete(_detail_path(delete_target), headers=_BEARER),
            "query": client.post(
                "/query",
                json={"scope_kind": "general", "question": "anything"},
                headers=_BEARER,
            ),
        }
        client.close()
    finally:
        app.dependency_overrides.clear()
        sa_event.remove(engine.sync_engine, "before_cursor_execute", _capture)
        await engine.dispose()

    for name, resp in responses.items():
        assert resp.status_code == 403, (
            f"{name}: an empty `sub` claim MUST be refused with 403, got {resp.status_code}: "
            f"{resp.text}"
        )
        assert _PROBLEM_CT in resp.headers.get("content-type", ""), (
            f"{name}: the refusal MUST be RFC 7807"
        )

    business = [
        statement
        for statement in captured
        if statement.upper() not in ("BEGIN", "COMMIT", "ROLLBACK")
        and "set_config" not in statement.lower()
    ]
    assert business == [], (
        f"no business statement may reach PostgreSQL when the subject claim is empty; these did: "
        f"{business!r}"
    )

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": _OWNER_A}
        )
        surviving_conversation = (
            await app_conn.execute(
                sa.text("SELECT id FROM conversations WHERE id = :cid"),
                {"cid": delete_target},
            )
        ).fetchone()
        surviving_turns = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM conversation_messages WHERE conversation_id = :cid"),
                {"cid": delete_target},
            )
        ).scalar_one()
    assert surviving_conversation is not None, (
        "the empty-sub guard on DELETE MUST NOT remove the conversation row"
    )
    assert surviving_turns == 1, (
        f"the empty-sub guard on DELETE MUST NOT remove any turn; found {surviving_turns}"
    )


# ---------------------------------------------------------------------------
# conversation-hard-delete — the fourth route (DELETE), real Postgres + real RLS
# ---------------------------------------------------------------------------


async def _turn_count(
    app_conn: AsyncConnection, *, owner_user_id: str, conversation_id: str
) -> int:
    """Read the surviving turn count under the OWNER's own GUCs — never the
    caller who is being tested, so a hidden-by-RLS row cannot be mistaken for
    an actually-deleted one."""
    await app_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await app_conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    return int(
        (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM conversation_messages WHERE conversation_id = :cid"),
                {"cid": conversation_id},
            )
        ).scalar_one()
    )


async def _conversation_row_exists(
    app_conn: AsyncConnection, *, owner_user_id: str, conversation_id: str
) -> bool:
    await app_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await app_conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    row = (
        await app_conn.execute(
            sa.text("SELECT id FROM conversations WHERE id = :cid"), {"cid": conversation_id}
        )
    ).fetchone()
    return row is not None


async def test_delete_own_conversation_returns_204_and_removes_it_from_list_and_detail(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: borrar la conversación propia con turnos devuelve 204 y desaparece.

    Seeds THREE turns deliberately: this is the scenario that fails with
    23503 ("violates foreign key constraint") if the child DELETE statement
    (statement 2 of ``delete_own``) is ever dropped — mutation M1's
    executioner.
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, title="to be deleted"
        )
        for index in range(3):
            await _seed_turn(
                app_conn,
                owner_user_id=_OWNER_A,
                conversation_id=conversation_id,
                turn_index=index,
                question=f"question {index}",
            )

    client = client_factory(_claims(sub=_OWNER_A))
    resp = client.delete(_detail_path(conversation_id), headers=_BEARER)
    assert resp.status_code == 204, resp.text
    assert resp.content == b"", f"a 204 MUST have no body, got {resp.content!r}"

    listing = client.get(_list_path(), headers=_BEARER).json()
    assert conversation_id not in {c["id"] for c in listing["conversations"]}, (
        f"the deleted conversation still appears in the list: {listing!r}"
    )
    _assert_problem_json(client.get(_detail_path(conversation_id), headers=_BEARER), 404)

    async with app_conn.begin():
        remaining = await _turn_count(
            app_conn, owner_user_id=_OWNER_A, conversation_id=conversation_id
        )
    assert remaining == 0, f"expected 0 remaining turns after delete, found {remaining}"


async def test_delete_conversation_removes_only_its_own_turns(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el borrado elimina sólo los turnos de su propia conversación.

    Positive control: the sibling conversation and its two turns MUST
    survive, so "zero rows" elsewhere cannot pass for an empty reason.
    """
    async with app_conn.begin():
        deleted_id = await _seed_conversation(app_conn, owner_user_id=_OWNER_A, title="to delete")
        sibling_id = await _seed_conversation(app_conn, owner_user_id=_OWNER_A, title="sibling")
        for conversation_id in (deleted_id, sibling_id):
            for index in range(2):
                await _seed_turn(
                    app_conn,
                    owner_user_id=_OWNER_A,
                    conversation_id=conversation_id,
                    turn_index=index,
                    question=f"q{index}",
                )

    client = client_factory(_claims(sub=_OWNER_A))
    resp = client.delete(_detail_path(deleted_id), headers=_BEARER)
    assert resp.status_code == 204, resp.text

    sibling_detail = client.get(_detail_path(sibling_id), headers=_BEARER)
    assert sibling_detail.status_code == 200, sibling_detail.text
    assert len(sibling_detail.json()["turns"]) == 2, (
        f"the sibling's two turns MUST survive, unharmed by the sibling's delete: "
        f"{sibling_detail.json()!r}"
    )

    async with app_conn.begin():
        remaining = await _turn_count(app_conn, owner_user_id=_OWNER_A, conversation_id=deleted_id)
    assert remaining == 0, (
        f"expected 0 remaining turns for the deleted conversation, found {remaining}"
    )


async def test_second_delete_of_same_conversation_returns_404(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: un segundo borrado del mismo id responde 404.

    Not idempotent by design: a repeated DELETE is 404, never a second 204.
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(app_conn, owner_user_id=_OWNER_A, title="once")

    client = client_factory(_claims(sub=_OWNER_A))
    first = client.delete(_detail_path(conversation_id), headers=_BEARER)
    assert first.status_code == 204, first.text

    second = client.delete(_detail_path(conversation_id), headers=_BEARER)
    _assert_problem_json(second, 404)


async def test_delete_nonexistent_foreign_and_already_deleted_are_indistinguishable(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: inexistente, ajena y ya borrada son indistinguibles en el borrado."""
    async with app_conn.begin():
        foreign_id = await _seed_conversation(app_conn, owner_user_id=_OWNER_B, title="B's")
        already_deleted_id = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, title="gone soon"
        )
    unknown_id = str(uuid.uuid4())

    client = client_factory(_claims(sub=_OWNER_A))
    predelete = client.delete(_detail_path(already_deleted_id), headers=_BEARER)
    assert predelete.status_code == 204, predelete.text

    bodies: dict[str, dict[str, Any]] = {}
    for name, cid in (
        ("unknown", unknown_id),
        ("foreign", foreign_id),
        ("already_deleted", already_deleted_id),
    ):
        body = _assert_problem_json(client.delete(_detail_path(cid), headers=_BEARER), 404)
        body.pop("instance")
        bodies[name] = body

    assert bodies["unknown"] == bodies["foreign"] == bodies["already_deleted"], (
        f"the three cases MUST be indistinguishable: {bodies!r}"
    )


async def test_other_owner_conversation_delete_returns_404_and_leaves_it_intact(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: borrar la conversación de otro dueño responde 404 y no destruye nada.

    Positive control: B's own DELETE of the SAME conversation returns 204 and
    leaves zero turns — without it, "still exists" could pass merely because
    the fixture never seeded anything reachable at all.
    """
    async with app_conn.begin():
        b_conversation = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_B, title="B's conversation"
        )
        for index in range(3):
            await _seed_turn(
                app_conn,
                owner_user_id=_OWNER_B,
                conversation_id=b_conversation,
                turn_index=index,
                question=f"q{index}",
            )

    a_client = client_factory(_claims(sub=_OWNER_A))
    _assert_problem_json(a_client.delete(_detail_path(b_conversation), headers=_BEARER), 404)

    async with app_conn.begin():
        still_there = await _conversation_row_exists(
            app_conn, owner_user_id=_OWNER_B, conversation_id=b_conversation
        )
        remaining_turns = await _turn_count(
            app_conn, owner_user_id=_OWNER_B, conversation_id=b_conversation
        )
    assert still_there, "A's DELETE on B's conversation MUST NOT remove it"
    assert remaining_turns == 3, f"A's DELETE MUST NOT remove B's turns; found {remaining_turns}"

    # Positive control: B's own DELETE succeeds and really does remove them.
    b_client = client_factory(_claims(sub=_OWNER_B))
    own_delete = b_client.delete(_detail_path(b_conversation), headers=_BEARER)
    assert own_delete.status_code == 204, own_delete.text

    async with app_conn.begin():
        remaining_after_b = await _turn_count(
            app_conn, owner_user_id=_OWNER_B, conversation_id=b_conversation
        )
    assert remaining_after_b == 0, (
        f"B's own DELETE MUST leave zero turns; found {remaining_after_b}"
    )


async def test_delete_own_conversation_from_another_collection_path_returns_204_and_destroys_only_that_row(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: borrar la propia conversación desde el path de otra colección devuelve 204.

    REPOINTED, not deleted, from
    ``test_delete_with_wrong_project_id_destroys_nothing_and_returns_404``. It
    was the ONLY killer the collection axis ever had (measured: mutating the
    axis out of the other six identity predicates left the suite green), so
    deleting it would have retired the axis and its only coverage in one move.

    Under the identity axis the delete is no longer a miss: the owner may delete
    THEIR OWN conversation from the path of any collection they are a member of,
    and the delta declares that cost explicitly — it is the only way a General
    conversation, which has no collection at all, is deletable. What still
    closes the delete is the policy (``org_id`` AND ``owner_user_id``), covered
    by ``test_other_owner_conversation_delete_returns_404_and_leaves_it_intact``.

    The assertion that carries the weight is the SECOND conversation: a delete
    that matched by ``id`` alone MUST destroy exactly the row named in the URL
    and nothing else. Without it, "204 and the turns are gone" would also pass
    for a statement that deleted more than it was asked to.
    """
    async with app_conn.begin():
        in_col_1 = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, project_id=_PROJECT_ID, title="in proj-1"
        )
        for index in range(3):
            await _seed_turn(
                app_conn,
                owner_user_id=_OWNER_A,
                conversation_id=in_col_1,
                turn_index=index,
                question=f"q{index}",
            )
        in_col_2 = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, project_id=_OTHER_PROJECT_ID, title="in proj-2"
        )
        await _seed_turn(
            app_conn,
            owner_user_id=_OWNER_A,
            conversation_id=in_col_2,
            turn_index=0,
            question="untouched",
        )

    # The caller is a member of BOTH collections (`_claims`'s default
    # `project_ids`), so RBAC authorizes the route; the conversation itself
    # lives in `_PROJECT_ID` and is addressed through `_OTHER_PROJECT_ID`.
    client = client_factory(_claims(sub=_OWNER_A))
    resp = client.delete(_detail_path(in_col_1, project_id=_OTHER_PROJECT_ID), headers=_BEARER)
    assert resp.status_code == 204, resp.text
    assert resp.content == b"", f"204 MUST have no body; got {resp.content!r}"

    async with app_conn.begin():
        target_still_there = await _conversation_row_exists(
            app_conn, owner_user_id=_OWNER_A, conversation_id=in_col_1
        )
        target_turns = await _turn_count(app_conn, owner_user_id=_OWNER_A, conversation_id=in_col_1)
        bystander_still_there = await _conversation_row_exists(
            app_conn, owner_user_id=_OWNER_A, conversation_id=in_col_2
        )
        bystander_turns = await _turn_count(
            app_conn, owner_user_id=_OWNER_A, conversation_id=in_col_2
        )

    assert not target_still_there, "the addressed conversation MUST be gone"
    assert target_turns == 0, f"its three turns MUST be gone; found {target_turns}"
    assert bystander_still_there, (
        "the caller's OTHER conversation MUST survive — a delete matching by id alone "
        "MUST destroy exactly the row the URL named"
    )
    assert bystander_turns == 1, f"the bystander's turn MUST survive; found {bystander_turns} of 1"


async def test_delete_a_general_conversation_with_null_collection_returns_204(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: una conversación General sin colección es borrable por su dueño.

    THE reason the axis moves. Under the ``(id, collection_id)`` pair no row
    with ``collection_id IS NULL`` can ever match — ``collection_id = :cid``
    against NULL is NULL, never true — so the gate returned ``None`` and the
    owner got a 404 on their own conversation. That is the "lying structure" in
    its worst form, because creation would have passed.
    """
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(app_conn, owner_user_id=_OWNER_A)
        for index in range(2):
            await _seed_turn(
                app_conn,
                owner_user_id=_OWNER_A,
                conversation_id=conversation_id,
                turn_index=index,
                question=f"general q{index}",
            )

    client = client_factory(_claims(sub=_OWNER_A))
    resp = client.delete(_detail_path(conversation_id), headers=_BEARER)
    assert resp.status_code == 204, resp.text

    async with app_conn.begin():
        still_there = await _conversation_row_exists(
            app_conn, owner_user_id=_OWNER_A, conversation_id=conversation_id
        )
        remaining = await _turn_count(
            app_conn, owner_user_id=_OWNER_A, conversation_id=conversation_id
        )
    assert not still_there, "a General conversation MUST be deletable by its own owner"
    assert remaining == 0, f"its two turns MUST be gone; found {remaining}"


async def test_read_and_rename_a_general_conversation_with_null_collection_succeed(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """The same NULL-collection trap, on the detail read and the rename.

    Not named by a scenario, and written anyway: ``_GET_CONVERSATION_SQL`` and
    ``_RENAME_CONVERSATION_SQL`` are two of the SIX identity predicates measured
    to have ZERO coverage of the collection axis. Without this test the axis
    could come back to either of them and every suite would stay green while a
    General conversation became unreadable and unrenamable for its own owner —
    the exact failure the delta is retiring, in two of its five shapes.
    """
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(
            app_conn, owner_user_id=_OWNER_A, title="General, unnamed"
        )
        await _seed_turn(
            app_conn,
            owner_user_id=_OWNER_A,
            conversation_id=conversation_id,
            turn_index=0,
            question="what is general mode?",
        )

    client = client_factory(_claims(sub=_OWNER_A))

    detail = client.get(_detail_path(conversation_id), headers=_BEARER)
    assert detail.status_code == 200, detail.text
    assert detail.json()["id"] == conversation_id
    assert len(detail.json()["turns"]) == 1

    renamed = client.patch(
        _detail_path(conversation_id), json={"title": "General, renamed"}, headers=_BEARER
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["title"] == "General, renamed"


async def test_read_and_rename_own_conversation_from_another_collection_path_succeed(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """The path's collection stops being an identity axis for the read and the rename too.

    Companion to the NULL-collection test above and to the 204-from-another-path
    delete: together they pin BOTH halves of the move for
    ``_GET_CONVERSATION_SQL`` and ``_RENAME_CONVERSATION_SQL`` — a NULL
    collection matches, and a DIFFERENT collection in the path does not block.
    A single one of the two would leave half the axis unpinned.
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn,
            owner_user_id=_OWNER_A,
            project_id=_PROJECT_ID,
            title="addressed from elsewhere",
        )
        await _seed_turn(
            app_conn,
            owner_user_id=_OWNER_A,
            conversation_id=conversation_id,
            turn_index=0,
            question="q0",
        )

    client = client_factory(_claims(sub=_OWNER_A))
    other_path = _detail_path(conversation_id, project_id=_OTHER_PROJECT_ID)

    detail = client.get(other_path, headers=_BEARER)
    assert detail.status_code == 200, detail.text
    assert detail.json()["id"] == conversation_id

    renamed = client.patch(other_path, json={"title": "renamed elsewhere"}, headers=_BEARER)
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["title"] == "renamed elsewhere"


# ---------------------------------------------------------------------------
# conversation-hard-delete, U3 — Action.READ preserves what Action.DELETE
# would have denied (spec §autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones)
# ---------------------------------------------------------------------------


async def test_delete_own_conversation_with_viewer_role_returns_204(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: un viewer puede borrar su propia conversación.

    Exactly the capability ``Action.READ`` preserves and ``Action.DELETE``
    would have denied: a ``viewer`` holds ``READ`` only
    (``application/services/rbac.py:30``), and a viewer CAN create a
    conversation through ``POST /query`` (design D3), so requiring
    ``Action.DELETE`` here would have left every viewer-owned conversation
    permanently undeletable — the exact inverse of W2's intent.
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, title="viewer's own"
        )

    client = client_factory(_claims(sub=_OWNER_A, role="viewer"))
    resp = client.delete(_detail_path(conversation_id), headers=_BEARER)
    assert resp.status_code == 204, resp.text

    async with app_conn.begin():
        still_there = await _conversation_row_exists(
            app_conn, owner_user_id=_OWNER_A, conversation_id=conversation_id
        )
    assert not still_there, "a viewer's own DELETE MUST actually remove the row"


async def test_analyst_created_conversation_is_deletable_by_its_owner(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: un analyst no queda con filas imborrables.

    ``Action.DELETE`` is held only by ``ORG_ADMIN``/``PROJECT_MANAGER``
    (``application/services/rbac.py:25-31``). An ``analyst`` can create a
    conversation through ``POST /query`` (``Action.READ`` suffices) and, under
    ``Action.DELETE``, would be left holding a row NOBODY could delete: not
    the analyst (lacks the action), and not an admin either, because RLS
    scopes the row to ``owner_user_id`` and makes it invisible to anyone else.
    ``Action.READ`` closes exactly that gap.
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, title="analyst's own"
        )

    client = client_factory(_claims(sub=_OWNER_A, role="analyst"))
    resp = client.delete(_detail_path(conversation_id), headers=_BEARER)
    assert resp.status_code == 204, resp.text

    async with app_conn.begin():
        still_there = await _conversation_row_exists(
            app_conn, owner_user_id=_OWNER_A, conversation_id=conversation_id
        )
    assert not still_there, "an analyst's own DELETE MUST actually remove the row"


# ---------------------------------------------------------------------------
# conversation-hard-delete, U5 — one audit line on success, none on a 404
# (spec §rastro-de-auditoria-del-borrado-en-una-sola-linea-de-log)
#
# STATED ASSUMPTION, NOT A USER RULING (design D6): adopted because adding a
# line later is trivial. Two caveats stay recorded, not settled: the line
# cannot answer WHO (owner_user_id is barred from it on privacy grounds, the same
# bar that keeps it out of every projection/response/span — see the module
# docblock of ports/conversation_repository_port.py), and a product that
# persists user questions may carry a retention obligation a log line does
# not satisfy (out of scope here).
# ---------------------------------------------------------------------------


async def test_delete_conversation_logs_one_audit_line_with_org_project_id_and_turn_count(
    app_conn: AsyncConnection, client_factory: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """spec §Scenario: un borrado exitoso emite exactamente una línea de auditoría.

    Two turns seeded deliberately (task 5.1's exact number), so the count in
    the log line is not trivially right by construction (0 or 1 would not
    distinguish "the real rowcount" from "a hardcoded constant").
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, title="audited"
        )
        for index in range(2):
            await _seed_turn(
                app_conn,
                owner_user_id=_OWNER_A,
                conversation_id=conversation_id,
                turn_index=index,
                question=f"q{index}",
            )

    client = client_factory(_claims(sub=_OWNER_A))
    with caplog.at_level("INFO"):
        resp = client.delete(_detail_path(conversation_id), headers=_BEARER)
    assert resp.status_code == 204, resp.text

    audit_records = [r for r in caplog.records if "delete_conversation" in r.getMessage()]
    assert len(audit_records) == 1, (
        f"expected exactly ONE audit line for a successful delete; found "
        f"{len(audit_records)}: {[r.getMessage() for r in audit_records]!r}"
    )
    record = audit_records[0]
    assert record.levelname == "INFO"
    message = record.getMessage()
    assert _ORG_ID in message, f"the audit line MUST carry org_id: {message!r}"
    assert _PROJECT_ID in message, f"the audit line MUST carry project_id: {message!r}"
    assert conversation_id in message, f"the audit line MUST carry conversation_id: {message!r}"
    assert "turns_deleted=2" in message, (
        f"the turn count MUST come from the child delete's rowcount (2 seeded), not a "
        f"hardcoded value: {message!r}"
    )


async def test_delete_conversation_audit_line_omits_owner_user_id_and_transcript(
    app_conn: AsyncConnection, client_factory: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """spec §Scenario: la línea de auditoría no lleva owner_user_id ni transcripción.

    Design D6's declared weakness: the line cannot answer WHO — ``owner_user_id``
    is barred from it on privacy grounds, same as every response, projection
    and span.
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=_OWNER_A, title="audited"
        )
        await _seed_turn(
            app_conn,
            owner_user_id=_OWNER_A,
            conversation_id=conversation_id,
            turn_index=0,
            question="a very specific and identifying question about a salary",
            answer="a very specific and identifying answer about a salary",
        )

    client = client_factory(_claims(sub=_OWNER_A))
    with caplog.at_level("INFO"):
        resp = client.delete(_detail_path(conversation_id), headers=_BEARER)
    assert resp.status_code == 204, resp.text

    audit_records = [r for r in caplog.records if "delete_conversation" in r.getMessage()]
    assert len(audit_records) == 1, f"expected exactly one audit line; found {audit_records!r}"
    message = audit_records[0].getMessage()
    assert _OWNER_A not in message, f"owner_user_id MUST NOT appear in the audit line: {message!r}"
    assert "salary" not in message.lower(), (
        f"no fragment of the question or answer may appear in the audit line: {message!r}"
    )


async def test_delete_conversation_gate_miss_emits_no_audit_line(
    client_factory: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """spec §Scenario: un 404 no emite línea de borrado."""
    unknown_id = str(uuid.uuid4())
    client = client_factory(_claims(sub=_OWNER_A))
    with caplog.at_level("INFO"):
        resp = client.delete(_detail_path(unknown_id), headers=_BEARER)
    _assert_problem_json(resp, 404)

    audit_records = [r for r in caplog.records if "delete_conversation" in r.getMessage()]
    assert audit_records == [], (
        f"a 404 (gate miss) MUST NOT emit any audit line; found "
        f"{[r.getMessage() for r in audit_records]!r}"
    )


# ---------------------------------------------------------------------------
# personal-projects §el-par-que-uc-p3-necesita-viaja-en-la-respuesta —
# the pair UC-P3 needs travels in the response, and the project is a second,
# independent filter.
# ---------------------------------------------------------------------------


async def _seed_personal_project(
    conn: AsyncConnection, *, owner_user_id: str, name: str = "Personal project"
) -> str:
    """Insert one row of ``personal_projects`` owned by ``owner_user_id``.

    Raw SQL rather than the endpoint: this file's fixtures seed state, and going
    through ``POST /personal-projects`` would make every assertion below depend
    on that route's own permission gate (``crear_proyectos``) as well as on the
    property under test.
    """
    project_id = str(uuid.uuid4())
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    await conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await conn.execute(
        sa.text(
            "INSERT INTO personal_projects (id, org_id, owner_user_id, name) "
            "VALUES (:id, :org, :sub, :name)"
        ),
        {"id": project_id, "org": _ORG_ID, "sub": owner_user_id, "name": name},
    )
    return project_id


async def _group_into(conn: AsyncConnection, *, conversation_id: str, project_id: str) -> None:
    """Set the personal grouper on an already-seeded conversation."""
    await conn.execute(
        sa.text("UPDATE conversations SET project_id = :pid WHERE id = :cid"),
        {"pid": project_id, "cid": conversation_id},
    )


def _rows(resp: Any) -> dict[str, dict[str, Any]]:
    assert resp.status_code == 200, resp.text
    return {item["id"]: item for item in resp.json()["conversations"]}


async def test_list_rows_carry_project_id_null_when_ungrouped_and_set_when_grouped(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: project_id viaja por fila y distingue agrupada de no agrupada.

    THE PAIR IS THE POINT. Without both rows, a ``project_id`` hardwired to
    ``null`` passes the projection-keys assertion exactly like the correct
    implementation, and UC-P3 still cannot offer "quitar" from the history: an
    always-null field is indistinguishable from no field at all as far as the
    decision the UI makes.

    The PATCH half is asserted in the same test on purpose. The rename body is
    THE SAME projection, so verifying it elsewhere would let the two drift.
    """
    owner = f"auth0|pair-{uuid.uuid4()}"
    async with app_conn.begin():
        project = await _seed_personal_project(app_conn, owner_user_id=owner)
        grouped = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_PROJECT_ID, title="grouped"
        )
        loose = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_PROJECT_ID, title="ungrouped"
        )
        await _group_into(app_conn, conversation_id=grouped, project_id=project)

    client = client_factory(_claims(sub=owner))

    rows = _rows(client.get(_person_list_path(), headers=_BEARER))
    assert rows[grouped]["project_id"] == project, (
        f"the grouped row MUST carry its personal project; got {rows[grouped]['project_id']!r}"
    )
    assert rows[loose]["project_id"] is None, (
        f"the ungrouped row MUST carry an EXPLICIT null — omitting the key would make "
        f"'not grouped' indistinguishable from 'the server did not send it', which is exactly "
        f"the distinction UC-P3 decides on. Got: {rows[loose]!r}"
    )

    renamed = client.patch(
        _detail_path(grouped),
        json={"title": "renamed while grouped"},
        headers=_BEARER,
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["project_id"] == project, (
        f"the PATCH body is the SAME projection and MUST carry the same grouper; got "
        f"{renamed.json()!r}"
    )


async def test_list_conversations_project_filter_returns_only_that_project(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el filtro por proyecto personal devuelve sólo las de ese proyecto."""
    owner = f"auth0|pfilter-{uuid.uuid4()}"
    async with app_conn.begin():
        first = await _seed_personal_project(app_conn, owner_user_id=owner, name="p-1")
        second = await _seed_personal_project(app_conn, owner_user_id=owner, name="p-2")
        in_first = await _seed_conversation(app_conn, owner_user_id=owner, title="in p-1")
        in_second = await _seed_conversation(app_conn, owner_user_id=owner, title="in p-2")
        loose = await _seed_conversation(app_conn, owner_user_id=owner, title="ungrouped")
        await _group_into(app_conn, conversation_id=in_first, project_id=first)
        await _group_into(app_conn, conversation_id=in_second, project_id=second)

    client = client_factory(_claims(sub=owner))

    assert _ids(client.get(_person_list_path(project_id=first), headers=_BEARER)) == [in_first]
    assert _ids(client.get(_person_list_path(project_id=second), headers=_BEARER)) == [in_second]
    for project in (first, second):
        assert loose not in _ids(
            client.get(_person_list_path(project_id=project), headers=_BEARER)
        ), "an ungrouped conversation MUST NOT appear in ANY project's filtered list"


async def test_unfiltered_list_is_a_strict_superset_of_the_project_filtered_one(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el listado sin filtro de proyecto es superconjunto estricto del filtrado.

    POSITIVE CONTROL, and the test above is vacuous without it: an
    implementation that IGNORES the filter and one that applies it always pass
    the previous test by different routes when each project holds exactly one
    row. Here the unfiltered call MUST return strictly more.
    """
    owner = f"auth0|superset-{uuid.uuid4()}"
    async with app_conn.begin():
        first = await _seed_personal_project(app_conn, owner_user_id=owner, name="p-1")
        second = await _seed_personal_project(app_conn, owner_user_id=owner, name="p-2")
        in_first = await _seed_conversation(app_conn, owner_user_id=owner, title="in p-1")
        in_second = await _seed_conversation(app_conn, owner_user_id=owner, title="in p-2")
        loose = await _seed_conversation(app_conn, owner_user_id=owner, title="ungrouped")
        await _group_into(app_conn, conversation_id=in_first, project_id=first)
        await _group_into(app_conn, conversation_id=in_second, project_id=second)

    client = client_factory(_claims(sub=owner))

    unfiltered = set(_ids(client.get(_person_list_path(), headers=_BEARER)))
    filtered = set(_ids(client.get(_person_list_path(project_id=first), headers=_BEARER)))

    assert {in_first, in_second, loose} <= unfiltered, (
        f"the unfiltered history MUST contain every conversation of this owner, grouped or not; "
        f"got {unfiltered!r}"
    )
    assert filtered == {in_first}
    assert filtered < unfiltered, (
        f"the filtered list MUST be a STRICT subset — an implementation that ignored the filter "
        f"would make these equal. filtered={filtered!r} unfiltered={unfiltered!r}"
    )


async def test_collection_and_project_filters_compose_without_cancelling_each_other(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: los dos filtros son ejes independientes y componen."""
    owner = f"auth0|compose-{uuid.uuid4()}"
    async with app_conn.begin():
        project = await _seed_personal_project(app_conn, owner_user_id=owner, name="p-1")
        both = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_PROJECT_ID, title="col-1 and p-1"
        )
        collection_only = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_PROJECT_ID, title="col-1, ungrouped"
        )
        other_collection = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_OTHER_PROJECT_ID, title="col-2 and p-1"
        )
        await _group_into(app_conn, conversation_id=both, project_id=project)
        await _group_into(app_conn, conversation_id=other_collection, project_id=project)

    client = client_factory(_claims(sub=owner))

    composed = _ids(
        client.get(
            _person_list_path(collection_id=_PROJECT_ID, project_id=project), headers=_BEARER
        )
    )
    assert composed == [both], (
        f"both filters MUST apply — neither may cancel the other. Expected only the row that is "
        f"in BOTH the collection and the project; got {composed!r} "
        f"(collection_only={collection_only!r}, other_collection={other_collection!r})"
    )


async def test_filtering_by_a_foreign_project_returns_an_empty_list(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: filtrar por un proyecto ajeno devuelve vacío, no contenido ajeno.

    200 with zero elements, NEVER 403: the filter is not an authorization axis.
    A 403 would confirm the foreign project exists, and the real boundary is RLS
    on ``owner_user_id``, which already makes a foreign row unreachable.
    """
    owner = f"auth0|mine-{uuid.uuid4()}"
    stranger = f"auth0|theirs-{uuid.uuid4()}"
    async with app_conn.begin():
        foreign_project = await _seed_personal_project(
            app_conn, owner_user_id=stranger, name="not yours"
        )
        theirs = await _seed_conversation(
            app_conn, owner_user_id=stranger, title="the stranger's own"
        )
        await _group_into(app_conn, conversation_id=theirs, project_id=foreign_project)
        await _seed_conversation(app_conn, owner_user_id=owner, title="mine, ungrouped")

    client = client_factory(_claims(sub=owner))
    resp = client.get(_person_list_path(project_id=foreign_project), headers=_BEARER)

    assert resp.status_code == 200, (
        f"a foreign project id MUST be an empty page, never a 403 — a 403 would confirm it "
        f"exists. Got {resp.status_code}: {resp.text}"
    )
    assert resp.json()["conversations"] == [], f"MUST NOT return a foreign row; got {resp.json()!r}"
