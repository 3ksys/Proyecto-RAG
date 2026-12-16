# Spec: chunking-bge-tokenizer

> **Producido al archivar.** Esta spec es el resultado del merge de los deltas de dos cambios,
> aplicados en este orden:
>
> ```
> bloque-4-embeddings  →  sources-debt-paydown
> ```
>
> Ambos deltas son **puramente aditivos** (`ADDED`): no hay bloques `MODIFIED` ni `REMOVED`, por lo
> que no hubo ninguna resolución destructiva. El texto de cada requirement se transcribe
> **verbatim** desde su delta de origen, incluidas todas las líneas `_Verificación pytest:_`.
>
> El delta de `bloque-4-embeddings` está en español; el de `sources-debt-paydown` en inglés. Se
> preserva el idioma original de cada uno — no se traduce nada al mergear.
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez mergeado — todo requirement que sobrevive es
> simplemente un requirement. Los encabezados `## ADDED Requirements` de los deltas se renombran por
> lo tanto a un único **`## Requirements`**, y no se arrastra ningún `## MODIFIED Requirements`. El
> origen de cada requirement queda registrado en el mapa de procedencia de abajo.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Requirements aportados |
|---|---|---|---|
| `bloque-4-embeddings` | base | §What Changes §6; §Decisiones cerradas D6; §Riesgos R8 | 5 (`ADDED`) |
| `sources-debt-paydown` | 2.º | `design.md` — D9 | 1 (`ADDED`) |
| | | **Total** | **6 requirements** |

### Mapa requirement → origen

| # | Requirement | Aportado por | Origen (`file:line`) |
|---|---|---|---|
| 1 | `bge-token-counter-implementa-protocol` | `bloque-4-embeddings` | `openspec/changes/bloque-4-embeddings/specs/chunking-bge-tokenizer/spec.md:37` |
| 2 | `bge-token-counter-diverge-del-proxy-char` | `bloque-4-embeddings` | `.../bloque-4-embeddings/specs/chunking-bge-tokenizer/spec.md:64` |
| 3 | `tokenizer-carga-una-sola-vez` | `bloque-4-embeddings` | `.../bloque-4-embeddings/specs/chunking-bge-tokenizer/spec.md:84` |
| 4 | `chunking-service-inyecta-bge-token-counter` | `bloque-4-embeddings` | `.../bloque-4-embeddings/specs/chunking-bge-tokenizer/spec.md:105` |
| 5 | `regresion-b3-char-token-counter-default` | `bloque-4-embeddings` | `.../bloque-4-embeddings/specs/chunking-bge-tokenizer/spec.md:142` |
| 6 | `chunking-bge-tokenizer-loads-without-outbound-network` | `sources-debt-paydown` | `.../sources-debt-paydown/specs/chunking-bge-tokenizer/spec.md:12` |

### Metadatos heredados de `bloque-4-embeddings`

