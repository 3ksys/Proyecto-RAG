# Verify report — `evaluacion-de-respuestas`

```yaml
schema: gentle-ai.verify-result/v1
evidence_revision: sha256:eb59026eef125768c12a00d45080ed7ac9aa406c1ee5c1e2c60d2cf121e2b96b
verdict: pass_with_warnings  # original del verificador: fail (TDD-001); cerrado por el addendum del orquestador
blockers: 0
critical_findings: 0  # original: 1 (TDD-001, evidencia RED no persistida); ver addendum al final
requirements: 12/12
scenarios: 44/44
test_command: uv run pytest --no-cov tests/unit/test_evaluate_answers_*.py tests/unit/test_rag_evaluation_cleanup.py tests/unit/use_cases/test_query_knowledge_use_case.py tests/test_imports.py
test_exit_code: 0
test_output_hash: sha256:7c6c861103db56f9a6d901ec14272087d51ba6ac506a64bb278c0e1b287d94fa
build_command: uv run mypy src
build_exit_code: 0
build_output_hash: sha256:239e0ca13fb8392191eade63c85e9f860a45639c263510f0c3997d74359d607f
```

`build_output_hash` es el digest de las salidas concatenadas de los cinco gates estáticos.

- Carril: **Medio**. Rama `feat/evaluacion-de-respuestas`, HEAD `49c2f559`, árbol limpio.
- Modo: **Strict TDD**, store híbrido. Verificación final independiente: no abre review, corrección ni
  mutación.
- Fecha: 2026-10-21. Docker 28.1.1. Corridas secuenciales, exit codes reales (salida redirigida a
  archivo, sin pipes sobre el runner).

## Veredicto: **PASS WITH WARNINGS** tras el addendum del orquestador (veredicto original del verificador: **FAIL**, solo por evidencia de proceso; el código y los escenarios pasan)

> TDD-001 se cerró con la evidencia RED que los agentes de apply reportaron al terminar cada batch;
> ver "Addendum del orquestador — evidencia RED" al final. El texto original del verificador se
> conserva debajo sin cambios.

1 CRITICAL, 2 WARNING, 4 SUGGESTION. El único CRITICAL es la ausencia de evidencia RED persistida
(TDD-001): `strict-tdd-verify.md` lo clasifica CRITICAL sin excepción. **Ningún test falla, ningún
escenario queda sin cubrir y no hay defecto de código.** Se resuelve sin tocar código si los reportes de
los agentes de B1/B2 contienen la evidencia RED (ver TDD-001).

## Evidencia de ejecución (HEAD `49c2f559`)

| paso | comando (desde `apps/backend`) | resultado | rc |
|---|---|---|---|
| estático | `ruff check .` | All checks passed | 0 |
| | `ruff format --check .` | 518 files already formatted | 0 |
| | `mypy src` | no issues, 230 source files | 0 |
| | `lint-imports` | 3 kept, 0 broken | 0 |
| citas | `python scripts/check-spec-citations.py` (raíz) | 1855 tipadas, 41 no resueltas, ninguna nueva | 0 |
| dirigido unit | `pytest --no-cov` sobre los 6 `test_evaluate_answers_*.py`, `test_rag_evaluation_cleanup.py`, `test_query_knowledge_use_case.py`, `tests/test_imports.py` | **121 passed**; los **9/9 archivos** reportaron tests (cli 29, dataset 21, judge 14, metrics 3, report 14, runner 13, cleanup 2, use case 22, imports 3) | 0 |
| integración | `KB_REQUIRE_INTEGRATION=1`, `test_query_turn.py -k` los dos de `retrieval_question` | **2 passed**, 26 deselected | 0 |
| custom-spans | `KB_REQUIRE_INTEGRATION=1`, `tests/unit/observability/test_pipeline_span.py` + `test_rag_pipeline_span_closes_after_a_client_disconnect` | **12 passed**; los 9 citados por el delta en PASSED | 0 |
| CLI | `uv run python -m mobeats_kb.infrastructure.ops.evaluate_answers --help` | sale bien | 0 |
| lock | `^name = "X"` en `uv.lock` para `ragas`, `openai`, `langchain-openai`, `instructor` | 0 / 0 / 0 / 0; `ragas` ausente de `pyproject.toml`; `apps/backend/eval/` no existe | - |
| suite completa | citada, no re-corrida: HEAD `287083d3`, `--no-cov`, `KB_REQUIRE_INTEGRATION=1`, 10 chunks | **3701 passed, 1 skipped** (exento declarado, `.gitlab/ci/test.yml:32-33`), 0 failed, 3702 colectados | 0 |

