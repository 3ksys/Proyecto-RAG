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
> **Modificado por `gate-de-citas-multilinea`** (carril Chico, archivado el 2026-10-21). **Agregó 1**: `gate-de-citas-lee-citas-multilinea` (el gate de citas lee el cuerpo de una cita en las líneas siguientes al marcador y une un calificador partido en dos líneas; un marcador entre backticks es una mención y `citaba` es historia de la cita).
> Delta de origen: `openspec/changes/archive/2026-10-21-gate-de-citas-multilinea/specs/ci-cd-scaffold/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-21-gate-de-citas-multilinea/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/gate-de-citas-multilinea/archive-report` (Engram).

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
El `.gitlab-ci.yml` SHALL declarar exactamente los siguientes stages en orden: `lint`, `test`, `build`, `infra-plan`, `infra-apply`, `cluster-addons`, `deploy-staging`, `qa-gate`, `deploy-prod`. Los stages `lint`, `test`, `build`, `infra-plan`, `infra-apply`, `cluster-addons` y `deploy-staging` MUST tener jobs reales; solo `qa-gate` y `deploy-prod` siguen siendo placeholders (ver §jobs-placeholder-build-y-deploy).

(Previously: seis stages — `lint`, `test`, `build`, `deploy-staging`, `qa-gate`, `deploy-prod` — con todo lo posterior a `test` como placeholder de B0. Los stages `infra-*` y `cluster-addons` se agregaron con Terraform y los add-ons del cluster, y `build`/`deploy-staging` pasaron a tener jobs reales.)

#### Scenario: nueve stages declarados en orden correcto
- **GIVEN** el `.gitlab-ci.yml`
- **WHEN** se parsea la clave `stages`
- **THEN** la lista contiene exactamente `[lint, test, build, infra-plan, infra-apply, cluster-addons, deploy-staging, qa-gate, deploy-prod]` en ese orden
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
Los jobs `qa-gate` (stage `qa-gate`) y `deploy-prod` (stage `deploy-prod`) SHALL existir como placeholders para que el pipeline sea ejecutable de punta a punta sin fallar. Cada job placeholder MUST tener un `script` que solo hace `echo` de un mensaje placeholder y MUST tener `when: manual`. Los demás stages ya NO son placeholders: `build` tiene `build:api` y `build:frontend`, `infra-plan`/`infra-apply` los jobs de Terraform (`plan:*`, `apply:*`), `cluster-addons` los de `addons.yml`, y `deploy-staging` tiene `deploy:dev` y los jobs operativos de dev (`.gitlab/ci/build.yml`, `infra.yml`, `addons.yml`, `deploy.yml`).

(Previously: `build`, `deploy-staging`, `qa-gate` y `deploy-prod` eran todos placeholders de B0.)

#### Scenario: pipeline placeholder ejecuta de punta a punta
- **GIVEN** el pipeline con jobs placeholder solo en los stages `qa-gate` y `deploy-prod`
- **WHEN** se disparan manualmente en GitLab
- **THEN** `qa-gate` y `deploy-prod` muestran el mensaje placeholder y pasan sin desplegar nada
- _Verificación:_ `grep -n -A7 "^qa-gate:\|^deploy-prod:" .gitlab/ci/deploy.yml` muestra `when: manual` y un `script` que solo hace `echo "placeholder …"` (verificado 2026-12-15); ningún otro job de `.gitlab/ci/*.yml` es placeholder.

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

---

### Requirement: gate-de-citas-lee-citas-multilinea

Cuando una línea abre una cita tipada (`_Verificación <herramienta>:_`, con o sin calificador) y su
cuerpo en esa misma línea no tiene ningún nombre entre backticks, el gate MUST seguir leyendo el
cuerpo en las líneas siguientes hasta un corte —línea en blanco, item nuevo de lista (`- `, `* `,
`+ `, numerado), encabezado, línea `**GIVEN/WHEN/THEN/AND**`, fence de código u otro marcador
`_Verificación`— o hasta un tope de `MAX_CONTINUATION_LINES` líneas. Un calificador abierto al
final de la línea MUST unirse con las líneas siguientes hasta cerrar en `):_`, con el mismo tope.
La cita MUST reportarse en el número de línea del marcador.

