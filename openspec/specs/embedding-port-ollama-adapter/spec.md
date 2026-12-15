# Spec: embedding-port-ollama-adapter

> **Capability:** `embedding-port-ollama-adapter`
> **Origen:** `openspec/changes/bloque-4-embeddings/specs/embedding-port-ollama-adapter/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-4-embeddings`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `embedding-port-ollama-adapter` |
| Change | `bloque-4-embeddings` |
| Tarea roadmap | B4.2 |
| Trazabilidad proposal | §What Changes §2 "EmbeddingPort → OllamaEmbeddingAdapter"; §Riesgos R1 (dimensión equivocada), R4 (endpoint Ollama equivocado), R5 (latencia dentro de txn), R10 (vendor SDK fuera del adaptador) |
| Decisiones resueltas | D1 (`vector(1024)` — BGE-m3 real; corrige roadmap que dice 768); D3 (endpoint `POST /api/embed`, response key `embeddings` plural array-de-arrays; `/api/embeddings` legacy NO usar); D7 (embed corre dentro de la txn del worker con timeout agresivo) |
| ADR relacionados | ADR B4 (Ollama HTTP adapter — dimensión 1024, endpoint `/api/embed`, timeout agresivo, confinamiento a infra); R10 mitigado por `forbidden_modules` en `import-linter` |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/adapters/embedding/ollama_adapter.py` (nuevo); `apps/backend/src/mobeats_kb/infrastructure/adapters/embedding/__init__.py` (nuevo); `apps/backend/tests/unit/adapters/test_ollama_embedding_adapter.py` (nuevo) |
| Depende de | B4.1 (settings `ollama_base_url`/`embedding_model` en `api/settings.py`; Helm Ollama desplegado); `EmbeddingPort` ABC existente (`ports/embedding_port.py`, stubs `embed`/`embed_batch`); `Embedding` VO existente (`domain/value_objects/embedding.py`) |
| Habilita | B4.7 (`IngestDocumentUseCase` usa `OllamaEmbeddingAdapter` para generar vectores pre-`persist_chunks`) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/adapters/test_ollama_embedding_adapter.py -v --tb=short` con servidor HTTP fake (pytest-httpx o httpx MockTransport) — sin Ollama real ni testcontainers |

---

## Nota de testing (Strict TDD)

Esta capability es un adaptador de infra puro. Los tests DEBEN:
- Usar un servidor HTTP fake/mock que simule el contrato de Ollama `POST /api/embed`
  (pytest-httpx o httpx `MockTransport` — `aiohttp` usa `aioresponses`; elegir la lib
  del adaptador y mockear la misma).
- Existir y fallar (RED) antes de que `OllamaEmbeddingAdapter` exista; la implementacion
  los hace pasar (GREEN).
- NO depender de Ollama real, de la red ni de modelos descargados.
- NO importar `aiohttp`/`httpx` ni ningun cliente HTTP fuera de
  `infrastructure/adapters/embedding/` — `import-linter` (`forbidden_modules`) lo verifica.

El test de RED canónico es `test_embed_returns_embedding_with_correct_dimension`: falla
porque el archivo del adaptador no existe todavia.

Runner: `uv run pytest apps/backend/tests/unit/adapters/test_ollama_embedding_adapter.py -v --tb=short`

---

## Requirements

### Requirement: ollama-adapter-implementa-embedding-port

`OllamaEmbeddingAdapter` MUST implementar el ABC `EmbeddingPort` (metodos `embed` y
`embed_batch`). El adaptador MUST vivir exclusivamente en
`infrastructure/adapters/embedding/` y NO MUST ser importado por ningun modulo fuera de
esa capa (dominio, aplicacion, puertos). El cliente HTTP async (`aiohttp` o `httpx` async)
MUST importarse solo dentro de ese package; su ausencia en domain/application/ports MUST
ser verificable por `uv run lint-imports`.

El constructor MUST aceptar `base_url: str` y `model: str` como parametros (tomados de
`settings.ollama_base_url` y `settings.embedding_model` en el punto de composicion del
worker). El adaptador SHOULD aceptar un `timeout: float` con valor por defecto agresivo
(MAY ser 10 segundos) para cumplir D7.

#### Scenario: OllamaEmbeddingAdapter satisface el contrato del puerto

