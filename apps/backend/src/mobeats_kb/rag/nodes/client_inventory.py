"""client_inventory — RAG node that answers "which client documents exist?" from SQL.

Factory: ``make_client_inventory(reader) -> async node callable``.

Spec: client-document-inventory (§formato-deterministico-del-inventario,
§respuestas-vacias-explicitas-sin-eco, §el-filtro-por-cliente-no-es-un-oraculo,
§forma-de-la-respuesta-del-inventario, §aclaracion-de-catalogo-incompleto-acotada-al-alcance).
Design: D1, D4, D13, D14, D15 and "Contrato de respuesta".

The node reads EXACTLY ``state["collection_ids"]`` (the turn's authorized and selected
scope) through a ``ClientInventoryReaderPort`` bound to the T1 connection, and renders
deterministic Markdown. It calls no LLM.

NOT AN ORACLE
-------------
The reader matches ``client_mention`` only against clients reachable through live
sources of the scope, so a client that exists only outside the scope and a client that
does not exist both come back as "no clients". ``render_inventory`` never receives the
mention, so it cannot echo it: the two answers are byte-identical.

SPAN
----
``rag.client_inventory`` carries counts and flags only. Never a client name, a document
name or the mention.

Hexagonal rule: MUST NOT import mobeats_kb.infrastructure or any vendor SDK.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from opentelemetry import trace

from mobeats_kb.domain.value_objects.client_name import normalize_client_name
from mobeats_kb.rag.state import RAGState

if TYPE_CHECKING:
    from mobeats_kb.ports.client_inventory_port import (
        ClientInventoryReaderPort,
        InventoryClient,
        InventoryResult,
    )

_TRACER_NAME = __name__

#: Documents listed per client; the rest is summarized as "y N más".
MAX_DOCUMENTS_PER_CLIENT = 10

_HEADER = "Estos son los documentos de clientes en las áreas a las que tenés acceso:"
_EMPTY = "No hay documentos de clientes en las áreas a las que tenés acceso."
_EMPTY_FILTERED = "No encontré documentos de ese cliente en las áreas a las que tenés acceso."
_INCOMPLETE_NOTE = (
    "_El catálogo de clientes todavía se está completando: "
    "puede haber documentos que aún no aparezcan._"
)

# \ * _ [ ] ( ) < > # | ! and the backtick: every character that can open or close
# Markdown syntax inside the heading or the link text.
_MARKDOWN_SPECIALS = re.compile(r"([\\*_\[\]()<>#|!`])")
_WHITESPACE = re.compile(r"\s+")

# The three openers of a GFM literal autolink (remark-gfm): ``www.``, ``http(s)://`` and the
# ``@`` of an e-mail. A backslash escape does NOT defuse them (measured against the real
# react-markdown + remark-gfm: the escape is resolved at parse time and the autolink pass
# still sees ``www.x``), so a zero-width space is inserted INSIDE the pattern instead: it is
# not part of the opener (``ww<ZWSP>w.``, ``http:<ZWSP>//``, ``<ZWSP>@``), so no link is
# formed, and it renders invisibly. After ``www.`` it would NOT work: it is a valid domain
# character.
# ``www`` is matched anywhere (a ``.`` before it counts as a word boundary for micromark).
_ZWSP = "\u200b"
_AUTOLINK_WWW = re.compile(r"(?i)(ww)(w\.)")
_AUTOLINK_SCHEME = re.compile(r"(?i)(https?):(?=//)")
_AUTOLINK_AT = re.compile(r"@")


def _escape(text: str) -> str:
    """One line of Markdown-safe text: whitespace runs collapse, specials are escaped."""
    return _MARKDOWN_SPECIALS.sub(r"\\\1", _WHITESPACE.sub(" ", text).strip())


def _escape_name(text: str) -> str:
    """``_escape`` plus a zero-width space inside autolink openers, for names OUTSIDE link text.

    A client name comes from a document. In bold, ``www.x.com`` / ``http://x`` / ``a@b.c``
    would render as a clickable external link; inside a link's text remark-gfm never
    autolinks, so document names (always in link text) do not need this.
    """
    escaped = _escape(text)
    escaped = _AUTOLINK_WWW.sub(r"\1" + _ZWSP + r"\2", escaped)
    escaped = _AUTOLINK_SCHEME.sub(r"\1:" + _ZWSP, escaped)
    return _AUTOLINK_AT.sub(_ZWSP + "@", escaped)


def _client_key(client: InventoryClient) -> tuple[str, str, str]:
    return (normalize_client_name(client.canonical_name), client.canonical_name, client.client_id)


def render_inventory(result: InventoryResult, *, filtered: bool) -> str:
    """The deterministic answer for ``result``.

    ``filtered`` only chooses between the two empty copies; it never carries the
    mention. The same ``result`` in any order renders the same bytes.
    """
    if not result.clients:
        body = _EMPTY_FILTERED if filtered else _EMPTY
    else:
        lines = [_HEADER]
        for client in sorted(result.clients, key=_client_key):
            documents = sorted(client.documents, key=lambda d: (d.name.casefold(), d.source_id))
            lines.append("")
            lines.append(f"**{_escape_name(client.canonical_name)}** ({len(documents)})")
            lines.extend(
                f"- [{_escape(doc.name)}](#kb-source/{doc.source_id})"
                for doc in documents[:MAX_DOCUMENTS_PER_CLIENT]
            )
            rest = len(documents) - MAX_DOCUMENTS_PER_CLIENT
            if rest > 0:
                lines.append(f"- y {rest} más")
        body = "\n".join(lines)
    if result.catalog_incomplete:
        body = f"{body}\n\n{_INCOMPLETE_NOTE}"
    return body


def make_client_inventory(
    reader: ClientInventoryReaderPort,
) -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Return an async RAG node that lists the client documents of the turn's scope.

    Returns:
        An async callable node returning ``{"answer", "sources": [], "confidence": None,
        "source_collection_ids"}`` — a full terminal state update, with NO ``usage`` key.
    """

    async def client_inventory(state: RAGState) -> dict[str, Any]:
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("rag.client_inventory") as span:
            span.set_attribute("rag.node", "client_inventory")
            mention = state.get("client_mention")
            result = await reader.read(state["collection_ids"], mention)

            documents = {doc.source_id: doc for c in result.clients for doc in c.documents}
            # Provenance covers EVERY counted document, including the ones summarized as
            # "y N más": a shared conversation must stay hidden from whoever cannot read them.
            collections = tuple(sorted({doc.collection_id for doc in documents.values()}))

            filtered = mention is not None
            span.set_attribute("rag.client_inventory.clients", len(result.clients))
            span.set_attribute("rag.client_inventory.documents", len(documents))
            span.set_attribute("rag.client_inventory.partial", result.catalog_incomplete)
            span.set_attribute("rag.client_inventory.filtered", filtered)
            matched = len(result.clients) if filtered else 0
            span.set_attribute("rag.client_inventory.matched", matched)
            return {
                "answer": render_inventory(result, filtered=filtered),
                "sources": [],
                "source_collection_ids": collections,
                "confidence": None,
            }

    return client_inventory
