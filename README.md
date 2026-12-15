# Mobeats Knowledge Base

Base de conocimiento con RAG (Retrieval-Augmented Generation) para Tekiio: los documentos de cada
Área se ingestan en colecciones clasificadas por sensibilidad, y cada persona consulta en lenguaje
natural solo lo que su Área y su Nivel le permiten ver, con respuestas que citan las fuentes.
Backend Python/FastAPI con arquitectura hexagonal, worker Arq para la ingesta, frontend Next.js y
despliegue en Kubernetes con un chart de Helm.

---

## Estructura del repositorio

| Ruta | Contenido |
|---|---|
| `apps/backend/` | API FastAPI, worker Arq, migraciones Alembic, scripts de siembra (`scripts/`), tests (pytest) |
| `apps/backend/demo-docs/` | Documentos ficticios para probar la ingesta en local |
| `apps/frontend/` | Frontend Next.js (vitest + Playwright) |
| `charts/mobeats-kb/` | Chart de Helm "umbrella": app + Postgres (CloudNativePG), OpenSearch, Valkey, MinIO, Keycloak, Ollama |
| `infra/` | Terraform de AWS (`terraform/`), add-ons del cluster (`addons/`), secretos (`secrets/`) |
| `scripts/` | Scripts de la demo local (PowerShell) y de operación/CI — ver [`scripts/README.md`](scripts/README.md) |
| `docs/` | Arquitectura, ADRs, guías de setup y runbooks |
| `openspec/` | Specs y cambios (proceso SDD) |
| `Taskfile.yml` | Punto de entrada de todos los comandos (`task --list`) |

---

## Arquitectura

| Componente | Local (chart con `values-local.yaml`) | AWS `dev` (`values-dev.yaml`) |
|---|---|---|
| Frontend | Next.js 14 (`apps/frontend/`) | Igual, imagen desde ECR |
| API | FastAPI (`apps/backend/`, arquitectura hexagonal) | Igual |
| Worker de ingesta | Arq sobre Valkey (`mobeats-kb-worker`) | Igual |
| Base de datos | Postgres 16 + pgvector (CloudNativePG), aislamiento por organización con RLS | RDS Postgres |
| Búsqueda léxica | OpenSearch en el cluster | Amazon OpenSearch Service |
| Cola y caché | Valkey en el cluster | ElastiCache (Valkey) |
| Archivos originales | MinIO | S3 |
| Identidad (OIDC) | Keycloak (realm `mobeats`) | Google Workspace |
| LLM | Vertex AI Gemini (`llmProvider: vertex_gemini`); Ollama posible pero ver T-11 | Amazon Bedrock |
| Embeddings | Ollama (`bge-m3`) | Amazon Bedrock |

El backend también admite la API de Anthropic directa (`LLM_PROVIDER=claude`, el valor por defecto
de `settings.py`). Detalle de capas, flujos de ingesta y consulta, y decisiones:
[`docs/architecture/mobeats-knowledgebase-architecture.md`](docs/architecture/mobeats-knowledgebase-architecture.md).

---

## Ramas y entornos

Todo el desarrollo se integra en **`dev`** mediante Merge Requests en GitLab. `main` no se usa
(no tiene commits propios) y los releases se etiquetan sobre `dev`.

| Entorno | Cómo se levanta | Values de Helm | URL |
|---|---|---|---|
| Local — demo (todo en el cluster) | `task demo:bootstrap` | `values-local.yaml` + overrides del script | http://localhost:3000 |
| Local — completo (data-services + Keycloak + Ollama) | `task up` | `values-local.yaml` | port-forwards (`task pf:*`) |
| Local — mínimo (≤8 GB de RAM) | `task up:minimal` | `values-local-minimal.yaml` | port-forwards (`task pf:*`) |
| AWS `dev` (EKS) | pipeline de GitLab, job manual `deploy:dev` | `values-dev.yaml` | https://rag-kb-dev.tekiio.mobeats.io · API https://api-rag-kb-dev.tekiio.mobeats.io |
| Producción | **no está cableada** (los jobs `qa-gate` y `deploy-prod` son placeholders) | — | — |

`values-aws.yaml` es una plantilla de referencia que **no** usa ningún despliegue.

---

## Prerrequisitos

