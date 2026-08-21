# Delta for text-parsers

| Field | Value |
|---|---|
| Capability | `text-parsers` |
| Base spec | `openspec/specs/text-parsers/spec.md` |
| Change | `ingest-markdown-json-and-decompression-bound` |
| Proposal ref | Scope items 1, 3; D1, D3; `RISK-002-CAP` |

> **Scope update (2026-08-14)**: the `json-parser-key-path-flattening` and
> `json-parser-depth-guard` requirements that used to live in this delta were
> REMOVED — JSON ingestion was descoped after a bounded review escalate (see
> `proposal.md`'s "Scope update" note and `reviews/verify.md`). They are not
> archived here; the full requirement text, with its scenarios, now lives in
> `openspec/changes/ingest-json-source-type/` as the starting point for that
> deferred change.

## ADDED Requirements

### Requirement: markdown-content-type-aliases-txt-parser

`ParserFactory` MUST resolve `text/markdown` to the same `TXTParser` class/instance it returns for
`text/plain`. No dedicated markdown parser class MUST be introduced. Decoding, encoding detection,
and output (including that markdown syntax such as `#`, `**`, and code fences is NOT stripped) MUST
be identical between the two content types for the same bytes.

#### Scenario: ParserFactory returns TXTParser for text/markdown

- GIVEN `ParserFactory`
- WHEN `get_parser("text/markdown")` is called
- THEN it returns a `TXTParser` instance, the same class returned for `text/plain`

#### Scenario: markdown bytes parse identically regardless of declared content type

- GIVEN a `.md` fixture's raw bytes
- WHEN the bytes are parsed once via `get_parser("text/plain")` and once via `get_parser("text/markdown")`
- THEN both calls return the exact same string, with markdown syntax present verbatim

## MODIFIED Requirements

### Requirement: docx-parser

`DOCXParser` MUST extraer texto de archivos DOCX usando `python-docx`. MUST retornar el texto de
todos los párrafos concatenados. Si el DOCX no tiene párrafos con texto, MUST retornar `""`. Si el
archivo no es un DOCX válido, MUST lanzar `ParseError`.

Before constructing `docx.Document(...)`, `DOCXParser` MUST pass the raw bytes through the shared
decompression bound defined by capability `archive-decompression-bound` (identifier
`RISK-002-CAP`). If the bound rejects the input, `DOCXParser` MUST raise `ParseError` and MUST NOT
proceed to `docx.Document(...)`.
(Previously: `DOCXParser` called `docx.Document(...)` directly on raw bytes with no pre-validation
of decompressed size.)

#### Scenario: DOCXParser extrae texto de DOCX con contenido

- **GIVEN** `sample.docx` (fixture con párrafos y tabla)
- **WHEN** `docx_parser.parse(data=...)`
- **THEN** retorna un string no vacío con el texto de los párrafos
- _Verificación pytest:_ `test_docx_parser_returns_text_from_sample_docx`

#### Scenario: DOCXParser retorna string vacío para DOCX sin texto

- **GIVEN** `sample_empty.docx` (fixture sin párrafos con texto)
- **WHEN** `docx_parser.parse(data=...)`
- **THEN** retorna `""`
- _Verificación pytest:_ `test_docx_parser_returns_empty_for_empty_docx`

#### Scenario: DOCXParser lanza ParseError para bytes no-DOCX

- **GIVEN** `data = b"not a docx"`
- **WHEN** `docx_parser.parse(data=data)`
- **THEN** se lanza `ParseError`
- _Verificación pytest:_ `test_docx_parser_raises_parse_error_for_invalid_bytes`

#### Scenario: a DOCX that crosses the decompression bound is rejected before python-docx runs

- GIVEN a DOCX fixture whose members, decompressed, cross the configured cumulative cap
- WHEN `DOCXParser.parse()` is called
- THEN it raises `ParseError` and `docx.Document(...)` is never reached
