# Delta for signoz-helm-deploy

Base: `openspec/specs/signoz-helm-deploy/spec.md`. Fuente: brief del orquestador del 2026-10-06
(carril Chico).

- **ADDED** `perfil-dev-exporta-directo-a-signoz-dev`.

**Por qué ADDED y no MODIFIED.** `doble-toggle-por-perfil-correcto` enumera tres perfiles
(`values-local.yaml`, `values-local-minimal.yaml`, `values-aws.yaml`) y no nombra `values-dev.yaml`;
ningún MUST de la base exige collector in-cluster para dev, así que no queda nada colgado. La
"DESVIACIÓN CONOCIDA" de ese requirement repite la hipótesis del CrashLoop que el delta de
`otel-bootstrap` pone a prueba; se ajusta su prosa al archivar, no acá.

## ADDED Requirements

### Requirement: perfil-dev-exporta-directo-a-signoz-dev

`charts/mobeats-kb/values-dev.yaml` MUST exportar las trazas **directo** a la instancia SigNoz de la
empresa, sin collector in-cluster:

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

#### Scenario: el perfil dev renderiza el endpoint de signoz-dev y OTel encendido

- **GIVEN** `values-dev.yaml`
- **WHEN** se lee el perfil (o se renderiza con `helm template ... -f values-dev.yaml`)
- **THEN** `observability.enabled` es `true` y `observability.otlpEndpoint` es `"http://signoz-dev.mobeats.io:4317"`
- **AND** el ConfigMap `mobeats-kb-otel-config` lleva `OTEL_ENABLED: "true"` y ese endpoint
- _Verificación pytest:_ `test_values_dev_exports_directly_to_signoz_dev` — **a crear** (`tests/unit/test_values_dev_observability.py`, lee el YAML)

#### Scenario: el perfil dev no despliega collector ni SigNoz

- **GIVEN** `values-dev.yaml`
- **WHEN** se lee el perfil
- **THEN** `otelCollector.enabled` y `signoz.enabled` son `false`
- _Verificación pytest:_ `test_values_dev_does_not_deploy_collector_or_signoz` — **a crear**

#### Scenario: el api conserva su service.name

- **GIVEN** `templates/api-deployment.yaml`
- **WHEN** se renderiza con cualquier perfil
- **THEN** `OTEL_SERVICE_NAME` vale `"mobeats-kb-api"`
- _Verificación pytest:_ `test_values_dev_exports_directly_to_signoz_dev` (aserción adicional sobre el template, por texto)
