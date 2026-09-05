"""Integration tests: ``POST .../conversations/{id}/share`` (design.md §7 S3b, D10).

Spec: conversation-endpoints
  §compartir-conversacion-copia-con-el-scope-declarado-de-la-fila-origen
Spec: conversation-persistence
  §compartir-copia-preserva-la-secuencia-de-turn-index-sin-reusar-el-writer-normal
  §shared-by-user-id-columna-de-procedencia-en-la-copia

Tasks 5.6 (RED, R11) and 5.7 (RED, R12) — the two named mutations this file
exists to kill are documented on the two tests that carry them:
``test_share_conversation_to_recipient_without_project_access_rejected_and_writes_nothing``
and ``test_shared_conversation_copy_preserves_turn_index_sequence``.

WHY REAL ``users``/``level_area_access`` ROWS, UNLIKE ``test_conversation_endpoints.py``
-----------------------------------------------------------------------------------
Every other conversation-endpoint test uses an arbitrary string
(``"auth0|endpoints-owner-a"``) as ``owner_user_id`` because that column has NO
foreign key to ``users`` (design.md §1.1, R13 — declared debt). This change adds
``shared_by_user_id``, which DOES carry a composite FK to ``users (id, org_id)``
(task 5.5), and the R11 check reads real ``level_area_access`` rows keyed by a real
``users.id``. Both sharer and recipient are therefore real seeded ``users`` rows
here, with ``claims.sub`` set to the sharer's ``users.id`` — exactly what
production ``get_current_claims`` would produce post-identity-resolution
(design §5's D9: ``Claims.sub`` is the KB's own user id, not the OIDC subject).

NON-CONTIGUOUS SEEDED ``turn_index`` VALUES, DELIBERATELY
-----------------------------------------------------------
The turn-index test seeds ``0, 3, 7`` instead of ``0, 1, 2``. A real
conversation never has gaps (the normal writer always computes
``COALESCE(MAX(turn_index) + 1, 0)``), but nothing in the schema enforces
contiguity — only ``UNIQUE (conversation_id, turn_index)`` does — and
``test_conversation_endpoints.py``'s own ``_seed_turn`` already relies on this
to control window scenarios ("Explicit indexes matter for the window
scenario"). Gaps are what make the two candidate implementations
OBSERVABLY different: preserving the source index verbatim reproduces
``0, 3, 7``; reusing the normal writer's ``COALESCE(MAX + 1, 0)`` against an
initially-empty copy produces ``0, 1, 2`` regardless of the source. A
contiguous-from-zero seed would make both implementations agree by
coincidence and the mutation would survive — see task 5.7's own note ("la
copia va por INSERT … SELECT preservando el índice, que ya es contiguo base
0", i.e. the common case is a false negative for this exact test).

THESE TESTS DO NOT RUN WITHOUT DOCKER
--------------------------------------
Every fixture skips when the Docker daemon is unreachable; with
``KB_REQUIRE_INTEGRATION=1`` a skip is fatal (``tests/support/integration_gate.py``).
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

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_ORG_ID = str(uuid.uuid4())
_BEARER = {"Authorization": "Bearer some.valid.token"}


# ---------------------------------------------------------------------------
# Container + tenancy
# ---------------------------------------------------------------------------


async def _seed_org(owner_url: str) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": _ORG_ID, "n": "Sharing Org"},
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
        asyncio.run(_seed_org(endpoint.owner_url()))
        yield endpoint


@pytest.fixture(scope="module")
def owner_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.owner_url()


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture
async def owner_conn(owner_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Postgres superuser connection — bypasses RLS, used to seed fixtures."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Direct ``mobeats_app`` connection for post-hoc assertions under an explicit GUC."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
def client_factory(app_engine_url: str) -> Iterator[Any]:
    """Build a ``TestClient`` for arbitrary claims, sharing one real engine.

    Same shape as ``test_conversation_endpoints.py``'s fixture of the same name.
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
# Seed helpers — real users/level_area_access (unlike test_conversation_endpoints.py,
# see module docstring for why)
# ---------------------------------------------------------------------------


#: ``collection_id -> (area_id, level_id)``, poblado por ``_insert_project``.
#:
#: PR2b: el acceso del DESTINATARIO (R11) dejo de ser una fila
#: ``role_grants(user, collection)`` y pasa a resolverse por el modelo nuevo —
#: el Nivel del usuario, sus filas en ``level_area_access``, y la clasificacion
#: ``(area_id, sensitivity)`` de la coleccion. O sea que conceder acceso ya no
#: es UNA fila: hay que atar tres cosas, y las tres tienen que nombrar la MISMA
#: area. Este registro existe para que ``_grant_collection_access`` sepa a que
#: area y a que Nivel pertenece la coleccion que ``_insert_project`` creo, sin
#: volver a consultarla.
_PROJECT_SUBJECTS: dict[str, tuple[str, str]] = {}

#: La sensibilidad con la que se clasifica toda coleccion de este archivo. Una
#: sola y fija: el eje de sensibilidad es PR3, y variarlo aca probaria algo que
#: todavia no existe.
_SENSITIVITY = "restringido"


async def _insert_project(owner_conn: AsyncConnection, *, name: str) -> str:
    """Crear una coleccion CLASIFICADA, con su area y el Nivel 1 de esa area.

    Una coleccion sin ``area_id`` o sin ``sensitivity`` es INALCANZABLE por
    construccion en el modelo nuevo —ningun grant puede nombrar una sensibilidad
    que la coleccion no tiene— asi que crearla sin clasificar dejaria a R11
    devolviendo 403 siempre, y el test se leeria como "compartir esta roto".
    """
    project_id = str(uuid.uuid4())
    area_id = str(uuid.uuid4())
    level_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": area_id, "org": _ORG_ID, "n": f"Area {name} {area_id[:8]}"},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number) VALUES (:id, :org, :a, 1)"
        ),
        {"id": level_id, "org": _ORG_ID, "a": area_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
            "VALUES (:id, :org, :n, :a, :s)"
        ),
        {"id": project_id, "org": _ORG_ID, "n": name, "a": area_id, "s": _SENSITIVITY},
    )
    await owner_conn.commit()
    _PROJECT_SUBJECTS[project_id] = (area_id, level_id)
    return project_id


async def _insert_user(owner_conn: AsyncConnection, *, email: str) -> str:
    user_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO users (id, org_id, email, display_name, status, idp_subject) "
            "VALUES (:id, :org, :email, :name, 'active', :sub)"
        ),
        {
            "id": user_id,
            "org": _ORG_ID,
            "email": email,
            "name": email.split("@")[0],
            "sub": f"sub-{user_id}",
        },
    )
    await owner_conn.commit()
    return user_id


async def _insert_collection_grant(
    owner_conn: AsyncConnection, *, user_id: str, project_id: str, role: str = "analyst"
) -> None:
    """Dar a ``user_id`` acceso REAL a ``project_id``, por el modelo nuevo.

    PR2b: escribia UNA fila ``role_grants(user, 'collection', project)``. Ese eje
    se dropea en 2b.4, y su reemplazo no es una fila sino tres hechos atados:

    1. el usuario pertenece a un NIVEL (``users.level_id``);
    2. ese Nivel tiene concedida una ``(area, sensibilidad)``
       (``level_area_access``);
    3. la coleccion esta clasificada en esa misma ``(area, sensibilidad)``
       (lo hace ``_insert_project``).

    Los tres tienen que nombrar la misma area, y por eso el area y el Nivel
    salen de ``_PROJECT_SUBJECTS`` en vez de generarse aca: generados aparte, el
    grant apuntaria a un area que la coleccion no tiene y R11 devolveria 403
    — un test rojo cuya causa no seria compartir sino el seed.

    ``role`` se conserva en la firma y se IGNORA. No es un descuido: los cinco
    call sites lo pasan por default y borrarlo obligaria a tocarlos todos en un
    diff que ya es grande. Lo que el rol decidia —la capacidad— ya no vive del
    lado del destinatario: R11 pregunta si PUEDE VER la coleccion, no que puede
    hacer con ella.
    """
    del role
    area_id, level_id = _PROJECT_SUBJECTS[project_id]
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET level_id = :lvl WHERE id = :uid"),
        {"lvl": level_id, "uid": user_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :org, 'level', :lvl, :area, :s) "
            "ON CONFLICT DO NOTHING"
        ),
        {
            "id": str(uuid.uuid4()),
            "org": _ORG_ID,
            "lvl": level_id,
            "area": area_id,
            "s": _SENSITIVITY,
        },
    )
    await owner_conn.commit()


