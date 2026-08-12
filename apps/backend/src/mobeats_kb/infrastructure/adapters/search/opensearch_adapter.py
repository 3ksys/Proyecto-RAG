"""OpenSearchSearchAdapter — implements SearchPort via opensearch-py AsyncOpenSearch.

Design decisions (bloque-4-embeddings):
  D5  — write-only scope in B4; lexical_search is implemented but not called until B5.
  D8  — dual-write: embed → persist_chunks → index (idempotent, doc_id = chunk.id).
  §3  — shared index "mobeats-kb-chunks", multi-tenant isolation via keyword filters.
  §10 — opensearch-py MUST stay confined to this module (import-linter enforced).

Mapping (per design §3):
  text        → type: text   (BM25 / standard analyzer)
  org_id      → type: keyword  (tenant isolation, exact filter)
  project_id  → type: keyword
  source_id   → type: keyword
  language    → type: keyword
  chunk_index → type: integer

Index idempotency: ensure_index() uses indices.create() with ignore=400 so it is safe
to call multiple times; an existing index (409/400 ResourceAlreadyExistsException) is
silently ignored.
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

from mobeats_kb.ports.search_port import DEFAULT_INDEX as DEFAULT_INDEX  # explicit re-export
from mobeats_kb.ports.search_port import SearchPort

# web-source-upload-and-delete (READ-003 + RELIABILITY-002 correction): this
# name is now IMPORTED from ports/search_port.py — the single shared authority
# both this adapter and application/use_cases/ingest_document.py reference —
# instead of being independently redefined here. Re-exported under the same
# `opensearch_adapter.DEFAULT_INDEX` path design.md's Named Authorities table
# names, so every existing caller (the DELETE route, tests) is unaffected.

# Explicit mapping applied at index creation time (design §3).
_MAPPING: dict[str, Any] = {
    "mappings": {
        "properties": {
            "text": {"type": "text"},
            "org_id": {"type": "keyword"},
            "project_id": {"type": "keyword"},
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
    el aporte de BM25 sin que nadie se entere (y OTel está apagado en dev, con lo cual
    el atributo ``rag.lexical_degraded`` tampoco se ve).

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
        self._ensured_indices.add(index_name)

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

        Returns a list of ``_source`` dicts for the top-``size`` hits, optionally
        narrowed by ``filters`` (each key→value pair becomes a ``term`` clause in a
        ``bool.filter`` context for exact keyword matching — the multi-tenant pattern).
        """
        must: list[dict[str, Any]] = [{"match": {"text": query}}]
        filter_clauses: list[dict[str, Any]] = []

        if filters:
            for field, value in filters.items():
                filter_clauses.append({"term": {field: value}})

        body: dict[str, Any] = {
            "query": {
                "bool": {
                    "must": must,
                    **({"filter": filter_clauses} if filter_clauses else {}),
                }
            },
            "size": size,
        }

        resp = await self._client.search(index=index_name, body=body)
        # B5 F3: include "_id" as "id" key so the reranker can map lexical hits back to
        # chunk_id. This is additive — existing callers that ignore extra keys are unaffected.
        return [{**hit["_source"], "id": hit["_id"]} for hit in resp["hits"]["hits"]]
