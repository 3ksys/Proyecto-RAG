"""Integration: the Area x Level x sensitivity matrix, enforced end to end by retrieval.

Spec: level-access-grants
  §la-matriz-de-accesos-se-cumple-en-el-retrieval-de-punta-a-punta
  §grants-de-contenido-dispersos-por-sujeto-area-sensibilidad
  §el-admin-es-un-sujeto-de-la-misma-tabla-de-grants
Requirement: ``docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`` §3
(grants are free, independent checkboxes; no hierarchy between P, R and C).

WHAT THIS MODULE PROVES, AND WHY NO OTHER TEST DID
--------------------------------------------------
Before this module, every piece of the chain was tested on its own: the pure
resolver (``test_access_resolution.py``), the scope gate (``test_rbac_service.py``),
the pgvector clause (``test_pgvector_retrieval.py``) and the OpenSearch filter
against a DOUBLE. No test started from ``level_area_access`` ROWS and ended at the
chunks a real store returns. That is the only question a user cares about:
"can I read a chunk I was not granted?".

Here every link is the production one: grant rows in a real Postgres, the profile
resolved by ``PostgresIdentityAdapter._access_profile`` under RLS, the scope decided
by ``RbacService.authorize_scope``, and the retriever node querying a REAL pgvector
and a REAL OpenSearch index. Only the embedding and the LLM are doubles.

THE SCENE IS BUILT SO THAT ONLY THE PERMISSION FILTER CAN SEPARATE CHUNKS
-------------------------------------------------------------------------
3 areas x 3 sensitivities = 9 classified collections, one chunk each. Every chunk
has the SAME embedding vector and shares the SAME lexical terms with the query, so
both stores rank all nine as equally relevant. ``top_k`` (50) exceeds the corpus,
so truncation cannot hide a leak either. If a branch returns a chunk outside the
granted set, the only thing that failed is the filter.
``test_scene_without_a_permission_filter_both_branches_return_all_nine`` guards
that premise: without it, a query that matched nothing would make every
"exactly these" assertion about an empty set pass vacuously.

THE ORACLE IS LITERAL
---------------------
``_EXPECTED_GENERAL``, ``_EXPECTED_WHOLE_AREA`` and ``_MULTI_ENTRY_CASES`` are
written by hand. They MUST NOT be computed with ``resolve_access`` or any other
production code: a test that checks the code against itself proves nothing.
The grants are non-monotone on purpose (R without P, C without R) because §3
declares the checkboxes independent; a resolver that "fills down" fails here.

EACH BRANCH IS ASSERTED ON ITS OWN
----------------------------------
The fused (RRF) output is the union of both branches, so a leak in one branch is
visible in the fusion too -- but an EMPTY branch is not: a lexical branch that
silently degraded to ``[]`` would leave the fused set intact. Semantic, lexical
and fused sets are therefore compared separately, with exact set equality.

THESE TESTS DO NOT RUN WITHOUT DOCKER (Postgres + OpenSearch)::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_access_matrix_retrieval.py --no-cov
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.domain.value_objects.access import Sensitivity
from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry
from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import OpenSearchSearchAdapter
from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
    PostgresIdentityAdapter,
)
from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
    PgVectorRetrievalAdapter,
)
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity
from mobeats_kb.ports.llm_port import LLMPort
from mobeats_kb.ports.search_port import COLLECTION_FILTER_FIELD, DEFAULT_INDEX
from mobeats_kb.rag.nodes.lexical_retriever import make_lexical_retriever
from mobeats_kb.rag.nodes.reranker import make_reranker
from mobeats_kb.rag.nodes.retriever import make_semantic_retriever
from tests.support.admin_subject import insert_admin_user
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_EMBED_DIM = 1024
#: Larger than the corpus (9 chunks): truncation can never hide a leaked chunk.
_TOP_K = 50
#: Every chunk text contains these terms, so BM25 matches all nine.
_QUERY = "contrato marco vigente"

# ---------------------------------------------------------------------------
# The scene, as literals. Folder key = "<AREA>-<P|R|C>".
# ---------------------------------------------------------------------------

_AREAS = ("TEC", "MKT", "RRHH")
_AREA_NAMES = {"TEC": "Tecnologia", "MKT": "Marketing", "RRHH": "RRHH"}
#: DDL literals, written here on purpose instead of importing the seed's translation.
_SENSITIVITY_LITERAL = {"P": "publico_interno", "R": "restringido", "C": "confidencial"}
_FOLDERS = tuple(f"{area}-{abbr}" for area in _AREAS for abbr in ("P", "R", "C"))

#: (subject, own area, level number). ``admin`` has no level.
_LEVEL_SUBJECTS = {
    "tec_l1": ("TEC", 1),
    "tec_l2": ("TEC", 2),
    "tec_l3": ("TEC", 3),
    "mkt_l1": ("MKT", 1),
    "mkt_l2": ("MKT", 2),
    "rrhh_l1": ("RRHH", 1),
}

#: INPUT: the ``level_area_access`` rows seeded per subject. ``mkt_l2`` is used
#: ONLY by the revocation test, which deletes one of its rows.
_SEEDED_GRANTS: dict[str, tuple[str, ...]] = {
    "tec_l1": ("TEC-P",),
    "tec_l2": ("TEC-P", "TEC-R", "MKT-P"),
    "tec_l3": ("TEC-P", "TEC-R", "TEC-C", "MKT-R", "RRHH-C"),
    "mkt_l1": ("MKT-P", "MKT-C"),
    "mkt_l2": ("MKT-P", "MKT-R", "TEC-C"),
    "rrhh_l1": (),
    "admin": ("TEC-P", "TEC-R", "TEC-C", "MKT-P", "MKT-R", "MKT-C"),
}

# ---------------------------------------------------------------------------
# The ORACLE. Hand-written; never derived from production code.
# ---------------------------------------------------------------------------

_MATRIX_SUBJECTS = ("tec_l1", "tec_l2", "tec_l3", "mkt_l1", "rrhh_l1", "admin")

#: General mode: exactly the granted folders.
_EXPECTED_GENERAL: dict[str, frozenset[str]] = {
    "tec_l1": frozenset({"TEC-P"}),
    "tec_l2": frozenset({"TEC-P", "TEC-R", "MKT-P"}),
    "tec_l3": frozenset({"TEC-P", "TEC-R", "TEC-C", "MKT-R", "RRHH-C"}),
    "mkt_l1": frozenset({"MKT-P", "MKT-C"}),
    "rrhh_l1": frozenset(),
    "admin": frozenset({"TEC-P", "TEC-R", "TEC-C", "MKT-P", "MKT-R", "MKT-C"}),
}

#: Sentinel: the scope is rejected with the generic 403 (``ForbiddenError``).
_FORBIDDEN = None

#: A one-entry selection of a WHOLE area. ``authorize_scope`` admits it iff the
#: subject holds at least one sensitivity in that area, and then reads every
#: granted folder of the area (and only those).
_EXPECTED_WHOLE_AREA: dict[tuple[str, str], frozenset[str] | None] = {
    ("tec_l1", "TEC"): frozenset({"TEC-P"}),
    ("tec_l1", "MKT"): _FORBIDDEN,
    ("tec_l1", "RRHH"): _FORBIDDEN,
    ("tec_l2", "TEC"): frozenset({"TEC-P", "TEC-R"}),
    ("tec_l2", "MKT"): frozenset({"MKT-P"}),
    ("tec_l2", "RRHH"): _FORBIDDEN,
    ("tec_l3", "TEC"): frozenset({"TEC-P", "TEC-R", "TEC-C"}),
    ("tec_l3", "MKT"): frozenset({"MKT-R"}),
    ("tec_l3", "RRHH"): frozenset({"RRHH-C"}),
    ("mkt_l1", "TEC"): _FORBIDDEN,
    ("mkt_l1", "MKT"): frozenset({"MKT-P", "MKT-C"}),
    ("mkt_l1", "RRHH"): _FORBIDDEN,
    ("rrhh_l1", "TEC"): _FORBIDDEN,
    ("rrhh_l1", "MKT"): _FORBIDDEN,
    ("rrhh_l1", "RRHH"): _FORBIDDEN,
    ("admin", "TEC"): frozenset({"TEC-P", "TEC-R", "TEC-C"}),
    ("admin", "MKT"): frozenset({"MKT-P", "MKT-R", "MKT-C"}),
    ("admin", "RRHH"): _FORBIDDEN,
}

#: Multi-entry selections: authorized WHOLE (union of the entries) or rejected
#: WHOLE -- never a silent intersection. Entry = (area, folders or None=whole area).
_MULTI_ENTRY_CASES: tuple[
    tuple[str, str, tuple[tuple[str, frozenset[str] | None], ...], frozenset[str] | None], ...
] = (
    (
        "tec_l2",
        "TEC+MKT",
        (("TEC", None), ("MKT", None)),
        frozenset({"TEC-P", "TEC-R", "MKT-P"}),
    ),
    ("tec_l2", "TEC+RRHH", (("TEC", None), ("RRHH", None)), _FORBIDDEN),
    (
        "tec_l3",
        "MKT{R}+RRHH{C}",
        (("MKT", frozenset({"R"})), ("RRHH", frozenset({"C"}))),
        frozenset({"MKT-R", "RRHH-C"}),
    ),
    ("tec_l3", "MKT{P,R}", (("MKT", frozenset({"P", "R"})),), _FORBIDDEN),
    ("mkt_l1", "MKT{P,C}", (("MKT", frozenset({"P", "C"})),), frozenset({"MKT-P", "MKT-C"})),
    ("mkt_l1", "MKT{R}", (("MKT", frozenset({"R"})),), _FORBIDDEN),
    (
        "admin",
        "TEC+MKT",
        (("TEC", None), ("MKT", None)),
        frozenset({"TEC-P", "TEC-R", "TEC-C", "MKT-P", "MKT-R", "MKT-C"}),
    ),
    ("admin", "MKT+RRHH", (("MKT", None), ("RRHH", None)), _FORBIDDEN),
)


def _single_folder_cases() -> list[tuple[str, str, frozenset[str] | None]]:
    """Every (subject, folder) cell: readable iff the folder is in the literal oracle."""
    return [
        (subject, folder, frozenset({folder}) if folder in _EXPECTED_GENERAL[subject] else None)
        for subject in _MATRIX_SUBJECTS
        for folder in _FOLDERS
    ]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Scene:
    org_id: str
    app_url: str
    opensearch_url: str
    area_ids: Mapping[str, str]
    collection_by_folder: Mapping[str, str]
    chunk_by_folder: Mapping[str, str]
    source_url_by_folder: Mapping[str, str]
    user_ids: Mapping[str, str]
    level_ids: Mapping[str, str]

    def folders_of_chunks(self, chunk_ids: list[str]) -> frozenset[str]:
        """Map chunk ids back to folder keys. An unknown id is kept, visibly, as a leak."""
        by_chunk = {chunk: folder for folder, chunk in self.chunk_by_folder.items()}
        return frozenset(by_chunk.get(cid, f"UNKNOWN:{cid}") for cid in chunk_ids)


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


def _unit_vector() -> list[float]:
    values = [0.0] * _EMBED_DIM
    values[0] = 1.0
    return values


def _pgvector_literal(values: list[float]) -> str:
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


async def _set_guc(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


async def _seed_scene(*, owner_url: str, app_url: str, opensearch_url: str) -> _Scene:
    """Seed the org, the 9 folders with one chunk each, the subjects and their grant rows."""
    org_id = str(uuid.uuid4())
    area_ids = {area: str(uuid.uuid4()) for area in _AREAS}
    collection_by_folder = {folder: str(uuid.uuid4()) for folder in _FOLDERS}
    chunk_by_folder = {folder: str(uuid.uuid4()) for folder in _FOLDERS}
    source_by_folder = {folder: str(uuid.uuid4()) for folder in _FOLDERS}
    source_url_by_folder = {
        folder: f"https://example.com/access-matrix/{folder}.pdf" for folder in _FOLDERS
    }
    level_ids = {subject: str(uuid.uuid4()) for subject in _LEVEL_SUBJECTS}
    user_ids = {subject: str(uuid.uuid4()) for subject in _LEVEL_SUBJECTS}
    vector = _pgvector_literal(_unit_vector())

    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await _set_guc(conn, org_id)
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'Org access matrix')"),
                {"id": org_id},
            )
            for area in _AREAS:
                await conn.execute(
                    sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)"),
                    {"id": area_ids[area], "o": org_id, "n": _AREA_NAMES[area]},
                )
            for subject, (area, level_number) in _LEVEL_SUBJECTS.items():
                await conn.execute(
                    sa.text(
                        "INSERT INTO area_levels (id, org_id, area_id, level_number) "
                        "VALUES (:id, :o, :a, :n)"
                    ),
                    {"id": level_ids[subject], "o": org_id, "a": area_ids[area], "n": level_number},
                )
                await conn.execute(
                    sa.text(
                        "INSERT INTO users (id, org_id, email, display_name, status, level_id, "
                        "idp_subject) VALUES (:id, :o, :email, :name, 'active', :lvl, :sub)"
                    ),
                    {
                        "id": user_ids[subject],
                        "o": org_id,
                        "email": f"{subject}-{user_ids[subject]}@test.invalid",
                        "name": subject,
                        "lvl": level_ids[subject],
                        "sub": f"sub-{user_ids[subject]}",
                    },
                )
            for folder in _FOLDERS:
                area, abbr = folder.split("-")
                await conn.execute(
                    sa.text(
                        "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
                        "VALUES (:id, :o, :n, :a, :s)"
                    ),
                    {
                        "id": collection_by_folder[folder],
                        "o": org_id,
                        "n": folder,
                        "a": area_ids[area],
                        "s": _SENSITIVITY_LITERAL[abbr],
                    },
                )
                await conn.execute(
                    sa.text(
                        "INSERT INTO sources (id, org_id, collection_id, name, source_type) "
                        "VALUES (:id, :o, :c, :n, 'manual')"
                    ),
                    {
                        "id": source_by_folder[folder],
                        "o": org_id,
                        "c": collection_by_folder[folder],
                        "n": f"Source {folder}",
                    },
                )
                await conn.execute(
                    sa.text(
                        "INSERT INTO chunks (id, org_id, collection_id, source_id, text, "
                        "source_type, source_url, chunk_index, language, version, embedding) "
                        "VALUES (:id, :o, :c, :s, :t, 'manual', :u, 0, 'es', 1, "
                        "CAST(:e AS vector))"
                    ),
                    {
                        "id": chunk_by_folder[folder],
                        "o": org_id,
                        "c": collection_by_folder[folder],
                        "s": source_by_folder[folder],
                        "t": _chunk_text(folder),
                        "u": source_url_by_folder[folder],
                        "e": vector,
                    },
                )
            for subject, folders in _SEEDED_GRANTS.items():
                for folder in folders:
                    area, abbr = folder.split("-")
                    if subject == "admin":
                        kind, level = "admin", None
                    else:
                        kind, level = "level", level_ids[subject]
                    await conn.execute(
                        sa.text(
                            "INSERT INTO level_area_access "
                            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                            "VALUES (:id, :o, :k, :lvl, :a, :s)"
                        ),
                        {
                            "id": str(uuid.uuid4()),
                            "o": org_id,
                            "k": kind,
                            "lvl": level,
                            "a": area_ids[area],
                            "s": _SENSITIVITY_LITERAL[abbr],
                        },
                    )
        user_ids["admin"] = await insert_admin_user(engine, org_id=org_id)
    finally:
        await engine.dispose()

    # The lexical half: the SAME chunks, in the SAME shared index the ingest
    # pipeline writes, with the document shape ``IngestDocumentUseCase`` uses.
    search = OpenSearchSearchAdapter(base_url=opensearch_url)
    try:
        await search.index_bulk(
            DEFAULT_INDEX,
            [
                (
                    chunk_by_folder[folder],
                    {
                        "text": _chunk_text(folder),
                        "org_id": org_id,
                        COLLECTION_FILTER_FIELD: collection_by_folder[folder],
                        "source_id": source_by_folder[folder],
                        "source_url": source_url_by_folder[folder],
                        "chunk_index": 0,
                        "language": "es",
                    },
                )
                for folder in _FOLDERS
            ],
        )
        await search.refresh(DEFAULT_INDEX)
    finally:
        await search._client.close()  # noqa: SLF001 - the adapter exposes no close()

    return _Scene(
        org_id=org_id,
        app_url=app_url,
        opensearch_url=opensearch_url,
        area_ids=area_ids,
        collection_by_folder=collection_by_folder,
        chunk_by_folder=chunk_by_folder,
        source_url_by_folder=source_url_by_folder,
        user_ids=user_ids,
        level_ids=level_ids,
    )


def _chunk_text(folder: str) -> str:
    return f"Carpeta {folder}: el contrato marco vigente y sus anexos."


@pytest.fixture(scope="module")
def scene(pg_container: PostgresEndpoint, opensearch_container: dict[str, Any]) -> _Scene:
    return asyncio.run(
        _seed_scene(
            owner_url=pg_container.owner_url(),
            app_url=pg_container.async_url(_APP_USER, _APP_PASSWORD),
            opensearch_url=opensearch_container["url"],
        )
    )


# ---------------------------------------------------------------------------
# The production path, step by step
# ---------------------------------------------------------------------------


async def _resolve_profile_in(
    sm: async_sessionmaker[AsyncSession], *, org_id: str, user_id: str
) -> AccessProfile:
    """``PostgresIdentityAdapter._access_profile`` under RLS -- what every request resolves."""
    adapter = PostgresIdentityAdapter(identity_sessionmaker=sm, app_sessionmaker=sm)
    async with sm() as session, session.begin():
        conn = await session.connection()
        await _set_guc(conn, org_id)
        return await adapter._access_profile(conn, user_id, org_id)  # noqa: SLF001


async def _resolve_profile(scene: _Scene, subject: str) -> AccessProfile:
    engine = create_async_engine(scene.app_url, poolclass=sa.pool.NullPool)
    try:
        profile = await _resolve_profile_in(
            async_sessionmaker(engine, expire_on_commit=False),
            org_id=scene.org_id,
            user_id=scene.user_ids[subject],
        )
    finally:
        await engine.dispose()
    assert profile.is_admin == (subject == "admin"), "the seeded subject resolved as another kind"
    return profile


@dataclass(frozen=True)
class _Branches:
    semantic: frozenset[str]
    lexical: frozenset[str]
    fused: frozenset[str]


async def _retrieve(scene: _Scene, collection_ids: tuple[str, ...]) -> _Branches:
    """Run the production search nodes, then the RRF reranker, on a REAL pgvector and OpenSearch."""
    engine = create_async_engine(scene.app_url, poolclass=sa.pool.NullPool)
    search = OpenSearchSearchAdapter(base_url=scene.opensearch_url)
    try:
        async with engine.connect() as conn, conn.begin():
            await _set_guc(conn, scene.org_id)
            state: dict[str, Any] = {
                "question": _QUERY,
                "query_embedding": _unit_vector(),
                "collection_ids": collection_ids,
                "org_id": scene.org_id,
                "top_k": _TOP_K,
            }
            # The two production search nodes over the SAME state, as the graph runs them.
            hits = {
                **await make_semantic_retriever(None, PgVectorRetrievalAdapter(conn))(state),
                **await make_lexical_retriever(search)(state),
            }
            fused = await make_reranker()({**state, **hits})
    finally:
        await search._client.close()  # noqa: SLF001
        await engine.dispose()
    return _Branches(
        semantic=scene.folders_of_chunks([c.chunk_id for c in hits["semantic_hits"]]),
        lexical=scene.folders_of_chunks([h["id"] for h in hits["lexical_hits"]]),
        fused=scene.folders_of_chunks([c.chunk_id for c in fused["reranked_chunks"]]),
    )


def _scope(
    scene: _Scene, entries: tuple[tuple[str, frozenset[str] | None], ...]
) -> ConversationScope:
    return ConversationScope.selection(
        ScopeEntry(
            area_id=scene.area_ids[area],
            sensitivities=None
            if folders is None
            else frozenset(Sensitivity(_SENSITIVITY_LITERAL[abbr]) for abbr in folders),
        )
        for area, folders in entries
    )


def _assert_branches(branches: _Branches, expected: frozenset[str], cell: str) -> None:
    """Exact set equality, branch by branch; the message names every branch that differs."""
    wrong = {
        name: sorted(got)
        for name, got in (
            ("semantic/pgvector", branches.semantic),
            ("lexical/opensearch", branches.lexical),
            ("fused/rrf", branches.fused),
        )
        if got != expected
    }
    assert not wrong, f"{cell}: expected exactly {sorted(expected)}, got {wrong}"


async def _assert_scope_retrieves(
    scene: _Scene, subject: str, scope: ConversationScope, expected: frozenset[str] | None
) -> None:
    profile = await _resolve_profile(scene, subject)
    cell = f"{subject} / {scope}"
    if expected is _FORBIDDEN:
        with pytest.raises(ForbiddenError):
            RbacService().authorize_scope(profile=profile, scope=scope)
        return
    collection_ids = RbacService().authorize_scope(profile=profile, scope=scope)
    _assert_branches(await _retrieve(scene, collection_ids), expected, cell)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


async def test_scene_without_a_permission_filter_both_branches_return_all_nine(
    scene: _Scene,
) -> None:
    """Non-vacuity guard: with every collection in scope, BOTH stores return all 9 chunks.

    If the query matched nothing (wrong token, missing index refresh, a lexical
    branch silently degraded to ``[]``), every "exactly these" assertion below
    about an empty expected set would pass for the wrong reason.
    """
    branches = await _retrieve(scene, tuple(scene.collection_by_folder.values()))
    _assert_branches(branches, frozenset(_FOLDERS), "unfiltered scene")


@pytest.mark.parametrize("subject", _MATRIX_SUBJECTS)
async def test_general_scope_retrieves_exactly_the_granted_folders(
    scene: _Scene, subject: str
) -> None:
    await _assert_scope_retrieves(
        scene, subject, ConversationScope.general(), _EXPECTED_GENERAL[subject]
    )


@pytest.mark.parametrize(
    ("subject", "area", "expected"),
    [(s, a, e) for (s, a), e in _EXPECTED_WHOLE_AREA.items()],
    ids=[f"{s}-area_{a}" for (s, a) in _EXPECTED_WHOLE_AREA],
)
async def test_whole_area_selection_retrieves_exactly_the_granted_folders_or_403(
    scene: _Scene, subject: str, area: str, expected: frozenset[str] | None
) -> None:
    await _assert_scope_retrieves(scene, subject, _scope(scene, ((area, None),)), expected)


@pytest.mark.parametrize(
    ("subject", "folder", "expected"),
    _single_folder_cases(),
    ids=[f"{s}-folder_{f}" for s, f, _ in _single_folder_cases()],
)
async def test_single_folder_selection_retrieves_the_folder_iff_granted(
    scene: _Scene, subject: str, folder: str, expected: frozenset[str] | None
) -> None:
    area, abbr = folder.split("-")
    await _assert_scope_retrieves(
        scene, subject, _scope(scene, ((area, frozenset({abbr})),)), expected
    )


@pytest.mark.parametrize(
    ("subject", "entries", "expected"),
    [(s, entries, e) for s, _label, entries, e in _MULTI_ENTRY_CASES],
    ids=[f"{s}-{label}" for s, label, _entries, _e in _MULTI_ENTRY_CASES],
)
async def test_multi_entry_selection_is_authorized_whole_or_rejected_whole(
    scene: _Scene,
    subject: str,
    entries: tuple[tuple[str, frozenset[str] | None], ...],
    expected: frozenset[str] | None,
) -> None:
    await _assert_scope_retrieves(scene, subject, _scope(scene, entries), expected)


async def test_revoking_a_grant_row_removes_the_folder_from_both_branches(
    scene: _Scene,
) -> None:
    """Revocation is DELETING the row; the next resolution no longer reaches the folder.

    ``mkt_l2`` is used by no other test, so deleting its row cannot reorder-break
    the matrix cells.
    """
    before = frozenset({"MKT-P", "MKT-R", "TEC-C"})
    await _assert_scope_retrieves(scene, "mkt_l2", ConversationScope.general(), before)
    await _assert_scope_retrieves(
        scene, "mkt_l2", _scope(scene, (("TEC", frozenset({"C"})),)), frozenset({"TEC-C"})
    )

    engine = create_async_engine(scene.app_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await _set_guc(conn, scene.org_id)
            deleted = await conn.execute(
                sa.text(
                    "DELETE FROM level_area_access WHERE subject_level_id = :lvl "
                    "AND area_id = :a AND sensitivity = 'confidencial'"
                ),
                {"lvl": scene.level_ids["mkt_l2"], "a": scene.area_ids["TEC"]},
            )
            assert deleted.rowcount == 1, "the grant row to revoke was not there"
    finally:
        await engine.dispose()

    await _assert_scope_retrieves(
        scene, "mkt_l2", ConversationScope.general(), frozenset({"MKT-P", "MKT-R"})
    )
    # The area lost its only sensitivity: it is no longer selectable at all.
    await _assert_scope_retrieves(scene, "mkt_l2", _scope(scene, (("TEC", None),)), _FORBIDDEN)
    await _assert_scope_retrieves(
        scene, "mkt_l2", _scope(scene, (("TEC", frozenset({"C"})),)), _FORBIDDEN
    )


# ---------------------------------------------------------------------------
# HTTP: POST /query with BOTH real stores
# ---------------------------------------------------------------------------


class _FakeLLM(LLMPort):
    async def generate(
        self,
        system: str,
        messages: list[dict[str, str]],
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> str:
        return "Respuesta del LLM de prueba."

    async def generate_tool(
        self,
        system: str,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]],
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        return {"intent": "query", "filters": {}}


class _FakeEmbedding:
    """The same unit vector the chunks carry: the embedding cannot separate them."""

    async def embed(self, text: str, model: str = "bge-m3") -> Embedding:
        return Embedding(values=tuple(_unit_vector()), model=model)

    async def embed_batch(self, texts: list[str], model: str = "bge-m3") -> list[Embedding]:
        return [Embedding(values=tuple(_unit_vector()), model=model) for _ in texts]


class _DbBackedSubjectResolver:
    """Identity resolver whose access profile comes from ``_access_profile`` against the DB.

    The generalisation of ``tests/support/admin_subject.DbBackedAdminResolver`` to
    Area+Level subjects: same resolution, no admin-permission override.
    """

    def __init__(
        self, *, app_sessionmaker: async_sessionmaker[AsyncSession], user_id: str, org_id: str
    ) -> None:
        self._sm = app_sessionmaker
        self._user_id = user_id
        self._org_id = org_id

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        profile = await _resolve_profile_in(self._sm, org_id=self._org_id, user_id=self._user_id)
        return ResolvedIdentity(
            user_id=self._user_id,
            org_id=self._org_id,
            status="active",
            email="matrix-subject@test.invalid",
            display_name="Matrix subject",
            access=profile,
        )


def _post_query_as(scene: _Scene, subject: str, body: dict[str, Any]) -> Any:
    from unittest.mock import AsyncMock

    from mobeats_kb.api.dependencies import (
        get_auth_port,
        get_embedding_adapter,
        get_fast_llm_adapter,
        get_identity_resolver,
        get_llm_adapter,
        get_search_adapter,
    )
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
    from mobeats_kb.ports.auth_port import Claims

    user_id = scene.user_ids[subject]
    app_engine = create_async_engine(scene.app_url, poolclass=sa.pool.NullPool)
    app_sm = async_sessionmaker(app_engine, expire_on_commit=False)
    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = Claims(
        sub=user_id,
        org_id=scene.org_id,
        project_ids=(),
        roles={},
        jti=f"jti-{uuid.uuid4()}",
        exp=9_999_999_999,
    )
    llm = _FakeLLM()
    emb = _FakeEmbedding()
    search = OpenSearchSearchAdapter(base_url=scene.opensearch_url)
    get_auth_port.cache_clear()
    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_identity_resolver] = lambda: _DbBackedSubjectResolver(
        app_sessionmaker=app_sm, user_id=user_id, org_id=scene.org_id
    )
    app.dependency_overrides[get_sessionmaker] = lambda: app_sm
    app.dependency_overrides[get_llm_adapter] = lambda: llm
    app.dependency_overrides[get_fast_llm_adapter] = lambda: llm
    app.dependency_overrides[get_embedding_adapter] = lambda: emb
    app.dependency_overrides[get_search_adapter] = lambda: search
    try:
        client = TestClient(app, raise_server_exceptions=False)
        return client.post("/query", json=body, headers={"Authorization": "Bearer x.y.z"})
    finally:
        app.dependency_overrides.clear()
        get_auth_port.cache_clear()
        asyncio.run(app_engine.dispose())


def test_post_query_with_real_stores_cites_exactly_the_granted_folders(scene: _Scene) -> None:
    """``POST /query`` through the HTTP wiring, real pgvector AND real OpenSearch.

    ``tec_l2`` holds TEC P+R and MKT P. The cited ``sources`` are every reranked
    chunk (generator contract), so they MUST be exactly those three folders.
    """
    response = _post_query_as(
        scene, "tec_l2", {"scope_kind": "general", "question": _QUERY, "top_k": _TOP_K}
    )
    assert response.status_code == 200, response.text
    by_url = {url: folder for folder, url in scene.source_url_by_folder.items()}
    cited = frozenset(
        by_url.get(s["source_url"], f"UNKNOWN:{s['source_url']}")
        for s in response.json()["sources"]
    )
    assert cited == _EXPECTED_GENERAL["tec_l2"], f"tec_l2 via POST /query cited {sorted(cited)}"


def test_post_query_selection_of_an_ungranted_area_is_403(scene: _Scene) -> None:
    """The same subject selecting RRHH, where it holds nothing, is refused before retrieval."""
    response = _post_query_as(
        scene,
        "tec_l2",
        {
            "scope_kind": "selection",
            "entries": [{"area_id": scene.area_ids["RRHH"], "sensitivities": None}],
            "question": _QUERY,
            "top_k": _TOP_K,
        },
    )
    assert response.status_code == 403, response.text
