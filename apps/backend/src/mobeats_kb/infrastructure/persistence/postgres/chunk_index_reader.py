"""SQLAChunkIndexReader — lee chunks activos para el backfill del índice BM25.

AISLAMIENTO — el punto delicado de todo este módulo
---------------------------------------------------
La RLS de ``chunks`` es ``FORCE`` y filtra por el GUC ``app.current_org_id``. Ese GUC se
setea con ``SET LOCAL`` (``set_config(..., true)``), o sea que **muere en cada COMMIT**.

Si una consulta se apoyara SOLO en el GUC y abriera una transacción sin re-setearlo, la
policy evaluaría ``org_id = NULLIF('', '')::uuid`` → NULL → **0 filas y NINGÚN error**. Un
backfill construido así reportaría "listo" sin haber indexado nada.

Por eso cada método de acá hace las DOS cosas, siempre juntas:
  1. re-setea ``app.current_org_id`` DENTRO de su propia transacción, y
  2. filtra ``WHERE org_id = :org_id`` de forma explícita en el SQL.

La segunda no es redundante: en los tests el owner es un superuser real que BYPASSEA la
RLS, así que un SQL que dependiera solo del GUC pasaría en local devolviendo todas las
organizaciones, sin ejercitar jamás el aislamiento que sí aplica en AWS.

``embedding`` NUNCA se selecciona: no va al documento y son 1024 floats por fila, que en
un corpus grande revientan la memoria del proceso.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.ports.chunk_index_reader_port import ChunkIndexReaderPort, IndexableChunk

_SET_GUC = text("SELECT set_config('app.current_org_id', :org_id, true)")

_LIST_SOURCES = text(
    """
    SELECT DISTINCT source_id
    FROM chunks
    WHERE org_id = :org_id AND deleted_at IS NULL
    ORDER BY source_id
    """
)

# Columnas literales, sin interpolación: solo las que van al documento (más el id).
# `embedding` NO está a propósito — 1024 floats por fila que el documento no usa.
_LIST_CHUNKS = text(
    """
    SELECT id, org_id, collection_id, source_id, text, source_url, chunk_index, language
    FROM chunks
    WHERE org_id = :org_id AND source_id = :source_id AND deleted_at IS NULL
    ORDER BY chunk_index
    """
)

_COUNT = text(
    """
    SELECT count(*) FROM chunks
    WHERE org_id = :org_id AND deleted_at IS NULL
    """
)


class SQLAChunkIndexReader(ChunkIndexReaderPort):
    """Lector sobre Postgres. Una transacción por llamada, con el GUC re-seteado."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self._sm = sessionmaker

    async def list_source_ids(self, org_id: str) -> list[str]:
        async with self._sm() as session, session.begin():
            conn = await session.connection()
            await conn.execute(_SET_GUC, {"org_id": org_id})
            rows = (await conn.execute(_LIST_SOURCES, {"org_id": org_id})).fetchall()
        return [str(row[0]) for row in rows]

    async def list_active_chunks(self, org_id: str, source_id: str) -> list[IndexableChunk]:
        async with self._sm() as session, session.begin():
            conn = await session.connection()
            await conn.execute(_SET_GUC, {"org_id": org_id})
            rows = (
                await conn.execute(_LIST_CHUNKS, {"org_id": org_id, "source_id": source_id})
            ).fetchall()
        # str() sobre los UUID de asyncpg: el mapping de OpenSearch los espera como
        # keyword, y un UUID crudo se serializaría distinto al que escribe la ingesta.
        return [
            IndexableChunk(
                id=str(row.id),
                org_id=str(row.org_id),
                collection_id=str(row.collection_id),
                source_id=str(row.source_id),
                text=row.text,
                source_url=row.source_url,
                chunk_index=int(row.chunk_index),
                language=row.language,
            )
            for row in rows
        ]

    async def count_active_chunks(self, org_id: str) -> int:
        async with self._sm() as session, session.begin():
            conn = await session.connection()
            await conn.execute(_SET_GUC, {"org_id": org_id})
            result = (await conn.execute(_COUNT, {"org_id": org_id})).scalar_one()
        return int(result)
