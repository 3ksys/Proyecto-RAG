# Delta for rag-evaluation

Base: `openspec/specs/rag-evaluation/spec.md`. Carril **Chico** (sin migración, sin capability
nueva, sin auth/RLS): spec delta + tasks inline, sin `proposal` ni `design`.

**Problema.** `evaluate_answers` escribe `git_sha` desde la variable de entorno `GIT_SHA`
(`infrastructure/ops/evaluate_answers/report.py`, `git_sha_from_env`, `getenv(...) or None`), pero
ninguna imagen la define: en el pod el campo es siempre `null` y dos corridas no pueden atarse a un
commit (`docs/setup/evaluate-answers-runbook.md`, "Limitaciones conocidas", punto 2).

**Decisión.** El commit se hornea en la imagen del api (api y worker comparten imagen): la etapa
`runtime` de `apps/backend/Dockerfile` declara `ARG GIT_SHA=""`, lo exporta como `ENV GIT_SHA` y lo
publica en `LABEL org.opencontainers.image.revision`, **al final de la etapa**, después de la última
instrucción `RUN`/`COPY`/`ADD`, para que un SHA nuevo en cada commit no invalide el caché de las capas
pesadas. El build de CI compartido (`.buildkit_ecr` en `.gitlab/ci/build.yml`) pasa
`--opt build-arg:GIT_SHA="$CI_COMMIT_SHA"`; `build:api` hereda ese `script`. `build:frontend`
sobreescribe `script` y no recibe el argumento (su Dockerfile no lo declara). Los builds locales
(`Taskfile.yml`, sin `--build-arg`) dejan `GIT_SHA` vacío y el reporte escribe `null`, que es el
comportamiento ya cubierto por `or None`.

**Alternativa descartada.** Inyectar `GIT_SHA` desde el chart de Helm a partir de `image.tag`: el tag
es `${CI_COMMIT_REF_SLUG}-${CI_COMMIT_SHORT_SHA}` (SHA corto con prefijo, no el commit completo) y
depende de que el deploy pase el tag correcto; una imagen re-etiquetada o desplegada a mano mentiría
sobre su contenido. Horneado en la imagen, el SHA viaja con los bytes que describe.

## MODIFIED Requirements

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
