# Spec: bedrock-embedding-adapter

> **Capability:** `bedrock-embedding-adapter`
> **Origen:** `openspec/changes/bloque-8-deploy-aws/specs/bedrock-embedding-adapter/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-8-deploy-aws`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `bedrock-embedding-adapter` |
| Change | `bloque-8-deploy-aws` (slice de embeddings por Bedrock) |
| Tarea roadmap | B8 — "Deploy AWS / prod" (slice de embeddings; el deploy de la app en sí —ECR/add-ons/secrets/Helm/DNS— está EN PROGRESO, fuera de este slice) |
| Trazabilidad proposal | §What Changes §1 "`BedrockEmbeddingAdapter` — segundo adaptador del `EmbeddingPort`"; §Riesgos R1 (boto3 síncrono bloquea el event loop), R2 (dimensión equivocada de Cohere), R4 (error botocore se filtra al dominio), R5 (`input_type` mal inferido), R6 (`batch_size` > 96) |
| Decisiones resueltas | D1 (SUPERSEDE a B4: swap-por-values → segundo adapter + switch en código; ver `design.md`); D2 (Cohere Embed Multilingual v3, 1024 dims = bge-m3, mismo índice `pgvector(1024)`); D3 (boto3 `invoke_model` crudo en `asyncio.to_thread`, NO `AsyncAnthropicBedrock`); D5 (`input_type` inferido del método: `embed`→`search_query`, `embed_batch`→`search_document`); D7 (auth por AWS credential chain, sin API key) |
| ADR relacionados | ADR B8-D1 (supersede del swap-por-values de B4 — `bloque-4-embeddings/proposal.md:81,111`); ADR B8-D2/D3 (Cohere v3 vía `invoke_model` en `to_thread`); reutiliza la jerarquía `EmbeddingAdapterError` de B4 (`infrastructure/adapters/embedding/exceptions.py`) sin recrearla; D6 (confinamiento de boto3) se especifica en la capability `embedding-provider-switch` |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/adapters/embedding/bedrock_embedding_adapter.py` (nuevo); `apps/backend/tests/unit/test_bedrock_embedding_adapter.py` (nuevo) |
| Depende de | **B4** (`EmbeddingPort` ABC con `embed`/`embed_batch` → `Embedding`; VO `Embedding` que NO fuerza dimensión —`domain/value_objects/embedding.py`—; jerarquía `EmbeddingAdapterError`/`EmbeddingTimeoutError`/`EmbeddingConnectionError`/`EmbeddingResponseError`/`EmbeddingDimensionError` en `infrastructure/adapters/embedding/exceptions.py`; índice `pgvector(1024)`); **D7** del proposal (IAM del backend con `bedrock:InvokeModel`; model access habilitado en `us-east-1`) |
| Habilita | El **switch `EMBEDDING_PROVIDER=bedrock`** (capability `embedding-provider-switch`): `get_embedding_adapter()` y `_worker_startup` inyectan este adaptador en query e ingesta sobre AWS, produciendo vectores 1024-dim para el mismo índice `pgvector(1024)` sin re-indexar |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_bedrock_embedding_adapter.py -v --tb=short` con el cliente `bedrock-runtime` **inyectado como mock** (`MagicMock` + `_FakeBody.read()`) — sin AWS real, sin red, sin credenciales |

---

## Nota de testing (Strict TDD)

Esta capability es un adaptador de infra AWS-native puro. Los tests DEBEN:
- **Inyectar el cliente `bedrock-runtime` como mock** (`MagicMock`) vía el parámetro `client=` del
  constructor — el `invoke_model` mockeado retorna `{"body": _FakeBody(payload)}`, donde
  `_FakeBody.read()` devuelve `json.dumps(payload).encode()` (mimetiza el `StreamingBody` de botocore).
- **NO tocar AWS, NO hacer red, NO requerir credenciales ni `bedrock:InvokeModel`.** Como el cliente
  se inyecta, `boto3.client(...)` **nunca** se invoca en los tests (el branch lazy `_get_client()`
  solo dispara `boto3.client` si `client is None`).
- Existir y fallar (RED) antes de que `BedrockEmbeddingAdapter` exista; la implementación los hace
  pasar (GREEN). Es el sibling AWS-native de `OllamaEmbeddingAdapter` — mismo contrato, misma
  jerarquía de excepciones, mismo guard de 1024 dims (D1 de B4) — solo cambia el transporte.
