# Design — Bloque 8: Deploy AWS (slice de embeddings por Bedrock)

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-8-deploy-aws` |
| Estado | Draft (design) — documentación RETROACTIVA (código ya implementado, commiteado y verificado: 615 unit tests verdes) |
| Fecha | 2026-06-25 |
| Modo SDD | hybrid (openspec + engram) |
| Branch | `8_DeployAWS` |
| Depende de | **B4** (`EmbeddingPort` ABC, VO `Embedding` que NO fuerza dim, `OllamaEmbeddingAdapter`, índice `pgvector(1024)` + HNSW, `get_embedding_adapter`/`_worker_startup` como composition roots, jerarquía `EmbeddingAdapterError`) y **B5** (retrieval híbrido que consume los vectores 1024) |
| Decisiones (proposal) | D1–D8 (cerradas en el proposal) |
| ADRs derivados | ADR-1 (boto3 `invoke_model` + `asyncio.to_thread`), ADR-2 (switch `EMBEDDING_PROVIDER` en dos composition roots), ADR-3 (`input_type` por heurística del método), ADR-4 (validación defensiva 1024 = `pgvector(1024)`), **ADR-5 (SUPERSEDE a B4)**, ADR-6 (node group Ollama eliminado) |

> **Este design es AUTORITATIVO para el slice de embeddings de B8.** Documenta una feature **YA IMPLEMENTADA, commiteada y verificada** (commits `159fc8b`, `552505b`, `d2011a1`, `e480e63`; 615 unit tests verdes). Los ADRs cierran las decisiones D1–D8 del `proposal.md` y registran el **cambio de estrategia que SUPERSEDE a B4** (ADR-5). El deploy de la app en sí (fases B–F de B8: ECR, add-ons, secrets, Helm, DNS) está **EN PROGRESO y se trackea aparte** — NO entra acá (ver `proposal.md` §Out of Scope).

---

## 0. Contexto y problema

B4 dejó el embedding resuelto con **Ollama + BGE-m3 self-hosted** detrás de `EmbeddingPort` (PRD §3 stack). En **local/dev** eso es ideal: gratis, sin red externa, in-cluster sobre Docker Desktop. **En AWS NO:** Ollama self-hosted exige un **node group dedicado prendido 24/7** (`m6i.large`, ~$70–80/mes) para un workload **esporádico y bursty** — la ingesta llega en lotes y cada query embebe un solo texto corto. Un servidor de inferencia CPU encendido todo el día para uso intermitente es **desperdicio puro**.

La solución de este slice: agregar el camino **`EMBEDDING_PROVIDER=bedrock`** — un **segundo adaptador del `EmbeddingPort`** (Cohere Embed Multilingual v3 en Amazon Bedrock, pay-per-use a demanda) — sin tocar el índice `pgvector(1024)` ni el dominio, manteniendo `ollama` como **default** (local/dev 100% backward-compatible). El patrón de ports/adapters hace que "agregar un adapter AWS-native" sea **barato y correcto**: el `EmbeddingPort` ya existía desde B4.

**Frontera hexagonal (PRD §1.1):** `boto3` queda **confinado al adaptador** (verificado por el guardrail AST), igual que `httpx` quedó confinado a Ollama. El core (dominio/application/ports) nunca sabe si es Ollama o Bedrock.

---

## 1. Decisiones (ADRs)

### ADR-1 — Transporte: boto3 `invoke_model` crudo en `asyncio.to_thread` (D3)

- **Contexto:** el `BedrockEmbeddingAdapter` corre dentro de un backend async (FastAPI en el query path, Arq en la ingesta). El SDK AWS (`boto3` `bedrock-runtime`) es **síncrono y bloqueante**. Existe `AsyncAnthropicBedrock` (lo usa el adaptador LLM Bedrock), pero es **Claude-specific** — sólo sabe hablar el contrato Messages de Anthropic. Cohere Embed v3 NO es un modelo Anthropic.
- **Decisión:** usar **`boto3` `bedrock-runtime` `invoke_model` crudo** (no `AsyncAnthropicBedrock`), y como `invoke_model` es síncrono, envolverlo en **`asyncio.to_thread`** (un worker thread del pool por defecto del event loop) para que el event loop **nunca se bloquee**. La invocación arma el body Cohere (`{"texts":[...], "input_type":..., "truncate":"END"}`), `json.dumps`, y lee `resp["body"].read()` (un stream `botocore`) para parsear la respuesta.
- **Consecuencias:** el adaptador hace I/O bloqueante en un thread separado → bajo carga el event loop sigue atendiendo otras requests (mitiga R1: starvation). El precio es un context-switch a thread por invoke — irrelevante para un workload de embeddings bursty y de baja concurrencia. El cliente boto3 es **inyectable** (los tests pasan un mock) y **lazy** (`_get_client` construye el cliente recién en el primer invoke; construir el adaptador es I/O-free → testeable sin AWS ni credenciales).
- **Alternativas:**
  - `AsyncAnthropicBedrock` — **descartada**: es Claude-specific, no sirve para Cohere (otro contrato de request/response).
  - `aioboto3` para `invoke_model` async-nativo — **descartada por ahora**: `aioboto3` ya está en el ecosistema (S3 lo usa), pero `bedrock-runtime` con `aioboto3` agrega complejidad de context-manager async por invoke; `to_thread` sobre el `boto3` síncrono es **más simple y suficiente** para este volumen. Reevaluable si el embedding pasa a ser hot-path de alta concurrencia.
  - Llamar `invoke_model` síncrono directo (sin `to_thread`) — **descartada**: bloquea el event loop (R1), inaceptable en async.
- **Evidencia:** `infrastructure/adapters/embedding/bedrock_embedding_adapter.py` (`_invoke` con `await asyncio.to_thread(client.invoke_model, ...)`, `_get_client` lazy, `client` inyectable). Tests: `TestContract`, `TestEmbed`, `TestEmbedBatch` en `tests/unit/test_bedrock_embedding_adapter.py` (boto3 mockeado: client inyectado + `_FakeBody.read()`).

### ADR-2 — Switch `EMBEDDING_PROVIDER` en los DOS composition roots, default `ollama` (D4)

- **Contexto:** el `EmbeddingPort` se inyecta desde **dos lugares distintos** según el path: la **query** (`get_embedding_adapter()` en `api/dependencies/__init__.py`) y la **ingesta** (`_worker_startup` en `infrastructure/adapters/queue/worker_settings.py`). Ambos deben poder elegir provider sin que el resto del código se entere, y sin romper local/dev.
- **Decisión:** un setting **`embedding_provider`** (default `"ollama"`) branchea en **ambos** composition roots:
  - **Query path** (`get_embedding_adapter`): `if settings.embedding_provider == "bedrock": return BedrockEmbeddingAdapter(region=settings.bedrock_region, model=settings.bedrock_embedding_model)`; si no, `OllamaEmbeddingAdapter(...)`. Memoizado con `lru_cache` (un adapter por proceso).
  - **Ingesta** (`_worker_startup`): mismo branch, pero con **import LAZY** del `BedrockEmbeddingAdapter` dentro del `if` → el path local/Ollama **nunca carga boto3**. El adapter se construye **una sola vez** en el startup del worker (no por job), igual que el resto de los puertos (design B4 §7).
  - **Settings nuevas** (`api/settings.py`): `embedding_provider` (default `"ollama"`), `bedrock_embedding_model` (default `"cohere.embed-multilingual-v3"`). `bedrock_region` (default `"us-east-1"`) **ya existía**, compartida con el adaptador LLM Bedrock.
- **Matiz importante (timeout/batch desacoplados por path):** el branch de ingesta **NO** comparte la config de timeout/batch con el de query. Ollama en ingesta usa `timeout_s=180.0` fijo y `batch_size=8` (CPU embeba lotes a ~7-8s/chunk → un batch de 8 ~60s, holgado bajo los 180s; el `ollama_timeout_seconds=30` del settings es para el query path, embeba una pregunta corta y falla rápido). **Bedrock NO usa esos knobs:** es una API pay-per-use (no CPU-bound), así que se queda con el cap nativo del adapter (96 textos/request, ADR-1) — sin `timeout_s` ni `batch_size=8`. Es decir, el switch no es "cambiar la URL": cada provider trae su propia configuración correcta.
- **Consecuencias:** **100% backward-compatible** — con el default `ollama`, local/dev se comporta exactamente como en B4 (R8 mitigado; el branch Bedrock es **aditivo**). El switch a AWS es **una variable de entorno** (`EMBEDDING_PROVIDER=bedrock`), zero code change en runtime. Es también el **rollback instantáneo** (volver a `ollama` sin tocar código).
- **Alternativas:**
  - Un solo composition root — **imposible**: query e ingesta corren en procesos distintos (API vs worker) y se inyectan desde lugares distintos. Ambos DEBEN branchear.
  - Import top-level del `BedrockEmbeddingAdapter` en el worker — **descartada**: cargaría boto3 aunque el provider sea Ollama (rompe R3/PRD §1.1 "vendor SDK confinado"). Por eso el import es **lazy** dentro del branch.
- **Evidencia:** `get_embedding_adapter` en `api/dependencies/__init__.py:336`; branch de `_worker_startup` en `worker_settings.py:383` (import lazy del adapter). Settings en `api/settings.py:82,131`. Tests: `test_embedding_provider_switch.py` (`TestEmbeddingSettings`, `TestGetEmbeddingAdapterSwitch`) + `test_worker_startup_uses_bedrock_embedding_when_provider_bedrock` en `tests/unit/observability/test_bootstrap_invocation.py`.

### ADR-3 — `input_type` de Cohere inferido por heurística del método (D5)

- **Contexto:** Cohere Embed v3 mejora el retrieval cuando distingue si un texto es una **query** (`input_type="search_query"`) o un **documento del corpus** (`input_type="search_document"`) — embeba ambos en el mismo espacio pero con un sesgo que optimiza la asimetría query↔documento. El problema: el **`EmbeddingPort` NO tiene un parámetro `input_type`** (la firma es `embed(text)` / `embed_batch(texts)`), y agregarlo contaminaría el puerto con un concepto que sólo Cohere entiende (Ollama bge-m3 no lo usa).
- **Decisión:** **inferir el `input_type` del método invocado**, sin tocar la firma del puerto:
  - `embed()` (la **pregunta del usuario**, query path) → `input_type="search_query"`.
  - `embed_batch()` (los **chunks del corpus**, ingesta) → `input_type="search_document"`.
  La heurística es semánticamente correcta: `embed` siempre se llama con una query (el RAG embeba la pregunta), `embed_batch` siempre con chunks a indexar (la ingesta embeba el corpus). El `input_type` queda **encapsulado dentro del adaptador** Cohere.
- **Consecuencias:** Cohere recibe el `input_type` correcto sin que el `EmbeddingPort` ni los demás adaptadores (Ollama) cambien su firma (mantiene la frontera del puerto limpia). El retrieval en AWS aprovecha la asimetría query/document de Cohere "gratis". Riesgo R5 (input_type mal inferido) acotado: la heurística es determinista por método.
- **Alternativas:**
  - Agregar `input_type` al `EmbeddingPort` — **descartada**: contamina el puerto con un detalle vendor-specific; rompe el contrato compartido con `OllamaEmbeddingAdapter` (que no tiene ese concepto). Out of scope explícito en el proposal.
  - Usar siempre `search_document` (o un único `input_type`) — **descartada**: pierde la mejora de retrieval que justifica elegir Cohere para BRDs en español.
- **Evidencia:** `embed()` llama `_invoke(..., input_type="search_query")`; `embed_batch()` llama `_invoke(..., input_type="search_document")` (`bedrock_embedding_adapter.py:80,94`). Tests: `TestEmbed` / `TestEmbedBatch` verifican el `input_type` enviado en el body.

### ADR-4 — Validación defensiva: dim == 1024 = `pgvector(1024)` (D2)

- **Contexto:** el índice de B4 es `pgvector(1024)` (HNSW, cosine). Cualquier vector con dim ≠ 1024 corrompería el retrieval o fallaría el INSERT. **Cohere Embed Multilingual v3 = 1024 dims = bge-m3** (verificado contra el model card) → mismo índice, **sin re-indexar**. Pero "se supone que es 1024" no alcanza: un cambio de modelo o un response malformado podría colarse.
- **Decisión:** **misma validación defensiva que `OllamaEmbeddingAdapter`** (D1 de B4), en `_parse_and_validate`:
  1. Body es JSON válido (si no → `EmbeddingResponseError`).
  2. Key `"embeddings"` presente y `data` es dict (si no → `EmbeddingResponseError`).
  3. `len(embeddings) == len(texts)` (count match; si no → `EmbeddingResponseError`).
  4. Cada vector es una lista y `len(vec) == 1024` (si no → `EmbeddingDimensionError`, con mensaje que cita "Cohere embed-multilingual-v3 is 1024-dim, same as bge-m3").
- **Consecuencias:** el adaptador es la **primera línea de defensa** (la columna `vector(1024)` es la última). Un response que no cuadra falla **temprano en la frontera del adaptador** con un diagnóstico claro, antes de llegar al INSERT. R2 (dimensión equivocada) mitigado. **NO toca el índice** `pgvector(1024)` ni la migración de B4.
- **Alternativas:** confiar sólo en la columna `vector(1024)` (sin guard en el adapter) — **descartada**: el error llegaría tarde (en el INSERT bajo RLS) con un mensaje críptico de Postgres; el guard temprano da mejor diagnóstico y simetría con el adapter Ollama.
- **Evidencia:** `_parse_and_validate` con `_EXPECTED_DIM = 1024` (`bedrock_embedding_adapter.py:42,131-159`). Tests: `TestValidation` (key faltante, count mismatch, dim ≠ 1024 → `EmbeddingDimensionError`).

### ADR-5 — SUPERSEDE a B4: de "swap solo por values" a "segundo adapter `EmbeddingPort` + switch por provider en código" (D1) ⭐

> **Este es el ADR central del slice.** Registra explícitamente el cambio de estrategia respecto de lo que B4 declaró.

- **Contexto — qué declaró B4:**
  - `bloque-4-embeddings/proposal.md:81` (§Out of Scope) declaró: *"Deploy AWS / Terraform → B8"* (correcto: el deploy es B8).
  - `bloque-4-embeddings/proposal.md:111` (§Trazabilidad PRD) declaró la **regla de oro**: *"Ollama por HTTP detrás de `EmbeddingPort`; OpenSearch detrás de `SearchPort`; **swap local↔AWS por values**"* — es decir, el embedding local↔AWS se cambiaría **por values (Helm), confinando el cliente HTTP a `OllamaEmbeddingAdapter`**, sin código adicional. (Reforzado en `bloque-4-embeddings/design.md:218`: *"Swap local↔AWS por values (`ollama.enabled`)"*.)
- **Por qué B4 estaba equivocado para Bedrock:** la regla de "swap por values" funciona cuando el endpoint AWS es **el mismo transporte con otra URL** (p. ej. MinIO ↔ S3 real, o Keycloak ↔ Cognito: mismo protocolo, distinta config). **Cohere en Bedrock NO es eso:**
  - **Otro transporte:** boto3 `invoke_model` (no HTTP `POST /api/embed`).
  - **Otro contrato:** `{"texts":[...], "input_type":..., "truncate":"END"}` → `{"embeddings":[[...]]}` (Cohere) vs `{"model":..., "input":...}` → `{"embeddings":[...]}` (Ollama).
  - **Otra auth:** AWS credential chain (IRSA/instance profile) — NO una URL ni una key.
  Un `OllamaEmbeddingAdapter` con `ollama_base_url` apuntando a AWS **no puede** hablar con Cohere/Bedrock. Hace falta **otro adaptador**.
- **Decisión:** **SUPERSEDE explícitamente** la afirmación de B4 (`bloque-4-embeddings/proposal.md:111` y `:81`). La estrategia real de B8 es: **agregar un SEGUNDO adaptador del `EmbeddingPort`** (`BedrockEmbeddingAdapter`, boto3 `invoke_model`) + un **switch por provider EN CÓDIGO** (`EMBEDDING_PROVIDER` en `get_embedding_adapter` + `_worker_startup`, ADR-2). Es **scope de código de aplicación adicional**, no un swap de values.
- **Justificación (por qué este cambio es correcto, no una regresión de arquitectura):**
  1. **Económica:** Ollama bge-m3 self-hosted en AWS = node group `m6i.large` **24/7 (~$70–80/mes) desperdiciado** para un workload bursty. Bedrock pay-per-use = centavos/mes a demanda. (Ver ADR-6: el node group se elimina.)
  2. **Arquitectónica:** **el patrón ports/adapters hace que esto sea BARATO y CORRECTO.** El `EmbeddingPort` **ya existía desde B4** — "agregar un adapter AWS-native" es exactamente lo que la arquitectura hexagonal te regala. El core no cambia; sólo se agrega una implementación del puerto y un branch en los composition roots. La regla de oro de B4 ("swap por values, zero code") era **demasiado optimista para un cambio de transporte**; lo que SÍ se mantiene es el principio de fondo: **el vendor SDK queda confinado al adaptador** (boto3 nunca cruza al core, verificado por el guardrail AST — ADR-2/§5).
- **Consecuencias:** B8 documenta este cambio de estrategia como decisión arquitectónica trazable. Futuros providers de embeddings (otro vendor, otro transporte) seguirán el **mismo patrón**: nuevo adapter del `EmbeddingPort` + branch en el switch. La "regla de oro" de B4 se reinterpreta: **swap por values cuando el transporte es el mismo; nuevo adapter cuando el transporte cambia.**
- **Alternativas:**
  - Forzar el swap-por-values (envolver Cohere en algo que parezca el contrato de Ollama, p. ej. un proxy/shim HTTP en AWS que traduzca a Bedrock) — **descartada**: infraestructura extra a mantener (un proxy), latencia añadida, y esconde el vendor real detrás de un disfraz Ollama. Más complejo y frágil que un adaptador limpio.
  - No soportar Bedrock y dejar Ollama 24/7 en AWS — **descartada**: el desperdicio económico que motivó todo el slice.
- **Evidencia:** todo el slice (`BedrockEmbeddingAdapter` + switch en los dos composition roots). Las líneas superseded: `bloque-4-embeddings/proposal.md:81` y `:111`.

### ADR-6 — Node group Ollama del EKS eliminado (D8)

- **Contexto:** con embeddings por Bedrock (ADR-1..ADR-5), **no se necesita Ollama self-hosted en AWS**. El node group Ollama del EKS (`m6i.large`) ya no tiene workload — dejarlo prendido es el desperdicio que ADR-5 vino a resolver.
- **Decisión inicial (`d2011a1`) y su corrección (`e962b42`):** el primer intento fue **scaled-to-zero** (`ollama_min_size=0`, `ollama_desired_size=0`). El `plan:dev` reveló que **NO apagaba el nodo**: el módulo `terraform-aws-modules/eks` tiene `ignore_changes = [scaling_config[0].desired_size]` (lo gestiona el cluster autoscaler), así que el `desired_size=0` se ignora y el ASG queda `min=0` pero `desired=1` → el `m6i.large` sigue corriendo. **Decisión final: ELIMINAR el node group Ollama** de `eks_managed_node_groups` + sus variables `ollama_*`.
- **Consecuencias:** cero instancias y cero costo de cómputo Ollama en AWS (el `apply` destruye el node group + su launch template / IAM role). **Reversible vía git**: el bloque queda en el historial; volver a Ollama self-hosted = revertir el commit + `apply`.
- **Alternativas:**
  - Scaled-to-zero (`min=desired=0`) — **descartada tras el plan**: el módulo ignora `desired_size`, así que no apaga el nodo.
  - `min=0` + cluster autoscaler — **diferida**: el autoscaler SÍ puede mover `desired` a 0, pero requiere estar instalado (Fase C) + tags de autoscaler en el node group; no apaga nada hasta entonces.
- **Evidencia:** `infra/terraform/modules/eks/main.tf` (node group `ollama` quitado de `eks_managed_node_groups`) + `variables.tf` (vars `ollama_*` eliminadas). Commit `e962b42` (corrige `d2011a1`).

---

## 2. `BedrockEmbeddingAdapter` — estructura del adaptador

`infrastructure/adapters/embedding/bedrock_embedding_adapter.py`. Implementa `EmbeddingPort` (ABC ya existe desde B4). **Sibling AWS-native de `OllamaEmbeddingAdapter`** — mismo contrato, misma jerarquía de excepciones, mismo guard de 1024. Sólo cambia el transporte (boto3 `invoke_model` en `asyncio.to_thread`, ADR-1).

```python
# esquemático (fiel al archivo real)
_EXPECTED_DIM = 1024
_COHERE_MAX_TEXTS = 96   # Cohere acepta como máximo 96 textos por invoke_model

