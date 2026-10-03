"""Integration: why ``DELETE /areas/{area_id}`` refuses, axis by axis (areas-eliminar-y-ordenar).

Spec: api-endpoints §delete-areas-rechaza-si-el-area-esta-en-uso (MODIFIED).

The first axis (assigned user) and the level-access grants -- which no longer
block and are deleted with the Area (areas-accesos-no-bloquean-borrado) -- keep
their tests in ``test_areas_write_surface.py``; this file covers axes 2-6, the
priority between axes, the row locks, and the safety net that turns a
foreign-key violation into a 409 instead of a 500.

AS ``mobeats_app`` UNDER REAL RLS, AND THAT IS THE POINT. Every request goes
through ``make_client``, whose engine logs in as ``mobeats_app`` (NOBYPASSRLS).
Conversations are visible only to their owner, so the evaluation query cannot
see another user's conversation; only the foreign key can. A superuser would
see every row and the safety-net tests would pass for the wrong reason, which is
why ``test_area_deletion_runs_as_mobeats_app_without_bypassrls`` pins the role.

Fixtures and builders are reused from ``test_areas_write_surface.py`` by module
attribute (not ``from ... import name``), so pytest registers them here without
a parameter shadowing an import. The module-scoped container is therefore a
separate one for this file.
"""

from __future__ import annotations

import asyncio
import threading
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from mobeats_kb.api.dependencies import get_auth_port
from tests.integration import test_areas_write_surface as _ws

pytestmark = pytest.mark.integration

write_pg_container = _ws.write_pg_container
write_owner_url = _ws.write_owner_url
write_app_engine_url = _ws.write_app_engine_url
org_id = _ws.org_id
owner_engine = _ws.owner_engine
seeded_org = _ws.seeded_org
make_client = _ws.make_client

_BEARER = _ws._BEARER
_PERMISSIONS = (_ws._MANAGE_AREAS, _ws._ASSIGN_SUBJECT)
_APP_USER = _ws._APP_USER

_DRIVE_LINK = "https://drive.google.com/drive/folders/unverifiedFolderId"


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------


def _create_area(client: Any, name: str) -> dict[str, Any]:
    resp = client.post("/areas", json={"name": name}, headers=_BEARER)
    assert resp.status_code == 201, f"setup: POST /areas failed: {resp.status_code} {resp.text}"
    body: dict[str, Any] = resp.json()
    return body


def _caller_sub() -> str:
    """The ``sub`` of the admin ``make_client`` just armed (its mock auth port).

    ``make_client`` generates the admin id internally and does not return it;
    the conversation tests need it because RLS keys conversations on
    ``owner_user_id = app.current_user_id``, which ``set_tenant_guc`` fills from
    ``Claims.sub``.
    """
    from mobeats_kb.api.main import app

    sub: str = app.dependency_overrides[get_auth_port]().verify_token.return_value.sub
    return sub


def _owner_exec(
    owner_engine: AsyncEngine, org_id: str, sql: str, params: dict[str, Any] | None = None
) -> None:
    """Run one statement as the owner (superuser), with the org GUC armed."""

    async def _run() -> None:
        async with owner_engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            await conn.execute(sa.text(sql), params or {})

    asyncio.run(_run())


def _count(owner_engine: AsyncEngine, sql: str, params: dict[str, Any]) -> int:
    return asyncio.run(_ws._count(owner_engine, sql, params))


def _insert_user(
    owner_engine: AsyncEngine,
    *,
    org_id: str,
    level_id: str | None = None,
    subarea_id: str | None = None,
) -> str:
    user_id = str(uuid.uuid4())
    _owner_exec(
        owner_engine,
        org_id,
        "INSERT INTO users (id, org_id, email, display_name, status, level_id, subarea_id, "
        "idp_subject) VALUES (:id, :o, :email, 'Blocking User', 'active', :lvl, :sub, :idp)",
        {
            "id": user_id,
            "o": org_id,
            "email": f"{user_id}@test.invalid",
            "lvl": level_id,
            "sub": subarea_id,
            "idp": f"idp-{user_id}",
        },
    )
    return user_id


def _insert_subarea(owner_engine: AsyncEngine, *, org_id: str, area_id: str, name: str) -> str:
    subarea_id = str(uuid.uuid4())
    _owner_exec(
        owner_engine,
        org_id,
        "INSERT INTO subareas (id, org_id, area_id, name) VALUES (:id, :o, :a, :n)",
        {"id": subarea_id, "o": org_id, "a": area_id, "n": name},
    )
    return subarea_id


def _insert_source(
    owner_engine: AsyncEngine, *, org_id: str, collection_id: str, soft_deleted: bool
) -> str:
    source_id = str(uuid.uuid4())
    _owner_exec(
        owner_engine,
        org_id,
        "INSERT INTO sources (id, org_id, collection_id, name, source_type, status, deleted_at) "
        "VALUES (:id, :o, :c, 'acta.docx', 'google_drive', 'completed', "
        + ("now()" if soft_deleted else "NULL")
        + ")",
        {"id": source_id, "o": org_id, "c": collection_id},
    )
    return source_id


