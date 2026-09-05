"""Unit tests del backfill de chunks a OpenSearch.

POR QUÉ EXISTE EL BACKFILL
--------------------------
El bug de firma SigV4 (corregido en `_SigV4AuthWithoutHopByHopHeaders`) rompía las DOS
puntas contra el dominio de AWS: el worker no podía indexar (403) y el retriever no podía
buscar (403, degradaba a semantic-only). Resultado: el índice `mobeats-kb-chunks` NUNCA
se creó y el corpus vive solo en Postgres. Con la firma arreglada, BM25 sigue sin nada
que matchear hasta que se backfillee.

LAS INVARIANTES QUE SE FIJAN ACÁ salieron de una revisión adversarial del diseño; cada
una corresponde a un modo de falla concreto que NO es ruidoso:

1. El documento se arma con las columnas de la FILA, nunca con la variable del loop.
   La RLS aísla por org pero NO por project, así que usar la variable de scope mezcla
   proyectos dentro del mismo org sin ningún error.
2. La unidad de trabajo es la SOURCE completa, no una página de chunks. Paginar por chunk
   mezcla sources, y entonces el `delete_by_term(source_id)` de una página borra lo que la
   página anterior acaba de indexar.
3. El conteo es un GATE del proceso. El modo de falla más probable (GUC perdido en el
   COMMIT → 0 filas sin error) termina en "listo, exit 0" sin haber indexado nada.
"""

from __future__ import annotations

from typing import Any

import pytest

from mobeats_kb.application.use_cases.backfill_search_index import (
    BackfillReport,
    BackfillSearchIndexUseCase,
)
from mobeats_kb.ports.chunk_index_reader_port import IndexableChunk
from mobeats_kb.ports.search_port import COLLECTION_FILTER_FIELD

_ORG_A = "11111111-1111-1111-1111-111111111111"
_ORG_B = "22222222-2222-2222-2222-222222222222"
_PROJ_1 = "33333333-3333-3333-3333-333333333333"
_PROJ_2 = "44444444-4444-4444-4444-444444444444"


def _chunk(
    chunk_id: str, *, org: str = _ORG_A, proj: str = _PROJ_1, src: str = "s1"
) -> IndexableChunk:
    return IndexableChunk(
        id=chunk_id,
        org_id=org,
        collection_id=proj,
        source_id=src,
        text=f"texto de {chunk_id}",
        source_url=f"https://x/{src}",
        chunk_index=0,
        language="es",
    )


class _FakeReader:
    """Lector en memoria. Registra el org con el que se lo consultó."""

    def __init__(self, por_org: dict[str, dict[str, list[IndexableChunk]]]) -> None:
        self._por_org = por_org
        self.orgs_consultados: list[str] = []

    async def list_source_ids(self, org_id: str) -> list[str]:
        self.orgs_consultados.append(org_id)
        return list(self._por_org.get(org_id, {}))

    async def list_active_chunks(self, org_id: str, source_id: str) -> list[IndexableChunk]:
        return list(self._por_org.get(org_id, {}).get(source_id, []))

    async def count_active_chunks(self, org_id: str) -> int:
        return sum(len(v) for v in self._por_org.get(org_id, {}).values())


class _FakeSearch:
    """SearchPort en memoria que registra el ORDEN de las operaciones."""

    def __init__(self, *, fallar_en: set[str] | None = None) -> None:
        self.docs: dict[str, dict[str, Any]] = {}
        self.operaciones: list[tuple[str, str]] = []
        self._fallar_en = fallar_en or set()

    async def index(self, index_name: str, doc_id: str, document: dict[str, Any]) -> None:
        if doc_id in self._fallar_en:
            raise RuntimeError(f"fallo indexando {doc_id}")
        self.operaciones.append(("index", doc_id))
        self.docs[doc_id] = document

    async def delete_by_term(self, index_name: str, field: str, value: Any) -> int:
        self.operaciones.append(("delete_by_term", str(value)))
        borrados = [k for k, d in self.docs.items() if d.get(field) == value]
        for k in borrados:
            del self.docs[k]
        return len(borrados)

    async def count(self, index_name: str, filters: dict[str, Any]) -> int:
        return sum(1 for d in self.docs.values() if all(d.get(k) == v for k, v in filters.items()))

    async def refresh(self, index_name: str) -> None:
        self.operaciones.append(("refresh", index_name))


def _uc(reader: _FakeReader, search: _FakeSearch) -> BackfillSearchIndexUseCase:
    return BackfillSearchIndexUseCase(reader=reader, search=search)


# =============================================================================
# INVARIANTE 1 — el documento sale de la FILA, no de la variable del loop
# =============================================================================


async def test_documento_usa_los_ids_de_la_fila_no_los_del_loop() -> None:
    """La RLS aísla por org pero NO por project: usar la variable de scope mezcla proyectos.

    El org A tiene chunks de DOS colecciones. Si el use case arma el doc con un
    collection_id de scope, ambos quedarían bajo el mismo — y sin ningún error.
    """
    reader = _FakeReader({_ORG_A: {"s1": [_chunk("c1", proj=_PROJ_1), _chunk("c2", proj=_PROJ_2)]}})
    search = _FakeSearch()

    await _uc(reader, search).run(org_ids=[_ORG_A])

    assert search.docs["c1"][COLLECTION_FILTER_FIELD] == _PROJ_1
    assert search.docs["c2"][COLLECTION_FILTER_FIELD] == _PROJ_2