class BedrockEmbeddingAdapter(EmbeddingPort):
    def __init__(self, *, region: str, model: str = "cohere.embed-multilingual-v3",
                 client: Any | None = None, batch_size: int = _COHERE_MAX_TEXTS) -> None:
        ...
        self._batch_size = max(1, min(batch_size, _COHERE_MAX_TEXTS))   # clamp a [1, 96]

    def _get_client(self) -> Any:                  # LAZY + inyectable (ADR-1)
        if self._client is None:
            self._client = boto3.client("bedrock-runtime", region_name=self._region)
        return self._client

    async def embed(self, text, model=None) -> Embedding:                 # query
        vecs = await self._invoke([text], ..., input_type="search_query")  # ADR-3
        return Embedding(values=tuple(vecs[0]), model=...)

    async def embed_batch(self, texts, model=None) -> list[Embedding]:    # corpus
        if not texts: return []                                            # short-circuit
        for start in range(0, len(texts), self._batch_size):               # sub-lotes ≤96
            sub = texts[start:start + self._batch_size]
            vecs.extend(await self._invoke(sub, ..., input_type="search_document"))  # ADR-3
        return [...orden preservado...]

    async def _invoke(self, texts, model, *, input_type) -> list[list[float]]:
        body = json.dumps({"texts": texts, "input_type": input_type, "truncate": "END"})
        resp = await asyncio.to_thread(client.invoke_model, modelId=model, body=body, ...)  # ADR-1
        #   ... mapeo de errores botocore (§3) ...
        return self._parse_and_validate(resp, expected_count=len(texts))   # ADR-4
