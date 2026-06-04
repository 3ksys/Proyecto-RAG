# Spec: chunking (delta — bloque-3-api-ingesta)

| Campo | Valor |
|-------|-------|
| Capability | `chunking` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.9 |
| Trazabilidad proposal | §What Changes §9 "Chunking: 512 tokens, 10% overlap, con metadata"; §Decisiones G4 (TokenCounter inyectable); §Riesgos R6 (tokenizer aproximado vs real de BGE-m3) |
| Decisiones resueltas | G4: `ChunkingService` recibe `TokenCounter` como dependencia inyectable; en B3 se usa aproximación por caracteres o tiktoken como proxy; en B4 se inyecta el tokenizer de BGE-m3 sin reescribir el servicio; chunk_size=512 tokens (objetivo), overlap_ratio=0.10 (10%); cada `Chunk` tiene metadata multi-tenant first-class: `org_id`, `project_id`, `source_id`, `source_type`, `source_url`, `chunk_index`, `language`, `embedding=None` |
| ADR relacionados | ADR-001 (hexagonal), G4 (tokenizer inyectable) |
| Archivos afectados | `apps/backend/src/mobeats_kb/application/services/chunking.py` (implementar `chunk()` que hoy devuelve `[]`) |
| Depende de | B3.0 (gate) |
| Habilita | B3.7 (ingestion pipeline llama `chunk()`), B4 (se inyecta tokenizer de BGE-m3) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_chunking.py -v --tb=short` |

---

## Nota de testing (Strict TDD)

Tests son **unit** (sin DB ni HTTP). El `ChunkingService` es puro — recibe texto y metadata, retorna `list[Chunk]`. Los tests DEBEN escribirse ANTES de implementar `chunk()`. El test `test_chunk_returns_nonempty_list` FALLA (RED) porque `chunk()` devuelve `[]`; se implementa y pasa (GREEN).

El `TokenCounter` en tests MUST ser inyectado como fake/stub (e.g., contar palabras o usar tiktoken liviano) — sin dependencia de transformers en unit tests.

Runner: `uv run pytest apps/backend/tests/unit/test_chunking.py -v --tb=short`

---

## ADDED Requirements

### Requirement: chunking-service-implementado

`ChunkingService.chunk(text, source, token_counter)` DEBE retornar una lista de `Chunk` no vacía para texto no vacío. Hoy devuelve `[]` (placeholder). MUST implementar la lógica real: dividir el texto en segmentos de aproximadamente `chunk_size` tokens con `overlap_ratio` de solapamiento. Cada `Chunk` DEBE tener toda la metadata multi-tenant correctamente poblada.

#### Scenario: texto corto (< chunk_size) produce un único chunk

- **GIVEN** texto de 100 tokens (`chunk_size=512`, `overlap_ratio=0.10`)
- **AND** `Source` con `org_id=<uuid>`, `project_id=<uuid>`, `source_id=<uuid>`, `source_type="manual"`, `source_url="manual://..."`
- **WHEN** `service.chunk(text, source, token_counter)`
- **THEN** retorna una lista con exactamente 1 `Chunk`
- **AND** el chunk tiene `chunk_index == 0`
- **AND** `chunk.text` contiene el texto completo (no truncado)
- _Verificación pytest:_ `test_short_text_produces_single_chunk`

#### Scenario: texto largo (> chunk_size) produce múltiples chunks

- **GIVEN** texto de 2000 tokens (`chunk_size=512`, `overlap_ratio=0.10`)
- **WHEN** `service.chunk(text, source, token_counter)`
- **THEN** retorna una lista con al menos 3 chunks
- **AND** los `chunk_index` son consecutivos empezando en 0
- _Verificación pytest:_ `test_long_text_produces_multiple_chunks`

#### Scenario: texto vacío produce lista vacía (sin chunks)

- **GIVEN** texto `""` (vacío)
- **WHEN** `service.chunk("", source, token_counter)`
- **THEN** retorna `[]`
- _Verificación pytest:_ `test_empty_text_produces_no_chunks`

---

### Requirement: overlap-10-porciento

Los chunks consecutivos DEBEN solaparse en aproximadamente el 10% del tamaño del chunk. El solapamiento garantiza que el contexto entre chunks no se pierde. La tolerancia aceptable es ±2% (es decir, el overlap puede ser 8%–12% del chunk_size).

#### Scenario: chunks consecutivos tienen overlap de ~10%

- **GIVEN** texto de 1500 tokens, `chunk_size=512`, `overlap_ratio=0.10`
- **WHEN** se generan múltiples chunks
- **THEN** el texto del inicio del chunk `i+1` solapa con el texto del final del chunk `i` en aproximadamente 51 tokens (10% de 512)
- **AND** el solapamiento está en el rango [41, 62] tokens (8%–12%)
- _Verificación pytest:_ `test_consecutive_chunks_have_10_percent_overlap` — medir overlap real entre chunk[0] y chunk[1]; assert en rango

#### Scenario: sin overlap entre chunks no consecutivos

- **GIVEN** chunks generados del mismo texto
- **WHEN** se comparan chunk[0] y chunk[2] (salteando uno)
- **THEN** el texto de chunk[0] y chunk[2] NO se solapan (el overlap es solo entre consecutivos)
- _Verificación pytest:_ `test_non_consecutive_chunks_have_no_overlap`

---

### Requirement: metadata-multi-tenant-completa

Cada `Chunk` retornado DEBE tener todos los campos de metadata correctamente poblados desde la `Source`. `embedding` DEBE ser `None` (B4 lo llena). `language` DEBE ser detectado o inferido (no `""`).

#### Scenario: chunk tiene org_id y project_id de la source

- **GIVEN** `Source` con `org_id = OrgId("org-uuid-1")` y `project_id = ProjectId("proj-uuid-1")`
- **WHEN** `service.chunk(text, source, token_counter)`
- **THEN** todos los chunks tienen `chunk.org_id.value == "org-uuid-1"` y `chunk.project_id.value == "proj-uuid-1"`
- _Verificación pytest:_ `test_chunks_have_correct_org_and_project_ids`

#### Scenario: chunk tiene source_id, source_type, source_url de la source

- **GIVEN** `Source` con `source_id`, `source_type = SourceType.MANUAL`, `source_url`
- **WHEN** `service.chunk(text, source, token_counter)`
- **THEN** todos los chunks tienen los campos correspondientes de la source
- _Verificación pytest:_ `test_chunks_have_source_metadata`

#### Scenario: chunk tiene embedding = None en B3

- **GIVEN** cualquier texto y source válidos
- **WHEN** `service.chunk(text, source, token_counter)`
- **THEN** todos los chunks tienen `chunk.embedding is None`
- _Verificación pytest:_ `test_chunks_have_no_embedding_in_b3`

#### Scenario: chunk tiene language detectado (no vacío)

- **GIVEN** texto en español (`"El documento describe los requisitos del sistema..."`)
- **WHEN** `service.chunk(text, source, token_counter)`
- **THEN** el campo `language` de los chunks es `"es"` (o equivalente ISO 639-1 detectado)
- **AND** NO es `""` ni `None`
- _Verificación pytest:_ `test_chunks_have_detected_language`

---

### Requirement: token-counter-inyectable

`ChunkingService` DEBE recibir el `TokenCounter` como dependencia inyectable (parámetro en el constructor o en el método `chunk()`). En B3 se usa una implementación simple (caracteres/4 o tiktoken). En B4 se inyecta el tokenizer de BGE-m3 sin cambiar el servicio.

#### Scenario: ChunkingService acepta TokenCounter personalizado

- **GIVEN** un `TokenCounter` fake que siempre retorna `len(text.split())` (conteo por palabras)
- **WHEN** se instancia `ChunkingService(token_counter=fake_counter)`
- **THEN** el servicio usa el contador fake (verificable por comportamiento: texto de 100 palabras → 1 chunk con fake counter de chunk_size=512)
- _Verificación pytest:_ `test_chunking_service_uses_injected_token_counter`

#### Scenario: swap del TokenCounter no requiere cambios en ChunkingService

- **GIVEN** dos implementaciones de `TokenCounter`: `CharacterTokenCounter` y `TiktokenCounter`
- **WHEN** se inyecta cada una por separado
- **THEN** `ChunkingService` funciona correctamente con ambas (produce chunks con tamaños diferentes, pero no hay errores)
- _Verificación pytest:_ `test_token_counter_swap_no_service_change`