- NO importar `boto3`/`botocore` fuera de `infrastructure/adapters/embedding/` (frontera hexagonal,
  PRD §1.1) — verificado por el guardrail AST `test_boto_not_imported_outside_adapter`
  (`tests/unit/test_s3_adapter.py`), cuya verificación pertenece a la capability
  `embedding-provider-switch` (no se duplica acá).

Los errores botocore se simulan con `client.invoke_model.side_effect = botocore.exceptions.*`
(`ClientError`, `EndpointConnectionError`, etc.) — el adaptador los mapea a la jerarquía del dominio
y NUNCA los deja filtrarse crudos al caller.

Runner: `uv run pytest apps/backend/tests/unit/test_bedrock_embedding_adapter.py -v --tb=short`

---

## Requirements

### Requirement: bedrock-adapter-implementa-embedding-port

`BedrockEmbeddingAdapter` MUST implementar el ABC `EmbeddingPort` (métodos `embed` y
`embed_batch` → `Embedding`), como sibling AWS-native de `OllamaEmbeddingAdapter`. El adaptador
MUST vivir exclusivamente en `infrastructure/adapters/embedding/bedrock_embedding_adapter.py` y NO
MUST ser importado por ningún módulo de dominio, aplicación o puertos.

El constructor MUST aceptar `region: str` (keyword-only) y `model: str` (default
`"cohere.embed-multilingual-v3"`). El constructor MUST aceptar un cliente `bedrock-runtime`
**inyectable** (`client: Any | None`, default `None`) para tests, y MUST construir el cliente boto3
de forma **lazy** (`boto3.client("bedrock-runtime", ...)` recién en el primer `invoke_model`, NO en
`__init__`) — construir el adaptador MUST ser I/O-free y NO MUST tocar AWS (D3). El constructor
SHOULD aceptar `batch_size: int` y MUST clampearlo al máximo de Cohere (96 textos/request, R6).

#### Scenario: BedrockEmbeddingAdapter satisface el contrato del puerto (subclase)

- **GIVEN** la clase `BedrockEmbeddingAdapter` definida en `infrastructure/adapters/embedding/bedrock_embedding_adapter.py`
- **WHEN** se evalúa `issubclass(BedrockEmbeddingAdapter, EmbeddingPort)`
- **THEN** retorna `True` sin lanzar excepción
- _Verificacion pytest:_ `test_implements_embedding_port`

#### Scenario: una instancia del adaptador es instancia del puerto

- **GIVEN** `BedrockEmbeddingAdapter(region="us-east-1", model="cohere.embed-multilingual-v3", client=<mock>)`
- **WHEN** se evalúa `isinstance(adapter, EmbeddingPort)`
- **THEN** retorna `True`
- **AND** construir el adaptador NO disparó ninguna llamada a AWS (el cliente es el mock inyectado; `boto3.client` no se invocó)
- _Verificacion pytest:_ `test_instance_is_embedding_port`

---

### Requirement: embed-texto-unico-search-query-dim-1024

`embed(text: str, model: str | None = None) -> Embedding` MUST llamar a Bedrock `invoke_model` con
`modelId` igual al modelo efectivo y body Cohere `{"texts": [text], "input_type": "search_query",
"truncate": "END"}`. El `input_type` MUST ser `"search_query"` (la pregunta del usuario) — inferido
del método, NO recibido por parámetro (el `EmbeddingPort` no pasa `input_type`; D5). El adaptador
MUST construir un `Embedding` con `values=tuple(vector)` y `model=<modelo efectivo>`, donde el
vector es `response["embeddings"][0]`, y MUST validar que su dimensión sea 1024 (D2/R2).

#### Scenario: embed retorna Embedding con dimensión 1024 y model correcto

- **GIVEN** un cliente `bedrock-runtime` mockeado cuyo `invoke_model` responde `{"embeddings": [[...1024 floats...]]}`
- **AND** `BedrockEmbeddingAdapter(region="us-east-1", model="cohere.embed-multilingual-v3", client=<mock>)`
- **WHEN** `await adapter.embed("hola mundo")`
- **THEN** retorna un `Embedding` con `dimension == 1024` y `model == "cohere.embed-multilingual-v3"`
- _Verificacion pytest:_ `test_embed_returns_1024_dim`

#### Scenario: embed usa input_type search_query y manda los textos y modelId correctos

- **GIVEN** un cliente mockeado que captura el `body` y los kwargs de `invoke_model`
- **WHEN** `await adapter.embed("una pregunta")`
- **THEN** el body JSON enviado tiene `input_type == "search_query"` y `texts == ["una pregunta"]`
- **AND** `invoke_model` se llamó con `modelId == "cohere.embed-multilingual-v3"`
- _Verificacion pytest:_ `test_embed_uses_search_query_input_type`

