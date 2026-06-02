# Tasks — Bloque 0: Fundación del repositorio y tooling

| Campo | Valor |
|-------|-------|
| Change ID | `bloque-0-fundacion` |
| Documento | Task Checklist |
| Estado | Ready for implementation |
| Fases | 7 |
| Fecha | 2026-06-01 |
| Depende de | — (fundación, sin predecesores) |
| "Done" significa | `task up` instala el chart en el cluster local, `task lint` + `task test` pasan en CI, los 10 ADRs existen y están completos, la arquitectura doc está en v0.2.0, y `sdd-init` fue re-corrido para activar Strict TDD en B3+ |

> **Lectura del checklist:** cada tarea es completable en una sola sesión. Las dependencias se anotan explícitamente. El orden de las fases ya respeta el grafo de dependencias: la estructura de repo existe antes de que el backend la ocupe; el backend existe antes de que el import-linter lo analice; el chart existe antes de que el Taskfile lo despliegue; lint+test en CI requieren todo lo anterior.

---

## Fase 1: Fundación del repositorio

> Crea la topología del monorepo, los archivos raíz de proyecto y el `.gitignore`. Es la base sobre la que toda fase posterior deposita archivos. Sin esta fase no hay dónde poner nada.
> Traza a: spec `repo-structure`, design §1.

- [x] **1.1** Crear la estructura de directorios de primer nivel del monorepo: `apps/backend/`, `apps/frontend/`, `charts/mobeats-kb/`, `infra/terraform/modules/`, `infra/terraform/environments/`, `docs/adr/`, `docs/architecture/`, `docs/conventions/`, `docs/setup/`, `docs/planning/`, `docs/requirements/`, `.gitlab/ci/`, `scripts/` — _impl: spec `repo-structure` §monorepo-layout, design §1.2_ · _verif: `ls` raíz muestra todos los directorios; cada subdirectorio tiene al menos un `README.md` (placeholder)_

- [x] **1.2** Crear el archivo `.gitignore` configurado para Python (`__pycache__/`, `.venv/`, `*.pyc`, `.mypy_cache/`, `.ruff_cache/`, `*.egg-info/`, `dist/`), Helm (`charts/*/charts/`, `charts/*/Chart.lock`), herramientas generales (`.env`, `*.log`, `.DS_Store`, `*.swp`) y uv (`uv.lock` NO se ignora — se commitea) — _impl: spec `repo-structure` §gitignore-presente_ · _verif: `git check-ignore -v .venv` retorna una regla activa_

- [x] **1.3** Crear el `README.md` raíz con las secciones: **Prerrequisitos** (uv, task, kubectl, helm, docker, lens), **Instalación** (`uv sync`, `task --list`), **Desarrollo local** (`task up`, `task context`, descripción del cluster local), **Arquitectura** (link a `docs/architecture/`), **ADRs** (link a `docs/adr/`) — _impl: spec `repo-structure` §readme-raiz_ · _verif: revisión manual — 5 secciones con comandos concretos_

- [x] **1.4** Crear el `.editorconfig` raíz con reglas: `indent_style = space`, `indent_size = 4` para Python, `indent_size = 2` para YAML/JSON/Markdown, `end_of_line = lf`, `charset = utf-8`, `trim_trailing_whitespace = true`, `insert_final_newline = true` — _impl: design §1.2 (`.editorconfig` en árbol)_ · _verif: revisión manual del archivo_

- [x] **1.5** Crear los `README.md` placeholder en `infra/terraform/modules/` e `infra/terraform/environments/` indicando que el contenido se completa en B8 — _impl: spec `repo-structure` §infra-terraform-skeleton_ · _verif: `ls infra/terraform/modules/ infra/terraform/environments/` — ambos devuelven contenido_

---

## Fase 2: Esqueleto hexagonal del backend

> Materializa el layout hexagonal de Python, el `pyproject.toml` gestionado con uv, las 6 interfaces (puertos), las entidades de dominio, la app FastAPI con `/health`, y los tests de smoke. El import-linter se configura acá pero se verifica en la Fase 2 misma — no puede existir antes de que el `pyproject.toml` defina el paquete raíz.
> Traza a: spec `backend-skeleton`, design §2.

- [x] **2.1** Crear la estructura de directorios hexagonal en `apps/backend/src/mobeats_kb/`: _(verif uv pendiente)_ los seis subdirectorios de capa (`domain/entities/`, `domain/value_objects/`, `domain/exceptions/`, `ports/`, `application/use_cases/`, `application/services/`, `infrastructure/adapters/storage/`, `infrastructure/adapters/auth/`, `infrastructure/adapters/llm/`, `infrastructure/adapters/queue/`, `infrastructure/adapters/search/`, `infrastructure/adapters/embedding/`, `infrastructure/persistence/postgres/`, `infrastructure/persistence/redis/`, `infrastructure/workers/`, `api/routers/`, `api/middleware/`, `rag/nodes/`) con `__init__.py` en cada uno — _impl: spec `backend-skeleton` §hexagonal-layer-structure, design §2.1_ · _verif: `python -c "import mobeats_kb.domain, mobeats_kb.ports, mobeats_kb.application, mobeats_kb.api, mobeats_kb.rag"` sin ImportError (depende de 2.3)_