async def test_documento_tiene_exactamente_los_campos_de_la_ingesta() -> None:
    """Debe ser IDÉNTICO al que produce la ingesta normal, o el índice queda inconsistente.

    Las 7 claves de ingest_document.py. Ni una de más (`embedding` jamás), ni una de menos.
    """
    reader = _FakeReader({_ORG_A: {"s1": [_chunk("c1")]}})
    search = _FakeSearch()

    await _uc(reader, search).run(org_ids=[_ORG_A])

    assert set(search.docs["c1"]) == {
        "text",
        "org_id",
        COLLECTION_FILTER_FIELD,
        "source_id",
        "source_url",
        "chunk_index",
        "language",
    }


async def test_doc_id_es_el_id_del_chunk() -> None:
    """Mismo doc_id que la ingesta → reindexar SOBREESCRIBE en vez de duplicar."""
    reader = _FakeReader({_ORG_A: {"s1": [_chunk("chunk-uuid-1")]}})
    search = _FakeSearch()

    await _uc(reader, search).run(org_ids=[_ORG_A])

    assert "chunk-uuid-1" in search.docs


# =============================================================================
# INVARIANTE 2 — unidad de trabajo = SOURCE completa
# =============================================================================


async def test_borra_por_source_una_sola_vez_y_antes_de_indexarla() -> None:
    """El delete va UNA vez por source y ANTES de sus chunks.

    Si se llamara por página (o por chunk), borraría lo que el propio backfill acaba de
    indexar para esa misma source.
    """
    reader = _FakeReader({_ORG_A: {"s1": [_chunk("c1"), _chunk("c2"), _chunk("c3")]}})
    search = _FakeSearch()

    await _uc(reader, search).run(org_ids=[_ORG_A])

    ops = [o for o in search.operaciones if o[0] != "refresh"]
    assert ops[0] == ("delete_by_term", "s1")
    assert [o[0] for o in ops[1:]] == ["index", "index", "index"]
    assert sum(1 for o in ops if o[0] == "delete_by_term") == 1


async def test_los_chunks_de_una_source_sobreviven_al_procesar_la_siguiente() -> None:
    """El delete de s2 no puede llevarse los docs de s1 — el bug clásico de paginar."""
    reader = _FakeReader({_ORG_A: {"s1": [_chunk("c1", src="s1")], "s2": [_chunk("c2", src="s2")]}})
    search = _FakeSearch()

    await _uc(reader, search).run(org_ids=[_ORG_A])

    assert set(search.docs) == {"c1", "c2"}


# =============================================================================
# INVARIANTE 3 — el conteo es un GATE, no un mensaje
# =============================================================================


async def test_falla_ruidosamente_si_indexo_menos_de_lo_esperado() -> None:
    """EL modo de falla silencioso: leer 0 filas por perder el GUC y salir con éxito.

    Se simula con un reader que dice 'hay 3' pero devuelve 1.
    """
    reader = _FakeReader({_ORG_A: {"s1": [_chunk("c1")]}})
    reader.count_active_chunks = lambda org_id: _async(3)  # type: ignore[assignment]
    search = _FakeSearch()

    with pytest.raises(RuntimeError, match="esperados 3"):
        await _uc(reader, search).run(org_ids=[_ORG_A])


async def test_refresca_el_indice_antes_de_contar() -> None:
    """Sin refresh, el count de OpenSearch no ve lo recién escrito y el gate da falso negativo."""
    reader = _FakeReader({_ORG_A: {"s1": [_chunk("c1")]}})
    search = _FakeSearch()

    await _uc(reader, search).run(org_ids=[_ORG_A])

    tipos = [o[0] for o in search.operaciones]
    assert "refresh" in tipos
    assert tipos.index("refresh") > tipos.index("index")


async def test_reporta_lo_indexado_por_org() -> None:
    """El reporte es la evidencia de la corrida; sin números no se puede auditar."""
    reader = _FakeReader(
        {
            _ORG_A: {"s1": [_chunk("c1"), _chunk("c2")]},
            _ORG_B: {"s3": [_chunk("c3", org=_ORG_B)]},
        }
    )
    search = _FakeSearch()

    reporte = await _uc(reader, search).run(org_ids=[_ORG_A, _ORG_B])

    assert isinstance(reporte, BackfillReport)
    assert reporte.indexados_por_org == {_ORG_A: 2, _ORG_B: 1}
    assert reporte.total_indexado == 3


async def test_una_org_sin_chunks_no_es_error() -> None:
    """Una org vacía es legítima; el gate compara contra lo esperado, que es 0."""
    reader = _FakeReader({_ORG_A: {}})
    search = _FakeSearch()

    reporte = await _uc(reader, search).run(org_ids=[_ORG_A])

    assert reporte.total_indexado == 0


# =============================================================================
# Aislamiento entre orgs
# =============================================================================


async def test_consulta_cada_org_por_separado() -> None:
    """El GUC es por org: una sola query para todas leería 0 filas (fail-closed)."""
    reader = _FakeReader({_ORG_A: {}, _ORG_B: {}})
    search = _FakeSearch()

    await _uc(reader, search).run(org_ids=[_ORG_A, _ORG_B])

    assert reader.orgs_consultados == [_ORG_A, _ORG_B]


async def test_un_fallo_de_indexado_aborta_en_vez_de_seguir() -> None:
    """Seguir dejaría el índice a medias y el gate lo reportaría recién al final.

    Abortar temprano deja el error pegado a la source que lo causó.
    """
    reader = _FakeReader({_ORG_A: {"s1": [_chunk("c1"), _chunk("c2")]}})
    search = _FakeSearch(fallar_en={"c2"})

    with pytest.raises(RuntimeError, match="fallo indexando c2"):
        await _uc(reader, search).run(org_ids=[_ORG_A])


def _async(value: Any) -> Any:
    async def _inner() -> Any:
        return value

    return _inner()
