# charts/mobeats-kb — Helm Umbrella Chart (B0 Scaffold)

> Chart umbrella para el despliegue de Mobeats Knowledge Base en Kubernetes.

El contenido completo del chart se materializa en las Fases 3–5 del Bloque 0.

## Archivos de values

| Archivo | Propósito |
|---------|-----------|
| `values.yaml` | Defaults comunes |
| `values-local.yaml` | Docker Desktop K8s (servicios in-cluster) |
| `values-local-minimal.yaml` | Perfil RAM-restringido para dev diario (R2) |
| `values-aws.yaml` | EKS con servicios gestionados de AWS |

## Dependencias

- CloudNativePG operator (CNCF)
- OpenSearch (chart oficial)
- Redis (TODO B1: evaluar Valkey vs Redis community)
- MinIO (chart oficial)

## Referencias

- `docs/adr/ADR-011-cloudnativepg-official-charts.md`
- `docs/architecture/mobeats-knowledgebase-architecture.md`