- [x] **2.2** Crear el `pyproject.toml` en `apps/backend/` _(verif uv pendiente)_ con: `[project]` (`name = "mobeats-kb"`, `requires-python = ">=3.12"`, dependencias de producción listadas en design §2.6), `[dependency-groups]` dev con `ruff`, `mypy`, `pytest`, `pytest-asyncio`, `pytest-cov`, `import-linter`, `testcontainers`, `httpx`; `[tool.ruff]` (`target-version = "py312"`, `line-length = 120`, selectores `["E", "W", "F", "I", "B", "UP", "ASYNC", "S", "C4"]`); `[tool.mypy]` (`python_version = "3.12"`, `strict = true`, `plugins = ["pydantic.mypy"]`, `exclude = ".venv"`); `[tool.pytest.ini_options]` (`asyncio_mode = "auto"`, `testpaths = ["tests"]`, `pythonpath = ["src"]`, `addopts = "--cov=mobeats_kb --cov-report=term-missing"`) — _impl: spec `backend-skeleton` §uv-pyproject + §ruff-configurado + §mypy-configurado + §pytest-configurado, design §2.6_ · _verif: `uv sync` termina con código 0 y existe `.venv/`_

- [x] **2.3** Crear el `.python-version` en `apps/backend/` con el valor `3.12` (pin para uv) — _impl: design §2.1 (árbol backend)_ · _verif: `cat apps/backend/.python-version` muestra `3.12`_

- [x] **2.4** Crear los 6 puertos (ABCs) en `apps/backend/src/mobeats_kb/ports/`: _(verif uv pendiente — mypy)_ `storage_port.py` (`StoragePort`), `auth_port.py` (`AuthPort`), `llm_port.py` (`LLMPort`), `queue_port.py` (`QueuePort`), `search_port.py` (`SearchPort`), `embedding_port.py` (`EmbeddingPort`). Cada clase hereda de `abc.ABC` y tiene al menos un `@abc.abstractmethod` con firma tipada. Actualizar `ports/__init__.py` para re-exportar los 6 — _impl: spec `backend-skeleton` §seis-puertos-abc, design §2.3_ · _verif: `python -c "from mobeats_kb.ports import StoragePort, AuthPort, LLMPort, QueuePort, SearchPort, EmbeddingPort"` sin error; `uv run mypy src/mobeats_kb/ports/` retorna código 0_ · _(depende de 2.2)_

- [x] **2.5** Crear las entidades y value objects de dominio en `apps/backend/src/mobeats_kb/domain/`: _(verif uv pendiente — mypy + ruff)_ entidades `Organization`, `Project`, `Source`, `Chunk`, `User`, `ProjectRole` (dataclasses frozen) con campos `org_id` y `project_id` como ciudadanos de primera clase; value objects `OrgId`, `ProjectId`, `SourceType`, `Role`, `Embedding`; excepciones `DomainError`, `ForbiddenError`, `NotFoundError`, `ValidationError`. El dominio ÚNICAMENTE puede importar `stdlib` y `pydantic` — ningún SDK externo — _impl: spec `backend-skeleton` §dependency-rule-domain, design §2.1 + §2.4_ · _verif: `uv run mypy src/mobeats_kb/domain/` retorna código 0; `uv run ruff check src/mobeats_kb/domain/` retorna código 0_ · _(depende de 2.2)_

- [x] **2.6** Crear los esqueletos de `application/use_cases/` _(verif uv pendiente — mypy)_ (`ingest_document.py`, `query_knowledge.py`, `generate_document.py`, `validate_test_case.py`) y `application/services/` (`chunking.py`, `rbac.py`) como módulos con docstrings y `pass` como body — sin lógica real, solo la firma de las clases/funciones con tipos correctos. Los use cases dependen únicamente de `ports` y `domain` — _impl: design §2.1 + §2.5_ · _verif: `uv run mypy src/mobeats_kb/application/` retorna código 0_ · _(depende de 2.4, 2.5)_

- [x] **2.7** Crear la app FastAPI en `apps/backend/src/mobeats_kb/api/main.py` _(verif uv pendiente — uvicorn manual)_ con: instancia `FastAPI(title="Mobeats Knowledge Base API", version="0.1.0")`, lifespan básico, endpoint `GET /health` que retorna `{"status": "ok"}`, y `api/dependencies.py` como composition root (vacío por ahora, con comentario de wiring DI). Crear `api/routers/` con `__init__.py` placeholder — _impl: spec `backend-skeleton` §fastapi-app-base, design §2.1_ · _verif: `uv run uvicorn mobeats_kb.api.main:app --port 8000` arranca sin errores (verificación manual); test de integración en paso 2.8_ · _(depende de 2.2, 2.5)_

