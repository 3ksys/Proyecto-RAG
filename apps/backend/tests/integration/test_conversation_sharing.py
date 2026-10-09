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
from mobeats_kb.ports.llm_port import LLMPort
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
    """A General conversation. ``project_id`` (a COLLECTION) is no longer written:
    ``conversations.collection_id`` was dropped by ``a6b7c8d9e0f1`` (D7)."""
    del project_id
    conversation_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await owner_conn.execute(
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
    provenance: tuple[str, ...] | None = None,
) -> None:
    """Seed one turn at an EXPLICIT ``turn_index`` — see module docstring on why
    non-contiguous values are used for the sequence-preservation test.

    ``provenance`` (``source_collection_ids``) defaults to the column's NULL —
    the uncertain shape every reader sees HIDDEN since consulta-multi-area-coleccion
    2.7 (D8). A test about the copy's CONTENT passes ``()`` (no citations,
    visible to anyone), so its read is not hidden for a reason it is not about.
    """
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
    )
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO conversation_messages "
            "(id, org_id, owner_user_id, conversation_id, turn_index, question, answer, "
            "source_collection_ids) "
            "VALUES (:id, :org, :sub, :cid, :idx, :q, :a, CAST(:prov AS uuid[]))"
        ),
        {
            "id": str(uuid.uuid4()),
            "org": _ORG_ID,
            "sub": owner_user_id,
            "cid": conversation_id,
            "idx": turn_index,
            "q": question,
            "a": answer,
            "prov": None if provenance is None else list(provenance),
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
        provenance=(),
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=3,
        question="second",
        provenance=(),
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=7,
        question="third",
        provenance=(),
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


class _AnsweringLLM(LLMPort):
    """Classifies and answers deterministically — no model provider in this file."""

    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        return "An answer for the recipient."

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        return {"intent": "query", "filters": {}}

    async def stream(self, system: str, messages: list[dict[str, str]], **kwargs: Any) -> Any:
        yield "An answer for the recipient."


class _UnitEmbedding:
    """Duck-typed ``EmbeddingPort``: a fixed unit vector (no chunk is seeded here)."""

    async def embed(self, text: str, model: str = "bge-m3") -> Any:
        from mobeats_kb.domain.value_objects.embedding import Embedding

        return Embedding(values=tuple([1.0] + [0.0] * 1023), model=model)

    async def embed_batch(self, texts: list[str], model: str = "bge-m3") -> list[Any]:
        return [await self.embed(text, model) for text in texts]


class _EmptySearch:
    """Duck-typed ``SearchPort``: no lexical hits."""

    async def index(self, index_name: str, doc_id: str, document: dict[str, Any]) -> None:
        pass

    async def delete(self, index_name: str, doc_id: str) -> None:
        pass

    async def delete_by_term(self, index_name: str, field: str, value: Any) -> int:
        return 0

    async def lexical_search(
        self,
        index_name: str,
        query: str,
        size: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return []


def _arm_query_pipeline() -> None:
    """Point ``POST /query``'s model, embedding and search ports at the fakes above.

    The overrides land on the same global ``app.dependency_overrides`` that
    ``client_factory`` clears in its teardown, so nothing leaks to other tests.
    """
    from mobeats_kb.api.dependencies import (
        get_embedding_adapter,
        get_fast_llm_adapter,
        get_llm_adapter,
        get_search_adapter,
    )
    from mobeats_kb.api.main import app

    model = _AnsweringLLM()
    app.dependency_overrides[get_llm_adapter] = lambda: model
    app.dependency_overrides[get_fast_llm_adapter] = lambda: model
    app.dependency_overrides[get_embedding_adapter] = _UnitEmbedding
    app.dependency_overrides[get_search_adapter] = _EmptySearch


async def test_recipient_can_continue_shared_copy_without_affecting_original(
    owner_conn: AsyncConnection,
    app_conn: AsyncConnection,
    owner_engine_url: str,
    app_engine_url: str,
    client_factory: Any,
) -> None:
    """spec §Scenario: el destinatario puede continuar su copia sin afectar el original.

    BODY MODIFIED (consulta-multi-area-coleccion 3.7): the follow-up now goes
    through ``POST /query`` itself, with a body that carries NO scope — only the
    question and the copy's ``conversation_id``. The persisted scope of the COPY
    (``[A:toda]``, copied verbatim from the source) is what gets re-authorized,
    against the recipient's CURRENT grants as the production resolver derives
    them. It used to call the repository directly, which proved the copy was a
    writable row but not that the product would let its recipient continue it.
    """
    area_id, level_id = await _insert_area_with_level(owner_conn, name="Continue", level_number=1)
    collection = await _insert_classified_collection(
        owner_conn, area_id=area_id, name="Continue R", sensitivity="restringido"
    )
    await _grant_level_access(
        owner_conn, level_id=level_id, area_id=area_id, sensitivity="restringido"
    )
    sharer = await _insert_user(owner_conn, email="sharer-continue@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-continue@example.com")
    await _assign_level(owner_conn, user_id=sharer, level_id=level_id)
    await _assign_level(owner_conn, user_id=recipient, level_id=level_id)

    conversation_id = await _seed_area_conversation(
        owner_conn, owner_user_id=sharer, area_id=area_id, title="Continue me"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
        provenance=(collection,),
    )
    copy_id = _share(
        client_factory(_claims(sub=sharer, project_ids=(collection,))), conversation_id, recipient
    )

    recipient_client = client_factory(
        await _claims_from_db(owner_engine_url, app_engine_url, user_id=recipient)
    )
    _arm_query_pipeline()
    resp = recipient_client.post(
        "/query",
        json={"question": "a follow-up only the recipient asked", "conversation_id": copy_id},
        headers=_BEARER,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["conversation_id"] == copy_id, (
        f"the follow-up MUST land in the recipient's copy, not in a new conversation: {resp.json()!r}"
    )

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": recipient}
        )
        copy_indexes = [
            int(r[0])
            for r in (
                await app_conn.execute(
                    sa.text(
                        "SELECT turn_index FROM conversation_messages "
                        "WHERE conversation_id = :c ORDER BY turn_index"
                    ),
                    {"c": copy_id},
                )
            ).fetchall()
        ]
    assert copy_indexes == [0, 1], (
        f"the copy already had turn 0; the follow-up MUST be turn 1 — got {copy_indexes!r}"
    )
    copy_scope = await _read_scope(app_conn, owner_user_id=recipient, conversation_id=copy_id)
    assert copy_scope == ("selection", [(area_id, None)]), (
        f"a follow-up MUST NOT rewrite the copy's persisted scope — got {copy_scope!r}"
    )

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


async def _read_provenance(
    app_conn: AsyncConnection, *, owner_user_id: str, conversation_id: str
) -> list[list[str] | None]:
    """Each turn's ``source_collection_ids``, in ``turn_index`` order, as the owner reads it."""
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
        )
        rows = (
            await app_conn.execute(
                sa.text(
                    "SELECT source_collection_ids::text[] FROM conversation_messages "
                    "WHERE conversation_id = :id ORDER BY turn_index"
                ),
                {"id": conversation_id},
            )
        ).fetchall()
    return [list(r[0]) if r[0] is not None else None for r in rows]


# ---------------------------------------------------------------------------
# PR3c/PR5 — the DECLARED SCOPE the copy carries comes from the SOURCE ROW
# (spec §compartir-conversacion-copia-con-el-scope-declarado-de-la-fila-origen
#  for the collection half; `conversation-sharing-area-level` for the predicate)
# ---------------------------------------------------------------------------


async def test_share_copy_preserves_the_provenance_of_each_turn(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: la copia preserva la procedencia de cada turno.

    REPLACES ``test_share_copy_takes_the_collection_id_of_the_source_row``
    (consulta-multi-area-coleccion delta of ``conversation-endpoints``): its
    column, ``conversations.collection_id``, was dropped by ``a6b7c8d9e0f1``.
    What the copy must now carry from the source is each TURN's provenance,
    turn by turn and verbatim — two DIFFERENT values, so a copy that wrote one
    value for every turn, or recomputed it, cannot pass. The rest of the
    original docstring is kept below because the fixture it explains is the
    same one.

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

    col_2 = await _insert_project(owner_conn, name="Second source collection")
    conversation_id = await _seed_conversation(
        owner_conn, owner_user_id=sharer, project_id=col_1, title="Lives in col-1"
    )
    for index in (0, 1):
        await _seed_turn(
            owner_conn,
            owner_user_id=sharer,
            conversation_id=conversation_id,
            turn_index=index,
            question=f"q{index}",
        )
    for index, provenance in ((0, [col_1]), (1, [col_2])):
        await owner_conn.execute(
            sa.text(
                "UPDATE conversation_messages SET source_collection_ids = CAST(:p AS uuid[]) "
                "WHERE conversation_id = :c AND turn_index = :i"
            ),
            {"p": provenance, "c": conversation_id, "i": index},
        )
    await owner_conn.commit()

    client = client_factory(_claims(sub=sharer, project_ids=(col_1,)))
    resp = client.post(
        _share_path(conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 201, resp.text
    copy_id = resp.json()["id"]

    copy_provenance = await _read_provenance(
        app_conn, owner_user_id=recipient, conversation_id=copy_id
    )
    assert copy_provenance == [[col_1], [col_2]], (
        "the copy MUST carry each source turn's provenance verbatim, turn by turn — expected "
        f"[[{col_1}], [{col_2}]], got {copy_provenance!r}. NULL would be the column default: "
        "a copy that stopped naming the column hides every copied turn from its recipient."
    )


async def _seed_general_conversation(
    owner_conn: AsyncConnection, *, owner_user_id: str, title: str = "General, seeded"
) -> str:
    """Seed a GENERAL conversation: ``scope_kind = 'general'`` and no scope entries."""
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
            "(id, org_id, owner_user_id, title, scope_kind) "
            "VALUES (:id, :org, :sub, :title, 'general')"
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
# row whose collection THEIR OWN Nivel no longer reaches. Since
# consulta-multi-area-coleccion that is no longer an accepted risk: the copy is
# created, and every read — the recipient's and the sharer's own — hides the
# turns its reader cannot read (`conversation-sharing-area-level
# §una-conversacion-compartida-se-revoca-retroactivamente-en-cada-lectura`).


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
    """Seed an ``[A:toda]`` selection: one whole-area entry (``a6b7c8d9e0f1``, D7).

    What an AREA-scoped conversation became with the migration. There is no
    collection on the row to check anybody against, which is exactly why the
    collection predicate could not survive.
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
            "(id, org_id, owner_user_id, title, scope_kind) "
            "VALUES (:id, :org, :sub, :title, 'selection')"
        ),
        {
            "id": conversation_id,
            "org": _ORG_ID,
            "sub": owner_user_id,
            "title": title,
        },
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO conversation_scope_entries "
            "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
            "VALUES (:id, :org, :sub, 0, :area, NULL)"
        ),
        {"id": conversation_id, "org": _ORG_ID, "sub": owner_user_id, "area": area_id},
    )
    await owner_conn.commit()
    return conversation_id


async def _read_scope(
    app_conn: AsyncConnection, *, owner_user_id: str, conversation_id: str
) -> tuple[str, list[tuple[str, list[str] | None]]]:
    """Read a conversation's DECLARED scope: ``scope_kind`` and its entries in position order.

    Each entry is ``(area_id, sensitivities)`` with ``None`` for the whole area
    (D7). Read by SQL as the owner, so RLS cannot hide a wrongly-written entry.
    """
    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG_ID}
        )
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_user_id', :s, true)"), {"s": owner_user_id}
        )
        row = (
            await app_conn.execute(
                sa.text("SELECT scope_kind::text FROM conversations WHERE id = :id"),
                {"id": conversation_id},
            )
        ).first()
        entries = (
            await app_conn.execute(
                sa.text(
                    "SELECT area_id::text, sensitivities FROM conversation_scope_entries "
                    "WHERE conversation_id = :id ORDER BY position"
                ),
                {"id": conversation_id},
            )
        ).fetchall()
    assert row is not None, f"expected a conversation row for id={conversation_id!r}"
    return str(row[0]), [(str(e[0]), list(e[1]) if e[1] is not None else None) for e in entries]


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


async def _seed_selection_conversation(
    owner_conn: AsyncConnection,
    *,
    owner_user_id: str,
    entries: tuple[tuple[str, tuple[str, ...] | None], ...],
    title: str,
) -> str:
    """A ``'selection'`` row plus its entries, in ``position`` order (D7).

    Each entry is ``(area_id, sensitivities)``; ``None`` is the whole area.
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
            "INSERT INTO conversations (id, org_id, owner_user_id, title, scope_kind) "
            "VALUES (:id, :org, :sub, :title, 'selection')"
        ),
        {"id": conversation_id, "org": _ORG_ID, "sub": owner_user_id, "title": title},
    )
    for position, (area_id, sensitivities) in enumerate(entries):
        await owner_conn.execute(
            sa.text(
                "INSERT INTO conversation_scope_entries "
                "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
                "VALUES (:id, :org, :sub, :pos, :area, CAST(:sens AS text[]))"
            ),
            {
                "id": conversation_id,
                "org": _ORG_ID,
                "sub": owner_user_id,
                "pos": position,
                "area": area_id,
                "sens": None if sensitivities is None else list(sensitivities),
            },
        )
    await owner_conn.commit()
    return conversation_id


async def _same_level_pair(owner_conn: AsyncConnection, *, tag: str) -> tuple[str, str]:
    """A sharer and a recipient on the SAME Area and Nivel — the only legal share."""
    _, level_id = await _insert_area_with_level(owner_conn, name=f"Pair {tag}", level_number=1)
    sharer = await _insert_user(owner_conn, email=f"sharer-{tag}@example.com")
    recipient = await _insert_user(owner_conn, email=f"recipient-{tag}@example.com")
    await _assign_level(owner_conn, user_id=sharer, level_id=level_id)
    await _assign_level(owner_conn, user_id=recipient, level_id=level_id)
    return sharer, recipient


async def test_shared_copy_preserves_the_source_scope_kind_and_area(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: la copia MUST NOT declarar un alcance más ancho que el de la fila origen.

    BODY MODIFIED (consulta-multi-area-coleccion 3.7): the source is now
    ``[A1:toda, A2:{C}]`` — TWO entries, one of explicit folders — because with
    a selection there are more ways to widen than the old ``'general'`` DEFAULT:
    dropping an entry, turning ``A2:{C}`` into ``A2:toda``, or reordering. Each
    of those fails the exact-list assertion below.

    FOUND BY THE 4R AS A WARNING, AND VERIFIED HERE (history kept).
    ``_INSERT_SHARED_CONVERSATION_SQL`` once named no scope at all, so every copy
    was born ``'general'`` — the column DEFAULT and the WIDER shape — with no
    symptom until something read it. A lying row has no symptom, which is why it
    needs a test.
    """
    a1, _ = await _insert_area_with_level(owner_conn, name="Fidelity A1", level_number=1)
    a2, _ = await _insert_area_with_level(owner_conn, name="Fidelity A2", level_number=1)
    sharer, recipient = await _same_level_pair(owner_conn, tag="scope")

    project_id = await _insert_project(owner_conn, name="Scope fidelity route")
    conversation_id = await _seed_selection_conversation(
        owner_conn,
        owner_user_id=sharer,
        entries=((a1, None), (a2, ("confidencial",))),
        title="Scoped to two areas",
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
    )

    copy_id = _share(
        client_factory(_claims(sub=sharer, project_ids=(project_id,))), conversation_id, recipient
    )

    copy_scope = await _read_scope(app_conn, owner_user_id=recipient, conversation_id=copy_id)
    assert copy_scope == ("selection", [(a1, None), (a2, ["confidencial"])]), (
        "the copy MUST reproduce the source row's declared scope verbatim and in order — "
        f"expected ('selection', [({a1!r}, None), ({a2!r}, ['confidencial'])]), got "
        f"{copy_scope!r}. ('general', []) is the column DEFAULT, i.e. the copy never named it."
    )


async def test_shared_copy_preserves_scope_entries_and_turn_provenance(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec conversation-persistence §Scenario: la copia lleva la misma procedencia y el mismo alcance.

    The two halves of the copy's fidelity in ONE share, because they are copied
    by two different statements under two different GUCs (entries after the
    parent, turns after that) and a copy that got one right and the other wrong
    is still a lying row. Two turns with two DIFFERENT provenances, so a copy
    that wrote one value for every turn — or recomputed it from the scope —
    cannot pass.
    """
    a1, _ = await _insert_area_with_level(owner_conn, name="Prov A1", level_number=1)
    a2, _ = await _insert_area_with_level(owner_conn, name="Prov A2", level_number=1)
    a1_p = await _insert_classified_collection(
        owner_conn, area_id=a1, name="A1 P", sensitivity="publico_interno"
    )
    a2_c = await _insert_classified_collection(
        owner_conn, area_id=a2, name="A2 C", sensitivity="confidencial"
    )
    sharer, recipient = await _same_level_pair(owner_conn, tag="entries-provenance")
    project_id = await _insert_project(owner_conn, name="Entries and provenance route")

    conversation_id = await _seed_selection_conversation(
        owner_conn,
        owner_user_id=sharer,
        entries=((a1, None), (a2, ("confidencial",))),
        title="Two areas, two provenances",
    )
    for index, provenance in ((0, (a1_p,)), (1, (a2_c,))):
        await _seed_turn(
            owner_conn,
            owner_user_id=sharer,
            conversation_id=conversation_id,
            turn_index=index,
            question=f"q{index}",
            provenance=provenance,
        )

    copy_id = _share(
        client_factory(_claims(sub=sharer, project_ids=(project_id,))), conversation_id, recipient
    )

    copy_scope = await _read_scope(app_conn, owner_user_id=recipient, conversation_id=copy_id)
    assert copy_scope == ("selection", [(a1, None), (a2, ["confidencial"])]), copy_scope
    copy_provenance = await _read_provenance(
        app_conn, owner_user_id=recipient, conversation_id=copy_id
    )
    assert copy_provenance == [[a1_p], [a2_c]], (
        f"each copied turn MUST carry its source provenance verbatim — got {copy_provenance!r}"
    )


async def test_shared_copy_keeps_a_null_provenance_null(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec conversation-persistence §Scenario: una procedencia NULL se copia como NULL.

    ``NULL`` is the UNCERTAIN legacy provenance the migration could not
    reconstruct, and it is hidden for EVERY reader (D6/D8). A copy that turned it
    into ``'{}'`` — the no-citations shape every reader sees — would REVEAL to
    the recipient a turn its own author can no longer read. The ``'{}'`` turn
    next to it is the control: it must stay ``'{}'``, and visible.
    """
    sharer, recipient = await _same_level_pair(owner_conn, tag="null-provenance")
    project_id = await _insert_project(owner_conn, name="Null provenance route")
    conversation_id = await _seed_general_conversation(owner_conn, owner_user_id=sharer)
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="a legacy turn of uncertain origin",
        provenance=None,
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=1,
        question="a turn without citations",
        provenance=(),
    )

    copy_id = _share(
        client_factory(_claims(sub=sharer, project_ids=(project_id,))), conversation_id, recipient
    )

    copy_provenance = await _read_provenance(
        app_conn, owner_user_id=recipient, conversation_id=copy_id
    )
    assert copy_provenance == [None, []], (
        f"NULL MUST be copied as NULL and '{{}}' as '{{}}', turn by turn — got {copy_provenance!r}"
    )

    detail = client_factory(_claims(sub=recipient, project_ids=(project_id,))).get(
        f"/conversations/{copy_id}", headers=_BEARER
    )
    assert detail.status_code == 200, detail.text
    turns = sorted(detail.json()["turns"], key=lambda t: t["turn_index"])
    _assert_hidden(turns[0])
    assert turns[1]["hidden"] is False, f"the '{{}}' turn MUST stay visible: {turns[1]!r}"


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
    assert copy_scope == ("general", []), (
        f"the copy of a General conversation MUST stay General — got {copy_scope!r}"
    )


# ---------------------------------------------------------------------------
# `conversation-sharing-area-level`
# §una-conversacion-compartida-se-revoca-retroactivamente-en-cada-lectura
#
# REPLACES the snapshot requirement of this capability, REMOVED by
# consulta-multi-area-coleccion (Q1). The permission to SHARE is still decided
# once, at the moment of sharing, by exact Area+Nivel; the CONTENT of the copy
# is re-evaluated on EVERY read against the recipient's CURRENT access, with the
# same rule as any own conversation (conversation-endpoints
# §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector).
#
# THE READER'S ACCESS COMES FROM THE PRODUCTION RESOLVER, NOT FROM THE FIXTURE.
# ``client_factory`` mocks the auth port, so the profile a handler sees is
# whatever the claims carry. These tests hand the recipient the profile
# ``PostgresIdentityAdapter.resolve_by_user_id`` derives from the real
# ``users.level_id`` / ``level_area_access`` rows AFTER an Admin moved them, so
# "the recipient changed Nivel" is a database fact the read path consumes, not a
# tuple the test wrote by hand.
# ---------------------------------------------------------------------------


async def _resolved_access(owner_engine_url: str, app_engine_url: str, *, user_id: str) -> Any:
    """What the PRODUCTION resolver says this person may read and retrieve, right now.

    ``PostgresIdentityAdapter.resolve_by_user_id`` is the SAME call
    ``get_current_claims`` makes on every request, and its ``collection_ids``
    are literally what ``POST /query`` passes to the retrieval filter and what
    the conversation reads test each turn's provenance against (design D8).
    Asserting on it is therefore an assertion about what the product would do —
    not a re-derivation of the rule in the test.

    This bypasses the HTTP client on purpose: ``client_factory`` overrides
    ``get_auth_port`` with a mock, so the profile that reaches a handler in this
    file comes from the claims, not from the database. ``_claims_from_db`` below
    closes that gap by putting THIS profile on the claims.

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
    return identity.access


async def _resolved_collection_ids(
    owner_engine_url: str, app_engine_url: str, *, user_id: str
) -> tuple[str, ...]:
    """The retrieval set of ``_resolved_access`` — what a NEW query would see."""
    access = await _resolved_access(owner_engine_url, app_engine_url, user_id=user_id)
    return tuple(access.collection_ids)


async def _claims_from_db(owner_engine_url: str, app_engine_url: str, *, user_id: str) -> Claims:
    """Claims for ``user_id`` carrying the profile the production resolver derives NOW.

    ``kb_access`` wins over ``tests/conftest.py``'s legacy token translation by
    design, so every read and every ``POST /query`` made with these claims is
    authorized against the real Nivel of the person at this instant.
    """
    access = await _resolved_access(owner_engine_url, app_engine_url, user_id=user_id)
    claims = _claims(sub=user_id, project_ids=tuple(access.collection_ids))
    object.__setattr__(claims, "kb_access", access)
    return claims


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


def _share(client: Any, conversation_id: str, recipient: str) -> str:
    resp = client.post(
        _share_path(conversation_id), json={"recipient_user_id": recipient}, headers=_BEARER
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


_HIDDEN_FIELDS = ("question", "answer", "sources", "usage", "confidence", "retrieval_agreement")


def _assert_hidden(turn: dict[str, Any]) -> None:
    assert turn["hidden"] is True, f"the turn MUST be hidden: {turn!r}"
    for field in _HIDDEN_FIELDS:
        assert turn[field] is None, f"a hidden turn MUST carry {field}=null; got {turn!r}"


async def test_shared_conversation_hides_turns_after_recipient_level_change(
    owner_conn: AsyncConnection,
    owner_engine_url: str,
    app_engine_url: str,
    client_factory: Any,
) -> None:
    """spec §Scenario: el receptor deja de ver los turnos de una carpeta que su nuevo Nivel no habilita.

    RE-POINTED from its ``..._survives_...`` predecessor, WITH ITS ASSERTION
    INVERTED: that test pinned the snapshot requirement —
    "nothing in the read path consults the recipient's CURRENT grants" — and
    consulta-multi-area-coleccion removed it (Q1, retroactive for every
    conversation, own and received).

    Two turns, one per sensitivity, so the result is PARTIAL and not
    all-or-nothing: an implementation that hid the whole copy, or none of it,
    fails on one of the two turns. The BEFORE read is the positive control: on
    Nivel 1 the recipient sees both turns, so what hides the confidential one is
    the move and nothing else.
    """
    (
        area_id,
        level_1,
        level_2,
        restricted,
        confidential,
        project_id,
    ) = await _seed_downgrade_scenario(owner_conn)
    sharer = await _insert_user(owner_conn, email="sharer-retro@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-retro@example.com")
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
        question="a restricted question",
        provenance=(restricted,),
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=1,
        question="a confidential question",
        provenance=(confidential,),
    )
    copy_id = _share(
        client_factory(_claims(sub=sharer, project_ids=(project_id,))), conversation_id, recipient
    )

    before_claims = await _claims_from_db(owner_engine_url, app_engine_url, user_id=recipient)
    before = client_factory(before_claims).get(f"/conversations/{copy_id}", headers=_BEARER)
    assert before.status_code == 200, before.text
    assert before.json()["access_state"] == "ok", (
        f"POSITIVE CONTROL: on Nivel 1 the recipient MUST see the whole copy — {before.json()!r}"
    )

    # An Admin moves the recipient DOWN a Nivel, after the share.
    await _assign_level(owner_conn, user_id=recipient, level_id=level_2)

    after_claims = await _claims_from_db(owner_engine_url, app_engine_url, user_id=recipient)
    detail = client_factory(after_claims).get(f"/conversations/{copy_id}", headers=_BEARER)
    assert detail.status_code == 200, (
        "a copy with one readable turn left MUST still open — partial, not blocked — "
        f"got {detail.status_code}: {detail.text}"
    )
    body = detail.json()
    turns = sorted(body["turns"], key=lambda t: t["turn_index"])
    assert [t["turn_index"] for t in turns] == [0, 1], body
    assert turns[0]["hidden"] is False and turns[0]["question"] == "a restricted question", (
        f"the turn citing the folder Nivel 2 still reaches MUST come back complete: {turns[0]!r}"
    )
    _assert_hidden(turns[1])
    assert body["access_state"] == "partial", (
        f"one visible turn and one hidden turn is a PARTIAL conversation — {body!r}"
    )


async def test_a_shared_conversation_with_no_visible_turn_is_blocked_for_the_recipient_only(
    owner_conn: AsyncConnection,
    owner_engine_url: str,
    app_engine_url: str,
    client_factory: Any,
) -> None:
    """spec §Scenario: sin ningún turno visible, la compartida queda bloqueada para el receptor.

    THREE readers of the same facts, and each one is a control for the others:
    the recipient's detail (blocked, no content), the recipient's list (still
    listed, original title, blocked) and the SHARER's original (complete, for the
    sharer, who kept the access). Blocking the copy by deleting it, by renaming
    it, or by touching the original would each pass one assertion and fail another.
    """
    area_id, level_1, level_2, _, confidential, project_id = await _seed_downgrade_scenario(
        owner_conn
    )
    sharer = await _insert_user(owner_conn, email="sharer-blocked@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-blocked@example.com")
    await _assign_level(owner_conn, user_id=sharer, level_id=level_1)
    await _assign_level(owner_conn, user_id=recipient, level_id=level_1)

    title = "Only confidential material"
    conversation_id = await _seed_area_conversation(
        owner_conn, owner_user_id=sharer, area_id=area_id, title=title
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="a confidential question",
        provenance=(confidential,),
    )
    copy_id = _share(
        client_factory(_claims(sub=sharer, project_ids=(project_id,))), conversation_id, recipient
    )

    await _assign_level(owner_conn, user_id=recipient, level_id=level_2)

    recipient_client = client_factory(
        await _claims_from_db(owner_engine_url, app_engine_url, user_id=recipient)
    )
    detail = recipient_client.get(f"/conversations/{copy_id}", headers=_BEARER)
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["access_state"] == "blocked", (
        f"with no visible turn left the copy MUST be blocked for the recipient — {body!r}"
    )
    assert body["turns"], f"the hidden turn keeps its place as a marker — {body!r}"
    for turn in body["turns"]:
        _assert_hidden(turn)

    listing = recipient_client.get("/conversations", headers=_BEARER)
    assert listing.status_code == 200, listing.text
    rows = {row["id"]: row for row in listing.json()["conversations"]}
    assert copy_id in rows, f"a blocked copy MUST stay listed for the recipient — {rows!r}"
    assert rows[copy_id]["title"] == title, (
        f"the list shows the ORIGINAL title; the client adds the suffix — {rows[copy_id]!r}"
    )
    assert rows[copy_id]["access_state"] == "blocked", rows[copy_id]

    sharer_client = client_factory(
        await _claims_from_db(owner_engine_url, app_engine_url, user_id=sharer)
    )
    original = sharer_client.get(f"/conversations/{conversation_id}", headers=_BEARER)
    assert original.status_code == 200, original.text
    original_body = original.json()
    assert original_body["access_state"] == "ok", (
        f"the SHARER kept (Tecnologia, C): their original MUST stay complete — {original_body!r}"
    )
    assert [t["question"] for t in original_body["turns"]] == ["a confidential question"], (
        original_body
    )


async def test_snapshot_does_not_grant_new_retrieval_access(
    owner_conn: AsyncConnection,
    owner_engine_url: str,
    app_engine_url: str,
    client_factory: Any,
) -> None:
    """spec §Scenario: la copia no reabre el acceso al material.

    The name is kept on purpose (the spec delta keeps it): the property it
    asserts survived the move from snapshot to retroactive revocation, even
    though the model it was named after did not. A shared copy grants NO
    retrieval access: a new query by the recipient resolves their CURRENT
    grants, so the confidential collection is gone from the retrieval filter —
    and, since consulta-multi-area-coleccion, the copy's confidential turn is
    hidden from them on read as well (the last assertion).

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
        provenance=(confidential,),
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

    recipient_client = client_factory(
        await _claims_from_db(owner_engine_url, app_engine_url, user_id=recipient)
    )
    detail = recipient_client.get(f"/conversations/{copy_id}", headers=_BEARER)
    assert detail.status_code == 200, detail.text
    assert detail.json()["access_state"] == "blocked", (
        "the copy is not a back door either: its only turn cites the confidential "
        f"collection, so the recipient's read MUST block it — {detail.json()!r}"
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


# ===========================================================================
# streaming-e-hilo-de-conversacion D6 — a copy is born without votes
# ===========================================================================


async def _feedback_columns(
    owner_conn: AsyncConnection, *, conversation_id: str
) -> list[tuple[object, object, object]]:
    """The three feedback columns of every turn, read as the (superuser) owner."""
    rows = (
        await owner_conn.execute(
            sa.text(
                "SELECT feedback_value, feedback_comment, feedback_updated_at "
                "FROM conversation_messages WHERE conversation_id = :c ORDER BY turn_index"
            ),
            {"c": conversation_id},
        )
    ).fetchall()
    await owner_conn.commit()
    return [tuple(row) for row in rows]


async def test_shared_copy_insert_does_not_copy_feedback_columns(
    owner_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec conversation-persistence §Scenario: la copia nace con las columnas de feedback nulas.

    The vote belongs to the original owner: the share copy's ``INSERT`` lists
    its columns explicitly and none of the three feedback columns is among
    them. The original keeps its vote.
    """
    project_id = await _insert_project(owner_conn, name="Share without votes")
    sharer = await _insert_user(owner_conn, email="sharer-votes@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-votes@example.com")
    await _insert_collection_grant(owner_conn, user_id=sharer, project_id=project_id)
    await _insert_collection_grant(owner_conn, user_id=recipient, project_id=project_id)
    conversation_id = await _seed_conversation(
        owner_conn, owner_user_id=sharer, project_id=project_id, title="Voted conversation"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
        provenance=(),
    )
    await owner_conn.execute(
        sa.text(
            "UPDATE conversation_messages SET feedback_value = 'down', "
            "feedback_comment = 'faltó el paso 3', feedback_updated_at = now() "
            "WHERE conversation_id = :c"
        ),
        {"c": conversation_id},
    )
    await owner_conn.commit()

    resp = client_factory(_claims(sub=sharer, project_ids=(project_id,))).post(
        _share_path(conversation_id), json={"recipient_user_id": recipient}, headers=_BEARER
    )

    assert resp.status_code == 201, resp.text
    copy = await _feedback_columns(owner_conn, conversation_id=resp.json()["id"])
    assert copy == [(None, None, None)], f"the copy MUST be born without votes; got {copy!r}"
    original = await _feedback_columns(owner_conn, conversation_id=conversation_id)
    assert [(value, comment) for value, comment, _at in original] == [
        ("down", "faltó el paso 3")
    ], f"the original keeps its vote: {original!r}"


async def test_shared_copy_starts_without_votes_and_is_independent(
    owner_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec answer-feedback §Scenario: la copia no trae votos y votarla no toca el original.

    The recipient reads the copied turn with ``feedback: null``, votes ``up``
    on it, and the original turn keeps its ``down`` and its comment.
    """
    project_id = await _insert_project(owner_conn, name="Independent votes")
    sharer = await _insert_user(owner_conn, email="sharer-independent@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-independent@example.com")
    await _insert_collection_grant(owner_conn, user_id=sharer, project_id=project_id)
    await _insert_collection_grant(owner_conn, user_id=recipient, project_id=project_id)
    conversation_id = await _seed_conversation(
        owner_conn, owner_user_id=sharer, project_id=project_id, title="Voted, then shared"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="q0",
        provenance=(),
    )
    await owner_conn.execute(
        sa.text(
            "UPDATE conversation_messages SET feedback_value = 'down', "
            "feedback_comment = 'faltó el paso 3', feedback_updated_at = now() "
            "WHERE conversation_id = :c"
        ),
        {"c": conversation_id},
    )
    await owner_conn.commit()
    shared = client_factory(_claims(sub=sharer, project_ids=(project_id,))).post(
        _share_path(conversation_id), json={"recipient_user_id": recipient}, headers=_BEARER
    )
    assert shared.status_code == 201, shared.text
    copy_id = shared.json()["id"]

    recipient_client = client_factory(_claims(sub=recipient, project_ids=(project_id,)))
    copied_turn = recipient_client.get(f"/conversations/{copy_id}", headers=_BEARER).json()[
        "turns"
    ][0]
    assert copied_turn["feedback"] is None, copied_turn
    voted = recipient_client.put(
        f"/conversations/{copy_id}/messages/{copied_turn['id']}/feedback",
        json={"value": "up"},
        headers=_BEARER,
    )

    assert voted.status_code == 200, voted.text
    assert [
        (v, c) for v, c, _at in await _feedback_columns(owner_conn, conversation_id=copy_id)
    ] == [("up", None)]
    original = await _feedback_columns(owner_conn, conversation_id=conversation_id)
    assert [(v, c) for v, c, _at in original] == [("down", "faltó el paso 3")], original
