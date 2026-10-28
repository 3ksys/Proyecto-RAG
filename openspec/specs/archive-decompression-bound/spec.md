# Spec: archive-decompression-bound

> **Modificado por `ingesta-pptx`** (carril Medio, archivado el 2026-10-27). **Modificó 1**: `governed-read-cumulative-cap` (reemplazo del bloque entero: la reutilización por XLSX y PPTX deja de ser "Not executable today"; la firma admite una etiqueta opcional para el diagnóstico del tope de miembros; dos escenarios nuevos). 0 ADDED, 0 REMOVED, 0 RENAMED. El `## Purpose` pasa de "DOCX today, XLSX/PPTX intended reuse" a "DOCX, XLSX and PPTX" (prosa no normativa).
> Delta de origen: `openspec/changes/archive/2026-10-27-ingesta-pptx/specs/archive-decompression-bound/spec.md`. Evidencia, review (espejo `openspec/changes/archive/2026-10-27-ingesta-pptx/reviews/ledger.md`, sin receipt nativo) y trabajo abierto en `sdd/ingesta-pptx/archive-report` (Engram).

## Purpose

A shared, format-agnostic governed-read bound that caps how many bytes a zip-container archive
(OOXML: DOCX, XLSX and PPTX) may decompress to, before any consumer library
(`python-docx` and future equivalents) materializes its content. Closes `RISK-002-CAP`: an
uncapped decompression ratio lets a small compressed upload (bounded by `upload_max_bytes`)
expand to orders of magnitude more bytes in the worker. New capability — no existing spec.

## Requirements

### Requirement: governed-read-cumulative-cap

The system MUST provide a bound helper that accepts raw zip-container bytes (or a stream) and a
configured byte cap, and inspects the archive by opening each member and reading it in bounded
chunks, summing bytes actually produced **across every member of the archive**. The instant that
cumulative sum crosses the configured cap, the bound MUST abort immediately — before the
offending or any subsequent member's payload is materialized in full — and MUST signal rejection
to its caller (e.g. by raising).

The bound MUST NOT treat `ZipInfo.file_size`, or any other header-declared size, as authoritative:
it is attacker-controlled input read before decompression, and MUST NOT be used to decide
acceptance or rejection. Only bytes actually produced by decompression MUST be counted.

The cap MUST be evaluated cumulatively across all members, not independently per member: an
archive whose individual members are each under the cap, but whose members collectively exceed
it, MUST be rejected. A per-member-only cap is explicitly insufficient and MUST NOT be the sole
guard.

The bound's signature MUST take only bytes/stream plus its caps — no parameter or behavior specific
to DOCX or any other single OOXML format — so that XLSX and PPTX parsers can call it unmodified. It
MAY take, optionally, the NAME of the setting the member cap came from, used only to name that
setting in the member-count diagnostic: a format-agnostic label with no effect on acceptance. A
caller that passes no label MUST get the member-count message exactly as before.

Reuse is now executable: `XLSXParser` calls it with its own `xlsx_max_decompressed_bytes`, and
`PPTXParser` (`ingesta-pptx`) calls it with the shared `ooxml_max_decompressed_bytes` and its own
`pptx_max_members` (labelled `pptx_max_members`), before opening any part — a real deck has ~4
members per slide, so the shared `ooxml_max_members` (1024, unchanged for DOCX and XLSX) would
reject a legitimate deck long before `pptx_max_slides`. The PPTX reuse is pinned by the scenario
below.

#### Scenario: an archive whose true decompressed size crosses the cap is rejected

- GIVEN a zip-container fixture whose actual decompressed bytes cross the configured cap
- WHEN the bound processes it
- THEN it raises a rejection after reading no more than the cap plus one bounded read chunk of bytes
- _Verification note_: peak process memory is deliberately not asserted (unreliable in CI); the executable proxy is the count of bytes read against the cap

#### Scenario: a forged file_size header does not prevent rejection

- GIVEN a zip-container fixture whose `ZipInfo.file_size` header declares a small value while its true inflation crosses the configured cap
- WHEN the bound processes it
- THEN it is still rejected — the declared header value is never consulted to decide acceptance

#### Scenario: many members each under the cap, but cumulatively over it, are rejected

- GIVEN a zip-container fixture with N members, each individually decompressing to less than the configured cap, whose combined decompressed size exceeds it
- WHEN the bound processes it
- THEN it is rejected — proving the cap is cumulative, not per-member

#### Scenario: an archive within the cap is accepted

- GIVEN a zip-container fixture whose true decompressed size stays within the configured cap
- WHEN the bound processes it
- THEN it completes without rejection and the caller may proceed to parse the archive

#### Scenario: PPTXParser reuses the bound with the shared byte cap and its own member cap

- GIVEN `OOXML_MAX_DECOMPRESSED_BYTES`, `OOXML_MAX_MEMBERS` and `PPTX_MAX_MEMBERS` set to
  distinguishing values
- WHEN `PPTXParser.parse()` runs on a valid deck
- THEN `assert_decompression_within_bounds` is called exactly once with the shared byte cap, the
  `PPTX_MAX_MEMBERS` value (never `OOXML_MAX_MEMBERS`) and the label `pptx_max_members`, and a PPTX
  zip bomb is rejected by it
- _Verificación pytest:_ `test_pptx_reuses_the_ooxml_decompression_bound_with_its_own_member_cap`

#### Scenario: the member-count diagnostic names a setting only when the caller passes one

- GIVEN a zip with more members than the member cap
- WHEN the bound runs without a label, and then with the label `pptx_max_members`
- THEN the first message is byte-for-byte the pre-existing one, and the second appends
  `(pptx_max_members exceeded)`
- _Verificación pytest:_ `test_member_cap_message_names_a_setting_only_when_the_caller_passes_one`