- [x] **2.8** Crear el directorio `apps/backend/tests/` _(verif uv pendiente — pytest)_ con estructura `unit/`, `integration/`, `e2e/` (cada uno con `__init__.py`). Crear al menos dos tests de smoke: `tests/test_imports.py` (verifica que los 6 puertos son importables) y `tests/test_health.py` (usa `TestClient(app)` de FastAPI para verificar `GET /health → 200 {"status": "ok"}`). La suite MUST pasar con `pytest` — _impl: spec `backend-skeleton` §pytest-configurado + §fastapi-app-base_ · _verif: `uv run pytest apps/backend/ -v` — todos los tests pasan, código 0_ · _(depende de 2.4, 2.7)_

- [x] **2.9** Configurar `import-linter` en `pyproject.toml` _(verif uv pendiente — lint-imports)_ con las 3 reglas hexagonales: (1) contrato de capas `api → rag → application → ports → domain`; (2) regla `forbidden` que prohíbe a `domain` y `application` importar `["anthropic", "arq", "boto3", "aioboto3", "opensearchpy", "sqlalchemy", "asyncpg", "redis", "httpx"]` — **nota: el módulo correcto es `opensearchpy` sin guión bajo intermedio**; (3) regla `forbidden` que prohíbe a `domain`, `application` y `ports` importar `mobeats_kb.infrastructure` — _impl: spec `backend-skeleton` §dependency-rule-domain, design §2.2 (contratos import-linter)_ · _verif: `uv run lint-imports` retorna código 0 sobre el skeleton; si se agrega un `import boto3` en `domain/`, el check falla_ · _(depende de 2.5, 2.6)_

- [x] **2.10** Crear el `Dockerfile` multi-stage en `apps/backend/` _(verif uv pendiente — docker build manual)_ con: stage `builder` (imagen `ghcr.io/astral-sh/uv:python3.12-bookworm`, `uv sync --frozen --no-dev`), stage `runtime` (imagen Python slim, copia el `.venv` y el `src/`), `CMD` que arranca `uvicorn mobeats_kb.api.main:app`. El mismo Dockerfile debe servir para la `api` (uvicorn) y el `worker` (arq) diferenciados por variable de entorno o `CMD` override — _impl: design §1.2 (Dockerfile en árbol backend), design §6.4 (api/worker comparten imagen)_ · _verif: `docker build apps/backend/ -t mobeats-kb-api:local` completa sin errores (verificación manual)_ · _(depende de 2.2)_

---

## Fase 3: Scaffold Helm umbrella

> Crea el chart umbrella con sus dependencias declaradas, los archivos de values (base, local, local-minimal, aws) y los templates de workloads propios. Redis y pgvector se dejan como TODO documentado (Q3/Q4 — deferred a B1). El chart debe lintear sin errores y los templates deben renderizar.
> Traza a: spec `helm-scaffold`, spec `naming-conventions`, design §3.

- [x] **3.1** Crear `charts/mobeats-kb/Chart.yaml` con metadata completa: `apiVersion: v2`, `name: mobeats-kb`, `version: 0.1.0`, `appVersion: "0.1.0"`, `description: "Mobeats Knowledge Base — Helm umbrella chart"`. Declarar las 4 dependencias con `condition` por cada una: CloudNativePG operator (`https://cloudnative-pg.github.io/charts`), OpenSearch official (`https://opensearch-project.github.io/helm-charts`), Redis (slot declarado con `# TODO B1: evaluar Valkey vs Redis community chart — ver Q3 en design.md`), MinIO official (`https://charts.min.io/`) — **sin ninguna referencia a Bitnami** — _impl: spec `helm-scaffold` §chart-yaml-dependencias + §chart-yaml-metadata, design §3.1_ · _verif: `grep -ri bitnami charts/mobeats-kb/Chart.yaml` devuelve vacío; `helm lint charts/mobeats-kb/` — código 0_

- [x] **3.2** Crear `charts/mobeats-kb/values.yaml` con los defaults comunes del chart: configuración de imagen (`image.repository`, `image.tag: "0.1.0-main-0000000"` — no `:latest`), `global.namespace: mobeats-kb-local`, recursos mínimos por componente, todas las flags `enabled: false` como defaults para las dependencias externas — _impl: spec `helm-scaffold` §values-swap-pattern, spec `naming-conventions` §tags-imagen-semver_ · _verif: `grep -r "tag: latest" charts/mobeats-kb/values*.yaml` devuelve vacío_ · _(depende de 3.1)_

