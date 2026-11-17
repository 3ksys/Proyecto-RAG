# Delta for bedrock-embedding-adapter

Base: `openspec/specs/bedrock-embedding-adapter/spec.md`. Carril **Medio**. Fuente: brief resuelto,
punto 1 (`proposal.md` §Scope 1).

## MODIFIED Requirements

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

## ADDED Requirements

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