Validez de la suite citada a HEAD: `git diff 6fe98c04..HEAD -- apps/backend/src` vacío; después de
`287083d3` solo entraron commits de tests (`bdc672aa`, `a332ea2b`, `eeda27d1`) y docs, y los archivos
de test que tocan se corrieron completos acá. Frontend: `git diff 4124b37d..HEAD -- apps/frontend`
vacío.

## Spec compliance (3 deltas)

12 requirements vigentes, **44 escenarios** (rag-evaluation 10 y 32, query-answering 1 y 3,
custom-spans-llm-rag 1 y 9). Cada escenario nombra un test, y los **44 resuelven a exactamente un
`def test_...`** en `apps/backend/tests` (barrido sin truncar), y **los 44 corrieron en verde en esta
verificación**.

| requirement | escenarios | archivo verificador | resultado |
|---|---|---|---|
| dataset-gold-standard-estructura-valida | 3 | `test_evaluate_answers_dataset.py`, `test_evaluate_answers_cli.py` | COMPLIANT 3/3 |
| thresholds-objetivo-prd-6-1 | 5 | `test_evaluate_answers_report.py`, `test_evaluate_answers_cli.py` | COMPLIANT 5/5 |
| aislamiento-offline-no-hot-path | 2 | `test_evaluate_answers_cli.py` | COMPLIANT 2/2 |
| evaluacion-por-herramienta-de-operador | 2 | `test_evaluate_answers_cli.py` | COMPLIANT 2/2 |
| el-runner-compone-el-use-case-igual-que-t1-y-no-persiste | 3 | `test_evaluate_answers_runner.py` | COMPLIANT 3/3 |
| los-turnos-de-un-caso-se-encadenan-en-vivo | 2 | `test_evaluate_answers_runner.py` | COMPLIANT 2/2 |
| metricas-deterministicas-de-retrieval-citas-y-latencia | 4 | `test_evaluate_answers_metrics.py`, `test_evaluate_answers_runner.py` | COMPLIANT 4/4 |
| metricas-juzgadas-por-llm-opcionales | 4 | `test_evaluate_answers_judge.py`, `test_evaluate_answers_cli.py` | COMPLIANT 4/4 |
| reporte-json-comparable-fuera-del-repo | 5 | `test_evaluate_answers_report.py`, `test_evaluate_answers_cli.py` | COMPLIANT 5/5 |
| sin-dependencia-ragas-ni-script-heredado | 2 | `test_rag_evaluation_cleanup.py` | COMPLIANT 2/2 |
| el-resultado-del-use-case-expone-retrieval-question-solo-del-lado-del-servidor | 3 | `test_query_knowledge_use_case.py:649`, `integration/test_query_turn.py:1220,1241` | COMPLIANT 3/3 |
| span-raiz-rag-pipeline-en-query-router (MODIFIED, solo justificación) | 9 | `observability/test_pipeline_span.py`, `integration/test_query_turn.py:1144` | COMPLIANT 9/9 |

- Los 3 requirements REMOVED (`ragas-en-dependencias-dev`, `script-computa-cuatro-metricas-ragas`,
  `feedback-ad-004-cross-encoder`) no exigen verificador. Los dos nombres que no resuelven,
  `test_ragas_is_in_dev_dependencies` y `test_ragas_importable_in_dev_env`, aparecen **solo** en la nota
  `Migration` de un REMOVED que declara que nunca existieron. No son MUST colgados.
- `--judge-model`: retirado de la spec por decisión del usuario (`287083d3`); el texto vigente
  (`metricas-juzgadas-por-llm-opcionales`) declara que no hay flag, y ningún escenario lo nombra.