- [x] **3.3** Crear `charts/mobeats-kb/values-local.yaml` con: todas las dependencias in-cluster activadas (`cloudnative-pg.enabled: true`, `opensearch.enabled: true`, `redis.enabled: true`, `minio.enabled: true`), todos los `external*.enabled: false`, `global.namespace: mobeats-kb-local`; y `charts/mobeats-kb/values-aws.yaml` con: todas las dependencias in-cluster desactivadas (`enabled: false`), todos los `external*.enabled: true` con `host: "REPLACE_ME"` y `secretRef: "REPLACE_ME"`, `global.namespace: mobeats-kb-prod` — _impl: spec `helm-scaffold` §values-swap-pattern + §namespace-default-local, spec `naming-conventions` §namespaces-por-entorno, design §3.4_ · _verif: `yq '.global.namespace' charts/mobeats-kb/values-local.yaml` → `mobeats-kb-local`; `yq '.global.namespace' charts/mobeats-kb/values-aws.yaml` → `mobeats-kb-prod`_ · _(depende de 3.2)_

- [x] **3.4** Crear `charts/mobeats-kb/values-local-minimal.yaml` con el perfil RAM-restringido para Windows (mitigación R2): `signoz.enabled: false`, `keycloak.enabled: false`, opensearch con resources reducidos (512Mi request / 1Gi limit, `replicas: 1`), `ollama.enabled: false`; documentar en comentarios que este perfil es para dev diario y requiere ≥8 GB de RAM asignada a Docker Desktop — _impl: design §4.5 (perfil minimal)_ · _verif: revisión manual del archivo_ · _(depende de 3.3)_

- [x] **3.5** Crear `charts/mobeats-kb/templates/_helpers.tpl` con los labels estándar Kubernetes como helper reutilizable: `app.kubernetes.io/name`, `app.kubernetes.io/instance: {{ .Release.Name }}`, `app.kubernetes.io/version: {{ .Chart.AppVersion }}`, `app.kubernetes.io/managed-by: {{ .Release.Service }}`, `app.kubernetes.io/part-of: mobeats-kb`, `mobeats.io/env` derivado de values — _impl: spec `naming-conventions` §labels-kubernetes-estandar, design §6.3_ · _verif: el helper es referenciable desde los demás templates sin errores de lint_ · _(depende de 3.1)_

- [x] **3.6** Crear los templates de workloads propios en `charts/mobeats-kb/templates/`: `api-deployment.yaml`, `api-service.yaml`, `worker-deployment.yaml`, `rag-deployment.yaml`, `ingress.yaml`, `NOTES.txt`. Todos los Deployments MUST usar el helper de labels de 3.5 y los nombres MUST tener el prefijo `mobeats-kb-`. Usar placeholder de imagen `{{ .Values.image.repository }}/api:{{ .Values.image.tag }}`. Crear también `templates/postgres-cluster.yaml` como placeholder (comentado) para el `Cluster` CRD de CloudNativePG que se activará en B1 — _impl: spec `naming-conventions` §prefijo-servicios + §labels-kubernetes-estandar, design §3.1_ · _verif: `helm template charts/mobeats-kb/ -f charts/mobeats-kb/values-local.yaml | grep "app.kubernetes.io/part-of"` retorna `mobeats-kb` al menos una vez; `helm lint charts/mobeats-kb/` — código 0_ · _(depende de 3.5)_

---

## Fase 4: Kubernetes local — documentación y setup

> Genera la guía de setup del entorno local K8s y el manifest de namespace idempotente. No despliega nada (B1 hace el deploy real) — solo documenta para que cualquier miembro del equipo pueda reproducir el entorno en 15 minutos.
> Traza a: spec `local-k8s`, design §4.

- [x] **4.1** Crear `docs/setup/local-k8s.md` con las 6 secciones requeridas: (1) activar K8s en Docker Desktop (Settings → Kubernetes → Apply & Restart), (2) verificar contexto (`kubectl config current-context` → `docker-desktop`), (3) instalar Lens (link a descarga, cómo conectar al contexto `docker-desktop` leyendo `~/.kube/config`), (4) crear namespaces `mobeats-kb-local` y `mobeats-kb-infra` de forma idempotente, (5) instalar `ingress-nginx` con el comando exacto del chart oficial, (6) sección "Gotchas" con el problema de PVC `hostpath` (datos en VM, no en host; `ReadWriteOnce` only; `storageClassName: hostpath`; `kubectl get storageclass` para verificar) — _impl: spec `local-k8s` §setup-documentado + §gotcha-pvc-hostpath-documentado + §lens-configuracion-documentada + §ingress-nginx-documentado, design §4.2 + §4.3 + §4.4_ · _verif: revisión manual — 6 secciones con ítems concretos y comandos ejecutables_

- [x] **4.2** Crear `infra/k8s/namespace.yaml` con los manifests de namespace `mobeats-kb-local` y `mobeats-kb-infra` en formato idempotente (aplicables con `kubectl apply -f`). Referenciar este archivo desde la guía de setup como alternativa al comando one-liner — _impl: spec `local-k8s` §namespace-creado-reproducible_ · _verif: el manifest es YAML válido y puede aplicarse dos veces sin error (`kubectl apply` es idempotente)_ · _(depende de 4.1)_

---

## Fase 5: Task runner — Taskfile completo

