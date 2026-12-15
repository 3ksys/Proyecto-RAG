# Spec: rag-evaluation

> **Capability:** `rag-evaluation`
> **Origen:** `openspec/changes/archive/bloque-5-rag-engine/specs/rag-evaluation/spec.md` (script RAGAS
> offline `eval/ragas_eval.py`, fusionado al archivar `bloque-5-rag-engine`). Esa versión se conserva ahí
> como historia; este archivo ya no la describe.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements); `Nota de reconciliación` (después de los requirements)
>
> **Reescrito por `evaluacion-de-respuestas`** (carril Medio, archivado el 2026-10-21). La capability
> especificaba un script RAGAS que nunca pudo correr donde están los datos (la imagen instala
> `--no-dev` y copia solo `src/`, así que `ragas` no existía en el pod; el stub llamaba a `evaluate()`
> sin LLM, con OpenAI como default) y cuyos 14 verificadores citados nunca existieron. Pasa a
> especificar la herramienta de operador `python -m mobeats_kb.infrastructure.ops.evaluate_answers`,
> con métricas propias que **no son métricas RAGAS**.
> **Eliminó 3**: `ragas-en-dependencias-dev`, `script-computa-cuatro-metricas-ragas`, `feedback-ad-004-cross-encoder` (Reason y Migration en el delta).
> **Modificó 3**: `dataset-gold-standard-estructura-valida`, `thresholds-objetivo-prd-6-1`, `aislamiento-offline-no-hot-path`.
> **Agregó 7**: `evaluacion-por-herramienta-de-operador`, `el-runner-compone-el-use-case-igual-que-t1-y-no-persiste`, `los-turnos-de-un-caso-se-encadenan-en-vivo`, `metricas-deterministicas-de-retrieval-citas-y-latencia`, `metricas-juzgadas-por-llm-opcionales`, `reporte-json-comparable-fuera-del-repo`, `sin-dependencia-ragas-ni-script-heredado`.
> Delta de origen: `openspec/changes/archive/2026-10-21-evaluacion-de-respuestas/specs/rag-evaluation/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-21-evaluacion-de-respuestas/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/evaluacion-de-respuestas/archive-report` (Engram).
> Se quitó la marca "a crear" de los 32 verificadores fusionados: los tests existen. Las 14 citas
> heredadas del script RAGAS salieron de `openspec/specs/.citation-baseline.json` en el mismo commit.
>
> **Modificado por `git-sha-en-la-imagen`** (carril Chico, archivado el 2026-10-21). **Modificó 1**: `reporte-json-comparable-fuera-del-repo` (párrafo nuevo: `GIT_SHA` horneado en la etapa `runtime` de la imagen del api y pasado por el build de CI con `$CI_COMMIT_SHA`; **agregó 2 escenarios**: imagen y build de CI).
> Delta de origen: `openspec/changes/archive/2026-10-21-git-sha-en-la-imagen/specs/rag-evaluation/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-21-git-sha-en-la-imagen/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/git-sha-en-la-imagen/archive-report` (Engram).
> Ajuste de archivado: la fila "Archivos afectados" nombra ahora `apps/backend/Dockerfile`, `.gitlab/ci/build.yml` y `tests/unit/test_image_git_sha.py`.