async def _seed_conversation(
    owner_conn: AsyncConnection, *, owner_user_id: str, project_id: str, title: str
) -> str:
    conversation_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await owner_conn.execute(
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
    await owner_conn.commit()
    return conversation_id


async def _seed_turn(
    owner_conn: AsyncConnection,
    *,
    owner_user_id: str,
    conversation_id: str,
    turn_index: int,
    question: str,
    answer: str | None = "an answer",
) -> None:
    """Seed one turn at an EXPLICIT ``turn_index`` — see module docstring on why
    non-contiguous values are used for the sequence-preservation test."""
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await owner_conn.execute(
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
            "q": question,
            "a": answer,
        },
    )
    await owner_conn.commit()


def _claims(*, sub: str, project_ids: tuple[str, ...], role: str = "analyst") -> Claims:
    return make_claims(_ORG_ID, project_ids, roles=dict.fromkeys(project_ids, role), sub=sub)


def _share_path(conversation_id: str) -> str:
    """``POST /conversations/{id}/share`` — no collection in the path (A3).

    The ``project_id`` argument is gone with the segment. It was how the
    "shared through another collection's path" scenarios expressed themselves,
    and those requests are simply not constructible any more.
    """
    return f"/conversations/{conversation_id}/share"


async def _conversation_count_for_owner(app_conn: AsyncConnection, *, owner_user_id: str) -> int:
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
        )
        result = await app_conn.execute(sa.text("SELECT count(*) FROM conversations"))
        return int(result.scalar_one())


async def _message_count_for_owner(app_conn: AsyncConnection, *, owner_user_id: str) -> int:
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
        )
        result = await app_conn.execute(sa.text("SELECT count(*) FROM conversation_messages"))
        return int(result.scalar_one())


async def _read_shared_by(
    app_conn: AsyncConnection, *, owner_user_id: str, conversation_id: str
) -> str | None:
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
        )
        row = (
            await app_conn.execute(
                sa.text("SELECT shared_by_user_id::text FROM conversations WHERE id = :id"),
                {"id": conversation_id},
            )
        ).first()
    assert row is not None, f"expected a conversation row for id={conversation_id!r}"
    return row[0]


# ---------------------------------------------------------------------------
# 5.6 (RED, R11) — recipient access to the collection
# ---------------------------------------------------------------------------


