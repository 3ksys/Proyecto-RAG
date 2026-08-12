# Spec: chunking

> **Capability:** `chunking`
> **Origen:** `openspec/changes/bloque-3-api-ingesta/specs/chunking/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-3-api-ingesta`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `RECONCILIACION spec vs design (resuelta en Fase 8, 2026-06-06)` (antes de los requirements); `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `chunking` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.9 |
| Trazabilidad proposal | §What Changes §9 "Chunking: 512 tokens, 10% overlap, con metadata"; §Decisiones G4 (TokenCounter inyectable); §Riesgos R6 (tokenizer aproximado vs real de BGE-m3) |
| Decisiones resueltas | G4: `ChunkingService` recibe `TokenCounter` como dependencia inyectable en el CONSTRUCTOR; en B3 se usa `CharTokenCounter` (~4 chars/token, stdlib only); en B4 se inyecta el tokenizer de BGE-m3 sin reescribir el servicio; chunk_size=512 tokens (objetivo), overlap_ratio=0.10 (10%); `chunk()` devuelve `list[str]` (texto plano — la materialización de objetos `Chunk` con metadata es responsabilidad del worker, Fase 10) |
| ADR relacionados | ADR-001 (hexagonal), G4 (tokenizer inyectable) |
| Archivos afectados | `apps/backend/src/mobeats_kb/application/services/chunking.py` (implementado en Fase 8.2) |
| Test | `apps/backend/tests/unit/test_chunking_service.py` (25 tests, 95.79% branch coverage) |
| Depende de | B3.0 (gate) |
| Habilita | B3.7 (ingestion pipeline llama `chunk()`), B4 (se inyecta tokenizer de BGE-m3) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_chunking_service.py -v --tb=short -o addopts="" --cov=mobeats_kb.application.services.chunking --cov-branch --cov-fail-under=90` |

---

## RECONCILIACION spec vs design (resuelta en Fase 8, 2026-06-06)

**Divergencia detectada:** la spec original describía `chunk(text, source, token_counter) -> list[Chunk]` con metadata multi-tenant completa (`org_id`, `project_id`, `source_id`, `source_type`, `source_url`, `chunk_index`, `language` detectado, `embedding=None`). El design §7.3 + tasks 8.2 son la fuente de verdad y describen `chunk(text, language="en") -> list[str]`.

**Resolución (design §7.1 pasos 4–5 es explícito):**

1. `ChunkingService.chunk()` devuelve `list[str]` — texto plano de cada segmento. El servicio es PURO: sin metadata, sin detección de language, sin construcción de objetos `Chunk`.
2. `TokenCounter` se inyecta en el **constructor** (`ChunkingService.__init__`), no en el método `chunk()`.
3. `language` es un **parámetro de entrada** de `chunk()` (hint del llamador), no algo que el servicio detecta.
4. La **materialización de objetos `Chunk`** con toda la metadata multi-tenant (`org_id`, `project_id`, `source_id`, `source_url`, `chunk_index`, `language`, `embedding=None`) es responsabilidad del **worker** en **Fase 10 (B3.7)** — el paso 5 del flujo `ingest_source`.
5. Los requirements `metadata-multi-tenant-completa` y `language detectado` de la spec original quedan re-asignados a Fase 10, no a `ChunkingService`.

**Resultado:** `ChunkingService` permanece puro (`application/services/`, sin imports de infra, verificado por `import-linter`). El worker (infra) es el único responsable de ensamblar el objeto `Chunk` con su metadata completa.

---

## Nota de testing (Strict TDD)

Tests son **unit** (sin DB ni HTTP). El `ChunkingService` es puro — recibe texto, retorna `list[str]`. Los tests se escribieron ANTES de implementar `chunk()` (Fase 8.1 RED → 8.2 GREEN). El `TokenCounter` en tests es un fake determinístico (`WordTokenCounter` que cuenta palabras), no la heurística real de `CharTokenCounter`.

Runner: `uv run pytest apps/backend/tests/unit/test_chunking_service.py -v --tb=short -o addopts="" --cov=mobeats_kb.application.services.chunking --cov-branch --cov-fail-under=90`

El `TokenCounter` en tests MUST ser inyectado como fake/stub (e.g., contar palabras o usar tiktoken liviano) — sin dependencia de transformers en unit tests.

Runner: `uv run pytest apps/backend/tests/unit/test_chunking.py -v --tb=short`

---

## Requirements

### Requirement: chunking-service-implementado

`ChunkingService.chunk(text, language="en") -> list[str]` DEBE retornar una lista de strings no vacía para texto no vacío. Hoy devuelve `[]` (placeholder). MUST implementar la lógica real: dividir el texto en segmentos de aproximadamente `chunk_size` tokens con `overlap_ratio` de solapamiento. Devuelve `list[str]` (texto plano). La metadata multi-tenant (org_id, source_id, chunk_index, etc.) la construye el worker en Fase 10.

