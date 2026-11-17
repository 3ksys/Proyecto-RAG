# Spec: signoz-helm-deploy

> **Capability:** `signoz-helm-deploy`
> **Origen:** `openspec/changes/bloque-7-observabilidad/specs/signoz-helm-deploy/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-7-observabilidad`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing` (antes de los requirements)
>
> **Modificado por `query-latency-baseline`** (carril Chico, archivado el 2026-10-06). **Agrego 1**: `perfil-dev-exporta-directo-a-signoz-dev`.
> Delta de origen: `openspec/changes/archive/2026-10-06-query-latency-baseline/specs/signoz-helm-deploy/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-06-query-latency-baseline/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/query-latency-baseline/archive-report` (Engram).

| Campo | Valor |
|-------|-------|
| Capability | `signoz-helm-deploy` |
| Change | `bloque-7-observabilidad` |
| Fase roadmap | F0 (Gate F0) |
| Trazabilidad proposal | §F0 "SigNoz en Helm + OTel Collector + cableado OTLP"; AD-B7-6 (doble toggle), AD-B7-7 (OTEL_SERVICE_NAME inline), AD-B7-8 (rag comparte proceso con api); §Riesgos R1 (ClickHouse footprint), R7 (versiones pineadas, :latest PROHIBIDO) |
| Decisiones resueltas | AD-B7-6 (doble toggle: `otelCollector.enabled` liviano en minimal + `signoz.enabled` subchart completo solo full); AD-B7-7 (`OTEL_SERVICE_NAME` inline por workload, resto via `envFrom` del ConfigMap compartido); AD-B7-4 (OTLP gRPC :4317) |
| ADR relacionados | ADR-035 (deploy SigNoz/OTel Collector local — doble toggle, ClickHouse footprint, gRPC vs HTTP — a producir en F3); ADR-014 (prefijo `mobeats-kb-{rol}`) |
| Archivos afectados | `charts/mobeats-kb/Chart.yaml` (dependency SigNoz subchart, condition `signoz.enabled`); `charts/mobeats-kb/templates/otel-collector.yaml` (NUEVO — Deployment + Service del collector liviano); `charts/mobeats-kb/templates/configmaps.yaml` (bloque nuevo `mobeats-kb-otel-config`); `charts/mobeats-kb/templates/api-deployment.yaml` (envFrom + OTEL_SERVICE_NAME); `charts/mobeats-kb/templates/worker-deployment.yaml` (idem); `charts/mobeats-kb/templates/rag-deployment.yaml` (envFrom — hoy no tiene ninguno); `charts/mobeats-kb/values.yaml` (claves `observability.*`, `otelCollector.*`, `signoz.*`); `charts/mobeats-kb/values-local.yaml` (perfil full — todos ON); `charts/mobeats-kb/values-local-minimal.yaml` (perfil minimal — collector ON, signoz OFF); `charts/mobeats-kb/values-aws.yaml` (perfil AWS — otel ON, signoz OFF) |
| Depende de | B1 (cluster K8s local + chart `mobeats-kb` + cuatro subcharts existentes + perfiles de values — `values.yaml`, `values-local.yaml`, `values-local-minimal.yaml`, `values-aws.yaml`); convencion naming.md §1 (third-party mantienen su nombre: `signoz`, `otel-collector-contrib`); naming.md §2 (namespace `mobeats-kb-local`); naming.md prefijo `mobeats-kb-{rol}` para first-party |
| Habilita | F1 (`otel-bootstrap` — los deployments ya tienen `OTEL_EXPORTER_OTLP_ENDPOINT` via ConfigMap; el bootstrap en `api/telemetry.py` puede exportar al collector); F3 (Gate E2E — SigNoz UI alcanzable, traza distribuida visible) |
| Modo testing | **Strict TDD — helm lint + helm template** — no se levanta el cluster real en los tests; se valida el render de los manifiestos con `helm template` contra cada perfil de values y se asserta presencia/ausencia de recursos especificos. Gates verificables sin Docker Desktop |

---

## Nota de testing

Esta capability es infraestructura pura de Helm. Los tests son verificaciones de template rendering, NO de comportamiento de runtime:

- **`helm lint`** MUST pasar (exit 0) contra `values.yaml` solo (defaults) y contra cada perfil con `-f`.
- **`helm template`** MUST renderizar sin error para cada perfil y producir los recursos esperados.
- La presencia/ausencia de recursos SigNoz en cada perfil es la assercion central — equivale al RED/GREEN de TDD: el test dice "el perfil minimal NO debe tener recursos ClickHouse"; antes de implementar, el render falla o incluye recursos no deseados; despues de implementar, el toggle los excluye correctamente.
- Los tests de helm NO requieren cluster activo ni `helm install` — solo `helm lint` y `helm template` (herramientas locales).
- `:latest` en cualquier imagen es un fallo de convencion — el test de lint/template debe complementarse con una revision manual del tag (o un grep del output de `helm template`).

Runner:
```
helm lint charts/mobeats-kb/
helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml
helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml
helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-aws.yaml
helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml
helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml
```

---

## Requirements

### Requirement: signoz-subchart-en-chart-yaml-con-version-pineada

`Chart.yaml` MUST declarar `signoz` como quinta `dependency` siguiendo el patron EXACTO
de los cuatro subcharts existentes (`cloudnative-pg`, `opensearch`, `valkey`, `minio`):
campo `condition: signoz.enabled`, repositorio `https://charts.signoz.io`, version pineada
en formato `~X.Y.Z` (SIN usar `latest` ni omitir el campo version — R7).
MUST NOT usar `repository: ""` (subchart local) — SigNoz es un subchart externo con
repositorio oficial. El campo `condition` MUST referenciar exactamente la clave
`signoz.enabled` (que `values.yaml` define como `false` por defecto — fail-safe).
La version del subchart MUST estar pineada al momento de implementar F0; el placeholder
`~0.50.x` es PROVISIONAL — DEBE reemplazarse por la version estable real verificada
en F0 con `helm repo add signoz https://charts.signoz.io && helm search repo signoz/signoz`
antes de commitear (las versiones reales del repo en 2026 rondan ~0.67 / ~0.126 — R7).