async def test_share_creates_the_copy_when_area_and_level_match(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: compartir a un destinatario del mismo Área y Nivel crea la copia (A4).

    RENAMED from ``test_share_conversation_with_recipient_having_project_access_creates_copy``.
    Same property, same body: the old name names the predicate PR5 RETIRED and
    therefore LIES about what the test verifies, which is the exact shape of
    defect this repo has already paid for three times.

    PR5: THE SHARER NOW NEEDS A SUBJECT TOO, and that is the predicate change,
    not a fixture tweak. Sharing is no longer "does the recipient reach this
    collection" but "are the two people in the SAME Area and the SAME Nivel"
    (``conversation-sharing-area-level``), so a sharer with no Nivel at all can
    no longer share with anybody. ``_insert_collection_grant`` puts both on the
    collection's own Nivel 1, which is the same ``area_levels`` row for both —
    exactly the match the predicate asks for.
    """
    project_id = await _insert_project(owner_conn, name="Share happy path")
    sharer = await _insert_user(owner_conn, email="sharer-happy@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-happy@example.com")
    await _insert_collection_grant(owner_conn, user_id=sharer, project_id=project_id)
    await _insert_collection_grant(owner_conn, user_id=recipient, project_id=project_id)

    conversation_id = await _seed_conversation(
        owner_conn, owner_user_id=sharer, project_id=project_id, title="A conversation to share"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 201, resp.text
    copy_id = resp.json()["id"]
    assert copy_id != conversation_id

    shared_by = await _read_shared_by(app_conn, owner_user_id=recipient, conversation_id=copy_id)
    assert shared_by == sharer, f"expected shared_by_user_id={sharer!r}, got {shared_by!r}"

    # The original MUST NOT change.
    original_shared_by = await _read_shared_by(
        app_conn, owner_user_id=sharer, conversation_id=conversation_id
    )
    assert original_shared_by is None


async def test_share_to_a_rejected_recipient_writes_nothing(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: un destinatario que el predicado rechaza no deja ninguna fila escrita (A4).

    RENAMED from
    ``test_share_conversation_to_recipient_without_project_access_rejected_and_writes_nothing``.
    Same body; the old name describes the retired predicate, and its own
    docstring already said so — *"the name is now older than the predicate"*.
    What this scenario contributes is the TRANSACTIONAL half: WHAT causes a
    refusal is fixed by ``conversation-sharing-area-level``; here it is fixed
    that the refusal happens BEFORE any write.

    NAMED MUTATION (task 5.6): removing the recipient check before the INSERT
    MUST make this test fail — the FK ``(project_id, org_id)`` on
    ``conversations`` is satisfied by ANY project in the org, so without the
    check the copy is created without complaint and a 201 that leaks knowledge
    of a collection the recipient was never meant to reach.

    PR5 CHANGED WHAT "SIN ACCESO" MEANS HERE, AND THE NAME IS NOW OLDER THAN THE
    PREDICATE. The refusal is no longer "the recipient's effective collection set
    does not contain the source row's collection" — it is "the recipient has no
    Area and no Nivel at all", i.e. an unassigned user, which is the normal state
    of a freshly self-provisioned account (PR2a). That is still the fail-closed
    direction the scenario exists to pin, and it is still the case a missing
    recipient check would turn into a 201, so the test keeps its teeth; what it
    no longer describes is the collection. The sharer DOES get a subject now, so
    the 403 is attributable to the recipient and not to the caller.
    """
    project_id = await _insert_project(owner_conn, name="Share without access")
    sharer = await _insert_user(owner_conn, email="sharer-noaccess@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-noaccess@example.com")
    await _insert_collection_grant(owner_conn, user_id=sharer, project_id=project_id)
    # Deliberadamente NINGUN sujeto para `recipient`: sin Nivel, no tiene ni Area
    # ni Nivel que puedan coincidir con los del sharer. Es el negativo fail-closed.

    conversation_id = await _seed_conversation(
        owner_conn, owner_user_id=sharer, project_id=project_id, title="Not shareable"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )

    before_conversations = await _conversation_count_for_owner(app_conn, owner_user_id=recipient)
    before_messages = await _message_count_for_owner(app_conn, owner_user_id=recipient)

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 403, resp.text

    after_conversations = await _conversation_count_for_owner(app_conn, owner_user_id=recipient)
    after_messages = await _message_count_for_owner(app_conn, owner_user_id=recipient)
    assert after_conversations == before_conversations == 0, (
        "a rejected share MUST NOT insert any conversation row for the recipient — "
        f"before={before_conversations}, after={after_conversations}"
    )
    assert after_messages == before_messages == 0, (
        "a rejected share MUST NOT insert any conversation_messages row for the recipient — "
        f"before={before_messages}, after={after_messages}"
    )


async def test_share_foreign_conversation_returns_404(
    owner_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: compartir una conversación ajena responde 404, no 403."""
    project_id = await _insert_project(owner_conn, name="Foreign share")
    caller = await _insert_user(owner_conn, email="caller-foreign@example.com")
    stranger = await _insert_user(owner_conn, email="stranger-foreign@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-foreign@example.com")

    strangers_conversation = await _seed_conversation(
        owner_conn, owner_user_id=stranger, project_id=project_id, title="Not the caller's"
    )

    client = client_factory(_claims(sub=caller, project_ids=(project_id,)))
    resp = client.post(
        _share_path(strangers_conversation),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 404, resp.text


async def test_share_of_a_foreign_conversation_is_404_even_when_the_recipient_is_ineligible(
    owner_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: una conversación ajena responde 404 aunque el destinatario sea inválido (A4).

    THE ORDER OF THE TWO CHECKS STOPPED BEING HELD UP BY THE DATA, AND THIS IS
    THE ONLY TEST THAT CAN SEE IT.

    Under the OLD predicate the order was forced by a data dependency: the
    recipient check needed ``source.collection_id``, so it COULD NOT run before
    ``find_own_for_share``. ``_share_refusal`` takes two ``user_id`` and nothing
    else, so today only the ORDER OF THE LINES in ``share_conversation`` keeps
    it. Swap the two blocks and the endpoint compiles, typechecks, and becomes
    an EXISTENCE ORACLE: a 403 confirms to a stranger that somebody else's
    conversation exists.

    ``test_share_foreign_conversation_returns_404`` right above does NOT see
    that — its recipient is VALID, so it passes under both orders. This one
    makes BOTH checks fail at once and demands the 404, which only the correct
    order can produce. It is the named mutation for that inversion.

    The recipient here has no subject at all, which is the cheapest ineligible
    shape and is also the normal state of a freshly self-provisioned account.
    """
    project_id = await _insert_project(owner_conn, name="Foreign share, bad recipient")
    caller = await _insert_user(owner_conn, email="caller-oracle@example.com")
    stranger = await _insert_user(owner_conn, email="stranger-oracle@example.com")
    # NO subject for the recipient: `_share_refusal` refuses this one on its own,
    # so if it ran FIRST the answer would be 403 and the 404 below would fail.
    ineligible = await _insert_user(owner_conn, email="ineligible-oracle@example.com")
    await _insert_collection_grant(owner_conn, user_id=caller, project_id=project_id)

    strangers_conversation = await _seed_conversation(
        owner_conn, owner_user_id=stranger, project_id=project_id, title="Not the caller's"
    )

    client = client_factory(_claims(sub=caller, project_ids=(project_id,)))
    resp = client.post(
        _share_path(strangers_conversation),
        json={"recipient_user_id": ineligible},
        headers=_BEARER,
    )

    assert resp.status_code == 404, (
        "a conversation the caller cannot see MUST answer 404 REGARDLESS of the recipient: "
        "answering 403 would confirm that somebody else's conversation exists, which is the "
        f"existence oracle the ordering exists to prevent. Got {resp.status_code}: {resp.text}"
    )


# ---------------------------------------------------------------------------
# 5.7 (RED, R12) — turn_index sequence preserved verbatim
# ---------------------------------------------------------------------------


async def test_shared_conversation_copy_preserves_turn_index_sequence(
    owner_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: la copia preserva la secuencia exacta de turn_index.

    NAMED MUTATION (task 5.7): reusing the normal writer's
    ``COALESCE(MAX(turn_index) + 1, 0)`` for the copy instead of preserving
    the source index verbatim MUST make this test fail. Seeded at
    non-contiguous indices (0, 3, 7) — see module docstring for why a
    contiguous seed would let both implementations agree by coincidence.
    """
    project_id = await _insert_project(owner_conn, name="Turn index sequence")
    sharer = await _insert_user(owner_conn, email="sharer-seq@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-seq@example.com")
    await _insert_collection_grant(owner_conn, user_id=sharer, project_id=project_id)
    await _insert_collection_grant(owner_conn, user_id=recipient, project_id=project_id)

    conversation_id = await _seed_conversation(
        owner_conn, owner_user_id=sharer, project_id=project_id, title="Three turns, gaps"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="first",
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=3,
        question="second",
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=7,
        question="third",
    )

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    share_resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )
    assert share_resp.status_code == 201, share_resp.text
    copy_id = share_resp.json()["id"]

    recipient_client = client_factory(_claims(sub=recipient, project_ids=(project_id,)))
    detail_resp = recipient_client.get(f"/conversations/{copy_id}", headers=_BEARER)
    assert detail_resp.status_code == 200, detail_resp.text
    turns = detail_resp.json()["turns"]

    indexes = [t["turn_index"] for t in turns]
    assert indexes == [0, 3, 7], (
        f"expected the exact source sequence [0, 3, 7], got {indexes!r} — a "
        f"renumbering bug would produce [0, 1, 2] here"
    )
    questions_by_index = {t["turn_index"]: t["question"] for t in turns}
    assert questions_by_index == {0: "first", 3: "second", 7: "third"}, (
        "each turn_index MUST keep pointing at its ORIGINAL content, not just "
        f"exist as a member of the right set — got {questions_by_index!r}"
    )


async def test_shared_conversation_copy_preserves_null_answer_turn(
    owner_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: un turno con answer NULL se copia como tal."""
    project_id = await _insert_project(owner_conn, name="Null answer copy")
    sharer = await _insert_user(owner_conn, email="sharer-null@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-null@example.com")
    await _insert_collection_grant(owner_conn, user_id=sharer, project_id=project_id)
    await _insert_collection_grant(owner_conn, user_id=recipient, project_id=project_id)

    conversation_id = await _seed_conversation(
        owner_conn, owner_user_id=sharer, project_id=project_id, title="Has a failed turn"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="a question whose generation failed",
        answer=None,
    )

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    share_resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )
    assert share_resp.status_code == 201, share_resp.text
    copy_id = share_resp.json()["id"]

    recipient_client = client_factory(_claims(sub=recipient, project_ids=(project_id,)))
    detail_resp = recipient_client.get(f"/conversations/{copy_id}", headers=_BEARER)
    turns = detail_resp.json()["turns"]
    assert len(turns) == 1
    assert turns[0]["answer"] is None, "a NULL answer MUST be copied as NULL, not dropped or faked"


# ---------------------------------------------------------------------------
# conversation-persistence §shared-by-user-id-columna-de-procedencia-en-la-copia
# ---------------------------------------------------------------------------


async def test_shared_conversation_copy_records_shared_by_user_id(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: la copia registra quién la compartió."""
    project_id = await _insert_project(owner_conn, name="Records shared_by")
    sharer = await _insert_user(owner_conn, email="sharer-records@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-records@example.com")
    await _insert_collection_grant(owner_conn, user_id=sharer, project_id=project_id)
    await _insert_collection_grant(owner_conn, user_id=recipient, project_id=project_id)

    conversation_id = await _seed_conversation(
        owner_conn, owner_user_id=sharer, project_id=project_id, title="Provenance"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )
    assert resp.status_code == 201, resp.text
    copy_id = resp.json()["id"]

    shared_by = await _read_shared_by(app_conn, owner_user_id=recipient, conversation_id=copy_id)
    assert shared_by == sharer


async def test_own_never_shared_conversation_has_null_shared_by_user_id(
    owner_conn: AsyncConnection, app_conn: AsyncConnection
) -> None:
    """spec §Scenario: una conversación propia nunca compartida tiene shared_by_user_id nulo."""
    project_id = await _insert_project(owner_conn, name="Never shared")
    owner = await _insert_user(owner_conn, email="owner-never-shared@example.com")
    conversation_id = await _seed_conversation(
        owner_conn, owner_user_id=owner, project_id=project_id, title="Mine, always mine"
    )

    shared_by = await _read_shared_by(
        app_conn, owner_user_id=owner, conversation_id=conversation_id
    )
    assert shared_by is None


# ---------------------------------------------------------------------------
# conversation-endpoints §... — el destinatario continúa su copia sin afectar el original
# ---------------------------------------------------------------------------


async def test_recipient_can_continue_shared_copy_without_affecting_original(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el destinatario puede continuar su copia sin afectar el original.

    Exercises the repository directly for the recipient's next turn rather
    than going through ``POST /query`` (which would require a real LLM call)
    — the property under test (the copy is a fully independent, writable
    conversation row) is exactly what the RLS/FK design of tasks 5.5-5.8
    already guarantees; ``/query``'s own persistence step is unchanged by
    this batch.
    """
    from datetime import UTC
    from datetime import datetime as dt

    from mobeats_kb.domain.entities.conversation import ConversationMessage
    from mobeats_kb.domain.value_objects.ids import ConversationId, ConversationMessageId, OrgId
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    project_id = await _insert_project(owner_conn, name="Continue the copy")
    sharer = await _insert_user(owner_conn, email="sharer-continue@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-continue@example.com")
    await _insert_collection_grant(owner_conn, user_id=sharer, project_id=project_id)
    await _insert_collection_grant(owner_conn, user_id=recipient, project_id=project_id)

    conversation_id = await _seed_conversation(
        owner_conn, owner_user_id=sharer, project_id=project_id, title="Continue me"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )
    assert resp.status_code == 201, resp.text
    copy_id = resp.json()["id"]

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": recipient}
        )
        repo = PostgresConversationRepository(app_conn)
        inserted = await repo.insert_message(
            ConversationMessage(
                id=ConversationMessageId(value=str(uuid.uuid4())),
                org_id=OrgId(value=_ORG_ID),
                owner_user_id=recipient,
                conversation_id=ConversationId(value=copy_id),
                question="a follow-up only the recipient asked",
                created_at=dt.now(UTC),
                answer="an answer",
                confidence=0.9,
                retrieval_agreement=0.9,
            )
        )
    assert inserted.turn_index == 1, "the copy already had turn 0; the follow-up MUST be turn 1"

    original_message_count = await _message_count_for_owner(app_conn, owner_user_id=sharer)
    assert original_message_count == 1, (
        "the recipient's follow-up MUST NOT add a turn to the original conversation — "
        f"expected 1 (the original's own seeded turn), got {original_message_count}"
    )


async def _grant_on_a_private_level(
    owner_conn: AsyncConnection, *, user_id: str, project_id: str, level_number: int = 2
) -> None:
    """Grant ``project_id`` on a Nivel created for THIS user alone.

    ``_insert_collection_grant`` puts everybody it touches on the collection's
    OWN Nivel 1, and a Nivel is shared: widening one person with
    ``_grant_extra_collection`` then silently widens every other person on the
    same Nivel. Measured the hard way — the first version of
    ``test_share_from_a_lower_collection_path_does_not_downgrade_the_copy``
    returned 201 because the recipient, who was supposed to hold only ``LOW``,
    had inherited ``HIGH`` through the Nivel the sharer had been widened on. The
    test would have reported a leak that the fixture, not the code, had created.

    So when a test needs two people with DIFFERENT access, at least one of them
    has to sit on their own Nivel. That is what this does.
    """
    area_id, _ = _PROJECT_SUBJECTS[project_id]
    private_level_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number) VALUES (:id, :org, :a, :n)"
        ),
        {"id": private_level_id, "org": _ORG_ID, "a": area_id, "n": level_number},
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET level_id = :lvl WHERE id = :uid"),
        {"lvl": private_level_id, "uid": user_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :org, 'level', :lvl, :area, :s) "
            "ON CONFLICT DO NOTHING"
        ),
        {
            "id": str(uuid.uuid4()),
            "org": _ORG_ID,
            "lvl": private_level_id,
            "area": area_id,
            "s": _SENSITIVITY,
        },
    )
    await owner_conn.commit()


