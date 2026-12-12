"""client_inventory node and ``render_inventory``: deterministic Markdown, no oracle.

Spec: client-document-inventory §formato-deterministico-del-inventario,
§respuestas-vacias-explicitas-sin-eco, §el-filtro-por-cliente-no-es-un-oraculo,
§forma-de-la-respuesta-del-inventario, §aclaracion-de-catalogo-incompleto-acotada-al-alcance;
custom-spans-llm-rag §spans-del-catalogo-del-inventario-y-de-la-descarga.
"""

from __future__ import annotations

import random
import uuid
from typing import TYPE_CHECKING, Any

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from mobeats_kb.domain.value_objects.client_name import client_names_match
from mobeats_kb.ports.client_inventory_port import (
    ClientInventoryReaderPort,
    InventoryClient,
    InventoryDocument,
    InventoryResult,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

_NOTE = (
    "_El catálogo de clientes todavía se está completando: "
    "puede haber documentos que aún no aparezcan._"
)
_EMPTY = "No hay documentos de clientes en las áreas a las que tenés acceso."
_EMPTY_FILTERED = "No encontré documentos de ese cliente en las áreas a las que tenés acceso."
_HEADER = "Estos son los documentos de clientes en las áreas a las que tenés acceso:"


def _reset_tracer_provider() -> None:
    trace._TRACER_PROVIDER = None  # type: ignore[attr-defined]
    trace._TRACER_PROVIDER_SET_ONCE._done = False  # type: ignore[attr-defined]


@pytest.fixture
def span_exporter():  # type: ignore[no-untyped-def]
    _reset_tracer_provider()
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    yield exporter
    exporter.clear()
    _reset_tracer_provider()


def _doc(name: str, collection: str = "col-a", source_id: str | None = None) -> InventoryDocument:
    return InventoryDocument(
        source_id=source_id or str(uuid.uuid4()), name=name, collection_id=collection
    )


def _client(
    name: str, docs: Sequence[InventoryDocument], client_id: str | None = None
) -> InventoryClient:
    return InventoryClient(
        client_id=client_id or str(uuid.uuid4()), canonical_name=name, documents=tuple(docs)
    )


class _Reader(ClientInventoryReaderPort):
    """Returns a fixed catalog, applying the real match rule to ``aliases`` like the SQL reader."""

    def __init__(
        self,
        result: InventoryResult,
        aliases: dict[str, tuple[str, ...]] | None = None,
    ) -> None:
        self.result = result
        self.aliases = aliases or {}
        self.calls: list[tuple[tuple[str, ...], str | None]] = []

    async def read(
        self, collection_ids: Sequence[str], client_mention: str | None
    ) -> InventoryResult:
        self.calls.append((tuple(collection_ids), client_mention))
        if client_mention is None:
            return self.result
        kept = tuple(
            c
            for c in self.result.clients
            if any(
                client_names_match(client_mention, a)
                for a in self.aliases.get(c.client_id, (c.canonical_name,))
            )
        )
        return InventoryResult(clients=kept, catalog_incomplete=self.result.catalog_incomplete)


async def _run(
    result: InventoryResult,
    *,
    mention: str | None = None,
    collections: tuple[str, ...] = ("col-a",),
    aliases: dict[str, tuple[str, ...]] | None = None,
) -> tuple[dict[str, Any], _Reader]:
    from mobeats_kb.rag.nodes.client_inventory import make_client_inventory

    reader = _Reader(result, aliases)
    state: dict[str, Any] = {"question": "q", "collection_ids": collections}
    if mention is not None:
        state["client_mention"] = mention
    return await make_client_inventory(reader)(state), reader  # type: ignore[arg-type]


def test_render_inventory_caps_ten_per_client_and_counts_the_rest() -> None:
    from mobeats_kb.rag.nodes.client_inventory import render_inventory

    docs = [_doc(f"Doc {i:02d}", source_id=f"id-{i:02d}") for i in range(12)]
    answer = render_inventory(
        InventoryResult(clients=(_client("López Hermanos", docs),), catalog_incomplete=False),
        filtered=False,
    )

    lines = answer.split("\n")
    assert lines[0] == _HEADER
    assert "**López Hermanos** (12)" in lines
    items = [line for line in lines if line.startswith("- [")]
    assert len(items) == 10
    assert items[0] == "- [Doc 00](#kb-source/id-00)"
    assert items[-1] == "- [Doc 09](#kb-source/id-09)"
    assert "- y 2 más" in lines
    assert "Doc 10" not in answer


def test_render_inventory_exactly_ten_has_no_overflow_line() -> None:
    from mobeats_kb.rag.nodes.client_inventory import render_inventory

    docs = [_doc(f"Doc {i:02d}", source_id=f"id-{i:02d}") for i in range(10)]
    answer = render_inventory(
        InventoryResult(clients=(_client("Ripio", docs),), catalog_incomplete=False),
        filtered=False,
    )

    assert "**Ripio** (10)" in answer
    assert " más" not in answer


def test_render_inventory_is_order_independent_and_stable() -> None:
    from mobeats_kb.rag.nodes.client_inventory import render_inventory

    clients = [
        _client("Zeta", [_doc("b", source_id="2"), _doc("B", source_id="1"), _doc("a", "c", "3")]),
        _client("álamo", [_doc("x", source_id="4")], client_id="1"),
        _client("Alamo", [_doc("y", source_id="5")], client_id="2"),
        _client("Ripio", [_doc("r", source_id="6")]),
    ]
    baseline = render_inventory(
        InventoryResult(clients=tuple(clients), catalog_incomplete=False), filtered=False
    )
    rng = random.Random(7)
    for _ in range(20):
        shuffled = [
            _client(
                c.canonical_name,
                rng.sample(list(c.documents), k=len(c.documents)),
                client_id=c.client_id,
            )
            for c in clients
        ]
        rng.shuffle(shuffled)
        again = render_inventory(
            InventoryResult(clients=tuple(shuffled), catalog_incomplete=False), filtered=False
        )
        assert again == baseline

    # Clients by normalized canonical (alamo == alamo), then canonical, then id;
    # documents by casefold(name), then source_id.
    headings = [line for line in baseline.split("\n") if line.startswith("**")]
    assert headings == ["**Alamo** (1)", "**álamo** (1)", "**Ripio** (1)", "**Zeta** (3)"]
    zeta_items = baseline.split("**Zeta** (3)\n")[1].split("\n")
    assert zeta_items[:3] == [
        "- [a](#kb-source/3)",
        "- [B](#kb-source/1)",
        "- [b](#kb-source/2)",
    ]


def test_render_inventory_orders_equal_normalized_names_by_canonical_then_id() -> None:
    from mobeats_kb.rag.nodes.client_inventory import render_inventory

    # Same normalized name ("alamo"): the canonical spelling decides ("Alamo" < "álamo"
    # in code-point order), then the id for identical spellings.
    answer = render_inventory(
        InventoryResult(
            clients=(
                _client("álamo", [_doc("x")], client_id="1"),
                _client("Alamo", [_doc("y")], client_id="2"),
                _client("Alamo", [_doc("z")], client_id="0"),
            ),
            catalog_incomplete=False,
        ),
        filtered=False,
    )

    assert answer.index("- [z]") < answer.index("- [y]") < answer.index("- [x]")


def test_render_inventory_escapes_markdown_in_names() -> None:
    from mobeats_kb.rag.nodes.client_inventory import render_inventory

    source_id = "3f2c0000-0000-0000-0000-000000000001"
    answer = render_inventory(
        InventoryResult(
            clients=(
                _client(
                    "Acme *Corp* [x]",
                    [_doc("Plan [v2] (final)_*draft*.pdf", source_id=source_id)],
                ),
            ),
            catalog_incomplete=False,
        ),
        filtered=False,
    )

    assert "**Acme \\*Corp\\* \\[x\\]** (1)" in answer
    assert (f"- [Plan \\[v2\\] \\(final\\)\\_\\*draft\\*.pdf](#kb-source/{source_id})") in answer


@pytest.mark.parametrize("char", list("\\*_[]()<>#|!`"))
def test_render_inventory_escapes_every_markdown_special(char: str) -> None:
    from mobeats_kb.rag.nodes.client_inventory import render_inventory

    answer = render_inventory(
        InventoryResult(
            clients=(_client("Co", [_doc(f"a{char}b", source_id="id")]),), catalog_incomplete=False
        ),
        filtered=False,
    )

    assert f"- [a\\{char}b](#kb-source/id)" in answer


@pytest.mark.parametrize(
    ("name", "rendered"),
    [
        ("www.phish.example", "**ww\u200bw.phish.example** (1)"),
        ("WWW.Phish.example", "**WW\u200bW.Phish.example** (1)"),
        ("x.www.phish.example", "**x.ww\u200bw.phish.example** (1)"),
        ("http://phish.example", "**http:\u200b//phish.example** (1)"),
        ("HTTPS://phish.example", "**HTTPS:\u200b//phish.example** (1)"),
        ("ops@phish.example", "**ops\u200b@phish.example** (1)"),
        ("Acme Corp S.A.", "**Acme Corp S.A.** (1)"),
    ],
)
def test_render_inventory_breaks_gfm_autolinks_in_client_names(name: str, rendered: str) -> None:
    """A client name is document-derived: outside link text it must not become an ``<a>``.

    A zero-width space is inserted inside the openers of a GFM literal autolink (``www.``,
    ``http(s)://``, ``@``); a backslash escape does not work, see the frontend test. An
    ordinary dotted name such as ``S.A.`` is left untouched.
    """
    from mobeats_kb.rag.nodes.client_inventory import render_inventory

    answer = render_inventory(
        InventoryResult(
            clients=(_client(name, [_doc("a.pdf", source_id="id")]),), catalog_incomplete=False
        ),
        filtered=False,
    )

    assert rendered in answer.split("\n")
    assert "- [a.pdf](#kb-source/id)" in answer.split("\n")


def test_render_inventory_keeps_a_multiline_name_on_one_line() -> None:
    from mobeats_kb.rag.nodes.client_inventory import render_inventory

    answer = render_inventory(
        InventoryResult(
            clients=(_client("Co", [_doc("a\nb\r\nc", source_id="id")]),), catalog_incomplete=False
        ),
        filtered=False,
    )

    assert "- [a b c](#kb-source/id)" in answer.split("\n")


def test_render_inventory_empty_without_filter() -> None:
    from mobeats_kb.rag.nodes.client_inventory import render_inventory

    assert (
        render_inventory(InventoryResult(clients=(), catalog_incomplete=False), filtered=False)
        == _EMPTY
    )


def test_render_inventory_empty_with_filter_never_echoes_the_mention() -> None:
    from mobeats_kb.rag.nodes.client_inventory import render_inventory

    # The renderer never receives the mention, so it cannot echo it.
    answer = render_inventory(InventoryResult(clients=(), catalog_incomplete=False), filtered=True)

    assert answer == _EMPTY_FILTERED
    assert "Zeta" not in answer


def test_render_inventory_appends_the_note_to_every_shape() -> None:
    from mobeats_kb.rag.nodes.client_inventory import render_inventory

    listing = render_inventory(
        InventoryResult(clients=(_client("Ripio", [_doc("r")]),), catalog_incomplete=True),
        filtered=False,
    )
    assert listing.endswith(f"\n\n{_NOTE}")
    assert (
        render_inventory(InventoryResult(clients=(), catalog_incomplete=True), filtered=False)
        == f"{_EMPTY}\n\n{_NOTE}"
    )
    assert (
        render_inventory(InventoryResult(clients=(), catalog_incomplete=True), filtered=True)
        == f"{_EMPTY_FILTERED}\n\n{_NOTE}"
    )
    complete = render_inventory(
        InventoryResult(clients=(_client("Ripio", [_doc("r")]),), catalog_incomplete=False),
        filtered=False,
    )
    assert "completando" not in complete


@pytest.mark.asyncio
async def test_partial_mention_lists_every_matching_client() -> None:
    hermanos = _client("López Hermanos", [_doc("h1")], client_id="1")
    agro = _client("López Agro", [_doc("a1")], client_id="2")
    ripio = _client("Ripio", [_doc("r1")], client_id="3")

    result, reader = await _run(
        InventoryResult(clients=(hermanos, agro, ripio), catalog_incomplete=False),
        mention="lopez",
    )

    assert reader.calls == [(("col-a",), "lopez")]
    answer = result["answer"]
    assert "**López Agro** (1)" in answer
    assert "**López Hermanos** (1)" in answer
    assert "Ripio" not in answer


@pytest.mark.asyncio
async def test_client_inventory_result_shape_and_provenance_include_the_overflow() -> None:
    in_a = [_doc(f"A{i:02d}", "col-a", f"a-{i:02d}") for i in range(10)]
    overflow = [_doc("B1", "col-b", "b-1"), _doc("B2", "col-b", "b-2")]
    ripio = _client("Ripio", in_a + overflow)
    other = _client("Otro", [_doc("o", "col-a", "o-1")])

    result, _ = await _run(
        InventoryResult(clients=(ripio, other), catalog_incomplete=False),
        collections=("col-b", "col-a"),
    )

    assert result["sources"] == []
    assert result["confidence"] is None
    assert "usage" not in result
    # The two documents summarized as "y 2 más" belong to col-b: the provenance counts them.
    assert result["source_collection_ids"] == ("col-a", "col-b")
    assert "- y 2 más" in result["answer"]
    assert "B1" not in result["answer"]


@pytest.mark.asyncio
async def test_client_inventory_provenance_is_empty_without_documents() -> None:
    result, _ = await _run(InventoryResult(clients=(), catalog_incomplete=False))

    assert result["source_collection_ids"] == ()
    assert result["answer"] == _EMPTY
    assert result["sources"] == []
    assert result["confidence"] is None


@pytest.mark.asyncio
async def test_client_inventory_node_passes_no_filter_when_the_state_has_no_mention() -> None:
    _, reader = await _run(InventoryResult(clients=(), catalog_incomplete=False))

    assert reader.calls == [(("col-a",), None)]


@pytest.mark.asyncio
async def test_unauthorized_and_unknown_mentions_render_identically() -> None:
    """Both reach the node as an empty result for a filter: same bytes, no echo."""
    base = InventoryResult(clients=(), catalog_incomplete=True)

    unauthorized, _ = await _run(base, mention="Acme")
    unknown, _ = await _run(base, mention="Zeta Inexistente")

    assert unauthorized == unknown
    assert "Acme" not in unauthorized["answer"]
    assert "Zeta" not in unknown["answer"]


@pytest.mark.asyncio
async def test_client_inventory_span_carries_counts_never_names(
    span_exporter: InMemorySpanExporter,
) -> None:
    lopez = _client("López Hermanos", [_doc("Secreto BRD.pdf"), _doc("Otro.pdf")])
    await _run(
        InventoryResult(clients=(lopez,), catalog_incomplete=True),
        mention="lopez",
    )

    spans = [s for s in span_exporter.get_finished_spans() if s.name == "rag.client_inventory"]
    assert len(spans) == 1
    attrs = dict(spans[0].attributes or {})
    assert attrs["rag.client_inventory.filtered"] is True
    assert attrs["rag.client_inventory.matched"] == 1
    assert attrs["rag.client_inventory.clients"] == 1
    assert attrs["rag.client_inventory.documents"] == 2
    assert attrs["rag.client_inventory.partial"] is True
    for span in span_exporter.get_finished_spans():
        for value in (span.attributes or {}).values():
            text = str(value).casefold()
            assert "lópez" not in text
            assert "lopez" not in text
            assert "secreto" not in text
            assert "brd" not in text


@pytest.mark.asyncio
async def test_client_inventory_span_counts_a_shared_document_once(
    span_exporter: InMemorySpanExporter,
) -> None:
    shared = _doc("Compartido", source_id="same")
    await _run(
        InventoryResult(
            clients=(_client("Uno", [shared]), _client("Dos", [shared])), catalog_incomplete=False
        )
    )

    (span,) = [s for s in span_exporter.get_finished_spans() if s.name == "rag.client_inventory"]
    attrs = dict(span.attributes or {})
    assert attrs["rag.client_inventory.clients"] == 2
    assert attrs["rag.client_inventory.documents"] == 1
    assert attrs["rag.client_inventory.filtered"] is False
    assert attrs["rag.client_inventory.matched"] == 0
    assert attrs["rag.client_inventory.partial"] is False
