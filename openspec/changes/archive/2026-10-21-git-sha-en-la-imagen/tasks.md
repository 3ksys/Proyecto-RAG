# Tasks — `git-sha-en-la-imagen`

Carril **Chico** (sin migración, sin capability nueva, sin auth/RLS; ningún cambio de Python en
`src/`). Fuente autoritativa: `specs/rag-evaluation/spec.md` (MODIFIED
`reporte-json-comparable-fuera-del-repo`). Un solo lote, escritor único.

- **Strict TDD**: cada unidad arranca con su test en RED observado (fallo por aserción, exit 1; nunca
  por colección) y recién después GREEN.
- EOL por archivo: `apps/backend/Dockerfile` y el runbook son CRLF; `.gitlab/ci/build.yml` es LF.
  Editar preservando el EOL y verificar con `git diff --stat`.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas estimadas | ~200 (test ~90, spec delta ~90, Dockerfile ~12, CI 1, runbook ~4) |
| Riesgo de presupuesto 400 líneas | Low |
| Entrega | mismo PR que `evaluacion-de-respuestas` (el código que lee `GIT_SHA` aún no está en `dev`) |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Low

## Fase 1 — Lote único

- [x] 1.1 **Dockerfile.** RED: `test_runtime_stage_bakes_git_sha_after_its_last_heavy_layer`
  (`apps/backend/tests/unit/test_image_git_sha.py`). GREEN: al final de la etapa `runtime` de
  `apps/backend/Dockerfile`, `ARG GIT_SHA=""`, `ENV GIT_SHA=${GIT_SHA}`,
  `LABEL org.opencontainers.image.revision=${GIT_SHA}`.
- [x] 1.2 **CI.** RED: `test_ci_api_build_passes_the_commit_sha_as_git_sha` (mismo archivo). GREEN:
  `--opt build-arg:GIT_SHA="$CI_COMMIT_SHA"` en el `script` de `.buildkit_ecr`
  (`.gitlab/ci/build.yml`). `build:frontend` NO se toca.
- [x] 1.3 **Runbook.** `docs/setup/evaluate-answers-runbook.md`, "Limitaciones conocidas" punto 2:
  SHA completo en imágenes construidas por CI, `null` en builds locales.
- [x] 1.4 **Mutación** (guard de contrato): (1) borrar `ENV GIT_SHA`; (2) mover ARG/ENV a `builder`;
  (3) borrar el build-arg de `.buildkit_ecr`. Cada mutante muere por aserción.
- [x] 1.5 **Gates**: `ruff check .`, `ruff format --check .`, `mypy src`, `lint-imports`, tests
  dirigidos, `python scripts/check-spec-citations.py`, `task ci:validate`. Suite completa NO aplica
  (sin cambios de Python en `src/`).

## Evidencia de apply

`docker version` → daemon 28.1.1 disponible. Comando dirigido (desde `apps/backend`):
`uv run pytest tests/unit/test_image_git_sha.py --no-cov -q`.

### RED / GREEN por unidad

| Unidad | Test | RED observado (antes del cambio) | GREEN |
|---|---|---|---|
| 1.1 Dockerfile | `test_runtime_stage_bakes_git_sha_after_its_last_heavy_layer` | exit 1, ``AssertionError: exactly one `ARG GIT_SHA=""` in the runtime stage; got 0`` (controles de etapas y de capas pesadas en verde: no es fallo de colección) | pasa tras agregar `ARG`/`ENV`/`LABEL` al final de `runtime` |
| 1.2 CI | `test_ci_api_build_passes_the_commit_sha_as_git_sha` | exit 1, `assert '--opt build-arg:GIT_SHA="$CI_COMMIT_SHA"' in 'buildctl-daemonless.sh build ...'` (control del script compartido en verde) | pasa tras agregar el `--opt` a `.buildkit_ecr` |
| 1.2 (regresión) | `test_no_ci_job_runs_the_answer_evaluation` | exit 1: el primer comentario en `build.yml` nombraba `evaluate_answers`, que ese guard prohíbe en CI | comentario reescrito sin el nombre de la herramienta; pasa |

Set dirigido final (`test_image_git_sha.py`, `test_shutdown_budget.py`, `test_evaluate_answers_cli.py`,
`test_evaluate_answers_report.py`): **46 passed**, exit 0.

### Mutación (backup con `cp` inmediatamente antes, revert con `cp`, sha256 verificado)

| # | Mutante | Aplicado | Resultado | Aserción que lo mata | sha256 restaurado |
|---|---|---|---|---|---|
| 1 | borrar `ENV GIT_SHA=${GIT_SHA}` | OK (`684de43e…` → `25fcb4a8…`) | exit 1, 1 failed / 1 passed | ``exactly one `ENV GIT_SHA=${GIT_SHA}` in the runtime stage; got 0`` | `684de43e…` igual |
| 2 | mover `ARG`/`ENV` a la etapa `builder` | OK (`684de43e…` → `960c3da7…`) | exit 1, 1 failed / 1 passed | ``exactly one `ARG GIT_SHA=""` in the runtime stage; got 0`` | `684de43e…` igual |
| 3 | borrar el build-arg de `.buildkit_ecr` | OK (`1f17d254…` → `8d454f5c…`) | exit 1, 1 failed / 1 passed | `assert '--opt build-arg:GIT_SHA="$CI_COMMIT_SHA"' in ...` | `1f17d254…` igual |

El primer intento del mutante 3 fue MISS (el heredoc colapsó la barra invertida del patrón); se
detectó por el conteo OK/MISS y el hash sin cambio, y se repitió construyendo el literal con `chr(92)`.

### Runtime (imagen real)

- `docker build --build-arg GIT_SHA=test123` (62 s): `os.environ['GIT_SHA'] == 'test123'`,
  `git_sha_from_env() == 'test123'`, etiqueta `org.opencontainers.image.revision == test123`.
- `docker build` sin `--build-arg`: `GIT_SHA == ''` y `git_sha_from_env() is None` (reporte `null`).
- Rebuild con `--build-arg GIT_SHA=other456`: 14 de 14 pasos `RUN`/`COPY`/`ADD`/`WORKDIR` `CACHED`
  (el SHA nuevo no invalida capas pesadas).

### Gates

`ruff check .` OK · `ruff format --check .` OK (519 files) · `mypy src` OK (230 files) ·
`lint-imports` 3 kept / 0 broken · `scripts/check-spec-citations.py` OK (27 no resueltas, ninguna
nueva) · `task ci:validate` exit 0 (`build.yml: OK`). Suite completa: **no aplica**, ningún cambio de
Python en `src/`.