def _insert_conversation(
    owner_engine: AsyncEngine,
    *,
    org_id: str,
    owner_user_id: str,
    collection_id: str | None = None,
    area_id: str | None = None,
) -> str:
    """A conversation whose scope names an Area — whole, or through one of its folders.

    consulta-multi-area-coleccion (design D7): ``area_id`` -> a selection with
    ONE whole-area entry; ``collection_id`` (a folder) -> a selection with one
    entry on that folder's Area with exactly that folder; neither -> General.
    The old ``conversations.area_id``/``collection_id`` columns no longer exist.
    """
    conversation_id = str(uuid.uuid4())
    _owner_exec(
        owner_engine,
        org_id,
        "INSERT INTO conversations (id, org_id, owner_user_id, title, scope_kind) "
        "VALUES (:id, :o, :owner, 'Consulta', :kind)",
        {
            "id": conversation_id,
            "o": org_id,
            "owner": owner_user_id,
            "kind": "general" if area_id is None and collection_id is None else "selection",
        },
    )
    if area_id is not None:
        _owner_exec(
            owner_engine,
            org_id,
            "INSERT INTO conversation_scope_entries "
            "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
            "VALUES (:id, :o, :owner, 0, :a, NULL)",
            {"id": conversation_id, "o": org_id, "owner": owner_user_id, "a": area_id},
        )
    elif collection_id is not None:
        _owner_exec(
            owner_engine,
            org_id,
            "INSERT INTO conversation_scope_entries "
            "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
            "SELECT CAST(:id AS uuid), CAST(:o AS uuid), CAST(:owner AS text), 0, k.area_id, "
            "ARRAY[k.sensitivity] "
            "FROM collections k WHERE k.id = :c",
            {"id": conversation_id, "o": org_id, "owner": owner_user_id, "c": collection_id},
        )
    return conversation_id


def _assert_blocked(
    resp: Any, code: str, owner_engine: AsyncEngine, area: dict[str, Any], *, subareas: int = 0
) -> None:
    _ws._assert_delete_blocked(resp, code, owner_engine, area["id"], subareas=subareas)


def _folder(area: dict[str, Any], sensitivity: str = "restringido") -> str:
    folder_id: str = next(f["id"] for f in area["folders"] if f["sensitivity"] == sensitivity)
    return folder_id


# ---------------------------------------------------------------------------
# The role the whole file depends on
# ---------------------------------------------------------------------------


def test_area_deletion_runs_as_mobeats_app_without_bypassrls(write_app_engine_url: str) -> None:
    """The engine ``make_client`` builds is the real app role, not a superuser."""

    async def _probe() -> Any:
        engine = create_async_engine(write_app_engine_url, poolclass=sa.pool.NullPool)
        try:
            async with engine.connect() as conn:
                return (
                    await conn.execute(
                        sa.text(
                            "SELECT current_user AS who, r.rolsuper, r.rolbypassrls "
                            "FROM pg_roles r WHERE r.rolname = current_user"
                        )
                    )
                ).one()
        finally:
            await engine.dispose()

    row = asyncio.run(_probe())
    assert row.who == _APP_USER, f"MUST run as {_APP_USER}, got {row.who}"
    assert row.rolsuper is False and row.rolbypassrls is False, (
        "a superuser or BYPASSRLS role would see other owners' conversations and make the "
        "safety-net tests pass for the wrong reason"
    )


# ---------------------------------------------------------------------------
# Axes 4-8, one test each
# ---------------------------------------------------------------------------