#### Scenario: Chart.yaml declara la dependencia signoz con condition y version pineada

- **GIVEN** `Chart.yaml` del chart `mobeats-kb`
- **WHEN** se parsea el campo `dependencies`
- **THEN** existe una entrada con `name: signoz`, `repository: https://charts.signoz.io`,
  `condition: signoz.enabled`, y un campo `version` no vacio y sin el string `latest`
- _Verificacion_: `helm dependency list charts/mobeats-kb/` muestra `signoz` con version pineada;
  `grep -E "version.*latest" Chart.yaml` devuelve vacio (sin coincidencias)

#### Scenario: signoz.enabled false en values.yaml por defecto impide desplegar el subchart

- **GIVEN** `values.yaml` con `signoz.enabled: false` (default fail-safe)
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/` (sin `-f`)
- **THEN** el output NO contiene ningun recurso con `app.kubernetes.io/name: signoz`
  ni el string `clickhouse` (case-insensitive) en los nombres de recursos
- _Verificacion_: `helm template ... | grep -i clickhouse` devuelve vacio

---

### Requirement: otel-collector-deployment-gated-por-toggle

`templates/otel-collector.yaml` (NUEVO) MUST definir un `Deployment` y un `Service`
del OTel Collector standalone, envueltos en `{{- if .Values.otelCollector.enabled }}`.
El `Deployment` MUST usar la imagen `otel/opentelemetry-collector-contrib` con tag
pineado definido en `values.yaml` bajo `otelCollector.image.tag` (MUST NOT hardcodear
`:latest` ni omitir el tag — R7). Los limites de recursos MUST provenir de
`otelCollector.resources` (requests/limits de memory y cpu definidos en `values.yaml`).
El `Service` MUST exponer el puerto OTLP gRPC `4317` (AD-B7-4).
El nombre del `Deployment` y `Service` MUST seguir el patron de naming first-party:
`mobeats-kb-otel-collector` (prefijo `mobeats-kb-`, sufijo descriptivo — ADR-014).
El namespace MUST ser `{{ .Values.global.namespace | default "mobeats-kb-local" }}`
(igual que los otros recursos del chart).

#### Scenario: perfil full renderiza el Deployment del collector con imagen pineada

- **GIVEN** `values-local.yaml` con `otelCollector.enabled: true` y `otelCollector.image.tag: "0.110.0"` (o el tag pineado vigente)
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml`
- **THEN** el output contiene un `kind: Deployment` con `metadata.name: mobeats-kb-otel-collector`
- **AND** la imagen del contenedor incluye `otel/opentelemetry-collector-contrib:` seguido de un tag que NO es `latest`
- **AND** el `Service` expone el `port: 4317` con `name: otlp-grpc`
- _Verificacion_: `helm template ... -f values-local.yaml | grep -A5 "mobeats-kb-otel-collector"`