```

- **`batch_size` clamp a 96** (`_COHERE_MAX_TEXTS`, cap de Cohere); `embed_batch` parte en sub-lotes ≤96 **preservando el orden** (R6 mitigado).
- **`embed_batch([])` → `[]`** (short-circuit, sin invoke).
- `boto3`/`botocore` **solo** se importan aquí (frontera, §5).

---

## 3. Mapeo de errores botocore → jerarquía del dominio

El adaptador **NO filtra excepciones botocore al core** (R4): atrapa en `_invoke` y mapea a la jerarquía `EmbeddingAdapterError` que B4 definió (`infrastructure/adapters/embedding/exceptions.py`). El use case / worker captura la **base** `EmbeddingAdapterError`, agnóstico de que por debajo sea boto3 o httpx.

| Excepción botocore | Mapea a | Semántica |
|--------------------|---------|-----------|
| `ClientError` | `EmbeddingAdapterError` (base) | Error a nivel API: `AccessDenied`, `ValidationException`, `ThrottlingException`, etc. (R7) |
| `ConnectTimeoutError` / `ReadTimeoutError` | `EmbeddingTimeoutError` | Bedrock no respondió a tiempo |
| `EndpointConnectionError` | `EmbeddingConnectionError` | No se pudo alcanzar el endpoint de Bedrock en la región |
| `BotoCoreError` (catch-all) | `EmbeddingConnectionError` | Cualquier otra falla del core boto3 (credenciales, config, transporte) |
| (response sin `embeddings` / shape / count) | `EmbeddingResponseError` | Contrato Cohere no cumplido (ADR-4) |
| (dim ≠ 1024) | `EmbeddingDimensionError` | Validación defensiva (ADR-4) |

> **Nota:** el orden de los `except` importa — `ConnectTimeoutError`/`ReadTimeoutError`/`EndpointConnectionError` se atrapan **antes** que el `BotoCoreError` catch-all (son subclases de `BotoCoreError`); `ClientError` es independiente y va primero. Esto reusa **la misma jerarquía de B4** (`EmbeddingAdapterError` → `EmbeddingTimeoutError`/`EmbeddingConnectionError`/`EmbeddingResponseError`/`EmbeddingDimensionError`), por eso el use case no necesita cambiar para soportar Bedrock.

**Tests:** `TestErrorMapping` (`test_bedrock_embedding_adapter.py`) — cada excepción botocore mockeada verifica el mapeo a la excepción del dominio correcta.

---

## 4. Flujo en los dos composition roots

```mermaid
sequenceDiagram
  participant Q as Query path (FastAPI)
  participant W as Worker (Arq, _worker_startup)
  participant S as Settings (EMBEDDING_PROVIDER)
  participant BE as BedrockEmbeddingAdapter
  participant OL as OllamaEmbeddingAdapter
  participant CB as Cohere on Bedrock (boto3)

  Note over S: default "ollama"; AWS = "bedrock"
  Q->>S: get_embedding_adapter() lee embedding_provider
  alt EMBEDDING_PROVIDER=bedrock
    Q->>BE: BedrockEmbeddingAdapter(region, model)
    Q->>BE: embed(pregunta)  input_type=search_query (ADR-3)
    BE->>CB: invoke_model en asyncio.to_thread (ADR-1)
    CB-->>BE: {"embeddings":[[...1024...]]}  → valida (ADR-4)
  else EMBEDDING_PROVIDER=ollama (default, B4)
    Q->>OL: OllamaEmbeddingAdapter(base_url, model, timeout)
  end

  Note over W: import LAZY de BedrockEmbeddingAdapter dentro del branch
  W->>S: _worker_startup lee embedding_provider (una vez, no por job)
  alt EMBEDDING_PROVIDER=bedrock
    W->>BE: BedrockEmbeddingAdapter(region, model)  (cap 96, sin knobs Ollama)
    W->>BE: embed_batch(chunks)  input_type=search_document (ADR-3)
  else EMBEDDING_PROVIDER=ollama (default)
    W->>OL: OllamaEmbeddingAdapter(timeout_s=180, batch_size=8)  ← CPU tuning
  end
