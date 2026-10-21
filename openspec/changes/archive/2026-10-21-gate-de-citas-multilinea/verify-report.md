# Verify report — `gate-de-citas-multilinea`

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
warnings: 2
suggestions: 2
requirements: 1/1
scenarios: 15/15
test_command: uv run pytest --no-cov -v tests/unit/test_spec_citation_checker_qualified_lines.py tests/unit/test_spec_citation_checker_index.py
test_exit_code: 0
test_output_hash: sha256:b3226d27aa9b74a0d86097165f251effa4a3aee34ed0de14dfa2077a9c48de19
build_command: uv run ruff check . && uv run ruff format --check . && python scripts/check-spec-citations.py && task ci:validate
build_exit_code: 0
build_output_hash: sha256:116f16753d4431348c3a72ec4c434dcd7ff6dd8a828935ebbcb5238b52273cfa
```

`build_output_hash` es el digest de las salidas concatenadas de los cuatro gates estáticos (ruff check,
ruff format, citas, `ci:validate`), en ese orden.

- Carril: **Chico** (sin migración, sin capability nueva, sin auth/RLS). Rama
  `feat/evaluacion-de-respuestas`, HEAD `134d60a1`, árbol limpio.
- Modo: **Strict TDD**, store híbrido. Verificación final independiente: no abre review, corrección ni
  mutación.
- Fecha: 2026-10-21. Corridas secuenciales, exit codes reales (salida redirigida a archivo, sin pipes
  sobre el runner).
- Artefactos: `specs/ci-cd-scaffold/spec.md` (delta, 1 ADDED, reescrito por la corrección),
  `tasks.md`, `reviews/ledger.md`; Engram `sdd/gate-de-citas-multilinea/apply-progress` (#3284). Sin
  `proposal` ni `design` (carril Chico): la coherencia se contrasta contra el "Problema" del delta y
  las unidades de `tasks.md`.
- Commits del cambio: apply `62f5b1fa` (checker + tests), `40aa26cc` (cita de
  `identity-provisioning`), `ed3cbe0e` (delta + tasks); corrección `381bb946` (RELIABILITY-001),
  `416b6114` (RELIABILITY-002), `eecec7e8` (nota en tasks).

## Veredicto: **PASS WITH WARNINGS**

0 CRITICAL, 2 WARNING (W1 receipt nativo, W2 coverage por archivo; ambas limitaciones conocidas del
repo), 2 SUGGESTION. Ningún test falla, ningún escenario queda sin cubrir, ningún MUST colgado.

## Evidencia de ejecución (HEAD `134d60a1`)

| paso | comando | resultado | rc |
|---|---|---|---|
| dirigido unit | `uv run pytest --no-cov -v` sobre los 2 archivos (desde `apps/backend`) | **31 passed**; los **2/2 archivos** reportaron tests (qualified_lines 27, citation_checker_index 4) | 0 |
| estático | `uv run ruff check .` | All checks passed | 0 |
| | `uv run ruff format --check .` | 520 files already formatted | 0 |
| citas | `python scripts/check-spec-citations.py` (raíz) | índice 3131 pytest / 2674 vitest-playwright; **2110 tipadas, 27 no resueltas**, ninguna nueva | 0 |
| CI | `task ci:validate` | yml OK; metrics health OK (4 filas lentas informativas, ninguna incumple desde la fecha de corte); citas 2110/27 OK | 0 |
| src | `git diff c0047c1a..HEAD -- apps/backend/src` | **vacío** (0 líneas) | - |

**Suite completa: no aplica.** `git diff c0047c1a..HEAD -- apps/backend/src` está vacío. Lo que
cambió es `scripts/check-spec-citations.py`, un archivo de tests, una cita en
`openspec/specs/identity-provisioning/spec.md`, artefactos de `openspec/` y filas de métricas. Los dos
archivos de test que cargan el checker están en el set dirigido y pasaron. `mypy src` y
`lint-imports` no se re-corrieron: sin cambios en `src/` su resultado no puede variar. `scripts/` no
lo lintea CI; los 2 `UP020` del script son preexistentes (dato de apply, no regresión).

## Contabilidad del corpus (ya establecida, re-medida al cierre)

| momento | tipadas | no resueltas | diferencia |
|---|---|---|---|
| antes del cambio (`c0047c1a`) | 2008 | 27 | — |
| después del apply | 2111 | 27 | +103: citas que la continuación hace visibles; 0 perdidas |
| después de la corrección (HEAD) | **2110** | **27** | −1: `frontend-auth/spec.md:1489`, una fila tachada de una tabla de historial con el marcador entre backticks (mención, no cita); `test_api_client_clears_and_attempts_no_renewal_on_401` sigue citado tres veces (`:694`, `:1049`, `:1257`) |

Las 27 no resueltas son las mismas del baseline; `openspec/specs/.citation-baseline.json` no cambió.

**Puntos ciegos residuales, declarados en el delta y en `tasks.md`** (no son de este cambio):

- **154 marcadores tipados sin cita**; en 21 hay un `test_…` dentro de las 6 líneas siguientes, y
  `tasks.md` los clasifica uno por uno en formas que el requirement excluye a propósito (cuerpo propio
  con un nombre que no es test, primer nombre de la continuación que no es test, marcador mencionado
  en prosa o tabla, los cinco `citaba` de clase (a)).
- **"citaba `a`; ahora" con el nombre vivo recién en la línea siguiente** no se ve: la línea que
  resuelve la historia termina la continuación. Medido con esa regla quitada (mutante G3 sobre el árbol
  real), el árbol fabrica `auto-instrumentation:223` (no resuelve, gate rojo) y `:180` (resuelve: una
  verificación falsa de un scenario **SIN VERIFICAR**); distinguirlos exige leer prosa.

## Spec compliance (1 delta)

1 requirement ADDED (`gate-de-citas-lee-citas-multilinea`), **15 escenarios**, **16 citas**
`_Verificación pytest (unit):_`. Las **16 resuelven a exactamente un `def test_...`** en
`apps/backend/tests` (barrido sin truncar) y **las 16 corrieron en PASSED** en esta verificación.

| escenario | test | línea | resultado |
|---|---|---|---|
| los nombres en la línea siguiente se extraen en la línea del marcador | `test_names_on_the_line_after_the_marker_are_extracted_at_the_marker_line` | `:152` | COMPLIANT |
| la continuación abarca varias líneas | `test_the_continuation_spans_several_lines_until_a_name_appears` | `:174` | COMPLIANT |
| cada corte termina la continuación | `test_each_stop_condition_ends_the_continuation` (8 casos) | `:203` | COMPLIANT |
| otro marcador termina la continuación y conserva su propia cita | `test_another_marker_ends_the_continuation_and_keeps_its_own_citation` | `:219` | COMPLIANT |
| la continuación tiene tope | `test_the_continuation_is_bounded` | `:239` | COMPLIANT |
| un calificador partido en dos líneas se extrae | `test_a_qualifier_split_across_two_lines_is_extracted` | `:262` | COMPLIANT |
| un calificador que nunca cierra no se come el archivo | `test_a_split_qualifier_is_bounded` | `:284` | COMPLIANT |
| una cita en la misma línea no cambia | `test_a_same_line_citation_is_unchanged` | `:301` | COMPLIANT |
| un marcador entre backticks es una mención | `test_a_marker_quoted_in_inline_code_takes_no_continuation`, `test_a_quoted_marker_produces_no_citation_even_with_a_name_on_its_own_line` | `:322`, `:390` | COMPLIANT |
| un marcador real después de una mención en la misma línea se extrae | `test_a_real_marker_after_a_quoted_one_on_the_same_line_is_extracted` | `:410` | COMPLIANT |
| `citaba` es historia, no cita | `test_a_historical_citaba_mention_is_not_taken_as_the_continuation_citation` | `:339` | COMPLIANT |
| `citaba` excluye solo el nombre que gobierna | `test_a_live_name_after_a_citaba_mention_on_a_continuation_line_is_extracted` | `:434` | COMPLIANT |
| un `citaba` sin nombre gobernado no bloquea la continuación | `test_citaba_in_a_marker_body_without_a_governed_name_does_not_block_the_continuation` | `:454` | COMPLIANT |
| la línea que resuelve la historia termina la continuación | `test_the_line_that_resolves_a_citaba_mention_ends_the_continuation` | `:477` | COMPLIANT |
| los specs reales tienen citas multilínea en el corpus | `test_the_real_tree_has_multiline_citations_in_the_corpus` | `:373` | COMPLIANT |

Líneas de `apps/backend/tests/unit/test_spec_citation_checker_qualified_lines.py`.

La corrección de cita de clase (b) (`identity-provisioning/spec.md:680`) apunta a
`test_login_unknown_email_provisions_active_user_without_any_grant`, que existe; el gate la resuelve
(no figura entre las 27).

## Coherencia con el delta y las tareas

| decisión | evidencia | resultado |
|---|---|---|
| Continuación hasta un corte o `MAX_CONTINUATION_LINES` (4) | `_citation_at`, `CONTINUATION_STOP_RE` en `scripts/check-spec-citations.py` | OK |
| Calificador partido unido hasta `):_`, con el mismo tope | `SPLIT_QUALIFIER_RE` | OK |
| Un cuerpo con nombres no mira la línea siguiente | `test_a_same_line_citation_is_unchanged`; diff del corpus del apply: 0 citas perdidas | OK |
| Marcador entre backticks = mención; un marcador real posterior en la línea manda | `_first_real_marker`, `_is_quoted` (corrección 001) | OK |
| `citaba` excluye solo el nombre gobernado; la línea que lo resuelve corta | `_strip_historical`, `HISTORICAL_MENTION_RE` (corrección 002) | OK |
| `CITATION_RE`, `NAME_RE`, índice y semántica del baseline sin cambios | baseline fuera del diff; 27 no resueltas antes y después | OK |

## Tareas

Fase 1: 1.1-1.7 **todas marcadas** (`- [x]`). Corrección: RELIABILITY-001 y RELIABILITY-002 marcadas.
**0 sin marcar.**

## Ledger (`reviews/ledger.md`)

Un lente (`review-reliability`), dos WARNING (`RELIABILITY-001` determinístico, `RELIABILITY-002`
inferencial), una transacción de corrección (`6345ba5f..eecec7e8`), un validador acotado con
veredicto `approve` sin filas nuevas. Estado terminal `approved`. **Sin receipt nativo** (espejo, W1).

## Hallazgos

### CRITICAL

Ninguno.

### WARNING

- **W1**: sin receipt nativo de review (los lineages de este repo nunca pasan de la génesis). La
  aprobación descansa en el ledger espejo. Limitación conocida, no bloquea por sí sola.
- **W2**: sin coverage por archivo cambiado: en local se corre `--no-cov` (regla del repo), y
  `scripts/` no está en el alcance de coverage del backend. La unidad de cobertura es la mutación:
  15/15 mutantes muertos por `AssertionError` (M1-M9 del apply, F1-F2 y G1-G4 de la corrección).

### SUGGESTION

- **S1**: `test_each_stop_condition_ends_the_continuation` no parametriza el bullet `+ ` ni las líneas
  `**GIVEN**`/`**WHEN**`, que el requirement nombra como cortes. El código las cubre en la misma clase
  de caracteres / alternativa que los casos probados (`[-*+]\s`, la alternativa de
  GIVEN/WHEN/THEN/AND), así que no hay escenario sin verificar; agregarlas cerraría la triangulación.
- **S2**: los dos puntos ciegos residuales (154 marcadores sin cita, "citaba `a`; ahora" con el nombre
  vivo abajo) quedan como trabajo abierto al archivar; no son de este cambio.

## Strict TDD

| check | resultado | detalle |
|---|---|---|
| Evidencia TDD reportada | SÍ | tablas RED/GREEN del apply y de la corrección en `tasks.md` y en apply-progress #3284 |
| Todas las tareas con tests | SÍ | 1.1 con 11 tests; 1.3 cubierta por 2 tests de clase (a); 1.2 triage y 1.4 cita son datos de spec verificados por el gate; 1.5 mutación; 1.6 docstring; 1.7 gates; corrección con 5 tests |
| RED confirmado (tests existen) | SÍ | 16/16 funciones existen; los RED que fallaron lo hicieron por aserción (exit 1), nunca por colección. Los 4 tests que pasan en RED afirman ausencia y están custodiados cada uno por un mutante (M2, M5, G3; `same_line` por el diff real del corpus) |
| GREEN confirmado (tests pasan) | SÍ | 16/16 (23 ejecuciones con los parámetros) en PASSED a HEAD |
| Triangulación | SÍ, con S1 | 15 escenarios, 16 tests; 8 cortes parametrizados; positivos y negativos con valores distintos |
| Red de seguridad en archivos modificados | SÍ | 8 passed antes de tocar nada; `test_spec_citation_checker_index.py` (4) corrió en RED y en GREEN |

**Capas**: unit 31 tests en 2 archivos; integración y e2e no aplican (no hay código de aplicación).

**Calidad de aserciones**: sin tautologías ni mocks (solo `monkeypatch` de la ruta `SPECS` a un
`tmp_path`); todas las aserciones son igualdad exacta de listas `(línea, herramienta, nombre)` o
pertenencia sobre el corpus real, llamando a `collect_citations`. Las cinco aserciones `== []`
(`:216`, `:298`, `:336`, `:407`, `:493`) tienen compañero no vacío con el mismo armado en el mismo
archivo y cada una mata al menos un mutante. **0 CRITICAL, 0 WARNING.**

**Coverage por archivo cambiado**: no aplica (W2).

## Siguiente

`sdd-archive`: agregar el requirement ADDED a `openspec/specs/ci-cd-scaffold/spec.md` con la nota
"Modificado por", probar que el gate de citas sigue en rc 0 sin no resueltas nuevas sobre el árbol
fusionado, y registrar S2 como trabajo abierto. Push y PR son del usuario; no hay receipt nativo que
validar (W1).
