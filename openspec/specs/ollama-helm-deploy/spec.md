# Spec: ollama-helm-deploy

> **Capability:** `ollama-helm-deploy`
> **Origen:** `openspec/changes/bloque-4-embeddings/specs/ollama-helm-deploy/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-4-embeddings`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements); `Nota de reconciliación (design.md ausente)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `ollama-helm-deploy` |
| Change | `bloque-4-embeddings` |
| Tarea roadmap | B4.1 |
| Trazabilidad proposal | §What Changes §1 "Helm: Ollama + BGE-m3"; §Módulos y servicios afectados (charts/mobeats-kb/templates/ollama-*.yaml, values-*.yaml, api/settings.py); §Trazabilidad PRD (Stack: "Embeddings → BGE-m3 vía Ollama (multilingüe ES+EN)"); §Plan de rollback (ollama.enabled: false desactiva sin afectar el resto del chart) |
| Decisiones resueltas | D1: vector(1024) — BGE-m3 es 1024 dims (NO 768); D3: endpoint POST /api/embed (response key `embeddings` plural) — /api/embeddings es legacy, NO usar; D7: embed dentro de la txn con timeout agresivo |
| ADR relacionados | ADR-017 (pgvector habilitado vía postInitApplicationSQL — Ollama es el par simétrico en el plano de embeddings); ADR-018 (patrón first-party Deployment con imagen oficial, NO Bitnami — Ollama sigue el mismo patrón); §Trazabilidad PRD §1.1 (swap local↔AWS por values, cero código) |
| Archivos afectados | `charts/mobeats-kb/templates/ollama-deployment.yaml` (nuevo), `charts/mobeats-kb/templates/ollama-service.yaml` (nuevo), `charts/mobeats-kb/templates/ollama-pvc.yaml` (nuevo), `charts/mobeats-kb/values.yaml` (agrega key `ollama`), `charts/mobeats-kb/values-local.yaml` (ollama.enabled: true + recursos locales), `charts/mobeats-kb/values-aws.yaml` (ollama.enabled: false / externalOllama placeholder), `apps/backend/src/mobeats_kb/api/settings.py` (agrega `ollama_base_url`, `embedding_model`) |
| Depende de | B1 (namespace `mobeats-kb-local` existente, patrón Deployment/Service/PVC hostpath, `values.yaml` base, `configmaps.yaml`), B3 (settings.py con patrón `lru_cache` + `pydantic_settings`, worker ingest instanciable) |
| Habilita | B4.2 (`OllamaEmbeddingAdapter` consume `ollama_base_url` + `embedding_model` de settings y llama POST /api/embed al Service `mobeats-kb-ollama`); B4.7 (worker instancia `OllamaEmbeddingAdapter`) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/unit/test_settings_ollama.py apps/backend/tests/integration/test_ollama_helm_deploy.py -v --tb=short`; los scenarios de infra Helm se verifican contra el cluster local con `helm template` + `kubectl`; los scenarios de settings son unit tests puros |

---

## Nota de testing (Strict TDD)

Esta capability es de **infraestructura declarativa** (similar a B4.1 del patrón B1) con un componente de configuración de aplicación (settings). Los tests DEBEN:

- Para los scenarios de **settings** (`ollama_base_url`, `embedding_model`): ser **unit tests puros** que instancian `Settings` con env vars explícitas y aseveran los valores. Los tests DEBEN existir y fallar (RED) antes de agregar las keys a `settings.py`; la adición de campos las hace pasar (GREEN).
- Para los scenarios de **disponibilidad del Service Ollama**: usar `kubectl exec` o una request HTTP desde un pod de smoke-test contra `http://mobeats-kb-ollama:11434/api/embed`. En el CI/CD, estos se modelan como un test de integración que levanta el chart con `helm install --dry-run` o contra un cluster de test con `testcontainers`/`kind`.
- Para el scenario de **bge-m3 pull disponible**: verificar que el modelo responde embeddings de dimensión 1024 sin error; en tests unitarios del adaptador (B4.2) se usa un servidor Ollama fake/stub que devuelve el contrato `{embeddings: [[...1024 floats...]]}`.

