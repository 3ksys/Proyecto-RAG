"""Integration tests: SQLASourceRepository.insert under RLS (deuda #1 / B3 refactor).

Justifies extracting the raw ``INSERT INTO sources`` out of the API router
(api/routers/sources.py) into a proper ``SourceRepositoryPort`` + SQLAlchemy
adapter, mirroring the worker's ``SQLAChunkRepository`` pattern.

Contract under test (same invariant as ChunkRepositoryPort):
  - The repo runs inside an ALREADY-OPEN transaction with the tenant GUC ALREADY
    set by the caller. The repo NEVER opens its own transaction nor sets the GUC.
  - insert() persists a new Source row with status='queued'; created_at is
    DB-generated (default now()).
  - The insert is subject to RLS: a row created under GUC=org-A is invisible to
    GUC=org-B, and an insert with NO GUC is rejected by the policy WITH CHECK.

Molde: test_chunks_persistence_rls.py (testcontainers Postgres:16 + alembic).
Strict TDD: this test is written FIRST (RED — SQLASourceRepository does not exist
yet), then the port + adapter + router refactor make it GREEN.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.domain.entities.source import Source
from mobeats_kb.domain.value_objects.enums import SourceType
from mobeats_kb.domain.value_objects.ids import CollectionId, OrgId, SourceId
from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import (
    SQLAChunkRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.source_repository import (
    SQLASourceRepository,
)
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"  # pgvector binaries required (B4 migration uses vector type)
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    """Provide Postgres, run alembic upgrade head, seed org-A/org-B + project-A.

    Postgres comes from a testcontainer locally, or from ``KB_TEST_POSTGRES_HOST``
    when CI provides one (the K8s-executor runner has no Docker daemon). The name
    is kept as ``pg_container`` so the consuming fixtures below read unchanged.
    """
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        owner_url = endpoint.owner_url()
        run_alembic_upgrade(owner_url)
        asyncio.run(_seed_tenants(owner_url))
        yield endpoint


@pytest.fixture(scope="module")
def proj_a_id() -> str:
    """Stable project id (org-A) seeded once for the module."""
    return _PROJECT_A_ID


_PROJECT_A_ID = str(uuid.uuid4())


async def _seed_tenants(owner_url: str) -> None:
    """Seed org-A, org-B and project-A (org-A) so source FKs resolve."""
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": ORG_A, "n": "Org A"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": _PROJECT_A_ID, "org": ORG_A, "n": "Project A"},
            )
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_B}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": ORG_B, "n": "Org B"},
            )
    finally:
        await engine.dispose()


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture(scope="module")
def owner_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.owner_url()


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Async connection as mobeats_app (no BYPASSRLS), NullPool."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


def _make_source(
    org_id: str,
    project_id: str,
    *,
    source_id: str | None = None,
    storage_key: str | None = None,
    name: str = "Repo Test Source",
) -> Source:
    """Build a manual Source domain entity for the repo to persist."""
    return Source(
        id=SourceId(source_id or str(uuid.uuid4())),
        org_id=OrgId(org_id),
        project_id=CollectionId(project_id),
        name=name,
        source_type=SourceType.MANUAL,
        config={"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"},
        created_at=datetime.now(UTC),
        storage_key=storage_key,
    )


# ============================================================================
# insert() persists a queued source under the caller's GUC
# ============================================================================


async def test_insert_persists_source_with_queued_status(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """repo.insert() inside the caller's txn+GUC writes a status='queued' row.

    Verifies the repo maps the domain entity to the right columns: name,
    source_type, config (jsonb), status='queued', and a DB-generated created_at.
    """
    source = _make_source(ORG_A, proj_a_id)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        repo = SQLASourceRepository(app_conn)
        await repo.insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        row = (
            await app_conn.execute(
                sa.text(
                    "SELECT org_id, collection_id, name, source_type, config, status, "
                    "created_at FROM sources WHERE id = :id"
                ),
                {"id": str(source.id.value)},
            )
        ).fetchone()

    assert row is not None, "insert() did not persist the source row"
    m = row._mapping
    assert str(m["org_id"]) == ORG_A
    assert str(m["collection_id"]) == proj_a_id
    assert m["name"] == "Repo Test Source"
    assert m["source_type"] == "manual"
    assert m["status"] == "queued", f"new source must be 'queued', got {m['status']!r}"
    assert m["created_at"] is not None, "created_at must be DB-generated"
    # config is opaque jsonb — round-trips the discriminated-union dump
    cfg = m["config"] if isinstance(m["config"], dict) else json.loads(m["config"])
    assert cfg["type"] == "manual"
    assert cfg["filename"] == "a.pdf"


async def test_insert_persists_storage_key(app_conn: AsyncConnection, proj_a_id: str) -> None:
    """repo.insert() persists a non-NULL storage_key (design.md D1/I-2).

    The upload endpoint (a later change) builds storage_key from
    ``{org_id}/{source_id}/{sanitized filename}`` and passes it on the Source
    entity; the repo must write it into the ``sources.storage_key`` column
    added by the ``d5e6f7a8b9c0`` migration.
    """
    key = f"{ORG_A}/some-source-id/a.pdf"
    source = _make_source(ORG_A, proj_a_id, storage_key=key)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        row = (
            await app_conn.execute(
                sa.text("SELECT storage_key FROM sources WHERE id = :id"),
                {"id": str(source.id.value)},
            )
        ).fetchone()

    assert row is not None, "insert() did not persist the source row"
    assert row._mapping["storage_key"] == key, (
        f"Expected storage_key={key!r}, got {row._mapping['storage_key']!r}"
    )


async def test_insert_persists_null_storage_key_for_json_sources(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """The 4 legacy JSON source types keep passing no storage_key (backward compat).

    ``storage_key`` is declared ``str | None = None`` as the LAST field on the
    frozen Source dataclass (design.md D1/MF-02) so every existing construction
    site — including this one, unchanged above — still builds a valid entity.
    """
    source = _make_source(ORG_A, proj_a_id)  # no storage_key kwarg — defaults to None
    assert source.storage_key is None

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        row = (
            await app_conn.execute(
                sa.text("SELECT storage_key FROM sources WHERE id = :id"),
                {"id": str(source.id.value)},
            )
        ).fetchone()

    assert row is not None, "insert() did not persist the source row"
    assert row._mapping["storage_key"] is None


async def test_insert_isolated_by_rls(app_conn: AsyncConnection, proj_a_id: str) -> None:
    """A source inserted under GUC=org-A is invisible under GUC=org-B (RLS)."""
    source = _make_source(ORG_A, proj_a_id)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    # org-B must NOT see org-A's source
    async with app_conn.begin():
        await _set_org(app_conn, ORG_B)
        count_b = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM sources WHERE id = :id"),
                {"id": str(source.id.value)},
            )
        ).scalar_one()
    assert count_b == 0, "RLS violation: org-B can see org-A's source"

    # org-A sees its own source
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        count_a = (
            await app_conn.execute(
                sa.text("SELECT count(*) FROM sources WHERE id = :id"),
                {"id": str(source.id.value)},
            )
        ).scalar_one()
    assert count_a == 1, "org-A must see its own source"


async def test_insert_without_guc_is_rejected_by_policy(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """insert() with NO tenant GUC set is rejected by the RLS WITH CHECK.

    Proves the repo does NOT set the GUC itself — it relies on the caller. The
    policy NULLIF(...)::uuid is NULL with no GUC, so the WITH CHECK fails.
    """
    source = _make_source(ORG_A, proj_a_id)
    with pytest.raises(Exception) as excinfo:  # noqa: PT011 - RLS WITH CHECK violation
        async with app_conn.begin():
            # NOTE: deliberately NOT calling _set_org — no GUC.
            await SQLASourceRepository(app_conn).insert(source)
    msg = str(excinfo.value).lower()
    assert any(token in msg for token in ("row-level security", "policy", "row level security")), (
        f"Expected RLS WITH CHECK violation without GUC, got: {msg}"
    )


# ============================================================================
# soft_delete() — web-source-upload-and-delete, design.md D6/9.6
# ============================================================================


async def test_soft_delete_returns_ref_and_sets_deleted_at(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """soft_delete() returns storage_key/source_type and sets deleted_at (D6)."""
    key = f"{ORG_A}/some-source-id/report.pdf"
    source = _make_source(ORG_A, proj_a_id, storage_key=key)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        ref = await SQLASourceRepository(app_conn).soft_delete(str(source.id.value), proj_a_id)

    assert ref is not None
    assert ref.storage_key == key
    assert ref.source_type == "manual"

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        row = (
            await app_conn.execute(
                sa.text("SELECT deleted_at FROM sources WHERE id = :id"),
                {"id": str(source.id.value)},
            )
        ).fetchone()
    assert row is not None and row._mapping["deleted_at"] is not None


async def test_soft_delete_with_uppercase_alias_returns_row_derived_canonical_id(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """RES-1 (design.md D10) — ``ref.id`` is ROW-DERIVED, not an echo of the
    caller's string.

    asyncpg normalizes UUID text CLIENT-SIDE (it accepts upper-case hex with no
    hyphens) before the value ever reaches Postgres, so a non-canonical alias
    still matches the row. This is exactly why the fix-delta validator found
    that an ENDPOINT-level test cannot discriminate between ``ref.id`` and a
    value the caller merely re-canonicalized locally: ``str(uuid.UUID(x))`` and
    Postgres ``id::text`` are byte-identical whenever the row matches. Only a
    repository-level assertion — reading the RETURNING column of the exact
    statement that matched the row — proves the id came FROM the row.

    It fails if ``id::text`` is ever dropped from ``_SOFT_DELETE_SQL``'s
    RETURNING (positional mapping shifts ``ref.id`` to ``storage_key``) and it
    fails if the repository ever echoed the caller-supplied alias back instead
    of reading column 0 of the actual row.
    """
    source = _make_source(ORG_A, proj_a_id)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    canonical_id = str(source.id.value)
    alias = canonical_id.replace("-", "").upper()  # 32-char upper hex, no hyphens
    assert alias != canonical_id, "the alias must actually be non-canonical to prove anything"

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        ref = await SQLASourceRepository(app_conn).soft_delete(alias, proj_a_id)

    assert ref is not None
    assert ref.id == canonical_id, (
        f"Expected the ROW's canonical id {canonical_id!r}, got {ref.id!r} — "
        "ref.id must be read back from RETURNING id::text, never echoed from "
        "the caller-supplied alias."
    )


async def test_soft_delete_is_idempotent_preserves_timestamp(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """Repeat soft_delete() returns the SAME ref and does NOT move deleted_at (D6).

    Deliberately NO ``AND deleted_at IS NULL`` guard: COALESCE(deleted_at, now())
    is a no-op on a row that already has a timestamp — the rejected alternative
    (empty RETURNING -> 404 on the second call) is recorded in design.md and
    must not be reintroduced.
    """
    source = _make_source(ORG_A, proj_a_id)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        first = await SQLASourceRepository(app_conn).soft_delete(str(source.id.value), proj_a_id)
    assert first is not None

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        first_deleted_at = (
            await app_conn.execute(
                sa.text("SELECT deleted_at FROM sources WHERE id = :id"),
                {"id": str(source.id.value)},
            )
        ).scalar_one()

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        second = await SQLASourceRepository(app_conn).soft_delete(str(source.id.value), proj_a_id)
    assert second is not None, "repeat soft_delete() must still return a ref, not None (idempotent)"

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        second_deleted_at = (
            await app_conn.execute(
                sa.text("SELECT deleted_at FROM sources WHERE id = :id"),
                {"id": str(source.id.value)},
            )
        ).scalar_one()

    assert second_deleted_at == first_deleted_at, (
        "repeat soft_delete() must preserve the ORIGINAL deleted_at timestamp"
    )


async def test_soft_delete_returns_none_for_wrong_project(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """soft_delete() with the WRONG project_id returns None (defense in depth)."""
    source = _make_source(ORG_A, proj_a_id)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        ref = await SQLASourceRepository(app_conn).soft_delete(
            str(source.id.value), str(uuid.uuid4())
        )
    assert ref is None


async def test_soft_delete_returns_none_for_another_tenant_rls(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """soft_delete() under org-B's GUC cannot touch org-A's source (RLS)."""
    source = _make_source(ORG_A, proj_a_id)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_B)
        ref = await SQLASourceRepository(app_conn).soft_delete(str(source.id.value), proj_a_id)
    assert ref is None, "RLS violation: org-B could soft-delete org-A's source"


async def test_soft_delete_returns_legacy_filename_when_storage_key_is_null(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """MF-01: legacy_filename comes from config->>'filename' when storage_key IS NULL.

    There is NO ``sources.filename`` column — legacy rows (created before this
    change, or via the untouched JSON route) never got a storage_key, so DELETE
    must derive its fallback key from the opaque config jsonb.
    """
    source = _make_source(ORG_A, proj_a_id)  # storage_key defaults to None
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        ref = await SQLASourceRepository(app_conn).soft_delete(str(source.id.value), proj_a_id)

    assert ref is not None
    assert ref.storage_key is None
    assert ref.legacy_filename == "a.pdf", (
        f"legacy_filename must come from config->>'filename', got {ref.legacy_filename!r}"
    )


# ============================================================================
# find_active_by_name() — source-duplicate-detection, design.md D1/D2, I-DUP-3
# ============================================================================


async def test_duplicate_lookup_trims_and_lowercases_before_matching(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """The lookup matches after trimming spaces and ignoring case (design.md D1).

    A genuinely different name must NOT match — the normalization must not be
    overbroad.

    Uses a UNIQUE name (not the shared `_make_source` default) — this module's
    other tests share ``proj_a_id`` and freely insert "Repo Test Source" rows
    that never get cleaned up, and a name-scoped lookup (unlike an id-scoped
    one) would otherwise pick up an unrelated row from a different test.
    """
    unique_name = f"Dup Lookup Trim {uuid.uuid4().hex[:8]}"
    source = _make_source(ORG_A, proj_a_id, name=unique_name)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        ref = await SQLASourceRepository(app_conn).find_active_by_name(
            proj_a_id, f"  {unique_name.upper()}  "
        )
    assert ref is not None, "trim+case-insensitive match must be found"
    assert ref.id == str(source.id.value)
    assert ref.name == unique_name, "ref.name is the STORED byte-exact name"
    assert ref.source_type == "manual"
    assert ref.status == "queued"

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        miss = await SQLASourceRepository(app_conn).find_active_by_name(
            proj_a_id, "Completely Different Name"
        )
    assert miss is None, "a genuinely different name must not be reported as a duplicate"


async def test_duplicate_lookup_trims_tabs_and_newlines_not_only_ascii_spaces(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """SEV-NORMALIZATION-DIVERGENCE: the trim MUST cover tab/CR/LF, not just
    ASCII spaces (design.md D1's I-DUP-5 sells the invariant as structural).

    WHY THIS TEST EXISTS. `btrim(x)` with NO second argument strips ASCII
    SPACES ONLY. `String.prototype.trim()` (the client pre-check in
    `CreateSourceForm.tsx`) and Python's `str.strip()` both strip tab, CR, LF
    and more. So before this was fixed, `"Informe\\t"` collided in the client
    pre-check and did NOT collide server-side — three normalizations for one
    comparison, while comments in four separate files asserted there was one.

    THE USER-FACING DEFECT that made this severe rather than cosmetic: a
    trailing tab is ordinary spreadsheet/console copy-paste. The client
    pre-check would find a local "match", open the conflict dialog and RETURN
    BEFORE either mutation fired — so no server round trip ever corrected it.
    The user was blocked from creating a source the server would have accepted,
    with no way to discover why.

    Tab, CR and LF are each asserted separately: a fix that handled only `\\t`
    would leave the other two diverging from the client's `trim()`.
    """
    unique_name = f"Dup Lookup Whitespace {uuid.uuid4().hex[:8]}"
    source = _make_source(ORG_A, proj_a_id, name=unique_name)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    for label, padded in (
        ("tab", f"\t{unique_name}\t"),
        ("newline", f"\n{unique_name}\n"),
        ("carriage return", f"\r{unique_name}\r"),
        ("mixed whitespace", f" \t\r\n{unique_name}\n\r\t "),
    ):
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            ref = await SQLASourceRepository(app_conn).find_active_by_name(proj_a_id, padded)
        assert ref is not None, (
            f"a name padded with {label} must be recognized as the SAME name — "
            f"the client's trim() strips it, so a server that does not diverges "
            f"from the client pre-check and blocks the user on a name the "
            f"server would otherwise accept (SEV-NORMALIZATION-DIVERGENCE)"
        )
        assert ref.id == str(source.id.value)

    # The normalization must not become OVERBROAD in the process: interior
    # whitespace is part of the name and must still distinguish two names.
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        interior = await SQLASourceRepository(app_conn).find_active_by_name(
            proj_a_id, unique_name.replace(" ", "\t", 1)
        )
    assert interior is None, (
        "trimming is an EDGE operation — replacing an interior space with a tab "
        "makes it a genuinely different name and must not match"
    )


async def test_duplicate_lookup_trims_unicode_whitespace_like_the_client_trim(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """FIXD-2: the trim set must cover the UNICODE whitespace that `trim()` strips.

    WHY THIS TEST EXISTS. The previous fix extended the SQL trim set to
    `" \\t\\r\\n\\v\\f"` and three comments then claimed "whitespace parity is
    exact". It was not: `String.prototype.trim()` (the client pre-check) and
    Python's `str.strip()` BOTH strip U+00A0 NBSP and the other Unicode space
    separators, while an ASCII-only `btrim` set strips NONE of them. Proven by
    execution before this test was written:

        node -e "'Informe\\u00A0'.trim()"     -> "Informe"
        python -c "'Informe\\u00a0'.strip()"  -> 'Informe'

    So `"Informe\\u00A0"` matched in the browser and NOT here — the SAME
    user-facing defect the tab/CR/LF test above describes, on a character that
    is a ROUTINE paste artifact from Word, Excel and web pages, not an exotic
    code point. And because the client pre-check returns before either mutation
    fires, no server round trip ever corrected it.

    Each separator is asserted individually: a fix that only added NBSP would
    leave the rest of the U+2000..U+200A block diverging from `trim()`.
    """
    unique_name = f"Dup Lookup Unicode WS {uuid.uuid4().hex[:8]}"
    source = _make_source(ORG_A, proj_a_id, name=unique_name)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    # Escapes, NOT literal characters: several of these are invisible in an
    # editor and U+2028/U+2029 are line terminators that tooling may rewrite.
    for label, pad in (
        ("U+00A0 no-break space", "\u00a0"),
        ("U+1680 ogham space mark", "\u1680"),
        ("U+2000 en quad", "\u2000"),
        ("U+2003 em space", "\u2003"),
        ("U+2009 thin space", "\u2009"),
        ("U+200A hair space", "\u200a"),
        ("U+2028 line separator", "\u2028"),
        ("U+2029 paragraph separator", "\u2029"),
        ("U+202F narrow no-break space", "\u202f"),
        ("U+205F medium mathematical space", "\u205f"),
        ("U+3000 ideographic space", "\u3000"),
    ):
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            ref = await SQLASourceRepository(app_conn).find_active_by_name(
                proj_a_id, f"{pad}{unique_name}{pad}"
            )
        assert ref is not None, (
            f"a name padded with {label} must be recognized as the SAME name — "
            f"both the client's trim() and Python's strip() remove it, so a "
            f"server that does not diverges from the client pre-check and blocks "
            f"the user on a name the server would otherwise accept (FIXD-2)"
        )
        assert ref.id == str(source.id.value)

    # Same overbroadness guard as the ASCII test: trimming is an EDGE operation.
    # An interior NBSP makes it a genuinely different name.
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        interior = await SQLASourceRepository(app_conn).find_active_by_name(
            proj_a_id, unique_name.replace(" ", "\u00a0", 1)
        )
    assert interior is None, (
        "replacing an INTERIOR space with a no-break space makes it a different "
        "name and must not match — the trim set must not leak into the middle"
    )


async def test_soft_deleted_source_does_not_count_as_duplicate(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """A source with `deleted_at IS NOT NULL` must never be reported as a duplicate."""
    source = _make_source(ORG_A, proj_a_id, name=f"Dup Lookup Deleted {uuid.uuid4().hex[:8]}")
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)
        await SQLASourceRepository(app_conn).soft_delete(str(source.id.value), proj_a_id)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        ref = await SQLASourceRepository(app_conn).find_active_by_name(proj_a_id, source.name)
    assert ref is None, "a soft-deleted source must not count as a duplicate"


async def test_duplicate_lookup_query_never_selects_config_column(
    app_conn: AsyncConnection, proj_a_id: str, app_engine_url: str
) -> None:
    """The SELECT issued by find_active_by_name() never references `config` (I-DUP-3).

    `config` can hold `api_key` for an `openproject` source (PRD §11.3; ver el
    docstring de `_LIST_SOURCES_SQL` en `api/routers/sources.py`) —
    this proves the actual SQL text executed never touches that column, not
    merely that the returned dataclass happens to omit it.
    """
    from sqlalchemy import event

    secret_source = Source(
        id=SourceId(str(uuid.uuid4())),
        org_id=OrgId(ORG_A),
        project_id=CollectionId(proj_a_id),
        name=f"Secret OpenProject Source {uuid.uuid4().hex[:8]}",
        source_type=SourceType.OPENPROJECT,
        config={
            "type": "openproject",
            "project_identifier": "proj-x",
            "api_url": "https://openproject.example.com",
            "api_key": "super-secret-token",
        },
        created_at=datetime.now(UTC),
    )
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(secret_source)

    captured: list[str] = []
    capture_engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)

    @event.listens_for(capture_engine.sync_engine, "before_cursor_execute")
    def _capture_sql(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
        captured.append(statement)

    try:
        async with capture_engine.connect() as capture_conn:
            async with capture_conn.begin():
                await _set_org(capture_conn, ORG_A)
                ref = await SQLASourceRepository(capture_conn).find_active_by_name(
                    proj_a_id, secret_source.name
                )
    finally:
        await capture_engine.dispose()

    assert ref is not None
    assert not hasattr(ref, "config"), "ActiveSourceRef must not carry a config field at all"

    select_statements = [s for s in captured if "sources" in s.lower() and "select" in s.lower()]
    assert select_statements, "expected at least one SELECT against sources to be captured"
    assert not any("config" in s.lower() for s in select_statements), (
        f"find_active_by_name() must NEVER select the config column, captured: {select_statements!r}"
    )


async def test_duplicate_lookup_orders_by_created_at_then_id_when_multiple_matches(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """Multiple active matches: ORDER BY created_at ASC, id ASC LIMIT 1 (design.md D2).

    There is NO unique constraint on `(project_id, name)` (accepted limitation,
    rule 7) — duplicate rows already exist without this change. The lookup must
    still return a DETERMINISTIC row, or the row a caller detects a conflict
    against could differ from the row they later confirm resolving.
    """
    unique_name = f"Dup Lookup Order {uuid.uuid4().hex[:8]}"
    earlier = _make_source(ORG_A, proj_a_id, name=unique_name)
    later = _make_source(ORG_A, proj_a_id, name=unique_name)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(earlier)
        await SQLASourceRepository(app_conn).insert(later)
        # Force KNOWN, distinct created_at values — DB-generated now() could
        # tie under CI load, and the ordering guarantee (not wall-clock
        # timing) is what's under test.
        await app_conn.execute(
            sa.text("UPDATE sources SET created_at = :ts WHERE id = :id"),
            {"ts": datetime(2024, 1, 1, tzinfo=UTC), "id": str(earlier.id.value)},
        )
        await app_conn.execute(
            sa.text("UPDATE sources SET created_at = :ts WHERE id = :id"),
            {"ts": datetime(2024, 1, 2, tzinfo=UTC), "id": str(later.id.value)},
        )

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        ref = await SQLASourceRepository(app_conn).find_active_by_name(proj_a_id, earlier.name)
    assert ref is not None
    assert ref.id == str(earlier.id.value), (
        "must return the row with the EARLIEST created_at, not an arbitrary match"
    )

    # Tie-break: equal created_at -> lowest id ASC wins.
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await app_conn.execute(
            sa.text("UPDATE sources SET created_at = :ts WHERE id = ANY(:ids)"),
            {
                "ts": datetime(2024, 1, 1, tzinfo=UTC),
                "ids": [str(earlier.id.value), str(later.id.value)],
            },
        )
    expected_id = min(str(earlier.id.value), str(later.id.value))
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        ref2 = await SQLASourceRepository(app_conn).find_active_by_name(proj_a_id, earlier.name)
    assert ref2 is not None
    assert ref2.id == expected_id, "equal created_at must tie-break on id ASC"


# ============================================================================
# repoint_manual_payload() — source-duplicate-detection, design.md D7/D8, I-DUP-1
# ============================================================================


async def test_repoint_manual_payload_updates_storage_key_config_and_status(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """A successful repoint UPDATEs storage_key/config/status and returns id::text.

    design.md D8: this is the ONLY router-owned write to `sources` on the
    overwrite path — it must never touch `chunks` or `sources.version`
    (I-DUP-1), which this test proves by construction (the SQL under test has
    no such side effect) rather than by a negative assertion.
    """
    old_key = f"{ORG_A}/some-source-id/old.pdf"
    source = _make_source(
        ORG_A, proj_a_id, storage_key=old_key, name=f"Repoint Success {uuid.uuid4().hex[:8]}"
    )
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)
        # Simulate a prior failed attempt leaving a stale 'error' key in config —
        # the repoint's wholesale config replacement must clear it (design.md D8).
        await app_conn.execute(
            sa.text(
                "UPDATE sources SET status = 'failed', config = config || '{\"error\": \"boom\"}' "
                "WHERE id = :id"
            ),
            {"id": str(source.id.value)},
        )

    new_key = f"{ORG_A}/{source.id.value}/new.pdf"
    new_config = {"type": "manual", "filename": "new.pdf", "content_type": "application/pdf"}
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        repointed_id = await SQLASourceRepository(app_conn).repoint_manual_payload(
            str(source.id.value), proj_a_id, new_key, new_config
        )
    assert repointed_id == str(source.id.value)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        row = (
            await app_conn.execute(
                sa.text("SELECT storage_key, config, status FROM sources WHERE id = :id"),
                {"id": str(source.id.value)},
            )
        ).fetchone()
    assert row is not None
    m = row._mapping
    assert m["storage_key"] == new_key
    cfg = m["config"] if isinstance(m["config"], dict) else json.loads(m["config"])
    assert cfg == new_config, "config must be REPLACED wholesale, clearing the stale 'error' key"
    assert m["status"] == "queued", "repoint gives honest 'queued' feedback (design.md D8)"


async def test_repoint_manual_payload_returns_none_for_soft_deleted_target(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """A soft-deleted target row returns 0 rows / None — the SECOND, commit-time
    D7/D8 validation. The caller MUST map this to a 409 stale conflict WITHOUT
    enqueueing `ingest_source` (design.md I-DUP-1 second interleaving).
    """
    source = _make_source(ORG_A, proj_a_id, name=f"Repoint Deleted {uuid.uuid4().hex[:8]}")
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)
        await SQLASourceRepository(app_conn).soft_delete(str(source.id.value), proj_a_id)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        repointed_id = await SQLASourceRepository(app_conn).repoint_manual_payload(
            str(source.id.value),
            proj_a_id,
            "irrelevant-key",
            {"type": "manual", "filename": "x.pdf", "content_type": "application/pdf"},
        )
    assert repointed_id is None


async def test_repoint_manual_payload_returns_none_for_other_project(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """A `project_id` mismatch returns None (defense in depth alongside RLS)."""
    source = _make_source(ORG_A, proj_a_id, name=f"Repoint Other Project {uuid.uuid4().hex[:8]}")
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        repointed_id = await SQLASourceRepository(app_conn).repoint_manual_payload(
            str(source.id.value),
            str(uuid.uuid4()),
            "irrelevant-key",
            {"type": "manual", "filename": "x.pdf", "content_type": "application/pdf"},
        )
    assert repointed_id is None


async def test_repoint_manual_payload_returns_none_for_non_manual_type(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """A non-`manual` target (e.g. `google_drive`) returns None — overwrite is
    scoped exclusively to `manual` sources (design.md D6/D7).
    """
    source = Source(
        id=SourceId(str(uuid.uuid4())),
        org_id=OrgId(ORG_A),
        project_id=CollectionId(proj_a_id),
        name=f"Repoint Non Manual {uuid.uuid4().hex[:8]}",
        source_type=SourceType.OPENPROJECT,
        config={
            "type": "openproject",
            "project_identifier": "proj-x",
            "api_url": "https://openproject.example.com",
            "api_key": "secret",
        },
        created_at=datetime.now(UTC),
    )
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        repointed_id = await SQLASourceRepository(app_conn).repoint_manual_payload(
            str(source.id.value),
            proj_a_id,
            "irrelevant-key",
            {"type": "manual", "filename": "x.pdf", "content_type": "application/pdf"},
        )
    assert repointed_id is None


# ============================================================================
# is_source_deleted() — web-source-upload-and-delete, design.md D8/9.6
# ============================================================================


async def test_is_source_deleted_reflects_committed_delete(
    app_conn: AsyncConnection, proj_a_id: str
) -> None:
    """is_source_deleted() (both lock=False and lock=True) sees a committed delete."""
    source = _make_source(ORG_A, proj_a_id)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        before = await SQLAChunkRepository(app_conn).is_source_deleted(str(source.id.value))
    assert before is False, "a freshly-inserted source must NOT report as deleted"

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).soft_delete(str(source.id.value), proj_a_id)

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        after_no_lock = await SQLAChunkRepository(app_conn).is_source_deleted(str(source.id.value))
        after_locked = await SQLAChunkRepository(app_conn).is_source_deleted(
            str(source.id.value), lock=True
        )
    assert after_no_lock is True, "Fence A (lock=False) must see the committed delete"
    assert after_locked is True, "Fence B (lock=True) must see the committed delete"


async def test_soft_delete_raises_lock_timeout_under_real_contention(
    app_conn: AsyncConnection,
    proj_a_id: str,
    app_engine_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """soft_delete() raises SourceLockTimeoutError under GENUINE cross-connection
    row-lock contention (CF-2) — a SECOND real connection holds a FOR UPDATE
    lock on the row past soft_delete()'s (monkeypatched, short) lock_timeout.

    Not a mock/patch of the timeout mechanism: this is two real Postgres
    transactions on two real connections in the same event loop.
    """
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.ports.source_repository_port import SourceLockTimeoutError

    monkeypatch.setenv("DELETE_LOCK_TIMEOUT_MS", "200")
    get_settings.cache_clear()

    source = _make_source(ORG_A, proj_a_id)
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        await SQLASourceRepository(app_conn).insert(source)

    holder_engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    holder_conn = await holder_engine.connect()
    lock_acquired = asyncio.Event()
    release_lock = asyncio.Event()

    async def _hold_lock() -> None:
        async with holder_conn.begin():
            await _set_org(holder_conn, ORG_A)
            await holder_conn.execute(
                sa.text("SELECT id FROM sources WHERE id = :id FOR UPDATE"),
                {"id": str(source.id.value)},
            )
            lock_acquired.set()
            await release_lock.wait()
        # commit here releases the row lock

    holder_task = asyncio.create_task(_hold_lock())
    try:
        await asyncio.wait_for(lock_acquired.wait(), timeout=5)

        with pytest.raises(SourceLockTimeoutError):
            async with app_conn.begin():
                await _set_org(app_conn, ORG_A)
                await SQLASourceRepository(app_conn).soft_delete(str(source.id.value), proj_a_id)
    finally:
        release_lock.set()
        await holder_task
        await holder_conn.close()
        await holder_engine.dispose()
        monkeypatch.delenv("DELETE_LOCK_TIMEOUT_MS", raising=False)
        get_settings.cache_clear()
