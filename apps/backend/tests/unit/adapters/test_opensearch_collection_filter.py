"""Unit tests: la rama LEXICA filtra por el conjunto de colecciones, o rechaza.

Spec: semantic-retrieval / hybrid-search-fusion (areas-niveles-proyectos-mvp1
      PR3, unidad 3.2)
Design D2, guarda 1: ``opensearch_adapter`` debe aprender ``terms`` para valores
lista **y debe rechazar** un filtro de coleccion ausente o ``None``.

POR QUE ESTA MITAD ES CRITICA Y NO UN DETALLE
----------------------------------------------
OpenSearch NO TIENE RLS. En la rama semantica, si el filtro de coleccion
desapareciera todavia queda la policy de Postgres conteniendo el resultado
dentro de la organizacion. Aca no queda nada: el indice ``mobeats-kb-chunks`` es
COMPARTIDO por todos los tenants, asi que una consulta sin filtro devuelve
documentos de otras organizaciones. Un mecanismo que cubre la mitad es peor que
ninguno, porque parece cubierto.

El precedente textual de "rechazar en vez de asumir" ya vive en este mismo
archivo, en ``count()``: *"contar sin filtros recorre el indice completo, que es
multi-tenant"*. Esta unidad lo extiende al camino de lectura del usuario.

TRES CASOS DISTINTOS QUE NO SE COLAPSAN
----------------------------------------
1. ``filters`` ausente / sin la clave de coleccion / con ``None``  -> RECHAZA.
   No se pudo tomar ninguna decision de alcance, asi que la consulta no debe
   correr.
2. ``filters`` con la clave y una lista VACIA -> corre y no matchea nada.
   Es el scope vacio de §5.3: 0 resultados con exito, no un error.
3. ``filters`` con la clave y una lista de ids -> ``terms``.

Colapsar 1 y 2 es el defecto exacto que se esta cerrando: si la clave
"desaparece" cuando el conjunto es vacio, la busqueda devuelve el indice entero.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
    COLLECTION_FILTER_FIELD,
    OpenSearchSearchAdapter,
)


def _adapter_with_captured_search() -> tuple[Any, MagicMock]:
    """Return (adapter, client_mock) with ``search`` capturing its body.

    ``get_mapping`` answers a HEALTHY mapping. These tests are about the shape of
    the query BODY, and every one of them makes ``search`` answer zero hits — the
    outcome the adapter now disambiguates by reading the live mapping. A healthy
    answer keeps that disambiguation out of the way; the stale case has its own
    file (``test_opensearch_stale_index_detection.py``).
    """
    client = MagicMock()
    client.search = AsyncMock(return_value={"hits": {"hits": []}})
    client.indices = MagicMock()
    client.indices.get_mapping = AsyncMock(
        return_value={"idx": {"mappings": {"properties": {COLLECTION_FILTER_FIELD: {}}}}}
    )
    adapter = OpenSearchSearchAdapter.__new__(OpenSearchSearchAdapter)
    adapter._client = client  # noqa: SLF001 - deliberate: no network in a unit test
    adapter._ensured_indices = {"idx"}  # noqa: SLF001
    adapter._read_path_verified_indices = set()  # noqa: SLF001
    return adapter, client


def _filter_clauses(client: MagicMock) -> list[dict[str, Any]]:
    body = client.search.call_args[1]["body"]
    return list(body["query"]["bool"].get("filter", []))


# ---------------------------------------------------------------------------
# 1. RECHAZO: sin decision de alcance, la consulta no corre
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_opensearch_rejects_missing_collection_filter() -> None:
    """Sin ``filters``, ``lexical_search`` MUST rechazar y MUST NOT consultar.

    La segunda mitad de la asercion es la que importa. Un ``raise`` que ocurre
    DESPUES de haber llamado al cliente ya filtro el indice completo hacia el
    proceso; lo que se exige es que la consulta no salga.
    """
    adapter, client = _adapter_with_captured_search()

    with pytest.raises(ValueError, match=COLLECTION_FILTER_FIELD):
        await adapter.lexical_search("idx", "cualquier cosa")

    client.search.assert_not_called()


@pytest.mark.asyncio
async def test_opensearch_rejects_filters_without_the_collection_key() -> None:
    """Un ``filters`` que trae ``org_id`` pero NO la coleccion MUST rechazar.

    Este es el caso realmente peligroso, y por eso es su propio test: filtrar
    por ``org_id`` solo se ve como una consulta filtrada. Contiene la fuga en el
    eje de organizacion y deja abierto el de carpeta, que es justamente el eje
    que este cambio existe para cerrar.
    """
    adapter, client = _adapter_with_captured_search()

    with pytest.raises(ValueError, match=COLLECTION_FILTER_FIELD):
        await adapter.lexical_search("idx", "q", filters={"org_id": "org-1"})

    client.search.assert_not_called()


@pytest.mark.asyncio
async def test_opensearch_rejects_none_collection_filter() -> None:
    """La clave presente con valor ``None`` MUST rechazar, igual que ausente.

    Mismo criterio que ``_resolve_collection_id`` le da a ``collection_id=""``: un
    valor falsy no es "ausente", es INVALIDO, y lo que hay que evitar es
    arrastrarlo a la consulta. Un ``None`` que llegara a ``{"term": {"collection_id":
    None}}`` es un error de OpenSearch en el mejor caso y una clausula ignorada
    en el peor.
    """
    adapter, client = _adapter_with_captured_search()

    with pytest.raises(ValueError, match=COLLECTION_FILTER_FIELD):
        await adapter.lexical_search(
            "idx", "q", filters={"org_id": "org-1", COLLECTION_FILTER_FIELD: None}
        )

    client.search.assert_not_called()


# ---------------------------------------------------------------------------
# 2. CONJUNTO VACIO: corre, y no matchea nada
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_opensearch_empty_collection_set_queries_and_matches_nothing() -> None:
    """Un conjunto VACIO corre la consulta con ``terms: []`` y devuelve ``[]``.

    Scope irresoluble y scope vacio son casos DISTINTOS
    (``general-query-scope §la-autorizacion-de-scope-es-explicita-y-fail-closed``)
    y MUST NOT colapsarse. El vacio es el §5.3 del Miembro sin ninguna carpeta
    habilitada: exito con 0 resultados.

    La clausula MUST seguir presente. Si desapareciera "porque no hay nada que
    filtrar", la consulta devolveria el indice entero — la fuga cross-tenant.
    """
    adapter, client = _adapter_with_captured_search()

    results = await adapter.lexical_search(
        "idx", "q", filters={"org_id": "org-1", COLLECTION_FILTER_FIELD: []}
    )

    assert results == []
    client.search.assert_called_once()
    clauses = _filter_clauses(client)
    assert {"terms": {COLLECTION_FILTER_FIELD: []}} in clauses, (
        "la clausula de coleccion MUST seguir en el body con el conjunto vacio; "
        f"got {clauses!r}. Si se omite, la busqueda recorre el indice completo."
    )


# ---------------------------------------------------------------------------
# 3. terms para listas, term para escalares
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_opensearch_emits_terms_for_a_list_valued_filter() -> None:
    """Una lista de ids se traduce a ``terms``, no a ``term``.

    ``{"term": {"collection_id": [a, b]}}`` no es un error de sintaxis en
    OpenSearch: ``term`` con un array matchea documentos cuyo valor sea ese
    array literal, o sea NINGUNO. Otra vez fail-closed y mudo — el usuario
    veria 0 hits lexicos sin ningun error. Por eso la asercion es sobre la
    forma del clause y no solo sobre que la llamada no lance.
    """
    adapter, client = _adapter_with_captured_search()
    ids = ["11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"]

    await adapter.lexical_search(
        "idx", "q", filters={"org_id": "org-1", COLLECTION_FILTER_FIELD: ids}
    )

    clauses = _filter_clauses(client)
    assert {"terms": {COLLECTION_FILTER_FIELD: ids}} in clauses, f"got {clauses!r}"
    assert not any("term" in c and COLLECTION_FILTER_FIELD in c.get("term", {}) for c in clauses), (
        f"un valor lista MUST NOT emitir `term`; got {clauses!r}"
    )


@pytest.mark.asyncio
async def test_opensearch_keeps_term_for_scalar_filters() -> None:
    """``org_id`` sigue siendo un escalar y sigue emitiendo ``term``.

    La generalizacion es por TIPO DE VALOR, no por nombre de campo: si fuera por
    nombre, cada campo nuevo tendria que acordarse de la regla.
    """
    adapter, client = _adapter_with_captured_search()

    await adapter.lexical_search(
        "idx", "q", filters={"org_id": "org-1", COLLECTION_FILTER_FIELD: ["c-1"]}
    )

    clauses = _filter_clauses(client)
    assert {"term": {"org_id": "org-1"}} in clauses, f"got {clauses!r}"


@pytest.mark.asyncio
async def test_opensearch_accepts_a_scalar_collection_id() -> None:
    """Un solo id como escalar sigue siendo una decision de alcance valida.

    El conjunto de un elemento es el caso de una consulta a UNA carpeta, y no
    hay ninguna razon de seguridad para exigir que venga envuelto en una lista.
    Lo que se rechaza es la AUSENCIA de decision, no su cardinalidad.
    """
    adapter, client = _adapter_with_captured_search()

    await adapter.lexical_search(
        "idx", "q", filters={"org_id": "org-1", COLLECTION_FILTER_FIELD: "c-1"}
    )

    clauses = _filter_clauses(client)
    assert {"term": {COLLECTION_FILTER_FIELD: "c-1"}} in clauses, f"got {clauses!r}"