| Campo | Valor |
|-------|-------|
| Capability | `rag-evaluation` |
| Change | `bloque-5-rag-engine` (origen); `evaluacion-de-respuestas` (reescritura vigente) |
| Tarea roadmap | B5.10 |
| Trazabilidad | PRD §6.1 (objetivos de calidad; desvío deliberado en la ubicación del golden dataset, ver `dataset-gold-standard-estructura-valida`); `openspec/changes/archive/2026-10-21-evaluacion-de-respuestas/explore.md` |
| Decisiones resueltas | AD-005 (faithfulness offline, NO en hot path: hoy `faithfulness_judged`, juzgada por LLM en esta herramienta); AD-004 (cross-encoder si `context_precision < 0.75`): el disparador numérico queda **sin instrumento**, ver `thresholds-objetivo-prd-6-1`; golden dataset real fuera de Git; sin gate de deploy ni job de CI de evaluación (no existe staging); exportación del feedback fuera de esta capability (decisión de permisos, ciclo Grande futuro) |
| ADR relacionados | ADR-028 (RRF/AD-004 — disparador sin instrumento); ADR-029 (confidence/AD-005 — faithfulness offline); ADR-039 (Bedrock por IRSA en dev — proveedor del juez) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/ops/evaluate_answers/` (`cli.py`, `dataset.py`, `runner.py`, `metrics.py`, `judge.py`, `report.py`, `__main__.py`); `apps/backend/tests/fixtures/eval/synthetic_conversations.json` (ejemplo sintético); `apps/backend/tests/unit/test_evaluate_answers_*.py` y `test_rag_evaluation_cleanup.py`; `docs/setup/evaluate-answers-runbook.md` (runbook y formato del dataset); `apps/backend/pyproject.toml` y `uv.lock` (sin `ragas`); `apps/backend/Dockerfile` (etapa `runtime`: `ARG`/`ENV GIT_SHA` y etiqueta OCI de revisión) y `.gitlab/ci/build.yml` (`.buildkit_ecr`: `build-arg:GIT_SHA`), fijados por `apps/backend/tests/unit/test_image_git_sha.py` |
| Depende de | `query-answering` (`QueryKnowledgeUseCase.stream`, composición de T1 y `retrieval_question` server-only); `rls-multitenancy` (`set_tenant_guc`); `llm-generation` (`LLMPort.generate_tool` y la división de modelo primario/rápido) |
| Modo testing | **Strict TDD — pytest** — unit con puertos falsos, dentro de la suite principal; la ejecución real contra servicios es manual, desde el pod |

---

## Nota de testing (Strict TDD)

La herramienta es un módulo de operador dentro del paquete. Sus tests:
- Viven en la suite principal (`apps/backend/tests/unit/test_evaluate_answers_*.py` y
  `test_rag_evaluation_cleanup.py`) y corren en CI con el resto, porque usan puertos falsos (use case,
  sessionmaker, LLM y juez) y no tocan red, base ni LLM.
- NO requieren Claude, Bedrock, Postgres ni OpenSearch reales.
- NO ejecutan la herramienta contra servicios reales: eso es manual, desde el pod, según
  `docs/setup/evaluate-answers-runbook.md`. Ningún job de CI ni tarea de Taskfile la invoca
  (`aislamiento-offline-no-hot-path`).

Runner (desde `apps/backend`): `uv run pytest --no-cov tests/unit/test_evaluate_answers_*.py tests/unit/test_rag_evaluation_cleanup.py`

> **Las métricas de esta capability NO son métricas RAGAS** y ningún número que produzcan es
> comparable con benchmarks RAGAS externos. Se nombran distinto a propósito.

---

## Requirements

### Requirement: dataset-gold-standard-estructura-valida

El dataset de evaluación MUST ser un archivo JSON con `format_version: 1` y `cases: [...]`, donde
cada caso es **una conversación**: `id: str` (único en el archivo) y `turns` (lista ordenada, no
vacía). Cada turno MUST tener `question: str` no vacía y `expected_sources: list[str]` —los
`source_url` esperados (URL o `filename`, como los produce la ingesta), NUNCA ids de chunk, que
cambian al re-ingerir— y MAY tener `reference_answer: str`. Una lista `expected_sources` vacía MUST
significar "sin fuente esperada" y deja las métricas de retrieval de ese turno en `null`.

**El golden dataset real MUST vivir FUERA de Git** y se pasa con `--dataset <path>`. En el repo MUST
haber únicamente la documentación del formato y un **ejemplo sintético**. Esto **se aparta
deliberadamente del PRD §6.1** (`docs/requirements/prd-knowledge-platform-v1.0.0.md:204-215`), que
pide un golden "versionado en Git" en `eval/datasets/{project_id}/golden.json`: los documentos del KB
de dev contienen datos personales, y también sus nombres de archivo, que son exactamente lo que
`expected_sources` tiene que nombrar. Versionarlo publicaría esos datos en el historial.

Un dataset inválido MUST rechazarse completo **antes** de abrir sesión de base o invocar un LLM.
(Previously: el dataset vivía en `eval/dataset/ragas_dataset.json`, en Git, con entradas sueltas
`question`/`ground_truth`/`reference_contexts` en formato `ragas.EvaluationDataset`, sin turnos ni
conversaciones. Los escenarios anteriores se retiran: verificaban ese archivo.)

#### Scenario: el ejemplo sintético del repo cumple el formato

- **GIVEN** `apps/backend/tests/fixtures/eval/synthetic_conversations.json`
- **WHEN** se valida con el mismo cargador que usa la herramienta
- **THEN** es válido, tiene al menos un caso de un turno y uno de dos o más turnos
- _Verificación pytest (unit):_ `test_synthetic_dataset_example_matches_the_format`

#### Scenario: el ejemplo sintético no nombra fuentes reales

- **GIVEN** el mismo archivo
- **WHEN** se recorren todos los `expected_sources`
- **THEN** cada uno empieza con el prefijo reservado `synthetic-`
- _Verificación pytest (unit):_ `test_synthetic_dataset_example_uses_only_synthetic_sources`

#### Scenario: un dataset inválido falla antes de cualquier llamada

- **GIVEN** datasets con un caso sin `turns`, un turno sin `question`, un `id` repetido y
  `format_version` distinto de 1
- **AND** un LLM y un sessionmaker falsos que lanzan `AssertionError` si se usan
- **WHEN** se ejecuta la herramienta con cada uno
- **THEN** exit code 2 y ninguno de los dos falsos fue invocado
- _Verificación pytest (unit):_ `test_invalid_dataset_fails_before_any_llm_call`

---

### Requirement: thresholds-objetivo-prd-6-1

La herramienta MUST comparar contra los umbrales del PRD §6.1 **solo las métricas cuyo mapeo es
defendible**, y MUST declarar en el reporte, por métrica, si está mapeada y a qué:

| Métrica de este delta | Objetivo PRD §6.1 | Estado |
|---|---|---|
| `faithfulness_judged` | Faithfulness ≥ 0,85 | **mapeada** — misma pregunta (¿lo afirmado está soportado por el contexto recuperado?), otro instrumento |
| `answer_relevance_judged` | Answer Relevancy ≥ 0,80 | **mapeada** — misma pregunta (¿responde lo preguntado?), otro instrumento |
| `answer_correctness_judged` | — | sin objetivo en el PRD |
| hit@k, MRR, recall@k | Context Precision ≥ 0,75 / Context Recall ≥ 0,70 | **NO mapeadas** |

**Por qué las de retrieval no se mapean.** Context Precision RAGAS mide qué proporción de los chunks
recuperados es pertinente; `expected_sources` lista las fuentes *necesarias*, no todas las
pertinentes, así que una precisión contra esa lista contaría como error toda fuente pertinente no
listada y subestimaría sistemáticamente. Context Recall RAGAS se mide por afirmaciones de la
respuesta de referencia; recall@k se mide por archivos. Aplicarles los números 0,75/0,70 sería poner
un umbral calibrado para otro instrumento. Se reportan sin PASS/FAIL.

Los umbrales se comparan contra la **media entre corridas** del agregado. Una métrica mapeada que no
se computó (p. ej. `--no-judge`) MUST reportarse como `not_evaluated`, nunca como PASS.

Exit codes, distintos por causa: **0** todo lo mapeado y evaluado pasa; **1** algún agregado mapeado
queda bajo su umbral; **2** error de la herramienta (argumentos o dataset inválidos, error de un
turno, salida inválida del juez, `--out` rechazado). Ante 2 el reporte MUST escribirse igual si ya
hay resultados, marcado `complete: false`. Si concurren las dos causas, MUST ganar 2: un agregado
sobre datos incompletos no es un FAIL comparable.
(Previously: exit != 0 si `faithfulness < 0.85` o `context_precision < 0.75` RAGAS; `answer_relevancy`
y `context_recall` con umbrales documentados no bloqueantes; un solo código de falla.)

#### Scenario: exit 0 cuando las métricas mapeadas pasan

- **GIVEN** puertos falsos que dan `faithfulness_judged = 0.90` y `answer_relevance_judged = 0.85`
- **WHEN** se ejecuta la herramienta con `--judge`
- **THEN** exit code 0 y el reporte marca PASS en las dos
- _Verificación pytest (unit):_ `test_exit_code_is_0_when_mapped_thresholds_pass`

#### Scenario: exit 1 cuando una métrica mapeada falla

- **GIVEN** puertos falsos que dan `faithfulness_judged = 0.70`
- **WHEN** se ejecuta la herramienta
- **THEN** exit code 1 y el reporte marca FAIL con el valor y el umbral 0.85
- _Verificación pytest (unit):_ `test_exit_code_is_1_when_a_mapped_threshold_fails`

#### Scenario: una métrica no mapeada nunca hace fallar la corrida

- **GIVEN** puertos falsos con recall@k = 0 y MRR = 0, y métricas juzgadas sobre su umbral
- **WHEN** se ejecuta la herramienta
- **THEN** exit code 0 y las métricas de retrieval figuran sin PASS/FAIL, con estado `unmapped`
- _Verificación pytest (unit):_ `test_unmapped_metrics_never_fail_the_run`

#### Scenario: un error de la herramienta es exit 2 y el reporte queda escrito incompleto

- **GIVEN** un use case falso que lanza en el segundo turno de un caso
- **WHEN** se ejecuta la herramienta
- **THEN** exit code 2, y el reporte existe con `complete: false` y el error registrado en ese turno
- _Verificación pytest (unit):_ `test_exit_code_is_2_on_runner_error_and_report_is_still_written`

#### Scenario: sin juez, las métricas juzgadas no pasan por omisión

- **GIVEN** `--no-judge`
- **WHEN** se ejecuta la herramienta
- **THEN** `faithfulness_judged` y `answer_relevance_judged` figuran `not_evaluated`, no PASS
- _Verificación pytest (unit):_ `test_no_judge_reports_mapped_metrics_as_not_evaluated`

---

### Requirement: aislamiento-offline-no-hot-path

La evaluación MUST ser una herramienta de operador offline:
`python -m mobeats_kb.infrastructure.ops.evaluate_answers`, en el mismo paquete y con el mismo modo
de ejecución (desde el pod) que `reingest_letter_spaced_pdfs`. Ningún módulo de `mobeats_kb.api`,
`mobeats_kb.workers`, `mobeats_kb.application`, `mobeats_kb.rag`, `mobeats_kb.ports` ni
`mobeats_kb.domain` MUST importarla. Ningún job de CI ni tarea de Taskfile MUST ejecutarla contra
servicios reales; en CI corren solo sus tests unitarios con puertos falsos, que forman parte de la
suite principal (`apps/backend/tests/unit/`) porque no tocan red, base ni LLM.
(Previously: script en `eval/ragas_eval.py` fuera del paquete, que MUST NOT importar desde
`mobeats_kb.*` salvo para armar un pipeline local, con tests en `tests/eval/` excluidos de la suite
principal. Un módulo de operador vive dentro del paquete, así que la prohibición de importar
`mobeats_kb.*` se invierte: ahora la herramienta importa el paquete y el paquete no la importa a
ella.)

#### Scenario: ningún camino de request importa la herramienta

- **GIVEN** el árbol de `apps/backend/src/mobeats_kb/`
- **WHEN** se recorren los imports (AST) de `api`, `workers`, `application`, `rag`, `ports` y `domain`
- **THEN** ninguno importa `mobeats_kb.infrastructure.ops.evaluate_answers`
- _Verificación pytest (unit):_ `test_evaluate_answers_is_not_imported_by_any_request_path`

#### Scenario: ningún job de CI la ejecuta

- **GIVEN** `.gitlab-ci.yml` y `Taskfile.yml`
- **WHEN** se buscan invocaciones de `evaluate_answers`
- **THEN** no hay ninguna
- _Verificación pytest (unit):_ `test_no_ci_job_runs_the_answer_evaluation`

---

### Requirement: evaluacion-por-herramienta-de-operador

La herramienta MUST aceptar `--org-id <uuid>`, `--dataset <path>`, `--collection-id <uuid>`
(repetible, **al menos uno**) y `--out <path>`, todos obligatorios; y `--runs N` (entero ≥ 1, default
2), `--top-k K` (1..100, default 10, el mismo default que `QueryRequest`), `--judge/--no-judge`
(default `--judge`). Un argumento faltante o fuera de rango MUST terminar con
exit 2 antes de abrir sesión o invocar un LLM.

`--collection-id` es obligatorio a propósito: el conjunto vacío significa 0 chunks, nunca "sin
filtro" (`query-answering §router-composition-root-...`), y un default "todas las colecciones de la
org" sería una decisión de alcance para un sujeto sintético sin perfil de acceso.

#### Scenario: faltan argumentos obligatorios

- **GIVEN** invocaciones sin `--org-id`, sin `--dataset`, sin `--collection-id` y sin `--out`
- **WHEN** se ejecuta cada una
- **THEN** exit code 2 en todas, sin abrir sesión ni invocar un LLM
- _Verificación pytest (unit):_ `test_evaluate_answers_requires_org_dataset_collection_and_out`

#### Scenario: --runs y --top-k fuera de rango

- **GIVEN** `--runs 0`, `--top-k 0` y `--top-k 101`
- **WHEN** se ejecuta cada una
- **THEN** exit code 2
- _Verificación pytest (unit):_ `test_evaluate_answers_rejects_out_of_range_runs_and_top_k`

---

### Requirement: el-runner-compone-el-use-case-igual-que-t1-y-no-persiste

Cada turno MUST ejecutarse con `QueryKnowledgeUseCase.stream(...)` compuesto como lo compone T1 en
`api/query_turn.py` (`_retrieve_and_generate`), **sin modificar `query_turn.py`**: sesión y
transacción propias → `set_tenant_guc(conn, Claims(org_id=--org-id, sub="eval-runner"))` ANTES de
cualquier SQL → `PgVectorRetrievalAdapter(conn)`, `PostgresSourceFormatReader(conn)` y el reader del
inventario de clientes sobre esa conexión → use case con `embedding`, `search`, `llm` y `fast_llm` de
las mismas factories que usa la API, `aggregate_guard_enabled` de settings e `inventory_enabled` del
`QueryTuning` resuelto. El constructor MUST recibir **el mismo conjunto de kwargs, con valores del
mismo tipo y los mismos valores derivados de settings y del tuning** que en T1. Los tunables MUST
resolverse una vez por ejecución con `QueryTuningPort.for_org(org_id)`.

La herramienta MUST NOT persistir nada: ni conversaciones ni turnos (no hay T0 ni T2) ni ninguna otra
fila. Sus únicas sentencias MUST ser los `set_config` del GUC y lecturas.

(Previously, `inventario-documentos-por-cliente`: la composición no incluía el reader del inventario
ni `inventory_enabled`.)

#### Scenario: la construcción del use case no deriva de la de T1

- **GIVEN** un espía sobre `QueryKnowledgeUseCase.__init__`
- **WHEN** se ejecuta un turno de T1 (con dependencias falsas) y un turno de la herramienta
- **THEN** los dos registran los mismos nombres de kwargs, los mismos tipos por kwarg y los mismos
  `aggregate_guard_enabled` e `inventory_enabled`
- _Verificación pytest (unit):_ `test_evaluate_answers_builds_the_use_case_like_the_query_turn` — test EXISTENTE, **cuerpo modificado** (compara también `inventory_enabled`)

#### Scenario: el GUC se arma antes del retrieval, con el sujeto sintético

- **GIVEN** espías de `set_tenant_guc` y de `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** corre un turno
- **THEN** `set_tenant_guc` se llamó antes, con `org_id` del argumento y `sub == "eval-runner"`
- _Verificación pytest (unit):_ `test_evaluate_answers_arms_the_tenant_guc_before_retrieval`