def test_delete_areas_blocked_by_a_subarea_with_users(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """Axis 4. The user's Level belongs to ANOTHER Area on purpose: with a Level of
    this Area, axis 1 (``usuario_asignado``) would win and this test would prove
    nothing about axis 4."""
    client = make_client(_PERMISSIONS)
    area = _create_area(client, "Con Subarea Poblada")
    other = _create_area(client, "Otra Area Del Nivel")
    subarea_id = _insert_subarea(owner_engine, org_id=seeded_org, area_id=area["id"], name="Infra")
    _insert_user(
        owner_engine, org_id=seeded_org, level_id=other["levels"][0]["id"], subarea_id=subarea_id
    )

    resp = client.delete(f"/areas/{area['id']}", headers=_BEARER)

    _assert_blocked(resp, "subarea_con_usuarios", owner_engine, area, subareas=1)


def test_delete_areas_blocked_by_a_linked_drive_folder(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """Axis 5. A link that was never verified (no Drive identity, no
    ``drive_link_verified_at``) blocks too: there is no route to unlink it that
    would make the delete safe otherwise."""
    client = make_client(_PERMISSIONS)
    area = _create_area(client, "Con Link Sin Verificar")
    _owner_exec(
        owner_engine,
        seeded_org,
        "UPDATE collections SET drive_link = :l WHERE id = :c",
        {"l": _DRIVE_LINK, "c": _folder(area)},
    )
    verified = _count(
        owner_engine,
        "SELECT COUNT(*) FROM collections WHERE id = :c AND drive_link_verified_at IS NOT NULL",
        {"c": _folder(area)},
    )
    assert verified == 0, "setup: the link MUST be unverified for this case"

    resp = client.delete(f"/areas/{area['id']}", headers=_BEARER)

    _assert_blocked(resp, "carpeta_drive", owner_engine, area)


@pytest.mark.parametrize("soft_deleted", [False, True], ids=["active", "soft_deleted"])
def test_delete_areas_blocked_by_documents_even_soft_deleted(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str, soft_deleted: bool
) -> None:
    """Axis 6. A soft-deleted document still references its folder and there is
    no purge route, so it blocks exactly like an active one."""
    client = make_client(_PERMISSIONS)
    area = _create_area(client, f"Con Documento {soft_deleted}")
    source_id = _insert_source(
        owner_engine, org_id=seeded_org, collection_id=_folder(area), soft_deleted=soft_deleted
    )

    resp = client.delete(f"/areas/{area['id']}", headers=_BEARER)

    _assert_blocked(resp, "documentos", owner_engine, area)
    assert _count(owner_engine, "SELECT COUNT(*) FROM sources WHERE id = :s", {"s": source_id}) == 1


_SYNC_ROWS = {
    "drive_folder_map": (
        "INSERT INTO drive_folder_map (org_id, folder_id, collection_id) "
        "VALUES (CAST(:o AS uuid), 'driveFolderX', CAST(:c AS uuid))"
    ),
    "drive_file_state": (
        "INSERT INTO drive_file_state (org_id, drive_id, file_id, collection_id) "
        "VALUES (CAST(:o AS uuid), 'driveX', 'fileX', CAST(:c AS uuid))"
    ),
    # The document was suspended OUT of this Area's folder into another Area's:
    # only `suspended_from_collection_id` names this Area.
    "drive_file_state_suspended_from": (
        "INSERT INTO drive_file_state "
        "(org_id, drive_id, file_id, collection_id, suspended_from_collection_id) "
        "VALUES (CAST(:o AS uuid), 'driveX', 'fileY', CAST(:elsewhere AS uuid), "
        "CAST(:c AS uuid))"
    ),
    "drive_sync_runs": (
        "INSERT INTO drive_sync_runs (org_id, run_id, kind, collection_id) "
        "VALUES (CAST(:o AS uuid), gen_random_uuid(), 'initial', CAST(:c AS uuid))"
    ),
    "drive_sync_file_events": (
        "INSERT INTO drive_sync_file_events (org_id, run_id, collection_id, code, severity) "
        "VALUES (CAST(:o AS uuid), gen_random_uuid(), CAST(:c AS uuid), "
        "'discovered_initial', 'info')"
    ),
}


@pytest.mark.parametrize("case", sorted(_SYNC_ROWS))
def test_delete_areas_blocked_by_sync_state_or_history(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str, case: str
) -> None:
    """Axis 7, one case per sync table plus the suspended-from column."""
    client = make_client(_PERMISSIONS)
    area = _create_area(client, f"Con Sync {case}")
    elsewhere = _create_area(client, f"Destino Sync {case}")
    _owner_exec(
        owner_engine,
        seeded_org,
        _SYNC_ROWS[case],
        {"o": seeded_org, "c": _folder(area), "elsewhere": _folder(elsewhere)},
    )

    resp = client.delete(f"/areas/{area['id']}", headers=_BEARER)

    _assert_blocked(resp, "sincronizacion", owner_engine, area)


def test_delete_areas_blocked_by_a_selection_naming_one_of_its_folders(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str, write_app_engine_url: str
) -> None:
    """Axis 6 (``conversaciones``), the half the evaluation CAN see: the caller's own
    conversation, whose selection names ONE folder of the Area (``[Area:{R}]``).

    RE-POINTED from ``test_delete_areas_blocked_by_an_own_conversation_in_its_folder``
    (consulta-multi-area-coleccion): its fixture wrote ``conversations.collection_id``,
    dropped by ``a6b7c8d9e0f1``; the folder now travels as an entry's sensitivity.

    The ``_axes_seen_by`` assertion is what makes this test about the axis: the
    409 alone is not enough, because without the axis the foreign-key safety net
    answers the SAME ``code`` (RELIABILITY-001 of the 4R). Removing the axis
    branch MUST turn this red.
    """
    client = make_client(_PERMISSIONS)
    area = _create_area(client, "Con Conversacion Propia")
    admin_sub = _caller_sub()
    conversation_id = _insert_conversation(
        owner_engine, org_id=seeded_org, owner_user_id=admin_sub, collection_id=_folder(area)
    )

    seen = _axes_seen_by(write_app_engine_url, org_id=seeded_org, sub=admin_sub, area_id=area["id"])
    assert seen == "conversaciones", (
        f"the evaluation MUST see the caller's own conversation: {seen}"
    )

    resp = client.delete(f"/areas/{area['id']}", headers=_BEARER)

    _assert_blocked(resp, "conversaciones", owner_engine, area)
    assert (
        _count(
            owner_engine, "SELECT COUNT(*) FROM conversations WHERE id = :c", {"c": conversation_id}
        )
        == 1
    )


def test_delete_areas_blocked_by_an_area_scoped_conversation(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str, write_app_engine_url: str
) -> None:
    """Axis 6 through a WHOLE-AREA entry (``[Area:toda]``): no folder named, only the Area.

    Same ``_axes_seen_by`` assertion as the folder case, for the same reason.
    """
    client = make_client(_PERMISSIONS)
    area = _create_area(client, "Con Conversacion De Scope")
    admin_sub = _caller_sub()
    _insert_conversation(
        owner_engine, org_id=seeded_org, owner_user_id=admin_sub, area_id=area["id"]
    )

    seen = _axes_seen_by(write_app_engine_url, org_id=seeded_org, sub=admin_sub, area_id=area["id"])
    assert seen == "conversaciones", (
        f"the evaluation MUST see the caller's own conversation: {seen}"
    )

    resp = client.delete(f"/areas/{area['id']}", headers=_BEARER)

    _assert_blocked(resp, "conversaciones", owner_engine, area)


# ---------------------------------------------------------------------------
# Priority
# ---------------------------------------------------------------------------


def test_delete_areas_reports_the_highest_priority_reason(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """Axes 1, 5 and 6 at once -> axis 1. Without the user -> axis 5, not 6.

    The second half is what makes the first non-vacuous: it proves the Drive link
    and the document are really there and would each block on their own.
    """
    client = make_client(_PERMISSIONS)
    area = _create_area(client, "Con Tres Ejes")
    user_id = _insert_user(owner_engine, org_id=seeded_org, level_id=area["levels"][0]["id"])
    _owner_exec(
        owner_engine,
        seeded_org,
        "UPDATE collections SET drive_link = :l WHERE id = :c",
        {"l": _DRIVE_LINK, "c": _folder(area)},
    )
    _insert_source(owner_engine, org_id=seeded_org, collection_id=_folder(area), soft_deleted=False)

    _assert_blocked(
        client.delete(f"/areas/{area['id']}", headers=_BEARER),
        "usuario_asignado",
        owner_engine,
        area,
    )

    _owner_exec(owner_engine, seeded_org, "DELETE FROM users WHERE id = :u", {"u": user_id})

    _assert_blocked(
        client.delete(f"/areas/{area['id']}", headers=_BEARER), "carpeta_drive", owner_engine, area
    )


# ---------------------------------------------------------------------------
# Locks before the evaluation
# ---------------------------------------------------------------------------


@pytest.fixture
def recorded_sql() -> Iterator[list[str]]:
    """Every statement any engine sends while the fixture is active, in order."""
    statements: list[str] = []

    def _record(
        conn: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        del conn, cursor, parameters, context, executemany
        statements.append(" ".join(statement.split()))

    sa.event.listen(sa.engine.Engine, "before_cursor_execute", _record)
    try:
        yield statements
    finally:
        sa.event.remove(sa.engine.Engine, "before_cursor_execute", _record)


def test_delete_areas_locks_its_rows_before_evaluating_use(
    make_client: Any, owner_engine: AsyncEngine, recorded_sql: list[str]
) -> None:
    """The Area, its Levels, its subareas and its folders are locked ``FOR UPDATE``
    before the single evaluation query and before any ``DELETE``.

    A concurrent writer that would create a link takes ``FOR KEY SHARE`` on one of
    those rows (a user on a Level or subarea, a document on a folder, a grant or a
    conversation on the Area), so it waits for this transaction instead of racing
    the evaluation.
    """
    client = make_client(_PERMISSIONS)
    area = _create_area(client, "Para Bloquear")
    recorded_sql.clear()

    resp = client.delete(f"/areas/{area['id']}", headers=_BEARER)
    assert resp.status_code == 204, resp.text

    def _index(predicate: Any, what: str) -> int:
        for i, statement in enumerate(recorded_sql):
            if predicate(statement.upper()):
                return i
        raise AssertionError(f"no statement {what} in {recorded_sql!r}")

    def _lock_of(table: str) -> Any:
        return lambda s: s.startswith("SELECT") and f"FROM {table} " in s and "FOR UPDATE" in s

    locks = {
        table: _index(_lock_of(table.upper()), f"locking {table}")
        for table in ("areas", "area_levels", "subareas", "collections")
    }
    evaluation = _index(lambda s: "'USUARIO_ASIGNADO'" in s, "evaluating the axes")
    first_delete = _index(lambda s: s.startswith("DELETE"), "deleting")

    assert all(index < evaluation for index in locks.values()), (locks, evaluation)
    assert evaluation < first_delete, (evaluation, first_delete)
    assert sum("'USUARIO_ASIGNADO'" in s.upper() for s in recorded_sql) == 1, (
        "the axes MUST be evaluated in ONE query"
    )

    async def _privileges() -> dict[str, bool]:
        async with owner_engine.connect() as conn:
            return {
                table: bool(
                    (
                        await conn.execute(
                            sa.text("SELECT has_table_privilege(:r, :t, 'UPDATE')"),
                            {"r": _APP_USER, "t": table},
                        )
                    ).scalar_one()
                )
                for table in ("areas", "area_levels", "subareas", "collections")
            }

    assert asyncio.run(_privileges()) == dict.fromkeys(locks, True), (
        "FOR UPDATE needs the UPDATE privilege on every locked table"
    )


# ---------------------------------------------------------------------------
# Subareas without users, and the safety net (B4)
# ---------------------------------------------------------------------------


def test_delete_areas_deletes_its_subareas_without_users(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """Subareas are informative: without users they go with the Area. Before
    this change ANY subarea made the delete end in a 500 (``subareas`` has a
    foreign key to ``areas`` and the handler never deleted them)."""
    client = make_client(_PERMISSIONS)
    area = _create_area(client, "Con Subareas Vacias")
    for name in ("Infra", "Soporte"):
        _insert_subarea(owner_engine, org_id=seeded_org, area_id=area["id"], name=name)

    resp = client.delete(f"/areas/{area['id']}", headers=_BEARER)

    assert resp.status_code == 204, f"Expected 204, got {resp.status_code}: {resp.text}"
    params = {"a": area["id"]}
    assert _count(owner_engine, "SELECT COUNT(*) FROM subareas WHERE area_id = :a", params) == 0
    assert _count(owner_engine, "SELECT COUNT(*) FROM areas WHERE id = :a", params) == 0


def test_a_selection_entry_blocks_the_deletion_of_its_area_by_foreign_key(
    owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """spec conversation-persistence §Scenario: la FK compuesta impide borrar un área nombrada por una selección.

    Below the router, at the schema: whatever path deletes an Area -- the
    endpoint, a script, a future job -- the entry's FK
    ``conversation_scope_entries_area_id_org_id_fkey`` stops it, so no
    conversation can ever be left naming an Area that no longer exists. A BARE
    area (no folders, no Niveles) deliberately, so the only thing that can
    refuse the delete is the entry, and the constraint named in the error is
    unambiguous. Run as the owner (superuser): referential checks are not
    subject to RLS, so the conversation's owner does not matter.
    """
    area_id = str(uuid.uuid4())
    _owner_exec(
        owner_engine,
        seeded_org,
        "INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)",
        {"id": area_id, "o": seeded_org, "n": f"Bare {area_id[:8]}"},
    )
    conversation_id = str(uuid.uuid4())
    owner = f"any-owner-{uuid.uuid4()}"
    _owner_exec(
        owner_engine,
        seeded_org,
        "INSERT INTO conversations (id, org_id, owner_user_id, title, scope_kind) "
        "VALUES (:id, :o, :owner, 'Consulta', 'selection')",
        {"id": conversation_id, "o": seeded_org, "owner": owner},
    )
    _owner_exec(
        owner_engine,
        seeded_org,
        "INSERT INTO conversation_scope_entries "
        "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
        "VALUES (:id, :o, :owner, 0, :a, ARRAY['confidencial'])",
        {"id": conversation_id, "o": seeded_org, "owner": owner, "a": area_id},
    )

    with pytest.raises(IntegrityError) as excinfo:
        _owner_exec(owner_engine, seeded_org, "DELETE FROM areas WHERE id = :a", {"a": area_id})

    constraint = getattr(excinfo.value.orig, "constraint_name", None) or str(excinfo.value)
    assert "conversation_scope_entries_area_id_org_id_fkey" in constraint, (
        f"the delete MUST be refused BY THE ENTRY's area FK; got {constraint!r}"
    )
    assert _count(owner_engine, "SELECT COUNT(*) FROM areas WHERE id = :a", {"a": area_id}) == 1


def test_turn_provenance_does_not_block_area_deletion(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """spec §Scenario: un turno que cita una carpeta del Área no bloquea su borrado.

    Provenance (``conversation_messages.source_collection_ids``) is NOT an axis
    of the in-use table: it carries no FK, and a turn citing a collection that
    no longer exists is hidden for every reader (conversation-persistence
    §cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas). Counting it
    would make an Area undeletable FOREVER once anybody asked anything about
    it, because turns are never rewritten. The conversation is General -- no
    selection names the Area -- so the only link left is the provenance.

    After the 204 the turn survives with the dangling id, and the owner's next
    read shows it hidden: the deleted folder is in nobody's readable set.
    """
    client = make_client(_PERMISSIONS)
    area = _create_area(client, "Citada Por Un Turno")
    admin_sub = _caller_sub()
    folder = _folder(area, "confidencial")
    conversation_id = _insert_conversation(owner_engine, org_id=seeded_org, owner_user_id=admin_sub)
    _owner_exec(
        owner_engine,
        seeded_org,
        "INSERT INTO conversation_messages "
        "(id, org_id, owner_user_id, conversation_id, turn_index, question, answer, "
        "source_collection_ids) "
        "VALUES (:id, :o, :owner, :c, 0, 'a cited question', 'an answer', "
        "ARRAY[CAST(:folder AS uuid)])",
        {
            "id": str(uuid.uuid4()),
            "o": seeded_org,
            "owner": admin_sub,
            "c": conversation_id,
            "folder": folder,
        },
    )

    resp = client.delete(f"/areas/{area['id']}", headers=_BEARER)

    assert resp.status_code == 204, (
        f"a turn's provenance MUST NOT block the deletion of the Area it cites: {resp.text}"
    )
    assert _count(owner_engine, "SELECT COUNT(*) FROM areas WHERE id = :a", {"a": area["id"]}) == 0
    assert (
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM conversation_messages WHERE conversation_id = :c "
            "AND source_collection_ids = ARRAY[CAST(:f AS uuid)]",
            {"c": conversation_id, "f": folder},
        )
        == 1
    ), "the turn MUST survive untouched, still citing the deleted folder"

    detail = client.get(f"/conversations/{conversation_id}", headers=_BEARER)
    assert detail.status_code == 200, detail.text
    turns = detail.json()["turns"]
    assert [t["hidden"] for t in turns] == [True], (
        f"a turn citing a deleted folder MUST read as hidden: {turns!r}"
    )


def _axes_seen_by(write_app_engine_url: str, *, org_id: str, sub: str, area_id: str) -> Any:
    """Run the router's evaluation query as ``mobeats_app`` with the caller's GUCs."""
    from mobeats_kb.api.routers.areas import _AREA_IN_USE_SQL
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    claims = Claims(
        sub=sub, org_id=org_id, project_ids=(), roles={}, jti="jti-axes", exp=9_999_999_999
    )

    async def _run() -> Any:
        engine = create_async_engine(write_app_engine_url, poolclass=sa.pool.NullPool)
        try:
            async with engine.begin() as conn:
                await set_tenant_guc(conn, claims)
                return (await conn.execute(_AREA_IN_USE_SQL, {"area_id": area_id})).scalar_one()
        finally:
            await engine.dispose()

    return asyncio.run(_run())


@pytest.mark.parametrize("scope", ["folder", "area"])
def test_delete_areas_blocked_by_another_owners_conversation_via_the_foreign_key(
    make_client: Any,
    owner_engine: AsyncEngine,
    seeded_org: str,
    write_app_engine_url: str,
    scope: str,
) -> None:
    """Another user's conversation is invisible to the admin under RLS, so the
    evaluation misses it; the ``DELETE`` hits its foreign key
    (``conversation_scope_entries_area_id_org_id_fkey`` since ``a6b7c8d9e0f1``, whether the
    entry names the whole Area or one of its folders) and the safety net
    maps it BY NAME to ``conversaciones`` -- a 409, never a 500.

    The ``_axes_seen_by`` assertion is what makes this test about the safety net:
    if the evaluation saw the conversation, the 409 would come from axis 6 and
    the foreign-key path would stay untested.
    """
    client = make_client(_PERMISSIONS)
    area = _create_area(client, f"Con Conversacion Ajena {scope}")
    admin_sub = _caller_sub()
    conversation_id = _insert_conversation(
        owner_engine,
        org_id=seeded_org,
        owner_user_id=f"another-owner-{uuid.uuid4()}",
        collection_id=_folder(area) if scope == "folder" else None,
        area_id=area["id"] if scope == "area" else None,
    )

    seen = _axes_seen_by(write_app_engine_url, org_id=seeded_org, sub=admin_sub, area_id=area["id"])
    assert seen is None, f"the evaluation MUST NOT see another owner's conversation, got {seen}"

    resp = client.delete(f"/areas/{area['id']}", headers=_BEARER)

    _assert_blocked(resp, "conversaciones", owner_engine, area)
    assert "fkey" not in resp.text
    assert (
        _count(
            owner_engine, "SELECT COUNT(*) FROM conversations WHERE id = :c", {"c": conversation_id}
        )
        == 1
    )


_PROBE_TABLE = "area_delete_fk_probe"


@pytest.fixture
def fk_probe_table(owner_engine: AsyncEngine) -> Iterator[str]:
    """A table the evaluation knows nothing about, with a FK to ``areas``.

    Created and dropped as the owner, with no grant to ``mobeats_app``: the
    referential check runs with the referencing table's owner, so the probe is
    invisible to the axes and the ``DELETE`` still collides with it.
    """

    async def _ddl(sql: str) -> None:
        async with owner_engine.begin() as conn:
            await conn.execute(sa.text(sql))

    asyncio.run(
        _ddl(
            f"CREATE TABLE {_PROBE_TABLE} (id uuid PRIMARY KEY, org_id uuid NOT NULL, "
            "area_id uuid NOT NULL, FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id))"
        )
    )
    try:
        yield _PROBE_TABLE
    finally:
        asyncio.run(_ddl(f"DROP TABLE IF EXISTS {_PROBE_TABLE}"))


def test_delete_areas_maps_an_unknown_foreign_key_violation_to_en_uso(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str, fk_probe_table: str
) -> None:
    client = make_client(_PERMISSIONS)
    area = _create_area(client, "Con Referencia Desconocida")
    _owner_exec(
        owner_engine,
        seeded_org,
        f"INSERT INTO {fk_probe_table} (id, org_id, area_id) VALUES (:id, :o, :a)",  # noqa: S608
        {"id": str(uuid.uuid4()), "o": seeded_org, "a": area["id"]},
    )

    resp = client.delete(f"/areas/{area['id']}", headers=_BEARER)

    _assert_blocked(resp, "en_uso", owner_engine, area)
    body = resp.json()
    assert body["detail"] == "The area is linked to other data and cannot be deleted.", body
    assert fk_probe_table not in resp.text and "fkey" not in resp.text, resp.text
    # Nothing was deleted, including the Admin's grants (they go first in the
    # delete order, so a partial commit would show up here).
    assert (
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access WHERE area_id = :a AND subject_kind = 'admin'",
            {"a": area["id"]},
        )
        == 3
    )


# ---------------------------------------------------------------------------
# A real race against the row locks (RELIABILITY-004 of the 4R)
# ---------------------------------------------------------------------------


def _is_last_row_lock(statement: str) -> bool:
    """The folders lock, the last of the four. Matched WITHOUT ``FOR UPDATE`` on
    purpose: a mutant that drops the clause must still pause here, so that the
    writer NOT waiting is what fails the test, not a missed pause."""
    normalized = " ".join(statement.split()).upper()
    return normalized.startswith("SELECT ID FROM COLLECTIONS WHERE AREA_ID")


async def _race_a_level_assignment(
    *,
    write_app_engine_url: str,
    write_owner_url: str,
    org_id: str,
    user_id: str,
    level_id: str,
    release: threading.Event,
) -> tuple[bool, BaseException | None]:
    """Assign ``user_id`` to ``level_id`` as ``mobeats_app`` while the DELETE is
    paused holding its locks; report whether the writer WAITED on a lock, then
    release the DELETE and return how the writer ended.

    ``pg_stat_activity`` is read from an ``AUTOCOMMIT`` connection: inside a
    transaction its snapshot freezes at the first read, and the poll would keep
    seeing a stale state (that already cost a CI-only test once).
    """
    from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
    from mobeats_kb.ports.auth_port import Claims

    claims = Claims(
        sub=f"writer-{uuid.uuid4()}",
        org_id=org_id,
        project_ids=(),
        roles={},
        jti="jti-race",
        exp=9_999_999_999,
    )
    app_engine = create_async_engine(write_app_engine_url, poolclass=sa.pool.NullPool)
    monitor = create_async_engine(
        write_owner_url, poolclass=sa.pool.NullPool, isolation_level="AUTOCOMMIT"
    )
    writer_pid: list[int] = []

    async def _assign() -> None:
        async with app_engine.begin() as conn:
            await set_tenant_guc(conn, claims)
            await conn.execute(sa.text("SET LOCAL lock_timeout = '20s'"))
            pid = (await conn.execute(sa.text("SELECT pg_backend_pid()"))).scalar_one()
            writer_pid.append(pid)
            await conn.execute(
                sa.text("UPDATE users SET level_id = :lvl WHERE id = :u"),
                {"lvl": level_id, "u": user_id},
            )

    writer = asyncio.create_task(_assign())
    waited = False
    try:
        async with monitor.connect() as watch:
            for _ in range(200):  # ~10 s
                if writer.done():
                    break
                if writer_pid:
                    wait = (
                        await watch.execute(
                            sa.text("SELECT wait_event_type FROM pg_stat_activity WHERE pid = :p"),
                            {"p": writer_pid[0]},
                        )
                    ).scalar_one_or_none()
                    if wait == "Lock":
                        waited = True
                        break
                await asyncio.sleep(0.05)
    finally:
        release.set()
        outcome: BaseException | None = None
        try:
            await writer
        except Exception as exc:  # the writer's failure IS the result
            outcome = exc
        await app_engine.dispose()
        await monitor.dispose()
    return waited, outcome


@pytest.mark.parametrize("outcome", ["deleted", "in_use"])
def test_delete_areas_makes_a_concurrent_writer_wait_for_its_row_locks(
    make_client: Any,
    owner_engine: AsyncEngine,
    seeded_org: str,
    write_app_engine_url: str,
    write_owner_url: str,
    outcome: str,
) -> None:
    """The DELETE is paused right after its last ``FOR UPDATE`` (transaction
    open, locks held). A concurrent writer assigning a user to a Level of the
    Area -- whose foreign-key check takes ``FOR KEY SHARE`` on that Level --
    MUST be seen WAITING on a lock in ``pg_stat_activity``. Then the DELETE goes
    on:

    - ``deleted``: nothing else uses the Area, it commits (204), and the writer
      ends in a foreign-key violation: it never links a user to a Level that no
      longer exists.
    - ``in_use``: a soft-deleted document blocks it (409 ``documentos``), the
      transaction rolls back, and the writer's assignment goes through.

    Both sides run as ``mobeats_app`` under RLS. Removing the ``FOR UPDATE``
    MUST turn this red: the writer would not wait.
    """
    from mobeats_kb.infrastructure.persistence.postgres.integrity_errors import (
        sqlstate as _sqlstate,
    )

    client = make_client(_PERMISSIONS)
    area = _create_area(client, f"En Carrera {outcome}")
    level_id = area["levels"][0]["id"]
    user_id = _insert_user(owner_engine, org_id=seeded_org)
    if outcome == "in_use":
        _insert_source(
            owner_engine, org_id=seeded_org, collection_id=_folder(area), soft_deleted=True
        )

    paused = threading.Event()
    release = threading.Event()

    def _pause_after_the_last_lock(
        conn: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        del conn, cursor, parameters, context, executemany
        if _is_last_row_lock(statement):
            paused.set()
            release.wait(timeout=30)

    responses: list[Any] = []
    request = threading.Thread(
        target=lambda: responses.append(client.delete(f"/areas/{area['id']}", headers=_BEARER))
    )
    sa.event.listen(sa.engine.Engine, "after_cursor_execute", _pause_after_the_last_lock)
    try:
        request.start()
        assert paused.wait(timeout=30), "setup: the DELETE never reached its last row lock"
        waited, writer_error = asyncio.run(
            _race_a_level_assignment(
                write_app_engine_url=write_app_engine_url,
                write_owner_url=write_owner_url,
                org_id=seeded_org,
                user_id=user_id,
                level_id=level_id,
                release=release,
            )
        )
    finally:
        release.set()
        request.join(timeout=60)
        sa.event.remove(sa.engine.Engine, "after_cursor_execute", _pause_after_the_last_lock)

    assert waited, "the concurrent writer MUST wait on the DELETE's row lock"
    assert responses, "the DELETE request never finished"
    resp = responses[0]
    assigned = _count(
        owner_engine,
        "SELECT COUNT(*) FROM users WHERE id = :u AND level_id = :l",
        {"u": user_id, "l": level_id},
    )
    if outcome == "deleted":
        assert resp.status_code == 204, resp.text
        assert isinstance(writer_error, IntegrityError), writer_error
        assert _sqlstate(writer_error) == "23503", writer_error
        assert assigned == 0
        remaining = _count(
            owner_engine, "SELECT COUNT(*) FROM areas WHERE id = :a", {"a": area["id"]}
        )
        assert remaining == 0
    else:
        _assert_blocked(resp, "documentos", owner_engine, area)
        assert writer_error is None, writer_error
        assert assigned == 1


# ---------------------------------------------------------------------------
# lote-chico-rutas-y-errores, U2/U3 — a write that references the Area while
# DELETE /areas holds its row locks ends in 404, never 500 (nor a lying 409)
# ---------------------------------------------------------------------------

_CONFIGURE_ROLES = "configurar_roles_y_permisos"
_RACE_PERMISSIONS = (*_PERMISSIONS, _CONFIGURE_ROLES, _ws._MANAGE_SUBAREAS)


async def _saw_a_lock_wait(write_owner_url: str, statement_prefix: str) -> bool:
    """Poll until a backend running ``statement_prefix...`` is WAITING on a lock.

    ``AUTOCOMMIT`` for the same reason as ``_race_a_level_assignment``: inside a
    transaction ``pg_stat_activity`` is snapshotted once and the poll would
    keep reading a stale state.
    """
    monitor = create_async_engine(
        write_owner_url, poolclass=sa.pool.NullPool, isolation_level="AUTOCOMMIT"
    )
    try:
        async with monitor.connect() as watch:
            for _ in range(200):  # ~10 s
                waiting = (
                    await watch.execute(
                        sa.text(
                            "SELECT COUNT(*) FROM pg_stat_activity "
                            "WHERE wait_event_type = 'Lock' AND query LIKE :prefix"
                        ),
                        {"prefix": f"{statement_prefix}%"},
                    )
                ).scalar_one()
                if waiting:
                    return True
                await asyncio.sleep(0.05)
    finally:
        await monitor.dispose()
    return False


def _race_a_write_against_the_delete(
    client: Any,
    *,
    area_id: str,
    write_owner_url: str,
    method: str,
    path: str,
    body: dict[str, Any],
    statement_prefix: str,
) -> tuple[Any, Any, bool]:
    """Pause ``DELETE /areas/{area_id}`` holding its row locks, send the write,
    see it WAIT on those locks at its INSERT (its reads are plain MVCC reads, so
    it gets that far), then let the DELETE commit.

    Returns ``(delete_response, write_response, write_waited)``. Without the
    observed wait the test would not prove the race it names: the write could
    have simply run before or after the delete.
    """
    paused = threading.Event()
    release = threading.Event()

    def _pause_after_the_last_lock(
        conn: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        del conn, cursor, parameters, context, executemany
        if _is_last_row_lock(statement):
            paused.set()
            release.wait(timeout=30)

    deletes: list[Any] = []
    writes: list[Any] = []
    delete = threading.Thread(
        target=lambda: deletes.append(client.delete(f"/areas/{area_id}", headers=_BEARER))
    )
    write = threading.Thread(
        target=lambda: writes.append(client.request(method, path, json=body, headers=_BEARER))
    )
    sa.event.listen(sa.engine.Engine, "after_cursor_execute", _pause_after_the_last_lock)
    try:
        delete.start()
        assert paused.wait(timeout=30), "setup: the DELETE never reached its last row lock"
        write.start()
        waited = asyncio.run(_saw_a_lock_wait(write_owner_url, statement_prefix))
    finally:
        release.set()
        delete.join(timeout=60)
        write.join(timeout=60)
        sa.event.remove(sa.engine.Engine, "after_cursor_execute", _pause_after_the_last_lock)

    assert deletes and writes, "a request never finished"
    return deletes[0], writes[0], waited


def _assert_the_write_lost_the_race(
    delete_resp: Any, write_resp: Any, waited: bool, owner_engine: AsyncEngine, area_id: str
) -> None:
    assert waited, "the write MUST have waited on the DELETE's row locks (else no race)"
    assert delete_resp.status_code == 204, delete_resp.text
    assert write_resp.status_code == 404, f"{write_resp.status_code}: {write_resp.text}"
    assert write_resp.headers["content-type"].startswith("application/problem+json")
    assert "fkey" not in write_resp.text, "the constraint name never reaches the client"
    assert _count(owner_engine, "SELECT COUNT(*) FROM areas WHERE id = :a", {"a": area_id}) == 0


@pytest.mark.parametrize("side", ["target", "subject"])
def test_put_level_content_access_racing_an_area_delete_returns_404_not_500(
    make_client: Any, owner_engine: AsyncEngine, write_owner_url: str, side: str
) -> None:
    """spec api-endpoints §una-escritura-de-grants-en-carrera-con-el-borrado-del-area-es-404.

    ``target``: the deleted Area is the grant's TARGET
    (``level_area_access_area_id_org_id_fkey``). ``subject``: the deleted Area
    owns the Level that is the grant's SUBJECT
    (``level_area_access_subject_level_id_org_id_fkey``). Both names are the
    ones Postgres assigned, and only a real database proves that.
    """
    client = make_client(_RACE_PERMISSIONS)
    doomed = _create_area(client, f"Borrada En Carrera {side}")
    other = _create_area(client, f"Sobrevive {side}")
    subject, target = (other, doomed) if side == "target" else (doomed, other)

    delete_resp, write_resp, waited = _race_a_write_against_the_delete(
        client,
        area_id=doomed["id"],
        write_owner_url=write_owner_url,
        method="PUT",
        path=f"/areas/{subject['id']}/levels/1/content-access/{target['id']}/P",
        body={"granted": True},
        statement_prefix="INSERT INTO level_area_access",
    )

    _assert_the_write_lost_the_race(delete_resp, write_resp, waited, owner_engine, doomed["id"])


def test_put_admin_content_access_racing_an_area_delete_returns_404_not_500(
    make_client: Any, owner_engine: AsyncEngine, write_owner_url: str
) -> None:
    """Same race, Admin subject. The seeded Admin grant is revoked first: with
    it present the INSERT's ``ON CONFLICT DO NOTHING`` would skip the foreign
    key check and there would be no race to observe."""
    client = make_client(_RACE_PERMISSIONS)
    doomed = _create_area(client, "Borrada En Carrera Admin")
    revoke = client.put(
        f"/admin/content-access/{doomed['id']}/P", json={"granted": False}, headers=_BEARER
    )
    assert revoke.status_code == 200, f"setup: {revoke.text}"

    delete_resp, write_resp, waited = _race_a_write_against_the_delete(
        client,
        area_id=doomed["id"],
        write_owner_url=write_owner_url,
        method="PUT",
        path=f"/admin/content-access/{doomed['id']}/P",
        body={"granted": True},
        statement_prefix="INSERT INTO level_area_access",
    )

    _assert_the_write_lost_the_race(delete_resp, write_resp, waited, owner_engine, doomed["id"])


def test_put_level_platform_permissions_racing_an_area_delete_returns_404_not_500(
    make_client: Any, owner_engine: AsyncEngine, write_owner_url: str
) -> None:
    """Sibling write, ``platform_permission_grants_subject_level_id_org_id_fkey``.
    One key is disabled first so the racing PUT really INSERTs (the other four
    rows exist and ``ON CONFLICT DO NOTHING`` would skip their check)."""
    client = make_client(_RACE_PERMISSIONS)
    doomed = _create_area(client, "Borrada En Carrera Plataforma")
    keys = (
        "crear_proyectos",
        "compartir_conversaciones",
        "gestionar_fuentes_propias",
        "marcar_no_relevante",
        "ver_consumo",
    )
    setup = client.put(
        f"/areas/{doomed['id']}/levels/1/platform-permissions",
        json={**dict.fromkeys(keys, True), "crear_proyectos": False},
        headers=_BEARER,
    )
    assert setup.status_code == 200, f"setup: {setup.text}"

    delete_resp, write_resp, waited = _race_a_write_against_the_delete(
        client,
        area_id=doomed["id"],
        write_owner_url=write_owner_url,
        method="PUT",
        path=f"/areas/{doomed['id']}/levels/1/platform-permissions",
        body=dict.fromkeys(keys, True),
        statement_prefix="INSERT INTO platform_permission_grants",
    )

    _assert_the_write_lost_the_race(delete_resp, write_resp, waited, owner_engine, doomed["id"])


def test_create_subarea_racing_an_area_delete_returns_404_not_409(
    make_client: Any, owner_engine: AsyncEngine, write_owner_url: str
) -> None:
    """spec api-endpoints §subareas-crud-sin-impacto-de-acceso. Before this change
    the blanket ``except IntegrityError`` answered 409 "a subarea with this name
    already exists" for ``subareas_area_id_org_id_fkey``: a lie."""
    client = make_client(_RACE_PERMISSIONS)
    doomed = _create_area(client, "Borrada En Carrera Subarea")

    delete_resp, write_resp, waited = _race_a_write_against_the_delete(
        client,
        area_id=doomed["id"],
        write_owner_url=write_owner_url,
        method="POST",
        path=f"/areas/{doomed['id']}/subareas",
        body={"name": "Nueva"},
        statement_prefix="INSERT INTO subareas",
    )

    _assert_the_write_lost_the_race(delete_resp, write_resp, waited, owner_engine, doomed["id"])