- **Ningún MUST colgado** en los tres deltas.

## Tareas

- 1.0-1.5, 2.1-2.6 (con 2.3a techo por turno y 2.3b `--judge-model` retirado), 3.1-3.5 (26 mutantes,
  26 muertos), 4.1-4.4 y la corrección post-review RELIABILITY-001..003 (6 mutantes, 6 muertos): **todas
  marcadas**, con commits y conteos. 0 sin marcar.
- **Pendientes de archive (por diseño, no son fallas):**
  1. Reescribir `openspec/specs/rag-evaluation/spec.md` completo, encabezado incluido (hoy tiene 46
     menciones de RAGAS y cita `eval/ragas_eval.py` y `tests/eval/`).
  2. Retirar las entradas de `rag-evaluation` de `openspec/specs/.citation-baseline.json` (líneas 25-38)
     **en el mismo commit** que la reescritura (si no, el gate de citas falla).
  3. Fusionar el delta de `custom-spans-llm-rag` en `openspec/specs/custom-spans-llm-rag/spec.md`, que
     todavía dice "RAGAS es offline-only en `eval/ragas_eval.py`" (`:379`) y titula un escenario
     "RAGAS offline" (`:485`).
  4. Agregar el requirement ADDED de `query-answering`.

## Ledger (`reviews/ledger.md`)

- Un lente (`review-reliability`), sin hallazgos severos. RELIABILITY-001/002 (WARNING) y 003
  (SUGGESTION) `verified`, con tests que existen y corrieron verdes acá
  (`test_evaluate_answers_streams_with_the_operator_org_collections_and_top_k`,
  `test_the_report_config_is_the_scope_the_use_case_streamed_with`,
  `test_evaluate_answers_generates_on_the_fast_llm_not_on_the_judge_model`,
  `test_ttft_and_total_latency_are_measured_from_the_stream`).
- Validador acotado `approve`; estado terminal `approved`. **Sin receipt nativo** (ledger espejo).

## Referencias a `ragas` fuera de archive e historial (29 archivos, barrido sin truncar)

| archivo | clasificación |
|---|---|
| `evaluate_answers/{cli,judge,metrics,report}.py`, sus tests, `test_rag_evaluation_cleanup.py`, runbook | **Correcto**: aviso "NO son métricas RAGAS" o el guard que prueba la ausencia |
| `openspec/specs/rag-evaluation/spec.md`, `.citation-baseline.json`, `openspec/specs/custom-spans-llm-rag/spec.md:379,485` | **Pendiente de archive** (puntos 1-3 arriba). Normativo, pero lo reemplazan los deltas de este cambio |
| `openspec/changes/evaluacion-de-respuestas/*`, `openspec/metrics/sdd-cycle-times.jsonl`, `CHANGELOG.md` | Artefactos del cambio e historial; correcto |
| ADR-028 (`:29,38`), ADR-029 (`:22,34`) | **Historial aceptable**: registro de la decisión; ADR-028 `:30` y ADR-029 `:30` anotan el cambio. ADR-036 y ADR-039 ya reapuntados |
| `docs/architecture/estado-actual.md:38` | Historial: fila del hito B5 `v0.6.0`, que efectivamente traía la eval RAGAS. Ver S3 |
| `docs/architecture/mobeats-knowledgebase-architecture.md:503,563,595` | Arquitectura objetivo (staging, alerta semanal, gate B5) que no existe hoy. Desvío aceptable, no normativo. Ver S3 |
| `docs/requirements/prd-knowledge-platform-v1.0.0.md` (17 menciones) | PRD: requisito de producto; el delta declara explícitamente el desvío (golden fuera de Git, métricas propias, mapeo parcial de §6.1). Aceptable |
| `docs/planning/*` (4 archivos) | Snapshots de planificación; historial |
| `.gitlab/ci/deploy.yml:854` | `echo` placeholder que no ejecuta nada; dejado a propósito (tasks, "Puntos a vigilar") |

Ninguna referencia normativa colgada fuera de los tres pendientes de archive.