#### Scenario: nunca escribe en la base

- **GIVEN** un registrador de las sentencias ejecutadas en la conexión
- **WHEN** corre un dataset de dos casos multi-turno
- **THEN** no hay ningún `INSERT`, `UPDATE` ni `DELETE`, y no se instanció el repositorio de conversación
- _Verificación pytest (unit):_ `test_evaluate_answers_never_writes_to_the_database`

---

### Requirement: los-turnos-de-un-caso-se-encadenan-en-vivo

Dentro de un caso, la respuesta **generada** del turno N MUST entrar como historial del turno N+1
mediante `rag.history.build_history(..., answer_max_chars=tuning.history_answer_max_chars)`,
respetando `tuning.history_turns` (los últimos N turnos). El primer turno MUST correr sin historial.
Un turno fallido o sin respuesta MUST NOT entrar al historial (misma regla que T0). `history_turns = 0`
MUST hacer que cada turno corra sin historial. Cada corrida (`--runs`) MUST empezar cada caso desde
cero: ninguna respuesta de una corrida entra al historial de otra.

#### Scenario: la respuesta generada alimenta el turno siguiente

- **GIVEN** un caso de dos turnos y un use case falso que registra el `history` recibido
- **WHEN** corre el caso
- **THEN** el turno 1 recibió `history == []` y el turno 2 un historial con la respuesta generada en el 1
- _Verificación pytest (unit):_ `test_evaluate_answers_feeds_the_generated_answer_as_history_of_the_next_turn`

