# Tasks: Ingest Markdown + JSON, and bound archive decompression

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~260-320 production, ~450-550 test/fixture (excluded from budget) |
| 400-line budget risk | Low |
| Chained PRs recommended | No |
| Suggested split | Single PR |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Low

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|------|------|-----------|----------------------|-----------------|-------------------|
| 1 | `archive_bounds.py` helper + DOCX guard wiring | PR 1 (single PR) | `uv run pytest tests/unit/test_text_parsers.py -k bound` | N/A — pure unit, no external service | Remove helper file + revert `docx_parser.py` call |
| 2 | Markdown alias + JSON parser + registry/formats | PR 1 (single PR) | `uv run pytest tests/unit/test_text_parsers.py tests/unit/test_formats_contract.py` | Integration ingest test via `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration -k ingest` | Remove 2 registry + 2 `_FORMAT_META` entries + delete `json_parser.py` |

Single PR is viable: no migration, no dependency, ~10 files, changes are additive and independently revertible per the proposal's Rollback Plan.

## Spec Reconciliation (blocking — do first)

- [x] 0.1 Fix `specs/text-parsers/spec.md` requirement `json-parser-key-path-flattening` — **HECHO por el orquestador antes de apply (2026-08-14)**, para que la implementación no tenga que decidir qué artefacto gana. El spec exigía escapado y "round-trip distinguishability"; el design lo rechaza. Ganó el design. Se corrigió el texto normativo (`spec.md:39-45`) y se reemplazó el escenario `colliding key characters remain distinguishable after escaping` por uno que fija la colisión (`{"a.b":1}` y `{"a":{"b":1}}` producen la MISMA línea) como decisión testeada. Se alineó además la raíz `null` → `""` → `no_text_extracted`, que el design y el proposal contradecían. CAUSA RAÍZ: el prompt de `sdd-spec` decía "la convención de escapado de key-paths", presuponiendo que el escapado existía — el agente inventó el requisito razonablemente. Lección: no presupongas la respuesta en el enunciado de una decisión que delegás.

## Phase 1: Settings + Bound Helper (RISK-002-CAP)

- [x] 1.1 Add `ooxml_max_decompressed_bytes: int = 104_857_600`, `ooxml_max_members: int = 1024`, `json_max_depth: int = 100` to `Settings` in `apps/backend/src/mobeats_kb/api/settings.py`, documented like `upload_max_bytes` (env-configurable via `monkeypatch.setenv`).
- [x] 1.2 RED: write `tests/unit/test_archive_bounds.py` covering SC-5/SC-6/SC-7/acceptance: (a) fixture crossing cumulative cap → `ParseError`, byte-count assertion ≤ cap + one chunk; (b) forged `ZipInfo.file_size` (small) with real inflation over cap → `ParseError`; (c) N-member zip, each under cap, cumulative over cap → `ParseError`; (d) archive within cap → returns without raising; (e) member count over `max_members` → `ParseError`. Craft fixtures inline with `zipfile.ZipFile` + `zlib` (no new fixture binaries needed for these synthetic cases).
- [x] 1.3 GREEN: create `infrastructure/parsers/archive_bounds.py` with `assert_decompression_within_bounds(raw: bytes, *, max_total_bytes: int, max_members: int, chunk_size: int = 65_536) -> None` — opens the zip, iterates `infolist()`, opens each entry and reads in `chunk_size` chunks summing actual bytes produced, aborts the instant the cumulative sum crosses `max_total_bytes` or member count crosses `max_members`; never reads `ZipInfo.file_size`; wraps `BadZipFile` into `ParseError`. No `Settings` import (format-agnostic, reusable by XLSX/PPTX per design D4/D3).
- [x] 1.4 RED: extend `tests/unit/test_text_parsers.py` with a DOCX fixture whose members cumulatively cross a monkeypatched low cap (`OOXML_MAX_DECOMPRESSED_BYTES`), asserting `ParseError` and that `docx.Document(...)` is never reached (spy/mock or assert on message distinguishing bound-rejection from "Invalid or corrupt DOCX").
- [x] 1.5 GREEN: modify `infrastructure/parsers/docx_parser.py` — call `assert_decompression_within_bounds(raw, max_total_bytes=settings.ooxml_max_decompressed_bytes, max_members=settings.ooxml_max_members)` **before** and **outside** the existing `try` block (lines 38-47), reading settings via the existing `get_settings()` pattern used elsewhere in `infrastructure/` (e.g. `workers/ingest.py:100`).
- [x] 1.6 Confirm existing DOCX tests (`test_docx_parser_returns_text_from_sample_docx`, `test_docx_parser_returns_empty_for_empty_docx`, `test_docx_parser_raises_parse_error_for_invalid_bytes`) stay green unmodified (SC-8).