Los tests de settings DEBEN correrse con `uv run pytest` sin infra externa. Los tests de infra Helm DEBEN correrse como smoke-tests (`helm test`) o en un job de CI dedicado con cluster real o `kind`.

Runner settings: `uv run pytest apps/backend/tests/unit/test_settings_ollama.py -v --tb=short`
Runner smoke infra: `helm test mobeats-kb -n mobeats-kb-local --logs` (con `smoke.enabled=true`)

---

## Nota de reconciliación (design.md ausente)

> **AVISO:** el archivo `openspec/changes/bloque-4-embeddings/design.md` no existe en el repositorio al momento de escribir esta spec (2026-06-06). La spec usa el `proposal.md` como fuente de verdad para las decisiones D1–D7. Cuando el design.md sea escrito, esta spec DEBE ser revisada contra él; si hay conflicto, el design.md prevalece (política SDD). Los únicos puntos donde el proposal podría diferir del design aún no escrito son: (a) nombre exacto del Service K8s de Ollama (`mobeats-kb-ollama` es inferido del patrón de nomenclatura de B1 — confirmar en design.md), (b) estrategia de warm-up del modelo (init job vs. readinessProbe — el proposal lo deja abierto como "init job o estrategia de warm-up"; esta spec exige que el modelo responda antes de que el pod sea `Ready`, sea cual sea la estrategia elegida en el design), (c) recursos de memoria/CPU para el Pod de Ollama local (el proposal no los fija; esta spec los deja como `SHOULD` configurables por values).

---

## Requirements

### Requirement: ollama-helm-chart-existencia

MUST existir en `charts/mobeats-kb/templates/` un conjunto de recursos Kubernetes declarativos para Ollama: un `Deployment` (o `StatefulSet`), un `Service` de tipo `ClusterIP`, y un `PersistentVolumeClaim` para el directorio de modelos. El toggle `ollama.enabled` en `values.yaml` MUST controlar si estos recursos se renderizan (`{{- if .Values.ollama.enabled }}`), replicando el patrón de `keycloak.enabled` de B2. La imagen MUST ser la imagen oficial de Ollama (`ollama/ollama`) con tag pinado (no `latest`).

#### Scenario: recursos Ollama se renderizan cuando ollama.enabled es true

- **GIVEN** `ollama.enabled: true` en los values del chart
- **WHEN** se ejecuta `helm template mobeats-kb ./charts/mobeats-kb -f charts/mobeats-kb/values-local.yaml`
- **THEN** la salida contiene un recurso `kind: Deployment` (o `kind: StatefulSet`) con `name: mobeats-kb-ollama`, un recurso `kind: Service` con `name: mobeats-kb-ollama` y `spec.ports[].port: 11434`, y un recurso `kind: PersistentVolumeClaim` para el directorio de modelos (`/root/.ollama/models`)
- _Verificacion:_ **no es un pytest — no hay test automatizado del chart.** `helm template mobeats-kb ./charts/mobeats-kb -f charts/mobeats-kb/values-local.yaml` (requiere `helm dependency build charts/mobeats-kb`) renderiza `Deployment`, `Service` (`ClusterIP`,
  puerto `11434`) y `PersistentVolumeClaim` `mobeats-kb-ollama-models` (`templates/ollama-*.yaml`;
  verificado 2026-12-15). Antes citaba `test_ollama_helm_resources_rendered_when_enabled`, que nunca existió (auditoría de citas 2026-12-15).

#### Scenario: recursos Ollama NO se renderizan cuando ollama.enabled es false

- **GIVEN** `ollama.enabled: false` en los values del chart (default en `values.yaml`)
- **WHEN** se ejecuta `helm template mobeats-kb ./charts/mobeats-kb`
- **THEN** la salida NO contiene ningún recurso con `name: mobeats-kb-ollama`
- _Verificacion:_ **no es un pytest — no hay test automatizado del chart.** `helm template mobeats-kb ./charts/mobeats-kb` (requiere `helm dependency build charts/mobeats-kb`) no renderiza
  ningún recurso llamado `mobeats-kb-ollama` ni `mobeats-kb-ollama-models`. Sí renderiza el ConfigMap
  `mobeats-kb-ollama-config` (con `OLLAMA_BASE_URL: ""`), que es configuración del backend y no un
  recurso de Ollama (`templates/configmaps.yaml`). Antes citaba `test_ollama_helm_resources_not_rendered_when_disabled`, que nunca existió (auditoría de citas 2026-12-15).

