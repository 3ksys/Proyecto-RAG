"""OpenSearchSearchAdapter — implements SearchPort via opensearch-py AsyncOpenSearch.

Design decisions (bloque-4-embeddings):
  D5  — write-only scope in B4; lexical_search is implemented but not called until B5.
  D8  — dual-write: embed → persist_chunks → index (idempotent, doc_id = chunk.id).
  §3  — shared index "mobeats-kb-chunks", multi-tenant isolation via keyword filters.
  §10 — opensearch-py MUST stay confined to this module (import-linter enforced).

Mapping (per design §3):
  text          → type: text   (BM25 / standard analyzer)
  org_id        → type: keyword  (tenant isolation, exact filter)
  collection_id → type: keyword  (folder isolation — see below)
  source_id     → type: keyword
  language      → type: keyword
  chunk_index   → type: integer

Index idempotency: ensure_index() uses indices.create() with ignore=400 so it is safe
to call multiple times; an existing index (409/400 ResourceAlreadyExistsException) is
silently ignored.

THIS INDEX HAS NO RLS, SO THE FILTER IS THE ONLY BOUNDARY
----------------------------------------------------------
``mobeats-kb-chunks`` is SHARED by every tenant. In the semantic branch a lost
filter is still contained by the Postgres policy on ``chunks``; here nothing
contains it — an unfiltered query returns other organizations' documents. That
asymmetry is why ``lexical_search`` REJECTS a request with no collection filter
instead of running it (areas-niveles-proyectos-mvp1 PR3, design D2 guard 1),
using the same posture ``count()`` already took in this module.

THE INDEXED FIELD WAS RENAMED, AND A STALE INDEX FAILS LOUDLY
--------------------------------------------------------------
PR3 renamed the indexed field ``project_id`` → ``collection_id`` to match the
Postgres column. The rename is NOT free the way a column rename is: ``_MAPPING``
is only applied at CREATE time (``ignore=400``), so an index created before this
change keeps the old mapping, ``collection_id`` is unmapped, and a ``terms``
filter on it matches NOTHING. That failure is fail-CLOSED but MUTE — every
lexical search would return 0 hits and the retriever would degrade to
semantic-only without anybody noticing (``rag.lexical_degraded`` is a no-op with
``otel_enabled=False``, the code/chart default, and it would not even fire: no
exception is raised).

So ``ensure_index`` VERIFIES the mapping instead of assuming it, and raises with
the remediation. An existing deployment needs its index recreated and its
content re-indexed; that is an operational step, declared here rather than
discovered as "BM25 stopped contributing". The procedure is
``docs/setup/opensearch-index-mapping-drift-runbook.md``.

AND THE WRITE PATH ALONE WAS NOT ENOUGH — THE READ PATH NEVER GOT THERE
-----------------------------------------------------------------------
``ensure_index`` runs on INGESTION. A deployment that upgrades and then simply
serves questions never calls it, so the guard above could sit unexecuted for as
long as nobody uploads a document, while every ``/query`` quietly returned zero
lexical hits.

``lexical_search`` therefore disambiguates its own EMPTY result (see
``_assert_the_index_can_answer``) — without calling ``ensure_index``, which
CREATES and has no business on a user request. Hits prove the mapping, so the
check costs nothing on the hot path; only the ambiguous zero pays for the answer.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from opensearchpy import (
    AsyncHttpConnection,
    AsyncOpenSearch,
    AWSV4SignerAsyncAuth,
    NotFoundError,
)
from opentelemetry import trace

from mobeats_kb.ports.search_port import (  # explicit re-exports
    COLLECTION_FILTER_FIELD as COLLECTION_FILTER_FIELD,
)
from mobeats_kb.ports.search_port import DEFAULT_INDEX as DEFAULT_INDEX
from mobeats_kb.ports.search_port import SearchPort
from mobeats_kb.ports.search_port import (  # explicit re-export
    StaleSearchIndexError as StaleSearchIndexError,
)

# web-source-upload-and-delete (READ-003 + RELIABILITY-002 correction): this
# name is now IMPORTED from ports/search_port.py — the single shared authority
# both this adapter and application/use_cases/ingest_document.py reference —
# instead of being independently redefined here. Re-exported under the same
# `opensearch_adapter.DEFAULT_INDEX` path design.md's Named Authorities table
# names, so every existing caller (the DELETE route, tests) is unaffected.

# --- _bulk tuning -----------------------------------------------------------
#
# Batch by COUNT, not by bytes. Chunk text is already bounded upstream (the
# chunker targets ~512 tokens), so a fixed count keeps each request comfortably
# inside OpenSearch's 100 MB `http.max_content_length` without weighing every
# document. 500 is the low end of the usual 500-5000 guidance, chosen because
# dev is a ONE-NODE t3.small.search with 2 burstable vCPUs — the same domain
# that timed out under the old per-document loop. Bigger batches move the
# failure from "too many requests" to "one request too large to answer".
_BULK_BATCH_SIZE = 500

# Higher than the client default for the same reason ensure_index uses 120 s: a
# bulk write on a small burstable domain is slower than a query, and this is a
# background job, not a user request. Deliberately NOT the client-wide timeout —
# the retrieval path must keep failing fast so its own degradation stays snappy.
_BULK_TIMEOUT_S = 60

# ``COLLECTION_FILTER_FIELD`` is imported from ports/search_port.py above and
# re-exported under this module's path, exactly like ``DEFAULT_INDEX``: the
# mapping, the guard and the query below all read the SAME name the ingestion
# pipeline writes.

# Explicit mapping applied at index creation time (design §3).
_MAPPING: dict[str, Any] = {
    "mappings": {
        "properties": {
            "text": {"type": "text"},
            "org_id": {"type": "keyword"},
            COLLECTION_FILTER_FIELD: {"type": "keyword"},
            "source_id": {"type": "keyword"},
            # source_url is stored (not analyzed) so retrieval can cite lexical-only
            # hits (D-citas: source_url + chunk_index). B5 F3: the reranker reconstructs
            # a RetrievedChunk for chunks that hit ONLY in BM25 — without source_url in
            # the index those citations would be blank. keyword = exact, not tokenized.
            "source_url": {"type": "keyword"},
            "language": {"type": "keyword"},
            "chunk_index": {"type": "integer"},
        }
    }
}


#: Headers hop-by-hop (RFC 9110 §7.6.1). NO deben firmarse con SigV4: no describen el
#: mensaje de punta a punta y cualquier proxy puede reescribirlos entre que se firma y
#: que llega al destino.
_HOP_BY_HOP_HEADERS = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailer",
        "upgrade",
    }
)


def _is_an_empty_scope(value: Any) -> bool:
    """True only for an EMPTY COLLECTION SET — never for a scalar.

    Keyed on the value's type for the same reason the ``terms``/``term`` split
    is: by name, every set-valued field added later would have to remember the
    rule. A scalar collection id is a scope of one, not an empty scope, so a
    query that returns nothing for it IS ambiguous and must be disambiguated.
    """
    return isinstance(value, (list, tuple, set, frozenset)) and len(value) == 0


class _SigV4AuthWithoutHopByHopHeaders:
    """Envuelve el signer de opensearch-py para excluir headers hop-by-hop de la firma.

    POR QUÉ EXISTE — el 403 real de dev AWS:

        AuthorizationException(403, 'The request signature we calculated does not
        match the signature you provided...')

    Cadena de causa, verificada leyendo el código de las libs instaladas:

    1. `opensearchpy/_async/http_aiohttp.py` hace
       ``self.headers.setdefault("connection", "keep-alive")``.
    2. Esos headers se le pasan TAL CUAL al signer
       (``self._http_auth(method=..., url=..., body=..., headers=req_headers)``).
    3. botocore **no** excluye `connection` al firmar: su ``SIGNED_HEADERS_BLACKLIST``
       es solo ``['expect', 'transfer-encoding', 'user-agent', 'x-amzn-trace-id']``.
       Así que `connection` entra en ``SignedHeaders`` con el valor ``keep-alive``.
    4. aiohttp manda ``Connection: close`` en el cable.

    => Se firma un valor y se envía otro; el dominio recalcula la firma con lo que
    recibió y no matchea. El síntoma en producción NO es un error visible: el
    ``retriever`` atrapa la excepción y degrada a semantic-only, así que el RAG pierde
    el aporte de BM25 sin que nadie se entere (y OTel estaba entonces apagado en dev —hoy
    exporta a signoz-dev—, con lo cual el atributo ``rag.lexical_degraded`` tampoco se veía).

    El fix es sacar `connection` de lo que se firma, no forzar su valor: es hop-by-hop,
    firmarlo es incorrecto de entrada.
    """

    def __init__(self, signer: Any) -> None:
        self._signer = signer

    def __call__(
        self,
        method: str,
        url: str,
        body: Any = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, str]:
        signable = {
            name: value
            for name, value in (headers or {}).items()
            if name.lower() not in _HOP_BY_HOP_HEADERS
        }
        result: dict[str, str] = self._signer(method=method, url=url, body=body, headers=signable)
        return result


class OpenSearchSearchAdapter(SearchPort):
    """Async OpenSearch adapter for BM25 full-text indexing.

    Args:
        base_url: The full URL of the OpenSearch node, e.g.
            "http://opensearch-master:9200".  Injected by the worker composition
            root from ``settings.opensearch_url`` — NEVER hardcoded.
    """

    def __init__(
        self,
        *,
        base_url: str,
        use_ssl: bool = False,
        auth_mode: str = "none",
        aws_region: str = "us-east-1",
    ) -> None:
        self._base_url = base_url
        # B8 FIX (SigV4): pasar host+port SEPARADOS, NO la URL completa con ":443". El signer
        # AWSV4Signer de opensearch-py firma el header `host` tomándolo del netloc de la URL,
        # que conserva el ":443"; pero aiohttp manda `Host:` SIN el puerto default de https →
        # 403 "The request signature we calculated does not match". Con host+port como dict
        # (patrón de la guía oficial), opensearch-py omite el puerto default del Host canónico
        # y la firma matchea. Para http/none-mode (local) el puerto explícito 9200 es correcto.
        parsed = urlparse(base_url)
        os_host = parsed.hostname or base_url
        os_port = parsed.port or (443 if use_ssl else 9200)
        client_kwargs: dict[str, Any] = {
            "hosts": [{"host": os_host, "port": os_port}],
            "use_ssl": use_ssl,
            "verify_certs": use_ssl,
            "ssl_show_warn": False,
        }
        if auth_mode == "sigv4":
            # AWS managed OpenSearch domain (HTTPS-only + IAM). Sign each request with
            # SigV4 using the pod's IRSA credentials (boto3 default chain — NO static
            # keys). service "es" = managed domain (NOT "aoss"/Serverless). The signer
            # REQUIRES connection_class=AsyncHttpConnection (opensearch-py guides/auth).
            import boto3

            credentials = boto3.Session().get_credentials()
            # Envuelto para NO firmar el header hop-by-hop `connection` — sin esto el
            # dominio devuelve 403 y el retriever degrada a semantic-only en silencio.
            # Ver _SigV4AuthWithoutHopByHopHeaders para la cadena de causa completa.
            client_kwargs["http_auth"] = _SigV4AuthWithoutHopByHopHeaders(
                AWSV4SignerAsyncAuth(credentials, aws_region, "es")
            )
            client_kwargs["connection_class"] = AsyncHttpConnection
        else:
            # local/test: OpenSearch with security.disabled=true (plaintext, no auth).
            client_kwargs["http_auth"] = None
            client_kwargs["ssl_assert_hostname"] = False

        self._client = AsyncOpenSearch(**client_kwargs)
        # Cache of already-ensured index names for this adapter instance.
        # Avoids a round-trip on every index() call for known-good indices.
        self._ensured_indices: set[str] = set()
        # SEPARATE cache for the READ path, deliberately not shared with the one
        # above. `_ensured_indices` means "created AND verified", and it is what
        # `ensure_index` consults to decide it can skip `indices.create`. If a
        # read populated it, a later `index()` in the same process would trust a
        # creation that never happened. This one means only "the mapping of this
        # index was observed to carry the collection field", which is the sole
        # fact the read path establishes.
        self._read_path_verified_indices: set[str] = set()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def ensure_index(self, index_name: str) -> None:
        """Create the index with the BM25 + keyword mapping if it does not exist.

        Idempotent: if the index already exists the call is a no-op (no exception).
        Uses ``ignore=400`` so the ``ResourceAlreadyExistsException`` (HTTP 400) that
        OpenSearch returns on a duplicate create is silently swallowed.
        """
        if index_name in self._ensured_indices:
            return
        # request_timeout generoso SOLO acá: el default de opensearch-py es 10s, y crear
        # un índice en un dominio chico (dev es un t3.small.search de UN nodo, 2 vCPU
        # burstables) tarda más — alocar shards y actualizar el cluster state no es
        # instantáneo. Medido en dev: timeout a los 10.7s con el default.
        # NO se sube el timeout global del cliente a propósito: el camino de consulta lo
        # usa el retriever en cada request de usuario, y ahí un timeout largo significa
        # que la degradación a semantic-only tarda más en ocurrir, o sea peor latencia
        # percibida. La creación del índice es una operación de una sola vez.
        await self._client.indices.create(
            index=index_name, body=_MAPPING, ignore=400, request_timeout=120
        )
        await self._assert_collection_field_is_mapped(index_name)
        self._ensured_indices.add(index_name)

    async def _assert_collection_field_is_mapped(self, index_name: str) -> None:
        """Fail LOUDLY if an existing index predates the ``collection_id`` field.

        ``indices.create(..., ignore=400)`` is a no-op on an existing index, so
        it does NOT apply ``_MAPPING`` to one that already exists. Without this
        check, an index created before PR3 would leave ``collection_id``
        unmapped, the ``terms`` filter would match nothing, and every lexical
        search would return 0 hits — with no exception, no log and no span,
        because the retriever only reports a DEGRADED lexical branch when the
        call RAISES.

        One round trip per index per process (``_ensured_indices`` caches the
        result). ``lexical_search`` does NOT call ``ensure_index`` — see
        ``_assert_the_index_can_answer`` for how the read path establishes the
        same fact without ever creating anything.
        """
        await self._raise_if_collection_field_is_unmapped(index_name)

    async def _raise_if_collection_field_is_unmapped(self, index_name: str) -> None:
        """Read the live mapping and raise ``StaleSearchIndexError`` if the field is absent.

        Read-only by construction: ``indices.get_mapping`` is a GET. It is the
        shared half of the write-path guard above and the read-path guard below,
        so the two can never disagree about what "stale" means or about what the
        operator is told to do.
        """
        resp = await self._client.indices.get_mapping(index=index_name)
        props = resp[index_name]["mappings"].get("properties", {})
        if COLLECTION_FILTER_FIELD not in props:
            raise StaleSearchIndexError(
                f"index {index_name!r} has no {COLLECTION_FILTER_FIELD!r} field in its "
                "mapping. It was created before the field was renamed from "
                "'project_id', and `indices.create(ignore=400)` does not update an "
                "existing mapping. A `terms` filter on an unmapped field matches "
                "NOTHING, so leaving this would make every lexical search return 0 "
                "hits silently. Recreate the index and re-index its content "
                "(backfill_search_index) before serving retrieval. Runbook: "
                "docs/setup/opensearch-index-mapping-drift-runbook.md."
            )

    async def _assert_the_index_can_answer(self, index_name: str) -> None:
        """Disambiguate an EMPTY lexical result: stale index, or nothing matched?

        WHY THIS IS NOT ``ensure_index``, AND WHY THE DISTINCTION IS NOT PEDANTRY
        ------------------------------------------------------------------------
        ``ensure_index`` CREATES. Putting it on the read path would let an
        ordinary user query bring the shared multi-tenant index into existence,
        and would populate ``_ensured_indices`` — the cache the write path
        consults before deciding it no longer has to create anything. This
        method only GETs a mapping and only writes to its own cache. The reason
        ``ensure_index`` was kept off the read path is untouched.

        WHY IT HANGS OFF THE EMPTY RESULT
        ---------------------------------
        A non-empty result already PROVES the mapping: a hit can only come back
        if the collection clause matched, and it cannot match on an unmapped
        field. Zero hits is the only ambiguous outcome, so it is the only one
        worth a round trip — and disambiguating it is precisely the requirement
        ("index cannot answer" and "BM25 found nothing" MUST NOT collapse).

        Cost: zero on any query that returns hits; ONE round trip per index per
        process on a healthy index that happens to answer nothing; one per query
        while the index really is stale, which is a state that needs to be loud
        rather than cheap.

        Only the HEALTHY verdict is cached. Caching the failure would silence the
        second query — the defect again — and would also force a pod restart
        after an operator fixed the index.
        """
        if index_name in self._read_path_verified_indices:
            return
        await self._raise_if_collection_field_is_unmapped(index_name)
        self._read_path_verified_indices.add(index_name)

    # ------------------------------------------------------------------
    # SearchPort implementation
    # ------------------------------------------------------------------

    async def index(
        self,
        index_name: str,
        doc_id: str,
        document: dict[str, Any],
    ) -> None:
        """Index a document with the given doc_id.

        Ensures the index exists (idempotent) before writing.  The document is stored
        verbatim — no extra fields are injected by the adapter (spec §metadata-multi-
        tenant-en-cada-documento: "SHOULD NOT add fields outside the contract").
        """
        await self.ensure_index(index_name)
        await self._client.index(
            index=index_name,
            id=doc_id,
            body=document,
        )

    async def index_bulk(
        self,
        index_name: str,
        documents: list[tuple[str, dict[str, Any]]],
    ) -> None:
        """Index many documents via the ``_bulk`` API instead of one PUT each.

        Replaces the per-chunk loop that produced 8,485 sequential round-trips
        for a single document on 2026-08-16 and ended in a ``ConnectionTimeout``
        that left the index half-written. See ``SearchPort.index_bulk``.

        PARTIAL FAILURE IS THE WHOLE POINT OF THE ERROR CHECK BELOW. ``_bulk``
        answers HTTP 200 even when individual items fail — a rejected mapping, a
        full disk, a shard in read-only mode. Returning normally on that response
        would report a fully indexed document while silently dropping part of it,
        which is exactly the failure mode this method was written to remove.
        Raising instead hands control to the caller's best-effort degradation,
        which at least LOGS that BM25 is incomplete.
        """
        if not documents:
            return
        await self.ensure_index(index_name)

        for start in range(0, len(documents), _BULK_BATCH_SIZE):
            batch = documents[start : start + _BULK_BATCH_SIZE]
            body: list[dict[str, Any]] = []
            for doc_id, document in batch:
                body.append({"index": {"_index": index_name, "_id": doc_id}})
                body.append(document)

            response = await self._client.bulk(body=body, request_timeout=_BULK_TIMEOUT_S)

            if response.get("errors"):
                failures = [
                    item["index"]["error"]
                    for item in response.get("items", [])
                    if item.get("index", {}).get("error")
                ]
                raise RuntimeError(
                    f"_bulk reported {len(failures)} failed item(s) out of {len(batch)} "
                    f"for index {index_name!r} (HTTP 200 with per-item errors). "
                    f"First: {failures[0] if failures else 'unknown'}"
                )

    async def delete(self, index_name: str, doc_id: str) -> None:
        """Delete a document by id.

        Idempotent: if the document does not exist no exception is raised.
        ``NotFoundError`` (404) is silently ignored per spec
        §delete-elimina-documento-del-indice.
        """
        try:
            await self._client.delete(index=index_name, id=doc_id)
        except NotFoundError:
            # Document does not exist — that is fine; the operation is idempotent.
            pass

    async def count(self, index_name: str, filters: dict[str, Any]) -> int:
        """Cuántos documentos matchean los ``filters`` (términos exactos).

        ``filters`` es OBLIGATORIO y no admite vacío a propósito: un count sin filtros
        recorre TODO el índice, que es compartido por todos los tenants — usarlo para
        "verificar el backfill" sería leer datos de otras organizaciones. Se filtra con
        los mismos ``term`` que usa el retriever.
        """
        if not filters:
            raise ValueError(
                "count() exige filters: contar sin filtros recorre el índice completo, "
                "que es multi-tenant."
            )
        await self.ensure_index(index_name)
        body = {"query": {"bool": {"filter": [{"term": {k: v}} for k, v in filters.items()]}}}
        result = await self._client.count(index=index_name, body=body)
        return int(result["count"])

    async def refresh(self, index_name: str) -> None:
        """Hace visibles a la búsqueda los documentos recién escritos.

        OpenSearch indexa near-real-time: sin un refresh explícito, un ``count`` inmediato
        después de escribir puede devolver de menos y hacer fallar una verificación que en
        realidad estaba bien.
        """
        await self._client.indices.refresh(index=index_name)

    async def delete_by_term(
        self,
        index_name: str,
        field: str,
        value: Any,
    ) -> int:
        """Delete every document where ``field == value`` (exact keyword match).

        Uses OpenSearch ``delete_by_query`` with ``refresh=True`` so the deletion is
        immediately visible to subsequent searches/indexing, and ``conflicts="proceed"``
        to tolerate concurrent version conflicts. Returns the number of docs deleted.

        This is what keeps OpenSearch consistent with PG across re-ingestion: chunk ids
        are fresh per version, so the pipeline clears a source's docs (by source_id)
        before re-indexing the new tanda — otherwise old-version docs would orphan.
        """
        await self.ensure_index(index_name)
        # Refresh FIRST so docs indexed moments ago (e.g. the previous version in a
        # back-to-back re-ingestion) are visible to delete_by_query. Without this, very
        # recent docs sit in the in-memory buffer and SURVIVE the delete (orphans) —
        # delete_by_query(refresh=True) only refreshes AFTER deleting, not before.
        await self._client.indices.refresh(index=index_name)
        resp = await self._client.delete_by_query(
            index=index_name,
            body={"query": {"term": {field: value}}},
            refresh=True,
            conflicts="proceed",
        )
        return int(resp.get("deleted", 0))

    async def lexical_search(
        self,
        index_name: str,
        query: str,
        size: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """BM25 full-text search over the given index.

        In B4 this method is implemented but NOT invoked by the ingestion pipeline
        (D5 — write-only scope; its use is deferred to B5 retrieval).

        ``filters`` is MANDATORY and MUST carry ``COLLECTION_FILTER_FIELD``. See
        the module docstring: this index has no RLS, so that clause is the only
        thing between a caller and every other tenant's documents.

        Each key→value pair becomes a clause in a ``bool.filter`` context:
        ``terms`` when the value is a sequence of ids, ``term`` when it is a
        scalar. The distinction is by VALUE TYPE, not by field name — keyed on
        the name, every new set-valued field would have to remember the rule.

        Raises:
            ValueError: if ``filters`` is missing, does not carry the collection
                field, or carries it as ``None``. An EMPTY collection set is
                accepted and matches nothing: "no scope could be resolved" and
                "the resolved scope is empty" are different facts and MUST NOT
                collapse (``general-query-scope
                §la-autorizacion-de-scope-es-explicita-y-fail-closed``).
        """
        # Rejected BEFORE the request is built, so a caller with no scope
        # decision never reaches the network. A raise placed after the call
        # would already have read the whole shared index into this process.
        if not filters or filters.get(COLLECTION_FILTER_FIELD) is None:
            raise ValueError(
                f"lexical_search exige un filtro {COLLECTION_FILTER_FIELD!r}: este "
                "indice es multi-tenant y no tiene RLS, asi que una busqueda sin el "
                "devuelve documentos de otras organizaciones y de otras carpetas. "
                "Un conjunto VACIO es valido (0 resultados); lo que se rechaza es la "
                "ausencia de decision de alcance."
            )

        must: list[dict[str, Any]] = [{"match": {"text": query}}]
        filter_clauses: list[dict[str, Any]] = []

        for field, value in filters.items():
            if isinstance(value, (list, tuple, set, frozenset)):
                # `term` with an array matches documents whose value IS that
                # array, i.e. none of them. It is not a syntax error, so the
                # wrong clause here would be fail-closed and MUTE.
                filter_clauses.append({"terms": {field: list(value)}})
            else:
                filter_clauses.append({"term": {field: value}})

        body: dict[str, Any] = {
            "query": {
                "bool": {
                    "must": must,
                    # No `if filter_clauses` guard: the collection clause is
                    # guaranteed present by the check above, so an empty
                    # `filter` list is unreachable. The old conditional is what
                    # would drop the clause when the set was empty.
                    "filter": filter_clauses,
                }
            },
            "size": size,
        }

        resp = await self._client.search(index=index_name, body=body)
        hits = resp["hits"]["hits"]

        # An empty answer has more than one cause, and until here they were
        # indistinguishable — including the one that means the hybrid half of
        # the RAG is dead. Resolve it now, while the reason is still knowable.
        #
        # An empty REQUESTED SCOPE is excluded because its zero is already
        # explained: `terms: []` matches nothing by construction (the member with
        # no folder enabled). Raising there would turn a legitimate fail-closed
        # authorization outcome into an infrastructure error.
        if not hits and not _is_an_empty_scope(filters[COLLECTION_FILTER_FIELD]):
            await self._assert_the_index_can_answer(index_name)

        # paralelo-retrieval-y-conteo-fuentes: the server's own search time, on the
        # CURRENT span (``rag.lexical_search`` when the retriever calls). Set only
        # here, after the stale-index check, so a degraded lexical branch never
        # carries it; a missing or non-int ``took`` leaves it absent, never ``0``.
        # The span duration minus ``took`` is connection + TLS + SigV4.
        took = resp.get("took")
        if isinstance(took, int) and not isinstance(took, bool):
            trace.get_current_span().set_attribute("opensearch.took_ms", took)

        # B5 F3: include "_id" as "id" key so the reranker can map lexical hits back to
        # chunk_id. This is additive — existing callers that ignore extra keys are unaffected.
        return [{**hit["_source"], "id": hit["_id"]} for hit in hits]
