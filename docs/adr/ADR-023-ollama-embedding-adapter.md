# ADR-023 — Embeddings vía Ollama HTTP (`/api/embed`) detrás de `EmbeddingPort`

| Campo | Valor |
|-------|-------|
| ID | ADR-023 |
| Fecha | 2026-06-06 |
| Autores | Equipo Mobeats |

## Estado: Decidido

## Contexto

Hay que generar los vectores de BGE-m3 (ADR-022) desde el worker de ingesta. El PRD (§stack) fija "Embeddings: BGE-m3 vía Ollama". Siguiendo la regla de oro (§1.1: protocolos estándar, no vendor SDKs), el modelo se consume por HTTP detrás de un puerto, no acoplando el dominio a un cliente concreto.

## Decisión

- **`OllamaEmbeddingAdapter`** en `infrastructure/adapters/embedding/`, implementa el `EmbeddingPort` (ABC ya existente: `embed(text)`, `embed_batch(texts)`).
- **Endpoint `POST /api/embed`** (request `{model, input}`; response key **`embeddings`** plural = array-de-arrays). NO el legacy `/api/embeddings` (deprecado en la doc de Ollama).
- Cliente **`httpx.AsyncClient`** (confinado a este módulo por `import-linter`; mockeable con `pytest-httpx`, dev-dep desde B2).
- **Validación defensiva: `dim == 1024`** por vector (ADR-022, defensa en profundidad además de la columna).
- **Jerarquía de excepciones tipada**: `EmbeddingAdapterError` → `EmbeddingTimeoutError` / `EmbeddingConnectionError` / `EmbeddingResponseError` / `EmbeddingDimensionError`. Análoga a `StorageError` de B3.
- **Timeout agresivo** configurable (`ollama_timeout_seconds`, default 30) — el embed corre dentro de la txn del worker (D7), así que el timeout acota la ventana de txn abierta.
- Deploy: chart Helm de Ollama (`mobeats-kb-ollama:11434`, imagen pinada, warm-up de `bge-m3`); settings `ollama_base_url` / `embedding_model`.

## Consecuencias

- El dominio/aplicación solo conocen `EmbeddingPort`; Ollama es swappable (otro proveedor HTTP de embeddings) sin tocar el use case.
- Un fallo de embedding (timeout/red/dim/respuesta) **propaga** → el worker marca la `Source` `failed` en txn independiente + dead-letter (manejo de B3 reusado). Nunca fail-open.
- El embed dentro de la txn mantiene la txn abierta durante el HTTP (riesgo idle-in-transaction acotado por el timeout; volumen B4 bajo). Si escala, se mueve fuera del `begin()` (cambio localizado).

## Alternativas descartadas

- **`/api/embeddings` (legacy)**: deprecado; response con key `embedding` singular. Descartado.
- **Servir el modelo in-process** (sentence-transformers/torch en el worker): acopla el worker a un runtime de ML pesado y rompe la agnosticidad. Ollama por HTTP lo mantiene como servicio swappable.
- **aiohttp** en vez de httpx: httpx ya está en el ecosistema (FastAPI/pytest-httpx), así que se reusa el tooling de mock.