> Crea el Taskfile raíz y el del backend. El Taskfile une todo: usa el chart de la Fase 3, el backend de la Fase 2, el cluster de la Fase 4. Por eso esta fase viene después de las tres anteriores.
> Traza a: spec `dev-tooling`, spec `local-k8s` §task-context-muestra-namespace, design §5.

- [x] **5.1** Crear el `Taskfile.yml` raíz con `version: "3"`, variables (`NAMESPACE`, `RELEASE`, `CHART`), y las tareas: `context` (`kubectl config use-context docker-desktop && kubectl get namespaces`), `up` (crea namespace si no existe + `helm dependency update` + `helm upgrade --install` con `values-local.yaml`), `up:minimal` (idem con `values-local-minimal.yaml`), `down` (`helm uninstall --ignore-not-found`), `logs` (`kubectl logs -n {{.NAMESPACE}} -l app.kubernetes.io/name=mobeats-kb --tail=100 --follow=false`), `lint` (delega a `backend:lint`), `test` (delega a `backend:test`). Include de `./apps/backend/Taskfile.yml` — _impl: spec `dev-tooling` §taskfile-raiz-presente + §tarea-up + §tarea-down + §tarea-lint + §tarea-test + §tarea-logs + §cross-platform-windows + §taskfile-includes, design §5.2 + §5.3_ · _verif: `task --list` — código 0 y ≥6 tareas listadas_ · _(depende de 3.3, 4.1)_

- [x] **5.2** Crear `apps/backend/Taskfile.yml` con `version: "3"` y las tareas: `install` (`uv sync`), `lint` (`uv run ruff check .` + `uv run ruff format --check .` + `uv run mypy src` + `uv run lint-imports`), `format` (`uv run ruff format .`), `test` (`uv run pytest -v`). Todas las rutas deben ser compatibles con Windows (no usar `rm -rf`) — _impl: spec `dev-tooling` §taskfile-includes, design §5.2_ · _verif: `task backend:lint` ejecuta sin error sobre el skeleton; `task backend:test` pasa todos los smoke tests_ · _(depende de 2.9)_

- [x] **5.3** Verificar que `task up` instala el chart scaffold en el cluster local sin errores y que `helm list -n mobeats-kb-local` muestra el release `mobeats-kb` con `STATUS: deployed`. Este paso es la verificación de integración de las Fases 1–5 — _impl: design §5.3 ("entregable de B0: `task up` levanta un namespace en el cluster")_ · _verif: `task up` → `helm list -n mobeats-kb-local` muestra `STATUS: deployed`; Lens muestra el namespace con el release_ · _(depende de 5.1, 5.2, 3.1)_ · ✅ **VERIFICADO 2026-06-01**: `task up:minimal` → `STATUS: deployed` (rev 1). Fix aplicado: MinIO forzado a `mode: standalone` (el chart oficial defaultea a distributed/16 pods → el post-install hook excedía el timeout de helm y dejaba el release en `failed`)._

---

## Fase 6: CI/CD — Scaffold GitLab CI

> Crea el pipeline completo con los jobs `lint:backend` y `test:backend` funcionales y los placeholders de build/deploy. Los jobs reales invocan `task backend:lint` y `task backend:test` — los mismos comandos del dev loop. Incluye la verificación de runners que puede estar bloqueada en acceso.
> Traza a: spec `ci-cd-scaffold`, design §7.

- [ ] **6.1** ⚠️ **[Puede estar bloqueada por acceso a la instancia GitLab]** Verificar que existen runners activos en `git.mobeats.com.ar` para el proyecto: `Settings → CI/CD → Runners` en la UI GitLab, o `GET /api/v4/projects/:id/runners`. Si no hay runners → instalar GitLab Runner con K8s executor en el namespace `mobeats-kb-infra` usando el chart oficial de GitLab Runner, y registrarlo contra el proyecto. Confirmar con un pipeline trivial (`echo "ok"`) antes de continuar — _impl: design §7.5 + §7.6 (riesgo R1)_ · _verif: al menos un runner visible con `status: online` en Settings → CI/CD → Runners_

- [x] **6.2** Crear el `.gitlab-ci.yml` raíz con: `stages: [lint, test, build, deploy-staging, qa-gate, deploy-prod]`, `variables: {PYTHON_VERSION: "3.12", UV_VERSION: "latest", IMAGE_REGISTRY: "git.mobeats.com.ar:5050/mobeatsproducts/ai-knowledgebase", IMAGE_TAG: "${CI_COMMIT_REF_SLUG}-${CI_COMMIT_SHORT_SHA}"}`, directiva `include:` apuntando a `.gitlab/ci/lint.yml`, `.gitlab/ci/test.yml`, `.gitlab/ci/build.yml`, `.gitlab/ci/deploy.yml` — _impl: spec `ci-cd-scaffold` §gitlab-ci-yml-presente-y-valido + §stages-definidos + §variables-globales-ci, design §7.4_ · _verif: `yq '.stages' .gitlab-ci.yml` → `[lint, test, build, deploy-staging, qa-gate, deploy-prod]`; `yq '.variables' .gitlab-ci.yml` muestra `PYTHON_VERSION` y `UV_VERSION`_ ✅ VERIFICADO Batch 3