#### Scenario: se respetan history_turns y history_answer_max_chars

- **GIVEN** un caso de cuatro turnos, `history_turns = 2`, `history_answer_max_chars = 200` y respuestas de 500 caracteres
- **WHEN** corre el cuarto turno
- **THEN** su historial tiene los turnos 2 y 3, cada respuesta de a lo sumo 200 caracteres; con `history_turns = 0`, vacío
- _Verificación pytest (unit):_ `test_evaluate_answers_honors_history_turns_and_answer_max_chars`

---

### Requirement: metricas-deterministicas-de-retrieval-citas-y-latencia

Por turno, siempre, la herramienta MUST computar (definiciones normativas, que el reporte MUST
repetir):

| Métrica | Definición |
|---|---|
| `hit_at_k` | 1 si algún `expected_sources` está entre los primeros k `source_url` **distintos** de `sources`, en orden de primera aparición; si no, 0 |
| `mrr` | 1/rango del primer `source_url` distinto que está en `expected_sources`; 0 si ninguno |
| `recall_at_k` | \|expected ∩ primeros k distintos\| / \|expected\| |
| `citation_validity` | fracción de marcadores `[source: X]` distintos de la respuesta cuyo X ∈ `source_url` de `sources`; `null` si la respuesta no cita |
| `declined` | `true` si `sources == []` o la respuesta es nula o vacía. Es una **cota inferior**: un generador que declara falta de información teniendo fuentes no se cuenta |
| `ttft_ms` | desde la invocación de `stream()` hasta el primer `Delta`; `null` si no hubo deltas. **No** es comparable con `rag.stream.ttft_ms`, que mide desde la apertura del turno HTTP |
| `total_latency_ms` | desde la invocación de `stream()` hasta `Completed` |
| `usage` | `input_tokens`, `output_tokens`, `cost_usd` y `model` tal como los devuelve el use case |

