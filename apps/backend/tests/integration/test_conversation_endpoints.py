"""Integration tests: the four conversation routes over real Postgres and real RLS.

Spec: conversation-endpoints
  §guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion (connection-level half)
  §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad
  §detalle-de-conversacion-con-turnos-acotados-por-limit
  §renombrado-de-conversacion-propia-no-exige-permiso-nombrado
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
import logging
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

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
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
    # `project_id` (the content COLLECTION) is no longer written:
    # `conversations.collection_id` was dropped by `a6b7c8d9e0f1`
    # (consulta-multi-area-coleccion D7). The parameter stays so the callers
    # keep their shape; the row is a General conversation.
    del project_id
    if updated_at is None:
        await conn.execute(
            sa.text(
                "INSERT INTO conversations (id, org_id, owner_user_id, title) "
                "VALUES (:id, :org, :sub, :title)"
            ),
            {
                "id": conversation_id,
                "org": _ORG_ID,
                "sub": owner_user_id,
                "title": title,
            },
        )
    else:
        await conn.execute(
            sa.text(
                "INSERT INTO conversations "
                "(id, org_id, owner_user_id, title, created_at, updated_at) "
                "VALUES (:id, :org, :sub, :title, :ts, :ts)"
            ),
            {
                "id": conversation_id,
                "org": _ORG_ID,
                "sub": owner_user_id,
                "title": title,
                "ts": updated_at,
            },
        )
    return conversation_id


async def _seed_whole_area_entry(
    conn: AsyncConnection, *, owner_user_id: str, conversation_id: str, area_id: str
) -> None:
    """The ONE whole-area entry that makes a conversation an ``[A:toda]`` selection (D7)."""
    await conn.execute(
        sa.text(
            "INSERT INTO conversation_scope_entries "
            "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
            "VALUES (CAST(:c AS uuid), CAST(:org AS uuid), :sub, 0, CAST(:area AS uuid), NULL)"
        ),
        {"c": conversation_id, "org": _ORG_ID, "sub": owner_user_id, "area": area_id},
    )


async def _seed_general_conversation(
    conn: AsyncConnection,
    *,
    owner_user_id: str,
    title: str = "General conversation",
) -> str:
    """Seed a conversation in GENERAL mode: ``scope_kind = 'general'``, no entries.

    Raw SQL and not ``_seed_conversation``: writing the kind out here keeps the
    shape of a General row explicit at the seed (since ``a6b7c8d9e0f1`` there is
    no ``collection_id``/``area_id`` pair left to spell out).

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
            "(id, org_id, owner_user_id, title, scope_kind) "
            "VALUES (:id, :org, :sub, :title, 'general')"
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
    provenance: tuple[str, ...] | None = (),
    sources: str = "[]",
) -> str:
    """Seed ONE turn at an EXPLICIT ``turn_index``.

    ``provenance`` is ``conversation_messages.source_collection_ids``
    (consulta-multi-area-coleccion D5). It defaults to ``()`` -- the ``'{}'`` of
    a turn WITHOUT citations, which every reader sees (D8) -- so the tests that
    are about ordering, windows or confidence keep reading full turns. ``None``
    seeds the NULL of an uncertain legacy turn, hidden for every reader.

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
            "confidence, retrieval_agreement, sources, source_collection_ids) "
            "VALUES (:id, :org, :sub, :cid, :idx, :q, :a, :c, :ra, CAST(:src AS jsonb), "
            "CAST(:prov AS uuid[]))"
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
            "src": sources,
            "prov": None if provenance is None else list(provenance),
        },
    )
    return message_id


async def _seed_areas(conn: AsyncConnection, names: dict[str, str]) -> None:
    """Insert one ``areas`` row per ``{area_id: name}`` in the module org."""
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    for area_id, name in names.items():
        await conn.execute(
            sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": area_id, "org": _ORG_ID, "n": name},
        )


async def _seed_selection_conversation(
    conn: AsyncConnection,
    *,
    owner_user_id: str,
    entries: tuple[tuple[str, tuple[str, ...] | None], ...],
    title: str = "Selection conversation",
) -> str:
    """A ``scope_kind = 'selection'`` row plus its entries, in ``position`` order (D7).

    Each entry is ``(area_id, sensitivities)``; ``None`` is the whole area.
    """
    conversation_id = str(uuid.uuid4())
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID})
    await conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await conn.execute(
        sa.text(
            "INSERT INTO conversations (id, org_id, owner_user_id, title, scope_kind) "
            "VALUES (:id, :org, :sub, :title, 'selection')"
        ),
        {"id": conversation_id, "org": _ORG_ID, "sub": owner_user_id, "title": title},
    )
    for position, (area_id, sensitivities) in enumerate(entries):
        await conn.execute(
            sa.text(
                "INSERT INTO conversation_scope_entries "
                "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
                "VALUES (CAST(:c AS uuid), CAST(:org AS uuid), :sub, :pos, CAST(:area AS uuid), "
                "CAST(:sens AS text[]))"
            ),
            {
                "c": conversation_id,
                "org": _ORG_ID,
                "sub": owner_user_id,
                "pos": position,
                "area": area_id,
                "sens": None if sensitivities is None else list(sensitivities),
            },
        )
    return conversation_id


def _reader_claims(sub: str, folders: dict[tuple[str, str], tuple[str, ...]]) -> Claims:
    """A Miembro whose CURRENT grants are exactly ``folders`` (``{(area, level): collections}``).

    Declared through ``kb_access`` because the legacy role translation in
    ``tests/conftest.py`` can only express ``collection_ids``; the read side of
    consulta-multi-area-coleccion needs the per-area and per-folder maps too
    (D8 reads ``collection_ids``, D10 reads the maps). Every derived set comes
    from the same ``folders`` so the three cannot disagree.
    """
    from mobeats_kb.domain.value_objects.access import PLATFORM_PERMISSION_KEYS, Sensitivity
    from mobeats_kb.ports.identity_port import AccessProfile

    by_area: dict[str, set[str]] = {}
    for (area_id, _level), collections in folders.items():
        by_area.setdefault(area_id, set()).update(collections)
    readable = tuple(sorted({cid for cids in folders.values() for cid in cids}))
    claims = _claims(sub=sub, project_ids=readable)
    object.__setattr__(
        claims,
        "kb_access",
        AccessProfile(
            is_admin=False,
            collection_ids=readable,
            platform_permissions=PLATFORM_PERMISSION_KEYS,
            area_collection_ids={a: tuple(sorted(c)) for a, c in by_area.items()},
            folder_collection_ids={
                (area_id, Sensitivity(level)): tuple(sorted(cids))
                for (area_id, level), cids in folders.items()
            },
        ),
    )
    return claims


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


def _person_list_path(project_id: str | None = None) -> str:
    """The listing whose axis is the PERSON, with ONE optional filter.

    ``None`` returns the caller's whole history -- including the General
    conversations, whose ``collection_id`` is NULL and which therefore appeared
    in no listing of any collection at all.

    THE COLLECTION FILTER IS GONE (A3.4), and with it ``_list_path``, the helper
    that built ``GET /projects/{project_id}/conversations``. That route is
    RETIRED rather than renamed: a nested listing would be the same promise as
    this one with a filter, and two paths with the same promise are two places
    to diverge.

    The query string is assembled from whichever filter was asked for rather
    than emitting an empty parameter: ``?project_id=`` is a present-but-blank
    value, which is a different request from an absent filter and would let a
    422 or a silent no-op masquerade as "no filter".
    """
    params = [f"project_id={project_id}"] if project_id is not None else []
    return "/conversations" + ("?" + "&".join(params) if params else "")


def _ids(resp: Any) -> list[str]:
    assert resp.status_code == 200, resp.text
    return [item["id"] for item in resp.json()["conversations"]]


def _detail_path(conversation_id: str) -> str:
    """The three per-conversation routes, WITHOUT any collection segment (A3).

    The ``project_id`` parameter this helper used to take is gone with the
    segment. That parameter was how the two "addressed from another collection"
    scenarios expressed themselves, and those requests are simply not
    constructible any more -- see the re-pointed tests that replaced them.
    """
    return f"/conversations/{conversation_id}"


# ---------------------------------------------------------------------------
# 5.7 — listing
# ---------------------------------------------------------------------------


async def test_list_conversations_returns_narrow_projection_ordered_by_updated_at_desc(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: listado devuelve la proyección angosta ordenada por actividad.

    Three conversations with EXPLICIT, distinct ``updated_at`` values, so the
    expected order is unambiguous rather than a function of insert timing. Each
    element must carry exactly the EIGHT projection keys — no more, which is
    where an identity leak would show up, and no fewer, which is what #2b-2
    depends on.

    Body modified (same property, eight keys, B2): the projection grew
    ``scope_kind``/``area_id``/``area_name``, the per-row access axis the area
    label needs. The equality is what makes this a contract assertion instead
    of a smoke test, so it had to move with the contract. Modified again by
    consulta-multi-area-coleccion 2.10: ``scope_entries`` and ``access_state``
    replace ``area_id``/``area_name``.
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
    resp = client.get(_person_list_path(), headers=_BEARER)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert list(body) == ["conversations"], f"unexpected top-level keys: {list(body)!r}"
    ids = [item["id"] for item in body["conversations"]]
    assert ids == [newest, middle, oldest], (
        f"the list MUST be updated_at DESC; got {ids!r} for "
        f"newest={newest!r} middle={middle!r} oldest={oldest!r}"
    )
    for item in body["conversations"]:
        assert set(item) == {
            "id",
            "title",
            "updated_at",
            "message_count",
            "project_id",
            "scope_kind",
            "scope_entries",
            "access_state",
        }, f"each element MUST carry exactly the eight projection keys; got {sorted(item)!r}"
        assert "collection_id" not in item, (
            "collection_id is declared OUT OF SCOPE for this projection; adding it for symmetry "
            "with project_id would be inert structure"
        )
    counts = {item["id"]: item["message_count"] for item in body["conversations"]}
    assert counts[middle] == 1, f"the middle conversation has one turn; got {counts[middle]}"
    assert counts[newest] == 0, (
        f"a conversation with no turns MUST still appear with message_count 0; got {counts[newest]}"
    )


async def test_list_conversations_resolves_entry_area_names_and_keeps_general_rows_with_no_entries(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: las entradas viajan resueltas y la fila General trae un arreglo vacío.

    Re-pointed from ``test_list_conversations_resolves_area_name_and_keeps_general_rows_with_null``
    (consulta-multi-area-coleccion 2.10). Without this pair, the key-enumeration
    test above passes just as well with ``scope_entries`` wired to ``[]`` — and
    it also passes a response MISSING the General row, since that scenario does
    not count rows. A fresh owner, so the count is exactly two.
    """
    owner = f"auth0|entries-{uuid.uuid4()}"
    tec, mkt = str(uuid.uuid4()), str(uuid.uuid4())
    async with app_conn.begin():
        await _seed_areas(app_conn, {tec: f"Tecnología {tec[:8]}", mkt: f"Marketing {mkt[:8]}"})
        selection = await _seed_selection_conversation(
            app_conn, owner_user_id=owner, entries=((tec, None), (mkt, ("confidencial",)))
        )
        general = await _seed_general_conversation(app_conn, owner_user_id=owner)

    client = client_factory(_claims(sub=owner))
    resp = client.get(_person_list_path(), headers=_BEARER)

    assert resp.status_code == 200, resp.text
    items = resp.json()["conversations"]
    assert len(items) == 2, f"BOTH rows MUST be present; got {items!r}"
    by_id = {item["id"]: item for item in items}
    assert by_id[selection]["scope_kind"] == "selection"
    assert by_id[selection]["scope_entries"] == [
        {"area_id": tec, "area_name": f"Tecnología {tec[:8]}", "sensitivities": None},
        {"area_id": mkt, "area_name": f"Marketing {mkt[:8]}", "sensitivities": ["confidencial"]},
    ], by_id[selection]["scope_entries"]
    assert by_id[general]["scope_kind"] == "general"
    assert by_id[general]["scope_entries"] == [], by_id[general]


