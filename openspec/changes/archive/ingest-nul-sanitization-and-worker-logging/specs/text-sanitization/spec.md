# Spec: text-sanitization

## Purpose

Saneo de texto de un único carácter (`U+0000`, NUL) tras el parseo de documentos y antes de
cualquier persistencia, garantizando que Postgres y OpenSearch reciben el mismo texto para el
mismo chunk. Nueva capability — no existe spec previo.

## Requirements

### Requirement: sanitize-nul-single-choke-point

El sistema MUST eliminar el carácter `U+0000` (NUL) del texto devuelto por `parser.parse(raw)`,
en un único punto de invocación dentro de `IngestDocumentUseCase.execute()`, inmediatamente
después del parseo (`ingest_document.py:212`) y antes de `ChunkingService.chunk()` (`:246`). El
sanitizador MUST ser una función pura `str -> str`, sin dependencias fuera de stdlib, y MUST
NOT invocarse en ningún parser (`pdf_parser.py`, `docx_parser.py`, `txt_parser.py`) ni en el
adapter de persistencia de Postgres (`chunk_repository.py`) ni en el adapter de OpenSearch.

`U+0000` MUST eliminarse, no reemplazarse por un carácter visible: es un carácter de control sin
representación textual, y sustituirlo introduciría ruido en texto que el RAG cita textualmente.
Ningún carácter distinto de `U+0000` MUST modificarse — un texto con `\x0B`, `\x1F` o `\t` MUST
pasar byte-idéntico. El saneo MUST NOT alterar `build_raw_storage_key` ni ningún hash derivado
del contenido (`upload_policy.py:131-148`): esos cómputos toman org_id/source_id/filename, nunca
el texto del chunk.

**Alternativa explícitamente rechazada**: sanear el rango completo de controles C0 (`\x01`–`\x1F`)
además de NUL. Rechazada como decisión de producto: NUL es el único carácter que Postgres rechaza
y el único con incidente reproducido; los demás son inocuos para la persistencia y eliminarlos
sin incidente alteraría silenciosamente contenido de documentos de cliente que el RAG cita
textualmente. Si un incidente futuro involucra otro carácter, ese incidente abre su propio cambio.

#### Scenario: un texto con NUL se sanea antes de persistir

- GIVEN un texto parseado que contiene uno o más caracteres `U+0000`
- WHEN `IngestDocumentUseCase.execute()` procesa ese texto
- THEN el texto que llega a `persist_chunks` no contiene ningún `U+0000`
- _Verificación pytest:_ `test_sanitize_removes_nul_before_persist_chunks`

#### Scenario: caracteres distintos de NUL pasan sin modificar

- GIVEN un texto parseado que contiene `\x0B`, `\x1F` y `\t` pero ningún `U+0000`
- WHEN el sanitizador procesa ese texto
- THEN el texto de salida es byte-idéntico al de entrada
- _Verificación pytest:_ `test_sanitize_preserves_non_nul_control_characters`

#### Scenario: los tres parsers siguen devolviendo NUL sin sanear

- GIVEN fixtures de PDF, DOCX y TXT que contienen `U+0000` en su contenido
- WHEN cada parser ejecuta `parse(raw)` de forma aislada
- THEN el texto devuelto por el parser todavía contiene `U+0000` (el saneo no ocurre en el parser)
- _Verificación pytest:_ `test_parsers_do_not_sanitize_nul_themselves`

#### Scenario: el saneo no afecta la clave de storage ni ningún hash

- GIVEN un texto con `U+0000` que se sanea durante la ingesta
- WHEN se calcula `build_raw_storage_key(org_id, source_id, filename)` para el mismo source
- THEN la clave resultante es idéntica a la que se calcularía sin saneo, porque la función no
  recibe el texto del chunk como argumento
- _Verificación pytest:_ `test_sanitization_does_not_affect_raw_storage_key`

### Requirement: sanitize-same-text-reaches-both-stores

El sistema MUST garantizar que, para un mismo `chunk.id`, el texto persistido en Postgres
(`persist_chunks`) y el texto indexado en OpenSearch (`_search_port.index`, campo `"text"`)
son idénticos. Esta es una invariante de corrección, no una preferencia de estilo: la escritura a
OpenSearch está envuelta en un `except Exception` best-effort deliberado
(`ingest_document.py:374-380`) que degrada a pgvector-only sin fallar el job — una divergencia de
texto introducida ahí NO fallaría el job y NO dejaría rastro, dejando a Postgres y al índice con
versiones distintas del mismo chunk indefinidamente, con el RAG citando texto que no coincide con
lo almacenado.

#### Scenario: Postgres y OpenSearch reciben el mismo texto para el mismo chunk id

- GIVEN un documento cuyo texto parseado contiene `U+0000`
- WHEN el pipeline de ingesta persiste el chunk en Postgres y lo indexa en OpenSearch
- THEN el texto almacenado en la fila de Postgres y el campo `"text"` indexado en OpenSearch para
  ese `chunk.id` son exactamente el mismo string, y ninguno de los dos contiene `U+0000`
- _Verificación pytest:_ `test_postgres_and_opensearch_receive_identical_sanitized_text`

### Requirement: sanitize-empty-result-marks-no-text-extracted

Si el saneo de `U+0000` deja el texto vacío o compuesto solo por espacios en blanco, el sistema
MUST tratarlo igual que un texto vacío tras el parseo: la `Source` se marca `failed` con el mismo
mensaje `"No text extracted from document"` (`ingestion-pipeline` spec, requirement
`pipeline-descarga-raw-parsea-chunk-persiste`), y no se crean chunks vacíos en la base de datos.
El sistema MUST NOT introducir un estado o mensaje distinto para este caso.

#### Scenario: un documento compuesto solo por NUL se marca sin texto extraído

- GIVEN un documento cuyo texto parseado consiste enteramente en caracteres `U+0000`
- WHEN el saneo elimina todos los `U+0000` y el resultado queda vacío
- THEN la `Source` se marca `failed` con el mensaje `"No text extracted from document"`
- AND no se persiste ningún chunk para ese source
- _Verificación pytest:_ `test_text_emptied_by_sanitization_marks_no_text_extracted`