- [x] **6.3** Crear `.gitlab/ci/lint.yml` con el job `lint:backend` (stage `lint`, imagen `ghcr.io/astral-sh/uv:python3.12-bookworm-slim` con helm instalado, script: `cd apps/backend && uv sync && uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports`; regla `rules:changes: [apps/backend/**]` para correr solo cuando cambia el backend) — _impl: spec `ci-cd-scaffold` §job-lint-funcional + §estructura-gitlab-ci-directory, design §7.4_ · _verif: `grep -A5 "lint:backend" .gitlab/ci/lint.yml` muestra los comandos; job falla si hay violaciones de ruff (verificación manual en primera ejecución del pipeline)_ ✅ VERIFICADO Batch 3

- [x] **6.4** Crear `.gitlab/ci/test.yml` con el job `test:backend` (stage `test`, misma imagen que lint, script: `cd apps/backend && uv sync && uv run pytest -v`; `needs: [lint:backend]` para no correr si lint falla) — _impl: spec `ci-cd-scaffold` §job-test-funcional, design §7.4_ · _verif: `grep -A5 "test:backend" .gitlab/ci/test.yml` muestra `uv sync` y `pytest`; job pasa en el skeleton inicial_ · _(depende de 6.2)_ ✅ VERIFICADO Batch 3

- [x] **6.5** Crear `.gitlab/ci/build.yml` con el job `build:api` (stage `build`, placeholder: `script: ["echo 'placeholder — docker build + push al registry, implementar en B3'"]`, `when: manual`) y `.gitlab/ci/deploy.yml` con los jobs `deploy-staging`, `qa-gate`, `deploy-prod` (todos placeholder con `when: manual` y script de echo) — _impl: spec `ci-cd-scaffold` §jobs-placeholder-build-y-deploy, design §7.3_ · _verif: `ls .gitlab/ci/` muestra `lint.yml`, `test.yml`, `build.yml`, `deploy.yml`_ · _(depende de 6.2)_ ✅ VERIFICADO Batch 3

- [ ] **6.6** Validar el pipeline completo: ejecutar una validación de sintaxis del `.gitlab-ci.yml` vía la UI de GitLab (CI/CD → Editor → Validate) o con `curl -X POST "https://git.mobeats.com.ar/api/v4/ci/lint"`. Opcionalmente disparar el pipeline en una rama feature para ver correr `lint:backend` y `test:backend` — _impl: spec `ci-cd-scaffold` §gitlab-ci-yml-presente-y-valido_ · _verif: GitLab responde `status: valid`; si hay runners (6.1), el pipeline corre y `lint:backend` + `test:backend` pasan_ · _(depende de 6.1, 6.3, 6.4, 6.5)_

---

## Fase 7: ADRs, documentación y cierre

> Escribe los 10 ADRs con contenido real (no placeholders), actualiza la arquitectura a v0.2.0, crea el documento de convenciones de naming, y como tarea final re-corre `sdd-init` para activar Strict TDD en B3+. Esta fase puede empezar en paralelo con la Fase 6 (no tiene dependencia de CI), pero debe ser la última en completarse.
> Traza a: spec `adrs-docs`, spec `naming-conventions`, design §8.

- [x] **7.1** Crear `docs/adr/ADR-001-python-fastapi-backend.md` con las secciones `## Estado: Decidido`, `## Contexto`, `## Decisión`, `## Consecuencias`, `## Alternativas descartadas`. MUST mencionar el descarte de Node.js (incompatibilidad con BullMQ + ecosistema RAG Python) y el de Go (ecosistema ML inmaduro) — _impl: spec `adrs-docs` §adrs-decisiones-confirmadas + §adr-001-python-fastapi, design §8 ADR-001_ · _verif: `grep -i "node" docs/adr/ADR-001-python-fastapi-backend.md` retorna al menos una mención_ ✅ VERIFICADO Batch 3 (6 menciones de Node)

- [x] **7.2** Crear `docs/adr/ADR-002-jwt-revocation-redis-blacklist.md` — documenta tokens de vida corta (~15 min) + blacklist Redis indexada por `jti`, TTL de la entrada = exp del token, `AuthPort` consulta firma (JWKS) + blacklist en cada request, decisión fail-closed para revocaciones críticas — _impl: spec `adrs-docs` §adrs-decisiones-confirmadas, design §8 ADR-002_ · _verif: secciones `Estado`, `Contexto`, `Decisión`, `Consecuencias` pobladas; sin contenido `TODO`_ ✅ VERIFICADO Batch 3

- [x] **7.3** Crear `docs/adr/ADR-003-source-config-json-schema.md` — documenta JSON Schema por `source.type`, validación en capa API con Pydantic discriminated unions, schemas versionados en el repo, extensibilidad por tipo — _impl: spec `adrs-docs` §adrs-decisiones-confirmadas, design §8 ADR-003_ · _verif: `grep -l "TODO" docs/adr/ADR-003-source-config-json-schema.md` devuelve vacío_ ✅ VERIFICADO Batch 3