#### Scenario: perfil minimal renderiza el collector (pero no SigNoz)

- **GIVEN** `values-local-minimal.yaml` con `otelCollector.enabled: true` y `signoz.enabled: false`
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml`
- **THEN** el output contiene `kind: Deployment` con nombre `mobeats-kb-otel-collector`
- **AND** el output NO contiene ningun recurso con `app.kubernetes.io/name: signoz`
  ni string `clickhouse` en metadata.name (resources de ClickHouse ausentes)
- _Verificacion_: dos greps sobre el output — uno positivo (collector presente) y uno negativo (signoz/clickhouse ausentes)

#### Scenario: defaults (sin -f) no renderiza el collector

- **GIVEN** `values.yaml` con `otelCollector.enabled: false` (default)
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/` (sin `-f`)
- **THEN** el output NO contiene `mobeats-kb-otel-collector`
- _Verificacion_: `helm template ... | grep "mobeats-kb-otel-collector"` devuelve vacio

---

### Requirement: configmap-mobeats-kb-otel-config

`templates/configmaps.yaml` MUST contener un bloque nuevo que define el `ConfigMap`
`mobeats-kb-otel-config`, siguiendo el patron IDENTICO a `mobeats-kb-ollama-config`
(mismo formato, mismas labels via `include "mobeats-kb.labels"`).
El ConfigMap MUST definir exactamente estas tres claves en `data`:
- `OTEL_ENABLED`: interpolado desde `{{ .Values.observability.enabled | default false | quote }}`
- `OTEL_EXPORTER_OTLP_ENDPOINT`: interpolado desde `{{ .Values.observability.otlpEndpoint | default "http://mobeats-kb-otel-collector:4317" | quote }}` (AD-B7-4)
- `OTEL_RESOURCE_ATTRIBUTES`: `"deployment.environment={{ .Values.global.env | default "local" }}"` (resource attr estandar OTel)

MUST NOT incluir `OTEL_SERVICE_NAME` en este ConfigMap — ese valor difiere por
deployment y DEBE ir como `env:` inline en cada deployment (AD-B7-7).
El namespace del ConfigMap MUST ser `{{ .Values.global.namespace | default "mobeats-kb-local" }}`.
El ConfigMap MUST renderizarse siempre (no gateado por toggle) — su valor `OTEL_ENABLED`
controla si el backend hace bootstrap o no; el ConfigMap existe aunque OTel este apagado.

#### Scenario: ConfigMap mobeats-kb-otel-config renderiza con las tres claves esperadas

- **GIVEN** `values.yaml` defaults (`observability.enabled: false`, `observability.otlpEndpoint: "http://mobeats-kb-otel-collector:4317"`, `global.env: "local"`)
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/`
- **THEN** el output contiene `kind: ConfigMap` con `metadata.name: mobeats-kb-otel-config`
- **AND** `data.OTEL_ENABLED: "false"`
- **AND** `data.OTEL_EXPORTER_OTLP_ENDPOINT: "http://mobeats-kb-otel-collector:4317"`
- **AND** `data.OTEL_RESOURCE_ATTRIBUTES: "deployment.environment=local"`
- **AND** `data` NO contiene la clave `OTEL_SERVICE_NAME`
- _Verificacion_: `helm template ... | grep -A15 "mobeats-kb-otel-config"`

#### Scenario: ConfigMap renderiza con otlpEndpoint custom en perfil full

- **GIVEN** `values-local.yaml` con `observability.enabled: true` y `observability.otlpEndpoint: "http://mobeats-kb-otel-collector:4317"`
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml`
- **THEN** `data.OTEL_ENABLED: "true"`
- **AND** `data.OTEL_EXPORTER_OTLP_ENDPOINT: "http://mobeats-kb-otel-collector:4317"`
- _Verificacion_: grep sobre el output del template con perfil full

#### Scenario: ConfigMap esta presente incluso cuando OTel esta desactivado

