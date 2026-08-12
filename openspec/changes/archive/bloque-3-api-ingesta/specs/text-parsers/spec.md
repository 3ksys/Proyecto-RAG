# Spec: text-parsers (delta — bloque-3-api-ingesta)

| Campo | Valor |
|-------|-------|
| Capability | `text-parsers` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.8 |
| Trazabilidad proposal | §What Changes §8 "Parsers de texto: PDF, DOCX, TXT → texto limpio"; §Decisiones G3 (pypdf para PDF, python-docx para DOCX, charset-normalizer para TXT); §Riesgos R5 (parser frágil) |
| Decisiones resueltas | G3: `pypdf` como base para PDF (puro Python, liviano); `python-docx` para DOCX; lectura nativa con `charset-normalizer` para TXT; interfaz `Parser` por `content_type`/extensión; `pdfplumber` solo si se necesita extracción de tablas (decidido en design); Whisper/audio fuera de B3 (G7) |
| ADR relacionados | ADR-001 (hexagonal), G3 (parsers) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/parsers/` (nuevo: `pdf_parser.py`, `docx_parser.py`, `txt_parser.py`, `parser_factory.py`) |
| Depende de | B3.0 (gate) |
| Habilita | B3.7 (ingestion pipeline usa parsers) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_text_parsers.py -v --tb=short` con archivos fixture en `tests/fixtures/` |

---

## Nota de testing (Strict TDD)

Tests son **unit** con archivos fixture reales (no mocks). Los fixtures DEBEN existir en `apps/backend/tests/fixtures/`:
- `sample.pdf` — PDF con texto extraíble (mínimo 3 párrafos)
- `sample_no_text.pdf` — PDF escaneado/imagen (sin texto extraíble)
- `sample.docx` — DOCX con texto en párrafos y tabla
- `sample_empty.docx` — DOCX sin texto
- `sample_utf8.txt` — TXT en UTF-8
- `sample_latin1.txt` — TXT en Latin-1 (para testear charset-normalizer)

Los tests DEBEN escribirse ANTES de los parsers. El test `test_pdf_parser_returns_text` FALLA (RED) porque el parser no existe aún; se crea el parser y pasa (GREEN).

Runner: `uv run pytest apps/backend/tests/unit/test_text_parsers.py -v --tb=short`

---

## ADDED Requirements

### Requirement: interfaz-parser-por-tipo

MUST existir una interfaz/ABC `Parser` con un método `parse(raw: bytes) -> str`. MUST existir una `ParserFactory` (o función factory) que, dado un `content_type` o extensión de archivo, retorna el parser correcto. Los parsers concretos MUST NO exportar las librerías (`pypdf`, `python-docx`, `charset-normalizer`) fuera de su propio módulo.

> **Reconciliado con el código (Fase 7):** el parámetro del método es `raw` (no `data`, como decían los scenarios de abajo — coincide con design §7.2). Nombres reales implementados: `PDFParser`/`DOCXParser`/`TXTParser`, `ParserFactory.get_parser(content_type)`, `ParseError` (en `base.py`), `UnsupportedFormatError` (en `parser_factory.py`). Las libs vendor (`pypdf`/`docx`/`charset_normalizer`) están en `forbidden_modules` de import-linter (barrier hexagonal). DEUDA documentada para revisión: el `DOCXParser` extrae solo párrafos (no celdas de tabla — el fixture incluye una tabla que no se ingiere); decidir si las tablas entran en scope o se quita la tabla del fixture.

#### Scenario: ParserFactory retorna PDFParser para content_type application/pdf

- **GIVEN** `ParserFactory`
- **WHEN** se solicita `factory.get_parser("application/pdf")`
- **THEN** retorna una instancia de `PDFParser`
- _Verificación pytest:_ `test_factory_returns_pdf_parser_for_pdf_content_type`

#### Scenario: ParserFactory retorna DOCXParser para content_type docx

- **GIVEN** `ParserFactory`
- **WHEN** se solicita `factory.get_parser("application/vnd.openxmlformats-officedocument.wordprocessingml.document")`
- **THEN** retorna una instancia de `DOCXParser`
- _Verificación pytest:_ `test_factory_returns_docx_parser_for_docx_content_type`

#### Scenario: ParserFactory retorna TXTParser para content_type text/plain