- [x] **7.4** Crear `docs/adr/ADR-008-queue-arq.md` — documenta Arq + Redis como broker, async-native (asyncio), Celery como fallback explícito si Arq presenta limitaciones en B3, descarte de BullMQ por ser Node.js-only — _impl: spec `adrs-docs` §adr-008-arq-queue, design §8 ADR-008_ · _verif: `grep -i "celery\|bullmq" docs/adr/ADR-008-queue-arq.md` retorna ≥2 menciones_ ✅ VERIFICADO Batch 3 (9 Celery + 7 BullMQ = 16 total)

- [x] **7.5** Crear `docs/adr/ADR-010-cicd-gitlab-ci.md` — documenta GitLab CI como plataforma, host `git.mobeats.com.ar`, pipeline de 6 stages, K8s executor + Kaniko/BuildKit para builds sin Docker daemon, riesgo R1 de runners — _impl: spec `adrs-docs` §adrs-decisiones-confirmadas, design §8 ADR-010_ · _verif: secciones requeridas pobladas_ ✅ VERIFICADO Batch 3

- [x] **7.6** Crear `docs/adr/ADR-011-cloudnativepg-official-charts.md` — documenta el uso del operator CloudNativePG (CNCF) para Postgres+pgvector, charts oficiales de OpenSearch, Redis (TODO B1 resolver Q3), MinIO; descarte explícito de Bitnami como alternativa, con la razón técnica (migración a `bitnamilegacy` sin updates de seguridad); nota sobre Q3 (Redis chart aún pendiente) y Q4 (imagen pgvector deferred a B1) — _impl: spec `adrs-docs` §adr-011-cloudnativepg, design §8 ADR-011_ · _verif: `grep -i bitnami docs/adr/ADR-011-*.md` retorna ≥1 mención (documentación del descarte); `grep -ri bitnami charts/` → VACÍO (los charts NO dependen de Bitnami — control de seguridad)_ ✅ VERIFICADO Batch 3 + corrección 2026-06-02 (ADR nombra Bitnami; charts limpios)

- [x] **7.7** Crear `docs/adr/ADR-012-package-manager-uv.md`, `docs/adr/ADR-013-task-runner-taskfile.md`, `docs/adr/ADR-014-monorepo-structure.md`, `docs/adr/ADR-015-local-k8s-docker-desktop-lens.md` — cada uno con las 5 secciones completas, `Estado: Decidido`, y el contenido del design §8 correspondiente. ADR-015 MUST mencionar el descarte de `docker-compose` (rompe paridad local↔prod) y `kind` como alternativa documentada — _impl: spec `adrs-docs` §adrs-decisiones-confirmadas + §estructura-interna-adr + §adr-estado-decidido, design §8 ADR-012 a ADR-015_ · _verif: `grep -A1 "## Estado" docs/adr/*.md | grep -v "Decidido\|Accepted"` devuelve vacío; `ls docs/adr/*.md | wc -l` ≥10_ ✅ VERIFICADO Batch 3 (10 ADRs, todos Decidido, docker-compose y kind en ADR-015)

- [x] **7.8** Crear `docs/conventions/naming.md` con las 5 secciones requeridas: (1) Servicios K8s (prefijo `mobeats-kb-{rol}`, tabla de servicios), (2) Namespaces (`mobeats-kb-{local,staging,prod,infra}`), (3) Labels K8s (los 5 labels `app.kubernetes.io/` + `mobeats.io/env`), (4) Tags de imagen (patrón `{registry}/{project}/{service}:{semver}-{branch}-{shortSHA}` en CI; `:local` en dev; `:latest` PROHIBIDO en charts), (5) ADRs (formato `ADR-{NNN}-{slug}.md`, tres dígitos, kebab-case, en `docs/adr/`) — _impl: spec `naming-conventions` §convenciones-documentadas + §formato-adrs, design §6_ · _verif: revisión manual — 5 secciones con ejemplos concretos_ ✅ VERIFICADO Batch 3

- [x] **7.9** Actualizar `docs/architecture/mobeats-knowledgebase-architecture.md` a la versión `v0.2.0`: actualizar el número de versión en el encabezado, agregar/actualizar la tabla de equivalencias por entorno (local vs AWS), marcar como obsoleto el modelo `docker-compose local` (derogado por ADR-015), marcar como obsoleto el RBAC en Node.js separado (derogado por la arquitectura hexagonal Python), actualizar la sección de infra para reflejar CloudNativePG + charts oficiales. Verificar que `grep -n "boto3\|@aws-sdk" docs/architecture/mobeats-knowledgebase-architecture.md` devuelve vacío fuera del contexto de adaptadores — _impl: spec `adrs-docs` §arquitectura-docs-actualizada, design §10 (trazabilidad y alineación)_ · _verif: la versión `v0.2.0` es visible en el encabezado del documento; `grep "docker-compose" docs/architecture/mobeats-knowledgebase-architecture.md` muestra la referencia marcada como obsoleta o eliminada_ ✅ VERIFICADO Batch 3

