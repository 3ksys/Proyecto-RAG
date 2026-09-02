# scripts/ — Scripts auxiliares

Scripts de soporte para el demo local, la operación de `dev` en AWS, y CI. Compatibles con
Windows (PowerShell/Git Bash) y Linux/Mac donde corresponde.

| Script | Invocado desde | Qué hace |
|---|---|---|
| `pathb.ps1` | `task up` / `task up:minimal` / `task down` / `task pf` / `task status` | Ciclo de vida del cluster local — Path B (api/worker/frontend corren dentro del cluster) |
| `demo-bootstrap.ps1` | `task demo:bootstrap` | Instalación fresca de la demo local, un comando |
| `demo-ingest.ps1` | `task demo:ingest` | Ingesta de documentos al RAG de la demo local |
| `demo-resume.ps1` | `task demo:resume` | Re-levanta la demo tras prender Docker Desktop |
| `validate-ci-yaml.py` | `task ci:validate` | Valida el contrato de los `.yml` de GitLab CI antes de pushear (un YAML roto corre 0 jobs) |
| `eks-ssm-tunnel.sh` | manual, ver `README.md` raíz | Abre el túnel SSM al endpoint privado del EKS de `dev` y apunta `kubectl`. Se **sourcea**, no se ejecuta |
| `rotate-valkey-token.sh` | job `rotate:valkey-dev` (CI) | Rotación completa del `auth_token` de ElastiCache Valkey |
| `smoke-test.sh` | pod `smoke-test` en el cluster | Verifica conectividad a Postgres+pgvector, Valkey, OpenSearch, MinIO |
| `provision_cognito_users.sh` | manual (legacy) | Alta manual de usuarios en el user pool de Cognito. **De la era Cognito**: el IdP activo en `dev` es Google Workspace y el alta de usuarios nuevos es auto-aprovisionamiento (`self-service-tekiio-provisioning`) o `POST /users`; este script queda para el user pool que sigue provisionado como rollback |

## Convención

Preferir scripts en shell (`.sh`) con comentarios claros sobre cada paso; los que operan
Docker Desktop en Windows están en PowerShell (`.ps1`) porque orquestan `docker`/`kubectl`
desde el lado del host.
