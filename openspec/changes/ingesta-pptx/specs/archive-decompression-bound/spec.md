# Delta for archive-decompression-bound

Base: `openspec/specs/archive-decompression-bound/spec.md`. Cambio `ingesta-pptx` (carril **Medio**).

El requirement declaraba "**Not executable today**" la reutilización por un parser PPTX. Con
`PPTXParser` registrado, esa reutilización es ejecutable y queda fijada por un escenario. Se modifica
el bloque entero; cambia el párrafo "Not executable today" y se agrega un escenario al final. Los
escenarios existentes se transcriben sin cambios.

**Nota para el archivo (prosa no normativa):** el `## Purpose` de la spec dice "(OOXML: DOCX today, XLSX/PPTX intended reuse) may decompress to";
al archivar debe pasar a "(OOXML: DOCX, XLSX and PPTX) may decompress to".

## MODIFIED Requirements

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

The bound's signature MUST take only bytes/stream plus a cap — no parameter or behavior specific
to DOCX or any other single OOXML format — so that XLSX and PPTX parsers can call it unmodified.

Reuse is now executable: `XLSXParser` calls it with its own `xlsx_max_decompressed_bytes`, and
`PPTXParser` (`ingesta-pptx`) calls it with the shared `ooxml_max_decompressed_bytes` and
`ooxml_max_members`, before opening any part. The PPTX reuse is pinned by the scenario below.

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

#### Scenario: PPTXParser reuses the bound unmodified with the shared OOXML settings

- GIVEN `OOXML_MAX_DECOMPRESSED_BYTES` and `OOXML_MAX_MEMBERS` set to distinguishing values
- WHEN `PPTXParser.parse()` runs on a valid deck
- THEN `assert_decompression_within_bounds` is called exactly once with exactly those two values,
  and a PPTX zip bomb is rejected by it
- _Verificación pytest:_ `test_pptx_reuses_the_ooxml_decompression_bound_unmodified`