El gate MUST NOT mirar la línea siguiente cuando el cuerpo de la propia línea ya tiene nombres
(sea o no `test_…` el primero), MUST NOT extraer ninguna cita de un marcador citado entre backticks
(una mención en prosa) —ni de su propia línea ni por continuación; si más adelante en la misma línea
hay un marcador real, la cita MUST ser de ése—, y MUST tratar `citaba` como historia de la cita, no como cita.

`citaba` MUST excluir SOLO el nombre que gobierna —el nombre entre backticks que le sigue
inmediatamente, aunque caiga al principio de la línea siguiente— y MUST NOT excluir nada más: un
nombre vivo después de la historia, en la misma línea, MUST seguir siendo la cita, y un `citaba` que
no gobierna ningún nombre MUST NOT negarle la continuación al cuerpo. La línea donde aparece el
nombre gobernado MUST terminar la continuación (lo de abajo es el relato del test retirado), y un
marcador cuyo único nombre en su propia línea es el gobernado no produce cita ni toma continuación.

#### Scenario: los nombres en la línea siguiente se extraen en la línea del marcador

- **GIVEN** `_Verificación pytest (integración):_` solo en la línea 2 y `` `test_…` `` en la 3
- **WHEN** el checker recolecta las citas
- **THEN** la cita es ese nombre, con herramienta `pytest`, reportada en la línea 2
- _Verificación pytest (unit):_ `test_names_on_the_line_after_the_marker_are_extracted_at_the_marker_line`

#### Scenario: la continuación abarca varias líneas

- **GIVEN** un marcador seguido de dos líneas de prosa y el nombre en la tercera
- **WHEN** el checker recolecta las citas
- **THEN** la cita es ese nombre, y solo el primero cuenta
- _Verificación pytest (unit):_ `test_the_continuation_spans_several_lines_until_a_name_appears`

#### Scenario: cada corte termina la continuación

- **GIVEN** un marcador vacío seguido de una línea en blanco, un bullet, un item numerado, un encabezado, una línea `**THEN**`/`**AND**` o un fence, y un nombre después del corte
- **WHEN** el checker recolecta las citas
- **THEN** no se extrae ninguna cita
- _Verificación pytest (unit):_ `test_each_stop_condition_ends_the_continuation`

#### Scenario: otro marcador termina la continuación y conserva su propia cita

- **GIVEN** un marcador `pytest` vacío seguido de un marcador `vitest` vacío y un nombre
- **WHEN** el checker recolecta las citas
- **THEN** la única cita es del segundo marcador, en su línea
- _Verificación pytest (unit):_ `test_another_marker_ends_the_continuation_and_keeps_its_own_citation`

#### Scenario: la continuación tiene tope

- **GIVEN** un nombre a `MAX_CONTINUATION_LINES` líneas del marcador y otro una línea más abajo
- **WHEN** el checker recolecta las citas
- **THEN** solo se extrae el primero
- _Verificación pytest (unit):_ `test_the_continuation_is_bounded`

#### Scenario: un calificador partido en dos líneas se extrae

- **GIVEN** `_Verificación pytest (integración, … requiere Docker y` y en la línea siguiente `` `KB_REQUIRE_INTEGRATION=1`):_ `test_…` ``, y otro calificador partido con el nombre en una tercera línea
- **WHEN** el checker recolecta las citas
- **THEN** ambos producen su cita en la línea del marcador
- _Verificación pytest (unit):_ `test_a_qualifier_split_across_two_lines_is_extracted`

#### Scenario: un calificador que nunca cierra no se come el archivo

- **GIVEN** un `(` abierto que cierra recién después de `MAX_CONTINUATION_LINES` líneas
- **WHEN** el checker recolecta las citas
- **THEN** no se extrae ninguna cita
- _Verificación pytest (unit):_ `test_a_split_qualifier_is_bounded`

#### Scenario: una cita en la misma línea no cambia