---

### Requirement: embed-batch-search-document-orden-preservado

`embed_batch(texts: list[str], model: str | None = None) -> list[Embedding]` MUST retornar una
lista de `Embedding` del mismo largo que `texts`, en el MISMO orden (el embedding en posición `i`
corresponde a `texts[i]`). El `input_type` MUST ser `"search_document"` (chunks del corpus) —
inferido del método (D5). El adaptador MUST partir `texts` en sub-lotes de ≤96 (cap de Cohere, R6)
y MUST preservar el orden al concatenar los resultados de los sub-lotes. Si `texts` es lista vacía,
`embed_batch([])` MUST retornar `[]` SIN llamar a `invoke_model`.

#### Scenario: embed_batch preserva el orden y la dimensión de cada vector

- **GIVEN** un cliente mockeado que responde `{"embeddings": [[...v1...], [...v2...]]}` (cada vector 1024 floats con seeds distintos)
- **WHEN** `await adapter.embed_batch(["a", "b"])`
- **THEN** retorna lista de 2 `Embedding`, cada uno con `dimension == 1024`
- **AND** `result[0].values[0] ≈ 0.1` y `result[1].values[0] ≈ 0.2` (el orden se preserva 1:1)
- _Verificacion pytest:_ `test_embed_batch_order_and_dim`

#### Scenario: embed_batch usa input_type search_document

- **GIVEN** un cliente mockeado que captura el `body` de `invoke_model`
- **WHEN** `await adapter.embed_batch(["doc1", "doc2"])`
- **THEN** el body JSON enviado tiene `input_type == "search_document"`
- _Verificacion pytest:_ `test_embed_batch_uses_search_document_input_type`

#### Scenario: embed_batch con lista vacía retorna lista vacía sin llamar a Bedrock

- **GIVEN** `BedrockEmbeddingAdapter` con cliente mockeado
- **WHEN** `await adapter.embed_batch([])`
- **THEN** retorna `[]` sin lanzar excepción
- **AND** `invoke_model` NO se llamó (`assert_not_called`)
- _Verificacion pytest:_ `test_embed_batch_empty_makes_no_call`

---

### Requirement: validacion-defensiva-dimension-y-shape

El adaptador MUST validar defensivamente la respuesta de Bedrock antes de construir cualquier
`Embedding` (mirror del guard D1 de B4):
- Si la respuesta NO contiene la clave `embeddings` (o no es un dict), MUST lanzar
  `EmbeddingResponseError` — NEVER `KeyError` crudo.
- Si `len(embeddings) != len(texts)` (Bedrock devolvió otra cantidad de vectores que los pedidos),
  MUST lanzar `EmbeddingResponseError` — es una violación del contrato de respuesta.
- Si algún vector tiene dimensión distinta de 1024, MUST lanzar `EmbeddingDimensionError` —
  NEVER truncar ni silenciar (defiende el índice `pgvector(1024)`; R2).
- Si el body de la respuesta no es JSON válido, MUST lanzar `EmbeddingResponseError` — NEVER
  propagar `json.JSONDecodeError`/`KeyError`/`AttributeError` crudo al caller.

#### Scenario: vector con dimensión distinta de 1024 lanza EmbeddingDimensionError

- **GIVEN** un cliente mockeado que responde `{"embeddings": [[...768 floats...]]}` (768, no 1024)
- **WHEN** `await adapter.embed("x")`
- **THEN** lanza `EmbeddingDimensionError`
- **AND** el mensaje indica la dimensión recibida y la esperada (1024)
- _Verificacion pytest:_ `test_wrong_dimension_raises`

#### Scenario: respuesta sin la clave embeddings lanza EmbeddingResponseError

- **GIVEN** un cliente mockeado que responde `{"wrong_key": []}` (sin la clave `embeddings`)
- **WHEN** `await adapter.embed("x")`
- **THEN** lanza `EmbeddingResponseError`
- **AND** NO lanza `KeyError` crudo
- _Verificacion pytest:_ `test_missing_embeddings_key_raises`

#### Scenario: count mismatch (pedís 2, Bedrock devuelve 1) lanza EmbeddingResponseError

- **GIVEN** un cliente mockeado que responde `{"embeddings": [[...1024 floats...]]}` (1 vector) para un batch de 2 textos
- **WHEN** `await adapter.embed_batch(["a", "b"])`
- **THEN** lanza `EmbeddingResponseError` (violación del contrato `len(embeddings) == len(texts)`)
- _Verificacion pytest:_ `test_count_mismatch_raises`

---

