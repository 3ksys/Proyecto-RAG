# Spec: adrs-docs

> **Capability:** `adrs-docs`
> **Origen:** `openspec/changes/bloque-0-fundacion/specs/adrs-docs/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-0-fundacion`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)

## Requirements

### Requirement: adrs-decisiones-confirmadas
Por cada decisión confirmada del proyecto SHALL existir un archivo ADR en `docs/adr/` siguiendo el formato `ADR-{NNN}-{slug}.md`. Las decisiones confirmadas que DEBEN estar documentadas como ADR al cierre de B0 son exactamente las siguientes diez:

| ADR | Decisión | Archivo esperado |
|-----|----------|-----------------|
| AD-001 | Backend: Python + FastAPI | `ADR-001-python-fastapi-backend.md` |
| AD-002 | Revocación JWT: blacklist Redis + tokens vida corta | `ADR-002-jwt-revocation-redis-blacklist.md` |
| AD-003 | Config schema por `source.type`: JSON Schema | `ADR-003-source-config-json-schema.md` |
| AD-008 | Cola: Arq (Celery fallback) | `ADR-008-queue-arq.md` |
| AD-010 | CI/CD: GitLab CI | `ADR-010-cicd-gitlab-ci.md` |
| — | Infra: CloudNativePG + charts oficiales (sin Bitnami) | `ADR-011-cloudnativepg-official-charts.md` |
| — | Package manager: uv | `ADR-012-package-manager-uv.md` |
| — | Task runner: Taskfile (go-task) | `ADR-013-task-runner-taskfile.md` |
| — | Estructura: monorepo | `ADR-014-monorepo-structure.md` |
| — | K8s local: Docker Desktop + Lens | `ADR-015-local-k8s-docker-desktop-lens.md` |

#### Scenario: los diez ADRs existen en docs/adr/
- **GIVEN** el directorio `docs/adr/` post-B0
- **WHEN** se listan sus contenidos
- **THEN** existen exactamente los diez archivos de la tabla (o más, no menos); ninguno está ausente
- _Verificación:_ `ls docs/adr/ | sort` muestra los diez archivos; un test de fixture en CI puede verificar la existencia de cada path esperado

---

### Requirement: estructura-interna-adr
Cada ADR SHALL seguir la estructura de secciones: `# ADR-NNN: Título`, `## Estado`, `## Contexto`, `## Decisión`, `## Consecuencias`, `## Alternativas descartadas`. MUST tener al menos las secciones `Estado`, `Contexto`, `Decisión` y `Consecuencias` pobladas con contenido real (no placeholders vacíos).

#### Scenario: estructura mínima de un ADR
- **GIVEN** cualquier archivo `ADR-*.md` en `docs/adr/`
- **WHEN** se parsea su contenido
- **THEN** contiene los headings `## Estado`, `## Contexto`, `## Decisión`, `## Consecuencias`; ninguno tiene el cuerpo vacío o con texto `TODO`
- _Verificación:_ `grep -l "TODO" docs/adr/*.md` devuelve vacío (ningún ADR tiene contenido pendiente)

---

### Requirement: adr-estado-decidido
Todos los ADRs creados en B0 SHALL tener `## Estado` con el valor `Decidido` (o `Accepted`). No MUST crearse ADRs con estado `Propuesto` o `Deprecado` en B0, porque estas decisiones ya estaban confirmadas antes de comenzar el bloque.

#### Scenario: todos los ADRs tienen estado Decidido
- **GIVEN** todos los archivos en `docs/adr/` creados en B0
- **WHEN** se inspeccionan sus secciones `## Estado`
- **THEN** el valor es `Decidido` o `Accepted` en todos ellos; ninguno dice `Propuesto`, `En revisión` o `Deprecado`
- _Verificación:_ `grep -A1 "## Estado" docs/adr/*.md | grep -v "Decidido\|Accepted"` devuelve vacío

---