#### Scenario: imagen de Ollama usa tag pinado (no latest)

- **GIVEN** `ollama.enabled: true` y `ollama.image.tag` definido en values
- **WHEN** se inspecciona el manifest renderizado del Deployment
- **THEN** el campo `spec.template.spec.containers[0].image` NO termina en `:latest` y coincide con el patrón `ollama/ollama:<semver>`
- _Verificacion:_ **no es un pytest — no hay test automatizado del chart.** `helm template mobeats-kb ./charts/mobeats-kb -f charts/mobeats-kb/values-local.yaml` renderiza la imagen `ollama/ollama:0.6.5`; el tag está pinado
  en `values.yaml` y `values-local.yaml` (`ollama.image.tag`). Antes citaba `test_ollama_image_tag_is_not_latest`, que nunca existió (auditoría de citas 2026-12-15).

---

### Requirement: ollama-model-warm-up

El modelo `bge-m3` MUST estar disponible (descargado/pulled) antes de que el Pod de Ollama sea declarado `Ready` por Kubernetes. La estrategia de warm-up (init container con `ollama pull bge-m3`, o `readinessProbe` que verifica disponibilidad del modelo, o Job de pre-pull) MUST ser elegida e implementada en el chart. El worker de ingesta MUST NOT recibir requests de embedding cuando el modelo no está disponible, dado que el Pod no estará `Ready` y el Service no le enviará tráfico.

#### Scenario: el endpoint /api/embed responde con dimension 1024 tras el warm-up

- **GIVEN** el Pod `mobeats-kb-ollama` está en estado `Ready` en el namespace `mobeats-kb-local`
- **WHEN** se hace `POST http://mobeats-kb-ollama:11434/api/embed` con body `{"model": "bge-m3", "input": "hello world"}`
- **THEN** la respuesta HTTP es `200 OK`, el body contiene la key `embeddings` (plural, array de arrays), y `len(response["embeddings"][0]) == 1024`
- _Verificacion:_ **smoke manual contra el cluster local, sin test automatizado.**
  `kubectl -n mobeats-kb-local port-forward svc/mobeats-kb-ollama 11434` y luego
  `curl -s localhost:11434/api/embed -d '{"model": "bge-m3", "input": "hello world"}'`. Los tests de
  integración del pipeline usan un servidor Ollama FAKE (`test_embedding_pipeline.py`), así que no
  prueban el pod. Antes citaba `test_ollama_api_embed_returns_1024_dim_vector`, que nunca existió (auditoría de citas 2026-12-15).

#### Scenario: el endpoint /api/embed rechaza el modelo incorrecto

- **GIVEN** el Pod `mobeats-kb-ollama` está en estado `Ready`
- **WHEN** se hace `POST http://mobeats-kb-ollama:11434/api/embed` con body `{"model": "nomic-embed-text", "input": "hello"}`
- **THEN** la respuesta HTTP es `404` o contiene un mensaje de error indicando que el modelo no está disponible (NOT `200 OK` con vectores de dimensión incorrecta)
- _Verificacion:_ **smoke manual contra el cluster local, sin test automatizado.** Mismo
  `port-forward` que el scenario anterior, con `{"model": "nomic-embed-text", "input": "hello"}`. Antes citaba `test_ollama_api_embed_wrong_model_returns_error`, que nunca existió (auditoría de citas 2026-12-15).

#### Scenario: el endpoint legacy /api/embeddings NO es el utilizado

> **Nota de reconciliacion (D3):** esta spec fuerza el uso de `/api/embed` (D3 del proposal). El endpoint `/api/embeddings` (legacy/deprecated en la doc oficial de Ollama) NO DEBE ser llamado por ningún componente de B4. Este scenario documenta el contrato negativo: el adaptador de B4.2 MUST apuntar a `/api/embed`, no a `/api/embeddings`.

