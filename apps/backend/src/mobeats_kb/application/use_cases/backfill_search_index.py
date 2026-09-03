"""Backfill del índice BM25: reindexa en el buscador los chunks que ya viven en Postgres.

POR QUÉ HACE FALTA
------------------
El bug de firma SigV4 (corregido en ``_SigV4AuthWithoutHopByHopHeaders``) rompía las DOS
puntas contra el dominio de AWS: el worker no lograba indexar (403) y el retriever no
lograba buscar (403 → degradaba a semantic-only). El índice nunca se creó y el corpus
quedó solo en Postgres. Con la firma arreglada, BM25 sigue sin nada que matchear hasta
que se backfilleen los chunks existentes.

NO re-parsea ni re-embebe: los chunks ya tienen todos los campos del mapping, así que
esto no gasta un solo token de Bedrock.

DECISIONES DE DISEÑO, cada una contra un modo de falla SILENCIOSO concreto
--------------------------------------------------------------------------
1. **El documento se arma con las columnas de la fila**, nunca con la variable del loop.
   La RLS aísla por org pero NO por project: usar la variable de scope mezclaría
   proyectos dentro del mismo org y no daría ningún error.
2. **La unidad de trabajo es la source completa.** Paginar por chunk mezcla sources, y
   entonces el ``delete_by_term(source_id)`` de una página borra lo que la página
   anterior acaba de indexar. Acá el delete va UNA vez por source y antes de sus chunks.
3. **El conteo es un GATE del proceso.** El modo de falla más probable es leer 0 filas
   (GUC perdido en el COMMIT) y terminar con "listo", exit 0. Acá se compara lo indexado
   contra lo esperado y se aborta ruidosamente si no coincide.
4. **Se indexa vía el ``SearchPort``**, nunca con un cliente propio ni con bulk crudo. El
   índice NO existe, así que el PRIMER write define su mapping para siempre; solo el
   camino de ``index()`` aplica el mapping real. Un bulk lo crearía con mapping dinámico
   y ``org_id`` quedaría como ``text`` en vez de ``keyword``, rompiendo los filtros de
   aislamiento por tenant de forma permanente y silenciosa.
5. **Las orgs entran por parámetro.** La tabla ``orgs`` también tiene RLS, así que no se
   pueden enumerar desde la DB sin GUC: pedirlas explícitamente hace visible el alcance.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from mobeats_kb.ports.chunk_index_reader_port import ChunkIndexReaderPort, IndexableChunk
from mobeats_kb.ports.search_port import COLLECTION_FILTER_FIELD

#: Mismo índice que usa la ingesta (ingest_document.py).
DEFAULT_INDEX = "mobeats-kb-chunks"


class _SearchWriter(Protocol):
    """Subconjunto del SearchPort que este caso de uso necesita."""

    async def index(self, index_name: str, doc_id: str, document: dict[str, Any]) -> None: ...

    async def delete_by_term(self, index_name: str, field: str, value: Any) -> int: ...

    async def count(self, index_name: str, filters: dict[str, Any]) -> int: ...

    async def refresh(self, index_name: str) -> None: ...


@dataclass
class BackfillReport:
    """Evidencia auditable de la corrida. Sin números no se puede verificar nada."""

    indexados_por_org: dict[str, int] = field(default_factory=dict)
    sources_por_org: dict[str, int] = field(default_factory=dict)

    @property
    def total_indexado(self) -> int:
        return sum(self.indexados_por_org.values())


def _to_document(chunk: IndexableChunk) -> dict[str, Any]:
    """Arma el documento SOLO desde la fila. Debe ser idéntico al de la ingesta.

    Las 7 claves de ``ingest_document.py``: ni una de más (``embedding`` jamás sale de la
    base) ni una de menos, o el índice queda inconsistente con lo que produce el worker.
    """
    return {
        "text": chunk.text,
        "org_id": chunk.org_id,
        COLLECTION_FILTER_FIELD: chunk.collection_id,
        "source_id": chunk.source_id,
        "source_url": chunk.source_url,
        "chunk_index": chunk.chunk_index,
        "language": chunk.language,
    }


class BackfillSearchIndexUseCase:
    """Reindexa los chunks activos de un conjunto explícito de orgs."""

    def __init__(
        self,
        *,
        reader: ChunkIndexReaderPort,
        search: _SearchWriter,
        index_name: str = DEFAULT_INDEX,
    ) -> None:
        self._reader = reader
        self._search = search
        self._index = index_name

    async def run(self, *, org_ids: list[str]) -> BackfillReport:
        """Reindexa org por org y valida los conteos. Aborta ante cualquier discrepancia.

        Raises:
            RuntimeError: si lo indexado no coincide con lo esperado para alguna org.
                Es a propósito: un backfill que "termina bien" sin haber escrito nada es
                peor que uno que falla, porque nadie se entera hasta que BM25 sigue vacío.
        """
        report = BackfillReport()

        for org_id in org_ids:
            esperados = await self._reader.count_active_chunks(org_id)
            source_ids = await self._reader.list_source_ids(org_id)

            indexados = 0
            for source_id in source_ids:
                chunks = await self._reader.list_active_chunks(org_id, source_id)
                # UNA vez por source y ANTES de indexarla: deja la source en un estado
                # limpio sin tocar lo ya escrito para las otras.
                await self._search.delete_by_term(self._index, "source_id", source_id)
                for chunk in chunks:
                    await self._search.index(self._index, chunk.id, _to_document(chunk))
                    indexados += 1

            # Sin refresh, el count no ve lo recién escrito y el gate daría falso negativo.
            await self._search.refresh(self._index)
            await self._verificar(org_id, esperados=esperados, indexados=indexados)

            report.indexados_por_org[org_id] = indexados
            report.sources_por_org[org_id] = len(source_ids)

        return report

    async def _verificar(self, org_id: str, *, esperados: int, indexados: int) -> None:
        """Compara Postgres, lo escrito y lo que el índice realmente devuelve."""
        if indexados != esperados:
            raise RuntimeError(
                f"backfill inconsistente para org {org_id}: esperados {esperados} chunks "
                f"activos en Postgres pero se indexaron {indexados}. "
                "Causa típica: se perdió el GUC app.current_org_id en un COMMIT y la RLS "
                "devolvió 0 filas sin error."
            )

        # El filtro por término es el mismo que usa el retriever: contar sin filtros
        # consultaría TODO el índice, que es una fuga cross-tenant.
        en_indice = await self._search.count(self._index, {"org_id": org_id})
        if en_indice < indexados:
            raise RuntimeError(
                f"backfill inconsistente para org {org_id}: se indexaron {indexados} "
                f"documentos pero el índice reporta {en_indice}."
            )
