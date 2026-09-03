"""Integration tests: ``POST .../conversations/{id}/share`` (design.md §7 S3b, D10).

Spec: conversation-endpoints
  §compartir-conversacion-copia-verificando-acceso-del-destinatario-a-la-collection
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


def _share_path(project_id: str, conversation_id: str) -> str:
    return f"/projects/{project_id}/conversations/{conversation_id}/share"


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


async def test_share_conversation_with_recipient_having_project_access_creates_copy(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: compartir a un destinatario con acceso a la collection crea la copia."""
    project_id = await _insert_project(owner_conn, name="Share happy path")
    sharer = await _insert_user(owner_conn, email="sharer-happy@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-happy@example.com")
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
        _share_path(project_id, conversation_id),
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


async def test_share_conversation_to_recipient_without_project_access_rejected_and_writes_nothing(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: compartir sin acceso a la collection es rechazado y no inserta nada (R11).

    NAMED MUTATION (task 5.6): removing the recipient-effective-set check
    before the INSERT MUST make this test fail — the FK ``(project_id,
    org_id)`` on ``conversations`` is satisfied by ANY project in the org, so
    without the check the copy is created without complaint and a 201 that
    leaks knowledge of a collection the recipient's grant never included.
    """
    project_id = await _insert_project(owner_conn, name="Share without access")
    sharer = await _insert_user(owner_conn, email="sharer-noaccess@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-noaccess@example.com")
    # Deliberadamente NINGUN acceso para `recipient`: sin Nivel y sin fila en
    # `level_area_access`, su conjunto resuelto es vacio. Es el negativo de R11.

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
        _share_path(project_id, conversation_id),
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
        _share_path(project_id, strangers_conversation),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 404, resp.text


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
        _share_path(project_id, conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )
    assert share_resp.status_code == 201, share_resp.text
    copy_id = share_resp.json()["id"]

    recipient_client = client_factory(_claims(sub=recipient, project_ids=(project_id,)))
    detail_resp = recipient_client.get(
        f"/projects/{project_id}/conversations/{copy_id}", headers=_BEARER
    )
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
        _share_path(project_id, conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )
    assert share_resp.status_code == 201, share_resp.text
    copy_id = share_resp.json()["id"]

    recipient_client = client_factory(_claims(sub=recipient, project_ids=(project_id,)))
    detail_resp = recipient_client.get(
        f"/projects/{project_id}/conversations/{copy_id}", headers=_BEARER
    )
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
        _share_path(project_id, conversation_id),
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
        _share_path(project_id, conversation_id),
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
# PR3c — the collection that governs a share comes from the SOURCE ROW
# (spec §compartir-conversacion-copia-verificando-acceso-del-destinatario-a-la-collection)
# ---------------------------------------------------------------------------


async def test_share_from_a_lower_collection_path_does_not_downgrade_the_copy(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: compartir desde el path de una colección más baja no degrada la sensibilidad.

    THE sensitivity boundary the identity-axis move opens, and the reason the
    fix is TWO-sided. While the conversation was read by the pair
    ``(id, collection_id)``, the path was FORCED to equal the row's collection,
    so validating the recipient against the path was safe by accident. With
    identity on ``id`` alone that coupling is gone: A holds ``HIGH`` and
    ``LOW``, B holds only ``LOW``, and
    ``POST /projects/LOW/conversations/{id-in-HIGH}/share`` would match by id,
    check B against ``LOW``, and land HIGH's content in LOW. Content from a
    collection B was never granted.

    Writing only the DESTINATION from the source row does not close it: the
    recipient would still be validated against ``LOW`` and the copy would be
    created in ``HIGH``, which is the same leak with the opposite shape (B now
    owning a HIGH row). Both halves MUST read the source row's collection, and
    this test is red for either half alone.

    Invisible to the whole suite before this test: the two pre-existing share
    scenarios use a path that equals the row's collection, so they pass with the
    correct implementation AND with the broken one.
    """
    high = await _insert_project(owner_conn, name="High sensitivity")
    low = await _insert_project(owner_conn, name="Low sensitivity")
    sharer = await _insert_user(owner_conn, email="sharer-downgrade@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-downgrade@example.com")

    # A holds LOW (which authorizes the route) and HIGH; B holds LOW only.
    # A sits on a Nivel of their OWN: widening a SHARED Nivel would widen B too,
    # and the test would then be measuring its own fixture (it did, once — see
    # `_grant_on_a_private_level`).
    await _grant_on_a_private_level(owner_conn, user_id=sharer, project_id=low)
    await _grant_extra_collection(owner_conn, user_id=sharer, project_id=high)
    await _insert_collection_grant(owner_conn, user_id=recipient, project_id=low)

    conversation_id = await _seed_conversation(
        owner_conn, owner_user_id=sharer, project_id=high, title="Lives in HIGH"
    )
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="a HIGH question",
    )

    before_conversations = await _conversation_count_for_owner(app_conn, owner_user_id=recipient)
    before_messages = await _message_count_for_owner(app_conn, owner_user_id=recipient)

    client = client_factory(_claims(sub=sharer, project_ids=(low, high)))
    resp = client.post(
        _share_path(low, conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 403, (
        "the recipient's access MUST be evaluated against the SOURCE ROW's collection "
        f"(HIGH), not against the path (LOW); got {resp.status_code}: {resp.text}"
    )

    after_conversations = await _conversation_count_for_owner(app_conn, owner_user_id=recipient)
    after_messages = await _message_count_for_owner(app_conn, owner_user_id=recipient)
    assert after_conversations == before_conversations == 0, (
        "a rejected share MUST NOT insert any conversation row for the recipient — "
        f"before={before_conversations}, after={after_conversations}"
    )
    assert after_messages == before_messages == 0, (
        "a rejected share MUST NOT insert any turn for the recipient — "
        f"before={before_messages}, after={after_messages}"
    )


async def test_share_copy_takes_collection_id_from_the_source_row_not_the_path(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """spec §Scenario: el collection_id de la copia sale de la fila origen, no del path.

    The POSITIVE CONTROL of the downgrade test above, and it is not optional:
    without it an implementation that answers 403 to every cross-path share
    passes the negative case perfectly. Here the recipient DOES hold the source
    row's collection, so the correct answer is 201 — and the assertion that
    carries the weight is where the copy landed.
    """
    col_1 = await _insert_project(owner_conn, name="Source collection")
    col_2 = await _insert_project(owner_conn, name="Path collection")
    sharer = await _insert_user(owner_conn, email="sharer-source-row@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-source-row@example.com")

    # Both hold col-1 and col-2, on SEPARATE Niveles. Identical access, granted
    # independently: sharing one Nivel would make "B has access to col-1" true by
    # accident of A's grant rather than by B's own.
    await _grant_on_a_private_level(owner_conn, user_id=sharer, project_id=col_1)
    await _grant_extra_collection(owner_conn, user_id=sharer, project_id=col_2)
    await _insert_collection_grant(owner_conn, user_id=recipient, project_id=col_1)
    await _grant_extra_collection(owner_conn, user_id=recipient, project_id=col_2)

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

    client = client_factory(_claims(sub=sharer, project_ids=(col_1, col_2)))
    resp = client.post(
        _share_path(col_2, conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 201, resp.text
    copy_id = resp.json()["id"]

    copy_collection = await _read_collection_id(
        app_conn, owner_user_id=recipient, conversation_id=copy_id
    )
    assert copy_collection == col_1, (
        "the copy MUST be created in the SOURCE ROW's collection, never in the path's — "
        f"expected {col_1}, got {copy_collection}"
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


async def test_share_a_general_conversation_is_refused_with_403_not_404(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, client_factory: Any
) -> None:
    """A General conversation has no collection to verify against, so the share is REFUSED.

    Written because a mutant asked for it and nothing answered. Appending
    ``AND collection_id IS NOT NULL`` to ``_FIND_OWN_FOR_SHARE_SQL`` SURVIVED the
    whole behavioural harness (rc=0, 64 passed): with the collection axis back in
    that read, a General conversation resolves to ``None`` and the endpoint
    answers 404 instead of 403 — and no test had an opinion about which.

    The distinction is not cosmetic. 404 here asserts "there is no such
    conversation", to the person who OWNS it, which is false; it is the same
    class of lying structure the identity-axis move exists to retire, only
    pointed at the response code. 403 says the true thing: the conversation is
    yours and visible, and this OPERATION cannot be authorized — sharing a
    General conversation is governed by ``conversation-sharing-area-level``
    (area AND level must match exactly), a capability this unit does not
    implement. Falling back to the path's collection instead would be the
    sensitivity downgrade that
    ``test_share_from_a_lower_collection_path_does_not_downgrade_the_copy``
    forbids.

    The zero-rows assertion is the other half: a refusal that still wrote
    something would be worse than either status code.
    """
    project_id = await _insert_project(owner_conn, name="General share path")
    sharer = await _insert_user(owner_conn, email="sharer-general@example.com")
    recipient = await _insert_user(owner_conn, email="recipient-general@example.com")
    # The recipient DOES hold the path's collection: without that, a 403 could be
    # explained by the ordinary R11 rejection and this test would prove nothing
    # about the General branch at all.
    await _insert_collection_grant(owner_conn, user_id=sharer, project_id=project_id)
    await _grant_on_a_private_level(owner_conn, user_id=recipient, project_id=project_id)

    conversation_id = await _seed_general_conversation(owner_conn, owner_user_id=sharer)
    await _seed_turn(
        owner_conn,
        owner_user_id=sharer,
        conversation_id=conversation_id,
        turn_index=0,
        question="a general question",
    )

    before_conversations = await _conversation_count_for_owner(app_conn, owner_user_id=recipient)
    before_messages = await _message_count_for_owner(app_conn, owner_user_id=recipient)

    client = client_factory(_claims(sub=sharer, project_ids=(project_id,)))
    resp = client.post(
        _share_path(project_id, conversation_id),
        json={"recipient_user_id": recipient},
        headers=_BEARER,
    )

    assert resp.status_code == 403, (
        "a General conversation is VISIBLE to its owner, so the refusal MUST be 403 "
        f"(operation not authorizable), never 404 (no such row); got {resp.status_code}: "
        f"{resp.text}"
    )

    after_conversations = await _conversation_count_for_owner(app_conn, owner_user_id=recipient)
    after_messages = await _message_count_for_owner(app_conn, owner_user_id=recipient)
    assert after_conversations == before_conversations == 0, (
        "the refused General share MUST NOT insert any conversation row — "
        f"before={before_conversations}, after={after_conversations}"
    )
    assert after_messages == before_messages == 0, (
        f"…nor any turn — before={before_messages}, after={after_messages}"
    )
