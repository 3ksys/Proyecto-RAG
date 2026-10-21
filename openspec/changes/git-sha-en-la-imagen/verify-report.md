# Verify report — `git-sha-en-la-imagen`

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
warnings: 2
suggestions: 1
requirements: 1/1
scenarios: 7/7
test_command: uv run pytest --no-cov -v tests/unit/test_image_git_sha.py tests/unit/test_shutdown_budget.py tests/unit/test_evaluate_answers_cli.py tests/unit/test_evaluate_answers_report.py tests/unit/test_rag_evaluation_cleanup.py
test_exit_code: 0
test_output_hash: sha256:28b2168a957b78817232d738c6bf1da83adb0318dcd4341387e9940527461af1
build_command: uv run ruff check . && uv run ruff format --check . && python scripts/check-spec-citations.py && task ci:validate
build_exit_code: 0
build_output_hash: sha256:3bf4a9a029f6a66e649c37ff2a39152259ba407624e6bd17faff666c78f23a2f
```

`build_output_hash` es el digest de las salidas concatenadas de los cuatro gates estáticos (ruff check,
ruff format, citas, `ci:validate`), en ese orden.

- Carril: **Chico** (sin migración, sin capability nueva, sin auth/RLS). Rama
  `feat/evaluacion-de-respuestas`, HEAD `94f09cb9`, árbol limpio.
- Modo: **Strict TDD**, store híbrido. Verificación final independiente: no abre review, corrección ni
  mutación.
- Fecha: 2026-10-21. Corridas secuenciales, exit codes reales (salida redirigida a archivo, sin pipes
  sobre el runner).
- Artefactos: `specs/rag-evaluation/spec.md` (delta), `tasks.md`, `reviews/ledger.md`; Engram
  `sdd/git-sha-en-la-imagen/apply-progress` (#3276). Sin `proposal` ni `design` (carril Chico): la
  coherencia de diseño se contrasta contra la sección "Decisión" del delta.

## Veredicto: **PASS WITH WARNINGS**

0 CRITICAL, 2 WARNING (W1 receipt nativo, W2 coverage por archivo; ambas limitaciones conocidas del
repo), 1 SUGGESTION. Ningún test falla, ningún escenario queda sin cubrir, ningún MUST colgado.

## Evidencia de ejecución (HEAD `94f09cb9`)

| paso | comando | resultado | rc |
|---|---|---|---|
| dirigido unit | `uv run pytest --no-cov -v` sobre los 5 archivos (desde `apps/backend`) | **48 passed**; los **5/5 archivos** reportaron tests (image_git_sha 2, shutdown_budget 1, evaluate_answers_cli 29, evaluate_answers_report 14, rag_evaluation_cleanup 2) | 0 |
| estático | `uv run ruff check .` | All checks passed | 0 |
| | `uv run ruff format --check .` | 519 files already formatted | 0 |
| citas | `python scripts/check-spec-citations.py` (raíz) | 1843 tipadas, 27 no resueltas, ninguna nueva | 0 |
| CI | `task ci:validate` | `build.yml: OK`; metrics health OK; citas OK | 0 |
| src | `git diff e4a0b68e..HEAD -- apps/backend/src` | **vacío** (0 líneas) | - |

**Suite completa: no aplica.** El cambio no toca Python de producción: `git diff e4a0b68e..HEAD --
apps/backend/src` está vacío. Lo que cambió es `apps/backend/Dockerfile`, `.gitlab/ci/build.yml`, un
test nuevo, el runbook y artefactos de `openspec/`. El único test existente que lee esos archivos y
podía romperse (`test_no_ci_job_runs_the_answer_evaluation`, que prohíbe nombrar la herramienta en CI)
y el que fija el presupuesto de apagado leyendo el `CMD` del Dockerfile (`test_shutdown_budget.py`)
están en el set dirigido y pasaron.

`mypy src` y `lint-imports` no se re-corrieron: sin cambios en `src/` su resultado no puede variar
respecto del apply (OK, 230 archivos; 3 kept / 0 broken).

## Spec compliance (1 delta)

1 requirement MODIFIED (`reporte-json-comparable-fuera-del-repo`), **7 escenarios** (5 preexistentes
sin cambios, 2 nuevos). Los **7 resuelven a exactamente un `def test_...`** en `apps/backend/tests`
(barrido sin truncar) y **los 7 corrieron en PASSED** en esta verificación.

| escenario | test | archivo | resultado |
|---|---|---|---|
| el reporte trae configuración, modelos, hash y métricas por turno | `test_report_contains_config_models_dataset_hash_and_per_turn_metrics` | `test_evaluate_answers_report.py` | COMPLIANT |
| **la imagen del api hornea el commit en GIT_SHA sin romper el caché** (nuevo) | `test_runtime_stage_bakes_git_sha_after_its_last_heavy_layer` | `test_image_git_sha.py` | COMPLIANT |
| **el build de CI del api pasa el commit completo** (nuevo) | `test_ci_api_build_passes_the_commit_sha_as_git_sha` | `test_image_git_sha.py` | COMPLIANT |
| agregados con dispersión y aviso de anécdota | `test_report_aggregates_mean_and_spread_and_flags_anecdotal_runs` | `test_evaluate_answers_report.py` | COMPLIANT |
| la reescritura del seguimiento queda registrada | `test_report_records_the_retrieval_question_of_each_turn` | `test_evaluate_answers_report.py` | COMPLIANT |
| --out dentro de un repo se rechaza | `test_evaluate_answers_refuses_an_out_path_inside_a_git_work_tree` | `test_evaluate_answers_cli.py` | COMPLIANT |
| los nombres de métrica no son los de RAGAS | `test_report_metric_names_are_not_ragas_names_and_carry_definitions` | `test_evaluate_answers_report.py` | COMPLIANT |

El párrafo nuevo del requirement también afirma que "un build sin el argumento deja la variable vacía y
el reporte escribe `null`". Lo cubre a nivel de código un test preexistente que corrió verde acá,
`test_git_sha_comes_from_the_environment_or_is_null` (`GIT_SHA=""` → `None`), y a nivel de imagen la
evidencia de runtime de apply (`docker build` sin `--build-arg` → `GIT_SHA == ''`,
`git_sha_from_env() is None`).

## Coherencia con la decisión del delta

| decisión | evidencia en el código | resultado |
|---|---|---|
| `ARG`/`ENV`/`LABEL` al final de la etapa `runtime` | `apps/backend/Dockerfile`, tres últimas líneas, después del `CMD` | OK |
| Solo `.buildkit_ecr` recibe el build-arg; `build:frontend` no | `.gitlab/ci/build.yml`: `--opt build-arg:GIT_SHA="$CI_COMMIT_SHA"` en el script compartido; `build:frontend` sin cambios | OK |
| Builds locales sin argumento → `null` | `ARG GIT_SHA=""` + `git_sha_from_env` con `or None` | OK |
| Caché de capas pesadas intacto | runtime de apply: rebuild con otro SHA, 14/14 pasos `CACHED` | OK (evidencia de apply, no re-corrida) |
| Runbook actualizado | `docs/setup/evaluate-answers-runbook.md`, "Limitaciones conocidas" punto 2 | OK |

## Tareas

1.1-1.5 **todas marcadas** (`- [x]`), con RED/GREEN, mutación, runtime y gates. 0 sin marcar.

## Ledger (`reviews/ledger.md`)

Un lente (`review-resilience`), ledger vacío, estado terminal `approved`. **Sin receipt nativo**
(espejo, W1).

## Hallazgos

### CRITICAL

Ninguno.

### WARNING

- **W1**: sin receipt nativo de review (los lineages de este repo nunca pasan de la génesis). La
  aprobación descansa en el ledger espejo. Limitación conocida, no bloquea por sí sola.
- **W2**: sin coverage por archivo cambiado: en local se corre `--no-cov` (regla del repo). Además los
  archivos cambiados no son Python de producción (Dockerfile, yml), así que no hay coverage de línea
  aplicable; la unidad de cobertura es la mutación (3/3 mutantes muertos).

### SUGGESTION

- **S1**: la fila "Archivos afectados" de la tabla de metadatos de `openspec/specs/rag-evaluation/spec.md`
  no nombra `apps/backend/Dockerfile`, `.gitlab/ci/build.yml` ni `tests/unit/test_image_git_sha.py`,
  que ahora son parte del contrato. Agregarlos al fusionar.

## Strict TDD

| check | resultado | detalle |
|---|---|---|
| Evidencia TDD reportada | SÍ | tabla RED/GREEN en `tasks.md` ("RED / GREEN por unidad") y en apply-progress #3276 |
| Todas las tareas con tests | SÍ | 1.1 y 1.2 con test propio; 1.3 (runbook) es solo docs; 1.4 mutación; 1.5 gates |
| RED confirmado (tests existen) | SÍ | 2/2 funciones nuevas existen; RED por aserción (exit 1, no colección), con los controles en verde |
| GREEN confirmado (tests pasan) | SÍ | 2/2 en PASSED a HEAD, más la regresión `test_no_ci_job_runs_the_answer_evaluation` en PASSED |
| Triangulación | SÍ | dos escenarios, dos tests; cada uno con controles positivos y varias aserciones independientes; 3 mutantes distintos muertos (ENV borrado, ARG/ENV en `builder`, build-arg borrado) |
| Red de seguridad en archivos modificados | SÍ | Dockerfile y `build.yml` ya estaban fijados por `test_shutdown_budget.py` y `test_no_ci_job_runs_the_answer_evaluation`, que corrieron en el set dirigido de apply (46 passed) y acá |

**Capas**: unit 48 tests en 5 archivos; integración y e2e no aplican (ningún cambio de código de
aplicación). La verificación de imagen real es runtime manual de apply (`docker build`), no un test.

**Calidad de aserciones**: sin tautologías; los dos tests leen los archivos reales que se embarcan.
La única aserción sobre colección vacía (`builder` no menciona `GIT_SHA`) tiene control positivo en el
mismo test (`set(stages) == {"builder", "runtime"}` y los tres `_index` del runtime que exigen
exactamente una coincidencia). `_index` exige `len == 1`, así que un duplicado también falla. Sin
mocks. **0 CRITICAL, 0 WARNING.**

**Coverage por archivo cambiado**: no aplica (W2).

## Siguiente

`sdd-archive`: fusionar el bloque MODIFIED en `openspec/specs/rag-evaluation/spec.md` (diferencias
esperadas: el párrafo de `GIT_SHA` y los dos escenarios nuevos), aplicar S1 y agregar la nota
"Modificado por". Push y PR son del usuario; no hay receipt nativo que validar (W1).
