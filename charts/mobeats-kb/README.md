# charts/mobeats-kb — Helm Umbrella Chart

> Chart umbrella para el despliegue de Mobeats Knowledge Base en Kubernetes. Corre local
> (Docker Desktop) y en AWS EKS (`dev`) desde el mismo chart, swapeando solo el archivo de
> `values`.

## Archivos de values

| Archivo | Perfil | IdP |
|---------|--------|-----|
| `values.yaml` | Defaults comunes | — |
| `values-local.yaml` | Docker Desktop K8s (servicios in-cluster) | **Keycloak** (local, first-party template) |
| `values-local-minimal.yaml` | Perfil RAM-restringido para dev diario (<16GB) | Keycloak deshabilitado (RAM) |
| `values-dev.yaml` | EKS `dev` — el que efectivamente se usa en el `helm upgrade` de `infra/secrets/README.md` Fase E | **Google Workspace** (`accounts.google.com`, dominios `tekiio.com.ar`/`tekiio.com`/`tekiio.com.uy`) |
| `values-aws.yaml` | Perfil genérico de servicios gestionados de AWS. **Referencia sin desplegar**: todavía no existe un entorno de producción ni ningún despliegue que lo use | — |

**Keycloak es el IdP LOCAL, no el de la nube.** El chart sigue empaquetando
`templates/keycloak-deployment.yaml` / `keycloak-service.yaml` / `keycloak-realm-configmap.yaml`
porque es lo que corre en Docker Desktop. En `dev` el IdP activo es **Google Workspace** — Cognito
fue un IdP intermedio y hoy está retirado del flujo de auth (queda comentado como rollback en
`values-dev.yaml`). Un README o comentario que describa Keycloak como el IdP de la nube, o como el
único IdP, está desactualizado; describirlo como el IdP local es correcto.

Keycloak **no** es una dependencia de Helm: no hay chart oficial del proyecto Keycloak (issue
`keycloak/keycloak#42143`), así que se despliega vía template propio sobre la imagen oficial
`quay.io/keycloak/keycloak` (ver el comentario en `Chart.yaml`, ADR-018).

## Dependencias (Chart.yaml)

| Chart | Versión | Gate | Para qué |
|---|---|---|---|
| `cloudnative-pg` | `~0.23.0` | `cloudnative-pg.enabled` | Operador CNCF — Postgres+pgvector (ADR-011) |
| `opensearch` | `~2.27.0` | `opensearch.enabled` | Índice/búsqueda |
| `valkey` | `~0.9.4` | `valkey.enabled` | Cola de tareas / cache — fork de Redis, resuelto sobre Bitnami y sobre un operador (ADR-016) |
| `minio` | `~5.4.0` | `minio.enabled` | S3 API in-cluster (local) → AWS S3 en `dev` |
| `signoz` | `0.127.1` | `signoz.enabled` | APM/observabilidad — solo perfil FULL (≥16GB), no entra en el budget de `values-local-minimal.yaml` |

Ollama corre como template propio (`ollama-deployment.yaml`), no como dependencia: en AWS los
embeddings van por Bedrock, sin node group de Ollama (ver `infra/terraform/modules/README.md`).

## Referencias

- `docs/adr/ADR-011-cloudnativepg-official-charts.md`
- `docs/adr/ADR-016-valkey-redis-protocol-store.md` (Valkey sobre Redis-Bitnami/operador)
- `docs/adr/ADR-018-keycloak-official-chart.md` (Keycloak: template propio, sin chart oficial)
- `docs/architecture/mobeats-knowledgebase-architecture.md`
- Runbook de deploy a `dev` (Fases D/E, incluye el flip de IdP y el auto-aprovisionamiento):
  [`infra/secrets/README.md`](../../infra/secrets/README.md)