| Herramienta | Versión | Para qué |
|---|---|---|
| Docker Desktop con **Kubernetes habilitado** | ≥4.x; **≥16 GB** de RAM asignados (demo / `task up`), ≥8 GB para `task up:minimal` | Cluster local y build de imágenes |
| kubectl | ≥1.28 (viene con Docker Desktop) | Operar el cluster |
| [helm](https://helm.sh/docs/intro/install/) | ≥3.14 | Desplegar el chart |
| [task](https://taskfile.dev) | ≥3 | Ejecutar las tareas del repo |
| [uv](https://docs.astral.sh/uv/) | ≥0.5 | Python del backend (instala Python 3.12 si falta) |
| Node.js + npm | Node 20 | Frontend en el host y sus tests |
| PowerShell | Windows PowerShell 5.1 o PowerShell 7 | Las tareas `demo:*` y `pathb:*` son **solo Windows** |
| Clave de service account de GCP (opcional) | — | Que el LLM responda en el cluster local (ver [Credencial del LLM](#credencial-del-llm-en-el-cluster-local)) |

Clonar y preparar el backend:

```bash
git clone https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase.git
cd ai-knowledgebase
git checkout dev
uv sync --directory apps/backend
cp apps/backend/.env.example apps/backend/.env
```

`apps/backend/.env` lo usan los scripts que corren desde el host (migraciones y siembra) y el
backend en modo Path A. Los valores por defecto coinciden con los secretos de desarrollo del
chart; para Path A hay que completar la credencial del LLM (las tres opciones están comentadas en
el archivo).

---

## Inicio rápido — demo local (Windows)

Levanta todo dentro del cluster de Docker Desktop: api, worker, frontend, Postgres, OpenSearch,
Valkey, MinIO, Keycloak y Ollama.

```powershell
kubectl config use-context docker-desktop
task demo:bootstrap
task demo:ingest
```

- `task demo:bootstrap` construye las imágenes `api:local` y `frontend:local`, despliega el chart,
  aplica las migraciones, siembra la organización, las Áreas, Niveles y carpetas de la matriz de
  accesos, y da de alta al usuario de prueba como Admin. Es re-ejecutable. La primera vez tarda
  bastante (build de imágenes y descarga de charts y modelos).
- `task demo:ingest` sube los documentos ficticios de `apps/backend/demo-docs/`. Para otros
  archivos: `task demo:ingest -- ./ruta/doc.pdf ./ruta/*.docx`.

**Acceso:** http://localhost:3000 — usuario `analyst-local`, contraseña `analyst-local-dev`. **Hoy el
login de la interfaz falla en local** (T-10): ver [Problemas conocidos](#problemas-conocidos).

**Verificación:**

```powershell
curl.exe http://localhost:8000/health        # API
curl.exe http://localhost:3000/api/health    # frontend
kubectl get pods -n mobeats-kb-local         # todo en Running
kubectl logs deployment/mobeats-kb-worker -n mobeats-kb-local -f   # progreso de la ingesta
```

**Día a día:**

| Situación | Comando |
|---|---|
| Se encendió la PC o Docker Desktop | `task demo:resume` |
| Liberar RAM sin perder datos | `task demo:down` |
| Re-desplegar tras cambiar código o el chart | `task demo:up` |

Los datos persisten en volúmenes de Docker Desktop; solo los borra "Reset Kubernetes Cluster".
Runbook completo: [`docs/setup/local-demo-runbook.md`](docs/setup/local-demo-runbook.md).

### Credencial del LLM en el cluster local

El cluster local genera respuestas con **Vertex AI Gemini** (`appConfig` en
`charts/mobeats-kb/values-local.yaml`). La credencial **no** está en el repositorio: es un Secret
que se crea a mano. **Es opcional**: sin él la plataforma arranca y la ingesta y la búsqueda
funcionan, pero **la generación de la respuesta falla** al consultar (T-11). El login de la interfaz
es un problema aparte (T-10), ver [Problemas conocidos](#problemas-conocidos).

1. Una service account con el rol *Vertex AI User* en un proyecto de GCP con Vertex AI habilitado,
   y su clave JSON (`sa.json`).
2. Si el proyecto no es el configurado, cambiar `appConfig.gcp.projectId` en
   `charts/mobeats-kb/values-local.yaml`.
3. Crear el Secret y reiniciar los pods:

```powershell
$key = [Convert]::ToBase64String([IO.File]::ReadAllBytes("$PWD\sa.json"))
kubectl create secret generic mobeats-kb-gcp-secret -n mobeats-kb-local --from-literal=GCP_KEY_BASE64=$key
kubectl rollout restart deployment mobeats-kb-api mobeats-kb-worker -n mobeats-kb-local
```

(Si se cambió `values-local.yaml`, correr `task demo:up` en lugar del `rollout restart`.)

### Problemas conocidos

Registrados en [`docs/planning/pendientes.md`](docs/planning/pendientes.md), que es el backlog del
proyecto:

- **T-10 — el login de la interfaz no funciona en el cluster local.** Keycloak acepta al usuario,
  pero al volver al frontend `POST /auth/session` responde `401 unauthorized_client`. Causa: el
  frontend siempre intercambia el code en el backend, y `values-local.yaml` no cablea
  `OIDC_CLIENT_SECRET` ni las claves `SESSION_TOKEN_*`, ni hay en el realm un client de intercambio
  coherente con `mobeats-frontend`. Sin login funcionan la API con un token de Keycloak obtenido por
  password grant (es lo que hace `task demo:ingest`; ver
  [`docs/setup/local-run-backend.md`](docs/setup/local-run-backend.md) §8), la ingesta y la consulta
  por API. No funciona entrar a la interfaz. En AWS `dev` el login sí funciona.
- **T-11 — sin credenciales de Vertex no hay generación de respuestas en local.** El chart permite
  `appConfig.llmProvider: ollama`, pero no expone el modelo de chat de Ollama, solo descarga
  `bge-m3`, y con el límite de CPU de Ollama una respuesta supera el tope de tiempo. Además
  `demo-bootstrap.ps1` imprime "DEMO LISTA" sin esperar a Keycloak ni a Ollama: si algo falla justo
  después, esperar a que todos los pods estén en `Running`.
- Las tareas `demo:*` y `pathb:*` invocan `powershell` (ver `Taskfile.yml`): **solo Windows**. En
  Linux o macOS, usar el camino de [Desarrollo diario](#desarrollo-diario).

---

## Desarrollo diario

### Backend en el host (Path A)

Data-services en el cluster, api y worker con `uvicorn`/`arq` en el host. Guía completa:
[`docs/setup/local-run-backend.md`](docs/setup/local-run-backend.md).

```bash
task up                                  # data-services + Keycloak + Ollama
task pf:postgres                         # una terminal por port-forward:
task pf:opensearch                       #   también pf:valkey, pf:minio, pf:keycloak, pf:ollama
task backend:migrate                     # alembic upgrade head
task backend:seed:tenant                 # organización
task backend:seed:matrix                 # Áreas, Niveles, carpetas y accesos
task backend:admin:bootstrap             # analyst-local@mobeats.test como Admin
task backend:dev                         # API en http://localhost:8000 (OpenAPI en /docs)
task backend:worker                      # worker de ingesta (otra terminal)
task backend:seed:source -- demo-docs/guia-de-bienvenida.md   # rutas relativas a apps/backend
```

Otras tareas: `task backend:lint` (ruff + mypy + import-linter), `task backend:format`.
`task logs` muestra los logs de todos los pods (no acepta argumentos); para un componente:
`kubectl logs deployment/mobeats-kb-api -n mobeats-kb-local`.

### Frontend en el host

No hay tareas de `task` para el frontend: se usa npm.

```bash
cd apps/frontend
npm install
npm run dev          # http://localhost:3000
```

Necesita `apps/frontend/.env.local` con las variables públicas (contra Keycloak local y la API en
`:8000`):

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_OIDC_ISSUER=http://localhost:8080/realms/mobeats
NEXT_PUBLIC_OIDC_CLIENT_ID=mobeats-frontend
NEXT_PUBLIC_OIDC_REDIRECT_URI=http://localhost:3000/auth/callback
```

Usa el puerto 3000: bajar antes los port-forwards de la demo (`task demo:down`).

---

## Tests

| Suite | Comando | Requisitos |
|---|---|---|
| Backend — unitarios | `task backend:test:unit` (rápido sin los de memoria: `task backend:test:fast`) | uv |
| Backend — integración | `task backend:test:integration` | **Docker corriendo** (testcontainers levanta Postgres, OpenSearch y Valkey). Sin Docker se saltean; con `KB_REQUIRE_INTEGRATION=1` un salteo es un fallo |
| Backend — todo, con coverage | `task backend:test` (también `task test`) | Docker. Es la suite completa **del backend**, no la del frontend |
| Frontend — unitarios (vitest) | `cd apps/frontend && npm test` | Node 20 |
| Frontend — e2e (Playwright) | `cd apps/frontend && npx playwright install --with-deps chromium && npm run test:e2e` | Hace `build` + `start` del frontend |
| Lint | `task backend:lint` · `cd apps/frontend && npm run lint && npm run typecheck` | — |

Antes de un push: `task ci:validate` (valida los `.yml` de GitLab CI, el ledger de métricas y las
citas de specs).

---

## Flujo de trabajo

- **Specs como fuente de verdad (SDD con OpenSpec):** `openspec/specs/` describe el comportamiento
  vigente por capability; cada cambio vive en `openspec/changes/<cambio>/` (propuesta, delta de spec,
  tareas) mientras está en curso, y al cerrarse se archiva en `openspec/changes/archive/` y su delta
  se fusiona en `openspec/specs/`. Configuración del proceso: `openspec/config.yaml`.
- **Ramas desde `dev`**, nunca desde `main`; integración por Merge Request a `dev`.
- **Conventional commits** (`feat:`, `fix:`, `docs:`, `chore:`…), con el asunto en español.
- **Antes de un push:** `task ci:validate`.
- **Backlog:** [`docs/planning/pendientes.md`](docs/planning/pendientes.md). Un punto se cierra en el
  mismo commit que lo resuelve.

---

## CI/CD

Pipeline de GitLab (`.gitlab-ci.yml` + `.gitlab/ci/*.yml`):

| Etapa | Jobs | Cuándo |
|---|---|---|
| lint | `lint:backend`, `lint:frontend`, `lint:spec-citations` | Siempre en `dev`; en MRs y ramas, cuando cambió el área correspondiente |
| test | `test:backend`, `test:backend:memory`, `test:frontend`, `test:e2e` | Igual que lint |
| build | `build:api`, `build:frontend` (imágenes a ECR) | **Automático** en push a `dev` |
| infra | `plan:dev` / `apply:dev` (Terraform) | Manual |
| deploy | `deploy:dev`: Job de migración Alembic y luego `helm upgrade --atomic` | **Manual**, rama `dev` |
| prod | `qa-gate`, `deploy-prod` | Placeholders (`echo`), sin despliegue real |

Operación de `dev` (túnel SSM, rotación de Valkey, reset de datos):
[`docs/setup/b8-deploy-runbook.md`](docs/setup/b8-deploy-runbook.md).

---

## Releases y versionado

Semantic Versioning, pre-1.0. La versión canónica es `version` en `apps/backend/pyproject.toml`.

1. Rama `chore/release-X.Y.Z` desde `dev`.
2. Subir la versión en `apps/backend/pyproject.toml`, `apps/frontend/package.json` y `appVersion`
   de `charts/mobeats-kb/Chart.yaml`.
3. Mover `[Unreleased]` a `[X.Y.Z] - AAAA-MM-DD` en [`CHANGELOG.md`](CHANGELOG.md) (formato Keep a
   Changelog).
4. Commit `chore(release): vX.Y.Z`, MR a `dev`.
5. Tras el merge, tag anotado sobre `dev`: `git tag -a vX.Y.Z -m "vX.Y.Z — resumen"` y push del tag.

**Rollback = fix forward.** Una migración aplicada no se revierte bajando la imagen: se corrige con
un cambio nuevo y un deploy nuevo. Detalle:
[`docs/setup/consulta-multi-area-coleccion-deploy-runbook.md`](docs/setup/consulta-multi-area-coleccion-deploy-runbook.md).

---

## AWS: puesta en marcha desde cero

En este orden:

1. [`infra/terraform/README.md`](infra/terraform/README.md) — infraestructura AWS (la red la provee el stack `vpcs` de Tekiio).
2. [`infra/addons/README.md`](infra/addons/README.md) — add-ons del cluster.
3. [`infra/secrets/README.md`](infra/secrets/README.md) — secretos y alta del primer Admin.
4. [`docs/setup/b8-deploy-runbook.md`](docs/setup/b8-deploy-runbook.md) — primer deploy y operación.

Integraciones:

- Google Drive (Workload Identity Federation): [`docs/setup/service-account-drive-unidad-compartida.md`](docs/setup/service-account-drive-unidad-compartida.md)
- Invitaciones por email (SES): [`docs/setup/invitaciones-ses-runbook.md`](docs/setup/invitaciones-ses-runbook.md)
- Bedrock (LLM y embeddings en `dev`; requiere habilitar el acceso a los modelos en la cuenta): [ADR-039](docs/adr/ADR-039-bedrock-como-proveedor-de-llm-y-embeddings-en-dev.md)

---

## Autenticación

| Entorno | Proveedor de identidad | Alta de usuarios |
|---|---|---|
| Local | Keycloak (realm `mobeats`, importado por el chart) | Usuario sembrado `analyst-local`; Admin vía `bootstrap_admin.py` |
| AWS `dev` | Google Workspace (OIDC), dominios de Tekiio | Invitación por un Admin o auto-aprovisionamiento |

La autorización (Admin o Miembro con Área y Nivel) se resuelve en Postgres en cada request, no en
el token. Detalle: [`docs/setup/auth-access.md`](docs/setup/auth-access.md) y
[ADR-038](docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md).

---

## Secretos y credenciales

- **Valores descartables de desarrollo local.** El repositorio contiene credenciales que solo sirven
  para el cluster local: el usuario `analyst-local` / `analyst-local-dev`, el admin del Keycloak local
  (`values-local.yaml`) y los secretos de desarrollo por defecto de
  `charts/mobeats-kb/templates/secrets.yaml`. No protegen nada fuera de la máquina local.
- **La excepción: la password del rol `mobeats_app`.** El mismo literal que usa el cluster local está
  commiteado (migración B2, `settings.py`, `secrets.yaml`, `infra/secrets/`) y **es la password vigente
  en el RDS de `dev` en AWS**. Debe rotarse antes de dar acceso al repositorio; el historial de git la
  conserva, así que el arreglo es rotar, no reescribir el historial. Ver **S-14** en
  [`docs/planning/pendientes.md`](docs/planning/pendientes.md).
- **Secretos reales de AWS:** viven en AWS Secrets Manager y llegan al cluster por External Secrets
  Operator. Manifiestos y procedimiento: [`infra/secrets/README.md`](infra/secrets/README.md).
- La credencial de GCP para Vertex en local nunca se commitea: es un Secret que se crea a mano (ver
  [Credencial del LLM](#credencial-del-llm-en-el-cluster-local)).

---

## Contacto y acceso

- **Acceso al repositorio:** el remoto es `git.mobeats.com.ar`, que puede no ser accesible desde
  fuera de Mobeats. **[A CONFIRMAR]** dónde se aloja el repositorio para el equipo receptor y cómo
  se pide acceso.
- **Responsables y contactos:** **[A CONFIRMAR]** responsable técnico, responsable de producto y
  contacto para accesos a AWS, GCP y Google Workspace.

---

## Documentación

- Arquitectura: [`docs/architecture/mobeats-knowledgebase-architecture.md`](docs/architecture/mobeats-knowledgebase-architecture.md)
- Estado real de cada componente: [`docs/architecture/estado-actual.md`](docs/architecture/estado-actual.md)
- Backlog (pendientes abiertos): [`docs/planning/pendientes.md`](docs/planning/pendientes.md)
- Guías de setup y runbooks: [`docs/setup/`](docs/setup/)
- Decisiones de arquitectura: [`docs/adr/`](docs/adr/) — entre las recientes:
  [ADR-037](docs/adr/ADR-037-iac-terraform-stack-strategy.md) (Terraform),
  [ADR-038](docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md) (Google como IdP),
  [ADR-039](docs/adr/ADR-039-bedrock-como-proveedor-de-llm-y-embeddings-en-dev.md) (Bedrock),
  [ADR-040](docs/adr/ADR-040-rename-projects-a-collections-y-role-a-level.md) (proyectos → colecciones)
- Historial de cambios: [`CHANGELOG.md`](CHANGELOG.md)