- [x] **7.10** **[TAREA FINAL DE B0]** Re-correr `sdd-init` en este repositorio para que detecte el `pytest` recién instalado y active **Strict TDD Mode** en B3+. Sin este paso, los bloques de implementación (B3+) arrancan sin la disciplina TDD que el proyecto requiere — _impl: proposal §R4 + §Q5, design §2.6 nota Strict TDD, design §9 Q5_ · _verif: `sdd-init` reporta `strict_tdd: true` en el contexto del proyecto; el resultado queda guardado en engram bajo `sdd-init/ai-knowledgebase`_ · _(depende de 2.2 — pytest debe estar instalado y detectable)_ · ✅ **VERIFICADO 2026-06-02**: `strict_tdd: true` en `openspec/config.yaml` + engram (`sdd-init/ai-knowledgebase`, `sdd/ai-knowledgebase/testing-capabilities`). Test runner: `uv run pytest`._

---

## Definición de Done de B0

Esta checklist es el criterio de salida del bloque. B0 está completo cuando **todos** los ítems están tachados.

- [ ] **Estructura de repo:** `ls` de la raíz muestra `apps/`, `charts/`, `infra/`, `docs/`, `.gitlab/`, `scripts/`, `Taskfile.yml`, `.gitignore`, `README.md`
- [ ] **Backend hexagonal:** `python -c "import mobeats_kb.domain, mobeats_kb.ports, mobeats_kb.application, mobeats_kb.api, mobeats_kb.rag"` sin ImportError; los 6 puertos están definidos como ABC
- [ ] **Import-linter:** `uv run lint-imports` en `apps/backend/` — código 0; las reglas hexagonales están activas y verificadas
- [ ] **Tests de smoke:** `uv run pytest apps/backend/ -v` — todos pasan; `GET /health` retorna `{"status": "ok"}`
- [ ] **Task runner:** `task --list` lista ≥6 tareas; `task lint` y `task test` pasan sobre el skeleton
- [ ] **task up:** `task up` instala el chart umbrella en el cluster local; `helm list -n mobeats-kb-local` muestra `STATUS: deployed`; Lens muestra el namespace
- [ ] **Helm chart:** `helm lint charts/mobeats-kb/` — código 0; `grep -ri bitnami charts/mobeats-kb/Chart.yaml` devuelve vacío; valores de swap `enabled/external` coherentes en local/aws
- [ ] **CI/CD:** `.gitlab-ci.yml` es sintácticamente válido (GitLab CI Editor); jobs `lint:backend` + `test:backend` definidos y funcionales; 4 stages de `build` a `deploy-prod` con placeholders
- [ ] **10 ADRs:** `ls docs/adr/*.md | wc -l` ≥10; todos tienen `Estado: Decidido`; `grep -l "TODO" docs/adr/*.md` devuelve vacío
- [ ] **Arquitectura doc v0.2.0:** encabezado muestra `v0.2.0`; tabla de equivalencias local/AWS presente; sin referencias obsoletas a `docker-compose` como entorno local primario
- [ ] **Convenciones de naming:** `docs/conventions/naming.md` existe con 5 secciones y ejemplos concretos
- [ ] **K8s local doc:** `docs/setup/local-k8s.md` existe con las 6 secciones incluyendo el gotcha de PVC `hostpath`
- [ ] **sdd-init re-corrido:** Strict TDD Mode activo detectado → `strict_tdd: true` en el contexto del proyecto; listo para B3+

---

> **Nota sobre Q3 (Redis chart) y Q4 (imagen pgvector):** estas decisiones están **DEFERRED a B1**. En B0 el Chart.yaml declara el slot de Redis con un comentario `# TODO B1: evaluar Valkey vs Redis community chart` y el `postgres-cluster.yaml` template está comentado pendiente de resolución de imagen pgvector. B0 no resuelve estas dependencias concretas — solo deja los TODOs documentados para que B1 los cierre antes del primer deploy real.

---
RESULT CONTRACT
- status: complete
- executive_summary: Checklist de implementación para Bloque 0 — 7 fases, 33 tareas, con trazabilidad a los 8 specs y al design; dependencias explícitas; decisiones Q1–Q5 incorporadas; Redis/pgvector deferred a B1 con TODOs documentados; import-linter con nombre correcto `opensearchpy`; cierra con re-ejecución de sdd-init para activar Strict TDD
- artifacts: openspec/changes/bloque-0-fundacion/tasks.md
- next_recommended: sdd-apply for bloque-0-fundacion (first batch)
- risks: 6.1 puede estar bloqueada por acceso a la instancia GitLab (riesgo R1 del proposal); Q3 Redis chart y Q4 pgvector image deferred a B1; R2 RAM contention en Windows mitigada por values-local-minimal
- skill_resolution: none
