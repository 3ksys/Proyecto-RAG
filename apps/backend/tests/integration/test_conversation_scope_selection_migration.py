"""Integration tests: migration ``a6b7c8d9e0f1`` (consulta-multi-area-coleccion) — data half.

Migration under test:
  ``20261002_0001_a6b7c8d9e0f1_conversation_scope_selection.py``

Spec: conversation-persistence
  §la-migracion-conserva-el-significado-de-cada-conversacion-legacy
  §el-downgrade-se-niega-ante-alcances-no-representables
Design: D6 (backfill of the legacy turn provenance), D7 (child table), "Migración / rollout".

WHY A MODULE OF ITS OWN
-----------------------
Every test here moves the schema BELOW this migration, seeds the OLD shape
(``conversations.scope_kind``/``area_id``, no provenance column) and moves it
back up — and the backfill test asserts the migration's LOGGED COUNTS, which are
counts over the whole table. Both need a database whose entire conversation
population the test controls. ``test_conversations_migration.py`` shares one
module database with a fixture that seeds rows other tests then count, so the
two would couple through state; here every test starts from an empty table set
and leaves ``head`` behind it. The catalogue half (columns, RLS, grants, FKs)
lives with its siblings in ``test_conversations_migration.py`` and
``test_conversation_persistence_rls.py``.

THE LOG IS READ OFF THE SUBPROCESS, NOT OFF ``caplog``
-----------------------------------------------------
``alembic`` runs as a subprocess exactly like an operator runs it, so the counts
are asserted on what the real root handler of ``alembic.ini`` wrote to stderr.
``caplog`` installs its own handler and would keep passing after a ``.info`` →
``.debug`` mutation that leaves the operator blind (repo gotcha, 2026-09-02).

THESE TESTS DO NOT RUN WITHOUT DOCKER, AND THAT IS THE POINT OF THE GATE
-----------------------------------------------------------------------
Read the result as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_conversation_scope_selection_migration.py

reporting ``N passed / 0 skipped``, or do not read it as a result at all.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from alembic.script import ScriptDirectory
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.value_objects.access import Sensitivity
from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry
from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
    PostgresConversationRepository,
)
from mobeats_kb.ports.identity_port import AccessProfile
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

_BACKEND_DIR = Path(__file__).resolve().parents[2]

#: The revision under test and the EXPLICIT revision below it. Downgrades target
#: the explicit id, never ``-1`` (``§reversibilidad-...-a-revision-explicita``).
_REVISION = "a6b7c8d9e0f1"
_DOWN_REVISION = "f5a6b7c8d9e0"

#: Where a REFUSED or lock-timed-out downgrade leaves the stamp: the chain's head,
#: not ``_REVISION``. The run starts at head and is ONE transaction, so a failure
#: anywhere rolls back every step it took on the way down -- including revisions
#: stacked on top of ``_REVISION`` (``b7c8d9e0f1a2``, answer feedback). Comparing
#: against a hardcoded ``_REVISION`` went red the moment the first migration
#: landed on top, pointing at nothing actually broken.
_HEAD_REVISION = ScriptDirectory(
    str(_BACKEND_DIR / "src" / "mobeats_kb" / "infrastructure" / "persistence" / "postgres")
).get_current_head()

#: The phrase the refusal must contain — authored by the migration, so it cannot
#: be produced by an incidental database error (same device as
#: ``test_collections_rename_downgrade_guard``).
_REFUSAL_MARKER = "REFUSING TO DOWNGRADE"

#: The runbook the refusal sends the operator to (RESILIENCE-001, option B). It
#: is asserted to EXIST, so a moved or deleted runbook breaks this test instead
#: of leaving the refusal pointing at nothing.
_RUNBOOK = "docs/setup/consulta-multi-area-coleccion-deploy-runbook.md"
_REPO_ROOT = Path(__file__).resolve().parents[4]

#: The counts line the upgrade logs (design D6). Parsed, not substring-matched:
#: a bare ``"2"`` is a substring of half the timestamps in an Alembic log.
_COUNTS_LINE = re.compile(
    r"conversation_messages\.source_collection_ids backfilled: "
    r"visible=(\d+) no_citations=(\d+) hidden_uncertain=(\d+)"
)

ORG_C = str(uuid.uuid4())
ORG_D = str(uuid.uuid4())
OWNER_C = "auth0|scope-selection-migration-c"
OWNER_D = "auth0|scope-selection-migration-d"


# ---------------------------------------------------------------------------
# Fixtures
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
def owner_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.owner_url()


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture
async def owner_conn(owner_engine_url: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture(autouse=True)
async def clean_slate(owner_engine_url: str) -> AsyncIterator[None]:
    """Every test owns the whole conversation population and restores ``head`` afterwards."""
    _require_alembic_ok(_run_alembic("upgrade", "head", owner_engine_url), "upgrade head (setup)")
    await _truncate_everything(owner_engine_url)
    yield
    _require_alembic_ok(
        _run_alembic("upgrade", "head", owner_engine_url), "upgrade head (teardown)"
    )
    await _truncate_everything(owner_engine_url)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run_alembic(
    verb: str, target: str, database_url: str, *, timeout: float = 180
) -> subprocess.CompletedProcess[str]:
    """Run ``alembic <verb> <target>`` the way production does (a subprocess)."""
    return subprocess.run(  # noqa: S603, ASYNC221
        [sys.executable, "-m", "alembic", verb, target],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _require_alembic_ok(result: subprocess.CompletedProcess[str], label: str) -> None:
    if result.returncode != 0:
        pytest.fail(f"alembic {label} failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}")


async def _truncate_everything(url: str) -> None:
    """Empty every table the tests seed, at whatever revision the database is on.

    ``CASCADE`` reaches ``conversation_scope_entries`` through its foreign keys
    when the table exists, and naming it would make the setup itself fail on a
    revision that predates it.
    """
    engine = create_async_engine(url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text(
                "TRUNCATE conversation_messages, conversations, "
                "sources, collections, areas, orgs RESTART IDENTITY CASCADE"
            )
        )
    await engine.dispose()


async def _current_revision(conn: AsyncConnection) -> str:
    return str(
        (await conn.execute(sa.text("SELECT version_num FROM alembic_version"))).scalar_one()
    )


async def _seed_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"),
        {"id": org_id, "n": f"scope-selection org {org_id[:8]}"},
    )


async def _seed_area(conn: AsyncConnection, org_id: str, name: str) -> str:
    area_id = str(uuid.uuid4())
    await conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": area_id, "org": org_id, "n": name},
    )
    return area_id


async def _seed_folder(
    conn: AsyncConnection, org_id: str, area_id: str, sensitivity: Sensitivity
) -> str:
    collection_id = str(uuid.uuid4())
    await conn.execute(
        sa.text(
            "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
            "VALUES (:id, :org, :n, :area, :s)"
        ),
        {
            "id": collection_id,
            "org": org_id,
            "n": f"folder {sensitivity.value} {collection_id[:8]}",
            "area": area_id,
            "s": sensitivity.value,
        },
    )
    return collection_id


async def _seed_source(
    conn: AsyncConnection,
    org_id: str,
    collection_id: str,
    source_url: str,
    *,
    deleted: bool = False,
) -> str:
    source_id = str(uuid.uuid4())
    await conn.execute(
        sa.text(
            "INSERT INTO sources (id, org_id, collection_id, name, source_type, source_url, "
            "status, deleted_at) VALUES (:id, :org, :col, :n, 'manual', :url, 'completed', "
            "CASE WHEN :deleted THEN now() ELSE NULL END)"
        ),
        {
            "id": source_id,
            "org": org_id,
            "col": collection_id,
            "n": f"source {source_id[:8]}",
            "url": source_url,
            "deleted": deleted,
        },
    )
    return source_id


async def _seed_legacy_conversation(
    conn: AsyncConnection,
    org_id: str,
    owner_user_id: str,
    *,
    area_id: str | None,
    title: str,
) -> str:
    """A conversation in the PRE-migration shape: ``('area', A)`` or ``('general', NULL)``."""
    conversation_id = str(uuid.uuid4())
    await conn.execute(
        sa.text(
            "INSERT INTO conversations (id, org_id, owner_user_id, title, scope_kind, area_id) "
            "VALUES (:id, :org, :owner, :title, :kind, :area)"
        ),
        {
            "id": conversation_id,
            "org": org_id,
            "owner": owner_user_id,
            "title": title,
            "kind": "area" if area_id is not None else "general",
            "area": area_id,
        },
    )
    return conversation_id


async def _seed_turn(
    conn: AsyncConnection,
    org_id: str,
    owner_user_id: str,
    conversation_id: str,
    turn_index: int,
    sources: list[dict[str, object]],
) -> str:
    message_id = str(uuid.uuid4())
    await conn.execute(
        sa.text(
            "INSERT INTO conversation_messages "
            "(id, org_id, owner_user_id, conversation_id, turn_index, question, answer, sources) "
            "VALUES (:id, :org, :owner, :conv, :idx, :q, 'an answer', CAST(:sources AS jsonb))"
        ),
        {
            "id": message_id,
            "org": org_id,
            "owner": owner_user_id,
            "conv": conversation_id,
            "idx": turn_index,
            "q": f"legacy question {turn_index}",
            "sources": json.dumps(sources),
        },
    )
    return message_id


async def _seed_entry(
    conn: AsyncConnection,
    org_id: str,
    owner_user_id: str,
    conversation_id: str,
    position: int,
    area_id: str,
    sensitivities: list[str] | None,
) -> None:
    await conn.execute(
        sa.text(
            "INSERT INTO conversation_scope_entries "
            "(conversation_id, org_id, owner_user_id, position, area_id, sensitivities) "
            "VALUES (:conv, :org, :owner, :pos, :area, CAST(:sens AS text[]))"
        ),
        {
            "conv": conversation_id,
            "org": org_id,
            "owner": owner_user_id,
            "pos": position,
            "area": area_id,
            "sens": sensitivities,
        },
    )


async def _seed_selection_conversation(
    conn: AsyncConnection,
    org_id: str,
    owner_user_id: str,
    entries: list[tuple[str, list[str] | None]],
    title: str,
) -> str:
    """A conversation in the POST-migration shape, at ``head``."""
    conversation_id = str(uuid.uuid4())
    await conn.execute(
        sa.text(
            "INSERT INTO conversations (id, org_id, owner_user_id, title, scope_kind) "
            "VALUES (:id, :org, :owner, :title, :kind)"
        ),
        {
            "id": conversation_id,
            "org": org_id,
            "owner": owner_user_id,
            "title": title,
            "kind": "selection" if entries else "general",
        },
    )
    for position, (area_id, sensitivities) in enumerate(entries):
        await _seed_entry(
            conn, org_id, owner_user_id, conversation_id, position, area_id, sensitivities
        )
    return conversation_id


async def _entries_of(
    conn: AsyncConnection, conversation_id: str
) -> list[tuple[int, str, list[str] | None]]:
    rows = (
        await conn.execute(
            sa.text(
                "SELECT position, area_id::text, sensitivities FROM conversation_scope_entries "
                "WHERE conversation_id = :c ORDER BY position"
            ),
            {"c": conversation_id},
        )
    ).fetchall()
    return [(int(r[0]), str(r[1]), (list(r[2]) if r[2] is not None else None)) for r in rows]


async def _scope_kind_of(conn: AsyncConnection, conversation_id: str) -> str:
    return str(
        (
            await conn.execute(
                sa.text("SELECT scope_kind FROM conversations WHERE id = :c"),
                {"c": conversation_id},
            )
        ).scalar_one()
    )


def _legacy_resolution(profile: AccessProfile, *, area_id: str | None) -> frozenset[str]:
    """What a PRE-migration conversation resolved to (``rbac.py`` before B1).

    ``('area', A)`` -> the collections of A the profile grants (absent key = none);
    ``('general', NULL)`` -> the profile's whole readable set. Written out here
    because the domain no longer has an ``area`` kind to ask.
    """
    if area_id is None:
        return frozenset(profile.collection_ids)
    return frozenset(profile.area_collection_ids.get(area_id, ()))


def _scope_from_rows(
    kind: str, entries: list[tuple[int, str, list[str] | None]]
) -> ConversationScope:
    if kind == "general":
        return ConversationScope.general()
    return ConversationScope.selection(
        ScopeEntry(
            area_id=area_id,
            sensitivities=frozenset(sens) if sens is not None else None,  # type: ignore[arg-type]
        )
        for _, area_id, sens in entries
    )


# ---------------------------------------------------------------------------
# 2.1 — legacy conversations keep their meaning
# ---------------------------------------------------------------------------


async def test_migration_keeps_the_resolved_collections_of_every_legacy_conversation(
    owner_conn: AsyncConnection, owner_engine_url: str
) -> None:
    """Spec §Scenario: una conversación legacy de área resuelve las mismas colecciones.

    Two organizations, each with an ``area`` conversation on Tecnología and a
    General one, and a profile with ``(Tecnología, P)`` and ``(Marketing, C)``.
    The migration runs WITHOUT any GUC, so a posture bug (RLS filtering the
    migration role) would show up as the second org's rows left unconverted —
    which is why the rows live in two orgs and not one.
    """
    _require_alembic_ok(_run_alembic("downgrade", _DOWN_REVISION, owner_engine_url), "downgrade")

    seeded: list[tuple[str, str, str | None, AccessProfile]] = []
    for org_id, owner in ((ORG_C, OWNER_C), (ORG_D, OWNER_D)):
        await _seed_org(owner_conn, org_id)
        tec = await _seed_area(owner_conn, org_id, "Tecnología")
        mkt = await _seed_area(owner_conn, org_id, "Marketing")
        tec_p = await _seed_folder(owner_conn, org_id, tec, Sensitivity.PUBLICO_INTERNO)
        await _seed_folder(owner_conn, org_id, tec, Sensitivity.CONFIDENCIAL)
        mkt_c = await _seed_folder(owner_conn, org_id, mkt, Sensitivity.CONFIDENCIAL)
        profile = AccessProfile(
            collection_ids=tuple(sorted((tec_p, mkt_c))),
            area_collection_ids={tec: (tec_p,), mkt: (mkt_c,)},
            folder_collection_ids={
                (tec, Sensitivity.PUBLICO_INTERNO): (tec_p,),
                (mkt, Sensitivity.CONFIDENCIAL): (mkt_c,),
            },
        )
        area_conv = await _seed_legacy_conversation(
            owner_conn, org_id, owner, area_id=tec, title="legacy area"
        )
        general_conv = await _seed_legacy_conversation(
            owner_conn, org_id, owner, area_id=None, title="legacy general"
        )
        seeded.append((area_conv, org_id, tec, profile))
        seeded.append((general_conv, org_id, None, profile))
    await owner_conn.commit()

    before = {conv: _legacy_resolution(profile, area_id=area) for conv, _, area, profile in seeded}

    _require_alembic_ok(_run_alembic("upgrade", "head", owner_engine_url), "upgrade head")

    rbac = RbacService()
    for conv, _org, area, profile in seeded:
        kind = await _scope_kind_of(owner_conn, conv)
        entries = await _entries_of(owner_conn, conv)
        if area is None:
            assert (kind, entries) == ("general", []), (
                f"a legacy General conversation MUST stay General with zero entries; got "
                f"{kind!r} with {entries!r}"
            )
        else:
            assert (kind, entries) == ("selection", [(0, area, None)]), (
                f"a legacy area conversation MUST become ONE whole-area entry at position 0; "
                f"got {kind!r} with {entries!r}"
            )
        after = rbac.reauthorize_persisted_scope(
            profile=profile, scope=_scope_from_rows(kind, entries)
        )
        assert frozenset(after.collection_ids) == before[conv], (
            f"conversation {conv} resolved {sorted(before[conv])} before the migration and "
            f"{sorted(after.collection_ids)} after it — its meaning changed (P2)"
        )
        # Non-vacuity: an empty set on both sides would compare equal for free.
        assert before[conv], "precondition: every seeded conversation resolves something"


async def test_a_legacy_area_conversation_reads_as_one_whole_area_entry(
    owner_conn: AsyncConnection, owner_engine_url: str, app_engine_url: str
) -> None:
    """Spec §la-migracion-conserva-el-significado: the SHIPPED read path sees ``[A:toda]``.

    Read through ``PostgresConversationRepository.find_own`` as ``mobeats_app``
    under each owner's own GUCs, so the entry table's RLS and GRANT are on the
    path, in two organizations. ``updated_at`` is asserted unchanged: the
    migration rewrites ``scope_kind`` with an ``UPDATE``, and the table's
    ``BEFORE UPDATE`` trigger would otherwise move EVERY legacy area conversation
    to the top of its owner's activity list on deploy day.
    """
    _require_alembic_ok(_run_alembic("downgrade", _DOWN_REVISION, owner_engine_url), "downgrade")

    seeded: list[tuple[str, str, str, str]] = []
    for org_id, owner in ((ORG_C, OWNER_C), (ORG_D, OWNER_D)):
        await _seed_org(owner_conn, org_id)
        area = await _seed_area(owner_conn, org_id, "Tecnología")
        conv = await _seed_legacy_conversation(
            owner_conn, org_id, owner, area_id=area, title="legacy area"
        )
        await owner_conn.execute(
            sa.text(
                "UPDATE conversations SET updated_at = now() - interval '3 days' WHERE id = :c"
            ),
            {"c": conv},
        )
        seeded.append((conv, org_id, owner, area))
    await owner_conn.commit()
    stamps_before = {
        conv: (
            await owner_conn.execute(
                sa.text("SELECT updated_at FROM conversations WHERE id = :c"), {"c": conv}
            )
        ).scalar_one()
        for conv, _, _, _ in seeded
    }
    await owner_conn.commit()

    _require_alembic_ok(_run_alembic("upgrade", "head", owner_engine_url), "upgrade head")

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        for conv, org_id, owner, area in seeded:
            async with engine.begin() as app_conn:
                await app_conn.execute(
                    sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
                )
                await app_conn.execute(
                    sa.text("SELECT set_config('app.current_user_id', :u, true)"), {"u": owner}
                )
                ref = await PostgresConversationRepository(app_conn).find_own(conv)
            assert ref is not None, f"the owner could not read their own migrated row {conv}"
            assert ref.scope == ConversationScope.selection(
                (ScopeEntry(area_id=area, sensitivities=None),)
            ), f"expected [{area}:toda] for {conv}; got {ref.scope!r}"
    finally:
        await engine.dispose()

    for conv, _, _, _ in seeded:
        stamp_after = (
            await owner_conn.execute(
                sa.text("SELECT updated_at FROM conversations WHERE id = :c"), {"c": conv}
            )
        ).scalar_one()
        assert stamp_after == stamps_before[conv], (
            f"the migration moved updated_at of {conv} from {stamps_before[conv]} to "
            f"{stamp_after}: the BEFORE UPDATE trigger fired and re-ordered the history"
        )


# ---------------------------------------------------------------------------
# 2.3 — the provenance backfill (Q2, design D6)
# ---------------------------------------------------------------------------


async def test_migration_backfills_legacy_turn_provenance_with_the_q2_rule(
    owner_conn: AsyncConnection, owner_engine_url: str
) -> None:
    """Spec §Scenario: el backfill resuelve una fuente única y deja NULL lo incierto.

    Four legacy turns, in order: no citations; a ``source_url`` in exactly one
    live collection; a ``source_url`` whose only source is soft-deleted; a
    ``source_url`` present in two collections. Plus a DECOY: the "unique" url
    also exists in ANOTHER organization's collection, which MUST NOT count —
    the match is scoped to the turn's own org, or the unique turn would read as
    ambiguous (or, worse, resolve to a foreign collection).
    """
    _require_alembic_ok(_run_alembic("downgrade", _DOWN_REVISION, owner_engine_url), "downgrade")

    await _seed_org(owner_conn, ORG_C)
    await _seed_org(owner_conn, ORG_D)
    area = await _seed_area(owner_conn, ORG_C, "Marketing")
    folder_r = await _seed_folder(owner_conn, ORG_C, area, Sensitivity.RESTRINGIDO)
    folder_c = await _seed_folder(owner_conn, ORG_C, area, Sensitivity.CONFIDENCIAL)
    foreign_area = await _seed_area(owner_conn, ORG_D, "Marketing")
    foreign_folder = await _seed_folder(owner_conn, ORG_D, foreign_area, Sensitivity.RESTRINGIDO)

    await _seed_source(owner_conn, ORG_C, folder_r, "drive://unique")
    await _seed_source(owner_conn, ORG_D, foreign_folder, "drive://unique")
    await _seed_source(owner_conn, ORG_C, folder_r, "drive://deleted", deleted=True)
    await _seed_source(owner_conn, ORG_C, folder_r, "drive://twice")
    await _seed_source(owner_conn, ORG_C, folder_c, "drive://twice")

    conv = await _seed_legacy_conversation(
        owner_conn, ORG_C, OWNER_C, area_id=None, title="legacy provenance"
    )
    turns = [
        await _seed_turn(owner_conn, ORG_C, OWNER_C, conv, 0, []),
        await _seed_turn(
            owner_conn,
            ORG_C,
            OWNER_C,
            conv,
            1,
            [
                {"source_url": "drive://unique", "chunk_index": 0},
                {"source_url": "drive://unique", "chunk_index": 3},
            ],
        ),
        await _seed_turn(
            owner_conn,
            ORG_C,
            OWNER_C,
            conv,
            2,
            [{"source_url": "drive://deleted", "chunk_index": 0}],
        ),
        await _seed_turn(
            owner_conn, ORG_C, OWNER_C, conv, 3, [{"source_url": "drive://twice", "chunk_index": 1}]
        ),
    ]
    await owner_conn.commit()

    up = _run_alembic("upgrade", "head", owner_engine_url)
    _require_alembic_ok(up, "upgrade head")

    values = []
    for message_id in turns:
        raw = (
            await owner_conn.execute(
                sa.text(
                    "SELECT source_collection_ids::text[] FROM conversation_messages WHERE id = :m"
                ),
                {"m": message_id},
            )
        ).scalar_one()
        values.append(raw)
    assert values == [[], [folder_r], None, None], (
        "expected '{}' (no citations), the one live collection, NULL (deleted source) and NULL "
        f"(source in two collections), in that order; got {values!r}"
    )

    combined = f"{up.stdout}\n{up.stderr}"
    match = _COUNTS_LINE.search(combined)
    assert match is not None, (
        "the upgrade MUST log the backfill counts through the real alembic logger "
        f"(pattern {_COUNTS_LINE.pattern!r}).\nSTDOUT:\n{up.stdout}\nSTDERR:\n{up.stderr}"
    )
    visible, no_citations, hidden = (int(g) for g in match.groups())
    assert (visible, no_citations, hidden) == (1, 1, 2), (
        f"the log MUST report 2 visible-or-without-citations (1 + 1) and 2 hidden as uncertain; "
        f"got visible={visible} no_citations={no_citations} hidden_uncertain={hidden}"
    )


async def test_deleting_a_source_after_the_migration_does_not_hide_a_backfilled_turn(
    owner_conn: AsyncConnection, owner_engine_url: str
) -> None:
    """Spec §Scenario: borrar la fuente después de migrar no oculta el turno legacy.

    The backfill freezes source → collection ON MIGRATION DAY: soft-deleting the
    cited source afterwards leaves the turn's provenance ``{Marketing/R}``
    untouched, so a reader holding ``(Marketing, R)`` still satisfies the D8
    visibility predicate (``source_collection_ids <@ readable``), and a reader
    who loses that folder does not. Since unit 2.7 the predicate evaluated here
    is the SHIPPED one: ``_LIST_TURNS_SQL``, the detail page
    ``GET /conversations/{id}`` reads, reporting ``hidden`` for the reader's
    readable set — not a copy of it that could drift from the endpoint.
    """
    _require_alembic_ok(_run_alembic("downgrade", _DOWN_REVISION, owner_engine_url), "downgrade")

    await _seed_org(owner_conn, ORG_C)
    area = await _seed_area(owner_conn, ORG_C, "Marketing")
    folder_r = await _seed_folder(owner_conn, ORG_C, area, Sensitivity.RESTRINGIDO)
    source_id = await _seed_source(owner_conn, ORG_C, folder_r, "drive://later-deleted")
    conv = await _seed_legacy_conversation(
        owner_conn, ORG_C, OWNER_C, area_id=area, title="legacy, source deleted later"
    )
    message_id = await _seed_turn(
        owner_conn,
        ORG_C,
        OWNER_C,
        conv,
        0,
        [{"source_url": "drive://later-deleted", "chunk_index": 0}],
    )
    await owner_conn.commit()

    _require_alembic_ok(_run_alembic("upgrade", "head", owner_engine_url), "upgrade head")

    await owner_conn.execute(
        sa.text("UPDATE sources SET deleted_at = now() WHERE id = :s"), {"s": source_id}
    )
    await owner_conn.commit()

    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _LIST_TURNS_SQL,
    )

    async def _visible(readable: list[str]) -> bool:
        rows = (
            await owner_conn.execute(
                _LIST_TURNS_SQL,
                {"conversation_id": conv, "limit": 10, "before": None, "readable": readable},
            )
        ).fetchall()
        (row,) = (r for r in rows if str(r.id) == message_id)
        return not row.hidden

    with_grant = await _visible([folder_r])
    assert with_grant is True, (
        "soft-deleting the cited source AFTER the migration hid the backfilled turn from a "
        "reader who still holds (Marketing, R): the provenance was re-derived, not frozen"
    )
    without_grant = await _visible([])
    assert without_grant is False, "a reader who lost (Marketing, R) MUST NOT see the turn"


# ---------------------------------------------------------------------------
# 2.4 — the downgrade refuses what the old schema cannot represent
# ---------------------------------------------------------------------------


async def _assert_refused_and_untouched(
    owner_conn: AsyncConnection,
    result: subprocess.CompletedProcess[str],
    conversation_id: str,
    entries_before: list[tuple[int, str, list[str] | None]],
) -> None:
    combined = f"{result.stdout}\n{result.stderr}"
    assert result.returncode != 0, (
        "the downgrade MUST refuse an unrepresentable scope; it exited 0.\n"
        f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    assert _REFUSAL_MARKER in combined, (
        f"the refusal MUST be authored by the migration (marker {_REFUSAL_MARKER!r}), not an "
        f"incidental database error.\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    assert "1 conversation" in combined, (
        "the refusal MUST name HOW MANY conversations are in the way.\n"
        f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    assert _RUNBOOK in combined, (
        f"the refusal MUST send the operator to the runbook {_RUNBOOK!r}.\n"
        f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    assert (_REPO_ROOT / _RUNBOOK).is_file(), f"the refusal points at a missing {_RUNBOOK}"
    assert await _current_revision(owner_conn) == _HEAD_REVISION, (
        "a refused downgrade moved the schema anyway"
    )
    assert await _entries_of(owner_conn, conversation_id) == entries_before, (
        "a refused downgrade altered the entries it refused to represent"
    )
    assert await _scope_kind_of(owner_conn, conversation_id) == "selection"


async def test_downgrade_refuses_a_conversation_with_several_entries(
    owner_conn: AsyncConnection, owner_engine_url: str
) -> None:
    """Spec §Scenario: el downgrade se niega con una selección de varias entradas.

    A General conversation rides along on purpose: the count in the message
    MUST be the unrepresentable ones (1), not every conversation (2).
    """
    await _seed_org(owner_conn, ORG_C)
    a1 = await _seed_area(owner_conn, ORG_C, "A1")
    a2 = await _seed_area(owner_conn, ORG_C, "A2")
    conv = await _seed_selection_conversation(
        owner_conn, ORG_C, OWNER_C, [(a1, None), (a2, None)], "two whole areas"
    )
    await _seed_selection_conversation(owner_conn, ORG_C, OWNER_C, [], "general rides along")
    await owner_conn.commit()
    entries_before = await _entries_of(owner_conn, conv)
    await owner_conn.commit()

    result = _run_alembic("downgrade", _DOWN_REVISION, owner_engine_url)

    await _assert_refused_and_untouched(owner_conn, result, conv, entries_before)
    assert "several entries" in f"{result.stdout}\n{result.stderr}", (
        "the refusal MUST name the cause"
    )


async def test_downgrade_refuses_a_conversation_with_explicit_folders(
    owner_conn: AsyncConnection, owner_engine_url: str
) -> None:
    """Spec §Scenario: el downgrade se niega con carpetas explícitas (``[A1:{C}]``)."""
    await _seed_org(owner_conn, ORG_C)
    a1 = await _seed_area(owner_conn, ORG_C, "A1")
    conv = await _seed_selection_conversation(
        owner_conn, ORG_C, OWNER_C, [(a1, ["confidencial"])], "explicit folder"
    )
    await owner_conn.commit()
    entries_before = await _entries_of(owner_conn, conv)
    await owner_conn.commit()

    result = _run_alembic("downgrade", _DOWN_REVISION, owner_engine_url)

    await _assert_refused_and_untouched(owner_conn, result, conv, entries_before)
    assert "explicit folders" in f"{result.stdout}\n{result.stderr}", (
        "the refusal MUST name the cause"
    )


async def test_downgrade_rebuilds_the_single_area_pair_when_every_scope_is_representable(
    owner_conn: AsyncConnection, owner_engine_url: str
) -> None:
    """Spec §Scenario: con todo representable, el downgrade reconstruye el par.

    The positive control that keeps the guard honest: a guard that ALWAYS
    refused would pass both refusal tests and leave the chain with no recovery
    path. Then ``upgrade head`` again and the scopes come back as they were.
    """
    await _seed_org(owner_conn, ORG_C)
    a1 = await _seed_area(owner_conn, ORG_C, "A1")
    area_conv = await _seed_selection_conversation(
        owner_conn, ORG_C, OWNER_C, [(a1, None)], "one whole area"
    )
    general_conv = await _seed_selection_conversation(owner_conn, ORG_C, OWNER_C, [], "general")
    await owner_conn.commit()

    _require_alembic_ok(_run_alembic("downgrade", _DOWN_REVISION, owner_engine_url), "downgrade")
    assert await _current_revision(owner_conn) == _DOWN_REVISION

    rows = {
        str(r[0]): (r[1], r[2], r[3])
        for r in (
            await owner_conn.execute(
                sa.text(
                    "SELECT id::text, scope_kind, area_id::text, collection_id FROM conversations"
                )
            )
        ).fetchall()
    }
    assert rows[area_conv] == ("area", a1, None), f"got {rows[area_conv]!r}"
    assert rows[general_conv] == ("general", None, None), f"got {rows[general_conv]!r}"
    nullable = (
        await owner_conn.execute(
            sa.text(
                "SELECT is_nullable FROM information_schema.columns "
                "WHERE table_name = 'conversations' AND column_name = 'collection_id'"
            )
        )
    ).scalar_one()
    assert nullable == "YES", "conversations.collection_id MUST come back nullable"
    gone = (
        await owner_conn.execute(
            sa.text("SELECT to_regclass('conversation_scope_entries') IS NULL")
        )
    ).scalar_one()
    assert gone, "the downgrade MUST drop conversation_scope_entries"
    await owner_conn.commit()

    _require_alembic_ok(_run_alembic("upgrade", "head", owner_engine_url), "re-upgrade head")
    assert await _entries_of(owner_conn, area_conv) == [(0, a1, None)]
    assert await _scope_kind_of(owner_conn, area_conv) == "selection"
    assert await _entries_of(owner_conn, general_conv) == []
    assert await _scope_kind_of(owner_conn, general_conv) == "general"


# ---------------------------------------------------------------------------
# RESILIENCE-001 (option B) — the ACCESS EXCLUSIVE steps fail FAST behind a lock
# ---------------------------------------------------------------------------
#
# Both directions take ACCESS EXCLUSIVE on ``areas`` (``NO FORCE`` inside
# ``_without_rls``), and a lock request that WAITS also blocks every request
# queued behind it — so one long ``/query`` transaction that merely READ
# ``areas`` would turn the migration into a growing outage of the whole API.
# ``lock_timeout`` bounds that wait; the single transaction makes the failure a
# clean, total rollback. The holder below is that ``/query``: an open
# transaction with a plain ``SELECT`` on ``areas`` (ACCESS SHARE).

#: How long a run may take before "fail fast" is a lie: the migration's own
#: bound (``_LOCK_TIMEOUT`` there) plus the subprocess start-up, and far below
#: what an unbounded wait takes.
_FAIL_FAST_BUDGET_S = 40.0

#: The subprocess timeout for these two tests: an unbounded wait (no
#: ``lock_timeout``) is reported as a failed assertion, not as a hung suite.
_HUNG_AFTER_S = 60.0

#: The ``FORCE`` flags a rolled-back run MUST leave as they were.
_FORCE_FLAGS_SQL = sa.text(
    "SELECT relname, relforcerowsecurity FROM pg_class WHERE relkind = 'r' "
    "AND relname = ANY(:tables) ORDER BY relname"
)
_FORCE_TABLES = ["areas", "collections", "conversation_messages", "conversations", "sources"]


async def _hold_areas_like_a_long_query(url: str) -> tuple[Any, AsyncConnection]:
    """Open a transaction that has READ ``areas`` and stays open (ACCESS SHARE)."""
    engine = create_async_engine(url, poolclass=sa.pool.NullPool)
    holder = await engine.connect()
    await holder.execute(sa.text("SELECT count(*) FROM areas"))
    return engine, holder


async def _release(engine: Any, holder: AsyncConnection) -> None:
    await holder.rollback()
    await holder.close()
    await engine.dispose()


def _run_alembic_against_a_lock(
    verb: str, target: str, url: str
) -> tuple[subprocess.CompletedProcess[str], float]:
    started = time.monotonic()
    try:
        result = _run_alembic(verb, target, url, timeout=_HUNG_AFTER_S)
    except subprocess.TimeoutExpired:
        pytest.fail(
            f"alembic {verb} {target} WAITED {_HUNG_AFTER_S:.0f}s behind a lock on areas "
            "instead of failing fast: no lock_timeout bounds the ACCESS EXCLUSIVE steps"
        )
    return result, time.monotonic() - started


def _assert_failed_on_the_lock_timeout(
    result: subprocess.CompletedProcess[str], elapsed: float, label: str
) -> None:
    combined = f"{result.stdout}\n{result.stderr}"
    assert result.returncode != 0, (
        f"{label} MUST fail while a transaction holds areas; it exited 0.\n"
        f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    assert "lock timeout" in combined.lower(), (
        f"{label} MUST fail on the lock_timeout, not on something else.\n"
        f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    assert elapsed < _FAIL_FAST_BUDGET_S, f"{label} took {elapsed:.1f}s: that is not failing fast"


async def _force_flags(conn: AsyncConnection) -> list[tuple[str, bool]]:
    rows = (await conn.execute(_FORCE_FLAGS_SQL, {"tables": _FORCE_TABLES})).fetchall()
    return [(str(r[0]), bool(r[1])) for r in rows]


async def _column_exists(conn: AsyncConnection, table: str, column: str) -> bool:
    return bool(
        (
            await conn.execute(
                sa.text(
                    "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
                    "WHERE table_name = :t AND column_name = :c)"
                ),
                {"t": table, "c": column},
            )
        ).scalar_one()
    )


async def test_upgrade_fails_fast_behind_a_lock_on_areas_and_leaves_the_schema_untouched(
    owner_conn: AsyncConnection, owner_engine_url: str
) -> None:
    """RESILIENCE-001: a blocked upgrade fails on the lock_timeout and rolls back whole."""
    _require_alembic_ok(_run_alembic("downgrade", _DOWN_REVISION, owner_engine_url), "downgrade")
    await _seed_org(owner_conn, ORG_C)
    a1 = await _seed_area(owner_conn, ORG_C, "A1")
    legacy = await _seed_legacy_conversation(
        owner_conn, ORG_C, OWNER_C, area_id=a1, title="legacy area"
    )
    await owner_conn.commit()
    flags_before = await _force_flags(owner_conn)
    await owner_conn.commit()

    engine, holder = await _hold_areas_like_a_long_query(owner_engine_url)
    try:
        result, elapsed = _run_alembic_against_a_lock("upgrade", _REVISION, owner_engine_url)
    finally:
        await _release(engine, holder)

    _assert_failed_on_the_lock_timeout(result, elapsed, "the upgrade")
    assert await _current_revision(owner_conn) == _DOWN_REVISION
    assert (
        await owner_conn.execute(sa.text("SELECT to_regclass('conversation_scope_entries')"))
    ).scalar_one() is None, "a failed upgrade left conversation_scope_entries behind"
    assert not await _column_exists(owner_conn, "conversation_messages", "source_collection_ids")
    assert await _column_exists(owner_conn, "conversations", "area_id"), (
        "a failed upgrade dropped conversations.area_id"
    )
    row = (
        await owner_conn.execute(
            sa.text("SELECT scope_kind, area_id::text FROM conversations WHERE id = :c"),
            {"c": legacy},
        )
    ).one()
    assert tuple(row) == ("area", a1), f"the legacy row changed: {tuple(row)!r}"
    assert await _force_flags(owner_conn) == flags_before, "FORCE flags were not restored"
    await owner_conn.commit()

    # Positive control: with the lock gone the same upgrade goes through.
    _require_alembic_ok(_run_alembic("upgrade", _REVISION, owner_engine_url), "upgrade (no lock)")
    assert await _entries_of(owner_conn, legacy) == [(0, a1, None)]


async def test_downgrade_fails_fast_behind_a_lock_on_areas_and_leaves_the_schema_untouched(
    owner_conn: AsyncConnection, owner_engine_url: str
) -> None:
    """RESILIENCE-001: the downgrade is bounded the same way, and the failure is NOT a refusal."""
    await _seed_org(owner_conn, ORG_C)
    a1 = await _seed_area(owner_conn, ORG_C, "A1")
    conv = await _seed_selection_conversation(
        owner_conn, ORG_C, OWNER_C, [(a1, None)], "one whole area"
    )
    await owner_conn.commit()
    flags_before = await _force_flags(owner_conn)
    await owner_conn.commit()

    engine, holder = await _hold_areas_like_a_long_query(owner_engine_url)
    try:
        result, elapsed = _run_alembic_against_a_lock("downgrade", _DOWN_REVISION, owner_engine_url)
    finally:
        await _release(engine, holder)

    _assert_failed_on_the_lock_timeout(result, elapsed, "the downgrade")
    assert _REFUSAL_MARKER not in f"{result.stdout}\n{result.stderr}", (
        "every scope here is representable: the failure MUST be the lock, not the refusal"
    )
    assert await _current_revision(owner_conn) == _HEAD_REVISION
    assert await _entries_of(owner_conn, conv) == [(0, a1, None)]
    assert await _scope_kind_of(owner_conn, conv) == "selection"
    assert await _column_exists(owner_conn, "conversation_messages", "source_collection_ids")
    assert await _force_flags(owner_conn) == flags_before, "FORCE flags were not restored"
    await owner_conn.commit()
