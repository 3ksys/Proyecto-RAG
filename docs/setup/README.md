# docs/setup — Guías de configuración del entorno

Este directorio contiene las guías de setup del entorno de desarrollo y CI.

## Documentos

| Archivo | Descripción |
|---------|-------------|
| `local-k8s.md` | Setup del cluster Kubernetes local con Docker Desktop + Lens (Fase 4 de B0) |
| `local-run-backend.md` | Correr el backend local (`uvicorn`) contra data-services en K8s, sin buildear imágenes (Path A) |
| `local-k8s-demo-frontend.md` | Demo local con frontend + api + worker corriendo DENTRO del cluster (Path B), login OIDC vía Keycloak |
| `local-demo-runbook.md` | Operación de la demo local día a día (prender/apagar/ingestar sin perder datos) |
| `auth-access.md` | Modelo de identidad y permisos del RAG en AWS (dev) — IdP Google Workspace, RLS + RBAC |
| `b8-pre-deploy-checklist.md` | B8 — checklist de pre-deploy a AWS vía Terraform (histórico, gates ya cerrados) |
| `b8-app-deploy-plan.md` | B8 — plan de ejecución del deploy de la app sobre la infra AWS (fases B–F) |
| `b8-deploy-runbook.md` | B8 — runbook operativo del deploy en AWS/dev (vivo; incluye rotación de secrets) |
| `opensearch-index-mapping-drift-runbook.md` | Detectar y reparar un índice BM25 cuyo mapping quedó viejo (la mitad léxica del RAG deja de aportar sin fallar) |
| `unclassified-collections-runbook.md` | Detectar y clasificar las colecciones que quedaron sin `sensitivity` tras el eje de acceso MVP1 (su corpus es invisible para todos, sin ningún error) |
| `consulta-multi-area-coleccion-deploy-runbook.md` | Deploy de la migración `a6b7c8d9e0f1` (alcance por selección): medir el backfill antes, ventana avisada, **fix forward** y nunca volver a la imagen anterior, límites del downgrade |
| `invitaciones-ses-runbook.md` | Encender el envío de invitaciones por SES en dev (checklist SES, variables `ses_*` de Terraform antes del flag del chart, verificación con un envío real, rollback = flag apagado) |
| `admin-content-grants-runbook.md` | Áreas sin filas del Admin (grants de contenido después del deploy), y §Reporte de accesos: `python -m mobeats_kb.infrastructure.ops.access_report` (quién ve qué, solo lectura, sin emails) |
| `evaluate-answers-runbook.md` | Evaluación de respuestas con la herramienta de operador `evaluate_answers` (dataset fuera de Git, reporte JSON comparable entre corridas) |
| `reingest-letter-spaced-pdfs-runbook.md` | Re-ingesta de PDFs letra-espaciados |
| `service-account-drive-unidad-compartida.md` | Service account de GCP contra una Unidad compartida de Drive (identidad, permisos y prueba de lectura) |
| `reset-dev-runbook.md` | Vaciar y resembrar `dev` de punta a punta (dos jobs manuales del pipeline; el vaciado es irreversible y pide confirmación tipeada) |

## Referencias

- `docs/adr/ADR-015-local-k8s-docker-desktop-lens.md`
- `docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md`