async def _grant_extra_collection(
    owner_conn: AsyncConnection, *, user_id: str, project_id: str
) -> None:
    """Add a SECOND collection to a user who already has one, without moving their Nivel.

    ``_insert_collection_grant`` sets ``users.level_id``, so calling it twice
    does not grant two collections — it MOVES the person to the second
    collection's Nivel and silently drops the first. That would make a test
    named "A has access to HIGH and to LOW" assert something else entirely.

    A Nivel can hold access to several areas, so the honest way to widen a
    subject is to add a ``level_area_access`` row for the EXTRA area onto the
    Nivel the person already belongs to. That is what this does.
    """
    area_id, _ = _PROJECT_SUBJECTS[project_id]
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    level_id = (
        await owner_conn.execute(
            sa.text("SELECT level_id::text FROM users WHERE id = :uid"), {"uid": user_id}
        )
    ).scalar_one()
    assert level_id is not None, (
        f"user {user_id} has no Nivel yet; call _insert_collection_grant first"
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :org, 'level', :lvl, :area, :s) "
            "ON CONFLICT DO NOTHING"
        ),
        {
            "id": str(uuid.uuid4()),
            "org": _ORG_ID,
            "lvl": level_id,
            "area": area_id,
            "s": _SENSITIVITY,
        },
    )
    await owner_conn.commit()


async def _read_collection_id(
    app_conn: AsyncConnection, *, owner_user_id: str, conversation_id: str
) -> str | None:
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
        )
        row = (
            await app_conn.execute(
                sa.text("SELECT collection_id::text FROM conversations WHERE id = :id"),
                {"id": conversation_id},
            )
        ).first()
    assert row is not None, f"expected a conversation row for id={conversation_id!r}"
    return row[0]


# ---------------------------------------------------------------------------
# PR3c/PR5 — the DECLARED SCOPE the copy carries comes from the SOURCE ROW
# (spec §compartir-conversacion-copia-con-el-scope-declarado-de-la-fila-origen
#  for the collection half; `conversation-sharing-area-level` for the predicate)
# ---------------------------------------------------------------------------


