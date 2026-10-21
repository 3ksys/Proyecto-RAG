# Verify report — `gate-de-citas-con-calificador`

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
warnings: 2
suggestions: 1
requirements: 1/1
scenarios: 4/4
test_command: uv run pytest --no-cov -v tests/unit/test_spec_citation_checker_qualified_lines.py tests/unit/test_spec_citation_checker_index.py tests/unit/services/test_access_resolution.py
test_exit_code: 0
test_output_hash: sha256:11a16df5b987325e4b885e2d101035068ea070bc93d0068e555921a81a12d33f
build_command: uv run ruff check . && uv run ruff format --check . && python scripts/check-spec-citations.py && task ci:validate
build_exit_code: 0
build_output_hash: sha256:098648d8604f4aca409cd59f2fefe1cc249b298f635c6318f53d459f0bb33dc5
```

`build_output_hash` es el digest de las salidas concatenadas de los cuatro gates estáticos (ruff check,
ruff format, citas, `ci:validate`), en ese orden.

- Carril: **Chico** (sin migración, sin capability nueva, sin auth/RLS). Rama
  `feat/evaluacion-de-respuestas`, HEAD `e54666e3`, árbol limpio.
- Modo: **Strict TDD**, store híbrido. Verificación final independiente: no abre review, corrección ni
  mutación.
- Fecha: 2026-10-21. Corridas secuenciales, exit codes reales (salida redirigida a archivo, sin pipes
  sobre el runner).
- Artefactos: `specs/ci-cd-scaffold/spec.md` (delta, 1 ADDED), `tasks.md`, `reviews/ledger.md`; Engram
  `sdd/gate-de-citas-con-calificador/apply-progress` (#3280). Sin `proposal` ni `design` (carril
  Chico): la coherencia se contrasta contra el "Problema" del delta y la unidad 1.1 de `tasks.md`.
- Commits del cambio: `9f5aecad` (cita de `identity-provisioning`), `83f534ef` (regex + tests),
  `56efe313` (delta + tasks).

## Veredicto: **PASS WITH WARNINGS**

0 CRITICAL, 2 WARNING (W1 receipt nativo, W2 coverage por archivo; ambas limitaciones conocidas del
repo), 1 SUGGESTION. Ningún test falla, ningún escenario queda sin cubrir, ningún MUST colgado.

## Evidencia de ejecución (HEAD `e54666e3`)

| paso | comando | resultado | rc |
|---|---|---|---|
| dirigido unit | `uv run pytest --no-cov -v` sobre los 3 archivos (desde `apps/backend`) | **83 passed**; los **3/3 archivos** reportaron tests (qualified_lines 4, citation_checker_index 4, access_resolution 75) | 0 |
| estático | `uv run ruff check .` | All checks passed | 0 |
| | `uv run ruff format --check .` | 520 files already formatted | 0 |
| citas | `python scripts/check-spec-citations.py` (raíz) | índice 3115 pytest / 2674 vitest-playwright; **2004 tipadas, 27 no resueltas**, ninguna nueva | 0 |
| CI | `task ci:validate` | yml OK; metrics health OK (4 filas lentas informativas, ninguna incumple desde la fecha de corte); citas OK | 0 |
| src | `git diff 94f09cb9..HEAD -- apps/backend/src` | **vacío** (0 líneas) | - |

**Suite completa: no aplica.** El cambio no toca Python de producción: `git diff 94f09cb9..HEAD --
apps/backend/src` está vacío. Lo que cambió es `scripts/check-spec-citations.py` (una regex y su
comentario), un test nuevo, una cita en `openspec/specs/identity-provisioning/spec.md` y artefactos de
`openspec/`. Los dos archivos de test que cargan el checker (`test_spec_citation_checker_*.py`) y el
test al que apunta la cita corregida (`test_access_resolution.py`) están en el set dirigido y pasaron.

`mypy src` y `lint-imports` no se re-corrieron: sin cambios en `src/` su resultado no puede variar.
`scripts/` no lo lintea CI; `ruff check` sobre el script reporta 2 `UP020` preexistentes en HEAD
(dato de apply, no regresión).

## Spec compliance (1 delta)

1 requirement ADDED (`gate-de-citas-ve-lineas-de-verificacion-calificadas`), **4 escenarios**. Los
**4 resuelven a exactamente un `def test_...`** en `apps/backend/tests` (barrido sin truncar) y **los 4
corrieron en PASSED** en esta verificación.

| escenario | test | archivo | resultado |
|---|---|---|---|
| una línea calificada entra al corpus | `test_qualified_verification_lines_are_extracted` | `test_spec_citation_checker_qualified_lines.py:51` | COMPLIANT |
| el calificador no cambia qué se extrae | `test_a_qualified_line_extracts_the_same_citation_as_its_unqualified_form` | `test_spec_citation_checker_qualified_lines.py:74` | COMPLIANT |
| un paréntesis que no es el calificador no fabrica citas | `test_a_parenthetical_that_is_not_the_qualifier_is_not_mis_extracted` | `test_spec_citation_checker_qualified_lines.py:94` | COMPLIANT |
| los specs reales tienen citas calificadas en el corpus | `test_the_real_tree_has_qualified_citations_in_the_corpus` | `test_spec_citation_checker_qualified_lines.py:117` | COMPLIANT |

Las cuatro cláusulas MUST NOT del requirement (texto que no es paréntesis, `_Verificación:_` sin
herramienta, paréntesis antes de la herramienta, marcador sin `_Verificación`) están cada una como
línea del tercer test, que además lleva un positivo calificado en el mismo spec sintético.

La corrección de cita (unidad 1.3) apunta a `test_overlapping_grants_are_unioned_not_ranked`, que
existe una sola vez (`apps/backend/tests/unit/services/test_access_resolution.py:80`) y corrió en
PASSED.

## Coherencia con el delta y las tareas

| decisión | evidencia en el código | resultado |
|---|---|---|
| Un calificador opcional `(?:\([^)]*\))?` entre la herramienta y `:_` | `scripts/check-spec-citations.py` `CITATION_RE` (diff de `83f534ef`: una línea de regex + 5 de comentario) | OK |
| Grupos 1 (herramienta) y 2 (cuerpo) sin cambios; `collect_citations` y `main` intactos | el grupo nuevo es no capturante; `NAME_RE.findall(m.group(2))[:1]` sin tocar | OK |
| Baseline `openspec/specs/.citation-baseline.json` sin cambios | fuera del diff `94f09cb9..HEAD`; 27 no resueltas antes y después | OK |
| Límite por línea fuera de alcance | declarado en el delta y en `tasks.md` (74 líneas sin cita, 14 calificadores partidos) | OK (residuo, ver archive) |

## Tareas

1.1-1.5 **todas marcadas** (`- [x]`), con RED/GREEN, triage, mutación y gates. 0 sin marcar.

## Ledger (`reviews/ledger.md`)

Un lente (`review-reliability`), ledger vacío, estado terminal `approved`. **Sin receipt nativo**
(espejo, W1).

## Hallazgos

### CRITICAL

Ninguno.

### WARNING

- **W1**: sin receipt nativo de review (los lineages de este repo nunca pasan de la génesis). La
  aprobación descansa en el ledger espejo. Limitación conocida, no bloquea por sí sola.
- **W2**: sin coverage por archivo cambiado: en local se corre `--no-cov` (regla del repo), y
  `scripts/` no está en el alcance de coverage del backend. La unidad de cobertura es la mutación
  (3/3 mutantes muertos, cada uno por un test distinto o por los cuatro).

### SUGGESTION

- **S1**: el residuo por línea (73 líneas calificadas con los nombres en la línea siguiente, 1 que
  cita un archivo, 14 calificadores partidos en dos líneas) sigue invisible al gate. Registrarlo como
  trabajo abierto al archivar; no es de este cambio.

## Strict TDD

| check | resultado | detalle |
|---|---|---|
| Evidencia TDD reportada | SÍ | tabla RED/GREEN en `tasks.md` y en apply-progress #3280 |
| Todas las tareas con tests | SÍ | 1.1 con 4 tests propios; 1.2 triage y 1.3 cita son datos de spec verificados por el gate; 1.4 mutación; 1.5 gates |
| RED confirmado (tests existen) | SÍ | 4/4 funciones existen; RED por aserción (exit 1, 4 failed / 4 passed con la red de seguridad), no por colección |
| GREEN confirmado (tests pasan) | SÍ | 4/4 en PASSED a HEAD |
| Triangulación | SÍ | cuatro escenarios, cuatro tests; 5 formas de calificador en el primero, 4 negativos + 1 positivo en el tercero; M2 y M3 mueren por tests distintos |
| Red de seguridad en archivos modificados | SÍ | `test_spec_citation_checker_index.py` (4) corrió en RED y en GREEN |

**Capas**: unit 83 tests en 3 archivos; integración y e2e no aplican (no hay código de aplicación).

**Calidad de aserciones**: sin tautologías ni mocks; todas las aserciones son igualdad exacta de
listas `(herramienta, nombre)` o pertenencia sobre el corpus real, llamando a `collect_citations`. La
aserción del test de negativos no es una colección vacía huérfana: espera `[("pytest", "test_real")]`,
así que un regex que no extrajera nada también falla. **0 CRITICAL, 0 WARNING.**

**Coverage por archivo cambiado**: no aplica (W2).

## Siguiente

`sdd-archive`: agregar el requirement ADDED a `openspec/specs/ci-cd-scaffold/spec.md` con la nota
"Modificado por" y registrar el residuo de S1. Push y PR son del usuario; no hay receipt nativo que
validar (W1).
