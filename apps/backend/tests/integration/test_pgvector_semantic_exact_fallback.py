"""Integration: semantic search returns the TRUE top-k inside a narrow scope.

Spec: semantic-retrieval §semantic-search-retorna-el-top-k-real-dentro-del-scope
      (change busqueda-semantica-fallback-exacto)

THE SCENE. pgvector's HNSW scan yields ~ef_search (40) nearest candidates and the
``collection_id`` filter is applied AFTER it. Collection A holds thousands of
vectors tightly clustered around axis 0; collection B holds 5 vectors far away.
A query near A with scope [B] therefore gets 0 rows from the index alone, while
B has exactly 5 chunks the user is entitled to.

The test ASSERTS the plan, because "the index is used" is the precondition that
makes the scene a reproduction at all: on a table small enough for the planner to
seq-scan, the old code would pass and the test would prove nothing.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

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

_DIM = 1024
_CLUSTER_SIZE = 6000
_NARROW_SIZE = 5
_NARROW_BULK = 3000
_ORG = str(uuid.uuid4())
_INDEX = "ix_chunks_embedding_hnsw"

_INSERT_CHUNK = (
    "INSERT INTO chunks (id, org_id, collection_id, source_id, text, source_type, "
    "source_url, chunk_index, language, version, embedding) "
)


def _literal(values: list[float]) -> str:
    return "[" + ",".join(repr(x) for x in values) + "]"


def _query_vector() -> list[float]:
    v = [0.0] * _DIM
    v[0] = 1.0
    return v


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
async def scene(pg_container: PostgresEndpoint) -> dict[str, Any]:
    """Cluster collection A (axis 0, noisy), narrow collection B (axis 100)."""
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    ids: dict[str, Any] = {"cluster": str(uuid.uuid4()), "narrow": str(uuid.uuid4())}
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'exact-fallback')"), {"id": _ORG}
        )
        for key in ("cluster", "narrow"):
            src = str(uuid.uuid4())
            ids[f"src_{key}"] = src
            await conn.execute(
                sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :o, :n)"),
                {"id": ids[key], "o": _ORG, "n": key},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type) "
                    "VALUES (:id, :o, :c, :n, 'manual')"
                ),
                {"id": src, "o": _ORG, "c": ids[key], "n": key},
            )
        # Server-side generation: 6000 x 1024 floats as literals would be ~25 MB of SQL.
        # Axis 0 = 1.0 with 1% noise elsewhere => cosine distance to e_0 ~ 0. The
        # correlated reference to ``g`` forces a fresh vector per row.
        await conn.execute(
            sa.text(
                _INSERT_CHUNK + "SELECT gen_random_uuid(), :o, :c, :s, 'cluster ' || g, 'manual', "
                "'u', g, 'en', 1, "
                "(SELECT array_agg(CASE WHEN d = 1 THEN 1.0 ELSE random() * 0.01 END) "
                " FROM generate_series(1, 1024) d WHERE g > 0)::vector "
                "FROM generate_series(1, :n) g"
            ),
            {"o": _ORG, "c": ids["cluster"], "s": ids["src_cluster"], "n": _CLUSTER_SIZE},
        )
        # The narrow collection needs BULK too. With only 5 rows the planner knows (from
        # ANALYZE) that the scope matches 5 rows and prefers a cheap seq scan, so the scene
        # would not reproduce production, where a 2-3 collection scope matches thousands of
        # rows and the planner picks HNSW. Bulk rows sit on axis 100 (orthogonal to the query).
        await conn.execute(
            sa.text(
                _INSERT_CHUNK + "SELECT gen_random_uuid(), :o, :c, :s, 'bulk ' || g, 'manual', "
                "'u', g, 'en', 1, "
                "(SELECT array_agg(CASE WHEN d = 101 THEN 1.0 ELSE random() * 0.01 END) "
                " FROM generate_series(1, 1024) d WHERE g > 0)::vector "
                "FROM generate_series(1, :n) g"
            ),
            {"o": _ORG, "c": ids["narrow"], "s": ids["src_narrow"], "n": _NARROW_BULK},
        )
        narrow_ids = [str(uuid.uuid4()) for _ in range(_NARROW_SIZE)]
        ids["narrow_chunks"] = narrow_ids
        for i, cid in enumerate(narrow_ids):
            # Far from the query, with a strictly decreasing similarity to it.
            v = [0.0] * _DIM
            v[100] = 1.0
            v[0] = 0.05 * (_NARROW_SIZE - i)
            await conn.execute(
                sa.text(
                    _INSERT_CHUNK + "VALUES (:id, :o, :c, :s, :t, 'manual', 'u', :i, 'en', 1, "
                    "CAST(:e AS vector))"
                ),
                {
                    "id": cid,
                    "o": _ORG,
                    "c": ids["narrow"],
                    "s": ids["src_narrow"],
                    "t": f"narrow {i}",
                    "i": i,
                    "e": _literal(v),
                },
            )
    async with engine.connect() as conn:
        await conn.execution_options(isolation_level="AUTOCOMMIT")
        await conn.execute(sa.text("ANALYZE chunks"))
    await engine.dispose()
    return ids


@pytest.fixture
async def app_conn(pg_container: PostgresEndpoint) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _set_org(conn: AsyncConnection) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": _ORG})


async def _plan(conn: AsyncConnection, sql: Any, scope: list[uuid.UUID]) -> str:
    rows = (
        await conn.execute(
            sa.text("EXPLAIN " + str(sql)),
            {"qvec": _literal(_query_vector()), "cids": scope, "k": 5},
        )
    ).fetchall()
    return "\n".join(r[0] for r in rows)


async def test_narrow_scope_far_from_query_still_returns_its_top_k(
    app_conn: AsyncConnection, scene: dict[str, Any]
) -> None:
    from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
        PgVectorRetrievalAdapter,
    )

    async with app_conn.begin():
        await _set_org(app_conn)
        results = await PgVectorRetrievalAdapter(app_conn).semantic_search(
            _query_vector(), (scene["narrow"],), top_k=5
        )

    assert [r.chunk_id for r in results] == scene["narrow_chunks"], (
        "the 5 chunks of the narrow collection MUST come back, ordered by similarity DESC; "
        f"got {len(results)} rows"
    )
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)


async def test_hnsw_query_uses_the_index_and_exact_query_does_not(
    app_conn: AsyncConnection, scene: dict[str, Any]
) -> None:
    from mobeats_kb.infrastructure.persistence.postgres import retrieval_adapter

    scope = [uuid.UUID(scene["narrow"])]
    async with app_conn.begin():
        await _set_org(app_conn)
        first = await _plan(app_conn, retrieval_adapter._SQL_SEMANTIC_SEARCH, scope)
        assert _INDEX in first, (
            "precondition: the planner MUST pick HNSW for the first query in this scene, "
            f"otherwise the scene does not reproduce the bug.\n{first}"
        )
        exact = await _plan(app_conn, retrieval_adapter._SQL_SEMANTIC_SEARCH_EXACT, scope)

    assert _INDEX not in exact, f"the exact query MUST NOT be servable by HNSW.\n{exact}"


async def test_full_hnsw_result_is_returned_as_is(
    app_conn: AsyncConnection, scene: dict[str, Any]
) -> None:
    from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
        PgVectorRetrievalAdapter,
    )

    async with app_conn.begin():
        await _set_org(app_conn)
        results = await PgVectorRetrievalAdapter(app_conn).semantic_search(
            _query_vector(), (scene["cluster"],), top_k=10
        )

    assert len(results) == 10
    assert {r.chunk_id for r in results}.isdisjoint(scene["narrow_chunks"])
