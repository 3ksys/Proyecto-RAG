# Spec: ci-cd-scaffold

> **Capability:** `ci-cd-scaffold`
> **Origen:** `openspec/changes/bloque-0-fundacion/specs/ci-cd-scaffold/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-0-fundacion`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** (ninguna)
> **Modificado por `gate-de-citas-con-calificador`** (carril Chico, archivado el 2026-10-21). **Agregó 1**: `gate-de-citas-ve-lineas-de-verificacion-calificadas` (el gate de citas `scripts/check-spec-citations.py` extrae las líneas `_Verificación <herramienta> (calificador):_`; antes ningún requirement nombraba ese gate).
> Delta de origen: `openspec/changes/archive/2026-10-21-gate-de-citas-con-calificador/specs/ci-cd-scaffold/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-21-gate-de-citas-con-calificador/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/gate-de-citas-con-calificador/archive-report` (Engram).

## Requirements

### Requirement: gitlab-ci-yml-presente-y-valido
El archivo `.gitlab-ci.yml` SHALL existir en la raíz del repositorio y ser un pipeline GitLab CI válido. MUST poder validarse sintácticamente con la API de linting de GitLab (`POST /ci/lint`) o con el CI lint tool de la instancia. El archivo MUST usar `include` para separar jobs por stage en archivos bajo `.gitlab/ci/`.

#### Scenario: pipeline válido según gitlab-ci lint
- **GIVEN** el archivo `.gitlab-ci.yml` en la raíz
- **WHEN** se valida con `gitlab-ci-lint` (herramienta CLI o endpoint API)
- **THEN** la respuesta indica `status: valid`; no hay errores de sintaxis YAML ni referencias a jobs inexistentes
- _Verificación:_ `gitlab-ci-lint .gitlab-ci.yml` (si la herramienta está disponible en el runner) o validación manual vía la UI de GitLab → CI/CD → Editor

---

### Requirement: stages-definidos
El `.gitlab-ci.yml` SHALL declarar exactamente los siguientes stages en orden: `lint`, `test`, `build`, `deploy-staging`, `qa-gate`, `deploy-prod`. Los stages de `build` a `deploy-prod` MUST tener solo jobs placeholder en B0 (con `script: echo "placeholder"`); los stages `lint` y `test` MUST tener jobs reales y funcionales.

#### Scenario: seis stages declarados en orden correcto
- **GIVEN** el `.gitlab-ci.yml`
- **WHEN** se parsea la clave `stages`
- **THEN** la lista contiene exactamente `[lint, test, build, deploy-staging, qa-gate, deploy-prod]` en ese orden
- _Verificación:_ `yq '.stages' .gitlab-ci.yml` devuelve la lista en ese orden exacto

---

### Requirement: job-lint-funcional
El stage `lint` SHALL contener al menos un job real llamado `lint:backend` que ejecute `ruff check apps/backend/src/` y `helm lint charts/mobeats-kb/`. Este job MUST fallar si cualquiera de los dos linters reporta error. SHOULD usar una imagen Docker con Python 3.12 y helm instalados.

#### Scenario: job lint:backend detecta violación de ruff
- **GIVEN** un archivo Python con una violación de ruff en `apps/backend/src/`
- **WHEN** el pipeline corre el job `lint:backend`
- **THEN** el job falla con código de salida no-cero y el log muestra el error de ruff
- _Verificación:_ el job `lint:backend` está definido en `.gitlab-ci.yml` o en el archivo incluido; ejecuta `ruff check` y `helm lint` (verificación de contenido del job)

---

### Requirement: job-test-funcional
El stage `test` SHALL contener al menos un job real llamado `test:backend` que ejecute `uv sync && pytest apps/backend/ -v`. Este job MUST fallar si pytest reporta tests fallidos. SHOULD usar la misma imagen que `lint:backend` o una derivada.

#### Scenario: job test:backend corre la suite de tests
- **GIVEN** la suite de tests en `apps/backend/tests/`
- **WHEN** el pipeline corre el job `test:backend`
- **THEN** pytest ejecuta todos los tests; si alguno falla, el job falla; si todos pasan, el job pasa con código 0
- _Verificación:_ el job `test:backend` está definido con los comandos `uv sync` y `pytest`; se puede verificar el contenido del archivo de CI con `grep -A5 "test:backend" .gitlab/ci/test.yml`

---

### Requirement: jobs-placeholder-build-y-deploy
Los jobs de los stages `build`, `deploy-staging`, `qa-gate`, `deploy-prod` SHALL existir como placeholders en B0 para que el pipeline sea ejecutable de punta a punta sin fallar. Cada job placeholder MUST tener `script: ["echo 'placeholder — implementar en B1+'"]` y SHOULD tener `when: manual` para los jobs de deploy.

