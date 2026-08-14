# Spec: archive-decompression-bound

## Purpose

A shared, format-agnostic governed-read bound that caps how many bytes a zip-container archive
(OOXML: DOCX today, XLSX/PPTX intended reuse) may decompress to, before any consumer library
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

The bound's signature MUST take only bytes/stream plus a cap — no parameter or behavior specific
to DOCX or any other single OOXML format — so that a future XLSX/PPTX parser can call it
unmodified.

**Not executable today**: that a future XLSX/PPTX parser can reuse the bound unmodified cannot be
exercised by an automated test while no such parser exists yet. It is verified by code review of
the bound's signature (bytes/stream + cap only), not by a scenario below.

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
