# Spec: embedding-provider-switch

> **Capability:** `embedding-provider-switch`
> **Origen:** `openspec/changes/bloque-8-deploy-aws/specs/embedding-provider-switch/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-8-deploy-aws`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `embedding-provider-switch` |
| Change | `bloque-8-deploy-aws` (slice de embeddings de B8) |
| Tarea roadmap | B8 — "Deploy AWS / prod" (slice de embeddings) |
| Trazabilidad proposal | §What Changes §2 "Switch `EMBEDDING_PROVIDER` en los DOS composition roots"; §What Changes §1 (`BedrockEmbeddingAdapter` que el switch cablea); §Riesgos R3 (boto3 se filtra fuera del adaptador / import lazy), R8 (regresión en local/dev); §Decisiones D4 (default `ollama`), D6 (confinamiento boto3 + import lazy en el worker) |
| Decisiones resueltas | D4 (`embedding_provider = "ollama"` default → 100% backward-compatible); D2 (modelo Bedrock = `cohere.embed-multilingual-v3`); D6 (boto3 confinado al adaptador + import LAZY en `_worker_startup` para que el path Ollama nunca cargue boto3); D7 (`bedrock_region` compartida con el adaptador LLM Bedrock) |
| ADR relacionados | **ADR D1 (supersede a B4)** — el swap local↔AWS NO es "por values" sino un SEGUNDO adaptador del `EmbeddingPort` + switch por provider EN CÓDIGO en los dos composition roots (`bloque-4-embeddings/proposal.md:81,111`); D6 (import lazy de boto3 en el worker, guardrail AST extendido) |
| Archivos afectados | `apps/backend/src/mobeats_kb/api/settings.py` (keys `embedding_provider`, `bedrock_embedding_model`); `apps/backend/src/mobeats_kb/api/dependencies/__init__.py` (`get_embedding_adapter()` ramifica por provider — query path); `apps/backend/src/mobeats_kb/infrastructure/adapters/queue/worker_settings.py` (`_worker_startup` ramifica por provider con import lazy del adaptador Bedrock — ingesta); `apps/backend/tests/unit/test_embedding_provider_switch.py` (nuevo); `apps/backend/tests/unit/observability/test_bootstrap_invocation.py` (+ test del worker) |
| Depende de | **B4** (`EmbeddingPort` ABC, VO `Embedding`, `OllamaEmbeddingAdapter`, `get_embedding_adapter()`/`_worker_startup` como composition roots, índice `pgvector(1024)`); el `BedrockEmbeddingAdapter` (capability `bedrock-embedding-adapter` de este mismo change) que la rama `bedrock` instancia; `bedrock_region` ya existente en `settings.py` (compartida con el LLM Bedrock) |
| Habilita | El **flujo RAG en AWS** sin Ollama self-hosted: con `EMBEDDING_PROVIDER=bedrock`, tanto el query path como la ingesta embeben por Cohere en Bedrock a demanda; con el default `ollama`, local/dev sigue idéntico a B4 |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_embedding_provider_switch.py apps/backend/tests/unit/observability/test_bootstrap_invocation.py -v --tb=short`. NO toca AWS: el `BedrockEmbeddingAdapter` crea su cliente boto3 de forma **lazy** (en el primer invoke), así que construirlo en el factory/worker NO resuelve credenciales ni hace red. |

---

## Nota de testing (Strict TDD)

Esta capability es el **wiring** (settings + dos composition roots), no un adaptador de I/O.
Los tests DEBEN:

- Ejercitar el switch SIN tocar AWS. El `BedrockEmbeddingAdapter` es **lazy**: no construye el
  cliente boto3 hasta el primer `invoke_model`, así que instanciarlo en el factory
  (`get_embedding_adapter()`) o en el worker (`_worker_startup`) NO resuelve la AWS credential
  chain ni hace red — por eso los tests NO necesitan parchear boto3 ni el SDK para la rama
  `bedrock` (solo aseveran el TIPO del adaptador devuelto).
- Verificar el default backward-compatible (`embedding_provider == "ollama"`) → `OllamaEmbeddingAdapter`
  (comportamiento B4 idéntico en local), y el override por env (`EMBEDDING_PROVIDER=bedrock`,
  `BEDROCK_EMBEDDING_MODEL=...`).
- Limpiar los cachés memoizados (`get_settings.cache_clear()`, `get_embedding_adapter.cache_clear()`)
  antes y después, porque ambos son `@lru_cache(maxsize=1)` — sin el clear, el provider de un test
  se filtra al siguiente.
- NO importar `boto3`/`botocore` fuera de `infrastructure/adapters/{storage,search,embedding}/`
  — el guardrail AST `test_boto_not_imported_outside_adapter` (`tests/unit/test_s3_adapter.py`)
  lo verifica (ese guardrail pertenece a la capability `bedrock-embedding-adapter`, no a esta).

El test de cobertura del wiring es `TestGetEmbeddingAdapterSwitch::test_bedrock_when_provider_bedrock`:
falla (RED) si la rama `bedrock` no existe en `get_embedding_adapter()`; la implementación del switch
lo hace pasar (GREEN). El gap que esta capability cierra fue detectado por el audit pre-push (el
adapter tenía sus 12 tests, pero el WIRING no estaba ejercitado).

Runner: `uv run pytest apps/backend/tests/unit/test_embedding_provider_switch.py apps/backend/tests/unit/observability/test_bootstrap_invocation.py -v --tb=short`

---

## Requirements

### Requirement: settings-embedding-provider-y-bedrock-model

`Settings` (`api/settings.py`) MUST exponer dos keys nuevas que gobiernan el switch:

- `embedding_provider: str` con default **`"ollama"`** — selecciona qué adaptador del
  `EmbeddingPort` se cablea en los composition roots. El valor `"bedrock"` activa el path AWS;
  cualquier otro valor (incluido el default y la ausencia de env var) MUST resolver a Ollama
  (rama `else`). El default `"ollama"` defiende la backward-compatibility de B4 (D4, R8).
- `bedrock_embedding_model: str` con default **`"cohere.embed-multilingual-v3"`** — el model id
  de Cohere en Bedrock que la rama `bedrock` pasa al `BedrockEmbeddingAdapter`. El default MUST
  ser no vacío (D2). `bedrock_region` NO se agrega acá: **ya existía** (compartida con el adaptador
  LLM Bedrock, D7).

Ambas keys MUST ser overridables por variable de entorno (`EMBEDDING_PROVIDER`,
`BEDROCK_EMBEDDING_MODEL`) — `Settings` lee el env case-insensitive por field name (mismo patrón
que el resto de las settings). El override NO MUST requerir cambios de código.

#### Scenario: settings de embedding tienen defaults backward-compatible

- **GIVEN** un proceso sin `EMBEDDING_PROVIDER` ni `BEDROCK_EMBEDDING_MODEL` en el entorno
- **WHEN** se instancia `Settings()`
- **THEN** `settings.embedding_provider == "ollama"` (default B4, sin cambiar el comportamiento previo)
- **AND** `settings.bedrock_embedding_model` es un string no vacío (el model id de Cohere para `EMBEDDING_PROVIDER=bedrock`)
- _Verificación pytest:_ `TestEmbeddingSettings::test_embedding_defaults`

#### Scenario: settings de embedding se overridean por variable de entorno

- **GIVEN** el entorno con `EMBEDDING_PROVIDER=bedrock` y `BEDROCK_EMBEDDING_MODEL=cohere.embed-english-v3`
- **WHEN** se instancia `Settings()`
- **THEN** `settings.embedding_provider == "bedrock"`
- **AND** `settings.bedrock_embedding_model == "cohere.embed-english-v3"`
- _Verificación pytest:_ `TestEmbeddingSettings::test_embedding_provider_override_by_env`

---

### Requirement: get-embedding-adapter-ramifica-por-provider-query-path

`get_embedding_adapter()` (`api/dependencies/__init__.py`, **query path**) MUST ramificar por
`settings.embedding_provider` para elegir qué implementación del `EmbeddingPort` retorna:

- `embedding_provider == "bedrock"` → MUST retornar un `BedrockEmbeddingAdapter` construido con
  `region=settings.bedrock_region` y `model=settings.bedrock_embedding_model`.
- cualquier otro valor (default `"ollama"`) → MUST retornar un `OllamaEmbeddingAdapter`
  (rama `else`), construido con `base_url`/`model`/`timeout_s` de las settings de Ollama —
  comportamiento **idéntico a B4** (D4, R8).

El factory MUST seguir devolviendo una instancia que satisface el ABC `EmbeddingPort` en ambas
ramas (el core no se entera de qué provider es). Construir el `BedrockEmbeddingAdapter` en este
factory MUST NOT tocar AWS: el cliente boto3 es **lazy** (no resuelve la AWS credential chain ni
hace red hasta el primer `invoke_model`), por eso el switch a `bedrock` NO requiere credenciales
para devolver el adaptador. El factory es `@lru_cache(maxsize=1)` (singleton por proceso); los
tests MUST limpiar `get_settings.cache_clear()` + `get_embedding_adapter.cache_clear()` para que
el provider de un test no se filtre al siguiente.

#### Scenario: sin EMBEDDING_PROVIDER (default) retorna OllamaEmbeddingAdapter

- **GIVEN** el entorno SIN `EMBEDDING_PROVIDER` (default `ollama`)
- **AND** los cachés `get_settings` y `get_embedding_adapter` limpiados
- **WHEN** se invoca `get_embedding_adapter()`
- **THEN** retorna una instancia de `OllamaEmbeddingAdapter` (pipeline B4 idéntico en local)
- _Verificación pytest:_ `TestGetEmbeddingAdapterSwitch::test_ollama_by_default`

#### Scenario: EMBEDDING_PROVIDER=bedrock retorna BedrockEmbeddingAdapter sin tocar AWS

- **GIVEN** el entorno con `EMBEDDING_PROVIDER=bedrock` y `BEDROCK_REGION=us-east-1`
- **AND** los cachés `get_settings` y `get_embedding_adapter` limpiados
- **AND** NINGÚN mock del SDK boto3 ni de la AWS credential chain
- **WHEN** se invoca `get_embedding_adapter()`
- **THEN** retorna una instancia de `BedrockEmbeddingAdapter`
- **AND** no se resolvieron credenciales AWS ni se hizo ninguna llamada de red (cliente boto3 lazy)
- _Verificación pytest:_ `TestGetEmbeddingAdapterSwitch::test_bedrock_when_provider_bedrock`

---

### Requirement: worker-startup-ramifica-por-provider-con-import-lazy

`_worker_startup` (`infrastructure/adapters/queue/worker_settings.py`, **ingesta**) MUST ramificar
por `settings.embedding_provider` de la MISMA forma que el query path, y dejar el adaptador
elegido en `ctx["embedding_port"]`:

- `embedding_provider == "bedrock"` → MUST importar el `BedrockEmbeddingAdapter` con un import
  **LAZY** (dentro de la rama, NO a nivel de módulo) y construirlo con `region=settings.bedrock_region`
  y `model=settings.bedrock_embedding_model`. El import lazy es OBLIGATORIO: garantiza que el
  path local/Ollama (la rama `else`) **NUNCA cargue boto3** (D6, R3) — el módulo del worker no
  importa el adaptador Bedrock a nivel superior.
- cualquier otro valor (default `"ollama"`) → MUST construir un `OllamaEmbeddingAdapter` con el
  timeout/batch de ingesta (comportamiento B4 idéntico — la ingesta CPU-bound conserva su
  configuración previa).

Construir el `BedrockEmbeddingAdapter` en el worker MUST NOT tocar AWS (cliente boto3 lazy), igual
que en el query path. El branch del worker MUST ser consistente con `get_embedding_adapter()`: el
mismo `EMBEDDING_PROVIDER` produce el mismo tipo de adaptador en query e ingesta.

#### Scenario: _worker_startup con EMBEDDING_PROVIDER=bedrock cablea un BedrockEmbeddingAdapter

- **GIVEN** el entorno con `EMBEDDING_PROVIDER=bedrock` y `BEDROCK_REGION=us-east-1`
- **AND** `_worker_startup` con sus dependencias parcheadas (arq pool, S3, sessionmaker, token counter, OpenSearch) pero **SIN** parchear `BedrockEmbeddingAdapter`
- **WHEN** se ejecuta `await _worker_startup(ctx)`
- **THEN** `ctx["embedding_port"]` es una instancia de `BedrockEmbeddingAdapter`
- **AND** no se tocó AWS (cliente boto3 lazy — construir el adaptador no resuelve credenciales)
- _Verificación pytest:_ `test_worker_startup_uses_bedrock_embedding_when_provider_bedrock` (`tests/unit/observability/test_bootstrap_invocation.py`)

#### Scenario: _worker_startup sin EMBEDDING_PROVIDER usa la rama Ollama (default B4)

- **GIVEN** el entorno SIN `EMBEDDING_PROVIDER` (default `ollama`)
- **AND** `_worker_startup` con `OllamaEmbeddingAdapter` parcheado (rama `else`) y el resto de dependencias parcheadas
- **WHEN** se ejecuta `await _worker_startup(ctx)`
- **THEN** la rama `else` se ejecuta y `ctx["embedding_port"]` es el `OllamaEmbeddingAdapter` (ingesta B4 idéntica)
- **AND** boto3 NUNCA se cargó (la rama `bedrock`, con el import lazy, no se ejecutó)
- _Verificación pytest:_ cubierto por los tests existentes de `_worker_startup` (`test_worker_startup_calls_configure_otel_first`, `test_worker_startup_passes_worker_service_name_to_configure_otel`) que parchean `OllamaEmbeddingAdapter` y por lo tanto solo ejercitan la rama `else`

---

### Requirement: default-ollama-backward-compatible-cero-cambios-en-local

El switch MUST ser **aditivo y backward-compatible**: con el default `embedding_provider == "ollama"`
(sin setear `EMBEDDING_PROVIDER`), el comportamiento de B4 MUST ser IDÉNTICO en ambos composition
roots — `get_embedding_adapter()` retorna `OllamaEmbeddingAdapter` y `_worker_startup` cablea
`OllamaEmbeddingAdapter`. Local/dev NUNCA dejó de ser `ollama`, así que el cambio NO MUST tocar el
path local. Volver a B4 en cualquier entorno MUST ser tan simple como `EMBEDDING_PROVIDER=ollama`
(el default), **sin tocar código** (plan de rollback del proposal, D4, R8).

Esta capability SHOULD NOT cambiar la firma del `EmbeddingPort` ni el VO `Embedding`: el switch
elige entre dos implementaciones del MISMO puerto; el core no se acopla a ningún provider.

#### Scenario: el default ollama deja el pipeline de query idéntico a B4

- **GIVEN** un entorno sin `EMBEDDING_PROVIDER` (default `ollama`)
- **WHEN** se resuelve el `EmbeddingPort` por el query path (`get_embedding_adapter()`)
- **THEN** se obtiene un `OllamaEmbeddingAdapter` — el mismo adaptador, con la misma config, que en B4
- **AND** ninguna dependencia AWS (boto3) se cargó
- _Verificación pytest:_ `TestGetEmbeddingAdapterSwitch::test_ollama_by_default`

#### Scenario: el default ollama deja el pipeline de ingesta idéntico a B4

- **GIVEN** un entorno sin `EMBEDDING_PROVIDER` (default `ollama`)
- **WHEN** corre `_worker_startup` (ingesta)
- **THEN** `ctx["embedding_port"]` es un `OllamaEmbeddingAdapter` (ingesta B4 idéntica)
- **AND** la rama `bedrock` (con el import lazy de boto3) NO se ejecuta
- _Verificación pytest:_ cubierto por los tests existentes de `_worker_startup` que parchean `OllamaEmbeddingAdapter` (rama `else`)

---

> **Nota de fidelidad al código (query path vs worker — import de boto3):**
> el `proposal.md` (§What Changes §2) describe el import del `BedrockEmbeddingAdapter` como "LAZY"
> en el worker (`_worker_startup`) — **esto es correcto y verificado en el código**. En el query
> path (`get_embedding_adapter()`), en cambio, el `BedrockEmbeddingAdapter` se **importa a nivel de
> módulo** (`dependencies/__init__.py` ya importa muchos adaptadores arriba), NO lazy. Esta spec
> refleja el CÓDIGO REAL: el import lazy de boto3 es un requisito SOLO del worker (donde el módulo
> del worker no debe arrastrar boto3 en el path Ollama). El query path tolera el import eager porque
> `dependencies/__init__.py` es el composition root de la API y ya carga el grafo de adaptadores;
> el confinamiento hexagonal de boto3 lo garantiza igual el guardrail AST (que permite
> `infrastructure/adapters/embedding/`), no la laziness del import en el factory de query.
