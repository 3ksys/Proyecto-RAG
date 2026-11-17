# Delta for signoz-helm-deploy

Base: `openspec/specs/signoz-helm-deploy/spec.md`. Carril **Medio**. Fuente: brief resuelto, punto 5.

**Alcance real en `values-aws.yaml`.** El collector de ese perfil exporta trazas **solo a `debug`**
(`templates/otel-collector.yaml:72-79`: con `signoz.enabled: false` no hay exporter externo; "B8
cablea el exporter externo real"). Agregar el pipeline de logs NO hace llegar logs a SigNoz en ese
perfil: los deja en el stdout del collector, igual que las trazas hoy. Lo que sí evita es que el
SDK reciba `Unimplemented` del collector al exportar logs a un receptor sin pipeline. Los logs
llegan a SigNoz en `values-dev.yaml` (export directo, sin collector). Con el collector, solo por la
rama `signoz.enabled` del template, que se renderiza únicamente cuando el collector está habilitado.

**Corrección 2026-11-13.** Este delta afirmaba que con `values-local.yaml` los logs llegan a SigNoz.
Es falso tal como se entrega ese perfil: `otelCollector.enabled: false` y `observability.enabled:
false`, así que `helm template -f values-local.yaml` no renderiza ningún collector y la app no
exporta nada. Ese perfil solo aporta `signoz.enabled: true`; la rama SigNoz del pipeline se
renderiza con `--set otelCollector.enabled=true`.

## MODIFIED Requirements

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
- _Verificación pytest:_ `test_values_dev_observability_comment_names_traces_and_logs` — a crear (mismo archivo)

## ADDED Requirements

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