- **GIVEN** un marcador con `test_same_line` en su línea, y otro cuyo primer nombre es `QueryRequest`, cada uno con un `test_…` en la línea de abajo
- **WHEN** el checker recolecta las citas
- **THEN** la única cita es `test_same_line`, en su línea
- _Verificación pytest (unit):_ `test_a_same_line_citation_is_unchanged`

#### Scenario: un marcador entre backticks es una mención

- **GIVEN** una nota que dice "la base tiene **8** líneas `` `_Verificación pytest:_` ``" y un `test_…` en la línea de abajo; y otra línea con el marcador entre backticks y un `test_…` entre backticks en esa MISMA línea
- **WHEN** el checker recolecta las citas
- **THEN** no se extrae ninguna cita
- _Verificación pytest (unit):_ `test_a_marker_quoted_in_inline_code_takes_no_continuation`
- _Verificación pytest (unit):_ `test_a_quoted_marker_produces_no_citation_even_with_a_name_on_its_own_line`

#### Scenario: un marcador real después de una mención en la misma línea se extrae

- **GIVEN** una línea con un marcador `vitest` entre backticks y, más adelante, un marcador `pytest` real con su nombre; y otra con la mención primero y un marcador real vacío cuyo nombre está en la línea de abajo
- **WHEN** el checker recolecta las citas
- **THEN** cada línea produce la cita de su marcador REAL —herramienta, cuerpo y continuación—, no la de la mención
- _Verificación pytest (unit):_ `test_a_real_marker_after_a_quoted_one_on_the_same_line_is_extracted`

#### Scenario: `citaba` es historia, no cita

- **GIVEN** `**SIN VERIFICAR.** Lo citaba` con el nombre retirado abajo; un cuerpo que es un comando seguido de "(Corregido: citaba `` `test_…` ``)"; y una continuación `` `test_live_name` — … (Previously: citaba `test_old_name`) ``
- **WHEN** el checker recolecta las citas
- **THEN** las dos primeras no producen cita y la tercera produce `test_live_name`
- _Verificación pytest (unit):_ `test_a_historical_citaba_mention_is_not_taken_as_the_continuation_citation`

#### Scenario: `citaba` excluye solo el nombre que gobierna

- **GIVEN** una continuación "antes citaba `` `test_…` ``; ahora `` `test_…` ``", y otra "(Previously: citaba `` `test_…` ``, renombrado a `` `test_…` ``)"
- **WHEN** el checker recolecta las citas
- **THEN** cada una produce el nombre vivo, el que va después de la historia, en la línea del marcador
- _Verificación pytest (unit):_ `test_a_live_name_after_a_citaba_mention_on_a_continuation_line_is_extracted`

#### Scenario: un `citaba` sin nombre gobernado no bloquea la continuación

- **GIVEN** un cuerpo "citaba la capa equivocada; ahora:" con el nombre vivo en la línea de abajo; un cuerpo con el nombre gobernado y otro vivo en la misma línea; y un cuerpo cuyo único nombre es el gobernado, con un `test_…` abajo
- **WHEN** el checker recolecta las citas
- **THEN** las dos primeras producen su nombre vivo y la tercera no produce cita
- _Verificación pytest (unit):_ `test_citaba_in_a_marker_body_without_a_governed_name_does_not_block_the_continuation`

#### Scenario: la línea que resuelve la historia termina la continuación

- **GIVEN** "Lo citaba" al final de la línea del marcador, el nombre retirado al principio de la siguiente, y otro nombre retirado ("renombrado desde …") una línea más abajo
- **WHEN** el checker recolecta las citas
- **THEN** no se extrae ninguna cita
- _Verificación pytest (unit):_ `test_the_line_that_resolves_a_citaba_mention_ends_the_continuation`

#### Scenario: los specs reales tienen citas multilínea en el corpus

- **GIVEN** `openspec/specs/api-endpoints/spec.md`, con una cita de nombre en la línea siguiente y otra de calificador partido
- **WHEN** el checker recolecta las citas del árbol real
- **THEN** las dos figuran como citas de `api-endpoints`
- _Verificación pytest (unit):_ `test_the_real_tree_has_multiline_citations_in_the_corpus`
