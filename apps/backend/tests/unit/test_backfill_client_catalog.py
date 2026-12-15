"""Unit: the client-catalog backfill command (design D12), against in-memory doubles.

Spec: client-catalog-extraction §backfill-reanudable-sin-reembedding
  - ``--dry-run`` writes nothing;
  - ``--max-rpm`` spaces the LLM calls;
  - an unavailable LLM is backed off, and the SAME use case as the job runs;
  - the cost estimate is logged.
The real-database half (idempotent, resumable, no re-embedding) is
``tests/integration/test_client_backfill.py``.
"""

from __future__ import annotations

import io

from mobeats_kb.application.use_cases.extract_source_clients import (
    EXTRACTOR_VERSION,
    ExtractSourceClientsUseCase,
)
from mobeats_kb.infrastructure.ops.backfill_client_catalog import (
    build_parser,
    run_backfill,
    validate_args,
)
from mobeats_kb.ports.llm_port import LLMResponseError, LLMUnavailableError
from tests.support.client_catalog_doubles import FakeClientCatalog, ScriptedLLM, source_input

_ORG = "11111111-1111-1111-1111-111111111111"
_OK = {
    "clients": [
        {
            "mention": "Ripio",
            "evidence": "Contrato con Ripio para la conciliacion bancaria",
            "location": "content",
            "role": "main_subject",
        }
    ]
}