## Phase 2: MG-1 Measurement Gate

- [x] 2.1 Write `tests/unit/test_ooxml_expansion_headroom.py` (MG-1): generates DOCX profiles via `python-docx` (long text ~3000 paragraphs, image-heavy, many styles) plus `tests/fixtures/sample.docx` / `sample_empty.docx`, measures compressed vs cumulative-expanded bytes using the same governed-read mechanism, prints the table, and asserts the largest legitimate expansion leaves **≥ 4x headroom** under `Settings().ooxml_max_decompressed_bytes`. This is a live re-check, not a copy of the design.md table — it must fail if the corpus regresses below 4x headroom.

## Phase 3: Markdown Alias

- [x] 3.1 RED: extend `tests/unit/test_text_parsers.py` with `test_parser_factory_returns_txt_parser_for_markdown` (identity check: `get_parser("text/markdown")` is the same `TXTParser` instance/class as `get_parser("text/plain")`) and `test_markdown_bytes_parse_identically_to_plain_text` (same fixture bytes, both content types, assert equal output with markdown syntax verbatim).
- [x] 3.2 GREEN: in `parser_factory.py`, add `"text/markdown": _REGISTRY["text/plain"]` (same `TXTParser()` singleton) to `_REGISTRY`, **and in the same task** add `"text/markdown": ("Markdown", (".md",))` to `_FORMAT_META` in `api/schemas/formats.py` — added together so `test_formats_contract.py` never sees an intermediate registry/metadata mismatch.
- [x] 3.3 Confirm `test_formats_contract.py` and `test_formats_endpoint.py` pass with the new key (SC-9).

## Phase 4: JSON Parser — Flattening + Depth Guard — **OUT OF SCOPE (descoped 2026-08-14)**

> All of Phase 4 was implemented, then reverted: a bounded 4R review of the
> verify-phase size-cap correction escalated (structurally-blind caps, measured
> 24.89 MiB → 1331 MiB with 1 leaf — see `proposal.md`'s "Scope update" and
> `reviews/verify.md`). The `[x]` marks below record that the tasks WERE done
> at the time; the code they describe (`json_parser.py`,
> `test_json_parser.py`, the JSON `_REGISTRY`/`_FORMAT_META` entries, the
> JSON-specific `ingest_document`/integration tests) has since been deleted
> from `apps/`. This phase is the starting task list for
> `openspec/changes/ingest-json-source-type/`, not a currently-shipped phase.