#### Scenario: texto corto (< chunk_size) produce un único chunk

- **GIVEN** texto de 100 tokens (`chunk_size=512`, `overlap_ratio=0.10`)
- **WHEN** `service.chunk(text)`
- **THEN** retorna una lista con exactamente 1 string
- **AND** el string contiene el texto completo (no truncado)
- _Verificación pytest:_ `test_short_text_returns_single_chunk`

#### Scenario: texto largo (> chunk_size) produce múltiples chunks

- **GIVEN** texto de 2000 tokens (`chunk_size=512`, `overlap_ratio=0.10`)
- **WHEN** `service.chunk(text)`
- **THEN** retorna una lista con al menos 3 strings
- _Verificación pytest:_ `test_long_text_is_split_into_multiple_chunks`

#### Scenario: texto vacío produce lista vacía

- **GIVEN** texto `""` (vacío)
- **WHEN** `service.chunk("")`
- **THEN** retorna `[]`
- _Verificación pytest:_ `test_empty_text_returns_empty_list`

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

### Requirement: metadata-multi-tenant-completa [RESPONSABILIDAD DEL WORKER — FASE 10]

> **RECONCILIACION (Fase 8, 2026-06-06):** Los scenarios de metadata (org_id, project_id, source_id, source_type, source_url, chunk_index, language detectado, embedding=None) son responsabilidad del **worker en Fase 10 (B3.7)**, NO de `ChunkingService`. El servicio es PURO: recibe texto, devuelve `list[str]`. El worker materializa los objetos `Chunk` con toda la metadata (paso 5 de `ingest_source`).
>
> Los scenarios a continuación se re-asignan a la spec `ingestion-pipeline` (Fase 10) donde aplican.

#### Scenario: worker materializa chunks con org_id y project_id de la source [FASE 10]

- **GIVEN** `Source` con `org_id`, `project_id` y texto chunkificado por `ChunkingService`
- **WHEN** el worker ejecuta el paso 5 de `ingest_source` (materialización)
- **THEN** cada objeto `Chunk` tiene `org_id` y `project_id` de la `Source`
- _Pertenece a:_ spec `ingestion-pipeline` §materialización-de-chunks (Fase 10)

#### Scenario: worker materializa chunks con source_id, source_type, source_url [FASE 10]

- _Pertenece a:_ spec `ingestion-pipeline` §materialización-de-chunks (Fase 10)

#### Scenario: embedding es None en B3 (lo llena B4) [FASE 10]

- _Pertenece a:_ spec `ingestion-pipeline` §materialización-de-chunks (Fase 10)

#### Scenario: language de los chunks viene del parámetro del worker [FASE 10]

- `ChunkingService.chunk(text, language)` recibe `language` como INPUT del llamador (el worker)
- El servicio NO detecta language — lo pasa a través al llamador que lo usa al materializar el `Chunk`
- _Pertenece a:_ spec `ingestion-pipeline` §materialización-de-chunks (Fase 10)

---

### Requirement: token-counter-inyectable

`ChunkingService` DEBE recibir el `TokenCounter` como dependencia inyectable en el **constructor** `__init__`. En B3 se usa `CharTokenCounter` (~4 chars/token, stdlib only). En B4 se inyecta el tokenizer de BGE-m3 sin cambiar el servicio. El `TokenCounter` es un `Protocol` (structural typing).

#### Scenario: ChunkingService acepta TokenCounter personalizado en el constructor

- **GIVEN** un `TokenCounter` fake que retorna `len(text.split())` (conteo por palabras)
- **WHEN** se instancia `ChunkingService(token_counter=fake_counter)`
- **THEN** el servicio usa el contador fake (verificable: call_count > 0 tras chunk())
- _Verificación pytest:_ `test_token_counter_is_injectable`

#### Scenario: swap del TokenCounter no requiere cambios en ChunkingService

- **GIVEN** dos implementaciones de `TokenCounter`: `WordTokenCounter` y `FixedTokenCounter`
- **WHEN** se inyecta cada una por separado
- **THEN** `ChunkingService` funciona correctamente con ambas (produce chunks con tamaños diferentes, pero sin errores)
- _Verificación pytest:_ `test_token_counter_changes_chunking_behaviour`

#### Scenario: sin token_counter inyectado se usa CharTokenCounter por defecto

- **GIVEN** `ChunkingService()` sin `token_counter` explícito
- **THEN** usa `CharTokenCounter()` internamente — funciona correctamente
- _Verificación pytest:_ `test_char_token_counter_default_is_used_when_none_injected`
