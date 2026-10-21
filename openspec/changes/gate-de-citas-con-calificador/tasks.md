# Tasks — `gate-de-citas-con-calificador`

Carril **Chico** (sin migración, sin capability nueva, sin auth/RLS; ningún cambio en `src/`).
Fuente autoritativa: `specs/ci-cd-scaffold/spec.md` (ADDED
`gate-de-citas-ve-lineas-de-verificacion-calificadas`). Un solo lote, escritor único.

- **Strict TDD**: cada unidad arranca con su test en RED observado (fallo por aserción, exit 1; nunca
  por colección) y recién después GREEN.
- EOL por archivo: `scripts/check-spec-citations.py` y `openspec/specs/identity-provisioning/spec.md`
  son CRLF; el delta y este archivo, LF. `openspec/specs/.citation-baseline.json` no se toca.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas | ~250 (test ~125, delta ~65, tasks ~90, script 7, spec 2) |
| Riesgo de presupuesto 400 líneas | Low |
| Entrega | mismo PR que `evaluacion-de-respuestas` y `git-sha-en-la-imagen` |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Low

## Fase 1 — Lote único

- [x] 1.1 **Regex.** RED: los cuatro tests de
  `apps/backend/tests/unit/test_spec_citation_checker_qualified_lines.py`. GREEN: `CITATION_RE` en
  `scripts/check-spec-citations.py` admite `(?:\([^)]*\))?` entre la herramienta y `:_`; los grupos
  1 (herramienta) y 2 (cuerpo) no cambian, así que `collect_citations` y `main` no se tocan.
- [x] 1.2 **Triage** de las citas que el ensanche hace visibles (ver tabla abajo).
- [x] 1.3 **Corrección de cita (clase b)** en `openspec/specs/identity-provisioning/spec.md:196`.
- [x] 1.4 **Mutación** (el gate es un guard): M1 regex viejo, M2 sin `\(`, M3 calificador
  obligatorio. Baseline-loading: N/A (la carga del baseline no cambió).
- [x] 1.5 **Gates**: `python scripts/check-spec-citations.py` rc 0, `task ci:validate` rc 0,
  `ruff check .` y `ruff format --check .` (apps/backend) OK, tests dirigidos. Suite completa NO
  aplica (sin cambios en `src/`).

## Evidencia de apply

Comando dirigido (desde `apps/backend`):
`uv run pytest tests/unit/test_spec_citation_checker_qualified_lines.py tests/unit/test_spec_citation_checker_index.py --no-cov -q`.

### RED / GREEN

| Test | RED (regex viejo) | GREEN (regex ensanchado) |
|---|---|---|
| `test_qualified_verification_lines_are_extracted` | exit 1, `AssertionError: assert [] == [('pytest', ...)]` (5 faltantes) | pasa |
| `test_a_qualified_line_extracts_the_same_citation_as_its_unqualified_form` | exit 1, solo la forma sin calificar se extrae (1 de 2) | pasa |
| `test_a_parenthetical_that_is_not_the_qualifier_is_not_mis_extracted` | exit 1, `assert [] == [('pytest', 'test_real')]` (el positivo calificado no se veía) | pasa |
| `test_the_real_tree_has_qualified_citations_in_the_corpus` | exit 1, la cita de `rag-evaluation` no está en el corpus | pasa |

RED: 4 failed / 4 passed (los 4 de `test_spec_citation_checker_index.py` como red de seguridad).
GREEN: 8 passed. Tras `ruff format` y con `tests/unit/services/test_access_resolution.py`: todo verde.

### Mutación (backup con `cp` inmediatamente antes, revert con `cp`, sha256 verificado)

sha256 de `scripts/check-spec-citations.py` con el fix: `6ad2500f…`. Literales construidos con
`chr(92)`; cada reemplazo con conteo == 1 antes de aplicar.

| # | Mutante | Aplicado | Resultado | Lo mata | Restaurado |
|---|---|---|---|---|---|
| M1 | regex viejo (`\s*:_` sin calificador) | OK (`6ad2500f` → `85b4054c`) | exit 1, 4 failed | los 4 tests | `6ad2500f` igual |
| M2 | calificador sin `\(` de apertura: `(?:[^)]*\))?` | OK (`6ad2500f` → `a26fa921`) | exit 1, 1 failed / 3 passed | `test_a_parenthetical_that_is_not_the_qualifier_is_not_mis_extracted` | `6ad2500f` igual |
| M3 | calificador obligatorio (sin `?`) | OK (`6ad2500f` → `bc5e4746`) | exit 1, 1 failed / 3 passed | `test_a_qualified_line_extracts_the_same_citation_as_its_unqualified_form` | `6ad2500f` igual |

Mutante de carga del baseline: N/A, el cambio no toca esa ruta.

### Triage de las citas que el ensanche hace visibles

Antes: 1843 citas tipadas, 27 no resueltas. Con el regex ensanchado: **2004** citas (+161), y de
las 161 nuevas solo **1** no resolvía.

| Clase | Cantidad | Acción |
|---|---|---|
| (a) falso positivo del extractor | 0 | — |
| (b) rename obvio | 1 | cita corregida en el spec |
| (c) colgada de verdad | 0 | — |
| resuelven contra un test vivo | 160 | ninguna |

Clase (b): `openspec/specs/identity-provisioning/spec.md:196`, escenario "dos concesiones sobre la
misma colección se unen, no compiten". Citaba `test_collection_scope_wins_over_org_scope_even_if_less_permissive`,
que el propio spec mandaba reescribir y renombrar a `test_overlapping_grants_are_unioned_not_ranked`.
Ese test existe (`apps/backend/tests/unit/services/test_access_resolution.py`), su docstring dice
que reemplaza al anterior, y afirma la unión `{P, C}` de dos concesiones solapadas sin degradar
ninguna. La cita pasa a nombrar el test vivo primero y conserva el viejo como `(Previously: …)`.

**Baseline**: sin cambios (0 entradas agregadas, 0 quitadas). Después del triage: 2004 citas, 27 no
resueltas, las mismas 27 de antes.

### Lo que el ensanche NO cubre (limitación conocida, fuera de alcance)

- De 235 líneas calificadas, 74 no producen cita: 73 tienen el marcador solo en su línea y los
  nombres en la siguiente (el grupo del cuerpo queda vacío; es la clase "el checker lee por línea"
  que ya documenta el docstring), y 1 cita un archivo (`token-ledger.test.ts` en
  `frontend-design-system`), que el filtro por extensión descarta a propósito.
- 14 líneas parten el calificador en dos líneas (el `)` cae en la línea siguiente) y siguen sin
  matchear: misma clase.

### Gates

`python scripts/check-spec-citations.py` (como en `.gitlab/ci/lint.yml`) rc 0: 2004 citas, 27 no
resueltas, OK · `task ci:validate` rc 0 · `ruff check .` OK · `ruff format --check .` OK (520 files).
`scripts/` no lo lintea CI; `ruff check` sobre el script reporta 2 `UP020` que ya existían en HEAD.