- **GIVEN** una clase `OllamaEmbeddingAdapter` definida en `infrastructure/adapters/embedding/ollama_adapter.py`
- **WHEN** se inspecciona con `issubclass(OllamaEmbeddingAdapter, EmbeddingPort)`
- **THEN** retorna `True` sin lanzar excepcion
- _Verificacion pytest:_ `TestAdapterContract::test_adapter_is_subclass_of_embedding_port` (`test_ollama_embedding_adapter.py:76`) — reapuntado desde test_ollama_adapter_is_subclass_of_embedding_port, nombre retirado

#### Scenario: el cliente HTTP no se importa fuera del package de infra

- **GIVEN** el codebase con `import-linter` configurado y `forbidden_modules` listando `httpx`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 (ningun modulo de dominio/aplicacion/puertos importa el cliente HTTP)
- _Verificacion:_ **no es un pytest — lo verifica el gate de CI.** `uv run lint-imports` (job de `.gitlab/ci/lint.yml` y `task backend:lint`), contrato
  *Domain/application/ports/rag are pure (no external SDKs)* (`apps/backend/pyproject.toml`, `[tool.importlinter]`), que lista `httpx` en `forbidden_modules`. `aiohttp`
  no figura: ningún módulo del backend lo importa (solo lo usa `opensearch-py` por dentro). Antes citaba `test_lint_imports_forbids_http_client_outside_adapter`, que nunca existió (auditoría de citas 2026-12-15).

---

### Requirement: embed-texto-unico-retorna-embedding-1024

`embed(text: str, model: str = "bge-m3") -> Embedding` MUST llamar `POST /api/embed`
con body `{"model": model, "input": text}` (NO `/api/embeddings`, NO clave `prompt`).
La respuesta MUST parsearse leyendo la clave `embeddings` (plural) que es un array de
arrays; el adaptador MUST tomar `response["embeddings"][0]` como el vector del texto.
El VO `Embedding` MUST construirse con `values=tuple(vector)` y `model=model`.

El adaptador MUST validar defensivamente que `len(embedding.values) == 1024` despues de
construir el VO; si la dimension difiere, MUST lanzar una excepcion tipada
(`EmbeddingDimensionError` u otra clase especifica del dominio de errores del adaptador)
— NEVER silenciar ni truncar. Esta validacion defiende contra D1 (R1).

#### Scenario: embed retorna Embedding con dimension 1024 y model correcto

- **GIVEN** un servidor HTTP fake que responde a `POST /api/embed` con
  `{"embeddings": [[0.1, 0.2, ..., 0.n]]}` (lista con 1024 floats)
- **AND** `OllamaEmbeddingAdapter(base_url="http://fake", model="bge-m3")`
- **WHEN** `await adapter.embed("texto de prueba")`
- **THEN** retorna un `Embedding` con `dimension == 1024` y `model == "bge-m3"`
- **AND** el request enviado al fake server tiene `body["model"] == "bge-m3"` y `body["input"] == "texto de prueba"`
- _Verificacion pytest:_ `test_embed_returns_embedding_with_correct_dimension`

#### Scenario: embed construye el request con la clave input (no prompt)

- **GIVEN** un fake server que inspecciona el body recibido
- **WHEN** `await adapter.embed("hola mundo")`
- **THEN** el body JSON contiene la clave `"input"` con valor `"hola mundo"` y NO contiene la clave `"prompt"`
- **AND** la URL llamada termina en `/api/embed` (NO `/api/embeddings`)
- _Verificacion pytest:_ `test_embed_uses_input_key_and_correct_endpoint`

#### Scenario: response con dimension distinta de 1024 lanza error defensivo

- **GIVEN** un fake server que retorna `{"embeddings": [[0.1, 0.2, 0.3]]}` (solo 3 floats)
- **WHEN** `await adapter.embed("texto")`
- **THEN** lanza `EmbeddingDimensionError` (o subclase de `Exception` especifica del adaptador)
- **AND** el mensaje de la excepcion indica la dimension recibida y la esperada (1024)
- _Verificacion pytest:_ `test_embed_raises_on_wrong_dimension`

---

### Requirement: embed-parsea-clave-embeddings-plural

El adaptador MUST leer la clave `embeddings` (plural) de la respuesta JSON de Ollama.
MUST NOT intentar leer `embedding` (singular) ni ninguna otra clave. Si la respuesta
no contiene la clave `embeddings`, o si su valor no es un array de arrays, el adaptador
MUST lanzar una excepcion tipada (`EmbeddingResponseError` u otra clase especifica)
— NEVER lanzar `KeyError` crudo ni `IndexError` crudo al caller.

#### Scenario: response con clave embeddings plural se parsea correctamente