#### Scenario: pipeline placeholder ejecuta de punta a punta
- **GIVEN** el pipeline con jobs placeholder para los stages 3-6
- **WHEN** se dispara manualmente en GitLab
- **THEN** los jobs `lint:backend` y `test:backend` corren realmente; los jobs de build y deploy muestran el mensaje placeholder y pasan; el pipeline completo termina en estado `passed`
- _Verificación:_ ejecución manual del pipeline en la instancia GitLab; en CI se verifica que los archivos de jobs existen: `ls .gitlab/ci/`

---

### Requirement: estructura-gitlab-ci-directory
El directorio `.gitlab/ci/` SHALL contener archivos YAML separados por dominio: al menos `lint.yml` y `test.yml`. El `.gitlab-ci.yml` raíz MUST usar la directiva `include:` para referenciarlos con rutas locales.

#### Scenario: archivos de CI separados y referenciados
- **GIVEN** el directorio `.gitlab/ci/`
- **WHEN** se listan sus contenidos
- **THEN** existen al menos `lint.yml` y `test.yml`; el `.gitlab-ci.yml` raíz los incluye con `include: [{local: .gitlab/ci/lint.yml}, {local: .gitlab/ci/test.yml}]` o equivalente
- _Verificación:_ `ls .gitlab/ci/` muestra los archivos; `grep "include:" .gitlab-ci.yml` muestra referencias locales

---

### Requirement: variables-globales-ci
El `.gitlab-ci.yml` SHALL definir variables globales mínimas: `PYTHON_VERSION: "3.12"` y `UV_VERSION: "latest"` (o versión pinneada). Estas variables SHOULD ser consumidas por los jobs para garantizar versiones consistentes.

#### Scenario: variables de entorno definidas
- **GIVEN** el `.gitlab-ci.yml`
- **WHEN** se parsea la sección `variables`
- **THEN** contiene `PYTHON_VERSION` y `UV_VERSION` con valores asignados
- _Verificación:_ `yq '.variables' .gitlab-ci.yml` muestra ambas variables

---

### Requirement: gate-de-citas-ve-lineas-de-verificacion-calificadas

El gate de citas de spec (`scripts/check-spec-citations.py`) MUST extraer como cita tipada toda
línea `_Verificación <herramienta>:_` con `<herramienta>` en `pytest`, `vitest` o `playwright`
(sin distinguir mayúsculas), **tenga o no** un único calificador entre paréntesis entre la
herramienta y `:_` (`_Verificación pytest (integración, testcontainers):_`). La cita extraída de
una línea calificada MUST ser idéntica —misma herramienta, mismo primer nombre `test_…` del
cuerpo— a la de su forma sin calificar.

El gate MUST NOT tratar como cita tipada una línea donde lo que hay entre la herramienta y `:_` no
es un paréntesis, ni una línea `_Verificación:_` sin herramienta, ni un paréntesis que precede a la
herramienta.

#### Scenario: una línea calificada entra al corpus

- **GIVEN** un spec con `_Verificación pytest (unit):_`, `pytest (integración, testcontainers):_`, `vitest (existente, sin renombrar):_`, `Playwright (misma medición):_` y `pytest (mutación obligatoria):_`, cada uno seguido de un nombre `test_…`
- **WHEN** el checker recolecta las citas
- **THEN** las cinco aparecen, con la herramienta en minúsculas y el nombre citado
- _Verificación pytest (unit):_ `test_qualified_verification_lines_are_extracted`

#### Scenario: el calificador no cambia qué se extrae

- **GIVEN** la misma línea de verificación con y sin `(unit, función pura)`, con un segundo nombre entre backticks en el cuerpo
- **WHEN** el checker recolecta las citas
- **THEN** ambas producen la misma `(herramienta, nombre)`, y solo cuenta el primer nombre
- _Verificación pytest (unit):_ `test_a_qualified_line_extracts_the_same_citation_as_its_unqualified_form`

#### Scenario: un paréntesis que no es el calificador no fabrica citas

- **GIVEN** `_Verificación:_ (pytest) …`, `_Verificación pytest sin calificar):_ …`, `_Verificación (unit) pytest:_ …` y `Ver la nota (pytest):_ …`
- **WHEN** el checker recolecta las citas
- **THEN** ninguna de esas líneas produce una cita
- _Verificación pytest (unit):_ `test_a_parenthetical_that_is_not_the_qualifier_is_not_mis_extracted`

#### Scenario: los specs reales tienen citas calificadas en el corpus

- **GIVEN** `openspec/specs/rag-evaluation/spec.md`, que cita su test de reporte con `_Verificación pytest (unit):_`
- **WHEN** el checker recolecta las citas del árbol real
- **THEN** `test_report_contains_config_models_dataset_hash_and_per_turn_metrics` figura como cita de `rag-evaluation`
- _Verificación pytest (unit):_ `test_the_real_tree_has_qualified_citations_in_the_corpus`