async def test_share_copy_takes_the_collection_id_of_the_source_row(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el collection_id de la copia sale de la fila origen (A4).

    RE-POINTED from ``test_share_copy_takes_collection_id_from_the_source_row_not_the_path``,
    whose body shared a row living in ``col-1`` THROUGH the path of ``col-2``.
    With the route unnested that request is NOT EXPRESSIBLE: there is no
    collection in the path to contrast the row's against.

    SO THE WRONG VALUE TO EXCLUDE CHANGES, AND THE NEW ONE IS THE REACHABLE ONE.
    It is ``NULL`` — precisely what ``POST /query`` binds for every conversation
    it creates (design.md Addendum 2), and therefore what a writer that stopped
    naming the column would produce. The source row is a LEGACY one, the only
    kind that carries a collection at all any more, which is why it is seeded
    directly rather than through the API.

    THE POSITIVE CONTROL SURVIVES INTACT, and it is not optional: without it an
    implementation that answers 403 to every share would pass every negative
    case in this file perfectly. Here the share is legal, so the correct answer
    is 201 — and the assertion that carries the weight is where the copy landed.

    Both people sit on col-1's OWN Nivel 1 — the same ``area_levels`` row, which
    is what "same Area and same Nivel" means. Under Area+Nivel any other
    arrangement is a 403 before the copy is attempted, and is in fact
    UNREPRESENTABLE as a legal share: two subjects that match exactly resolve to
    the same row, so their grant sets are identical BY CONSTRUCTION.
    """
    col_1 = await _insert_project(owner_conn, name="Source collection")
    sharer = await _insert_user(owner_conn, email="sharer-source-row@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-source-row@example.com")

    await _insert_collection_grant(owner_conn, user_id=sharer, project_id=col_1)
    await _insert_collection_grant(owner_conn, user_id=recipient, project_id=col_1)

    conversation_id = await _seed_conversation(
        owner_conn, owner_user_id=sharer, project_id=col_1, title="Lives in col-1"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )

    client = client_factory(_claims(sub=sharer, project_ids=(col_1,)))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 201, resp.text
    copy_id = resp.json()["id"]

    copy_collection = await _read_collection_id(
        app_conn, owner_user_id=recipient, conversation_id=copy_id
    )
    assert copy_collection == col_1, (
        "the copy MUST carry the SOURCE ROW's collection, read from the row and not left to "
        f"the column default — expected {col_1}, got {copy_collection}"
    )
    assert copy_collection is not None, (
        "and specifically MUST NOT be NULL: NULL is what POST /query binds for every "
        "conversation it creates, so a writer that stopped naming the column would produce "
        "exactly that and no other assertion in this file would see it"
    )


async def _seed_general_conversation(
    owner_conn: AsyncConnection, *, owner_user_id: str, title: str = "General, seeded"
) -> str:
    """Seed a GENERAL conversation: ``collection_id IS NULL``, ``scope_kind = 'general'``."""
    conversation_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO conversations "
            "(id, org_id, collection_id, owner_user_id, title, scope_kind, area_id) "
            "VALUES (:id, :org, NULL, :sub, :title, 'general', NULL)"
        ),
        {"id": conversation_id, "org": _ORG_ID, "sub": owner_user_id, "title": title},
    )
    await owner_conn.commit()
    return conversation_id


# ===========================================================================
# PR5 — `conversation-sharing-area-level`: the share predicate is Area+Nivel
# ===========================================================================
#
# WHAT REPLACED WHAT, BECAUSE THE DIFFERENCE IS NOT A REFINEMENT
# ----------------------------------------------------------------
# Until this batch the question was "is the SOURCE ROW's collection inside the
# RECIPIENT's effective set". It is now "are the sharer and the recipient the
# SAME Area and the SAME Nivel". The second is not a stricter spelling of the
# first: matching exactly on (Area, Nivel) means both people resolve to the SAME
# `area_levels` row — `UNIQUE (org_id, area_id, level_number)` leaves no second
# row to resolve to — and `level_area_access` is keyed by `subject_level_id`, so
# their grant sets are IDENTICAL BY CONSTRUCTION. The collection question can
# therefore no longer answer "no" for anybody the Area+Nivel question answers
# "yes" for, which is why the old check is REMOVED rather than kept alongside:
# a branch no legal input can reach is not a guard, it is a comment that
# compiles.
#
# The one case the old check refused and this one allows is a sharer sharing a
# row whose collection THEIR OWN Nivel no longer reaches. That is the accepted,
# documented snapshot risk of
# `conversation-sharing-area-level §compartir-es-snapshot-y-el-riesgo-esta-aceptado`,
# not a hole this batch opened quietly.


async def _insert_area_with_level(
    owner_conn: AsyncConnection, *, name: str, level_number: int
) -> tuple[str, str]:
    """Create one area and ONE of its Niveles. Returns ``(area_id, level_id)``."""
    area_id = str(uuid.uuid4())
    level_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": area_id, "org": _ORG_ID, "n": f"{name} {area_id[:8]}"},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number) VALUES (:id, :org, :a, :n)"
        ),
        {"id": level_id, "org": _ORG_ID, "a": area_id, "n": level_number},
    )
    await owner_conn.commit()
    return area_id, level_id


async def _add_level_to_area(
    owner_conn: AsyncConnection, *, area_id: str, level_number: int
) -> str:
    """Add another Nivel to an EXISTING area — the "same Area, other Nivel" fixture."""
    level_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number) VALUES (:id, :org, :a, :n)"
        ),
        {"id": level_id, "org": _ORG_ID, "a": area_id, "n": level_number},
    )
    await owner_conn.commit()
    return level_id


async def _assign_level(owner_conn: AsyncConnection, *, user_id: str, level_id: str) -> None:
    """Put ``user_id`` on ``level_id``. THE subject assignment, and nothing else.

    Deliberately separate from ``_insert_collection_grant``, which also writes a
    ``level_area_access`` row: the Area+Nivel predicate reads the SUBJECT, not
    the grants, so a fixture that could only express "subject + grants together"
    would make it impossible to tell which of the two a test actually depends on.
    """
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET level_id = :lvl WHERE id = :uid"),
        {"lvl": level_id, "uid": user_id},
    )
    await owner_conn.commit()


async def _make_admin(owner_conn: AsyncConnection, *, user_id: str) -> None:
    """Turn ``user_id`` into an Admin: ``is_admin`` true and NO Nivel.

    ``users_subject_shape`` forbids the pair, so this clears ``level_id`` in the
    same statement rather than leaving the two writes able to disagree.
    """
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET is_admin = true, level_id = NULL WHERE id = :uid"),
        {"uid": user_id},
    )
    await owner_conn.commit()


async def _insert_classified_collection(
    owner_conn: AsyncConnection, *, area_id: str, name: str, sensitivity: str
) -> str:
    """One collection classified at ``(area_id, sensitivity)`` — the retrieval unit."""
    collection_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
            "VALUES (:id, :org, :n, :a, :s)"
        ),
        {
            "id": collection_id,
            "org": _ORG_ID,
            "n": f"{name} {collection_id[:8]}",
            "a": area_id,
            "s": sensitivity,
        },
    )
    await owner_conn.commit()
    return collection_id


async def _grant_level_access(
    owner_conn: AsyncConnection, *, level_id: str, area_id: str, sensitivity: str
) -> None:
    """One row of the sparse matrix: this Nivel reaches ``(area, sensitivity)``."""
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :org, 'level', :lvl, :area, :s) ON CONFLICT DO NOTHING"
        ),
        {
            "id": str(uuid.uuid4()),
            "org": _ORG_ID,
            "lvl": level_id,
            "area": area_id,
            "s": sensitivity,
        },
    )
    await owner_conn.commit()


async def _seed_area_conversation(
    owner_conn: AsyncConnection, *, owner_user_id: str, area_id: str, title: str
) -> str:
    """Seed an AREA-scoped conversation, i.e. what ``POST /query`` writes TODAY.

    ``collection_id`` is NULL and the scope lives in ``(scope_kind, area_id)``
    (design.md Addendum 2). Every row created after PR3c has this shape, which
    is exactly why the collection predicate could not survive: there is no
    collection on the row to check anybody against.
    """
    conversation_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO conversations "
            "(id, org_id, collection_id, owner_user_id, title, scope_kind, area_id) "
            "VALUES (:id, :org, NULL, :sub, :title, 'area', :area)"
        ),
        {
            "id": conversation_id,
            "org": _ORG_ID,
            "sub": owner_user_id,
            "title": title,
            "area": area_id,
        },
    )
    await owner_conn.commit()
    return conversation_id


async def _read_scope(
    app_conn: AsyncConnection, *, owner_user_id: str, conversation_id: str
) -> tuple[str, str | None]:
    """Read a conversation's DECLARED scope pair ``(scope_kind, area_id)``."""
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
        )
        row = (
            await app_conn.execute(
                sa.text(
                    "SELECT scope_kind, area_id::text AS area_id FROM conversations WHERE id = :id"
                ),
                {"id": conversation_id},
            )
        ).first()
    assert row is not None, f"expected a conversation row for id={conversation_id!r}"
    return str(row.scope_kind), row.area_id


async def _assert_nothing_written_for(
    app_conn: AsyncConnection, *, recipient: str, context: str
) -> None:
    """A refused share MUST leave the recipient with zero conversations and zero turns."""
    conversations = await _conversation_count_for_owner(app_conn, owner_user_id=recipient)
    messages = await _message_count_for_owner(app_conn, owner_user_id=recipient)
    assert conversations == 0, (
        f"{context}: a refused share MUST NOT insert any conversation row for the "
        f"recipient — got {conversations}"
    )
    assert messages == 0, (
        f"{context}: a refused share MUST NOT insert any turn for the recipient — got {messages}"
    )