- **GIVEN** un cliente que llama a `POST http://mobeats-kb-ollama:11434/api/embeddings` (endpoint legacy)
- **WHEN** el servidor procesa la request
- **THEN** la respuesta puede ser `200` (Ollama aun mantiene el alias deprecated) pero el adaptador `OllamaEmbeddingAdapter` de B4.2 MUST NOT usar este endpoint — los tests del adaptador (B4.2) MUST aseveran que la URL construida contiene `/api/embed` y NO `/api/embeddings`
- _Verificacion pytest:_ `test_embed_uses_input_key_and_correct_endpoint` (`test_ollama_embedding_adapter.py:124`) — reapuntado desde test_ollama_adapter_uses_api_embed_not_legacy_endpoint (en B4.2 unit tests, no en este smoke)

---

### Requirement: settings-ollama-keys

MUST existir en `apps/backend/src/mobeats_kb/api/settings.py` dos nuevas keys tipadas: `ollama_base_url: str` con default `"http://mobeats-kb-ollama:11434"` (el Service in-cluster de Ollama) y `embedding_model: str` con default `"bge-m3"`. Ambas keys MUST seguir el patrón de `pydantic_settings` ya establecido en B3 (env vars `OLLAMA_BASE_URL` / `EMBEDDING_MODEL`, case-insensitive, extra="ignore"). El swap local (in-cluster Ollama) ↔ AWS (servicio gestionado, SageMaker Jumpstart u otro Ollama node) MUST requerir solo un cambio de values en el ConfigMap del chart — cero cambios de código.

#### Scenario: settings lee ollama_base_url desde la variable de entorno

- **GIVEN** la variable de entorno `OLLAMA_BASE_URL=http://custom-ollama:11434` seteada en el proceso
- **WHEN** se instancia `Settings()` (con `get_settings.cache_clear()` previo)
- **THEN** `settings.ollama_base_url == "http://custom-ollama:11434"`
- _Verificacion pytest:_ `test_ollama_base_url_from_env` (`test_settings_b4.py:30`) — reapuntado desde test_settings_ollama_base_url_from_env

#### Scenario: settings usa el default in-cluster cuando la variable no está seteada

- **GIVEN** la variable de entorno `OLLAMA_BASE_URL` no está seteada en el proceso
- **WHEN** se instancia `Settings()`
- **THEN** `settings.ollama_base_url == "http://mobeats-kb-ollama:11434"`
- _Verificacion pytest:_ `test_ollama_base_url_default_in_cluster` (`test_settings_b4.py:25`) — reapuntado desde test_settings_ollama_base_url_default

#### Scenario: settings lee embedding_model desde la variable de entorno

- **GIVEN** la variable de entorno `EMBEDDING_MODEL=bge-large` seteada en el proceso
- **WHEN** se instancia `Settings()` (con `get_settings.cache_clear()` previo)
- **THEN** `settings.embedding_model == "bge-large"`
- _Verificacion pytest:_ `test_embedding_model_from_env` (`test_settings_b4.py:47`) — reapuntado desde test_settings_embedding_model_from_env

#### Scenario: settings usa bge-m3 como modelo default

- **GIVEN** la variable de entorno `EMBEDDING_MODEL` no está seteada en el proceso
- **WHEN** se instancia `Settings()`
- **THEN** `settings.embedding_model == "bge-m3"`
- _Verificacion pytest:_ `test_embedding_model_default_bge_m3` (`test_settings_b4.py:42`) — reapuntado desde test_settings_embedding_model_default

---

### Requirement: swap-local-aws-por-values

El chart MUST implementar la regla de oro §1.1 del proposal (PRD §1.1: protocolos estándar, no vendor SDKs; swap local↔AWS por values): en `values-local.yaml`, `ollama.enabled: true` activa el Deployment in-cluster; en `values-aws.yaml`, `ollama.enabled: false` desactiva el in-cluster, y el backend apunta al servicio gestionado de embeddings via `OLLAMA_BASE_URL` en el ConfigMap. Este swap MUST requerir cero cambios de código en el adaptador o en el use case.

#### Scenario: values-local.yaml activa Ollama in-cluster

- **GIVEN** `values-local.yaml` con `ollama.enabled: true` y `ollama.image.tag` definido
- **WHEN** se ejecuta `helm template` con ese values file
- **THEN** se renderiza el Deployment `mobeats-kb-ollama` con `spec.replicas >= 1`
- _Verificacion:_ **no es un pytest — no hay test automatizado del chart.** `helm template mobeats-kb ./charts/mobeats-kb -f charts/mobeats-kb/values-local.yaml` renderiza el `Deployment` `mobeats-kb-ollama` con
  `replicas: 1`. Antes citaba `test_values_local_enables_ollama_deployment`, que nunca existió (auditoría de citas 2026-12-15).

