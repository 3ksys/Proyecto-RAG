# Spec: rag-evaluation

> **Capability:** `rag-evaluation`
> **Origen:** `openspec/changes/bloque-5-rag-engine/specs/rag-evaluation/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-5-rag-engine`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `rag-evaluation` |
| Change | `bloque-5-rag-engine` |
| Tarea roadmap | B5.10 |
| Trazabilidad proposal | §What Changes §7 "Evaluacion RAGAS"; §Out of Scope "Faithfulness en runtime"; §Riesgos R3 (SLA P95 2000ms — faithfulness offline), R4 (grounding debil — RAGAS mide faithfulness); §Strict TDD §3 "RAGAS (B5.10): eval offline de calidad" |
| Decisiones resueltas | AD-004 (RRF puro k=60; cross-encoder solo si `context_precision < 0.75` — RAGAS define el umbral de escalacion); AD-005 (faithfulness → RAGAS offline, NO en hot path; confidence de retrieval en runtime) |
| ADR relacionados | ADR-028 (RRF/AD-004 — umbral escalacion cross-encoder); ADR-029 (confidence/AD-005 — faithfulness offline) |
| Archivos afectados | `apps/backend/pyproject.toml` (grupo dev: `ragas`); `eval/ragas_eval.py` (nuevo — script offline); `eval/dataset/ragas_dataset.json` (nuevo — dataset pequeno gold-standard); `tests/eval/test_ragas_script.py` (nuevo — tests del script, NO del gate de pytest principal) |
| Depende de | B5.1 (`ClaudeAdapter`/`LLMPort` — generacion); B5.3 (`RetrievalPort`/`PgVectorRetrievalAdapter` — retrieval semantico); B5.4 (RRF — reranking, scores para feedback AD-004); B5.5/B5.6 (grafo LangGraph completo — `build_graph`, nodos `generator`/`validator`); B5.8 (use cases y endpoints cableados — se evalua el path real de `/query`) |
| Habilita | Cierre de B5 (gate offline de calidad antes de abrir B6); feedback loop para AD-004 (cross-encoder si `context_precision < 0.75`); B7 (observabilidad — los scores RAGAS alimentan dashboards SigNoz) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest tests/eval/test_ragas_script.py -v --tb=short` — tests del script RAGAS (carga dataset, computa metricas, valida thresholds) usando mocks del LLM y adaptadores; la ejecucion completa de RAGAS es OFFLINE (NO corre en el gate principal de CI) |

---

## Nota de testing (Strict TDD)

Esta capability es un script de evaluacion offline. Los tests DEBEN:
- Verificar la estructura y carga del dataset gold-standard (`ragas_dataset.json`).
- Verificar que el script computa las cuatro metricas RAGAS (`faithfulness`,
  `answer_relevancy`, `context_precision`, `context_recall`) a partir de un dataset
  de prueba minimo (MAY usar fixtures con respuestas y contextos conocidos).
- Verificar que el script retorna exit code 0 cuando todos los thresholds se cumplen
  y exit code != 0 cuando alguno falla (feedback de calidad accionable).
- Verificar el bloque de feedback AD-004: si `context_precision < 0.75`, el script
  MUST imprimir la advertencia de escalacion a cross-encoder.
- NO requerir una instancia real de Claude ni de Postgres para correr los tests del
  script (usar mocks/fakes de LLM y retrieval).
- NO ejecutarse en el gate principal de pytest (`pytest apps/backend/tests/`); el
  script de eval MUST poder correrse manualmente con `uv run python eval/ragas_eval.py`
  o `uv run pytest tests/eval/`.

El test de RED canonico es `test_ragas_script_loads_dataset_and_computes_metrics`:
falla porque `eval/ragas_eval.py` no existe todavia.

Runner: `uv run pytest tests/eval/test_ragas_script.py -v --tb=short`

> **RAGAS no corre en el hot path ni en el gate de CI principal.** Es evaluacion
> offline que se ejecuta manualmente en el cierre del bloque (o en un job CI separado
> no bloqueante). El gate de pytest `apps/backend/tests/` NO importa ni ejecuta
> `eval/ragas_eval.py`.

---

## Requirements

### Requirement: ragas-en-dependencias-dev

`ragas` MUST agregarse al grupo `dev` de `pyproject.toml` (no al grupo de dependencias
de produccion). MUST pinearse con un rango de version compatible (p.ej. `ragas>=0.1,<1`
o la version estable al momento del apply). El grupo `dev` es el mismo que contiene
`pytest`, `testcontainers` y otras dependencias de desarrollo. `ragas` MUST NOT aparecer
en las dependencias de produccion del proyecto.

#### Scenario: ragas esta en el grupo dev de pyproject

- **GIVEN** el archivo `apps/backend/pyproject.toml` con las dependencias del proyecto
- **WHEN** se lee la seccion `[dependency-groups]` o `[project.optional-dependencies]`
  del grupo `dev`
- **THEN** existe una entrada `ragas` con un rango de version valido
- **AND** `ragas` NO aparece en la seccion `[project.dependencies]` (produccion)
- _Verificacion pytest:_ `test_ragas_is_in_dev_dependencies`

#### Scenario: ragas se puede importar en el entorno de desarrollo

- **GIVEN** el entorno virtual con `uv sync --group dev` ejecutado
- **WHEN** `import ragas` en un script Python
- **THEN** no lanza `ImportError`
- _Verificacion pytest:_ `test_ragas_importable_in_dev_env`

---

### Requirement: dataset-gold-standard-estructura-valida

El dataset gold-standard MUST residir en `eval/dataset/ragas_dataset.json` y contener
al menos 3 entradas (query + ground_truth + expected_contexts). Cada entrada MUST tener
los campos: `question` (str), `ground_truth` (str — respuesta esperada), y
`reference_contexts` (list[str] — chunks que la respuesta deberia citar). El dataset
MUST ser suficientemente pequeno para correr en segundos en modo offline (MAY tener entre
3 y 10 entradas para la evaluacion inicial). El formato MUST seguir el contrato de
`ragas.EvaluationDataset` o compatible (columnas: `user_input`, `response`, `retrieved_contexts`,
`reference`).

#### Scenario: el dataset tiene estructura valida con campos requeridos

- **GIVEN** el archivo `eval/dataset/ragas_dataset.json`
- **WHEN** se carga con `json.load` y se itera sobre las entradas
- **THEN** cada entrada tiene los campos `question`, `ground_truth`, y `reference_contexts`
- **AND** `reference_contexts` es una lista no vacia de strings
- **AND** el dataset tiene al menos 3 entradas
- _Verificacion pytest:_ `test_dataset_has_valid_structure`

#### Scenario: el dataset contiene al menos una query sobre contenido musical (dominio Mobeats)

- **GIVEN** el archivo `eval/dataset/ragas_dataset.json`
- **WHEN** se carga y se inspecciona el campo `question` de cada entrada
- **THEN** al menos una entrada tiene una pregunta sobre el dominio de la plataforma
  (p.ej. sobre tracks, artistas, specs de produccion musical, o similar)
- _Verificacion pytest:_ `test_dataset_contains_domain_relevant_query`

---

### Requirement: script-computa-cuatro-metricas-ragas

El script `eval/ragas_eval.py` MUST computar las cuatro metricas RAGAS definidas en el
PRD §6.1: `faithfulness`, `answer_relevancy`, `context_precision`, `context_recall`.
El script MUST aceptar un dataset (leido de `eval/dataset/ragas_dataset.json` por defecto,
o uno custom via argumento CLI `--dataset`). MUST imprimir un reporte con el score de cada
metrica (float en [0,1]). El LLM usado para la evaluacion RAGAS MUST ser configurable
(por defecto usa el `ClaudeAdapter` con `claude-sonnet-4-6`; SHOULD aceptar un parametro
`--llm-mock` para usar respuestas fijas en tests sin llamar a la API de Anthropic).

#### Scenario: el script imprime los cuatro scores al finalizar

- **GIVEN** `eval/ragas_eval.py` con `--llm-mock` activado
- **AND** el dataset gold-standard cargado
- **WHEN** se ejecuta `python eval/ragas_eval.py --llm-mock`
- **THEN** la salida contiene las cuatro metricas: `faithfulness`, `answer_relevancy`,
  `context_precision`, `context_recall`
- **AND** cada score es un float en el rango [0.0, 1.0]
- _Verificacion pytest:_ `test_script_prints_four_ragas_metrics`

#### Scenario: el script acepta un dataset custom via --dataset

- **GIVEN** un dataset JSON temporal con 3 entradas validas
- **WHEN** `python eval/ragas_eval.py --dataset /tmp/custom_dataset.json --llm-mock`
- **THEN** el script usa el dataset custom (no el default) y completa sin error
- _Verificacion pytest:_ `test_script_accepts_custom_dataset_path`

#### Scenario: el script computa metricas con valores conocidos sobre dataset fixture

- **GIVEN** un dataset fixture donde la respuesta generada es una copia exacta del
  ground_truth y los contextos recuperados son identicos a `reference_contexts`
- **WHEN** se computan las metricas con el LLM mock (que retorna respuestas perfectas)
- **THEN** `faithfulness` >= 0.9 y `context_precision` >= 0.9 (aproximacion con mock)
- **AND** los scores son deterministas para el mismo dataset y mock
- _Verificacion pytest:_ `test_script_produces_high_scores_on_perfect_fixture`

---

### Requirement: thresholds-objetivo-prd-6-1

El script MUST comparar cada metrica contra los thresholds objetivo del PRD §6.1:
`faithfulness >= 0.85` y `context_precision >= 0.75`. MUST imprimir un resumen
indicando si cada threshold se cumple (PASS) o no (FAIL). Si alguna metrica no alcanza
su threshold, el script MUST retornar exit code != 0 para que un job CI opcional
pueda detectarlo. `answer_relevancy` y `context_recall` SHOULD tener thresholds
documentados en el script (MAY ser `answer_relevancy >= 0.80` y `context_recall >= 0.70`
como objetivos secundarios), pero NO son bloqueantes para el exit code en B5.

#### Scenario: exit code 0 cuando faithfulness y context_precision superan thresholds

- **GIVEN** el script con LLM mock que produce `faithfulness=0.90` y `context_precision=0.80`
- **WHEN** se ejecuta `python eval/ragas_eval.py --llm-mock`
- **THEN** el proceso termina con exit code 0
- **AND** la salida indica PASS para `faithfulness` y PASS para `context_precision`
- _Verificacion pytest:_ `test_script_exits_0_when_thresholds_pass`

#### Scenario: exit code distinto de 0 cuando faithfulness no alcanza el threshold

- **GIVEN** el script con LLM mock configurado para producir `faithfulness=0.70`
  (por debajo de 0.85)
- **WHEN** se ejecuta `python eval/ragas_eval.py --llm-mock`
- **THEN** el proceso termina con exit code != 0
- **AND** la salida indica FAIL para `faithfulness` con el score obtenido y el threshold
- _Verificacion pytest:_ `test_script_exits_nonzero_when_faithfulness_below_threshold`

#### Scenario: exit code distinto de 0 cuando context_precision no alcanza el threshold

- **GIVEN** el script con LLM mock configurado para producir `context_precision=0.60`
  (por debajo de 0.75)
- **WHEN** se ejecuta `python eval/ragas_eval.py --llm-mock`
- **THEN** el proceso termina con exit code != 0
- **AND** la salida indica FAIL para `context_precision` con el score obtenido y el threshold
- _Verificacion pytest:_ `test_script_exits_nonzero_when_context_precision_below_threshold`

---

### Requirement: feedback-ad-004-cross-encoder

Cuando `context_precision < 0.75` (threshold PRD §6.1), el script MUST imprimir un
mensaje de advertencia explicitando que AD-004 recomienda evaluar el cross-encoder
como reemplazo del reranker RRF. El mensaje MUST mencionar el score obtenido, el
threshold (0.75), y la accion recomendada (evaluar cross-encoder segun AD-004).
Este feedback es accionable: el equipo SHOULD leer este mensaje al cerrar B5 para
decidir si AD-004 requiere escalacion en B6/B7.

#### Scenario: advertencia de cross-encoder cuando context_precision esta por debajo del umbral

- **GIVEN** el script con LLM mock configurado para producir `context_precision=0.65`
- **WHEN** se ejecuta `python eval/ragas_eval.py --llm-mock`
- **THEN** la salida contiene una advertencia que menciona "cross-encoder" y "AD-004"
- **AND** la advertencia incluye el score obtenido (0.65) y el threshold (0.75)
- _Verificacion pytest:_ `test_script_warns_cross_encoder_when_context_precision_low`

#### Scenario: sin advertencia de cross-encoder cuando context_precision supera el umbral

- **GIVEN** el script con LLM mock configurado para producir `context_precision=0.80`
- **WHEN** se ejecuta `python eval/ragas_eval.py --llm-mock`
- **THEN** la salida NO contiene la advertencia de cross-encoder
- **AND** el script indica que el reranker RRF es suficiente para el threshold actual
- _Verificacion pytest:_ `test_script_no_cross_encoder_warning_when_threshold_met`

---

### Requirement: aislamiento-offline-no-hot-path

El script `eval/ragas_eval.py` MUST ser completamente independiente del hot path de
la API. MUST NOT importarse desde ningun modulo de `mobeats_kb.api`, `mobeats_kb.rag`,
`mobeats_kb.application`, `mobeats_kb.ports` ni `mobeats_kb.domain`. MUST NOT ejecutarse
automaticamente al correr `uv run pytest apps/backend/tests/` (el gate principal de CI).
El script MAY importar puertos y adaptadores solo para construir un pipeline de evaluacion
local (fuera del contexto de la API). `ragas` MUST NOT aparecer en `forbidden_modules`
de import-linter para los modulos de produccion (es una dep de dev que vive en `eval/`).

#### Scenario: el script de eval no esta importado por ningun modulo de produccion

- **GIVEN** el codebase con import-linter configurado
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 (ningun modulo de `mobeats_kb.*` importa `eval.ragas_eval` ni `ragas`)
- _Verificacion pytest:_ `test_lint_imports_ragas_not_in_production_modules`

#### Scenario: el gate principal de pytest no ejecuta el script de eval

- **GIVEN** el suite de tests `apps/backend/tests/`
- **WHEN** se ejecuta `uv run pytest apps/backend/tests/ -v`
- **THEN** ningun test de `tests/eval/` se recolecta ni ejecuta
- **AND** el tiempo total del suite no incluye llamadas a la API de Anthropic
- _Verificacion pytest:_ `test_eval_tests_not_collected_in_main_suite`

---

> **Nota de reconciliacion design-vs-proposal:**
>
> 1. **Consistencia de thresholds**: el design (§11, AD-005) y el proposal (§What Changes §7,
>    §Trazabilidad PRD §6.1) coinciden en `faithfulness >= 0.85` y `context_precision >= 0.75`
>    como thresholds objetivo. No hay conflicto.
>
> 2. **Metricas secundarias**: el proposal menciona `answer_relevancy` y `context_recall`
>    sin thresholds explicitos. El design no los contradice. Esta spec les asigna thresholds
>    documentados no bloqueantes (`answer_relevancy >= 0.80`, `context_recall >= 0.70`) como
>    MAY — si el design los fija en el apply, gana el design.
>
> 3. **Ubicacion del dataset**: ni el design ni el proposal especifican la ubicacion exacta
>    del dataset gold-standard. Esta spec lo fija en `eval/dataset/ragas_dataset.json` por
>    convencion de separacion offline/produccion. No hay conflicto con ningun ADR.
>
> 4. **Mecanismo --llm-mock**: el design no especifica como se parametriza el LLM en el
>    script de eval para tests. Esta spec introduce `--llm-mock` como mecanismo de
>    inyeccion de dependencias para hacer los tests del script unit-testeables sin llamadas
>    reales a Anthropic. Es una decision de implementacion consistente con Strict TDD y con
>    el confinamiento de `anthropic` a `infrastructure/adapters/llm/`.
>
> 5. **tests/eval/ vs apps/backend/tests/**: el design dice "no en el gate de pytest" pero
>    no especifica donde viven los tests del script. Esta spec los ubica en `tests/eval/`
>    (raiz del repo, fuera de `apps/backend/tests/`) para garantizar que no se recolecten
>    en el gate principal sin necesidad de configuracion de exclusion en pytest.ini.