class _Clock:
    """A clock that only moves when the backfill sleeps: the sleeps ARE the schedule."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _run_args(catalog: FakeClientCatalog, llm: ScriptedLLM, clock: _Clock, **kw):  # type: ignore[no-untyped-def]
    out = io.StringIO()
    use_case = ExtractSourceClientsUseCase(catalog=catalog, llm=llm)
    defaults = {
        "catalog": catalog,
        "use_case": use_case,
        "org_id": _ORG,
        "collection_id": None,
        "limit": None,
        "max_rpm": 20,
        "include_failed": False,
        "dry_run": False,
        "out": out,
        "sleep": clock.sleep,
        "clock": clock.time,
        "model": None,
    }
    return defaults | kw, out


async def test_backfill_dry_run_writes_nothing() -> None:
    catalog = FakeClientCatalog(source=source_input(), pending=["s1", "s2", "s3"])
    llm = ScriptedLLM(_OK)
    clock = _Clock()
    kwargs, out = _run_args(catalog, llm, clock, dry_run=True)

    report = await run_backfill(**kwargs)

    assert llm.calls == [], "a dry run must never call the LLM"
    assert catalog.events == ["select"], f"only the selection may run; got {catalog.events}"
    assert catalog.links == {} and catalog.statuses == [] and catalog.created_aliases == []
    assert clock.sleeps == []
    assert report.selected == 3 and report.processed == 0
    text = out.getvalue()
    assert all(f"WOULD_EXTRACT  {sid}" in text for sid in ("s1", "s2", "s3"))
    assert "dry-run" in text


async def test_backfill_extracts_every_selected_source_with_the_job_use_case() -> None:
    catalog = FakeClientCatalog(source=source_input(), pending=["s1", "s2"])
    llm = ScriptedLLM(_OK)
    kwargs, out = _run_args(catalog, llm, _Clock())

    report = await run_backfill(**kwargs)

    assert (report.selected, report.processed, report.done) == (2, 2, 2)
    assert len(llm.calls) == 2
    assert [s[2] for s in catalog.statuses] == ["done", "done"]
    assert "DONE" in out.getvalue()


async def test_backfill_spaces_llm_calls_by_max_rpm() -> None:
    catalog = FakeClientCatalog(source=source_input(), pending=["s1", "s2", "s3"])
    clock = _Clock()
    kwargs, _ = _run_args(catalog, ScriptedLLM(_OK), clock, max_rpm=20)

    await run_backfill(**kwargs)

    # 20 calls/minute = one every 3 s: nothing before the first call, 3 s before each next.
    assert clock.sleeps == [3.0, 3.0]


async def test_backfill_max_rpm_changes_the_spacing() -> None:
    catalog = FakeClientCatalog(source=source_input(), pending=["s1", "s2"])
    clock = _Clock()
    kwargs, _ = _run_args(catalog, ScriptedLLM(_OK), clock, max_rpm=6)

    await run_backfill(**kwargs)

    assert clock.sleeps == [10.0]


async def test_backfill_backs_off_on_llm_unavailable_and_then_succeeds() -> None:
    catalog = FakeClientCatalog(source=source_input(), pending=["s1"])
    calls = {"n": 0}

    class _FlakyLLM(ScriptedLLM):
        async def generate_tool(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            calls["n"] += 1
            if calls["n"] <= 2:
                raise LLMUnavailableError("throttled")
            return await super().generate_tool(*args, **kwargs)

    clock = _Clock()
    kwargs, _ = _run_args(catalog, _FlakyLLM(_OK), clock)

    report = await run_backfill(**kwargs)

    assert calls["n"] == 3
    assert report.done == 1 and report.failed == 0
    # Two retryable outcomes -> the use case's own defers (30 s, 90 s), plus the rpm spacing.
    assert 30 in clock.sleeps and 90 in clock.sleeps


async def test_backfill_gives_up_on_a_source_after_four_unavailable_tries_and_moves_on() -> None:
    catalog = FakeClientCatalog(source=source_input(), pending=["s1", "s2"])
    llm = ScriptedLLM(error=LLMUnavailableError("throttled"))
    kwargs, out = _run_args(catalog, llm, _Clock())

    report = await run_backfill(**kwargs)

    assert len(llm.calls) == 8, "4 tries for each of the two sources"
    assert (report.done, report.failed, report.processed) == (0, 2, 2)
    assert "FAILED" in out.getvalue()


async def test_backfill_does_not_retry_an_invalid_llm_response() -> None:
    catalog = FakeClientCatalog(source=source_input(), pending=["s1"])
    llm = ScriptedLLM(error=LLMResponseError("no tool_use"))
    kwargs, _ = _run_args(catalog, llm, _Clock())

    report = await run_backfill(**kwargs)

    assert len(llm.calls) == 1
    assert report.failed == 1


async def test_backfill_passes_the_selection_flags_to_the_catalog() -> None:
    catalog = FakeClientCatalog(source=source_input(), pending=["s1", "s2", "s3"])
    kwargs, _ = _run_args(
        catalog,
        ScriptedLLM(_OK),
        _Clock(),
        collection_id="22222222-2222-2222-2222-222222222222",
        limit=2,
        include_failed=True,
    )

    report = await run_backfill(**kwargs)

    assert catalog.selection_calls == [
        {
            "collection_id": "22222222-2222-2222-2222-222222222222",
            "limit": 2,
            "include_failed": True,
            "extractor_version": EXTRACTOR_VERSION,
        }
    ]
    assert report.selected == 2


async def test_backfill_reports_an_estimated_cost_for_the_calls_it_made() -> None:
    catalog = FakeClientCatalog(source=source_input(), pending=["s1", "s2"])
    kwargs, out = _run_args(
        catalog, ScriptedLLM(_OK), _Clock(), model="us.anthropic.claude-haiku-4-5-20251001-v1:0"
    )

    report = await run_backfill(**kwargs)

    assert report.estimated_cost_usd > 0
    assert "estimated cost" in out.getvalue()
    assert report.llm_calls == 2


def test_cli_requires_an_org_and_a_positive_rate() -> None:
    parser = build_parser()
    assert validate_args(parser.parse_args([])) is not None
    assert validate_args(parser.parse_args(["--org-id", "not-a-uuid"])) is not None
    assert validate_args(parser.parse_args(["--org-id", _ORG, "--max-rpm", "0"])) is not None
    assert validate_args(parser.parse_args(["--org-id", _ORG, "--limit", "0"])) is not None
    ok = parser.parse_args(["--org-id", _ORG, "--dry-run", "--include-failed"])
    assert validate_args(ok) is None
    assert ok.max_rpm == 20 and ok.dry_run and ok.include_failed