#### Scenario: values-aws.yaml desactiva Ollama in-cluster

- **GIVEN** `values-aws.yaml` con `ollama.enabled: false`
- **WHEN** se ejecuta `helm template` con ese values file
- **THEN** NO se renderiza ningún recurso `mobeats-kb-ollama` (ni `Deployment`, ni `Service`, ni el PVC `mobeats-kb-ollama-models`)
- **AND** el ConfigMap `mobeats-kb-ollama-config` lleva `OLLAMA_BASE_URL: ""`: en la nube los embeddings van por Bedrock (`appConfig.embeddingProvider: bedrock`, `BedrockEmbeddingAdapter`) y el adaptador Ollama no se instancia, así que no hace falta un servicio Ollama externo
- _Verificacion:_ **no es un pytest — no hay test automatizado del chart.** `helm template mobeats-kb ./charts/mobeats-kb -f charts/mobeats-kb/values-aws.yaml`
  (requiere `helm dependency build charts/mobeats-kb`) no renderiza ningún recurso Ollama y deja `OLLAMA_BASE_URL: ""` (verificado
  2026-12-15). Nota de deriva: `values-aws.yaml` todavía no setea `appConfig.embeddingProvider`, así que
  renderiza el default `EMBEDDING_PROVIDER: "ollama"`; el único entorno desplegado (`values-dev.yaml`) sí
  setea `bedrock`. Antes citaba `test_values_aws_disables_ollama_in_cluster`, que nunca existió (auditoría de citas 2026-12-15). Antes el THEN pedía
  un `OLLAMA_BASE_URL` externo (REPLACE_ME para B8), contradicho por el swap a Bedrock.

#### Scenario: rollback desactivando ollama.enabled no afecta el resto del chart

- **GIVEN** un chart instalado con `ollama.enabled: true`
- **WHEN** se hace `helm upgrade` con `ollama.enabled: false`
- **THEN** los recursos de `api`, `worker`, `postgres`, `opensearch`, `minio`, `valkey` y `keycloak` permanecen sin cambios en el manifest; solo los recursos `mobeats-kb-ollama` desaparecen
- _Verificacion:_ **no es un pytest — no hay test automatizado del chart.** comparar `helm template mobeats-kb ./charts/mobeats-kb -f charts/mobeats-kb/values-local.yaml` contra la misma corrida con
  `--set ollama.enabled=false`: solo desaparecen `Deployment`/`Service` `mobeats-kb-ollama` y el PVC
  `mobeats-kb-ollama-models`, y el único otro cambio es `OLLAMA_BASE_URL` del ConfigMap
  `mobeats-kb-ollama-config` (de `http://mobeats-kb-ollama:11434` a `""`); `api`, `worker` y los
  subcharts quedan idénticos (verificado 2026-12-15). Antes citaba `test_ollama_disabled_does_not_affect_other_chart_resources`, que nunca existió (auditoría de citas 2026-12-15).

---

### Requirement: pvc-modelos-ollama

MUST existir un `PersistentVolumeClaim` dedicado para el directorio de modelos de Ollama (`/root/.ollama/models`). En `values-local.yaml`, el PVC MUST usar `storageClass: hostpath` (mismo patrón que los demás PVCs del chart). El tamaño SHOULD ser configurable por values (`ollama.persistence.size`) y SHOULD tener un default razonable para el modelo `bge-m3` (>= 2Gi, ya que BGE-m3 pesa ~1.2 GB en formato GGUF). El PVC MUST garantizar que el modelo NO se re-descargue en cada reinicio del Pod.

#### Scenario: el PVC de Ollama se monta en el directorio de modelos