- **GIVEN** `values.yaml` con `observability.enabled: false`
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/`
- **THEN** el output CONTIENE `kind: ConfigMap` con `metadata.name: mobeats-kb-otel-config`
  (no gateado — el ConfigMap existe siempre, solo cambia el valor de `OTEL_ENABLED`)
- _Verificacion_: `helm template ... | grep "mobeats-kb-otel-config"` devuelve una coincidencia

---

### Requirement: envfrom-y-otel-service-name-en-tres-deployments

Los tres deployments (`api-deployment.yaml`, `worker-deployment.yaml`, `rag-deployment.yaml`)
MUST montar el ConfigMap `mobeats-kb-otel-config` via `envFrom.configMapRef` (igual que
`mobeats-kb-ollama-config`). Cada deployment MUST inyectar `OTEL_SERVICE_NAME` como
variable de entorno `env:` inline (NO en el ConfigMap — AD-B7-7) con los valores:
- `api-deployment.yaml`: `OTEL_SERVICE_NAME: "mobeats-kb-api"`
- `worker-deployment.yaml`: `OTEL_SERVICE_NAME: "mobeats-kb-worker"`
- `rag-deployment.yaml`: `OTEL_SERVICE_NAME: "mobeats-kb-rag"`

El deployment `rag-deployment.yaml` MUST recibir el bloque `envFrom` en este pass
(hoy NO tiene ningun `envFrom`); MUST montar tanto `mobeats-kb-ollama-config` como
`mobeats-kb-otel-config`. Nota W5: el entrypoint de `rag-deployment` (`command: ["uv","run",
"python","-m","mobeats_kb.rag"]`) NO tiene un `__main__.py` funcional hoy — el pod esta
en CrashLoopBackOff (stub no funcional). El codigo RAG corre DENTRO del proceso api.
El `OTEL_SERVICE_NAME: "mobeats-kb-rag"` en este deployment es COSMETICO hasta que
exista un entrypoint real; el wiring se agrega por consistencia (AD-B7-8) y preparacion
para cuando sea pod standalone.
Ningun deployment MUST tener `OTEL_SERVICE_NAME` hardcodeado en el ConfigMap
`mobeats-kb-otel-config` (se verifica en el requirement anterior).

#### Scenario: api-deployment renderiza envFrom con otel-config y OTEL_SERVICE_NAME inline

- **GIVEN** `values.yaml` defaults (o cualquier perfil)
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/` (o con `-f`)
- **THEN** el `Deployment` con `metadata.name` que incluye `-api` contiene en `spec.template.spec.containers[0].envFrom` una entrada `configMapRef.name: mobeats-kb-otel-config`
- **AND** `spec.template.spec.containers[0].env` contiene un item con `name: OTEL_SERVICE_NAME` y `value: "mobeats-kb-api"`
- _Verificacion_: `helm template ... | grep -A30 "mobeats-kb-api"` — buscar `mobeats-kb-otel-config` y `OTEL_SERVICE_NAME`

#### Scenario: worker-deployment renderiza envFrom con otel-config y OTEL_SERVICE_NAME inline

- **GIVEN** `values.yaml` defaults
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/`
- **THEN** el `Deployment` del worker contiene `configMapRef.name: mobeats-kb-otel-config` en `envFrom`
- **AND** contiene `name: OTEL_SERVICE_NAME`, `value: "mobeats-kb-worker"` en `env`
- _Verificacion_: `helm template ... | grep -A30 "mobeats-kb-worker"`

#### Scenario: rag-deployment ahora tiene envFrom (antes ausente)

- **GIVEN** `values.yaml` defaults
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/`
- **THEN** el `Deployment` del rag contiene en `envFrom` tanto `mobeats-kb-ollama-config`
  como `mobeats-kb-otel-config`
- **AND** contiene `name: OTEL_SERVICE_NAME`, `value: "mobeats-kb-rag"` en `env`
- _Verificacion_: `helm template ... | grep -A40 "mobeats-kb-rag"` — presencia de ambos configMapRef

---

### Requirement: values-yaml-claves-nuevas-con-defaults-fail-safe

`values.yaml` MUST declarar las siguientes claves nuevas con defaults fail-safe
(todo OFF — la app funciona identica sin OTel si no se sobreescribe con `-f`):

```yaml
observability:
  enabled: false
  otlpEndpoint: "http://mobeats-kb-otel-collector:4317"

otelCollector:
  enabled: false
  image:
    repository: otel/opentelemetry-collector-contrib
    tag: "0.110.0"        # PIN — :latest PROHIBIDO. Confirmar version al implementar F0.
    pullPolicy: IfNotPresent
  resources:
    requests:
      memory: "128Mi"
      cpu: "50m"
    limits:
      memory: "256Mi"
      cpu: "200m"

signoz:
  enabled: false
```

