# Verify report — `extraccion-pdf-letras-separadas`

- Carril: **Medio**. Rama `fix/extraccion-pdf-letras-separadas`, HEAD verificado `9c22f8b0`.
- Modo: Strict TDD, híbrido (archivo + Engram `sdd/extraccion-pdf-letras-separadas/verify-report`).
- Verificación final independiente: no se inició review, corrección, refuter ni mutación.
- **Veredicto: PASS WITH WARNINGS** (`pass-with-pending`). 0 CRITICAL · 2 WARNING · 1 SUGGESTION.

## Evidencia de ejecución (actual, sobre el código que se embarca)

Correcciones posteriores a la suite completa del apply (`813c8314`, `60dd550d`, `ae501621`) son
ancestros de HEAD; la suite se corrió completa sobre HEAD.

- `docker version` → server 28.1.1 (rc=0). `KB_REQUIRE_INTEGRATION=1` en todas las corridas.
- Suite backend completa, UNA vez, `--no-cov`, secuencial, lista ordenada de 229 archivos
  partida en 6 chunks (partición verificada exacta contra la lista). Exit codes leídos sin pipe.

| chunk | contenido | resultado | rc | tiempo |
|---|---|---|---|---|
| techos | `test_xlsx_memory_ceiling.py`, `test_json_memory_ceiling.py`, `test_json_time_ceiling.py`, sin filtro de marker, solo | **16 passed** (0 deselected) | 0 | 929,5 s |
| 1 | `test_health.py`, `test_imports.py`, 158 de unit | 2409 passed | 0 | 131 s |
| 2 | integration 1/4 (17 archivos) | 268 passed, 1 skipped | 0 | 104 s |
| 3 | integration 2/4 (16) | 217 passed | 0 | 182 s |
| 4 | integration 3/4 (16) | 220 passed | 0 | 123 s |
| 5 | integration 4/4 (17) | 295 passed | 0 | 189 s |
| **total** | 229 archivos | **3425 passed, 1 skipped, 0 failed** | | |

El skip es el exento declarado con `@pytest.mark.skip`
(`tests/integration/observability/test_e2e_auto_instrumentation.py:495`), no un salteo por falta
de Docker (con `KB_REQUIRE_INTEGRATION=1` un salteo de integración sería fallo).

Gates estáticos, verbatim de `.gitlab/ci/lint.yml` desde `apps/backend`:

| gate | rc | salida |
|---|---|---|
| `uv run ruff check .` | 0 | All checks passed! |
| `uv run ruff format --check .` | 0 | 482 files already formatted |
| `uv run mypy src` | 0 | Success: no issues found in 213 source files |
| `uv run lint-imports` | 0 | Contracts: 3 kept, 0 broken |
| `task ci:validate` | 0 | OK: ninguna cita nueva sin resolver |
| `python scripts/check-spec-citations.py` | 0 | 1771 citas tipadas, 41 no resueltas preexistentes, ninguna nueva |

Frontend: `git diff --stat dev..HEAD -- apps/frontend` vacío → sin suite frontend.

## Matriz de cumplimiento de specs

Las 35 citas únicas `test_*` de los dos deltas resuelven a exactamente una `def` en
`apps/backend/tests` y las 35 aparecen en `pytest --collect-only` (101 tests recolectados en
`test_text_parsers.py`, `test_pdf_letter_spaced_rejoin.py`, `test_reingest_letter_spaced_pdfs_cli.py`,
`tests/integration/test_reingest_letter_spaced_pdfs.py`). Todas pasaron en la suite completa.
Ninguna marca "a crear" en specs ni en esos archivos de test.

| capability | requirement | escenarios | estado |
|---|---|---|---|
| text-parsers (MODIFIED) | pdf-parser | 9 (3 preexistentes + 6 nuevos) | COMPLIANT |
| pdf-letter-spaced-reingest (ADDED) | reingesta-solo-por-operador-y-por-org-explicita | 3 | COMPLIANT |
| | deteccion-por-re-extraccion-del-archivo | 8 | COMPLIANT |
| | dry-run-por-defecto | 1 | COMPLIANT |
| | apply-encola-la-ingesta-existente-con-limite | 1 | COMPLIANT |
| | cada-source-se-resuelve-sola | 3 | COMPLIANT |
| | reporte-de-verificacion-post-apply | 2 | COMPLIANT |
| | lo-que-el-usuario-conserva | 1 | COMPLIANT |
| **total** | 8 requirements | 28 escenarios | 28/28 |

Los dos tests que cerraron M09 y M12
(`test_reingest_apply_does_not_count_a_queued_source_finished_before_pickup`,
`test_reingest_dry_run_does_not_list_soft_deleted_source_whose_chunks_remain`) no están citados en
el spec, pero cubren MUSTs de §cada-source-se-resuelve-sola y §deteccion (candidatas no borradas).

## Tareas

- 1.1–1.5, 2.0–2.3, 3.1–3.3, 2b.1–2b.5, 4.1–4.3: marcadas, con evidencia (shas de corrección
  ancestros de HEAD; mutación 15/15 rc=1 en `reviews/ledger.md`).
- 4.4 (este verify) y 4.5 (archive): abiertas, esperado.
- 5.1–5.3: pasos manuales en dev del usuario, abiertos, esperado.

## Review y ledger

- RESILIENCE-001 → fixed `813c8314`; RESILIENCE-002 → fixed `ae501621`; RESILIENCE-003 → fixed `60dd550d`.
- Validador acotado: **approve**.
- SCOPED-001 y SCOPED-002: `info`, aceptadas y documentadas en
  `docs/setup/reingest-letter-spaced-pdfs-runbook.md` §"Limitaciones conocidas".

## Hallazgos

- **WARNING** — No existe receipt nativo de review: sin lineage en
  `<git-common-dir>/gentle-ai/review-transactions/v1/` ni topics `sdd/extraccion-pdf-letras-separadas/review/*`.
  `reviews/ledger.md` es un espejo no autoritativo; ningún gate pre-PR puede validarlo.
- **WARNING** — `apply-progress` (Engram #3105) no trae la tabla formal "TDD Cycle Evidence"; la
  evidencia RED observada por aserción (rc=1) está en `reviews/ledger.md` y `tasks.md`. Los tests
  existen y pasan hoy.
- **SUGGESTION** — Citar en el spec los dos tests que matan M09/M12, para que el contrato nombre a
  sus verificadores.
