# Delta for ci-cd-scaffold

Base: `openspec/specs/ci-cd-scaffold/spec.md`. Carril **Chico** (sin migración, sin capability
nueva, sin auth/RLS): spec delta + tasks inline, sin `proposal` ni `design`.

**Por qué esta capability.** Ningún spec de `openspec/specs/` nombraba el gate de citas
(`scripts/check-spec-citations.py`, job de `.gitlab/ci/lint.yml` y tarea de `Taskfile.yml`): era un
gate de CI sin requirement. `ci-cd-scaffold` es la capability de los jobs de lint de CI, y el gate
corre ahí. Se AGREGA un requirement; ninguno existente cambia.

**Problema.** `CITATION_RE` exigía `:_` inmediatamente después de la herramienta. Las líneas con
calificador —`_Verificación pytest (unit):_`, `(integración, testcontainers):_`,
`(existente, sin renombrar):_`— no matcheaban y su cita desaparecía del corpus. Medido el
2026-10-21: **161 citas** que el gate daba por OK sin mirarlas. No es un fallo visible: es un falso
negativo, indistinguible de "ninguna cita nueva sin resolver".

**Fuera de alcance (limitación conocida, no se cierra acá).** El checker lee línea por línea: si los
nombres van en la línea siguiente al marcador, o si el calificador se parte en dos líneas, la cita
sigue fuera del corpus. Está documentado en el docstring de `scripts/check-spec-citations.py`.

## ADDED Requirements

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