| Campo | Valor |
|-------|-------|
| Capability | `chunking-bge-tokenizer` |
| Change | `bloque-4-embeddings` |
| Tarea roadmap | B4.6 |
| Trazabilidad proposal | §What Changes §6 "BgeTokenCounter real en ChunkingService (B4.6)"; §Decisiones cerradas D6; §Riesgos R8 (tokenizer pesado infla imagen/cold-start) |
| Decisiones resueltas | D6: `BgeTokenCounter` real ENTRA en B4, inyectado por constructor en `ChunkingService`; sin cambiar `chunking.py`; `CharTokenCounter` sigue siendo el default (regresión B3 verde); el tokenizer se carga/cachea una única vez por instancia |
| ADR relacionados | ADR pendiente (B4 design): elección de librería `tokenizers` standalone (vs `transformers` completa) para minimizar imagen y cold-start (R8) |
| Archivos afectados | `apps/backend/src/mobeats_kb/application/services/chunking.py` (sin cambios — el servicio ya es extensible vía inyección; el Protocol `TokenCounter` queda PURO); `apps/backend/src/mobeats_kb/infrastructure/tokenizers/bge_token_counter.py` (nuevo — **en infra**, importa `tokenizers`, confinado por el lint); `apps/backend/pyproject.toml` (dep nueva: `tokenizers` + `forbidden_modules`); `apps/backend/tests/unit/test_bge_token_counter.py` (nuevo); `apps/backend/tests/unit/test_chunking_service_bge.py` (nuevo) |
| Depende de | B3 completo (gate — `ChunkingService` + `CharTokenCounter` funcionales, tests B3 verdes); B4.1 parcial (el tokenizer de BGE-m3 se descarga en la imagen o via cache de HuggingFace Hub — el modelo Ollama de B4.1 NO es necesario para el tokenizer, pero las credenciales/red deben estar disponibles en CI) |
| Habilita | B4.7 (`IngestDocumentUseCase` puede recibir un `ChunkingService` con `BgeTokenCounter` real; los 512 tokens de cada chunk respetan el límite real del modelo antes de llamar a `embed_batch`) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_bge_token_counter.py apps/backend/tests/unit/test_chunking_service_bge.py -v --tb=short` (unit, sin testcontainers; el tokenizer real de BGE-m3 se carga desde cache de HuggingFace Hub o fixture local) |

### Metadatos heredados de `sources-debt-paydown`

| Field | Value |
|---|---|
| Capability | `chunking-bge-tokenizer` |
| Base spec | `openspec/changes/bloque-4-embeddings/specs/chunking-bge-tokenizer/spec.md` |
| Change | `sources-debt-paydown` |
| Design ref | `design.md` — D9 |

---

## Nota de testing (Strict TDD) — heredada de `bloque-4-embeddings`

Esta capability SIGUE el patrón de inyección de estrategia (G4 de B3): el `BgeTokenCounter` es una implementación concreta del Protocol `TokenCounter` definido en `chunking.py`. Los tests DEBEN:

- Instanciar `BgeTokenCounter` directamente y verificar que `.count(text)` retorna el conteo real de tokens del tokenizer de BGE-m3 (NO la aproximación de 4 chars/token).
- Verificar que `ChunkingService(token_counter=BgeTokenCounter())` respeta el límite de 512 tokens **medido con el tokenizer real** para cada chunk producido.
- Verificar que `ChunkingService()` (sin `token_counter`) sigue usando `CharTokenCounter` y que los tests de B3 pasan sin cambios (regresión).
- Verificar que el tokenizer se inicializa exactamente una vez por instancia de `BgeTokenCounter` (no por cada llamada a `.count()`).

Los tests DEBEN existir y fallar (RED) antes de que `BgeTokenCounter` se implemente; la implementación los hace pasar (GREEN). El test `test_bge_counter_count_differs_from_char_proxy` FALLA si `BgeTokenCounter` no existe aún.

Runner: `uv run pytest apps/backend/tests/unit/test_bge_token_counter.py apps/backend/tests/unit/test_chunking_service_bge.py -v --tb=short`

> **Nota de reconciliación (resuelta por el design B4):** el `design.md` de B4 (§6/§7/§10) cerró los puntos que esta spec dejó abiertos: (1) la librería es **`tokenizers`** standalone (no `transformers`); (2) `BgeTokenCounter` vive en **`infrastructure/tokenizers/bge_token_counter.py`** (NO en `application/services/`) porque importa el vendor SDK `tokenizers`, que el contrato hexagonal `import-linter` confina a infra — el Protocol `TokenCounter` permanece puro en `application/services/chunking.py` y el counter se inyecta desde el composition root del worker. Esta spec ya refleja esa ubicación en "Archivos afectados".

---

## Requirements

### Requirement: bge-token-counter-implementa-protocol

`BgeTokenCounter` MUST implementar el Protocol `TokenCounter` definido en `apps/backend/src/mobeats_kb/application/services/chunking.py`. El método `count(self, text: str) -> int` MUST utilizar el tokenizer real del modelo BGE-m3 (BAAI/bge-m3) para contar tokens — NO un proxy de caracteres. La clase MUST satisfacer el Protocol `TokenCounter` de forma estructural (duck typing / `isinstance` check con `@runtime_checkable`).

#### Scenario: BgeTokenCounter satisface el Protocol TokenCounter

- **GIVEN** el Protocol `TokenCounter` definido en `chunking.py` con `@runtime_checkable`
- **WHEN** se instancia `counter = BgeTokenCounter()`
- **THEN** `isinstance(counter, TokenCounter)` retorna `True`
- _Verificación pytest:_ `test_bge_counter_satisfies_token_counter_protocol`

#### Scenario: count() retorna un entero positivo para texto no vacío

- **GIVEN** un `BgeTokenCounter` instanciado
- **WHEN** se llama `counter.count("Hello world this is a test sentence")`
- **THEN** el resultado es un `int` mayor que 0
- _Verificación pytest:_ `test_bge_counter_returns_positive_int_for_nonempty_text`

#### Scenario: count() retorna 0 o 1 para texto vacío

- **GIVEN** un `BgeTokenCounter` instanciado
- **WHEN** se llama `counter.count("")`
- **THEN** el resultado es un `int` mayor o igual a 0 (no lanza excepción)
- _Verificación pytest:_ `test_bge_counter_handles_empty_string`

---

### Requirement: bge-token-counter-diverge-del-proxy-char

El conteo de tokens de `BgeTokenCounter` MUST diferir del proxy `CharTokenCounter` para textos representativos. La diferencia MUST ser medible: para un texto de exactamente 512 tokens reales de BGE-m3, `CharTokenCounter.count()` SHALL producir un valor significativamente distinto (por encima o por debajo del límite real), demostrando que el proxy era inexacto. Esto justifica la decisión D6.

#### Scenario: BgeTokenCounter difiere del proxy CharTokenCounter en texto representativo

- **GIVEN** un texto cuyo conteo real de tokens BGE-m3 es conocido (p.ej. una cadena construida para tener exactamente N tokens reales)
- **WHEN** se compara `BgeTokenCounter().count(text)` vs `CharTokenCounter().count(text)`
- **THEN** los valores son distintos (la diferencia absoluta es mayor que 0)
- _Verificación pytest:_ `test_bge_counter_count_differs_from_char_proxy`

#### Scenario: BgeTokenCounter cuenta subcadenas de alto-BPE correctamente

- **GIVEN** un texto con tokens BPE compuestos (p.ej. palabras técnicas, siglas o texto multilingual ES+EN que el proxy de 4 chars/token subestimaría o sobreestimaría)
- **WHEN** se llama `BgeTokenCounter().count(text)`
- **THEN** el resultado es consistente con la tokenización BPE real de BGE-m3 (verificado con fixture de salida conocida del tokenizer)
- _Verificación pytest:_ `test_bge_counter_handles_bpe_subword_tokens`

---

### Requirement: tokenizer-carga-una-sola-vez

El tokenizer de BGE-m3 (objeto HuggingFace `Tokenizer` o `AutoTokenizer`) MUST cargarse exactamente una vez por instancia de `BgeTokenCounter`, en el momento de la construcción (`__init__`). Las llamadas sucesivas a `count()` MUST reutilizar el tokenizer ya cargado — NO re-cargarlo desde disco o red. Esto satisface R8 (control de cold-start) y la decisión del design de cachear el tokenizer.

#### Scenario: el tokenizer se inicializa una sola vez en __init__

- **GIVEN** una clase `BgeTokenCounter` con el tokenizer almacenado como atributo de instancia (`self._tokenizer`)
- **WHEN** se instancia `counter = BgeTokenCounter()`
- **THEN** `counter._tokenizer` no es `None` y es el mismo objeto en toda la vida de la instancia
- _Verificación pytest:_ `test_bge_counter_tokenizer_loaded_once_at_init`

#### Scenario: múltiples llamadas a count() no recargan el tokenizer

- **GIVEN** un `BgeTokenCounter` instanciado
- **AND** el tokenizer mockeado/espiado para contar cargas
- **WHEN** se llama `counter.count(text)` diez veces consecutivas
- **THEN** el tokenizer se cargó exactamente una vez (el spy/mock registra 1 carga, no 10)
- _Verificación pytest:_ `test_bge_counter_count_does_not_reload_tokenizer`

---

### Requirement: chunking-service-inyecta-bge-token-counter

`ChunkingService` MUST aceptar una instancia de `BgeTokenCounter` vía el parámetro `token_counter` del constructor, sin modificar el código de `chunking.py`. Cuando se inyecta `BgeTokenCounter`, los chunks producidos MUST respetar el límite de `chunk_size` tokens **medido con el tokenizer real de BGE-m3** — es decir, ningún chunk producido SHALL exceder `chunk_size` tokens según `BgeTokenCounter.count()`.

#### Scenario: ChunkingService acepta BgeTokenCounter sin modificar chunking.py

- **GIVEN** `BgeTokenCounter` que satisface el Protocol `TokenCounter`
- **WHEN** se instancia `service = ChunkingService(chunk_size=512, token_counter=BgeTokenCounter())`
- **THEN** la instancia se crea sin error y `service._counter` es la instancia de `BgeTokenCounter` pasada
- _Verificación pytest:_ `test_chunking_service_accepts_bge_token_counter`

#### Scenario: ningún chunk excede 512 tokens BGE-m3 reales

- **GIVEN** `service = ChunkingService(chunk_size=512, token_counter=BgeTokenCounter())`
- **AND** un texto de 1500 tokens reales de BGE-m3 (fixture con conteo verificado)
- **WHEN** `chunks = service.chunk(text)`
- **THEN** para todo chunk en `chunks`: `BgeTokenCounter().count(chunk) <= 512`
- _Verificación pytest:_ `test_chunking_service_bge_no_chunk_exceeds_512_real_tokens`

#### Scenario: texto de exactamente 512 tokens reales produce un único chunk

- **GIVEN** `service = ChunkingService(chunk_size=512, token_counter=BgeTokenCounter())`
- **AND** un texto cuyo `BgeTokenCounter().count(text) == 512`
- **WHEN** `chunks = service.chunk(text)`
- **THEN** `len(chunks) == 1` y `chunks[0] == text.strip()` (o equivalente con mismo contenido)
- _Verificación pytest:_ `test_chunking_service_bge_exact_512_tokens_is_single_chunk`

#### Scenario: texto de 513 tokens reales produce dos chunks

- **GIVEN** `service = ChunkingService(chunk_size=512, token_counter=BgeTokenCounter())`
- **AND** un texto cuyo `BgeTokenCounter().count(text) == 513`
- **WHEN** `chunks = service.chunk(text)`
- **THEN** `len(chunks) == 2` y `BgeTokenCounter().count(chunks[0]) <= 512`
- _Verificación pytest:_ `test_chunking_service_bge_513_tokens_splits_into_two_chunks`

---

### Requirement: regresion-b3-char-token-counter-default

`ChunkingService()` instanciado SIN `token_counter` MUST continuar usando `CharTokenCounter` como default. Los tests de B3 que ejercitan el `ChunkingService` MUST pasar sin ningún cambio. La adición de `BgeTokenCounter` MUST NOT romper la compatibilidad hacia atrás del constructor ni el comportamiento del chunking con el proxy de caracteres.

#### Scenario: ChunkingService sin token_counter usa CharTokenCounter por defecto

- **GIVEN** `service = ChunkingService()` (sin pasar `token_counter`)
- **WHEN** se inspecciona `service._counter`
- **THEN** `isinstance(service._counter, CharTokenCounter)` es `True`
- _Verificación pytest:_ `test_chunking_service_default_uses_char_token_counter`

#### Scenario: tests de B3 siguen verdes con la adición de BgeTokenCounter

- **GIVEN** el suite completo de tests de B3 (`apps/backend/tests/`)
- **AND** `BgeTokenCounter` implementado y disponible en el módulo `services`
- **WHEN** `uv run pytest apps/backend/tests/` (excluyendo los tests nuevos de B4.6)
- **THEN** todos los tests de B3 pasan (exit code 0, 0 fallos, 0 errores)
- _Verificación:_ **no es un pytest — es la suite completa.** `uv run pytest` desde `apps/backend`
  (en CI, los dos jobs de `.gitlab/ci/test.yml`: `-m "not memory"` y `-m memory`); el THEN es
  exactamente la condición de éxito de esos jobs. Antes citaba `test_b3_suite_passes_after_bge_token_counter_addition`, que nunca existió (auditoría de citas 2026-12-15).

#### Scenario: CharTokenCounter sigue funcionando con su comportamiento aproximado

- **GIVEN** `counter = CharTokenCounter(chars_per_token=4)`
- **WHEN** `counter.count("abcd")` (4 caracteres)
- **THEN** retorna `1` (4 chars // 4 = 1 token)
- _Verificación pytest:_ `test_char_token_counter_unchanged_behavior` (ya debe existir en B3; se verifica que no regresiona)

---

### Requirement: chunking-bge-tokenizer-loads-without-outbound-network

The BGE-m3 tokenizer used by `BgeTokenCounter` MUST be available to the worker at startup without requiring a runtime network request to any third-party host. Ingestion MUST NOT depend on reaching an external host to obtain the tokenizer at runtime.

#### Scenario: the worker starts and ingests with outbound network unavailable

- GIVEN the worker process starts with outbound network access to third-party hosts blocked
- WHEN a document is ingested through `ChunkingService` with `BgeTokenCounter`
- THEN the tokenizer loads successfully and ingestion completes without any outbound request to a third-party host

#### Scenario: no unauthenticated third-party request warning is emitted at startup

- GIVEN the worker starts in a production-equivalent image
- WHEN startup completes
- THEN no log line reports an unauthenticated or unexpected request to a third-party tokenizer host

---

## RESTAURADO AL ARCHIVAR

**Nada.** Los dos deltas de esta capability son puramente aditivos (`ADDED`); ningún requirement
fue sobrescrito ni condensado. El merge es la concatenación literal de los 6 requirements en orden
de cadena.

---

## Observaciones registradas al archivar

> **1. `chunking-bge-tokenizer-loads-without-outbound-network` cierra una dependencia que la base
> daba por disponible.**
>
> Los "Metadatos heredados de `bloque-4-embeddings`" (fila *Depende de*) asumían que *"el tokenizer
> de BGE-m3 se descarga en la imagen o via cache de HuggingFace Hub … pero las credenciales/red
> deben estar disponibles en CI"*
> (`openspec/changes/bloque-4-embeddings/specs/chunking-bge-tokenizer/spec.md:12`). El requirement
> aportado por `sources-debt-paydown` prohíbe explícitamente que la ingesta dependa de alcanzar un
> host externo **en runtime**. Los dos textos no se contradicen — la base admite la vía de imagen
> precargada y el nuevo requirement la vuelve obligatoria — pero el lector debe leer la fila
> *Depende de* de la base como referida a *build/CI*, no a runtime del worker.

> **2. Estilo de verificación de tests entre cadenas.**
>
> Los 5 requirements de `bloque-4-embeddings` mapean cada scenario a un test nombrado con líneas
> `_Verificación pytest:_` (regla `openspec/config.yaml:47`). El requirement de `sources-debt-paydown`
> usa Given/When/Then sin nombrar el test: el mapeo a caso de prueba queda al nivel del scenario. Se
> preserva tal como fue redactado — **no se inventan nombres de test al archivar**. Ninguna línea
> `_Verificación_` existente fue eliminada en el merge.