k es `--top-k`. Con `expected_sources` vacío, `hit_at_k`, `mrr` y `recall_at_k` MUST ser `null` y
quedar fuera de los agregados (el reporte cuenta cuántos turnos se excluyeron).

#### Scenario: el ranking se mide sobre source_url distintos en orden

- **GIVEN** `sources` con `source_url` `[a, a, b, c]`, `expected_sources = [c]` y k = 2
- **WHEN** se computan las métricas
- **THEN** `hit_at_k == 0`, `mrr == 1/3` y `recall_at_k == 0`
- _Verificación pytest (unit):_ `test_retrieval_metrics_rank_distinct_source_urls_in_order`

#### Scenario: validez de citas

- **GIVEN** una respuesta que cita `[source: a]` y `[source: z]` con `sources` = `[a, b]`, y otra sin citas
- **WHEN** se computa `citation_validity`
- **THEN** la primera da 0.5 y la segunda `null`
- _Verificación pytest (unit):_ `test_citation_validity_counts_only_cited_sources_in_the_retrieved_set`

#### Scenario: declinación y turnos sin fuente esperada

- **GIVEN** un turno con `sources == []` y otro con `expected_sources == []`
- **WHEN** se computan las métricas
- **THEN** el primero tiene `declined == true`; el segundo tiene las tres métricas de ranking en `null` y no entra al agregado
- _Verificación pytest (unit):_ `test_declined_and_unexpected_source_turns_are_handled`