### Requirement: errores-botocore-mapeados-a-jerarquia-del-dominio

Los errores de `botocore` que `invoke_model` pueda lanzar MUST mapearse a la jerarquía
`EmbeddingAdapterError` del dominio del adaptador (la misma de B4) y NEVER filtrarse crudos al
caller (frontera hexagonal; R4). El mapeo MUST ser:
- `botocore.exceptions.ClientError` con código de throttling (`ThrottlingException`,
  `TooManyRequestsException`) → se reintenta según
  `reintento-acotado-ante-throttling-con-politica-inyectada`; agotada la política →
  `EmbeddingThrottledError`, subclase de `EmbeddingAdapterError`.
- `botocore.exceptions.ClientError` con cualquier otro código (AccessDenied, ValidationException, …)
  → `EmbeddingAdapterError` (la base), sin reintento del adaptador.
- `botocore.exceptions.ConnectTimeoutError` / `ReadTimeoutError` → `EmbeddingTimeoutError`.
- `botocore.exceptions.EndpointConnectionError` → `EmbeddingConnectionError`.
- `botocore.exceptions.BotoCoreError` (cualquier otra falla de boto core: credenciales, config,
  transporte) → `EmbeddingConnectionError`.

Como `EmbeddingThrottledError` es subclase de la base, todo caller que hoy captura
`EmbeddingAdapterError` (el handler RFC 7807 → 503 de la API incluido) MUST seguir capturándolo sin
cambios.

El adaptador MUST envolver el `invoke_model` síncrono en `asyncio.to_thread` para que `boto3`
(síncrono) NO bloquee el event loop async del backend (D3; R1). La corutina NEVER MUST quedar
colgada propagando la excepción nativa de botocore.

(Previously: todo `ClientError`, throttling incluido, se mapeaba directo a la base
`EmbeddingAdapterError`, sin reintento del adaptador.)

#### Scenario: ClientError de botocore se mapea a EmbeddingAdapterError

- **GIVEN** un cliente mockeado cuyo `invoke_model` lanza `botocore.exceptions.ClientError` (`AccessDeniedException`)
- **WHEN** `await adapter.embed("x")`
- **THEN** lanza `EmbeddingAdapterError` (la base de la jerarquía)
- **AND** NO propaga `botocore.exceptions.ClientError` crudo al caller
- _Verificacion pytest:_ `test_client_error_maps_to_adapter_error`

#### Scenario: EndpointConnectionError de botocore se mapea a EmbeddingConnectionError

- **GIVEN** un cliente mockeado cuyo `invoke_model` lanza `botocore.exceptions.EndpointConnectionError`
- **WHEN** `await adapter.embed("x")`
- **THEN** lanza `EmbeddingConnectionError` (subclase de `EmbeddingAdapterError`)
- **AND** NO propaga la excepción nativa de botocore cruda
- _Verificacion pytest:_ `test_endpoint_connection_error_maps_to_connection_error`

#### Scenario: un throttling agotado se mapea a EmbeddingThrottledError, subclase de la base

- **GIVEN** un cliente cuyo `invoke_model` lanza siempre `ClientError` `ThrottlingException`, y una política de 2 reintentos con esperas nulas
- **WHEN** `await adapter.embed_batch(["a"])`
- **THEN** lanza `EmbeddingThrottledError`, `isinstance(exc, EmbeddingAdapterError)` es `True` y no hay `ClientError` crudo
- _Verificación pytest:_ `test_exhausted_throttling_raises_embedding_throttled_error` — a crear (`tests/unit/test_bedrock_embedding_adapter.py`, parametrizado sobre `ThrottlingException`/`TooManyRequestsException`)

#### Scenario: un ClientError que no es throttling no se reintenta

- **GIVEN** un cliente que lanza `ClientError` `ValidationException`
- **WHEN** `await adapter.embed_batch(["a"])`
- **THEN** `invoke_model` se llamó exactamente 1 vez y lanza `EmbeddingAdapterError` que NO es `EmbeddingThrottledError`
- _Verificación pytest:_ `test_non_throttling_client_error_is_not_retried` — a crear

---

### Requirement: reintento-acotado-ante-throttling-con-politica-inyectada

Ante un throttling, el adaptador MUST reintentar la misma invocación con espera exponencial con
jitter, según una **política de reintento recibida en el constructor** (cantidad de reintentos y
esperas). La espera MUST ser cancelable: cancelar la corutina durante una espera MUST propagar la
cancelación de inmediato. Cada reintento MUST emitir un log `WARNING` con el número de intento, la
espera y el modelo, y MUST NOT incluir los textos a vectorizar. Un éxito en un reintento MUST
devolver el mismo resultado (orden y dimensión) que un éxito al primer intento.