- **GIVEN** `ParserFactory`
- **WHEN** se solicita `factory.get_parser("text/plain")`
- **THEN** retorna una instancia de `TXTParser`
- _Verificación pytest:_ `test_factory_returns_txt_parser_for_text_plain`

#### Scenario: ParserFactory lanza UnsupportedFormatError para tipo no soportado

- **GIVEN** `ParserFactory`
- **WHEN** se solicita `factory.get_parser("audio/mpeg")` (formato no soportado en B3)
- **THEN** se lanza `UnsupportedFormatError` con mensaje claro
- _Verificación pytest:_ `test_factory_raises_unsupported_format_for_audio`

---

### Requirement: pdf-parser

`PDFParser` MUST extraer texto de archivos PDF con texto embebido usando `pypdf`. MUST retornar el texto concatenado de todas las páginas, separado por saltos de línea. Si el PDF no tiene texto extraíble, MUST retornar `""` (no lanzar excepción). Si el PDF está corrupto o no es un PDF válido, MUST lanzar `ParseError`.

#### Scenario: PDFParser extrae texto de PDF con contenido

- **GIVEN** `sample.pdf` (fixture con texto conocido en 3 párrafos)
- **WHEN** `pdf_parser.parse(data=open("sample.pdf", "rb").read())`
- **THEN** retorna un string no vacío que contiene el texto de los párrafos
- _Verificación pytest:_ `test_pdf_parser_returns_text_from_sample_pdf` — assert `len(text) > 0`; assert texto conocido presente

#### Scenario: PDFParser retorna string vacío para PDF sin texto

- **GIVEN** `sample_no_text.pdf` (fixture imagen escaneada)
- **WHEN** `pdf_parser.parse(data=...)`
- **THEN** retorna `""` (sin lanzar excepción)
- _Verificación pytest:_ `test_pdf_parser_returns_empty_string_for_scanned_pdf`

#### Scenario: PDFParser lanza ParseError para bytes inválidos

- **GIVEN** `data = b"not a pdf at all"`
- **WHEN** `pdf_parser.parse(data=data)`
- **THEN** se lanza `ParseError` con mensaje que menciona el tipo de documento
- _Verificación pytest:_ `test_pdf_parser_raises_parse_error_for_invalid_bytes`

---

### Requirement: docx-parser

`DOCXParser` MUST extraer texto de archivos DOCX usando `python-docx`. MUST retornar el texto de todos los párrafos concatenados. Si el DOCX no tiene párrafos con texto, MUST retornar `""`. Si el archivo no es un DOCX válido, MUST lanzar `ParseError`.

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

---

### Requirement: txt-parser

`TXTParser` MUST leer archivos de texto plano y detectar el encoding con `charset-normalizer`. MUST retornar el texto decodificado como string. Si el encoding no puede determinarse con confianza mínima (configurable), MUST retornar el texto con decodificación best-effort (UTF-8 fallback, reemplazando caracteres inválidos). NO lanzar excepción por encoding incorrecto.

#### Scenario: TXTParser lee archivo UTF-8 correctamente

- **GIVEN** `sample_utf8.txt` (fixture en UTF-8)
- **WHEN** `txt_parser.parse(data=...)`
- **THEN** retorna el texto decodificado correctamente (sin caracteres `�`)
- _Verificación pytest:_ `test_txt_parser_reads_utf8_correctly`

#### Scenario: TXTParser detecta y lee archivo Latin-1

- **GIVEN** `sample_latin1.txt` (fixture en Latin-1 con caracteres como `ñ`, `é`)
- **WHEN** `txt_parser.parse(data=...)`
- **THEN** retorna el texto con los caracteres especiales correctamente decodificados
- _Verificación pytest:_ `test_txt_parser_detects_latin1_and_decodes_correctly` — assert `"ñ" in text` o equivalente

#### Scenario: TXTParser con bytes no decodificables retorna best-effort sin excepción

- **GIVEN** bytes que no corresponden a ningún encoding conocido con confianza alta
- **WHEN** `txt_parser.parse(data=...)`
- **THEN** retorna un string (puede contener `�` como replacement) sin lanzar excepción
- _Verificación pytest:_ `test_txt_parser_handles_undecodable_bytes_without_exception`