MUST NOT omitir ninguna de estas claves — si alguna falta, `helm template` con algun
perfil dara nil-pointer o error de template. El campo `otelCollector.image.tag`
MUST ser un string pineado (no `latest`, no vacio). La seccion `signoz:` con solo
`enabled: false` es suficiente para el gating del subchart; las claves de configuracion
de SigNoz (ClickHouse storage, query-service replicas) se sobreescriben en `values-local.yaml`.

> **W7 — version SigNoz PROVISIONAL**: el placeholder `~0.50.x` para el subchart SigNoz
> casi seguro NO resuelve (versiones reales del repo `charts.signoz.io` rondan ~0.67 / ~0.126
> en 2026). En F0, ANTES de commitear: `helm repo add signoz https://charts.signoz.io &&
> helm search repo signoz/signoz` para elegir la version estable real y reemplazar el placeholder.

> **W8 — RAM del collector**: el limite de `256Mi` del collector es ADITIVO sobre el budget
> de `~2Gi` de los cuatro data-services existentes (total ~2.3Gi), dentro de la asignacion
> de 8GB de Docker Desktop. NO esta dentro del techo de 2Gi — es adicional.

#### Scenario: helm lint pasa con values.yaml solo (defaults, sin -f)

- **GIVEN** `values.yaml` con las nuevas claves `observability.*`, `otelCollector.*`, `signoz.*`
- **WHEN** `helm lint charts/mobeats-kb/`
- **THEN** exit code 0, sin errores ni warnings de campos nil o templates no resueltos
- _Verificacion_: `helm lint charts/mobeats-kb/` → `0 chart(s) failed`

#### Scenario: helm lint pasa con cada uno de los tres perfiles adicionales

- **GIVEN** `values-local.yaml`, `values-local-minimal.yaml`, `values-aws.yaml` con sus respectivos overrides
- **WHEN** `helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml`
  Y `helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml`
  Y `helm lint charts/mobeats-kb/ -f charts/mobeats-kb/values-aws.yaml`
- **THEN** los tres comandos devuelven exit code 0
- _Verificacion_: tres invocaciones de `helm lint` — todas con `0 chart(s) failed`

#### Scenario: otelCollector.image.tag no es latest en values.yaml

- **GIVEN** `values.yaml`
- **WHEN** se lee el campo `otelCollector.image.tag`
- **THEN** el valor es un string no vacio y NO igual a `"latest"`
- _Verificacion_: `grep "tag:" charts/mobeats-kb/values.yaml` — el valor no es `latest`

---

### Requirement: doble-toggle-por-perfil-correcto

Los tres perfiles de values MUST implementar el doble toggle correctamente segun la
tabla de la propuesta (design §5.5, AD-B7-6):

| Perfil | `observability.enabled` | `otelCollector.enabled` | `signoz.enabled` | Razon |
|--------|-------------------------|--------------------------|-------------------|-------|
| `values-local.yaml` (full) | true | true | true | ≥16 GB: stack completo |
| `values-local-minimal.yaml` | false (o true para dev) | true | **false** | budget 2 Gi: collector liviano SI, ClickHouse NO |
| `values-aws.yaml` | true | true | false | SigNoz Cloud/CloudWatch en B8 |

`values-local-minimal.yaml` MUST mantener el stub `signoz.enabled: false` ya presente
(linea 208 aprox) y agregar los bloques `observability.*` y `otelCollector.*`.
`values-local.yaml` MUST agregar el bloque completo con todos los toggles ON y la
configuracion de SigNoz (limites de ClickHouse agresivos para desarrollo local).
Ningun perfil MUST omitir la clave `signoz.enabled` — si la clave no existe, el subchart
se despliega por defecto (condition falla silenciosamente cuando la clave no existe en
Helm). El `values-aws.yaml` MUST tener `signoz.enabled: false` explicitamente (B8 usa
SigNoz Cloud, el collector exporta a un endpoint externo).

#### Scenario: perfil full renderiza SigNoz subchart Y collector