- **GIVEN** un fake server que retorna `{"model": "bge-m3", "embeddings": [[...1024 floats...]]}`
- **WHEN** `await adapter.embed("texto")`
- **THEN** retorna el `Embedding` sin error; `embedding.dimension == 1024`
- _Verificacion pytest:_ `test_embed_parses_embeddings_plural_key`

#### Scenario: response sin clave embeddings lanza error tipado

- **GIVEN** un fake server que retorna `{"embedding": [[...1024 floats...]]}` (singular — formato legacy)
- **WHEN** `await adapter.embed("texto")`
- **THEN** lanza `EmbeddingResponseError` (o excepcion tipada del adaptador)
- **AND** NO lanza `KeyError` ni `IndexError` crudo
- _Verificacion pytest:_ `test_embed_raises_on_missing_embeddings_key`

#### Scenario: response con embeddings como lista vacia lanza error tipado

- **GIVEN** un fake server que retorna `{"embeddings": []}` (lista vacia, sin ningun vector)
- **WHEN** `await adapter.embed("texto")`
- **THEN** lanza `EmbeddingResponseError`
- _Verificacion pytest:_ `test_embed_raises_on_empty_embeddings_list`

#### Scenario: response con body malformado lanza error tipado

- **GIVEN** un fake server que retorna `"texto plano no es JSON"` con `Content-Type: text/plain`
- **WHEN** `await adapter.embed("texto")`
- **THEN** lanza `EmbeddingResponseError` o `EmbeddingAdapterError` (excepcion tipada)
- **AND** NO lanza ni propaga `json.JSONDecodeError` crudo al caller
- _Verificacion pytest:_ `test_embed_raises_on_malformed_response_body`

---

### Requirement: embed-batch-retorna-lista-en-orden

`embed_batch(texts: list[str], model: str = "bge-m3") -> list[Embedding]` MUST retornar
una lista de `Embedding` del mismo largo que `texts`, en el MISMO orden (el embedding en
posicion `i` corresponde a `texts[i]`). El adaptador MAY implementarlo como una unica
llamada HTTP con `input` como lista de strings (Ollama acepta `input` como string o lista),
o como multiples llamadas seriales/paralelas. Cualquiera sea la estrategia, el orden
de la salida MUST preservarse.

Si `texts` es lista vacia, `embed_batch([])` MUST retornar `[]` sin llamar a Ollama.

#### Scenario: embed_batch retorna embeddings en el mismo orden que los textos

- **GIVEN** un fake server que responde con `{"embeddings": [[...v1...], [...v2...], [...v3...]]}` para un `input` de 3 textos
- **AND** cada vector tiene 1024 floats con valores distintos para distinguirlos
- **WHEN** `await adapter.embed_batch(["texto-A", "texto-B", "texto-C"])`
- **THEN** retorna lista de 3 `Embedding`
- **AND** `result[0].values[0] == vector_de_texto_A[0]` (el orden se preserva)
- **AND** cada `Embedding` tiene `dimension == 1024`
- _Verificacion pytest:_ `test_embed_batch_preserves_order`

#### Scenario: embed_batch con lista vacia retorna lista vacia sin llamar a Ollama

- **GIVEN** `OllamaEmbeddingAdapter` configurado
- **AND** ningun fake server configurado (si se llama al HTTP debe fallar el test)
- **WHEN** `await adapter.embed_batch([])`
- **THEN** retorna `[]` sin lanzar excepcion y sin realizar ninguna llamada HTTP
- _Verificacion pytest:_ `test_embed_batch_empty_list_returns_empty_without_http_call`

#### Scenario: embed_batch con respuesta de dimension incorrecta lanza error defensivo

- **GIVEN** un fake server que retorna `{"embeddings": [[0.1, 0.2]]}` (2 floats, no 1024) para un batch de 1 texto
- **WHEN** `await adapter.embed_batch(["texto"])`
- **THEN** lanza `EmbeddingDimensionError`
- _Verificacion pytest:_ `test_embed_batch_raises_on_wrong_dimension`

---

### Requirement: timeout-y-errores-de-red-tipados

Cuando Ollama no responde dentro del timeout configurado, o cuando la conexion falla
(Ollama caido, ECONNREFUSED), el adaptador MUST lanzar una excepcion tipada
(`EmbeddingTimeoutError` o `EmbeddingConnectionError`, ambas subclase de una jerarquia
base `EmbeddingAdapterError`). MUST NOT dejar la corrutina colgada indefinidamente ni
propagar la excepcion nativa del cliente HTTP cruda al caller (p.ej. `aiohttp.ClientError`,
`httpx.TimeoutException` o similares no deben escapar del adaptador).