## Hallazgos

### CRITICAL

- **TDD-001 (evidencia de proceso, no de código)**: apply-progress (Engram #3263, revisión 4) no tiene
  la tabla **TDD Cycle Evidence** ni declara RED por unidad, y los cuerpos de los commits de B1/B2
  (de `ec5da71f` a `577a063b`) tampoco la registran. `tasks.md` exige "RED **observado** (fallo por
  aserción, no por colección ni import)" y las tareas están marcadas, pero esa marca es una afirmación,
  no evidencia persistida. `strict-tdd-verify.md` lo clasifica CRITICAL. Lo que atenúa, sin
  reemplazarlo: 32 mutantes muertos por aserción en el test esperado cubren los guards y las fronteras
  (3.1-3.4, C1/C2, G1/G2 y RELIABILITY-001..003). **No** tienen ni RED ni mutante, entre otros: los
  tests de formato del dataset, las tres métricas determinísticas, los dos de historial, los de
  contenido del reporte y los de argumentos de la CLI.
  **Resolución sugerida, sin tocar código**: si los reportes de los agentes de B1/B2 que tiene el
  orquestador traen el RED observado, volcarlos como tabla a `apply-progress` y cerrar el hallazgo. Si
  no existen, que el usuario decida si la evidencia de mutación alcanza. **No reconstruirla de memoria**:
  una autodeclaración retroactiva es indistinguible de una medición.

### WARNING

- **W1**: sin receipt nativo de review (los lineages de este repo nunca pasan de la génesis). Ningún
  gate pre-PR puede validar un receipt; la aprobación descansa en el ledger espejo. Limitación conocida,
  no bloquea por sí sola.
- **W2**: sin coverage por archivo cambiado: en local se corre `--no-cov` (regla del repo) y el número
  lo produce CI. Informativo; la unidad de cobertura del repo es la mutación.

### SUGGESTION

- **S1**: los 35 marcadores "**a crear**" de los deltas (32 en rag-evaluation, 3 en query-answering)
  quedaron rancios: los 35 tests existen. Quitarlos al fusionar en archive.
- **S2**: el delta de `custom-spans-llm-rag` arrastra citas por número de línea rancias del spec
  principal: `test_pipeline_span.py:132` (hoy `:215`) y `:253` (hoy `:304`). Preexistente; corregir al
  fusionar, idealmente citando por nombre.
- **S3**: `estado-actual.md:38` y `mobeats-knowledgebase-architecture.md:503,563,595` siguen describiendo
  RAGAS como el instrumento (hito B5 y arquitectura objetivo). No son normativos; una nota "reemplazado
  por `evaluate_answers` (`evaluacion-de-respuestas`)" evitaría que alguien los lea como estado actual.
- **S4**: `git_sha` del reporte es siempre `null` en el pod (ninguna imagen setea `GIT_SHA`, anotado en
  apply-progress). Cumple la spec ("si está disponible"), pero las corridas no se pueden atar a un
  commit. Seguimiento en carril Chico si se quiere comparabilidad entre versiones.

## Strict TDD

| check | resultado | detalle |
|---|---|---|
| Evidencia TDD reportada | NO | sin tabla TDD Cycle Evidence en apply-progress #3263 (TDD-001) |
| Todas las tareas con tests | SÍ | 44/44 escenarios con test nombrado que existe |
| Tests RED existen | SÍ | 44/44 funciones verificadas por grep |
| GREEN confirmado (tests pasan) | SÍ | 44/44 en verde a HEAD (121 + 2 + 12 corridos acá) |
| Triangulación | SÍ | escenarios multi-caso con varios valores esperados (umbral exacto 0.85, `runs` 2 y 3, `history_turns` 2 y 0, puntaje 1.4 y salida vacía) |
| Red de seguridad en archivos modificados | no verificable | sin tabla; `test_query_knowledge_use_case.py` y `test_query_turn.py` (modificados) pasan completos |

**Capas**: unit 132 tests corridos acá en 10 archivos; integración 3 tests en `test_query_turn.py`
(testcontainers); e2e no aplica (sin cambio de frontend).

