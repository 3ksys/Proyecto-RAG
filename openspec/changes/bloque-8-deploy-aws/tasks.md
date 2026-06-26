# Tasks — Bloque 8: Deploy AWS (slice de embeddings por Bedrock)

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-8-deploy-aws` |
| Documento | Task Checklist |
| Estado | **Implemented & verified** (documentación RETROACTIVA — código commiteado y verificado: 615 unit tests verdes) |
| Fases | 5 (implementación / testing / infra / operativo / docs); ~16 tareas — TODAS HECHAS |
| Fecha | 2026-06-25 |
| Branch | `8_DeployAWS` |
| Commits | `159fc8b` (adapter + switch), `552505b` (tests del switch), `d2011a1`→`e962b42` (node group Ollama: scaled-to-zero corregido a ELIMINADO), `e480e63` (docs) |
| Modo SDD | hybrid (openspec + engram) |
| Depende de | **B4** (`EmbeddingPort` ABC con `embed`/`embed_batch` → `Embedding`; VO `Embedding` que NO fuerza dim; `OllamaEmbeddingAdapter`; jerarquía `EmbeddingAdapterError`/`EmbeddingTimeoutError`/`EmbeddingConnectionError`/`EmbeddingResponseError`/`EmbeddingDimensionError`; índice `pgvector(1024)` + HNSW; `get_embedding_adapter()`/`_worker_startup` como composition roots) y **B5** (retrieval híbrido que consume los vectores 1024) |
| Habilita | El **flujo RAG en AWS** sin Ollama self-hosted: con `EMBEDDING_PROVIDER=bedrock`, query e ingesta embeben por Cohere en Bedrock a demanda (centavos/mes), produciendo vectores 1024-dim para el MISMO índice `pgvector(1024)` sin re-indexar |
| "Done" significa | `uv run pytest apps/backend/tests/unit/ -q` verde (615 unit tests); `BedrockEmbeddingAdapter` (12 tests) + switch `EMBEDDING_PROVIDER` (5+1 tests) verdes; guardrail AST de boto3 ampliado a `embedding/` verde; `EMBEDDING_PROVIDER=ollama` (default) → pipeline B4/B5 idéntico (regresión); node group Ollama del EKS eliminado (reversible vía git); Bedrock model access (`cohere.embed-multilingual-v3`) AVAILABLE en `us-east-1`; ADRs B8-D1…D8 escritos (con el **SUPERSEDE a B4** como ADR central); docs alineados |

---

> **Documentación RETROACTIVA.** Este checklist documenta una feature **YA IMPLEMENTADA, commiteada y verificada** — por eso **TODAS las tareas van marcadas `[x]` (HECHAS)**. El código está en el branch `8_DeployAWS` (commits `159fc8b`, `552505b`, `d2011a1`, `e480e63`) y los 615 unit tests están verdes. No hay ciclo RED→GREEN pendiente: se escribió con Strict TDD (test primero) en su momento; acá se registra el estado final.
>
> **SCOPE — slice de embeddings de B8.** B8 = "Deploy AWS / prod" (el bloque más grande del roadmap). Este change documenta SOLO el **slice de la estrategia de embeddings en AWS** (Bedrock/Cohere detrás del `EmbeddingPort`). El **deploy de la app en sí (fases B–F de B8: imágenes ECR, add-ons, secrets, Helm sobre EKS, DNS)** está **EN PROGRESO y se trackea aparte — NO se marca como hecho acá** (ver `proposal.md` §Out of Scope).
>
> **SUPERSEDE a B4 (ADR central — D1/ADR-5).** B4 (`bloque-4-embeddings/proposal.md:81,111`) declaró que el swap de embeddings local↔AWS sería "por values (Helm)", confinando el cliente HTTP a `OllamaEmbeddingAdapter` (zero code). La realidad de B8 NO es swap-por-values: Cohere en Bedrock es otro transporte (boto3 `invoke_model`, no HTTP), otro contrato y otra auth → exige un **SEGUNDO adaptador del `EmbeddingPort`** + un **switch por provider EN CÓDIGO**. El `design.md` (ADR-5) supersede explícitamente esa afirmación. Justificación: Ollama bge-m3 self-hosted en AWS = node group `m6i.large` 24/7 (~$70–80/mes) desperdiciado para un workload bursty; el patrón ports/adapters hace que "agregar un adapter" sea barato y correcto.
>
> **STRICT TDD (cómo se construyó).** Slice de código de aplicación Python → Strict TDD (RED → GREEN → REFACTOR). boto3 **mockeado** (cliente inyectado + `_FakeBody` con `.read()` que mimetiza el `StreamingBody` de botocore) — **NUNCA toca AWS**, sin red, sin credenciales.
>
> **Frontera hexagonal (import-linter / guardrail AST).** `boto3`/`botocore`/`aioboto3` SOLO en `infrastructure/adapters/{storage,search,embedding}/`. Dominio/application/ports NUNCA importan el SDK AWS. Verificado por `test_boto_not_imported_outside_adapter` (`tests/unit/test_s3_adapter.py`) + import LAZY de boto3 en `_worker_startup`.
>
> **Regresión B4/B5 = invariante transversal.** Con `EMBEDDING_PROVIDER=ollama` (el default), el pipeline de B4 queda IDÉNTICO y el gate de B4/B5 sigue verde. El branch `bedrock` es **aditivo**.
>
> **Decisiones cerradas (proposal + design):** D1 SUPERSEDE a B4 (2º adapter + switch en código, ADR-5 ⭐) · D2 Cohere Embed Multilingual v3 = 1024 dims = bge-m3 (mismo índice) · D3 boto3 `invoke_model` crudo en `asyncio.to_thread` (NO `AsyncAnthropicBedrock`) · D4 default `embedding_provider="ollama"` · D5 `input_type` por método (`embed`→`search_query`, `embed_batch`→`search_document`) · D6 boto3 confinado a `embedding/` + import lazy en el worker · D7 auth por AWS credential chain (sin API key) · D8 node group Ollama eliminado (el scaled-to-zero no apagaba; reversible vía git).

---

## Fase 1 — Implementación: `BedrockEmbeddingAdapter` + switch `EMBEDDING_PROVIDER` (B8.E.0–B8.E.2) [commit `159fc8b`]

> El corazón del slice: el segundo adaptador del `EmbeddingPort` (Cohere/Bedrock) + el switch por provider en los dos composition roots + las settings que lo gobiernan. Capabilities: `bedrock-embedding-adapter`, `embedding-provider-switch`. Traza a: design §1 (ADR-1..ADR-5), §2 (estructura del adaptador), §3 (mapeo de errores), §4 (composition roots).

- [x] **1.1** **`BedrockEmbeddingAdapter` — segundo adaptador del `EmbeddingPort`.** Crear `apps/backend/src/mobeats_kb/infrastructure/adapters/embedding/bedrock_embedding_adapter.py`: sibling AWS-native de `OllamaEmbeddingAdapter` (mismo contrato `embed`/`embed_batch` → `Embedding`, misma jerarquía de excepciones, mismo guard 1024). Cohere Embed Multilingual v3 vía `boto3` `bedrock-runtime` `invoke_model` crudo (NO `AsyncAnthropicBedrock`). Cliente boto3 **inyectable** (`client=`) + **lazy** (`_get_client` construye recién en el primer invoke → construir el adapter es I/O-free). `batch_size` clamp a `[1, 96]` (`_COHERE_MAX_TEXTS`).
  _impl: capability `bedrock-embedding-adapter` §bedrock-adapter-implementa-embedding-port; design §1 ADR-1 (boto3 `invoke_model` en `asyncio.to_thread`, lazy/inyectable), §2 (estructura); proposal §What Changes §1; D2/D3_
  _verif: `uv run pytest apps/backend/tests/unit/test_bedrock_embedding_adapter.py::TestContract -v` verde (`test_implements_embedding_port`, `test_instance_is_embedding_port`); `issubclass(BedrockEmbeddingAdapter, EmbeddingPort)` y `isinstance(...)` → `True` sin tocar AWS_

- [x] **1.2** **`embed()` → `search_query` (query) y `embed_batch()` → `search_document` (corpus).** `embed(text, model=None)` arma el body Cohere `{"texts":[text], "input_type":"search_query", "truncate":"END"}`, invoca y retorna `Embedding(values=tuple(vec[0]), model=<efectivo>)`. `embed_batch(texts, model=None)` infiere `input_type="search_document"`, parte en sub-lotes ≤96 **preservando el orden**, y `embed_batch([])` → `[]` sin invoke. El `input_type` se infiere del MÉTODO (D5) — el `EmbeddingPort` no lo pasa, no se toca su firma. `invoke_model` envuelto en `asyncio.to_thread` (el event loop nunca se bloquea — R1).
  _impl: capability `bedrock-embedding-adapter` §embed-texto-unico-search-query-dim-1024, §embed-batch-search-document-orden-preservado; design §1 ADR-3 (`input_type` por heurística), §2; D5/R1/R6_
  _verif: `uv run pytest apps/backend/tests/unit/test_bedrock_embedding_adapter.py::TestEmbed apps/backend/tests/unit/test_bedrock_embedding_adapter.py::TestEmbedBatch -v` verde (`test_embed_returns_1024_dim`, `test_embed_uses_search_query_input_type`, `test_embed_batch_order_and_dim`, `test_embed_batch_uses_search_document_input_type`, `test_embed_batch_empty_makes_no_call`)_
  _(depende de 1.1)_

- [x] **1.3** **Validación defensiva (1024 + shape) y mapeo de errores botocore → jerarquía del dominio.** `_parse_and_validate` (mirror del guard D1 de B4, `_EXPECTED_DIM=1024`): key `embeddings` presente y dict (si no → `EmbeddingResponseError`); `len(embeddings)==len(texts)` (si no → `EmbeddingResponseError`); cada vector `dim==1024` (si no → `EmbeddingDimensionError`); body no-JSON → `EmbeddingResponseError` (NUNCA `KeyError`/`JSONDecodeError` crudo). Mapeo botocore (reusa la jerarquía de B4, NO la recrea): `ClientError → EmbeddingAdapterError`; `ConnectTimeoutError`/`ReadTimeoutError → EmbeddingTimeoutError`; `EndpointConnectionError → EmbeddingConnectionError`; `BotoCoreError` (catch-all) → `EmbeddingConnectionError`. Orden de `except` correcto (timeouts/endpoint antes que el `BotoCoreError` catch-all; `ClientError` primero). botocore NUNCA se filtra crudo al caller (R4).
  _impl: capability `bedrock-embedding-adapter` §validacion-defensiva-dimension-y-shape, §errores-botocore-mapeados-a-jerarquia-del-dominio; design §1 ADR-4 (guard 1024 = `pgvector(1024)`), §3 (tabla de mapeo); D2/R2/R4_
  _verif: `uv run pytest apps/backend/tests/unit/test_bedrock_embedding_adapter.py::TestValidation apps/backend/tests/unit/test_bedrock_embedding_adapter.py::TestErrorMapping -v` verde (`test_wrong_dimension_raises`, `test_missing_embeddings_key_raises`, `test_count_mismatch_raises`, `test_client_error_maps_to_adapter_error`, `test_endpoint_connection_error_maps_to_connection_error`)_
  _(depende de 1.1)_

- [x] **1.4** **Settings nuevas del switch.** Agregar a `apps/backend/src/mobeats_kb/api/settings.py`: `embedding_provider: str` (default **`"ollama"`**) y `bedrock_embedding_model: str` (default **`"cohere.embed-multilingual-v3"`**). Overridables por env (`EMBEDDING_PROVIDER`, `BEDROCK_EMBEDDING_MODEL`). `bedrock_region` **NO se agrega** — ya existía (compartida con el adaptador LLM Bedrock, D7).
  _impl: capability `embedding-provider-switch` §settings-embedding-provider-y-bedrock-model; design §1 ADR-2; proposal §What Changes §2; D2/D4/D7_
  _verif: `uv run pytest apps/backend/tests/unit/test_embedding_provider_switch.py::TestEmbeddingSettings -v` verde (`test_embedding_defaults` → `embedding_provider=="ollama"` + model no vacío; `test_embedding_provider_override_by_env` → override por env). (Tests en commit `552505b`.)_

- [x] **1.5** **Switch en `get_embedding_adapter()` (query path).** En `apps/backend/src/mobeats_kb/api/dependencies/__init__.py`: branch por `settings.embedding_provider` — `"bedrock"` → `BedrockEmbeddingAdapter(region=settings.bedrock_region, model=settings.bedrock_embedding_model)`; cualquier otro valor (default `"ollama"`) → `OllamaEmbeddingAdapter(...)` (rama `else`, comportamiento B4 idéntico). Memoizado con `@lru_cache(maxsize=1)`. Import del adapter Bedrock a nivel de módulo (el composition root de la API ya carga el grafo de adaptadores; el confinamiento de boto3 lo garantiza el guardrail AST, no la laziness acá).
  _impl: capability `embedding-provider-switch` §get-embedding-adapter-ramifica-por-provider-query-path; design §1 ADR-2, §4 (query path); D4/R8 + nota de fidelidad (import eager en el query path)_
  _verif: `uv run pytest apps/backend/tests/unit/test_embedding_provider_switch.py::TestGetEmbeddingAdapterSwitch -v` verde (`test_ollama_by_default` → `OllamaEmbeddingAdapter`; `test_bedrock_when_provider_bedrock` → `BedrockEmbeddingAdapter` SIN tocar AWS, cliente boto3 lazy). (Tests en commit `552505b`.)_
  _(depende de 1.1, 1.4)_

- [x] **1.6** **Switch en `_worker_startup` (ingesta) con import LAZY.** En `apps/backend/src/mobeats_kb/infrastructure/adapters/queue/worker_settings.py`: mismo branch por provider, dejando el adapter en `ctx["embedding_port"]`. La rama `"bedrock"` importa el `BedrockEmbeddingAdapter` **LAZY (dentro del `if`, NO a nivel de módulo)** → el path local/Ollama NUNCA carga boto3 (D6, R3). La rama `else` (default `ollama`) construye `OllamaEmbeddingAdapter` con el timeout/batch de ingesta (CPU-bound — B4 idéntico). Adapter construido **una sola vez** en el startup (no por job). Consistente con el query path: el mismo `EMBEDDING_PROVIDER` produce el mismo tipo de adapter en query e ingesta.
  _impl: capability `embedding-provider-switch` §worker-startup-ramifica-por-provider-con-import-lazy; design §1 ADR-2 (import lazy en el worker), §4 (ingesta); D6/R3_
  _verif: `uv run pytest apps/backend/tests/unit/observability/test_bootstrap_invocation.py::test_worker_startup_uses_bedrock_embedding_when_provider_bedrock -v` verde (con deps parcheadas pero SIN parchear `BedrockEmbeddingAdapter` → `ctx["embedding_port"]` es `BedrockEmbeddingAdapter`, sin tocar AWS); la rama `else` cubierta por los tests existentes de `_worker_startup` que parchean `OllamaEmbeddingAdapter`. (Tests en commit `552505b`.)_
  _(depende de 1.1, 1.4)_

---

## Fase 2 — Testing: cobertura del adaptador + del switch + guardrail hexagonal (B8.E.1–B8.E.2) [commits `159fc8b`, `552505b`]

> Strict TDD: los tests se escribieron PRIMERO (RED) y la implementación los hizo pasar (GREEN). boto3 mockeado, NUNCA toca AWS. Acá se registra el estado verde final (615 unit tests). Traza a: design §7 (Strict TDD, gate, suites), §5 (guardrail).

- [x] **2.1** **12 tests del `BedrockEmbeddingAdapter`.** `apps/backend/tests/unit/test_bedrock_embedding_adapter.py` con boto3 **mockeado** (cliente inyectado vía `client=` + `_FakeBody` cuyo `.read()` devuelve `json.dumps(payload).encode()`, mimetizando el `StreamingBody` de botocore) — `boto3.client(...)` NUNCA se invoca (el branch lazy `_get_client` solo dispara si `client is None`). Clases: `TestContract` (subclase/instancia del puerto, lazy/inyectable), `TestEmbed` (`search_query`, dim 1024, model), `TestEmbedBatch` (`search_document`, sub-lotes ≤96, orden preservado, lista vacía sin invoke), `TestValidation` (key faltante, count mismatch, dim≠1024 → `EmbeddingDimensionError`), `TestErrorMapping` (`ClientError`→`EmbeddingAdapterError`, `EndpointConnectionError`→`EmbeddingConnectionError`, vía `side_effect`).
  _impl: capability `bedrock-embedding-adapter` (TODOS los Requirements — cada Scenario mapea a un test real); design §7 (suite Adapter, 12 tests)_
  _verif: `uv run pytest apps/backend/tests/unit/test_bedrock_embedding_adapter.py -v --tb=short` verde (12 tests; pytest reporta `22 passed` porque los 10 tests async corren con el doble backend de anyio); NO toca AWS, sin red, sin credenciales_

- [x] **2.2** **5+1 tests del switch `EMBEDDING_PROVIDER` (factory + worker + settings).** `apps/backend/tests/unit/test_embedding_provider_switch.py` (5): `TestEmbeddingSettings` (`test_embedding_defaults`, `test_embedding_provider_override_by_env`) + `TestGetEmbeddingAdapterSwitch` (`test_ollama_by_default`, `test_bedrock_when_provider_bedrock`). + en `apps/backend/tests/unit/observability/test_bootstrap_invocation.py` (1): `test_worker_startup_uses_bedrock_embedding_when_provider_bedrock`. Limpian los cachés memoizados (`get_settings.cache_clear()`, `get_embedding_adapter.cache_clear()`) antes y después (ambos `@lru_cache(maxsize=1)` — sin el clear el provider de un test se filtra al siguiente). NO parchean boto3 para la rama `bedrock` (el adapter es lazy → solo asevera el TIPO devuelto). Cierra el gap del audit pre-push: el adapter tenía sus 12 tests pero el WIRING no estaba ejercitado.
  _impl: capability `embedding-provider-switch` (TODOS los Requirements); design §7 (suite Switch, 5+1 tests); proposal §Strict TDD_
  _verif: `uv run pytest apps/backend/tests/unit/test_embedding_provider_switch.py apps/backend/tests/unit/observability/test_bootstrap_invocation.py -v --tb=short` verde (6 tests). (Commit `552505b`.)_
  _(depende de 1.5, 1.6, 2.1)_

- [x] **2.3** **Guardrail AST de boto3 ampliado a `embedding/`.** En `apps/backend/tests/unit/test_s3_adapter.py`, `test_boto_not_imported_outside_adapter`: `allowed_dirs` ahora incluye `infrastructure/adapters/embedding/` (antes solo `storage/` y `search/`). El test escanea todos los `.py` bajo `src/` y falla si encuentra `import boto3`/`botocore`/`aioboto3` fuera de esos tres directorios. El SDK AWS sigue PROHIBIDO en dominio/application/ports/adaptadores no-AWS. Combinado con el import LAZY en `_worker_startup` (1.6), el path Ollama nunca carga boto3 ni en runtime. R3 mitigado estructuralmente (test que rompe el build).
  _impl: capability `bedrock-embedding-adapter` §Nota de testing (frontera hexagonal); design §5 (guardrail, `allowed_dirs += embedding/`); proposal §What Changes §3; D6/R3_
  _verif: `uv run pytest apps/backend/tests/unit/test_s3_adapter.py::test_boto_not_imported_outside_adapter -v` verde (boto3 confinado a `storage`/`search`/`embedding`; dominio puro)_
  _(depende de 1.1)_

- [x] **2.4** **[GATE — regresión B4/B5 + suite global].** Con `EMBEDDING_PROVIDER=ollama` (default) el pipeline de B4 es IDÉNTICO (R8): `get_embedding_adapter()` → `OllamaEmbeddingAdapter`, `_worker_startup` → `OllamaEmbeddingAdapter`, boto3 NUNCA se carga. La suite unit completa (615 tests) verde; el gate de B4/B5 intacto. El branch `bedrock` es aditivo.
  _impl: capability `embedding-provider-switch` §default-ollama-backward-compatible-cero-cambios-en-local; design §7 (regresión B4/B5); proposal §Riesgos R8_
  _verif: `uv run pytest apps/backend/tests/unit/ -q` verde (615 unit tests); los tests de B4/B5 (default `ollama`) intactos_
  _(depende de 2.1, 2.2, 2.3)_

---

## Fase 3 — Infra: node group Ollama del EKS eliminado (B8.E.3) [commit `e962b42`]

> Con embeddings por Bedrock, no se necesita Ollama self-hosted en AWS → el node group se elimina. El scaled-to-zero (`d2011a1`) no apagaba el nodo (el módulo eks ignora `desired_size`), por eso se eliminó (`e962b42`). Capability: `ollama-node-group-removed`. Traza a: design §1 ADR-6; proposal §What Changes §4. **Infra declarativa (Terraform), no ciclo TDD.**

- [x] **3.1** **Node group Ollama ELIMINADO (reversible vía git).** El intento inicial de scaled-to-zero (`d2011a1`: `ollama_min_size=0`, `ollama_desired_size=0`) NO apagaba el nodo: el módulo `terraform-aws-modules/eks` ignora `scaling_config.desired_size` (`ignore_changes`, lo gestiona el autoscaler), así que el ASG quedaba `min=0` pero `desired=1` y el `m6i.large` seguía corriendo. Corrección (`e962b42`): se elimina el node group `ollama` de `eks_managed_node_groups` (`modules/eks/main.tf`) + sus vars `ollama_*` (`variables.tf`). El `apply` destruye el `m6i.large` → cero costo. Reversible vía git (el bloque queda en el historial).
  _impl: capability `ollama-node-group-removed`; design §1 ADR-6 (eliminado, reversible vía git); proposal §What Changes §4; D8/R9_
  _verif: `infra/terraform/modules/eks/main.tf` sin el node group `ollama` + `variables.tf` sin las vars `ollama_*`; `git show e962b42` muestra el cambio; el `plan:dev` muestra el `destroy` del node group ollama; reversible vía git_

---

## Fase 4 — Operativo: Bedrock model access en `us-east-1`

> Habilitar el acceso a los modelos de Bedrock en la consola (no destructivo, reversible). Sin esto, `invoke_model` retorna `AccessDenied`/`ValidationException` (R7). Traza a: proposal §What Changes §5; design §6 (auth a AWS), §1 ADR-1; D7/R7.

- [x] **4.1** **Bedrock model access habilitado en `us-east-1`.** En la consola de Amazon Bedrock: `cohere.embed-multilingual-v3` (embeddings) + `anthropic.claude-sonnet-4-6` (LLM) habilitados, ambos con `agreementAvailability = AVAILABLE`. Auth del backend por la AWS credential chain (IRSA en EKS / instance profile / `AWS_PROFILE` local) — NO API key; el IAM del backend ya tiene `bedrock:InvokeModel` (mismo patrón que el adaptador LLM Bedrock).
  _impl: proposal §What Changes §5; design §6 (auth por credential chain, model access AVAILABLE), §1 ADR-1; D7/R7_
  _verif: consola de Bedrock `us-east-1` → `cohere.embed-multilingual-v3` y `anthropic.claude-sonnet-4-6` en estado AVAILABLE; el IAM del backend con `bedrock:InvokeModel`_

---

## Fase 5 — Docs: alinear documentación con embeddings por Bedrock (B8.E) [commit `e480e63`]

> Registrar el slice en la documentación: el supersede a B4 como ADR central, el cambio de estrategia de embeddings en AWS, el node group Ollama eliminado. Traza a: design §1 (ADR-1..ADR-6), §8 (mapeo ADR↔capability↔tarea); proposal §Decisiones cerradas.

- [x] **5.1** **ADRs B8-D1…D8 + docs alineados.** Escribir/alinear los ADRs del slice (en `design.md` y/o `docs/adr/`): ADR-1 (boto3 `invoke_model` + `asyncio.to_thread`), ADR-2 (switch `EMBEDDING_PROVIDER` en dos composition roots, default `ollama`), ADR-3 (`input_type` por heurística del método), ADR-4 (validación defensiva 1024 = `pgvector(1024)`), **ADR-5 (SUPERSEDE a B4 ⭐ — citar `bloque-4-embeddings/proposal.md:81,111`)**, ADR-6 (node group Ollama eliminado). Alinear las docs (README/planning) con la estrategia de embeddings por Bedrock + Ollama eliminado. El stack del PRD (§3) NO se contradice: Ollama bge-m3 sigue siendo el default (local/dev); Bedrock es el provider AWS detrás del mismo `EmbeddingPort` (PRD §1.1: SDK confinado al adapter).
  _impl: design §1 (ADRs), §8 (mapeo ADR↔capability↔tarea); proposal §Decisiones cerradas (D1–D8), §Trazabilidad al PRD_
  _verif: los 6 ADRs registrados (ADR-5 supersede a B4 con cita explícita `bloque-4-embeddings/proposal.md:81,111`); docs alineadas con embeddings por Bedrock. (Commit `e480e63`.)_
  _(depende de Fases 1–4)_

---

## Resumen de dependencias

```
Fase 1 (impl: adapter + switch) ──┬─> Fase 2 (testing: adapter + switch + guardrail + gate)
  1.1 adapter base ───────────────┤
  1.4 settings ───────────────────┤
  1.5 switch query / 1.6 worker ──┘