- **GIVEN** `values-local.yaml` con `signoz.enabled: true` y `otelCollector.enabled: true`
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml`
- **THEN** el output contiene recursos del subchart SigNoz (presencia de `app.kubernetes.io/name: signoz` o `signoz` en metadata)
- **AND** el output contiene `kind: Deployment` con `metadata.name: mobeats-kb-otel-collector`
- _Verificacion_: dos greps positivos sobre el output del template full

#### Scenario: perfil minimal renderiza collector pero NO SigNoz

- **GIVEN** `values-local-minimal.yaml` con `otelCollector.enabled: true` y `signoz.enabled: false`
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local-minimal.yaml`
- **THEN** el output contiene `mobeats-kb-otel-collector`
- **AND** el output NO contiene recursos con label `app.kubernetes.io/name: signoz`
  ni string `ClickHouseInstallation` ni `clickhouse` en `metadata.name`
- _Verificacion_: un grep positivo (collector) y dos greps negativos (signoz/clickhouse)

#### Scenario: perfil aws renderiza collector pero NO SigNoz

- **GIVEN** `values-aws.yaml` con `otelCollector.enabled: true` y `signoz.enabled: false`
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-aws.yaml`
- **THEN** el output contiene `mobeats-kb-otel-collector`
- **AND** el output NO contiene recursos SigNoz
- _Verificacion_: grep positivo (collector) y grep negativo (signoz)

> **DESVIACIÓN CONOCIDA (registrada al archivar):** el perfil full ya NO cumple la tabla de
> arriba. `charts/mobeats-kb/values-local.yaml` tiene `observability.enabled: false` y
> `charts/mobeats-kb/values-local.yaml` tiene `otelCollector.enabled: false`, mientras la tabla
> exige `true` en ambos para `values-local.yaml` (full). `values-local.yaml` sí mantiene
> `signoz.enabled: true`. El perfil de demo local apaga ambos toggles deliberadamente, para
> aliviar RAM.
>
> **Motivo corregido al archivar `query-latency-baseline` (2026-10-06).** Esta nota y el
> comentario de `values-local.yaml` atribuian el apagado a que, sin collector, el exporter OTLP
> del api reintentaba contra un Service inexistente (`mobeats-kb-otel-collector:4317`) y
> degradaba el pod hasta CrashLoop. Ese mecanismo quedo **refutado**: el SDK conecta el canal
> gRPC en forma perezosa, el `BatchSpanProcessor` exporta desde un hilo propio y descarta spans
> al llenarse la cola, y cada export esta acotado por un timeout explicito de 10 s
> (`otel-bootstrap §export-otlp-inalcanzable-no-degrada-la-api`, fijado por
> `test_span_emission_does_not_block_with_unreachable_otlp_endpoint` y
> `test_post_query_answers_normally_with_unreachable_otlp_endpoint`). La inestabilidad de esa
> noche tuvo como causa raiz un cluster Docker Desktop degradado, con un Valkey zombie que si
> colgaba el arranque (Engram `local-k8s/stack-up-debugging`, #685).
>
> Los otros dos perfiles SÍ cumplen la tabla: `charts/mobeats-kb/values-local-minimal.yaml:213`
> (`observability.enabled: false`, admitido por la tabla como "false (o true para dev)"), `:218`
> (`otelCollector.enabled: true`), `:233` (`signoz.enabled: false`); y
> `charts/mobeats-kb/values-aws.yaml:127` (`observability.enabled: true`), `:131`
> (`otelCollector.enabled: true`), `:146` (`signoz.enabled: false`).
>
> PENDIENTE DE DECISIÓN: enmendar el requirement para admitir el perfil de demo local, o restaurar
> `values-local.yaml` a los valores que la tabla exige. El requirement se copió verbatim, sin
> modificar.

---

### Requirement: imagenes-siempre-pineadas-never-latest

Toda imagen de contenedor definida en el chart de `mobeats-kb` MUST tener su tag
explicitamente pineado a una version especifica. Esta regla aplica a:
- `otelCollector.image.tag` en `values.yaml` (nuevo en B7)
- El subchart SigNoz `version:` en `Chart.yaml` (nueva dependencia en B7)

La convencion es pre-existente en el chart (los cuatro subcharts existentes usan
versiones pineadas); B7 MUST mantenerla. `:latest` esta PROHIBIDO por convencion
del chart (R7). El tag de la imagen del collector y la version del subchart SigNoz
son PLACEHOLDERS en este spec (`"0.110.0"` y `"~0.50.x"` respectivamente) — DEBEN
verificarse y reemplazarse por las versiones estables vigentes al ejecutar F0
(`helm repo add signoz https://charts.signoz.io && helm search repo signoz/signoz`,
`docker hub otel/opentelemetry-collector-contrib`). El `~0.50.x` de SigNoz es provisional
— las versiones reales del repo en 2026 rondan ~0.67 / ~0.126 (W7).