**Calidad de aserciones**: sin tautologías ni aserciones que no llamen a producción. Las 7 comparaciones
contra lista o dict vacíos tienen control positivo en el mismo test (archivos escaneados, al menos tres
yml, `FROM CHUNKS` presente, `pytest` visto por el parser, etc.). Los bucles con aserciones están
precedidos por un control de longitud no vacía (`fake.streamed`, `llm.calls`, `fake.constructions`,
`metric_names`). `test_evaluate_answers_runner.py` usa 11 dobles contra 62 aserciones: no hay exceso de
mocks. **0 CRITICAL, 0 WARNING.**

**Coverage por archivo cambiado**: omitido (en local se corre `--no-cov`; el número lo produce CI).

## Siguiente

Resolver TDD-001 con evidencia (sin código) y luego `sdd-archive`: reescribir el spec principal de
`rag-evaluation` y retirar `.citation-baseline.json:25-38` en el mismo commit, fusionar los deltas de
`custom-spans-llm-rag` y `query-answering`, y limpiar S1/S2. Push y PR son del usuario; no hay receipt
nativo que validar (W1).

## Addendum del orquestador — evidencia RED (cierra TDD-001)

Fuente: los reportes finales de los agentes de apply, entregados al orquestador al cerrar cada batch
(B1 sobre `ec5da71f..d3fe128d`, B2 sobre `ec1986b4..577a063b`, corrección sobre `bdc672aa..c11e2763`).
No es una reconstrucción posterior: es lo que cada agente declaró como RED observado en el momento. Es
autodeclaración del agente, no una re-ejecución independiente; los guards y fronteras además están
respaldados por los 32 mutantes muertos.

| Unidad | Commit | RED observado (exit 1, fallo de aserción o excepción en el cuerpo del test, nunca de colección) | GREEN |
|---|---|---|---|
| 1.1 `retrieval_question` | `ec5da71f` | unit: `KeyError: 'retrieval_question'`. Los dos tests de integración de no filtrado arrancaron verdes por diseño (el turno arma la respuesta campo por campo); los prueban los mutantes 3.1a–c | 22 unit; 88 integración, 0 skips |
| 1.2 Formato del dataset | `40813485` | contra esqueleto vacío: 19 fallidos (aserción o "DID NOT RAISE") | 21 passed |
| 1.3 Métricas | `67e8fff1` | esqueleto: 3 fallos de aserción | 3 passed |
| 1.4 Runner | `ed7a9ff1` | esqueleto: 7 fallos de aserción + 1 `ValueError` de desempaquetado + 1 `IndexError` | 9 passed |
| 2.1 Juez | `ec1986b4` | esqueleto: 14 fallidos (`AssertionError`, `KeyError` sobre el mapa de puntajes vacío) | 14 passed |
| 2.2 Reporte y exit codes | `b18178a5` | esqueleto: 12 fallidos | 14 passed (2 agregados después pasaron directo) |
| 2.3 CLI, guardas, techo | `f3f19ab7` | esqueleto: 26 fallidos; test del techo rojo (sin techo); test de `--help` rojo (`ValidationError` de Settings al importar, rc 1) | 27 CLI + 11 runner |
| 2.4 Remoción de ragas | `4f8f9f74` | 2 fallidos (`{'group:dev': 'ragas'}`; `eval/` existía) | 2 passed |
| 2.5 Runbook | `cc1643dd` | — (solo docs) | — |
| Corrección 001 | `bdc672aa` | mutantes `top_k=10`, `org_id` incorrecto, `collection_ids` truncado: 2 fallidos cada uno | 55 passed |
| Corrección 002 | `a332ea2b` | swap `llm`/`fast_llm`: 1 fallido (solo el test nuevo) | 13 passed |
| Corrección 003 | `eeda27d1` | `started` antes de la sesión: `5300.0 == 300`; entre sesión y GUC: `3300.0 == 300` | 13 passed |

Con esto TDD-001 queda **cerrado**: el veredicto pasa a PASS WITH WARNINGS (W1, W2; S1–S4 se limpian en
archive).
