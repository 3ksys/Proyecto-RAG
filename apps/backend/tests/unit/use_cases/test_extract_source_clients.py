"""Unit: ``ExtractSourceClientsUseCase`` (design D7-D11) against in-memory doubles.

Spec: client-catalog-extraction
  §la-entrada-del-extractor-es-acotada
  §la-evidencia-no-sale-del-servidor
  §la-ingesta-exitosa-encola-la-extraccion-sin-poder-fallar-por-ella (the no-op switch)
  §la-escritura-respeta-la-valla-de-version-y-borrado (the fence is the repository's;
  here: a closed fence means nothing is written)
  §fallas-de-extraccion-reintentables-y-terminales (the use-case half)
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from mobeats_kb.application.use_cases.extract_source_clients import (
    EXTRACTOR_VERSION,
    MAX_CONTENT_CHARS,
    MAX_INPUT_CHUNKS,
    ExtractSourceClientsUseCase,
    bound_candidates,
    build_extractor_input,
)
from mobeats_kb.domain.value_objects.client_name import normalize_client_name
from mobeats_kb.ports.client_catalog_port import (
    MAX_CANDIDATES,
    ClientCandidate,
    SourceClientLink,
)
from mobeats_kb.ports.llm_port import LLMResponseError, LLMUnavailableError
from tests.support.client_catalog_doubles import FakeClientCatalog, ScriptedLLM, source_input

_ORG = "11111111-1111-1111-1111-111111111111"
_SRC = "src-1"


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


def _item(
    mention: str = "Ripio",
    evidence: str = "Contrato con Ripio para la conciliacion bancaria",
    location: str = "content",
    catalog_client_id: str | None = None,
    role: str | None = "main_subject",
) -> dict[str, Any]:
    item: dict[str, Any] = {"mention": mention, "evidence": evidence, "location": location}
    if role is not None:
        item["role"] = role
    if catalog_client_id is not None:
        item["catalog_client_id"] = catalog_client_id
    return item


def _use_case(
    catalog: FakeClientCatalog,
    llm: ScriptedLLM,
    *,
    enabled: bool = True,
    llm_timeout_s: float | None = None,
) -> ExtractSourceClientsUseCase:
    if llm_timeout_s is None:
        return ExtractSourceClientsUseCase(catalog=catalog, llm=llm, enabled=enabled)
    return ExtractSourceClientsUseCase(
        catalog=catalog, llm=llm, enabled=enabled, llm_timeout_s=llm_timeout_s
    )


# ---------------------------------------------------------------------------
# Input: first four live chunks, hard cap on the content.
# ---------------------------------------------------------------------------


def test_extractor_input_takes_the_first_four_live_chunks_capped() -> None:
    chunks = [f"CHUNK-{i} " + "x" * 2040 for i in range(10)]
    built = build_extractor_input(source_input(chunks=chunks))

    for index in range(MAX_INPUT_CHUNKS):
        assert f"CHUNK-{index} " in built.text
    assert "CHUNK-4 " not in built.text, "a fifth chunk must never reach the LLM"
    # Four chunks of ~2048 chars exceed the cap: the content is cut, not the number of chunks.
    assert len(built.content) <= MAX_CONTENT_CHARS
    assert len(built.content) == MAX_CONTENT_CHARS
    # The name and the full relative path (sensitivity segment included) are part of the input.
    assert "Tekiio - Ripio - BRD.pdf" in built.text
    assert "Clientes/Restringido/Ripio/brd.pdf" in built.text


def test_extractor_input_keeps_small_chunks_whole_and_in_order() -> None:
    chunks = [f"alpha-{i}" for i in range(6)]
    built = build_extractor_input(source_input(chunks=chunks, relative_path=None))

    assert built.content.index("alpha-0") < built.content.index("alpha-3")
    assert "alpha-3" in built.content
    assert "alpha-4" not in built.content
    assert len(built.content) < MAX_CONTENT_CHARS


# ---------------------------------------------------------------------------
# Candidates: only aliases present in the input, at most 50.
# ---------------------------------------------------------------------------


def _candidate(index: int, alias: str) -> ClientCandidate:
    return ClientCandidate(
        client_id=f"cand-{index:03d}",
        canonical_name=alias.title(),
        aliases_normalized=(alias,),
    )


def test_extractor_candidates_are_bounded_to_present_aliases() -> None:
    present = [f"present{i:03d}" for i in range(60)]
    absent = [f"absent{i:03d}" for i in range(140)]
    candidates = [_candidate(i, alias) for i, alias in enumerate(present + absent)]
    normalized_input = "doc " + " ".join(present) + " fin"

    bounded = bound_candidates(candidates, normalized_input)

    assert len(bounded) == MAX_CANDIDATES == 50
    assert all(c.aliases_normalized[0] in present for c in bounded)
    # Whole tokens, not substrings: "present0" is inside "present000" but is no token.
    assert bound_candidates([_candidate(0, "present0")], normalized_input) == ()


async def test_extractor_prompt_lists_only_the_bounded_candidates() -> None:
    present = [f"present{i:03d}" for i in range(60)]
    absent = [f"absent{i:03d}" for i in range(40)]
    catalog = FakeClientCatalog(
        source=source_input(chunks=[" ".join(present)]),
        candidates=[_candidate(i, alias) for i, alias in enumerate(present + absent)],
    )
    llm = ScriptedLLM()

    await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    message = llm.calls[0]["messages"][0]["content"]
    listed = [f"cand-{i:03d}" for i in range(100) if f"cand-{i:03d}" in message]
    assert len(listed) == 50
    assert all(int(c.split("-")[1]) < 60 for c in listed), "an absent alias leaked into the prompt"
    # What was offered to the LLM is the NORMALIZED input, so the catalog match is over tokens.
    assert catalog.candidate_inputs == [normalize_client_name(catalog.candidate_inputs[0])]


# ---------------------------------------------------------------------------
# Switch off: no LLM, no read, no write.
# ---------------------------------------------------------------------------


async def test_extract_source_clients_is_a_noop_when_disabled() -> None:
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM({"clients": [_item()]})

    result = await _use_case(catalog, llm, enabled=False).execute(org_id=_ORG, source_id=_SRC)

    assert result.outcome == "skipped"
    assert llm.calls == []
    assert catalog.events == [], f"a disabled extraction touched the catalog: {catalog.events}"


# ---------------------------------------------------------------------------
# Span: counts and outcome only.
# ---------------------------------------------------------------------------


async def test_extraction_span_never_carries_evidence_or_path(
    span_exporter: InMemorySpanExporter,
) -> None:
    catalog = FakeClientCatalog(
        source=source_input(
            name="BRD Lopez Hermanos.pdf",
            relative_path="Clientes/Restringido/x.pdf",
            chunks=["BRD López Hermanos: limite de credito."],
        )
    )
    llm = ScriptedLLM(
        {
            "clients": [
                _item(mention="López Hermanos", evidence="BRD López Hermanos", location="content")
            ]
        }
    )

    result = await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    assert result.outcome == "done"
    spans = [s for s in span_exporter.get_finished_spans() if s.name == "client_extraction.run"]
    assert len(spans) == 1
    attrs = dict(spans[0].attributes or {})
    assert attrs["client_extraction.outcome"] == "done"
    assert attrs["client_extraction.items_accepted"] == 1
    assert attrs["client_extraction.items_rejected"] == 0
    for span in span_exporter.get_finished_spans():
        for key, value in (span.attributes or {}).items():
            rendered = f"{key}={value}".casefold()
            for forbidden in ("lópez", "lopez", "clientes/restringido", "x.pdf", "brd"):
                assert forbidden not in rendered, f"{span.name} leaks {forbidden!r}: {rendered}"


async def test_extraction_span_counts_rejected_items(
    span_exporter: InMemorySpanExporter,
) -> None:
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM(
        {"clients": [_item(), _item(mention="Acme Corp", evidence="contrato con Acme Corp")]}
    )

    await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    span = next(s for s in span_exporter.get_finished_spans() if s.name == "client_extraction.run")
    assert span.attributes["client_extraction.items_accepted"] == 1  # type: ignore[index]
    assert span.attributes["client_extraction.items_rejected"] == 1  # type: ignore[index]


# ---------------------------------------------------------------------------
# The happy path and the guard, end to end through the use case.
# ---------------------------------------------------------------------------


async def test_extract_source_clients_writes_guarded_links_and_marks_done() -> None:
    catalog = FakeClientCatalog(source=source_input(version=3))
    llm = ScriptedLLM(
        {
            "clients": [
                _item(),
                _item(mention="Acme Corp", evidence="contrato con Acme Corp"),  # not in input
            ]
        }
    )

    result = await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    assert (result.outcome, result.accepted, result.rejected) == ("done", 1, 1)
    version, links = catalog.links[_SRC]
    assert version == 3
    assert [(link.mention, link.evidence_location) for link in links] == [("Ripio", "content")]
    assert catalog.statuses == [(_SRC, 3, "done", None, "v2")]
    assert "ripio" in catalog.aliases, "a new mention must create its alias in the write session"


async def test_extract_source_clients_with_no_valid_item_is_done_with_zero_links() -> None:
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM({"clients": [_item(mention="Tekiio", evidence="Tekiio - Ripio - BRD")]})

    result = await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    assert (result.outcome, result.accepted, result.rejected) == ("done", 0, 1)
    assert catalog.links[_SRC][1] == (), "the previous links must be replaced by NOTHING"
    assert catalog.statuses[-1][2] == "done"
    assert catalog.created_aliases == []


async def test_an_extraction_of_only_mentions_replaces_previous_links_with_nothing() -> None:
    """A re-extraction whose items are all passing mentions erases the old (v1) links."""
    catalog = FakeClientCatalog(
        source=source_input(
            name="20261214 - Tecnologia Status Meeting.pdf",
            relative_path="Tecnologia/status.pdf",
            chunks=["Avances: Ripio en pruebas, Lopez Hermanos en relevamiento."],
        )
    )
    stale = SourceClientLink(
        client_id="C-old", mention="Ripio", evidence="Ripio", evidence_location="content"
    )
    catalog.links[_SRC] = (1, (stale,))
    llm = ScriptedLLM(
        {
            "clients": [
                _item(mention="Ripio", evidence="Ripio en pruebas", role="mention"),
                _item(
                    mention="Lopez Hermanos",
                    evidence="Lopez Hermanos en relevamiento",
                    role="mention",
                ),
            ]
        }
    )

    result = await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    assert (result.outcome, result.accepted, result.rejected) == ("done", 0, 2)
    assert "replace_links" in catalog.events, "the old links must be replaced even by nothing"
    assert catalog.links[_SRC] == (1, ()), "a passing mention must leave the source unlinked"
    assert catalog.statuses == [(_SRC, 1, "done", None, EXTRACTOR_VERSION)]
    assert catalog.created_aliases == [], "a passing mention must never create a client"


async def test_only_the_main_subject_is_linked_and_a_mention_creates_no_client() -> None:
    catalog = FakeClientCatalog(
        source=source_input(chunks=["Propuesta para Ripio. Referencia: Lopez Hermanos."])
    )
    llm = ScriptedLLM(
        {
            "clients": [
                _item(mention="Ripio", evidence="Propuesta para Ripio"),
                _item(
                    mention="Lopez Hermanos",
                    evidence="Referencia: Lopez Hermanos",
                    role="mention",
                ),
            ]
        }
    )

    result = await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    assert (result.accepted, result.rejected) == (1, 1)
    assert [link.mention for link in catalog.links[_SRC][1]] == ["Ripio"]
    assert catalog.created_aliases == ["ripio"]


async def test_an_item_without_role_is_not_attributed() -> None:
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM({"clients": [_item(role=None)]})

    result = await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    assert (result.outcome, result.accepted, result.rejected) == ("done", 0, 1)
    assert catalog.links[_SRC][1] == ()


async def test_the_tool_schema_requires_a_main_subject_or_mention_role() -> None:
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM()

    await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    item_schema = llm.calls[0]["tools"][0]["input_schema"]["properties"]["clients"]["items"]
    assert item_schema["properties"]["role"] == {
        "type": "string",
        "enum": ["main_subject", "mention"],
    }
    assert "role" in item_schema["required"]
    # The bare words "main_subject"/"mention" prove nothing ("mention" was already a field of
    # the v1 prompt): assert the distinction and the examples of the product decision.
    system = " ".join(llm.calls[0]["system"].split())
    for fragment in (
        "`role` is `main_subject` only when the document is ABOUT that client",
        "a proposal, BRD, contract, statement of work or project document for that client",
        "A client only named in passing (a `mention`)",
        "a status meeting, a report or a spreadsheet that lists several companies",
        "only when it is genuinely about each of them (for example a joint proposal), "
        "never because it lists them",
        "When in doubt, it is not a main subject: omit it",
    ):
        assert fragment in system, fragment


async def test_the_prompt_asks_for_main_subjects_only_and_omits_mentions() -> None:
    # A document that names many clients in passing (a status meeting naming 25) exhausted
    # max_tokens listing `mention` items the guard discards anyway: the model must not list them.
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM()

    await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    system = " ".join(llm.calls[0]["system"].split())
    for fragment in (
        "Report ONLY the clients that are the main subject of the document",
        "MUST NOT be listed: omit it",
        "If no client is the main subject, return an empty list",
    ):
        assert fragment in system, fragment
    tool = llm.calls[0]["tools"][0]
    assert "main subject" in tool["description"]
    assert "possibly none" in tool["description"]
    # The role stays required: the guard is defense in depth against a stray `mention` item.
    assert "role" in tool["input_schema"]["properties"]["clients"]["items"]["required"]


def test_the_extractor_version_is_bumped_for_main_subject_attribution() -> None:
    # v1 attributed every client named in the document; v2 only the main subject.
    assert EXTRACTOR_VERSION == "v2"


async def test_extraction_writes_nothing_when_the_write_fence_is_closed() -> None:
    catalog = FakeClientCatalog(source=source_input(), fence_open=False)
    llm = ScriptedLLM({"clients": [_item()]})

    result = await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    assert result.outcome == "skipped"
    assert catalog.links == {} and catalog.statuses == [] and catalog.created_aliases == []
    assert "replace_links" not in catalog.events and "resolve" not in catalog.events


async def test_extraction_skips_a_source_that_is_not_there() -> None:
    catalog = FakeClientCatalog(source=None)
    llm = ScriptedLLM({"clients": [_item()]})

    result = await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    assert result.outcome == "skipped"
    assert llm.calls == []


async def test_the_read_closes_before_the_llm_and_the_write_opens_after() -> None:
    events: list[str] = []
    catalog = FakeClientCatalog(source=source_input())
    catalog.events = events
    llm = ScriptedLLM({"clients": [_item()]}, events=events)

    await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    assert events.index("read") < events.index("candidates") < events.index("llm")
    assert events.index("llm") < events.index("write_open")


async def test_an_existing_alias_wins_over_the_llm_choice_in_the_write() -> None:
    catalog = FakeClientCatalog(
        source=source_input(),
        candidates=[_candidate(1, "ripio")],
        aliases={"ripio": "C1"},
    )
    llm = ScriptedLLM({"clients": [_item(catalog_client_id="cand-999")]})  # not a candidate

    await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    assert [link.client_id for link in catalog.links[_SRC][1]] == ["C1"]
    assert catalog.created_aliases == []


# ---------------------------------------------------------------------------
# Failure classes (the use-case half; the worker half is in the job test).
# ---------------------------------------------------------------------------


async def test_llm_unavailable_on_a_non_final_try_is_retryable_with_a_defer() -> None:
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM(error=LLMUnavailableError("throttled"))

    result = await _use_case(catalog, llm).execute(
        org_id=_ORG, source_id=_SRC, job_try=2, max_tries=4
    )

    assert result.outcome == "retryable"
    assert result.retry_defer_seconds is not None and result.retry_defer_seconds > 0
    assert catalog.statuses == [(_SRC, 1, "retryable", "llm_unavailable", "v2")]
    assert catalog.links == {}, "a failed attempt must not touch the links"


async def test_llm_unavailable_on_the_final_try_is_failed() -> None:
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM(error=LLMUnavailableError("throttled"))

    result = await _use_case(catalog, llm).execute(
        org_id=_ORG, source_id=_SRC, job_try=4, max_tries=4
    )

    assert result.outcome == "failed"
    assert result.retry_defer_seconds is None
    assert catalog.statuses == [(_SRC, 1, "failed", "llm_unavailable", "v2")]


async def _never() -> None:
    await asyncio.Event().wait()


async def test_a_hung_llm_call_times_out_into_the_retryable_outcome_with_a_status_row() -> None:
    """A never-resolving call must not hold the worker slot: it becomes ``llm_unavailable``."""
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM(before=_never)

    result = await asyncio.wait_for(
        _use_case(catalog, llm, llm_timeout_s=0.05).execute(
            org_id=_ORG, source_id=_SRC, job_try=1, max_tries=4
        ),
        timeout=5,
    )

    assert result.outcome == "retryable"
    assert result.retry_defer_seconds is not None and result.retry_defer_seconds > 0
    assert catalog.statuses == [(_SRC, 1, "retryable", "llm_unavailable", "v2")]
    assert catalog.links == {}


async def test_a_hung_llm_call_on_the_final_try_is_failed_with_a_status_row() -> None:
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM(before=_never)

    result = await asyncio.wait_for(
        _use_case(catalog, llm, llm_timeout_s=0.05).execute(
            org_id=_ORG, source_id=_SRC, job_try=4, max_tries=4
        ),
        timeout=5,
    )

    assert result.outcome == "failed"
    assert catalog.statuses == [(_SRC, 1, "failed", "llm_unavailable", "v2")]


def test_the_default_llm_timeout_is_well_below_the_job_timeout() -> None:
    from mobeats_kb.application.use_cases.extract_source_clients import DEFAULT_LLM_TIMEOUT_S

    assert 0 < DEFAULT_LLM_TIMEOUT_S <= 120


async def test_llm_response_error_is_failed_without_a_retry_even_on_the_first_try() -> None:
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM(error=LLMResponseError("no tool_use"))

    result = await _use_case(catalog, llm).execute(
        org_id=_ORG, source_id=_SRC, job_try=1, max_tries=4
    )

    assert result.outcome == "failed"
    assert result.retry_defer_seconds is None
    assert catalog.statuses == [(_SRC, 1, "failed", "llm_response", "v2")]


@pytest.mark.parametrize("payload", [{}, {"clients": "nope"}, {"clients": None}, {"clients": [1]}])
async def test_a_malformed_tool_payload_is_an_llm_response_failure(payload: dict[str, Any]) -> None:
    catalog = FakeClientCatalog(source=source_input())
    llm = ScriptedLLM(payload)

    result = await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    assert result.outcome == "failed"
    assert catalog.statuses == [(_SRC, 1, "failed", "llm_response", "v2")]


async def test_a_failure_status_is_not_written_when_the_fence_is_closed() -> None:
    catalog = FakeClientCatalog(source=source_input(), fence_open=False)
    llm = ScriptedLLM(error=LLMResponseError("no tool_use"))

    result = await _use_case(catalog, llm).execute(org_id=_ORG, source_id=_SRC)

    assert result.outcome == "skipped"
    assert catalog.statuses == []