#### Scenario: ninguna imagen en el output de helm template usa tag latest

- **GIVEN** cualquier perfil de values
- **WHEN** `helm template mobeats-kb charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml`
- **THEN** el output completo no contiene el string `:latest` en ninguna referencia de imagen
- _Verificacion_: `helm template ... | grep ":latest"` devuelve vacio (exit 1 / sin output)

#### Scenario: version del subchart signoz en Chart.yaml es un semver pineado

- **GIVEN** `Chart.yaml` con la dependencia `signoz`
- **WHEN** se lee el campo `version` de esa dependencia
- **THEN** el valor no esta vacio, no contiene `latest`, y es un semver valido
  (formato `~X.Y.Z` o `X.Y.Z`)
- _Verificacion_: `helm dependency list charts/mobeats-kb/` muestra la version pineada;
  validacion manual del semver

> **DESVIACIÓN CONOCIDA (registrada al archivar):** la regla `never latest` se cumple (el tag sigue
> pineado), pero el pin ya no resuelve. `charts/mobeats-kb/values.yaml` (bloque `otelCollector.image`) fija
> `repository: otel/opentelemetry-collector-contrib` con `tag: "0.115.0"` (Docker Hub); el mismo par
> repository/tag se repite en `values-local.yaml`, `values-local-minimal.yaml` y
> `values-aws.yaml:133-134`.
>
> `docs/architecture/estado-actual.md:569` registra que la imagen del collector migró a **GHCR** y
> que Docker Hub devuelve `ErrImagePull`, y que OTel quedó apagado en todos los entornos por ese
> motivo; `docs/architecture/estado-actual.md:246` lo repite en la tabla de servicios, donde el
> OTel Collector figura como OFF por la migración de la imagen a GHCR.
>
> ALCANCE DE LA VERIFICACIÓN: la divergencia se confirmó contra la evidencia del repositorio (los
> cuatro archivos de values + el documento de estado). NO se validó por red contra el registry al
> archivar, de modo que la resolución real del tag queda sin comprobar aquí.
>
> PENDIENTE DE DECISIÓN: repuntar los cuatro perfiles al repositorio GHCR con un tag verificado, o
> enmendar el requirement para fijar también el registry además del tag. El requirement se copió
> verbatim, sin modificar.

---

### Requirement: perfil-dev-exporta-directo-a-signoz-dev

`charts/mobeats-kb/values-dev.yaml` MUST exportar las trazas **y los logs** **directo** a la
instancia SigNoz de la empresa, sin collector in-cluster, por el mismo endpoint OTLP:

| Clave | Valor |
|---|---|
| `observability.enabled` | `true` |
| `observability.otlpEndpoint` | `"http://signoz-dev.mobeats.io:4317"` (OTLP gRPC, sin TLS, sin ingestion key) |
| `otelCollector.enabled` | `false` |
| `signoz.enabled` | `false` |

El comentario que precede al bloque MUST explicar el motivo vigente (export directo a SigNoz de la
empresa; el collector no hace falta) y MUST NOT seguir afirmando que no hay backend OTLP externo.
El `OTEL_SERVICE_NAME` del api MUST seguir siendo `mobeats-kb-api`; ningún perfil MUST usar el
`service.name` de servicios de otros equipos. Los demás perfiles MUST NOT cambiar.

(Previously: el perfil exportaba solo "las trazas"; los logs no salían del pod.)

#### Scenario: el perfil dev renderiza el endpoint de signoz-dev y OTel encendido

- **GIVEN** `values-dev.yaml`
- **WHEN** se lee el perfil (o se renderiza con `helm template ... -f values-dev.yaml`)
- **THEN** `observability.enabled` es `true` y `observability.otlpEndpoint` es `"http://signoz-dev.mobeats.io:4317"`
- **AND** el ConfigMap `mobeats-kb-otel-config` lleva `OTEL_ENABLED: "true"` y ese endpoint
- _Verificación pytest:_ `test_values_dev_exports_directly_to_signoz_dev` (`tests/unit/test_values_dev_observability.py`, lee el YAML)

#### Scenario: el perfil dev no despliega collector ni SigNoz

- **GIVEN** `values-dev.yaml`
- **WHEN** se lee el perfil
- **THEN** `otelCollector.enabled` y `signoz.enabled` son `false`
- _Verificación pytest:_ `test_values_dev_does_not_deploy_collector_or_signoz`

