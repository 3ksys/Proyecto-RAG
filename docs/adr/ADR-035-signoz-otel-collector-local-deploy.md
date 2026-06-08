# ADR-035 — Deploy local de SigNoz (subchart) + OTel Collector standalone con doble toggle

| Campo | Valor |
|-------|-------|
| ID | ADR-035 |
| Fecha | 2026-06-08 |
| Autores | Equipo Mobeats |

## Estado: Aceptada

## Contexto

El Bloque 7 (observabilidad, fase F0 — B7.1) tiene que desplegar el backend de APM en el cluster local y cablear las env vars OTLP hacia los workloads, sin romper el presupuesto de RAM del entorno de desarrollo. El problema central es de **footprint**: el stack SigNoz completo arrastra ClickHouse, que pesa ~2-4 Gi. El perfil `minimal` (uso día a día) corre con un presupuesto de ~2 Gi para los cuatro data-services dentro de los 8 GB que Docker Desktop tiene asignados — ClickHouse no entra ahí. Pero apagar SigNoz por completo dejaría sin observabilidad incluso al desarrollo que sí quiere ver trazas localmente.

A la vez, el chart umbrella `mobeats-kb` tiene una convención dura ya establecida en bloques previos (ADR-011 / ADR-016 / ADR-018): **`:latest` está PROHIBIDO** en imágenes y los subcharts se declaran como `dependency` oficial con `condition:` para gating, replicando el patrón de los cuatro subcharts existentes (`cloudnative-pg`, `opensearch`, `valkey`, `minio`). B7 F0 tiene que entregar el deploy respetando esas reglas y dejando un camino limpio hacia B8 (export a SigNoz Cloud / CloudWatch en AWS), donde SigNoz in-cluster NO se despliega.

La decisión de transporte (gRPC vs HTTP) y de granularidad de toggles ya venía resuelta en el planning (proposal AD-B7-4 y AD-B7-6, design §5). Este ADR documenta lo que **efectivamente se construyó y commiteó**, no el plan.

## Decisión

### Doble toggle: pieza pesada off, pieza liviana funcional

Se separó la observabilidad en **dos toggles independientes** en Helm, replicando el modelo Keycloak (la pieza pesada se apaga en minimal, la pieza liviana sigue funcionando):

- **`signoz.enabled`** — stack SigNoz completo (ClickHouse + query-service + frontend) como **subchart oficial**. Solo viable en el perfil **full** (≥16 GB Docker Desktop) por el footprint de ClickHouse (~2-4 Gi).
- **`otelCollector.enabled`** — OTel Collector standalone liviano. Es **aditivo ~256 Mi** sobre los ~2 Gi de los data-services (suma ~2.3 Gi total), dentro de los 8 GB de Docker Desktop. Por eso entra **incluso en el perfil minimal**.

### SigNoz como subchart oficial pineado

En `charts/mobeats-kb/Chart.yaml` se agregó la quinta `dependency`, con el mismo patrón que las cuatro existentes — repo oficial, `condition:` para gating, versión **PINEADA** (verificada el 2026-06-08, R7):

```yaml
- name: signoz
  repository: https://charts.signoz.io
  version: "0.127.1"
  condition: signoz.enabled
```

`Chart.lock` y los `.tgz` descargados (`charts/mobeats-kb/charts/`) están **gitignored** (`.gitignore`: `charts/*/charts/` y `charts/*/Chart.lock`). El artefacto se reconstruye localmente con `helm dependency build` antes de cada `helm template` / `helm upgrade` — no se commitea el tarball del subchart.

### OTel Collector standalone como template first-party

El collector es un template **first-party** nuevo (`charts/mobeats-kb/templates/otel-collector.yaml`, patrón Keycloak/Ollama): un `ConfigMap` con la config del pipeline, un `Deployment` y un `Service` `ClusterIP`, todo gated por `{{- if .Values.otelCollector.enabled }}`. Recursos: nombre `mobeats-kb-otel-collector` (ADR-014, prefijo first-party `mobeats-kb-<rol>`).

- **Imagen PINEADA**: `otel/opentelemetry-collector-contrib:0.115.0` (`:latest` PROHIBIDO — R7). El único `:latest` que sobrevive en todo el chart es el `busybox` del subchart third-party de OpenSearch, fuera de nuestro control.
- **Receiver OTLP gRPC :4317** (AD-B7-4) como puerto principal (`name: otlp-grpc`), más OTLP HTTP :4318 y health :13133. gRPC es el transporte por defecto/recomendado de OTel y el collector lo expone nativamente.
- **Exporter condicional al toggle SigNoz**:
  - Con `signoz.enabled` → exporta vía OTLP al Service que genera el subchart, `mobeats-kb-signoz-otel-collector:4317` (`tls.insecure: true`, in-cluster), más el exporter `debug`. Pipeline `traces`: `exporters: [otlp, debug]`.
  - Con SigNoz OFF (minimal / AWS) → **solo `debug`** (`exporters: [debug]`). NO hay un `otlp` self-looping al propio :4317 del collector — un borrador previo tenía ese loop de feedback amplificante y se eliminó. B8 cablea el exporter externo real (SigNoz Cloud / CloudWatch).