- **GIVEN** el Deployment de Ollama renderizado con `ollama.enabled: true`
- **WHEN** se inspecciona `spec.template.spec.volumes` y `spec.template.spec.containers[0].volumeMounts`
- **THEN** existe un `volumeMount` con `mountPath: /root/.ollama/models` y un `volume` de tipo `persistentVolumeClaim` referenciando el PVC `mobeats-kb-ollama-models`
- _Verificacion:_ **no es un pytest — no hay test automatizado del chart.** `helm template mobeats-kb ./charts/mobeats-kb -f charts/mobeats-kb/values-local.yaml` monta el volumen `ollama-models`
  (`persistentVolumeClaim.claimName: mobeats-kb-ollama-models`) en `/root/.ollama/models`, tanto en el
  contenedor principal como en el init container `model-puller`. Antes citaba `test_ollama_pvc_mounted_at_models_dir`, que nunca existió (auditoría de citas 2026-12-15).

#### Scenario: el PVC usa storageClass hostpath en valores locales

- **GIVEN** `values-local.yaml` con `ollama.persistence.storageClass: hostpath`
- **WHEN** se renderiza el PVC con `helm template`
- **THEN** el PVC tiene `spec.storageClassName: hostpath` y `spec.resources.requests.storage >= "2Gi"`
- _Verificacion:_ **no es un pytest — no hay test automatizado del chart.** `helm template mobeats-kb ./charts/mobeats-kb -f charts/mobeats-kb/values-local.yaml` renderiza el PVC con `storageClassName: hostpath` y
  `requests.storage: 8Gi`. Antes citaba `test_ollama_pvc_uses_hostpath_storageclass_local`, que nunca existió (auditoría de citas 2026-12-15).

---

### Requirement: configmap-backend-ollama

El ConfigMap del backend (`mobeats-kb-api-config` o equivalente en `templates/configmaps.yaml`) MUST incluir las keys de entorno `OLLAMA_BASE_URL` y `EMBEDDING_MODEL` cuando `ollama.enabled: true`. El valor de `OLLAMA_BASE_URL` MUST apuntar al Service in-cluster (`http://mobeats-kb-ollama:11434`) en local, y SHOULD ser sobrescribible via values para el swap AWS. Los Deployments `api` y `worker` MUST recibir estas variables de entorno desde el ConfigMap (misma cadena que `REDIS_URL`, `DATABASE_URL`, etc. en B1/B3).

#### Scenario: ConfigMap incluye OLLAMA_BASE_URL y EMBEDDING_MODEL

- **GIVEN** `ollama.enabled: true` y el chart renderizado con `values-local.yaml`
- **WHEN** se inspecciona el ConfigMap `mobeats-kb-api-config` (o el configmap del backend)
- **THEN** contiene la key `OLLAMA_BASE_URL` con valor `http://mobeats-kb-ollama:11434` y la key `EMBEDDING_MODEL` con valor `bge-m3`
- _Verificacion:_ **no es un pytest — no hay test automatizado del chart.** `helm template mobeats-kb ./charts/mobeats-kb -f charts/mobeats-kb/values-local.yaml` renderiza el ConfigMap `mobeats-kb-ollama-config` (el
  "equivalente" del THEN; `templates/configmaps.yaml`) con `OLLAMA_BASE_URL: http://mobeats-kb-ollama:11434`
  y `EMBEDDING_MODEL: bge-m3`. Antes citaba `test_configmap_contains_ollama_keys`, que nunca existió (auditoría de citas 2026-12-15).

#### Scenario: los Deployments api y worker leen OLLAMA_BASE_URL del ConfigMap

- **GIVEN** el chart renderizado con `values-local.yaml`
- **WHEN** se inspecciona `spec.template.spec.containers[0].envFrom` o `env` del Deployment `mobeats-kb-api` y del Deployment `mobeats-kb-worker`
- **THEN** ambos tienen una referencia al ConfigMap que contiene `OLLAMA_BASE_URL` (via `envFrom[].configMapRef.name` o `env[].valueFrom.configMapKeyRef`)
- _Verificacion:_ **no es un pytest — no hay test automatizado del chart.** `helm template mobeats-kb ./charts/mobeats-kb -f charts/mobeats-kb/values-local.yaml` renderiza `envFrom[].configMapRef.name: mobeats-kb-ollama-config`
  en el contenedor de `mobeats-kb-api` y en el de `mobeats-kb-worker`. Antes citaba `test_api_and_worker_deployments_consume_ollama_configmap`, que nunca existió (auditoría de citas 2026-12-15).