Los dos composition roots MUST inyectar políticas distintas:

| Sitio | Política | Cota |
|---|---|---|
| Worker (`worker_settings.py`) | paciente: 5 reintentos, esperas ~5, 10, 20, 40, 60 s | suma de esperas ≤ 150 s, muy por debajo de `job_timeout` |
| API (`api/dependencies`) | fail-fast: 2 reintentos, esperas sub-segundo a ~1 s | suma de esperas ≤ 2 s: una consulta nunca espera minutos |

#### Scenario: un throttling transitorio se recupera dentro de la política

- **GIVEN** un cliente que lanza `ThrottlingException` dos veces y luego responde bien, con esperas parcheadas a cero
- **WHEN** `await adapter.embed_batch(["a", "b"])`
- **THEN** devuelve 2 `Embedding` en orden y `invoke_model` se llamó 3 veces
- _Verificación pytest:_ `test_transient_throttling_recovers_within_policy` — a crear

#### Scenario: cada reintento deja un WARNING sin el contenido

- **GIVEN** el mismo cliente, y el logger raíz real (no `caplog`)
- **WHEN** el adaptador reintenta
- **THEN** hay un registro `WARNING` por reintento con intento, espera y modelo, y ninguno contiene los textos
- _Verificación pytest:_ `test_each_throttling_retry_logs_a_warning_without_texts` — a crear

#### Scenario: la espera es cancelable

- **GIVEN** una política con espera de 60 s y un cliente que siempre hace throttling
- **WHEN** se cancela la tarea durante la primera espera
- **THEN** `CancelledError` se propaga en menos de 1 s
- _Verificación pytest:_ `test_throttling_backoff_wait_is_cancellable` — a crear

#### Scenario: los dos sitios reciben políticas distintas y acotadas

- **GIVEN** los composition roots del worker y de la API
- **WHEN** se construye el adaptador Bedrock en cada uno
- **THEN** la política del worker tiene 5 reintentos con suma ≤ 150 s y la de la API 2 reintentos con suma ≤ 2 s
- _Verificación pytest:_ `test_worker_and_api_inject_distinct_bounded_retry_policies` — a crear (`tests/unit/test_embedding_retry_policy_wiring.py`)

---

### Requirement: reintentos-de-botocore-acotados-para-no-multiplicar

El cliente `bedrock-runtime` que el adaptador construye (lazy) MUST configurarse con reintentos
`standard` y `max_attempts = 2`, para que los reintentos de botocore y los del adaptador no se
multipliquen. MUST NOT usarse el modo `adaptive` (ver alternativa descartada en `proposal.md`).
Construir el adaptador MUST seguir siendo I/O-free.

#### Scenario: el cliente lazy lleva la configuración de reintentos

- **GIVEN** `boto3.client` parcheado para capturar kwargs, y un adaptador sin cliente inyectado
- **WHEN** ocurre la primera invocación
- **THEN** `config.retries` es `{"mode": "standard", "max_attempts": 2}`
- _Verificación pytest:_ `test_lazy_client_uses_standard_retries_with_two_attempts` — a crear

---

> **Nota de reconciliación design-vs-proposal:** esta spec mapea cada Scenario a un test REAL de
> `apps/backend/tests/unit/test_bedrock_embedding_adapter.py` (clases `TestContract`, `TestEmbed`,
> `TestEmbedBatch`, `TestValidation`, `TestErrorMapping`) — es documentación RETROACTIVA de código
> ya implementado, commiteado y verificado (615 unit tests verdes; commits `159fc8b`, `552505b`).
> El `proposal.md` de B8 es la fuente autoritativa para las decisiones (D1–D8); el `design.md`
> registra el **supersede a B4** (ADR central, `bloque-4-embeddings/proposal.md:81,111`). Esta
> capability cubre SOLO el `BedrockEmbeddingAdapter`; el **switch `EMBEDDING_PROVIDER`** (los dos
> composition roots, settings nuevas, guardrail AST de boto3) y la **eliminación del node group
> Ollama** viven en sus propias capabilities (`embedding-provider-switch`,
> `ollama-node-group-removed`). El mapeo botocore→`EmbeddingTimeoutError` y →`EmbeddingConnectionError`
> (vía `BotoCoreError`) está implementado y especificado, pero NO tiene un test pytest dedicado en el
> archivo (solo `ClientError` y `EndpointConnectionError` están cubiertos por test) — los demás ramos
> del mapeo se verifican por inspección del código (`_invoke`, líneas 113–127).