async def test_list_conversations_emits_the_entries_key_as_an_empty_array_not_omitted(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el JSON declara el arreglo de entradas incluso en General.

    Re-pointed from ``test_list_conversations_emits_area_keys_as_explicit_null_not_omitted``.
    Asserts over the RAW JSON keys, not a parsed model that would coerce a
    missing key and a present-empty key into the same Python value.
    """
    async with app_conn.begin():
        general = await _seed_general_conversation(
            app_conn, owner_user_id=_OWNER_A, title="general row raw keys"
        )

    client = client_factory(_claims())
    resp = client.get(_person_list_path(), headers=_BEARER)

    assert resp.status_code == 200, resp.text
    item = next(row for row in resp.json()["conversations"] if row["id"] == general)
    assert "scope_entries" in item and item["scope_entries"] == [], (
        f"scope_entries MUST be present with an explicit [], never omitted; got {item!r}"
    )
    assert "area_id" not in item and "area_name" not in item, item


async def test_list_conversations_returns_rows_of_every_scope_without_partition(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el listado devuelve filas de todo alcance, sin partición (A3).

    Re-pointed from ``test_list_conversations_returns_rows_of_every_collection_and_of_none``,
    whose fixture seeded legacy rows with ``collection_id`` — a column
    ``a6b7c8d9e0f1`` dropped. The property is the same and inverted from the
    retired partition: the scope MUST NOT bound anything. A fresh owner per
    run, because this listing is keyed by PERSON.
    """
    owner = f"auth0|every-scope-{uuid.uuid4()}"
    tec, mkt = str(uuid.uuid4()), str(uuid.uuid4())
    async with app_conn.begin():
        await _seed_areas(app_conn, {tec: f"Tecnología {tec[:8]}", mkt: f"Marketing {mkt[:8]}"})
        whole = await _seed_selection_conversation(
            app_conn, owner_user_id=owner, entries=((tec, None),)
        )
        folder = await _seed_selection_conversation(
            app_conn, owner_user_id=owner, entries=((mkt, ("confidencial",)),)
        )
        general = await _seed_general_conversation(app_conn, owner_user_id=owner)

    client = client_factory(_claims(sub=owner))
    everything = set(_ids(client.get(_person_list_path(), headers=_BEARER)))

    assert everything == {whole, folder, general}, (
        f"the history MUST contain the caller's rows of EVERY scope, with no partition; got "
        f"{sorted(everything)!r}"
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

    The negative control USED to be the collection-filtered listing: the same id
    MUST be absent from it. A3.4 retires that filter, so the control moves to the
    PERSONAL-project filter, which is the one that still has a consumer and an
    index -- and it is a strictly better control, because a General row is
    ungrouped and a grouped row is not, so an implementation ignoring the filter
    fails it exactly as it used to.

    The detail, rename and delete round trip is asserted too, because the
    requirement says the id must RESOLVE there as well and those handlers carry
    their own copies of the identity predicate -- a listing that finds the row
    while the detail 404s is a half-fixed feature.
    """
    owner = f"auth0|general-listed-{uuid.uuid4()}"
    async with app_conn.begin():
        personal = await _seed_personal_project(app_conn, owner_user_id=owner, name="grouped")
        general = await _seed_general_conversation(
            app_conn, owner_user_id=owner, title="A General conversation"
        )
        in_collection = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_PROJECT_ID, title="In a collection"
        )
        await _group_into(app_conn, conversation_id=in_collection, project_id=personal)

    client = client_factory(_claims(sub=owner))

    unfiltered = _ids(client.get(_person_list_path(), headers=_BEARER))
    assert general in unfiltered, (
        "a General conversation (collection_id IS NULL) MUST appear in its owner's history; "
        f"got {unfiltered!r}. This is the row the owner would otherwise lose on reload"
    )
    assert in_collection in unfiltered, (
        "the unfiltered history MUST also contain the collection-bound ones"
    )

    filtered = _ids(client.get(_person_list_path(project_id=personal), headers=_BEARER))
    assert general not in filtered, (
        "the ungrouped General row MUST NOT leak into a personal project's list; got "
        f"{filtered!r}. Without this assertion an implementation that ignored the filter "
        "would pass the one above"
    )
    assert filtered == [in_collection], (
        f"and the filter MUST actually return the grouped one; got {filtered!r}"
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


async def test_list_by_personal_project_id_filters_the_personal_axis_not_the_collection_one(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """Characterization test — adr-040-rename-restante PR2, hazard #2.

    ``GET /conversations?project_id=<personal project id>`` MUST filter on the
    PERSONAL grouper column (``conversations.project_id``), never on the
    LEGACY collection column (``conversations.collection_id``). The two are one
    keyword apart in ``conversation_repository.py`` (see that module's own
    docstring), and a blind rename that pointed the bind at the wrong column
    would make this query return an EMPTY list with HTTP 200 for every caller,
    because ``collection_id`` is a real column with real values that are never
    equal to a ``personal_projects.id`` — silent, no error, looks healthy.

    ``in_personal`` is seeded into a COLLECTION too (``_PROJECT_ID``) and THEN
    grouped into the personal project, so its ``collection_id`` is a value that
    is guaranteed to never equal the personal project's id — a wrong-column
    filter therefore cannot accidentally still match it.
    ``in_collection_only`` is grouped into a DIFFERENT collection and never
    into the personal project, so it must be excluded either way; it exists so
    the test cannot pass merely because the personal project has one row.
    """
    owner = f"auth0|personal-axis-{uuid.uuid4()}"
    async with app_conn.begin():
        personal = await _seed_personal_project(app_conn, owner_user_id=owner, name="mine")
        in_personal = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_PROJECT_ID, title="in personal"
        )
        await _group_into(app_conn, conversation_id=in_personal, project_id=personal)
        in_collection_only = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_OTHER_PROJECT_ID, title="in collection only"
        )

    client = client_factory(_claims(sub=owner))

    filtered = _ids(client.get(_person_list_path(project_id=personal), headers=_BEARER))

    assert in_personal in filtered, (
        f"the conversation grouped into the PERSONAL project MUST appear when filtering by "
        f"its id; got {filtered!r}. An empty result here is the exact silent failure mode of "
        f"a blind project_id -> collection_id rename: collection_id is never equal to a "
        f"personal_projects.id, so the filter would match nothing."
    )
    assert in_collection_only not in filtered, (
        f"a conversation grouped only into a DIFFERENT collection MUST NOT leak into the "
        f"personal project's filtered list; got {filtered!r}"
    )
    assert filtered == [in_personal], f"expected exactly [{in_personal!r}], got {filtered!r}"


async def test_no_conversation_route_is_nested_under_collections(client_factory: Any) -> None:
    """spec §Scenario: la ruta anidada de borrado ya no existe (A3).

    RENAMED and REWRITTEN from ``test_the_nested_conversation_routes_are_gone``
    (ADR-040 rename-restante, task 3.7). The old body only ever drove the
    RETIRED shape (``/projects/{project_id}/conversations...``), which this
    same change's task 3.3 makes doubly retired: it was never a live route
    (A3 removed the nesting) and it is now ALSO not spelled the way the live
    collection prefix is spelled (``/collections/{collection_id}``). Renaming
    only the function name and leaving the body driving ``/projects/...``
    would still 404 — but for the WRONG reason. FastAPI already returns 404
    for ANY unmatched path, so hitting a URL that is doubly wrong (retired
    shape AND retired prefix spelling) proves nothing about whether a route
    got RE-NESTED under the CURRENT collection prefix, which is the actual
    regression this guard exists to catch. The body below drives
    ``/collections/{collection_id}/...`` — the prefix a careless future change
    could plausibly re-nest a conversation route under — so a regression has
    something real to trip over.

    NEGATIVE CONTROL over the real ASGI app, and it replaces
    ``test_nested_route_matches_the_person_list_filtered_by_that_collection``,
    whose property -- *"the nested route is the person list filtered by its path
    collection"* -- has no subject any more.

    Without a control like this, ADDING the five unnested routes and LEAVING the
    nested ones passes every other scenario, and the 403 that locks the empty-set
    owner out of their own history stays alive through the old URL. The unit
    twin reads the OpenAPI table; this one issues the request, which is the half
    that would catch a route registered outside the schema.
    """
    client = client_factory(_claims())
    conversation_id = str(uuid.uuid4())

    for method, path in (
        ("get", f"/collections/{_PROJECT_ID}/conversations"),
        ("get", f"/collections/{_PROJECT_ID}/conversations/{conversation_id}"),
        ("patch", f"/collections/{_PROJECT_ID}/conversations/{conversation_id}"),
        ("delete", f"/collections/{_PROJECT_ID}/conversations/{conversation_id}"),
        ("post", f"/collections/{_PROJECT_ID}/conversations/{conversation_id}/share"),
    ):
        request = getattr(client, method)
        resp = (
            request(path, json={}, headers=_BEARER)
            if method in {"patch", "post"}
            else request(path, headers=_BEARER)
        )
        assert resp.status_code == 404, (
            f"{method.upper()} {path} MUST NOT be a registered route; it answered "
            f"{resp.status_code}: {resp.text}. A conversation route nested under the "
            f"CURRENT collection prefix would be exactly the regression A3 closed, spelled "
            f"with today's name for the collection segment instead of the retired one."
        )

    # POSITIVE CONTROL: the unnested route really exists, so the 404s above are
    # "this shape is retired" and not "the router failed to load at all".
    assert client.get(_person_list_path(), headers=_BEARER).status_code == 200

    # SECOND POSITIVE CONTROL: the collection prefix itself is alive and well —
    # it just holds the sources routes, not conversations. Without this, a
    # typo'd or dead ``/collections`` prefix would make every 404 above trivially
    # true for a reason that has nothing to do with conversations.
    sources_probe = client.get(f"/collections/{_PROJECT_ID}/sources/formats", headers=_BEARER)
    assert sources_probe.status_code != 404, (
        f"/collections/{{collection_id}}/... itself must be a live prefix (sources routes "
        f"still live there) or the 404s above prove nothing about conversations specifically; "
        f"got {sources_probe.status_code}: {sources_probe.text}"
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
        for item in client_a.get(_person_list_path(), headers=_BEARER).json()["conversations"]
    }

    client_b = client_factory(_claims(sub=_OWNER_B, project_ids=pids))
    b_ids = {
        item["id"]
        for item in client_b.get(_person_list_path(), headers=_BEARER).json()["conversations"]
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
    _assert_problem_json(client.get(_person_list_path(), headers=_BEARER), 401)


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


async def test_detail_returns_the_conversations_own_scope_kind_and_entries(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """general-query-scope §el-scope-de-conversacion-es-un-valor-persistido.

    ``GET /conversations/{id}`` MUST carry the conversation's OWN persisted
    scope — a client visiting this route directly (bookmark, pasted link,
    refresh) has no other source for it on this response. Re-pointed from
    ``..._scope_kind_and_area_id`` (consulta-multi-area-coleccion 2.9): the
    scope travels as ``scope: {kind, entries}`` and the top-level
    ``scope_kind``/``area_id`` are gone. Seeded as a selection so a hardcoded
    General fails (its General sibling is the next test, a deliberate pair).
    """
    area = str(uuid.uuid4())
    async with app_conn.begin():
        await _seed_areas(app_conn, {area: "Detalle área"})
        conversation_id = await _seed_selection_conversation(
            app_conn, owner_user_id=_OWNER_A, entries=((area, None),)
        )

    client = client_factory(_claims())
    resp = client.get(_detail_path(conversation_id), headers=_BEARER)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "scope_kind" not in body and "area_id" not in body, sorted(body)
    assert body["scope"]["kind"] == "selection", body["scope"]
    assert [e["area_id"] for e in body["scope"]["entries"]] == [area], body["scope"]
    assert body["scope"]["entries"][0]["area_name"] == "Detalle área"


async def test_detail_general_conversation_returns_an_explicit_empty_entry_list(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """general-query-scope §el-scope-de-conversacion-es-un-valor-persistido.

    The symmetric half of the pair above: a General conversation's detail
    MUST bring ``scope.entries`` back as an EXPLICIT ``[]``, never omitted — an
    absent key is indistinguishable from "the server forgot to send it".
    """
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(
            app_conn, owner_user_id=_OWNER_A, title="general conversation"
        )

    client = client_factory(_claims())
    resp = client.get(_detail_path(conversation_id), headers=_BEARER)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["scope"] == {"kind": "general", "entries": []}, body.get("scope")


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
    # eight keys too (B2 widened it from five). Asserted as an EQUALITY, not a
    # superset: a rename that started emitting a field the listing does not is
    # the drift this pins.
    assert set(body) == {
        "id",
        "title",
        "updated_at",
        "message_count",
        "project_id",
        "scope_kind",
        "scope_entries",
        "access_state",
    }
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


async def test_patch_conversation_title_without_any_write_permission_returns_200(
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
    # A FRESH OWNER PER RUN, and A3 is why it became necessary. The ordering used
    # to be read through the COLLECTION-filtered listing, which this test seeded
    # exclusively; with the filter retired the read is the whole PERSON history,
    # the container is module scoped, and a shared subject makes the expected
    # order depend on which other tests already ran.
    owner = f"auth0|rename-lift-{uuid.uuid4()}"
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
            owner_user_id=owner,
            project_id=project,
            title="A (older)",
            updated_at=datetime(2026, 8, 1, 9, 0, tzinfo=UTC),
        )
        conv_b = await _seed_conversation(
            app_conn,
            owner_user_id=owner,
            project_id=project,
            title="B (newer)",
            updated_at=datetime(2026, 8, 10, 9, 0, tzinfo=UTC),
        )

    client = client_factory(_claims(sub=owner, project_ids=(project, _PROJECT_ID)))

    before = [
        item["id"]
        for item in client.get(_person_list_path(), headers=_BEARER).json()["conversations"]
    ]
    assert before == [conv_b, conv_a], f"the fixture must start as [B, A]; got {before!r}"

    patch = client.patch(_detail_path(conv_a), json={"title": "A renamed"}, headers=_BEARER)
    assert patch.status_code == 200, patch.text

    after = [
        item["id"]
        for item in client.get(_person_list_path(), headers=_BEARER).json()["conversations"]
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


def test_a_foreign_collection_no_longer_gates_a_conversation_route(client_factory: Any) -> None:
    """spec §A3.3: the segment excluded nobody who had one collection, and everybody who had none.

    RE-POINTED from ``test_conversation_route_with_foreign_project_id_returns_403``,
    which is NOT EXPRESSIBLE any more: there is no collection segment on a
    conversation route to make foreign. The 403-on-foreign-collection rule
    survives UNTOUCHED for the CONTENT routes -- ``api-endpoints
    §coleccion-invisible-retorna-403`` and ``GET|POST /collections/{collection_id}/sources``
    -- and its own tests keep it there.

    What is asserted here instead is the half the retirement rests on: the
    check being removed never excluded an attacker. Anybody with a valid token
    and ONE collection passed it by naming that collection, which is exactly what
    ``_FOREIGN_PROJECT_ID`` used to prove in the negative. So the honest
    replacement is that a caller whose claims contain NO collection at all --
    the §5.3 Miembro -- now reaches their own history, where before they got the
    403 this test used to celebrate.

    The REAL ``RbacService`` is in play; a mocked one would make this assert its
    own mock.
    """
    client = client_factory(_claims(project_ids=()))
    resp = client.get(_person_list_path(), headers=_BEARER)
    assert resp.status_code == 200, (
        f"a caller with an EMPTY set of collections MUST reach their own history: the "
        f"membership check that used to answer 403 here gated a person's access to what is "
        f"theirs, and it excluded only legitimate titleholders. Got {resp.status_code}: "
        f"{resp.text}"
    )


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
    plain = client.get(_person_list_path(), headers=_BEARER)
    forged = client.get(
        f"{_person_list_path()}?org_id={uuid.uuid4()}&owner_user_id={_OWNER_B}", headers=_BEARER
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
    resp = client.get(_person_list_path(), headers=_BEARER)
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
    the other half over the conversation routes — list, detail, rename, delete
    and, since streaming-e-hilo-de-conversacion, the vote (``PUT …/feedback``) —
    and ``POST /query``, against a real engine: not one business statement
    reached PostgreSQL.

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
            "list": client.get(_person_list_path(), headers=_BEARER),
            "detail": client.get(_detail_path(conversation_id), headers=_BEARER),
            "rename": client.patch(
                _detail_path(conversation_id), json={"title": "x"}, headers=_BEARER
            ),
            "delete": client.delete(_detail_path(delete_target), headers=_BEARER),
            # streaming-e-hilo-de-conversacion D6: the sixth conversation route.
            "feedback": client.put(
                f"/conversations/{delete_target}/messages/{uuid.uuid4()}/feedback",
                json={"value": "up"},
                headers=_BEARER,
            ),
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

    listing = client.get(_person_list_path(), headers=_BEARER).json()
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


async def test_delete_destroys_only_the_named_conversation_regardless_of_collection(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el borrado destruye la fila nombrada y sólo esa, sin importar la colección (A3).

    REPOINTED TWICE, never deleted. It began as
    ``test_delete_with_wrong_project_id_destroys_nothing_and_returns_404`` -- the
    ONLY killer the collection axis ever had (measured: mutating the axis out of
    the other six identity predicates left the suite green) -- then became
    ``test_delete_own_conversation_from_another_collection_path_returns_204_and_destroys_only_that_row``
    when identity moved to ``id``.

    A3 makes that second name unbuildable: there is no path collection to
    address the row from. The property that SURVIVES, and the one that actually
    carried the weight in both versions, is the bystander: a delete matching by
    ``id`` alone MUST destroy exactly the row the URL named and nothing else.
    Three neighbours are seeded -- one in another collection and one General --
    so "204 and the turns are gone" cannot pass for a statement that deleted
    more than it was asked to.

    What still closes the delete against ANOTHER OWNER is the policy (``org_id``
    AND ``owner_user_id``), covered by
    ``test_other_owner_conversation_delete_returns_404_and_leaves_it_intact``.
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

    # No collection anywhere in the request (A3). The caller's membership is
    # irrelevant to this route now; what bounds it is the owner policy.
    client = client_factory(_claims(sub=_OWNER_A))
    resp = client.delete(_detail_path(in_col_1), headers=_BEARER)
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


async def test_delete_a_general_conversation_returns_204(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: una conversación General es borrable por su dueño.

    RE-POINTED from ``test_delete_a_general_conversation_with_null_collection_returns_204``
    (consulta-multi-area-coleccion): ``conversations.collection_id`` was dropped
    by ``a6b7c8d9e0f1``, so "null collection" no longer describes anything.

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


async def _entry_count(
    app_conn: AsyncConnection, *, owner_user_id: str, conversation_id: str
) -> int:
    """The selection entries of one conversation, read under the OWNER's own GUCs."""
    await app_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await app_conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    return int(
        (
            await app_conn.execute(
                sa.text(
                    "SELECT count(*) FROM conversation_scope_entries "
                    "WHERE conversation_id = CAST(:cid AS uuid)"
                ),
                {"cid": conversation_id},
            )
        ).scalar_one()
    )


async def test_deleting_a_conversation_deletes_its_selection_entries(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec conversation-persistence §Scenario: borrar la conversación borra sus entradas.

    Two entries, and a NEIGHBOUR selection of the same owner on the SAME area:
    the entry delete is keyed by ``conversation_id`` alone, so a predicate that
    widened to the area (or to the owner) would take the neighbour's entry with
    it -- and with ``NO ACTION`` on the FK that would not even fail, it would
    just strand the neighbour as a selection with no entries.
    """
    area_a, area_b = str(uuid.uuid4()), str(uuid.uuid4())
    async with app_conn.begin():
        await _seed_areas(app_conn, {area_a: f"Del A {area_a[:8]}", area_b: f"Del B {area_b[:8]}"})
        doomed = await _seed_selection_conversation(
            app_conn,
            owner_user_id=_OWNER_A,
            entries=((area_a, None), (area_b, ("confidencial",))),
        )
        neighbour = await _seed_selection_conversation(
            app_conn, owner_user_id=_OWNER_A, entries=((area_a, None),)
        )
        before = await _entry_count(app_conn, owner_user_id=_OWNER_A, conversation_id=doomed)
    assert before == 2, f"setup: the conversation MUST start with two entries, got {before}"

    client = client_factory(_claims(sub=_OWNER_A))
    resp = client.delete(_detail_path(doomed), headers=_BEARER)
    assert resp.status_code == 204, resp.text

    async with app_conn.begin():
        remaining = await _entry_count(app_conn, owner_user_id=_OWNER_A, conversation_id=doomed)
        neighbour_entries = await _entry_count(
            app_conn, owner_user_id=_OWNER_A, conversation_id=neighbour
        )
        still_there = await _conversation_row_exists(
            app_conn, owner_user_id=_OWNER_A, conversation_id=doomed
        )
    assert not still_there, "the conversation itself MUST be gone"
    assert remaining == 0, f"no entry of the deleted conversation may survive; found {remaining}"
    assert neighbour_entries == 1, (
        f"the neighbour's entry on the same area MUST survive; found {neighbour_entries} of 1"
    )


async def test_deleting_the_parent_without_its_scope_entries_fails_with_23503(
    app_conn: AsyncConnection,
) -> None:
    """spec §Scenario: borrar el padre sin borrar sus entradas falla con 23503.

    The FK ``conversation_scope_entries_conversation_fkey`` is ``NO ACTION`` on
    purpose (design D7, the conversation-hard-delete D1 principle): a delete
    path that ever forgot the explicit entry ``DELETE`` must fail LOUDLY, never
    leave orphans and never cascade silently. This is the test that kills an
    ``ON DELETE CASCADE`` added to the migration: under CASCADE the parent
    delete succeeds and the assertion on the SQLSTATE fails.

    Run as ``mobeats_app`` under the owner's GUCs -- the same role and policy
    the product's delete runs with -- inside a transaction that is always
    rolled back, then the entries are counted from a fresh one.
    """
    area_a, area_b = str(uuid.uuid4()), str(uuid.uuid4())
    async with app_conn.begin():
        await _seed_areas(app_conn, {area_a: f"Fk A {area_a[:8]}", area_b: f"Fk B {area_b[:8]}"})
        conversation_id = await _seed_selection_conversation(
            app_conn,
            owner_user_id=_OWNER_A,
            entries=((area_a, None), (area_b, ("restringido",))),
        )
        await _seed_turn(
            app_conn,
            owner_user_id=_OWNER_A,
            conversation_id=conversation_id,
            turn_index=0,
            question="q0",
        )

    sqlstate: str | None = None
    transaction = await app_conn.begin()
    try:
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": _OWNER_A}
        )
        await app_conn.execute(
            sa.text("DELETE FROM conversation_messages WHERE conversation_id = :cid"),
            {"cid": conversation_id},
        )
        try:
            await app_conn.execute(
                sa.text("DELETE FROM conversations WHERE id = :cid"), {"cid": conversation_id}
            )
        except sa.exc.DBAPIError as exc:
            sqlstate = getattr(exc.orig, "sqlstate", None)
    finally:
        await transaction.rollback()

    assert sqlstate == "23503", (
        "deleting the parent while its scope entries still exist MUST fail with a "
        f"foreign-key violation (23503), never cascade or orphan; got sqlstate={sqlstate!r}"
    )
    async with app_conn.begin():
        entries = await _entry_count(
            app_conn, owner_user_id=_OWNER_A, conversation_id=conversation_id
        )
        still_there = await _conversation_row_exists(
            app_conn, owner_user_id=_OWNER_A, conversation_id=conversation_id
        )
    assert still_there and entries == 2, (
        f"the failed delete MUST leave the row and both entries intact; row={still_there}, "
        f"entries={entries}"
    )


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


async def test_read_and_rename_a_collection_bound_conversation_need_no_collection(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """The collection stops being an axis of the read and the rename, in BOTH directions.

    RE-POINTED from
    ``test_read_and_rename_own_conversation_from_another_collection_path_succeed``,
    whose request -- addressing a row of ``col-1`` through the path of ``col-2``
    -- A3 makes unbuildable.

    The property survives with its second half intact. Together with the
    NULL-collection test above, the pair pins both directions of the move for
    ``_GET_CONVERSATION_SQL`` and ``_RENAME_CONVERSATION_SQL``: a row with NO
    collection matches, AND a row that HAS one is reachable without naming it.
    Only the first would leave the axis half unpinned -- a statement still
    filtering ``collection_id = :cid`` would pass it whenever the bind happened
    to be right.

    The caller here holds NO collections at all (``project_ids=()``), which is
    what makes "without naming it" mean something: under the old route this same
    subject had no legal value to put in the segment and got a 403.
    """
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn,
            owner_user_id=_OWNER_A,
            project_id=_PROJECT_ID,
            title="reachable without its collection",
        )
        await _seed_turn(
            app_conn,
            owner_user_id=_OWNER_A,
            conversation_id=conversation_id,
            turn_index=0,
            question="q0",
        )

    client = client_factory(_claims(sub=_OWNER_A, project_ids=()))
    path = _detail_path(conversation_id)

    detail = client.get(path, headers=_BEARER)
    assert detail.status_code == 200, detail.text
    assert detail.json()["id"] == conversation_id
    assert len(detail.json()["turns"]) == 1, (
        f"the turn MUST come back too, or a 200 over an empty body would pass; got "
        f"{detail.json()!r}"
    )

    renamed = client.patch(path, json={"title": "renamed without a collection"}, headers=_BEARER)
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["title"] == "renamed without a collection"


# ---------------------------------------------------------------------------
# conversation-hard-delete, U3 — the ABSENCE of a named permission preserves what
# demanding one would have denied
# (spec §autorizacion-owner-scoped-sin-permiso-nombrado-una-regla-sin-excepciones)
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
#
# READ OFF THE REAL ROOT LOGGER, NEVER ``caplog`` (consulta-multi-area-coleccion
# 3.9). ``caplog`` installs its own handler at level 0, so a ``.info`` ->
# ``.debug`` mutant of the audit line would still be captured and every test
# below would stay green while production went silent. ``root_info_records``
# arms the root logger at the level ``configure_logging("INFO")`` sets in
# production and collects only what that level lets through.
# ---------------------------------------------------------------------------


@pytest.fixture
def root_info_records() -> Iterator[list[logging.LogRecord]]:
    """Every record that reaches the ROOT logger at its production INFO level."""
    seen: list[logging.LogRecord] = []

    class _Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            seen.append(record)

    root = logging.getLogger()
    saved_level = root.level
    handler = _Collect(level=logging.INFO)
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    try:
        yield seen
    finally:
        root.removeHandler(handler)
        root.setLevel(saved_level)


def _audit_lines(records: list[logging.LogRecord]) -> list[logging.LogRecord]:
    return [r for r in records if r.getMessage().startswith("delete_conversation: OK")]


async def test_delete_conversation_logs_one_audit_line_with_org_scope_and_turn_count(
    app_conn: AsyncConnection,
    client_factory: Any,
    root_info_records: list[logging.LogRecord],
) -> None:
    """spec §Scenario: delete exitoso emite exactamente una línea de auditoría.

    RE-POINTED from ``..._with_org_project_id_and_turn_count``. The line used to
    carry the ``project_id`` OF THE PATH and A3 retires that segment, so the
    field is replaced by the row's own scope: ``scope_kind`` and the LIST of
    ``area_id`` of its selection entries (consulta-multi-area-coleccion 3.9).

    IT IS NOT REPLACED BY THE ROW'S ``collection_id``, AND THAT IS THE DECISION
    THIS TEST PINS. ``POST /query`` is the only writer of conversations and binds
    no collection, so such a field would read ``None`` for 100% of future
    deletions -- a constant audit column is noise that looks like data. The
    assertion below is therefore in BOTH directions: the scope is present, and
    ``project_id=`` is absent.

    TWO entries, ``[A:toda, B:{C}]``, deliberately: with one entry the old
    single-area label (``_single_entry_area``) and the list are
    indistinguishable, and "the first entry's area" would pass too. The
    explicit-folder entry also proves the folders themselves (collections) do
    not leak into the line. The General branch has its own test right below,
    which is what stops a hardcoded list from passing this one.

    Two turns seeded deliberately (task 5.1's exact number), so the count in
    the log line is not trivially right by construction (0 or 1 would not
    distinguish "the real rowcount" from "a hardcoded constant").
    """
    area_a, area_b = str(uuid.uuid4()), str(uuid.uuid4())
    async with app_conn.begin():
        await _seed_areas(
            app_conn, {area_a: f"Audited A {area_a[:8]}", area_b: f"Audited B {area_b[:8]}"}
        )
        conversation_id = await _seed_selection_conversation(
            app_conn,
            owner_user_id=_OWNER_A,
            entries=((area_a, None), (area_b, ("confidencial",))),
            title="audited",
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
    resp = client.delete(_detail_path(conversation_id), headers=_BEARER)
    assert resp.status_code == 204, resp.text

    audit_records = _audit_lines(root_info_records)
    assert len(audit_records) == 1, (
        f"expected exactly ONE audit line for a successful delete; found "
        f"{len(audit_records)}: {[r.getMessage() for r in audit_records]!r}"
    )
    record = audit_records[0]
    assert record.levelname == "INFO"
    message = record.getMessage()
    assert _ORG_ID in message, f"the audit line MUST carry org_id: {message!r}"
    assert conversation_id in message, f"the audit line MUST carry conversation_id: {message!r}"
    assert "scope_kind=selection" in message, (
        f"the audit line MUST carry the row's declared scope kind: {message!r}"
    )
    assert f"area_ids=[{area_a},{area_b}]" in message, (
        f"and the area of EVERY entry, in position order, read back from the entries that "
        f"were destroyed: {message!r}"
    )
    assert "turns_deleted=2" in message, (
        f"the turn count MUST come from the child delete's rowcount (2 seeded), not a "
        f"hardcoded value: {message!r}"
    )
    assert "project_id=" not in message, (
        f"the path's project_id is GONE and MUST NOT come back -- neither from the path, "
        f"which no longer exists, nor as the row's collection_id, which would be None for "
        f"every conversation /query creates: {message!r}"
    )
    assert "collection_id" not in message, (
        f"a constant audit column is noise that looks like data (A3): {message!r}"
    )


async def test_delete_of_a_general_conversation_audits_general_scope_with_no_area(
    app_conn: AsyncConnection,
    client_factory: Any,
    root_info_records: list[logging.LogRecord],
) -> None:
    """spec §Scenario: el borrado de una conversación General audita scope general sin área.

    POSITIVE CONTROL of the test above, and it is load-bearing: without it a
    line with the area list hardcoded to some fixed value passes the selection
    case exactly like the correct implementation.

    General is also the shape ``POST /query`` writes for every row it creates
    today, so this is the branch that will produce almost all real audit lines.
    """
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(
            app_conn, owner_user_id=_OWNER_A, title="general, audited"
        )

    client = client_factory(_claims(sub=_OWNER_A))
    resp = client.delete(_detail_path(conversation_id), headers=_BEARER)
    assert resp.status_code == 204, resp.text

    audit_records = _audit_lines(root_info_records)
    assert len(audit_records) == 1, (
        f"expected exactly ONE audit line; found {[r.getMessage() for r in audit_records]!r}"
    )
    message = audit_records[0].getMessage()
    assert "scope_kind=general" in message, (
        f"a General conversation MUST audit as General: {message!r}"
    )
    assert "area_ids=[]" in message, (
        f"and MUST carry an EMPTY area list -- a list hardcoded to a fixed value would pass "
        f"the selection test above and be caught only here: {message!r}"
    )
    assert "turns_deleted=0" in message, (
        f"the count MUST still be the real rowcount, zero included: {message!r}"
    )


async def test_delete_conversation_audit_line_omits_owner_user_id_and_transcript(
    app_conn: AsyncConnection,
    client_factory: Any,
    root_info_records: list[logging.LogRecord],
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
    resp = client.delete(_detail_path(conversation_id), headers=_BEARER)
    assert resp.status_code == 204, resp.text

    audit_records = _audit_lines(root_info_records)
    assert len(audit_records) == 1, f"expected exactly one audit line; found {audit_records!r}"
    message = audit_records[0].getMessage()
    assert _OWNER_A not in message, f"owner_user_id MUST NOT appear in the audit line: {message!r}"
    assert "salary" not in message.lower(), (
        f"no fragment of the question or answer may appear in the audit line: {message!r}"
    )


async def test_delete_conversation_gate_miss_emits_no_audit_line(
    app_conn: AsyncConnection,
    client_factory: Any,
    root_info_records: list[logging.LogRecord],
) -> None:
    """spec §Scenario: un 404 no emite línea de borrado.

    A NEGATIVE test over a capture path is vacuous unless the path is proven
    to work, so a real delete runs first through the same client and MUST be
    captured; only then is the empty result of the 404 evidence.
    """
    async with app_conn.begin():
        control_id = await _seed_general_conversation(app_conn, owner_user_id=_OWNER_A)
    unknown_id = str(uuid.uuid4())
    client = client_factory(_claims(sub=_OWNER_A))
    control = client.delete(_detail_path(control_id), headers=_BEARER)
    assert control.status_code == 204, control.text
    assert len(_audit_lines(root_info_records)) == 1, (
        "POSITIVE CONTROL: a real delete MUST reach the root logger, or the empty result "
        "below proves nothing"
    )
    root_info_records.clear()

    resp = client.delete(_detail_path(unknown_id), headers=_BEARER)
    _assert_problem_json(resp, 404)

    audit_records = _audit_lines(root_info_records)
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


async def test_the_project_filter_ignores_the_collection_a_conversation_belongs_to(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §A3.4: a personal project crosses collections BY DESIGN.

    RE-POINTED from ``test_collection_and_project_filters_compose_without_cancelling_each_other``,
    whose property -- *"los dos filtros son ejes independientes y componen"* --
    needs two filters and there is only one left.

    What replaces it is the reason the retired axis could never have been the
    right one to keep: ``docs/requirements/casos-de-uso…:99`` says a project
    *"puede agrupar conversaciones de distintas áreas — no está atado a una
    sola"*. So the project filter MUST return rows from DIFFERENT collections and
    from none at all. A listing that still narrowed by collection somewhere would
    return a strict subset of this and fail.
    """
    owner = f"auth0|crosses-collections-{uuid.uuid4()}"
    async with app_conn.begin():
        project = await _seed_personal_project(app_conn, owner_user_id=owner, name="p-1")
        in_col_1 = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_PROJECT_ID, title="col-1, grouped"
        )
        in_col_2 = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_OTHER_PROJECT_ID, title="col-2, grouped"
        )
        general = await _seed_general_conversation(app_conn, owner_user_id=owner)
        ungrouped = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_PROJECT_ID, title="col-1, ungrouped"
        )
        for conversation_id in (in_col_1, in_col_2, general):
            await _group_into(app_conn, conversation_id=conversation_id, project_id=project)

    client = client_factory(_claims(sub=owner))

    grouped = set(_ids(client.get(_person_list_path(project_id=project), headers=_BEARER)))
    assert grouped == {in_col_1, in_col_2, general}, (
        f"a personal project groups conversations of DIFFERENT collections and of none, so the "
        f"filter MUST return all three; got {sorted(grouped)!r}"
    )
    assert ungrouped not in grouped, (
        f"and the ungrouped row of the SAME collection MUST NOT appear -- otherwise the filter "
        f"is not filtering; got {sorted(grouped)!r}"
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


# ---------------------------------------------------------------------------
# Addendum 3 — el-titular-de-conjunto-vacio-alcanza-su-propio-historial
#
# THE CLASS OF USER THIS EXISTS FOR IS NOT AN EDGE CASE. `general-query-scope
# §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error` names it
# first-class: a *"Miembro de área cuyo Nivel no tenga ninguna carpeta habilitada
# en ninguna área (§5.3)"*. That subject HAS an Area and a Level, is correctly
# provisioned, and their authorized set is empty anyway — so the defect cannot be
# closed by provisioning, and `authorize_scope` is forbidden from collapsing
# *empty scope* with *unresolvable scope*.
#
# `project_ids=()` is what produces that profile here: `tests/conftest.py`'s
# `_legacy_access_profile` translates `claims.project_ids` into
# `AccessProfile.collection_ids` exactly.
# ---------------------------------------------------------------------------


def _empty_set_claims(sub: str) -> Claims:
    """The §5.3 Miembro: correctly provisioned, and `collection_ids == ()`.

    ``role="analyst"`` on purpose, so the subject DOES hold the platform
    permissions. Otherwise a 403 could be blamed on a missing capability and the
    tests below would not be about the collection axis at all — which is the one
    thing they exist to isolate.
    """
    return _claims(sub=sub, project_ids=())


async def test_owner_with_an_empty_authorized_set_can_open_their_own_conversation(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el dueño sin ninguna colección autorizada puede abrir lo suyo (A3)."""
    owner = f"auth0|empty-open-{uuid.uuid4()}"
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(
            app_conn, owner_user_id=owner, title="born from a General query"
        )
        for index in range(2):
            await _seed_turn(
                app_conn,
                owner_user_id=owner,
                conversation_id=conversation_id,
                turn_index=index,
                question=f"q{index}",
            )

    client = client_factory(_empty_set_claims(owner))
    resp = client.get(_detail_path(conversation_id), headers=_BEARER)

    assert resp.status_code == 200, (
        f"a titleholder whose authorized set is EMPTY MUST be able to open their own "
        f"conversation — never 403. Got {resp.status_code}: {resp.text}"
    )
    assert len(resp.json()["turns"]) == 2, (
        f"and the turns MUST come back, or a 200 over an empty body would pass; got {resp.json()!r}"
    )
    # consulta-multi-area-coleccion 2.8: born in General with no citations
    # (provenance '{}'), so an EMPTY readable set still sees both turns whole.
    body = resp.json()
    assert body["access_state"] == "ok", body
    assert [t["hidden"] for t in body["turns"]] == [False, False], body["turns"]
    assert [t["question"] for t in body["turns"]] == ["q0", "q1"], body["turns"]


async def test_owner_with_an_empty_authorized_set_can_rename_their_own_conversation(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el dueño sin ninguna colección autorizada puede renombrar lo suyo (A3)."""
    owner = f"auth0|empty-rename-{uuid.uuid4()}"
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(app_conn, owner_user_id=owner)

    client = client_factory(_empty_set_claims(owner))
    resp = client.patch(
        _detail_path(conversation_id), json={"title": "Mine to name"}, headers=_BEARER
    )

    assert resp.status_code == 200, (
        f"renaming what is YOURS MUST NOT require belonging to a collection — never 403. "
        f"Got {resp.status_code}: {resp.text}"
    )
    assert resp.json()["title"] == "Mine to name"


async def test_owner_with_an_empty_authorized_set_can_delete_their_own_conversation(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el dueño sin ninguna colección autorizada puede borrar lo suyo (A3).

    WITHOUT THIS SCENARIO THE UNNESTING HAS NO KILLER. With ONE collection in
    the set, the nested route and the unnested one behave identically and no
    other test tells them apart: the owner simply names that collection in the
    path. Only the EMPTY set distinguishes them, and it is precisely the state
    §5.3 declares legal.

    The row is created the way ``POST /query`` creates it — General, with
    ``collection_id IS NULL`` — because that is the only way a conversation
    comes into existence (there is no ``POST /conversations`` by design), and it
    is what made the old state *"a permanently undeletable row"*.
    """
    owner = f"auth0|empty-delete-{uuid.uuid4()}"
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(app_conn, owner_user_id=owner)
        for index in range(2):
            await _seed_turn(
                app_conn,
                owner_user_id=owner,
                conversation_id=conversation_id,
                turn_index=index,
                question=f"q{index}",
            )

    client = client_factory(_empty_set_claims(owner))
    resp = client.delete(_detail_path(conversation_id), headers=_BEARER)

    assert resp.status_code == 204, (
        f"the owner of an EMPTY authorized set MUST be able to destroy what they were "
        f"allowed to create — a row that is creatable and not destroyable is exactly the "
        f"state api/routers/conversations.py declares 'actively WRONG'. Got "
        f"{resp.status_code}: {resp.text}"
    )

    async with app_conn.begin():
        still_there = await _conversation_row_exists(
            app_conn, owner_user_id=owner, conversation_id=conversation_id
        )
        remaining = await _turn_count(
            app_conn, owner_user_id=owner, conversation_id=conversation_id
        )
    assert not still_there, "the conversation MUST be gone"
    assert remaining == 0, f"and its two turns with it; found {remaining}"


async def test_owner_with_collections_completes_the_same_lifecycle(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: control positivo — un titular con colecciones sigue teniendo el mismo ciclo.

    Without this control, an implementation that BROKE the ordinary case in
    order to fix the empty one passes every test above.
    """
    owner = f"auth0|with-collections-{uuid.uuid4()}"
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=owner, project_id=_PROJECT_ID, title="area bound"
        )
        await _seed_turn(
            app_conn,
            owner_user_id=owner,
            conversation_id=conversation_id,
            turn_index=0,
            question="q0",
        )

    client = client_factory(_claims(sub=owner))

    assert conversation_id in _ids(client.get(_person_list_path(), headers=_BEARER))
    assert client.get(_detail_path(conversation_id), headers=_BEARER).status_code == 200
    assert (
        client.patch(
            _detail_path(conversation_id), json={"title": "renamed"}, headers=_BEARER
        ).status_code
        == 200
    )
    assert client.delete(_detail_path(conversation_id), headers=_BEARER).status_code == 204

    async with app_conn.begin():
        still_there = await _conversation_row_exists(
            app_conn, owner_user_id=owner, conversation_id=conversation_id
        )
    assert not still_there, "the delete MUST destroy the row for an ordinary owner too"


async def test_an_empty_set_subject_still_cannot_reach_another_owners_conversation(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: la frontera de propietario NO se relaja (A3).

    THE CONTROL THAT STOPS THIS REQUIREMENT FROM BEING READ AS AN OPENING, and
    it is a security boundary, so it is also covered by mutation. The set of
    reachable rows did not change: it is *the caller's own*, and
    ``tenant_owner_isolation_conversations`` (``org_id`` + ``owner_user_id``,
    ``FORCE``) enforces that in the DATABASE. Removing the collection check
    could not widen it, and this asserts that literally.

    404 and never 403, for the standard existence-oracle reason: a 403 would
    confirm somebody else's conversation exists.
    """
    owner = f"auth0|the-owner-{uuid.uuid4()}"
    stranger = f"auth0|empty-stranger-{uuid.uuid4()}"
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=owner, title="not the stranger's"
        )
        await _seed_turn(
            app_conn,
            owner_user_id=owner,
            conversation_id=conversation_id,
            turn_index=0,
            question="q0",
        )

    client = client_factory(_empty_set_claims(stranger))

    _assert_problem_json(client.get(_detail_path(conversation_id), headers=_BEARER), 404)
    _assert_problem_json(
        client.patch(_detail_path(conversation_id), json={"title": "mine now"}, headers=_BEARER),
        404,
    )
    _assert_problem_json(client.delete(_detail_path(conversation_id), headers=_BEARER), 404)

    async with app_conn.begin():
        still_there = await _conversation_row_exists(
            app_conn, owner_user_id=owner, conversation_id=conversation_id
        )
        remaining = await _turn_count(
            app_conn, owner_user_id=owner, conversation_id=conversation_id
        )
    assert still_there, "the owner's conversation MUST survive untouched"
    assert remaining == 1, f"and so MUST its turn; found {remaining}"


async def test_a_subject_with_no_content_capability_can_use_all_own_conversation_routes(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: un sujeto sin ninguna capacidad de contenido ejerce las cinco rutas.

    POSITIVE CONTROL of ``test_owner_scoped_handlers_demand_no_named_permission``,
    and the one that makes it more than a signature read: reading the demand off
    a dependency does not prove the request arrives. An implementation that
    gated ANY of the four on a capability fails here and passes there.

    ``role="viewer"`` translates to a Miembro with ZERO platform permissions
    (``tests/conftest.py``), which is exactly the subject a capability gate
    would lock out of its own history. ``POST .../share`` is deliberately NOT in
    this list: sharing IS a capability, and its 403 for this subject is the
    correct answer, pinned by ``test_share_forbidden_when_permission_is_off``.
    """
    owner = f"auth0|no-capability-{uuid.uuid4()}"
    async with app_conn.begin():
        conversation_id = await _seed_conversation(
            app_conn, owner_user_id=owner, title="a read-only subject's own"
        )
        await _seed_turn(
            app_conn,
            owner_user_id=owner,
            conversation_id=conversation_id,
            turn_index=0,
            question="q0",
        )

    client = client_factory(_claims(sub=owner, role="viewer"))

    listing = client.get(_person_list_path(), headers=_BEARER)
    assert listing.status_code == 200, f"list: {listing.text}"
    assert conversation_id in _ids(listing)

    detail = client.get(_detail_path(conversation_id), headers=_BEARER)
    assert detail.status_code == 200, f"detail: {detail.text}"

    renamed = client.patch(
        _detail_path(conversation_id), json={"title": "still mine"}, headers=_BEARER
    )
    assert renamed.status_code == 200, f"rename: {renamed.text}"

    deleted = client.delete(_detail_path(conversation_id), headers=_BEARER)
    assert deleted.status_code == 204, (
        f"a subject with no content capability MUST be able to delete its own conversation — "
        f"gating it would leave that subject with a permanently undeletable row: "
        f"{deleted.text}"
    )


async def test_person_scoped_list_does_not_require_an_admin_subject(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el listado por persona no exige ser administrador.

    This scenario exists because the failure mode is SILENT IN THE WRONG
    DIRECTION: wiring the route with ``require_org()`` leaves it green for
    whoever writes it — they test with an admin token — and 403 for every
    Member, locking a person's own history behind an administration permission.
    """
    owner = f"auth0|plain-member-{uuid.uuid4()}"
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(app_conn, owner_user_id=owner)

    # `role="viewer"` is a Miembro with ZERO platform permissions and, crucially,
    # `is_admin=False`. `require_org()`/`require_admin_subject()` would both 403.
    client = client_factory(_claims(sub=owner, role="viewer", project_ids=()))
    resp = client.get(_person_list_path(), headers=_BEARER)

    assert resp.status_code == 200, (
        f"an area Member with no administration permission MUST see their own history: "
        f"{resp.status_code} {resp.text}"
    )
    assert conversation_id in _ids(resp), (
        f"and the conversation MUST be in it, or a 200 over an empty list would pass; got "
        f"{resp.json()!r}"
    )


# ---------------------------------------------------------------------------
# consulta-multi-area-coleccion B2b — every read re-evaluates the reader's
# CURRENT access (conversation-endpoints
# §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector, D8-D10)
#
# The reader's grants are declared with `_reader_claims` (folders -> collections)
# and each turn's provenance is seeded explicitly, so "revoked" is a reader whose
# folders no longer include a collection the turn cites. Collections are fresh
# uuids per test: `source_collection_ids` carries no foreign key, which is
# exactly why a deleted collection stays in a provenance and hides the turn.
# ---------------------------------------------------------------------------

_P = "publico_interno"
_C = "confidencial"
_CONTENT_FIELDS = ("question", "answer", "sources", "usage", "confidence", "retrieval_agreement")


def _folders() -> dict[str, str]:
    """Fresh area and collection ids for Tecnología/{P,C} and Marketing/{C}."""
    return {
        "tec": str(uuid.uuid4()),
        "mkt": str(uuid.uuid4()),
        "tec_p": str(uuid.uuid4()),
        "tec_c": str(uuid.uuid4()),
        "mkt_c": str(uuid.uuid4()),
    }


def _detail(client: Any, conversation_id: str, query: str = "") -> dict[str, Any]:
    resp = client.get(_detail_path(conversation_id) + query, headers=_BEARER)
    assert resp.status_code == 200, f"{resp.status_code}: {resp.text}"
    body: dict[str, Any] = resp.json()
    return body


def _assert_hidden_marker(turn: dict[str, Any], *, turn_index: int) -> None:
    assert turn["hidden"] is True, turn
    assert turn["turn_index"] == turn_index, turn
    assert turn["id"] and turn["created_at"], f"a marker keeps its id and created_at: {turn!r}"
    for field in _CONTENT_FIELDS:
        assert turn[field] is None, f"a hidden turn MUST carry {field}=null; got {turn!r}"


async def test_an_own_turn_citing_a_revoked_folder_is_hidden_on_read(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: un turno propio que cita una carpeta revocada se oculta.

    Frontera de seguridad: the second turn cites ``Tecnología/C`` and the owner
    lost ``(Tecnología, C)``. It comes back as a marker in its own place while
    the first and third stay whole. The six content columns are ALSO asserted
    NULL on the SQL row itself (``_LIST_TURNS_SQL`` with the same readable
    set), because "nulled in the query, not in Python" is the property: a
    filter applied after the fetch would pass the HTTP half and fail this one.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _LIST_TURNS_SQL,
    )

    owner = f"auth0|revoked-folder-{uuid.uuid4()}"
    f = _folders()
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(app_conn, owner_user_id=owner)
        for index, cited in enumerate((f["tec_p"], f["tec_c"], f["tec_p"])):
            await _seed_turn(
                app_conn,
                owner_user_id=owner,
                conversation_id=conversation_id,
                turn_index=index,
                question=f"q{index}",
                provenance=(cited,),
                sources='[{"id": "chunk"}]',
            )

    reader = _reader_claims(owner, {(f["tec"], _P): (f["tec_p"],)})
    body = _detail(client_factory(reader), conversation_id)

    assert body["access_state"] == "partial", body
    first, second, third = body["turns"]
    assert (first["hidden"], first["question"], first["sources"]) == (
        False,
        "q0",
        [{"id": "chunk"}],
    ), first
    assert (third["hidden"], third["question"]) == (False, "q2"), third
    _assert_hidden_marker(second, turn_index=1)

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner}
        )
        rows = (
            (
                await app_conn.execute(
                    _LIST_TURNS_SQL,
                    {
                        "conversation_id": conversation_id,
                        "limit": 10,
                        "before": None,
                        "readable": [f["tec_p"]],
                    },
                )
            )
            .mappings()
            .all()
        )
    hidden_row = next(row for row in rows if row["turn_index"] == 1)
    assert hidden_row["hidden"] is True
    assert {field: hidden_row[field] for field in _CONTENT_FIELDS} == dict.fromkeys(
        _CONTENT_FIELDS
    ), f"the SQL row itself MUST carry the six content columns NULL; got {dict(hidden_row)!r}"


async def test_a_turn_is_hidden_when_any_of_its_cited_folders_is_unreadable(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: un turno que cita dos carpetas se oculta si falta cualquiera.

    Containment, not overlap: reading ``Tecnología/P`` is not enough for a turn
    that also cites ``Marketing/C``.
    """
    owner = f"auth0|two-folders-{uuid.uuid4()}"
    f = _folders()
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(app_conn, owner_user_id=owner)
        await _seed_turn(
            app_conn,
            owner_user_id=owner,
            conversation_id=conversation_id,
            turn_index=0,
            question="mixed",
            provenance=(f["tec_p"], f["mkt_c"]),
        )

    reader = _reader_claims(owner, {(f["tec"], _P): (f["tec_p"],)})
    body = _detail(client_factory(reader), conversation_id)

    _assert_hidden_marker(body["turns"][0], turn_index=0)
    assert body["access_state"] == "blocked", body


async def test_regaining_access_shows_the_hidden_turn_again(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: recuperar el acceso vuelve a mostrar el turno.

    Hiding is not deleting: the SAME row, read with the grant restored, comes
    back whole — question, answer and citations.
    """
    owner = f"auth0|regain-{uuid.uuid4()}"
    f = _folders()
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(app_conn, owner_user_id=owner)
        await _seed_turn(
            app_conn,
            owner_user_id=owner,
            conversation_id=conversation_id,
            turn_index=0,
            question="mixed",
            answer="the answer",
            provenance=(f["tec_p"], f["mkt_c"]),
            sources='[{"id": "chunk-mkt"}]',
        )

    without = _reader_claims(owner, {(f["tec"], _P): (f["tec_p"],)})
    _assert_hidden_marker(
        _detail(client_factory(without), conversation_id)["turns"][0], turn_index=0
    )

    regained = _reader_claims(owner, {(f["tec"], _P): (f["tec_p"],), (f["mkt"], _C): (f["mkt_c"],)})
    body = _detail(client_factory(regained), conversation_id)
    turn = body["turns"][0]
    assert (turn["hidden"], turn["question"], turn["answer"], turn["sources"]) == (
        False,
        "mixed",
        "the answer",
        [{"id": "chunk-mkt"}],
    ), turn
    assert body["access_state"] == "ok"


async def test_a_turn_without_citations_is_always_visible(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: un turno sin citas es siempre visible.

    ``'{}'`` — a lack-of-context answer and a failed turn with ``answer`` NULL —
    is contained in ANY readable set, the empty one included.
    """
    owner = f"auth0|no-citations-{uuid.uuid4()}"
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(app_conn, owner_user_id=owner)
        await _seed_turn(
            app_conn,
            owner_user_id=owner,
            conversation_id=conversation_id,
            turn_index=0,
            question="no context",
            answer="No encontré información.",
            provenance=(),
        )
        await _seed_turn(
            app_conn,
            owner_user_id=owner,
            conversation_id=conversation_id,
            turn_index=1,
            question="failed",
            answer=None,
            confidence=None,
            retrieval_agreement=None,
            provenance=(),
        )

    body = _detail(client_factory(_reader_claims(owner, {})), conversation_id)

    assert body["access_state"] == "ok", body
    assert [(t["hidden"], t["question"]) for t in body["turns"]] == [
        (False, "no context"),
        (False, "failed"),
    ], body["turns"]
    assert body["turns"][1]["answer"] is None


async def test_a_turn_with_null_provenance_is_hidden_for_every_reader(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: una procedencia NULL se oculta para todo lector.

    Frontera de seguridad (Q2): an uncertain legacy turn is hidden even for a
    reader who can read every folder of the organization — NULL never
    defaults to visible.
    """
    owner = f"auth0|null-provenance-{uuid.uuid4()}"
    f = _folders()
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(app_conn, owner_user_id=owner)
        await _seed_turn(
            app_conn,
            owner_user_id=owner,
            conversation_id=conversation_id,
            turn_index=0,
            question="legacy uncertain",
            provenance=None,
        )

    everything = _reader_claims(
        owner,
        {
            (f["tec"], _P): (f["tec_p"],),
            (f["tec"], _C): (f["tec_c"],),
            (f["mkt"], _C): (f["mkt_c"],),
        },
    )
    body = _detail(client_factory(everything), conversation_id)

    _assert_hidden_marker(body["turns"][0], turn_index=0)
    assert body["access_state"] == "blocked"


async def test_a_turn_citing_a_deleted_collection_is_hidden(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: una colección borrada oculta los turnos que la citan.

    The provenance keeps the id of a collection that no longer exists, and no
    profile can contain it: the reader of every REMAINING folder still sees the
    turn hidden, while a sibling turn citing a live folder stays whole.
    """
    owner = f"auth0|deleted-collection-{uuid.uuid4()}"
    f = _folders()
    doomed = str(uuid.uuid4())
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, 'Doomed')"),
            {"id": doomed, "org": _ORG_ID},
        )
        conversation_id = await _seed_general_conversation(app_conn, owner_user_id=owner)
        await _seed_turn(
            app_conn,
            owner_user_id=owner,
            conversation_id=conversation_id,
            turn_index=0,
            question="cites the doomed collection",
            provenance=(doomed,),
        )
        await _seed_turn(
            app_conn,
            owner_user_id=owner,
            conversation_id=conversation_id,
            turn_index=1,
            question="cites a live folder",
            provenance=(f["tec_p"],),
        )
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        deleted = await app_conn.execute(
            sa.text("DELETE FROM collections WHERE id = CAST(:id AS uuid)"), {"id": doomed}
        )
    assert deleted.rowcount == 1, "the cited collection MUST really be gone before the read"

    reader = _reader_claims(owner, {(f["tec"], _P): (f["tec_p"],)})
    body = _detail(client_factory(reader), conversation_id)

    _assert_hidden_marker(body["turns"][0], turn_index=0)
    assert (body["turns"][1]["hidden"], body["turns"][1]["question"]) == (
        False,
        "cites a live folder",
    )
    assert body["access_state"] == "partial"


async def test_hidden_turns_keep_their_place_in_the_detail_window(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: los turnos ocultos ocupan su lugar en la ventana.

    Turns 0, 1 and 2 with only 2 hidden: ``limit=2`` returns 1 (whole) and 2
    (marker), in that order. A read that FILTERED hidden turns out would return
    0 and 1 instead.
    """
    owner = f"auth0|window-{uuid.uuid4()}"
    f = _folders()
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(app_conn, owner_user_id=owner)
        for index, cited in enumerate((f["tec_p"], f["tec_p"], f["tec_c"])):
            await _seed_turn(
                app_conn,
                owner_user_id=owner,
                conversation_id=conversation_id,
                turn_index=index,
                question=f"q{index}",
                provenance=(cited,),
            )

    reader = _reader_claims(owner, {(f["tec"], _P): (f["tec_p"],)})
    body = _detail(client_factory(reader), conversation_id, "?limit=2")

    assert [t["turn_index"] for t in body["turns"]] == [1, 2], body["turns"]
    assert (body["turns"][0]["hidden"], body["turns"][0]["question"]) == (False, "q1")
    _assert_hidden_marker(body["turns"][1], turn_index=2)


async def test_access_state_is_computed_over_every_turn_not_the_page(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el estado bloqueado se calcula sobre toda la conversación.

    Only ``turn_index`` 0 is visible and ``limit=2`` serves 1 and 2, both
    hidden. The page alone says "blocked"; the conversation says "partial".
    """
    owner = f"auth0|state-whole-{uuid.uuid4()}"
    f = _folders()
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(app_conn, owner_user_id=owner)
        for index, cited in enumerate((f["tec_p"], f["tec_c"], f["tec_c"])):
            await _seed_turn(
                app_conn,
                owner_user_id=owner,
                conversation_id=conversation_id,
                turn_index=index,
                question=f"q{index}",
                provenance=(cited,),
            )

    reader = _reader_claims(owner, {(f["tec"], _P): (f["tec_p"],)})
    body = _detail(client_factory(reader), conversation_id, "?limit=2")

    assert [t["hidden"] for t in body["turns"]] == [True, True], body["turns"]
    assert body["access_state"] == "partial", (
        f"access_state MUST be computed over EVERY turn, not over the page; got {body!r}"
    )


async def test_a_conversation_with_no_visible_turn_is_blocked_but_stays_listed_and_deletable(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: sin ningún turno visible la conversación se bloquea con 200.

    The detail answers 200 with no turn content — never 403/404 — and the row
    is still the owner's: listed with its ORIGINAL title, renamable, deletable.
    """
    owner = f"auth0|blocked-{uuid.uuid4()}"
    f = _folders()
    async with app_conn.begin():
        conversation_id = await _seed_general_conversation(
            app_conn, owner_user_id=owner, title="Plan de marketing confidencial"
        )
        for index in range(2):
            await _seed_turn(
                app_conn,
                owner_user_id=owner,
                conversation_id=conversation_id,
                turn_index=index,
                question=f"q{index}",
                provenance=(f["tec_c"],),
            )

    client = client_factory(_reader_claims(owner, {(f["tec"], _P): (f["tec_p"],)}))
    body = _detail(client, conversation_id)
    assert body["access_state"] == "blocked", body
    for index, turn in enumerate(body["turns"]):
        _assert_hidden_marker(turn, turn_index=index)

    listed = client.get(_person_list_path(), headers=_BEARER)
    row = next(item for item in listed.json()["conversations"] if item["id"] == conversation_id)
    assert (row["title"], row["access_state"], row["message_count"]) == (
        "Plan de marketing confidencial",
        "blocked",
        2,
    ), row

    renamed = client.patch(
        _detail_path(conversation_id), json={"title": "Renombrada"}, headers=_BEARER
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["access_state"] == "blocked", renamed.json()
    assert client.delete(_detail_path(conversation_id), headers=_BEARER).status_code == 204


async def test_detail_scope_entries_report_availability_computed_on_each_read(
    app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el detalle marca cada entrada del alcance como disponible o no.

    ``[Tecnología:toda, Marketing:{C}]`` read by someone who lost
    ``(Marketing, C)``: Tecnología available, Marketing not, in persisted order
    and with their names. Restoring the grant flips it on the very next read.
    """
    owner = f"auth0|availability-{uuid.uuid4()}"
    f = _folders()
    async with app_conn.begin():
        await _seed_areas(
            app_conn,
            {f["tec"]: f"Tecnología {f['tec'][:8]}", f["mkt"]: f"Marketing {f['mkt'][:8]}"},
        )
        conversation_id = await _seed_selection_conversation(
            app_conn, owner_user_id=owner, entries=((f["tec"], None), (f["mkt"], (_C,)))
        )

    lost = _reader_claims(owner, {(f["tec"], _P): (f["tec_p"],)})
    scope = _detail(client_factory(lost), conversation_id)["scope"]
    assert scope == {
        "kind": "selection",
        "entries": [
            {
                "area_id": f["tec"],
                "area_name": f"Tecnología {f['tec'][:8]}",
                "sensitivities": None,
                "available": True,
            },
            {
                "area_id": f["mkt"],
                "area_name": f"Marketing {f['mkt'][:8]}",
                "sensitivities": [_C],
                "available": False,
            },
        ],
    }, scope

    regained = _reader_claims(owner, {(f["tec"], _P): (f["tec_p"],), (f["mkt"], _C): (f["mkt_c"],)})
    scope = _detail(client_factory(regained), conversation_id)["scope"]
    assert [e["available"] for e in scope["entries"]] == [True, True], scope


async def test_a_blocked_conversation_stays_in_the_list_with_its_title_and_count(
    app_conn: AsyncConnection, client_factory: Any, pg_container: PostgresEndpoint
) -> None:
    """spec §Scenario: una conversación bloqueada sigue en el listado.

    An own conversation AND one received by sharing (a row of the reader's own,
    with ``shared_by_user_id``) whose turns the reader can no longer read: both
    are listed with their ORIGINAL title — no text added by the server — their
    ``message_count`` unchanged and ``access_state == "blocked"``.
    """
    owner = f"auth0|blocked-list-{uuid.uuid4()}"
    sharer = str(uuid.uuid4())
    f = _folders()
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text(
                "INSERT INTO users (id, org_id, email, display_name, status, idp_subject) "
                "VALUES (:id, :org, :email, 'Sharer', 'active', :sub)"
            ),
            {"id": sharer, "org": _ORG_ID, "email": f"{sharer}@test.invalid", "sub": sharer},
        )
    await engine.dispose()

    async with app_conn.begin():
        own = await _seed_general_conversation(app_conn, owner_user_id=owner, title="Propia")
        received = await _seed_general_conversation(app_conn, owner_user_id=owner, title="Recibida")
        await app_conn.execute(
            sa.text(
                "UPDATE conversations SET shared_by_user_id = CAST(:u AS uuid) "
                "WHERE id = CAST(:id AS uuid)"
            ),
            {"u": sharer, "id": received},
        )
        for conversation_id, turns in ((own, 1), (received, 2)):
            for index in range(turns):
                await _seed_turn(
                    app_conn,
                    owner_user_id=owner,
                    conversation_id=conversation_id,
                    turn_index=index,
                    question=f"q{index}",
                    provenance=(f["mkt_c"],),
                )

    client = client_factory(_reader_claims(owner, {(f["tec"], _P): (f["tec_p"],)}))
    listing = client.get(_person_list_path(), headers=_BEARER).json()["conversations"]
    rows = {item["id"]: item for item in listing}

    assert set(rows) == {own, received}, rows
    assert (rows[own]["title"], rows[own]["message_count"], rows[own]["access_state"]) == (
        "Propia",
        1,
        "blocked",
    ), rows[own]
    assert (
        rows[received]["title"],
        rows[received]["message_count"],
        rows[received]["access_state"],
    ) == ("Recibida", 2, "blocked"), rows[received]