#### Scenario: el api conserva su service.name

- **GIVEN** `templates/api-deployment.yaml`
- **WHEN** se renderiza con cualquier perfil
- **THEN** `OTEL_SERVICE_NAME` vale `"mobeats-kb-api"`
- _Verificación pytest:_ `test_values_dev_exports_directly_to_signoz_dev` (aserción adicional sobre el template, por texto)

#### Scenario: el comentario del perfil dev nombra trazas y logs

- **GIVEN** el comentario que precede al bloque de observabilidad de `values-dev.yaml`
- **WHEN** se lee
- **THEN** menciona que se exportan trazas y logs
- _Verificación pytest:_ `test_values_dev_observability_comment_names_traces_and_logs` (mismo archivo)

---

### Requirement: el-collector-tiene-pipeline-de-logs

Cuando el collector se renderiza, su configuración MUST tener un pipeline `logs` con el mismo
receptor `otlp`, los mismos procesadores (`memory_limiter`, `batch`) y los mismos exportadores que
el pipeline `traces` del mismo perfil: `[otlp, debug]` con SigNoz in-cluster, `[debug]` sin él. MUST
NOT agregarse un exporter `otlp` que apunte al propio collector (loop de feedback ya documentado en
el template).

#### Scenario: en la rama signoz.enabled los logs van a SigNoz

- **GIVEN** un perfil con `signoz.enabled: true` (`values-local.yaml`) y el collector habilitado
  (`--set otelCollector.enabled=true`; ese perfil se entrega con `otelCollector.enabled: false` y,
  tal cual, no renderiza collector)
- **WHEN** se renderiza el ConfigMap del collector
- **THEN** existe `service.pipelines.logs` con `receivers: [otlp]` y `exporters: [otlp, debug]`, igual que `traces`
- _Verificación pytest:_ `test_otel_collector_logs_pipeline_mirrors_traces_per_profile` (`tests/unit/test_otel_collector_logs_pipeline.py`, parametrizado por perfil; el caso `values-local.yaml` resuelve la rama `signoz.enabled` del bloque de configuración del template, que es lo que se renderiza con el collector habilitado)

#### Scenario: sin SigNoz los logs van solo a debug

- **GIVEN** `values-aws.yaml`
- **WHEN** se renderiza el ConfigMap del collector
- **THEN** `service.pipelines.logs.exporters` es `[debug]`, igual que `traces`
- _Verificación pytest:_ `test_otel_collector_logs_pipeline_mirrors_traces_per_profile` (misma parametrización)

---

> **Diferido (NO en esta capability):**
>
> - **Configuracion del pipeline del OTel Collector** (receivers/processors/exporters en el ConfigMap
>   del collector), SALVO el pipeline `logs`, que exige `el-collector-tiene-pipeline-de-logs`: los detalles del `config.yaml` del collector (que receiver OTLP habilitar,
>   a donde exportar — SigNoz in-cluster vs SigNoz Cloud) son parte de la implementacion de
>   `templates/otel-collector.yaml`. Esta spec define el WHAT (el collector existe, tiene tag pineado,
>   expone :4317, entra en minimal); el HOW (config.yaml del collector) se elabora en el design
>   §5.2 y se implementa en las tasks de F0.
>
> - **Configuracion de ClickHouse en SigNoz** (storage class, replicas, limites de memoria): los
>   values del subchart SigNoz para ajustar ClickHouse al entorno local (single-shard, sin replica,
>   limites agresivos) van en `values-local.yaml` bajo la clave `signoz:`. Esta spec no los define
>   en detalle — el design §5.1 documenta el approach; las tasks de F0 confirman los valores al
>   implementar.
>
> - **SigNoz UI alcanzable (port-forward)**: el Gate F0 del proposal incluye verificar que la UI
>   de SigNoz sea alcanzable via port-forward. Esta verificacion es de runtime (requiere cluster
>   activo y `helm install`), no de template rendering. Esta spec no incluye un scenario para ello;
>   se verifica manualmente como parte del gate F0.
>
> - **Receiver OTLP activo en el log del collector**: idem — verificacion de runtime. Esta spec
>   cubre solo el template rendering; la activacion real del receiver se verifica en F0 gate.
>
> - **B7.4 (OTel frontend)** y **B7.5 (dashboards + alertas)**: diferidos en el proposal.
>   No afectan esta capability.