#### Scenario: TTFT y latencia salen del stream

- **GIVEN** un use case falso con reloj controlado: `Sources` en t=100 ms, primer `Delta` en t=300 ms, `Completed` en t=900 ms
- **WHEN** corre el turno
- **THEN** `ttft_ms == 300` y `total_latency_ms == 900`; sin deltas, `ttft_ms is None`
- _Verificación pytest (unit):_ `test_ttft_and_total_latency_are_measured_from_the_stream`

---

### Requirement: metricas-juzgadas-por-llm-opcionales

Con `--judge`, por turno con respuesta, la herramienta MUST pedir a un LLM juez, mediante
`LLMPort.generate_tool` (salida estructurada), puntajes en [0, 1]:

- `faithfulness_judged`: ¿lo afirmado en la respuesta está soportado por los **textos** de `sources`
  (el texto que vio el modelo)? `null` si `sources == []`.
- `answer_relevance_judged`: ¿la respuesta responde la pregunta del turno?
- `answer_correctness_judged`: ¿coincide con `reference_answer`? Solo si el turno la trae.

El juez MUST construirse con el proveedor que resuelve settings (en dev, Bedrock por IRSA según
ADR-039; la herramienta MUST NOT suponer `ANTHROPIC_API_KEY`). El modelo del juez MUST ser
el modelo **primario** (`get_llm_adapter()`:
`bedrock_model_id`, Sonnet 4.6 en dev), distinto del que genera (`get_fast_llm_adapter()`: Haiku 4.5
en dev), para no autoevaluarse. Cuando no hay división de modelos (proveedor `claude`, o `bedrock`
sin `bedrock_fast_model_id`) los dos coinciden: el reporte MUST marcarlo con
`judge_is_generator_model: true` y la herramienta MUST advertirlo por stderr. Una salida del juez sin
puntaje o fuera de [0, 1] MUST registrarse como `judge_error` en ese turno (métrica `null`), no
redondearse. Con `--no-judge` MUST NOT haber ninguna llamada al juez.

No hay flag para elegir otro modelo de juez (decisión del usuario, 2026-10-21): ofrecerlo exigiría
duplicar la composición del adaptador por proveedor que vive en `api/dependencies`, y la división
primario/rápido ya separa juez y generador en dev. Juzgar con otro modelo se hace cambiando el modelo
primario en el entorno de la corrida (`BEDROCK_MODEL_ID`), que el generador no usa cuando hay modelo
rápido.

#### Scenario: faithfulness se juzga contra los textos recuperados