### Requirement: adr-001-python-fastapi
El ADR `ADR-001-python-fastapi-backend.md` SHALL documentar: el contexto (proyecto de RAG en Python, necesidad de API REST con soporte OpenAPI nativo), la decisión (Python 3.12 + FastAPI), y las consecuencias (uv como gestor, mypy strict, ruff como linter, pytest como runner). MUST mencionar la razón por la cual se descartó Node.js (que BullMQ es Node-only y Arq ya resuelve la cola en Python).

#### Scenario: ADR-001 menciona el descarte de Node.js
- **GIVEN** el archivo `docs/adr/ADR-001-python-fastapi-backend.md`
- **WHEN** se lee la sección `## Alternativas descartadas`
- **THEN** menciona Node.js y la razón de descarte (incompatibilidad con el ecosistema Python RAG y la cola Arq)
- _Verificación:_ `grep -i "node" docs/adr/ADR-001-python-fastapi-backend.md` retorna al menos una mención

---

### Requirement: adr-008-arq-queue
El ADR `ADR-008-queue-arq.md` SHALL documentar: el contexto (necesidad de cola para trabajos async de ingesta/generación, el backend es Python), la decisión (Arq sobre Redis como broker), las consecuencias (workers async, dead-letter a implementar en B3), y la alternativa descartada (BullMQ, que es Node.js-only). MUST indicar Celery como fallback explícito si Arq presenta limitaciones en B3.

#### Scenario: ADR-008 documenta Celery como fallback
- **GIVEN** el archivo `docs/adr/ADR-008-queue-arq.md`
- **WHEN** se lee la sección `## Decisión` o `## Consecuencias`
- **THEN** menciona Celery como alternativa de fallback en caso de que Arq presente limitaciones, y documenta BullMQ como opción descartada por ser Node.js-only
- _Verificación:_ `grep -i "celery\|bullmq" docs/adr/ADR-008-queue-arq.md` retorna al menos dos matches

---

### Requirement: adr-011-cloudnativepg
El ADR `ADR-011-cloudnativepg-official-charts.md` SHALL documentar: la decisión de usar CloudNativePG operator (no Bitnami) para Postgres+pgvector, OpenSearch official chart (no Bitnami), Redis official chart (no Bitnami) y MinIO official chart. MUST explicar el razonamiento: los charts de Bitnami no siempre están alineados con las últimas versiones de operadores como CloudNativePG que tienen CRDs propios.

#### Scenario: ADR-011 documenta el rechazo de Bitnami
- **GIVEN** el archivo `docs/adr/ADR-011-cloudnativepg-official-charts.md`
- **WHEN** se lee la sección `## Alternativas descartadas`
- **THEN** menciona Bitnami explícitamente y la razón de descarte
- _Verificación:_ `grep -i "bitnami" docs/adr/ADR-011-cloudnativepg-official-charts.md` retorna al menos una mención en el contexto de alternativas descartadas

---

### Requirement: arquitectura-docs-actualizada
El archivo `docs/architecture/mobeats-knowledgebase-architecture.md` SHALL ser actualizado a la versión `v0.2.0` reflejando el pivote a arquitectura cloud-agnostic + Kubernetes-native. MUST actualizar la tabla de equivalencias por entorno (local vs AWS) y eliminar o marcar como obsoleta cualquier referencia a una arquitectura AWS-acoplada (uso directo de SDKs de AWS fuera de adaptadores).

#### Scenario: documento de arquitectura refleja el pivote cloud-agnostic
- **GIVEN** el archivo `docs/architecture/mobeats-knowledgebase-architecture.md`
- **WHEN** se revisa su contenido
- **THEN** la versión es `v0.2.0`, contiene la tabla de equivalencias local/AWS, y no contiene referencias a `boto3` o `@aws-sdk` fuera del contexto de adaptadores hexagonales
- _Verificación:_ `grep -n "boto3\|@aws-sdk" docs/architecture/mobeats-knowledgebase-architecture.md` devuelve vacío o solo referencias en el contexto de adaptadores; versión visible en el encabezado del documento
