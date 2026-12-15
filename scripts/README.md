# scripts/ — Scripts auxiliares

Scripts de soporte para el demo local, la operación de `dev` en AWS, y CI. Compatibles con
Windows (PowerShell/Git Bash) y Linux/Mac donde corresponde.

| Script | Invocado desde | Qué hace |
|---|---|---|
| `pathb.ps1` | `task pathb:deploy` / `pathb:up` / `pathb:down` / `pathb:pf` / `pathb:status`, `task demo:down` y los otros scripts de demo | App-pods de Path B (api/worker/frontend dentro del cluster) y sus port-forwards. `task up` / `up:minimal` / `down` NO lo usan: llaman a `helm` directo |
| `demo-bootstrap.ps1` | `task demo:bootstrap` | Instalación de la demo local en un comando (re-ejecutable): imágenes, deploy, migraciones, matriz de accesos y Admin |
| `demo-ingest.ps1` | `task demo:ingest` | Ingesta de documentos vía la API de upload (sin argumentos: `apps/backend/demo-docs`) |
| `demo-resume.ps1` | `task demo:resume` | Re-levanta la demo tras prender Docker Desktop |
| `validate-ci-yaml.py` | `task ci:validate` | Valida el contrato de los `.yml` de GitLab CI antes de pushear (un YAML roto corre 0 jobs) |
| `check-spec-citations.py` | `task ci:validate`, job `lint:spec-citations` (CI) | Verifica que cada test citado por un spec de `openspec/specs/` exista en el árbol; respeta un baseline de deuda y falla solo con citas nuevas |
| `metrics.py` | `task ci:validate` (`health --strict`), `task metrics:row` / `metrics:health` / `metrics:compare` | Escribe y audita las filas del ledger de tiempos de ciclo `openspec/metrics/sdd-cycle-times.jsonl` |
| `gen-matriz-roles-permisos.py` | `task docs:matriz` | Genera el markdown y el JSON de la matriz de roles y permisos desde el Excel de Tekiio (no se transcribe a mano) |
| `k8s-job-evidence.sh` | jobs `reset:dev-wipe` y `reset:dev-seed` (CI, `.gitlab/ci/deploy.yml`) | Imprime por qué terminó un Job de Kubernetes (eventos, estado y logs), incluso si el pod nunca llegó a crearse |
| `eks-ssm-tunnel.sh` | manual, ver `README.md` raíz | Abre el túnel SSM al endpoint privado del EKS de `dev` y apunta `kubectl`. Se **sourcea**, no se ejecuta |
| `rotate-valkey-token.sh` | job `rotate:valkey-dev` (CI) | Rotación completa del `auth_token` de ElastiCache Valkey |
| `smoke-test.sh` | pod `smoke-test` en el cluster | Verifica conectividad a Postgres+pgvector, Valkey, OpenSearch, MinIO |
| `provision_cognito_users.sh` | manual (legacy) | Alta manual de usuarios en el user pool de Cognito. **De la era Cognito**: el IdP activo en `dev` es Google Workspace y el alta de usuarios nuevos es auto-aprovisionamiento (`self-service-tekiio-provisioning`) o `POST /users`; este script queda para el user pool que sigue provisionado como rollback |

## Convención

Preferir scripts en shell (`.sh`) con comentarios claros sobre cada paso; los que operan
Docker Desktop en Windows están en PowerShell (`.ps1`) porque orquestan `docker`/`kubectl`
desde el lado del host.