- **GIVEN** un juez falso que registra lo que recibe y `sources` con textos conocidos
- **WHEN** corre un turno con `--judge`
- **THEN** la llamada de faithfulness contiene la respuesta y esos textos, y se hizo por `generate_tool`
- _Verificación pytest (unit):_ `test_judge_scores_faithfulness_against_the_retrieved_source_texts`

#### Scenario: el juez por defecto es el modelo primario y la coincidencia se marca

- **GIVEN** settings `bedrock` con modelo primario P y rápido F, y luego `bedrock` sin rápido
- **WHEN** se arma el juez
- **THEN** en el primer caso el modelo del juez es P y `judge_is_generator_model` es `false`; en el segundo es `true`
- _Verificación pytest (unit):_ `test_judge_model_defaults_to_the_primary_model_and_flags_self_grading`

#### Scenario: una salida inválida del juez es un error registrado

- **GIVEN** un juez falso que devuelve `{"score": 1.4}` y luego `{}`
- **WHEN** corre el turno
- **THEN** la métrica es `null`, el turno lleva `judge_error`, y la corrida termina con exit 2
- _Verificación pytest (unit):_ `test_invalid_judge_output_is_recorded_as_a_judge_error`

#### Scenario: sin juez no hay llamadas al juez

- **GIVEN** `--no-judge` y un juez falso que lanza `AssertionError` si se invoca
- **WHEN** corre un dataset completo
- **THEN** termina sin invocarlo
- _Verificación pytest (unit):_ `test_no_judge_makes_no_judge_calls`

---

### Requirement: reporte-json-comparable-fuera-del-repo

La herramienta MUST escribir en `--out` un JSON con: `format_version`; `complete`; configuración
(`org_id`, `collection_ids`, `top_k`, `runs`, `judge`, tunables resueltos); ids de modelo (generador
tal como lo reporta `usage.model`, juez, embeddings); `dataset_sha256` y conteo de casos y turnos (NO
la ruta del dataset); `git_sha` si está disponible en el entorno, si no `null`; por corrida y por
turno: pregunta, respuesta, `retrieval_question`, `rewritten` (`retrieval_question != question`),
`source_url` recuperados y todas las métricas; y por métrica: definición, estado de mapeo al PRD,
y agregado con `mean`, `min`, `max`, `stdev` y `n` **entre corridas**. Con `n < 3` el agregado MUST
llevar `anecdotal: true`.

`git_sha` se lee de la variable de entorno `GIT_SHA`. La etapa `runtime` de la imagen del api MUST
declarar `ARG GIT_SHA` y exportarlo como `ENV GIT_SHA` después de su última instrucción `RUN`, `COPY`
o `ADD`, y el build de CI de esa imagen MUST pasar `build-arg:GIT_SHA` con `$CI_COMMIT_SHA`. Un build
sin el argumento deja la variable vacía y el reporte escribe `null`.

El reporte contiene respuestas generadas a partir de documentos reales: `--out` MUST rechazarse
(exit 2, antes de ejecutar nada) si resuelve dentro de un árbol de trabajo de Git.

#### Scenario: el reporte trae configuración, modelos, hash y métricas por turno

- **GIVEN** una corrida con puertos falsos sobre el ejemplo sintético
- **WHEN** se lee el JSON de `--out`
- **THEN** trae todos los campos listados, `dataset_sha256` coincide con el del archivo, y la ruta del dataset no aparece
- _Verificación pytest (unit):_ `test_report_contains_config_models_dataset_hash_and_per_turn_metrics`

#### Scenario: la imagen del api hornea el commit en GIT_SHA sin romper el caché

- **GIVEN** `apps/backend/Dockerfile`
- **WHEN** se lee la etapa `runtime`
- **THEN** declara `ARG GIT_SHA`, exporta `ENV GIT_SHA=${GIT_SHA}` y `LABEL org.opencontainers.image.revision=${GIT_SHA}`, los tres después de la última `RUN`/`COPY`/`ADD` de la etapa, y la etapa `builder` no menciona `GIT_SHA`
- _Verificación pytest (unit):_ `test_runtime_stage_bakes_git_sha_after_its_last_heavy_layer`

#### Scenario: el build de CI del api pasa el commit completo

- **GIVEN** `.gitlab/ci/build.yml`
- **WHEN** se leen `.buildkit_ecr` y `build:api`
- **THEN** el `script` de `.buildkit_ecr` pasa `--opt build-arg:GIT_SHA="$CI_COMMIT_SHA"`, y `build:api` extiende `.buildkit_ecr` sin sobreescribir `script`
- _Verificación pytest (unit):_ `test_ci_api_build_passes_the_commit_sha_as_git_sha`