- [x] 4.1 RED: write `tests/unit/test_json_parser.py`, table-driven, covering: nested object + array-of-scalars + array-of-objects + unicode value → one line per leaf; `{}` → `""`; `[]` → `""`; root `null` → `""`; root array `[1,2,3]` → index-addressed lines (`0: 1`, `1: 2`, `2: 3`); root scalar `"hello"` → bare value line; malformed JSON bytes → `ParseError`; `{"a.b": 1}` and `{"a": {"b": 1}}` both render `a.b: 1` (pinned ambiguity, matches Task 0.1's corrected spec scenario); depth exactly 100 → parses; depth 101 → `ParseError`, no `RecursionError` escapes.
- [x] 4.2 GREEN: create `infrastructure/parsers/json_parser.py` implementing `JSONParser(Parser)` — `json.loads(raw)`, recursive flatten with a depth counter checked on entry (reject before descending, per Design Decision 2), key-path built with `.` separator and dot-indexed arrays, `key: value` delimiter, no escaping (Design Decision 3), root array uses `N:` addressing, root scalar/`null` render per Decision 3 (root `null` → `""`), wraps `json.JSONDecodeError` and any `RecursionError` into `ParseError`.
- [x] 4.3 GREEN: register `"application/json": JSONParser()` in `_REGISTRY` and `"application/json": ("JSON Document", (".json",))` in `_FORMAT_META`, in the same task (drift-gate safety, same reasoning as 3.2).
- [x] 4.4 RED→GREEN: add a use-case test on `ingest_document` (or extend an existing parametrized one) asserting a JSON document nested beyond `json_max_depth` lands `status="failed"` with `PARSE_FAILURE_PREFIX` (SC-4), and a root-`null`/`{}`/`[]` JSON document lands `status="failed"` with the `no_text_extracted` path (matches Design Decision 3's resolution, not a bug).
- [x] 4.5 RED→GREEN: add an integration test (`KB_REQUIRE_INTEGRATION=1`) ingesting a `.json` fixture end-to-end asserting `status="completed"`, `len(chunks) >= 1`, and the flattened key-path text (e.g. `"project_name: Mobeats Knowledge Platform"`) is present in the persisted chunk text (SC-2/SC-3 groundwork), plus one for `.md` asserting `status="completed"`, `len(chunks) >= 1`, and every chunk's text is non-empty (SC-1). Delivered tests: `test_json_fixture_ingestion_produces_chunks`, `test_markdown_fixture_ingestion_produces_chunks` — neither asserts byte-for-byte equality against the decoded source.
- [x] 4.6 RED→GREEN: add an integration/unit test asserting a `key: value` pair whose combined length fits `ChunkingService`'s chunk budget lands in a single chunk (SC-3), scoped explicitly to fitting lines only.

## Phase 5: API-Level Acceptance

> **Partially out of scope**: the `.json`/`application/json` half of 5.1 and
> 5.2 below described code that has since been removed (see Phase 4's note).
> The `.md`/`text/markdown` half remains shipped and current —
> `test_markdown_upload_now_accepted_returns_201` and
> `test_get_formats_lists_markdown_with_non_empty_metadata` are today's live
> tests for it.

- [x] 5.1 RED→GREEN: extend the upload-endpoint test suite with two cases — a `.md` upload with `content_type: text/markdown` and a `.json` upload with `content_type: application/json` — both asserting `201` with `source_id`, `job_id`, `status: "queued"` (previously `415`).
- [x] 5.2 Confirm `GET .../sources/formats` test coverage includes assertions that the response lists `text/markdown` and `application/json` with non-empty label and extensions (extends `test_formats_endpoint.py`, no endpoint code change required).

## Phase 6: Frontend Contract Check (no source edits)

- [x] 6.1 Code review only (not a new test): confirm `deriveContentType()` (`CreateSourceForm.tsx:96-108`) resolves `.md`/`.json` purely from the `/formats` payload with zero frontend source changes needed; if the existing vitest suite already parametrizes over the live `/formats`-shaped fixture, extend its fixture data with the two new entries — otherwise record as verified-by-reading-code only (SC-10 is scoped to derivation logic, not new frontend code).

## Phase 7: Documentation + Risk Closure

- [x] 7.1 Update `docs/architecture/estado-actual.md:631` — rename `RISK-002` → `RISK-002-CAP` in that row, change status from "⏳ diferido" to closed/resolved, and replace the "Diferido al cambio de XLSX/PPTX" text with a note that the bound shipped in this change and is reusable, not deferred.
- [x] 7.2 Design-review note (not a test): confirm by reading `archive_bounds.py`'s final signature that it takes only bytes/stream + cap/member-count params, no DOCX-specific knowledge — record this as the executed form of the proposal's "not executable" reusability claim.

## Phase 8: Gates

- [x] 8.1 Run `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run lint-imports` (expect 3 kept / 0 broken) inside `apps/backend`.
- [x] 8.2 Run full `KB_REQUIRE_INTEGRATION=1 uv run pytest` inside `apps/backend`, confirm no pre-existing test deleted/weakened, baseline count (1220 passed / 1 skipped) grows by exactly the new tests added.

## Coverage Table (test names must exist verbatim when done)

| SC | Test |
|---|---|
| SC-1 | `test_docx_parser_returns_text_from_sample_docx` (existing, SC-8 overlap) + new `.md` integration test (Task 4.5) + `test_parser_factory_returns_txt_parser_for_markdown` (Task 3.1) |
| SC-2/SC-3 | `tests/unit/test_json_parser.py` table cases (Task 4.1) + chunk co-location test (Task 4.6) |
| SC-4 | `tests/unit/test_json_parser.py` depth cases (Task 4.1) + ingest_document use-case test (Task 4.4) |
| SC-5/SC-6/SC-7 | `tests/unit/test_archive_bounds.py` (Task 1.2) |
| SC-8 | existing `test_text_parsers.py` DOCX cases, unmodified (Task 1.6) |
| SC-9 | `test_formats_contract.py`, `test_formats_endpoint.py` (Tasks 3.3, 5.2) |
| SC-10 | existing vitest suite, extended fixture (Task 6.1) — verified-by-code where not executable |
| SC-11 | Task 8.1, 8.2 |
| MG-1 | `tests/unit/test_ooxml_expansion_headroom.py` (Task 2.1) |
| Key-path ambiguity | `tests/unit/test_json_parser.py` collision case (Task 4.1) + Task 0.1 spec fix |
