# infra/terraform/environments — Scaffold (B0)

> Este directorio es un scaffold vacío. El contenido se completa en **B8** (EKS + AWS infra).

## Entornos planificados

| Directorio | Descripción |
|------------|-------------|
| `staging/` | Composición Terraform para EKS staging |
| `prod/` | Composición Terraform para EKS producción |

## Convención

Cada entorno importa los módulos de `../modules/` y los compone.
El swap local↔AWS se hace mediante los values de Helm (`values-local.yaml` vs `values-aws.yaml`),
no mediante variables de Terraform.

## Referencias

- `infra/terraform/modules/README.md`
- `docs/adr/ADR-014-monorepo-structure.md`