```

- **Query** (`get_embedding_adapter`, `api/dependencies/__init__.py`): `lru_cache`, branch directo, import top-level del adapter (la API ya carga boto3 vía otros adapters AWS-facing).
- **Ingesta** (`_worker_startup`, `worker_settings.py`): branch con **import LAZY** del `BedrockEmbeddingAdapter` → el path Ollama nunca carga boto3. Adapter construido **una vez** en el startup (no por job). Ollama trae `timeout_s=180`/`batch_size=8` (CPU tuning); Bedrock se queda con el cap nativo 96 (ADR-2).

---

## 5. Guardrail hexagonal (frontera de boto3)

El guardrail AST `test_boto_not_imported_outside_adapter` (`tests/unit/test_s3_adapter.py`) confina `boto3`/`aioboto3`/`botocore` a los adaptadores AWS-facing. B8 **amplía `allowed_dirs`** para incluir `infrastructure/adapters/embedding/`:

```python
allowed_dirs = (
    _SRC_ROOT / "infrastructure" / "adapters" / "storage",    # S3 vía aioboto3 (B3)
    _SRC_ROOT / "infrastructure" / "adapters" / "search",     # OpenSearch SigV4 vía boto3 (B8 previo)
    _SRC_ROOT / "infrastructure" / "adapters" / "embedding",  # Cohere/Bedrock vía boto3 (B8 — ESTE slice)
)
```

El SDK AWS sigue **prohibido** en dominio/application/ports/adaptadores no-AWS. El test escanea todos los `.py` bajo `src/` y falla si encuentra `import boto3` (o `botocore`/`aioboto3`) fuera de esos tres directorios. Combinado con el **import LAZY** en `_worker_startup` (ADR-2), el path Ollama nunca carga boto3 ni en runtime. R3 (boto3 se filtra fuera del adapter) mitigado **estructuralmente** (test que rompe el build).

---

## 6. Impacto multi-tenancy / RBAC / retrieval

**Intacto — este slice NO toca la seguridad ni el read-path.**

- **pgvector / RLS:** el embedding vive en `chunks`, que ya tiene `FORCE ROW LEVEL SECURITY` por `org_id` (B3/B4). El cambio de provider **no toca el INSERT** ni el GUC del worker — sólo cambia *quién produce el vector*. Cohere produce **1024 dims = bge-m3** → mismo índice `pgvector(1024)`, misma RLS por `org_id`, **sin re-indexar**.
- **OpenSearch / aislamiento por filtro:** sin cambios. El BM25 y los keywords multi-tenant (`org_id`/`project_id`) que B4 indexa no dependen del embedding provider.
- **Retrieval híbrido (B5):** sigue combinando cosine + BM25 + RRF sin enterarse del cambio de provider — el espacio vectorial es el mismo (1024 dims, cosine). B5 no cambia.
- **RBAC:** sin impacto (el embedding es un detalle de infra de ingesta/query; los permisos viven en la capa de API/application, ajenas al provider).
- **Auth a AWS (ADR-1):** por la **AWS credential chain** (IRSA en EKS / instance profile / `AWS_PROFILE` local) — **NO API key**. El IAM del backend ya tiene `bedrock:InvokeModel` (mismo patrón que el adaptador LLM Bedrock). Model access habilitado en `us-east-1` para `cohere.embed-multilingual-v3` (AVAILABLE). R7 (auth mal configurada) mitigado: el IAM y el model access ya están; errores → `EmbeddingAdapterError` con mensaje claro.

---

## 7. Strict TDD, gate y `forbidden_modules`

Igual que B2/B3/B4, este slice es **código de aplicación Python** → **Strict TDD ACTIVO** (RED → GREEN → REFACTOR). Verificado: **615 unit tests verdes**. boto3 **mockeado** (client inyectado + `_FakeBody` con `.read()`) — **NO toca AWS**.

| Suite | Archivo | Cubre |
|-------|---------|-------|
| Adapter (12 tests) | `tests/unit/test_bedrock_embedding_adapter.py` | `TestContract` (implementa `EmbeddingPort`, lazy/inyectable), `TestEmbed` (`search_query`), `TestEmbedBatch` (`search_document`, sub-lotes ≤96, orden, vacío), `TestValidation` (key faltante, count mismatch, dim≠1024), `TestErrorMapping` (botocore → jerarquía del dominio) |
| Switch (5 + 1 tests) | `tests/unit/test_embedding_provider_switch.py` + `tests/unit/observability/test_bootstrap_invocation.py` | `TestEmbeddingSettings` (defaults + override por env), `TestGetEmbeddingAdapterSwitch` (ollama default, bedrock), `test_worker_startup_uses_bedrock_embedding_when_provider_bedrock` |
| Guardrail | `tests/unit/test_s3_adapter.py` | `test_boto_not_imported_outside_adapter` con `allowed_dirs += embedding/` (frontera hexagonal, §5) |

- **`forbidden_modules`:** `boto3`/`botocore`/`aioboto3` confinados a los adaptadores AWS-facing (`storage`/`search`/`embedding`), verificado por el guardrail AST (§5). El dominio/application/ports permanecen puros.
- **Regresión B4/B5:** con `EMBEDDING_PROVIDER=ollama` (default), el pipeline de B4 es idéntico (R8); el gate de B4/B5 sigue verde.

---

## 8. Mapeo ADR ↔ capability ↔ tarea

| ADR | Capability (spec delta propuesta) | Tarea | Decisión proposal |
|-----|-----------------------------------|-------|-------------------|
| ADR-1 | `bedrock-embedding-adapter` | B8.E.1 | D3 |
| ADR-2 | `embedding-provider-switch` | B8.E.2 | D4 |
| ADR-3 | `bedrock-embedding-adapter` | B8.E.1 | D5 |
| ADR-4 | `bedrock-embedding-adapter` | B8.E.1 | D2 |
| **ADR-5** | (transversal — supersede a B4) | B8.E.0 | **D1** |
| ADR-6 | `ollama-node-group-removed` | B8.E.3 | D8 |

---

## Próximo paso

`/sdd-tasks` para `bloque-8-deploy-aws` (slice de embeddings): checklist B8.E.0–B8.E.3 con dependencias, agrupado por fase, **todas marcadas HECHAS** (documentación retroactiva — código ya commiteado y verificado, 615 tests verdes). El resto de B8 (deploy de la app: ECR/add-ons/secrets/Helm/DNS) se trackea aparte (EN PROGRESO).