#### Scenario: agregados con dispersión y aviso de anécdota

- **GIVEN** `--runs 2` con valores de faithfulness 0.8 y 0.9, y luego `--runs 3`
- **WHEN** se lee el agregado
- **THEN** con 2 corridas `mean == 0.85`, `min == 0.8`, `max == 0.9`, `n == 2` y `anecdotal == true`; con 3, `anecdotal == false`
- _Verificación pytest (unit):_ `test_report_aggregates_mean_and_spread_and_flags_anecdotal_runs`

#### Scenario: la reescritura del seguimiento queda registrada

- **GIVEN** un caso de dos turnos donde el analizador falso reescribe el segundo
- **WHEN** se lee el reporte
- **THEN** el turno 2 trae la reescritura en `retrieval_question` y `rewritten == true`; el turno 1, `rewritten == false`
- _Verificación pytest (unit):_ `test_report_records_the_retrieval_question_of_each_turn`

#### Scenario: --out dentro de un repo se rechaza

- **GIVEN** un directorio temporal con `git init` y `--out` apuntando adentro
- **WHEN** se ejecuta la herramienta
- **THEN** exit code 2 sin invocar el use case, y no se escribe ningún archivo
- _Verificación pytest (unit):_ `test_evaluate_answers_refuses_an_out_path_inside_a_git_work_tree`

#### Scenario: los nombres de métrica no son los de RAGAS

- **GIVEN** un reporte cualquiera
- **WHEN** se listan sus claves de métrica
- **THEN** ninguna es `faithfulness`, `answer_relevancy`, `context_precision` ni `context_recall`, y cada una trae `definition`
- _Verificación pytest (unit):_ `test_report_metric_names_are_not_ragas_names_and_carry_definitions`

---

### Requirement: sin-dependencia-ragas-ni-script-heredado

`ragas` MUST NOT figurar en ningún grupo de dependencias de `apps/backend/pyproject.toml` ni como
paquete en `apps/backend/uv.lock`. El directorio `apps/backend/eval/` (stub `ragas_eval.py` y
`dataset/ragas_dataset.json`) MUST NOT existir.

#### Scenario: ragas no es dependencia

- **GIVEN** `pyproject.toml` y `uv.lock`
- **WHEN** se buscan entradas de `ragas`
- **THEN** no hay ninguna, en ningún grupo ni en el lock
- _Verificación pytest (unit):_ `test_ragas_is_not_a_backend_dependency`

#### Scenario: el script heredado no existe

- **GIVEN** el árbol `apps/backend/`
- **WHEN** se busca `eval/`
- **THEN** no existe
- _Verificación pytest (unit):_ `test_legacy_ragas_eval_directory_is_gone`

---

> **Nota de reconciliación (no normativa):**
>
> 1. **Desvío deliberado del PRD §6.1.** El PRD pide un golden dataset "versionado en Git" en
>    `eval/datasets/{project_id}/golden.json`. Acá el dataset real vive fuera de Git y en el repo hay
>    solo el formato y un ejemplo sintético: los documentos del KB de dev contienen datos personales,
>    también en sus nombres de archivo, que es justo lo que `expected_sources` nombra. Ver
>    `dataset-gold-standard-estructura-valida`.
>
> 2. **Context Precision y Context Recall quedan sin mapear.** Context Precision RAGAS mide la
>    proporción de chunks recuperados pertinentes, y `expected_sources` lista las fuentes
>    *necesarias*, no todas las pertinentes: una precisión contra esa lista subestimaría
>    sistemáticamente. Context Recall RAGAS se mide por afirmaciones de la respuesta de referencia, y
>    recall@k por archivos. hit@k, MRR y recall@k se reportan sin PASS/FAIL. Consecuencia: el
>    disparador de AD-004 (ADR-028, `context_precision < 0.75`) queda sin instrumento; la decisión la
>    toma una persona comparando corridas. Ver `thresholds-objetivo-prd-6-1`.
>
> 3. **Faithfulness y Answer Relevancy se mapean con otro instrumento.** `faithfulness_judged` y
>    `answer_relevance_judged` responden la misma pregunta que sus homónimas del PRD, pero las juzga
>    un LLM (el modelo primario, distinto del que genera cuando hay división de modelos). Los umbrales
>    0,85 y 0,80 se aplican a la media entre corridas.
>
> 4. **Sin modo de puntajes fabricados.** El `--llm-mock` del script anterior no se trasladó: los
>    tests inyectan puertos falsos, y un modo que fabrica puntajes podría producir un reporte
>    indistinguible de uno real.