Fase 2 (gate verde) ──────────────────> Fase 5 (docs / ADRs)
Fase 3 (infra: node group a cero) ────> Fase 5
Fase 4 (operativo: model access) ─────> Fase 5
```

- **Fase 1** (implementación) y **Fase 2** (testing) se construyeron en Strict TDD intercalado (test primero → código) en el commit `159fc8b`; el switch ganó cobertura adicional en `552505b` (gap del audit pre-push: el wiring no estaba ejercitado).
- **Fase 3** (infra Terraform) y **Fase 4** (operativo AWS console) son independientes del código y reversibles.
- **Fase 5** (docs/ADRs) cierra registrando el supersede a B4 y el cambio de estrategia.

## Estado final

**Implemented & verified.** 615 unit tests verdes; código commiteado en `8_DeployAWS` (`159fc8b`, `552505b`, `d2011a1`, `e480e63`). El slice de embeddings de B8 está COMPLETO. El resto de B8 (deploy de la app: ECR/add-ons/secrets/Helm/DNS) está **EN PROGRESO y se trackea aparte** (ver `proposal.md` §Out of Scope).

## Próximo paso

`/sdd-verify bloque-8-deploy-aws` para validar la implementación contra los specs (`bedrock-embedding-adapter`, `embedding-provider-switch`) y el design, luego `/sdd-archive` para sincronizar las specs delta a las specs principales y cerrar el change.