D7: el timeout MUST ser configurable en el constructor (parametro `timeout: float`).
El valor por defecto SHOULD ser agresivo (MAY ser 10 segundos) para no bloquear la
transaccion Postgres del worker (R5).

#### Scenario: Ollama no responde dentro del timeout lanza EmbeddingTimeoutError

- **GIVEN** un fake server configurado para no responder (timeout simulado)
- **AND** `OllamaEmbeddingAdapter(base_url="http://fake", model="bge-m3", timeout=0.01)`
- **WHEN** `await adapter.embed("texto")`
- **THEN** lanza `EmbeddingTimeoutError` (o subclase de `EmbeddingAdapterError`)
- **AND** la corrutina termina (no se queda colgada)
- _Verificacion pytest:_ `test_embed_raises_timeout_error_when_ollama_does_not_respond`

#### Scenario: Ollama caido (ECONNREFUSED) lanza EmbeddingConnectionError

- **GIVEN** un fake server que simula una falla de conexion (connection refused o similar)
- **WHEN** `await adapter.embed("texto")`
- **THEN** lanza `EmbeddingConnectionError` (o subclase de `EmbeddingAdapterError`)
- **AND** NOT propaga la excepcion nativa del cliente HTTP (no `aiohttp.ClientConnectorError` ni `httpx.ConnectError` crudo)
- _Verificacion pytest:_ `test_embed_raises_connection_error_when_ollama_is_down`

#### Scenario: Ollama retorna HTTP 500 lanza error tipado

- **GIVEN** un fake server que responde con `HTTP 500 Internal Server Error`
- **WHEN** `await adapter.embed("texto")`
- **THEN** lanza `EmbeddingAdapterError` (o subclase especifica para status != 2xx)
- **AND** el mensaje incluye el status code recibido
- _Verificacion pytest:_ `test_embed_raises_on_http_500_from_ollama`

---

### Requirement: jerarquia-de-errores-del-adaptador

El adaptador MUST exponer una jerarquia de excepciones publica en su package
(`infrastructure/adapters/embedding/errors.py` o equivalente):

```
EmbeddingAdapterError(Exception)          # base
  EmbeddingTimeoutError(EmbeddingAdapterError)
  EmbeddingConnectionError(EmbeddingAdapterError)
  EmbeddingResponseError(EmbeddingAdapterError)   # body malformado / clave faltante
  EmbeddingDimensionError(EmbeddingAdapterError)  # dimension != 1024
```

Estas clases MUST ser importables desde el package `infrastructure/adapters/embedding/`.
El use case (B4.7) que captura errores del adaptador SHOULD importar solo
`EmbeddingAdapterError` (la base) para no acoplarse a subclases especificas.

#### Scenario: excepciones del adaptador son subclases de EmbeddingAdapterError

- **GIVEN** las clases `EmbeddingTimeoutError`, `EmbeddingConnectionError`, `EmbeddingResponseError`, `EmbeddingDimensionError`
- **WHEN** se evalua `issubclass(EmbeddingTimeoutError, EmbeddingAdapterError)` (y analogos)
- **THEN** cada una retorna `True`
- _Verificacion pytest:_ `test_embedding_error_hierarchy`

#### Scenario: EmbeddingAdapterError no hereda de excepciones del cliente HTTP

- **GIVEN** la jerarquia de excepciones del adaptador
- **WHEN** se evalua `issubclass(EmbeddingAdapterError, aiohttp.ClientError)` (o el equivalente de httpx)
- **THEN** retorna `False` (la jerarquia es independiente del cliente HTTP)
- _Verificacion pytest:_ `test_embedding_adapter_error_is_independent_of_http_client`

---

> **Nota de reconciliacion design-vs-proposal:** el `design.md` de B4 no existe en disco
> al momento de escribir esta spec (solo existe `proposal.md`). Esta spec se escribio
> tomando el `proposal.md` como fuente autoritativa para las 7 decisiones cerradas (D1-D7)
> y los riesgos (R1-R10). Si el `design.md` se crea posteriormente y contradice algun
> punto de esta spec, **gana el design** y esta spec DEBE actualizarse. Los puntos de mayor
> riesgo de contradiccion son: la lib HTTP elegida (proposal no la fija, solo dice
> "aiohttp/httpx vive solo detras del adaptador" — el design podra elegir una especifica),
> los nombres exactos de las excepciones, y el valor numerico del timeout por defecto.