async def test_share_succeeds_for_same_area_and_level(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec conversation-sharing-area-level §Scenario: mismo área y mismo nivel es válido.

    THE POSITIVE CONTROL OF THIS WHOLE BLOCK, and without it every negative test
    below is satisfied by an endpoint that answers 403 unconditionally. It is
    also the test that proves the AREA-scoped row — the only shape ``POST
    /query`` has produced since PR3c, ``collection_id IS NULL`` — can be shared
    at all: before this batch that row hit
    ``if source.collection_id is None: raise 403`` and every conversation
    created after PR3c was unshareable, with a message blaming the recipient.
    """
    area_id, level_id = await _insert_area_with_level(owner_conn, name="Tecnologia", level_number=1)
    sharer = await _insert_user(owner_conn, email="sharer-same-subject@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-same-subject@example.com")
    await _assign_level(owner_conn, user_id=sharer, level_id=level_id)
    await _assign_level(owner_conn, user_id=recipient, level_id=level_id)

    project_id = await _insert_project(owner_conn, name="Route collection")
    conversation_id = await _seed_area_conversation(
        owner_conn, owner_user_id=sharer, area_id=area_id, title="An area conversation"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 201, (
        "two people on the SAME Area and the SAME Nivel MUST be able to share — "
        f"got {resp.status_code}: {resp.text}"
    )
    copy_id = resp.json()["id"]
    shared_by = await _read_shared_by(app_conn, owner_user_id=recipient, conversation_id=copy_id)
    assert shared_by == sharer, f"expected shared_by_user_id={sharer!r}, got {shared_by!r}"


async def test_share_rejected_for_same_area_different_level(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: mismo área y distinto nivel es rechazado (UC-R4).

    THE NAMED MUTATION OF THIS UNIT: relaxing the predicate to compare only the
    Area — dropping the ``level_number`` conjunct while keeping ``area_id`` —
    MUST turn this test red. The two conjuncts are written separately in
    ``_share_refusal`` precisely so each can be removed independently and have a
    distinct killer; a single ``level_id`` equality would have collapsed them
    into one expression with no way to mutate half of it.

    The refusal MUST also NAME the cause. The message this replaces said "the
    recipient does not have access to this collection", which accused the
    recipient of something that is not true and pointed at an object that is not
    involved.
    """
    area_id, level_1 = await _insert_area_with_level(owner_conn, name="Tecnologia", level_number=1)
    level_2 = await _add_level_to_area(owner_conn, area_id=area_id, level_number=2)
    sharer = await _insert_user(owner_conn, email="sharer-other-level@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-other-level@example.com")
    await _assign_level(owner_conn, user_id=sharer, level_id=level_1)
    await _assign_level(owner_conn, user_id=recipient, level_id=level_2)

    project_id = await _insert_project(owner_conn, name="Other level route")
    conversation_id = await _seed_area_conversation(
        owner_conn, owner_user_id=sharer, area_id=area_id, title="Level 1 only"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 403, (
        f"the same Area at a DIFFERENT Nivel MUST be refused — got {resp.status_code}: {resp.text}"
    )
    # THE CAUSE IS ASSERTED IN THE UNIT TEST, NOT HERE, AND THE REASON IS A SPEC
    # CONFLICT THIS BATCH DID NOT INVENT. `conversation-sharing-area-level` asks
    # for "un error explicito que identifica la causa (no coincide el Nivel)",
    # while `rbac-authorization §forbidden-error-bien-definido` — normative in
    # this same change — says a 403 response "MUST NOT exponer detalles internos
    # del usuario, del Area, del Nivel ni del permiso denegado en la response
    # HTTP", and `api/error_handlers.py` enforces exactly that for EVERY 403.
    # The stricter rule wins on the wire; `_share_refusal` still returns the
    # precise cause, which is logged and asserted in
    # `tests/unit/test_conversation_share_predicate.py`.
    await _assert_nothing_written_for(app_conn, recipient=recipient, context="same area, level 2")


async def test_share_rejected_for_same_level_different_area(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: mismo nivel y distinta área es rechazado.

    The MIRROR mutation of the test above: dropping the ``area_id`` conjunct and
    keeping ``level_number`` MUST turn THIS one red. Both people are Nivel 1, so
    a predicate that compares only the number would let Marketing read
    Tecnologia's conversation.
    """
    tec_area, tec_level_1 = await _insert_area_with_level(
        owner_conn, name="Tecnologia", level_number=1
    )
    _, mkt_level_1 = await _insert_area_with_level(owner_conn, name="Marketing", level_number=1)
    sharer = await _insert_user(owner_conn, email="sharer-other-area@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-other-area@example.com")
    await _assign_level(owner_conn, user_id=sharer, level_id=tec_level_1)
    await _assign_level(owner_conn, user_id=recipient, level_id=mkt_level_1)

    project_id = await _insert_project(owner_conn, name="Other area route")
    conversation_id = await _seed_area_conversation(
        owner_conn, owner_user_id=sharer, area_id=tec_area, title="Tecnologia only"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 403, (
        "the same Nivel NUMBER in a DIFFERENT Area MUST be refused — "
        f"got {resp.status_code}: {resp.text}"
    )
    # The Area cause is asserted on `_share_refusal` itself — see the sibling
    # test above for why it cannot be asserted on the response body.
    await _assert_nothing_written_for(app_conn, recipient=recipient, context="other area, level 1")


async def test_share_with_admin_is_rejected(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: compartir con un Admin es rechazado.

    §3: an Admin has NEITHER Area NOR Nivel, so there is nothing for the
    predicate to match and the answer is a refusal — never an exemption. This is
    the branch an "if the recipient is an admin, allow" convenience would open,
    and it would be invisible in every other test here because no other test has
    an admin recipient at all.
    """
    area_id, level_id = await _insert_area_with_level(owner_conn, name="Tecnologia", level_number=1)
    sharer = await _insert_user(owner_conn, email="sharer-to-admin@example.com")
    admin = await _insert_user(owner_conn, email="admin-recipient@example.com")
    await _assign_level(owner_conn, user_id=sharer, level_id=level_id)
    await _make_admin(owner_conn, user_id=admin)

    project_id = await _insert_project(owner_conn, name="Admin recipient route")
    conversation_id = await _seed_area_conversation(
        owner_conn, owner_user_id=sharer, area_id=area_id, title="Not for an admin"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": admin},
        headers=_BEARER,
    )

    assert resp.status_code == 403, (
        "an Admin has no Area and no Nivel, so they MUST NOT be a valid recipient — "
        f"got {resp.status_code}: {resp.text}"
    )
    await _assert_nothing_written_for(app_conn, recipient=admin, context="admin recipient")


async def test_share_forbidden_when_permission_is_off(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el endpoint de compartir responde 403 sin el permiso.

    THE RECIPIENT IS DELIBERATELY PERFECT HERE — same Area, same Nivel — so the
    403 can only come from the missing ``compartir_conversaciones`` permission.
    A test that also broke the recipient would pass with the permission gate
    removed entirely, which is the mutation it exists to kill.
    """
    area_id, level_id = await _insert_area_with_level(owner_conn, name="Tecnologia", level_number=1)
    sharer = await _insert_user(owner_conn, email="sharer-no-permission@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-no-permission@example.com")
    await _assign_level(owner_conn, user_id=sharer, level_id=level_id)
    await _assign_level(owner_conn, user_id=recipient, level_id=level_id)

    project_id = await _insert_project(owner_conn, name="No permission route")
    conversation_id = await _seed_area_conversation(
        owner_conn, owner_user_id=sharer, area_id=area_id, title="Cannot be shared"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )

    # `viewer` translates to a Miembro with the content set and ZERO platform
    # permissions (`tests/conftest.py::_legacy_access_profile`), which is exactly
    # "`compartir_conversaciones` destildado" in the vocabulary this harness speaks.
    client = client_factory(_claims(sub=sharer, project_ids=(project_id,), role="viewer"))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 403, (
        "without `compartir_conversaciones` the endpoint MUST refuse even a perfect "
        f"recipient — got {resp.status_code}: {resp.text}"
    )
    await _assert_nothing_written_for(app_conn, recipient=recipient, context="permission off")


async def test_shared_copy_preserves_the_source_scope_kind_and_area(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """The copy MUST carry the SOURCE ROW's declared scope, never the column DEFAULT.

    FOUND BY THE 4R AS A WARNING, AND VERIFIED HERE.
    ``_INSERT_SHARED_CONVERSATION_SQL`` named neither ``scope_kind`` nor
    ``area_id``, so every copy was born ``'general'`` — the column DEFAULT —
    regardless of what the source declared. ``general`` is the WIDER of the two
    shapes ("every area this Nivel reaches" against "this one area"), so the
    copy silently claimed a broader scope than the conversation it copies, and
    it lost the area entirely. The projection was missing too:
    ``_FIND_OWN_FOR_SHARE_SQL`` did not read the pair, so the value was not even
    available to copy.

    Nothing authorizes off this pair TODAY — ``POST /query`` scopes retrieval
    from the REQUEST's own ``AuthorizedScope``, not from the row — so this is a
    row that misdescribes itself rather than an access leak. That is precisely
    why it needs a test: a lying row has no symptom until something reads it.
    """
    area_id, level_id = await _insert_area_with_level(owner_conn, name="Tecnologia", level_number=1)
    sharer = await _insert_user(owner_conn, email="sharer-scope@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-scope@example.com")
    await _assign_level(owner_conn, user_id=sharer, level_id=level_id)
    await _assign_level(owner_conn, user_id=recipient, level_id=level_id)

    project_id = await _insert_project(owner_conn, name="Scope fidelity route")
    conversation_id = await _seed_area_conversation(
        owner_conn, owner_user_id=sharer, area_id=area_id, title="Scoped to one area"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )
    assert resp.status_code == 201, resp.text
    copy_id = resp.json()["id"]

    copy_scope = await _read_scope(app_conn, owner_user_id=recipient, conversation_id=copy_id)
    assert copy_scope == ("area", area_id), (
        "the copy MUST reproduce the source row's declared scope verbatim — expected "
        f"('area', {area_id!r}), got {copy_scope!r}. ('general', None) is the column "
        "DEFAULT, i.e. the copy never named the columns at all."
    )


async def test_share_a_general_conversation_succeeds_for_the_same_area_and_level(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """A GENERAL conversation is shareable, and its General scope survives the copy.

    REPLACES ``test_share_a_general_conversation_is_refused_with_403_not_404``,
    which pinned the TRANSITIONAL refusal: with no collection on the row there
    was nothing to check the recipient against, so PR3c failed closed and said
    so. PR5 is the capability that refusal was waiting for, so the expected
    answer flips from 403 to 201 and the old test is retired rather than
    relaxed.

    IT KEEPS THAT TEST'S MUTATION-KILLING JOB. The mutant it was written for
    (M7: appending ``AND collection_id IS NOT NULL`` to
    ``_FIND_OWN_FOR_SHARE_SQL``) makes a General row resolve to ``None``, which
    is a 404 — so this test is red for the same mutant, from the other side.
    """
    _, level_id = await _insert_area_with_level(owner_conn, name="Tecnologia", level_number=1)
    sharer = await _insert_user(owner_conn, email="sharer-general-ok@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-general-ok@example.com")
    await _assign_level(owner_conn, user_id=sharer, level_id=level_id)
    await _assign_level(owner_conn, user_id=recipient, level_id=level_id)

    project_id = await _insert_project(owner_conn, name="General share route")
    conversation_id = await _seed_general_conversation(owner_conn, owner_user_id=sharer)
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="a general question",
    )

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 201, (
        "a General conversation is shareable once the predicate is Area+Nivel — "
        f"got {resp.status_code}: {resp.text}"
    )
    copy_id = resp.json()["id"]
    copy_scope = await _read_scope(app_conn, owner_user_id=recipient, conversation_id=copy_id)
    assert copy_scope == ("general", None), (
        f"the copy of a General conversation MUST stay General — got {copy_scope!r}"
    )


# ---------------------------------------------------------------------------
# `conversation-sharing-area-level` §compartir-es-snapshot-y-el-riesgo-esta-aceptado
# ---------------------------------------------------------------------------


async def _resolved_collection_ids(
    owner_engine_url: str, app_engine_url: str, *, user_id: str
) -> tuple[str, ...]:
    """What the PRODUCTION resolver says this person may retrieve, right now.

    ``PostgresIdentityAdapter.resolve_by_user_id`` is the SAME call
    ``get_current_claims`` makes on every request, and the tuple it returns is
    literally what ``POST /query`` passes to the retrieval filter
    (``collection_id = ANY(:cids)``). Asserting on it is therefore an assertion
    about what a NEW query would see — not a re-derivation of the rule in the
    test, which is the failure mode a hand-written "read the grants and join
    them myself" helper would have.

    This bypasses the HTTP client on purpose: ``client_factory`` overrides
    ``get_auth_port`` with a mock, so the profile that reaches a handler in this
    file comes from ``tests/conftest.py``'s legacy token translation, not from
    the database. That double is fine for the permission gate and useless for
    this question.

    ``iat`` is set in the FUTURE because ``tokens_valid_from`` is
    ``NOT NULL DEFAULT now()`` and the resolver is fail-closed about a token
    older than that floor.
    """
    import time

    from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
        PostgresIdentityAdapter,
    )

    identity_engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    app_engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        adapter = PostgresIdentityAdapter(
            async_sessionmaker(identity_engine, expire_on_commit=False),
            async_sessionmaker(app_engine, expire_on_commit=False),
        )
        identity = await adapter.resolve_by_user_id(user_id=user_id, iat=int(time.time()) + 3600)
    finally:
        await identity_engine.dispose()
        await app_engine.dispose()
    return tuple(identity.access.collection_ids)


async def _seed_downgrade_scenario(
    owner_conn: AsyncConnection,
) -> tuple[str, str, str, str, str, str]:
    """One area, two Niveles, two sensitivities — the §5.6 downgrade setup.

    Returns ``(area_id, level_1, level_2, restricted_collection,
    confidential_collection, project_id)``. Nivel 1 reaches BOTH sensitivities;
    Nivel 2 reaches only ``restringido``. Moving somebody from 1 to 2 is
    therefore a real, minimal loss of access — one sensitivity, same area — and
    not "we deleted all their grants", which any implementation would pass.
    """
    area_id, level_1 = await _insert_area_with_level(owner_conn, name="Tecnologia", level_number=1)
    level_2 = await _add_level_to_area(owner_conn, area_id=area_id, level_number=2)
    restricted = await _insert_classified_collection(
        owner_conn, area_id=area_id, name="Tecnologia R", sensitivity="restringido"
    )
    confidential = await _insert_classified_collection(
        owner_conn, area_id=area_id, name="Tecnologia C", sensitivity="confidencial"
    )
    await _grant_level_access(
        owner_conn, level_id=level_1, area_id=area_id, sensitivity="restringido"
    )
    await _grant_level_access(
        owner_conn, level_id=level_1, area_id=area_id, sensitivity="confidencial"
    )
    await _grant_level_access(
        owner_conn, level_id=level_2, area_id=area_id, sensitivity="restringido"
    )
    project_id = await _insert_project(owner_conn, name="Downgrade route")
    return area_id, level_1, level_2, restricted, confidential, project_id


async def test_shared_conversation_survives_recipient_level_change(
    owner_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el receptor conserva la conversación tras cambiar de nivel.

    The permission is a SNAPSHOT taken once, at the moment of sharing (§5.6,
    product decision). There is NO retroactive revocation in this cycle, so the
    copy stays readable with its original content after an Admin moves the
    recipient to a Nivel that no longer reaches the material behind it.

    What makes this test non-trivial is that the copy is an ORDINARY row of the
    recipient's own history — owner RLS is the only boundary on it — so the
    property under test is really "nothing in the read path consults the
    recipient's CURRENT grants". An implementation that added such a check would
    turn this red, which is exactly the retroactive revocation the requirement
    forbids.
    """
    area_id, level_1, level_2, _, _, project_id = await _seed_downgrade_scenario(owner_conn)
    sharer = await _insert_user(owner_conn, email="sharer-snapshot@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-snapshot@example.com")
    await _assign_level(owner_conn, user_id=sharer, level_id=level_1)
    await _assign_level(owner_conn, user_id=recipient, level_id=level_1)

    conversation_id = await _seed_area_conversation(
        owner_conn, owner_user_id=sharer, area_id=area_id, title="Shared before the move"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="a confidential question",
        answer="a confidential answer",
    )

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    share_resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )
    assert share_resp.status_code == 201, share_resp.text
    copy_id = share_resp.json()["id"]

    # An Admin moves the recipient DOWN a Nivel, after the share.
    await _assign_level(owner_conn, user_id=recipient, level_id=level_2)

    recipient_client = client_factory(_claims(sub=recipient, project_ids=(project_id,)))
    detail = recipient_client.get(f"/conversations/{copy_id}", headers=_BEARER)
    assert detail.status_code == 200, (
        "the shared copy MUST remain accessible after the recipient changes Nivel — "
        f"got {detail.status_code}: {detail.text}"
    )
    turns = detail.json()["turns"]
    assert [t["question"] for t in turns] == ["a confidential question"], (
        f"the copy MUST keep its ORIGINAL content, not a redacted one — got {turns!r}"
    )


async def test_snapshot_does_not_grant_new_retrieval_access(
    owner_conn: AsyncConnection,
    owner_engine_url: str,
    app_engine_url: str,
    client_factory: Any,
) -> None:
    """spec §Scenario: el snapshot no reabre el acceso al material.

    THE OTHER HALF OF THE ACCEPTED RISK, and the half that bounds it. The
    conversation survives the Nivel change (test above); what MUST NOT survive
    is the ACCESS. A new query by the recipient resolves their CURRENT grants,
    so the confidential collection is gone from the retrieval filter even though
    a conversation built from it is still sitting in their history.

    The assertion runs against ``PostgresIdentityAdapter.resolve_by_user_id`` —
    the production resolver whose ``collection_ids`` IS the set ``POST /query``
    hands the retrieval filter (see ``_resolved_collection_ids``). The BEFORE
    assertion is not decoration: without it, a resolver that returned an empty
    tuple for everybody would pass the AFTER assertion perfectly.
    """
    (
        area_id,
        level_1,
        level_2,
        restricted,
        confidential,
        project_id,
    ) = await _seed_downgrade_scenario(owner_conn)
    sharer = await _insert_user(owner_conn, email="sharer-no-reopen@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-no-reopen@example.com")
    await _assign_level(owner_conn, user_id=sharer, level_id=level_1)
    await _assign_level(owner_conn, user_id=recipient, level_id=level_1)

    before = await _resolved_collection_ids(owner_engine_url, app_engine_url, user_id=recipient)
    assert confidential in before, (
        "POSITIVE CONTROL: on Nivel 1 the recipient MUST reach the confidential "
        f"collection, otherwise the AFTER assertion proves nothing — got {before!r}"
    )

    conversation_id = await _seed_area_conversation(
        owner_conn, owner_user_id=sharer, area_id=area_id, title="Built from confidential material"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )
    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    share_resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )
    assert share_resp.status_code == 201, share_resp.text
    copy_id = share_resp.json()["id"]

    await _assign_level(owner_conn, user_id=recipient, level_id=level_2)

    after = await _resolved_collection_ids(owner_engine_url, app_engine_url, user_id=recipient)
    assert confidential not in after, (
        "a NEW query MUST NOT reach the confidential collection once the recipient's "
        f"Nivel no longer grants it — the resolved set still contains it: {after!r}"
    )
    assert restricted in after, (
        "the move MUST be a MINIMAL loss (one sensitivity), not a wipe — the restricted "
        f"collection MUST still be reachable; got {after!r}"
    )

    recipient_client = client_factory(_claims(sub=recipient, project_ids=(project_id,)))
    detail = recipient_client.get(f"/conversations/{copy_id}", headers=_BEARER)
    assert detail.status_code == 200, (
        "the preserved access MUST be exactly the already-shared conversation, and it "
        f"MUST still be readable — got {detail.status_code}: {detail.text}"
    )


# ---------------------------------------------------------------------------
# `conversation-sharing-area-level` §el-buscador-de-destinatarios-filtra-server-side
# (shared with api-endpoints §get-users-directory-solo-autenticado-sin-datos-sensibles)
# ---------------------------------------------------------------------------


async def test_share_recipient_search_filters_server_side(
    owner_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: la respuesta del buscador no contiene usuarios fuera de Área+Nivel.

    The filter has to run in the SERVER, and the requirement's own words say why:
    the list of users from other areas and levels MUST NOT travel to the browser
    — not even flagged as ineligible. A client-side filter satisfies the picker
    and leaks the org chart to anybody who opens the network tab.

    THE UNFILTERED CONTROL IS PART OF THE TEST. Without it, an endpoint that
    returned an empty list — or that had simply broken — would pass the
    filtered assertion, and the test would report a security property it never
    observed.

    The caller is EXCLUDED from their own recipient list: sharing with yourself
    creates a second copy of a conversation you already own.
    """
    tec_area, tec_level_1 = await _insert_area_with_level(
        owner_conn, name="Tecnologia", level_number=1
    )
    tec_level_2 = await _add_level_to_area(owner_conn, area_id=tec_area, level_number=2)
    _, mkt_level_1 = await _insert_area_with_level(owner_conn, name="Marketing", level_number=1)

    caller = await _insert_user(owner_conn, email="directory-caller@example.com")
    peer = await _insert_user(owner_conn, email="directory-peer@example.com")
    other_level = await _insert_user(owner_conn, email="directory-other-level@example.com")
    other_area = await _insert_user(owner_conn, email="directory-other-area@example.com")
    admin = await _insert_user(owner_conn, email="directory-admin@example.com")
    await _assign_level(owner_conn, user_id=caller, level_id=tec_level_1)
    await _assign_level(owner_conn, user_id=peer, level_id=tec_level_1)
    await _assign_level(owner_conn, user_id=other_level, level_id=tec_level_2)
    await _assign_level(owner_conn, user_id=other_area, level_id=mkt_level_1)
    await _make_admin(owner_conn, user_id=admin)

    client = client_factory(_claims(sub=caller, project_ids=()))

    unfiltered = client.get("/users/directory", headers=_BEARER)
    assert unfiltered.status_code == 200, unfiltered.text
    unfiltered_ids = {u["id"] for u in unfiltered.json()["users"]}
    assert {peer, other_level, other_area, admin} <= unfiltered_ids, (
        "CONTROL: the plain directory MUST still list everybody, otherwise the filtered "
        f"assertion below is vacuous — got {unfiltered_ids!r}"
    )

    filtered = client.get("/users/directory?purpose=share_recipients", headers=_BEARER)
    assert filtered.status_code == 200, filtered.text
    filtered_ids = {u["id"] for u in filtered.json()["users"]}

    assert peer in filtered_ids, (
        f"a peer on the SAME Area and Nivel MUST be offered as a recipient — {filtered_ids!r}"
    )
    for excluded, why in (
        (other_level, "another Nivel of the same Area"),
        (other_area, "the same Nivel NUMBER of another Area"),
        (admin, "an Admin, who has neither Area nor Nivel"),
        (caller, "the caller themself"),
    ):
        assert excluded not in filtered_ids, (
            f"the recipient search MUST NOT return {why} — {excluded} is in {filtered_ids!r}"
        )