### Cableado OTLP hacia los workloads

ConfigMap `mobeats-kb-otel-config` en `templates/configmaps.yaml`, montado vía `envFrom.configMapRef` (patrón `mobeats-kb-ollama-config`). NO está gated por toggle — siempre presente; el short-circuit del backend lo gobierna `OTEL_ENABLED`. Tres claves COMUNES a `api`/`worker`/`rag`:

- `OTEL_ENABLED` (de `observability.enabled`)
- `OTEL_EXPORTER_OTLP_ENDPOINT` (de `observability.otlpEndpoint`, default `http://mobeats-kb-otel-collector:4317`)
- `OTEL_RESOURCE_ATTRIBUTES` (`deployment.environment=<global.env>`)

`OTEL_SERVICE_NAME` NO va en el ConfigMap: difiere por deployment, así que se inyecta como `env:` inline por workload (`mobeats-kb-api` / `-worker` / `-rag`, AD-B7-7).

### Matriz de los 4 perfiles

| Perfil | `observability.enabled` | `otelCollector.enabled` | `signoz.enabled` | Racional |
|--------|-------------------------|--------------------------|-------------------|----------|
| `values.yaml` (defaults) | false | false | false | fail-safe; `helm lint` sin `-f` no nil-pointea |
| `values-local.yaml` (full) | true | true | true | ≥16 GB: stack completo |
| `values-local-minimal.yaml` | false (on para B7 dev) | true | **false** | collector ~256 Mi aditivo entra; ClickHouse no (R1) |
| `values-aws.yaml` | true | true | false | SigNoz Cloud / CloudWatch en B8 — el collector exporta afuera |

## Consecuencias

- **El collector DEBE declarar la extensión `health_check` o entra en CrashLoopBackOff.** Las probes liveness/readiness pegan a `:13133` (`httpGet path: /`), pero ese puerto **no se sirve por defecto**: hay que declarar `extensions.health_check.endpoint: 0.0.0.0:13133` Y registrarla en `service.extensions: [health_check]`. Sin ambas, las probes reciben connection-refused, el pod nunca llega a `Ready` y termina en CrashLoopBackOff. Lo cazó el panel adversarial de F0 (judgment day); la config commiteada ya lo incluye y el comentario en el template lo documenta como trampa conocida.
- **Minimal y AWS ven solo el exporter `debug`**: con SigNoz OFF las trazas se loguean al stdout del collector (`verbosity: normal`), útil para troubleshooting local pero sin persistencia ni UI. Para ver trazas en SigNoz hay que correr el perfil `full`. El exporter externo real lo cablea B8.
- **El subchart no se commitea**: cualquiera que clone el repo necesita correr `helm dependency build` (con `helm repo add signoz https://charts.signoz.io`) antes de templar/instalar, porque `Chart.lock` y el `.tgz` están gitignored. A cambio, el repo no carga binarios pesados ni queda atado a un lock que se desincroniza.
- **Cambiar el endpoint OTLP no requiere re-deploy de código**: se ajusta `observability.otlpEndpoint` en values → `OTEL_EXPORTER_OTLP_ENDPOINT` en el ConfigMap. Los workloads lo leen del entorno (los pods se reinician en el `helm upgrade`, pero no hay rebuild de imagen).
- **Presupuesto de memoria del collector**: el container tiene `limits.memory: 256Mi`; el pipeline declara `memory_limiter` con `limit_mib: 200` y `spike_limit_mib: 50` (soft limit efectivo ~150 Mi), dejando headroom bajo el límite del container para no morir por OOM.
- **El deployment `rag` recibe el wiring OTEL por consistencia aunque sea cosmético hoy**: el código RAG corre dentro del proceso `api`; el pod `rag` standalone es un stub no funcional. El `OTEL_SERVICE_NAME=mobeats-kb-rag` queda listo para cuando exista un entrypoint real.

## Alternativas descartadas

- **Templates de SigNoz escritos a mano (first-party) en vez del subchart oficial**: habría implicado mantener manualmente ClickHouse + query-service + frontend + sus CRDs/StatefulSets, replicando lo que el chart oficial ya versiona y testea. Se descartó: el subchart oficial pineado es menos superficie de mantenimiento y sigue el patrón ya establecido para los otros cuatro componentes. La regla no-Bitnami no aplica acá porque `charts.signoz.io` es el repo oficial del propio proyecto SigNoz.
- **Jaeger o Tempo como backend de trazas**: técnicamente válidos y más livianos que ClickHouse, pero el PRD §7.1 mandata **SigNoz** como backend APM (trazas + métricas + logs en un solo stack con UI propia). Cambiar de backend sería contradecir el requisito, no una decisión libre.
- **Docker Compose para SigNoz en local en vez de Helm**: SigNoz publica un compose oficial que sería más simple de levantar. Se descartó porque **todo el repo es K8s/Helm** — meter un compose paralelo partiría el modelo de deploy en dos, rompería la paridad local/AWS y dejaría la observabilidad fuera del lifecycle del `helm upgrade` (toggles, perfiles, namespace, labels comunes).
