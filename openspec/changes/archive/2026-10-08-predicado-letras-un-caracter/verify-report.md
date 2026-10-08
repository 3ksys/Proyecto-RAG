# Verify report — predicado-letras-un-caracter

**Veredicto: PASS WITH WARNINGS** — 0 CRITICAL, 2 WARNING, 1 SUGGESTION.
Verificación final independiente, carril Chico, modo Strict TDD (pytest). Target `dev..66ab1ab7`,
rama `fix/predicado-letras-un-caracter`. No se abrió review, corrección ni mutación.

## 1. Spec delta contra implementación

- Requirement `pdf-parser` (MODIFIED): **15 escenarios, 15 con test verificador** que existe
  (una definición cada uno, `def test_...` en `apps/backend/tests/unit/`) y que corrió verde en la
  suite completa de abajo. Archivos: `test_pdf_letter_spaced_rejoin.py` (11),
  `test_text_parsers.py` (3), `test_reingest_letter_spaced_pdfs_cli.py` (1).
- Canónico `openspec/specs/text-parsers/spec.md`, bloque `### Requirement: pdf-parser`
  (líneas 171-293) contra el delta (líneas 41-163): **idéntico** tras normalizar EOL (canónico
  CRLF, delta LF). Única diferencia: el separador `---` entre requirements del canónico, que es
  estructura del archivo y no del bloque. El MODIFIED ya está aplicado; reaplicarlo en archive es
  idempotente.
- `pdf_parser.py` sha256 `293113377861…` = el hash contra el que se corrió la mutación (ledger).

## 2. Tareas

| tarea | estado | evidencia |
|---|---|---|
| 1.1-1.5 apply | [x] | RED 3 fallos por aserción, GREEN 20 passed (`dd8d63d7`, `d848a915`) |
| 2b.1-2b.3 corrección (unión de reglas) | [x] | RED 2 por aserción, GREEN 22 (`029e2574`, `62b61156`) |
| 3.1 review + validador acotado | [x] | 1 lente reliability; validador **approve**, 0 SCOPED |
| 3.2 mutación | [x] | 9/9 muertos por aserción, 0 sobrevivientes |
| 2.2 suite completa | [ ] | **Satisfecha por esta verificación** (sección 4); la casilla sigue sin tildar |
| 3.3 verify/archive | [ ] | este reporte; archive pendiente |
| 4.1 reingesta manual post-deploy | [ ] | abierta por diseño (paso de usuario en dev) |

## 3. Ledger (`reviews/ledger.md`)

- RELIABILITY-001 (CRITICAL) → fixed `029e2574`; RELIABILITY-002 (WARNING) → fixed `62b61156`;
  RELIABILITY-003 (WARNING) → fixed `029e2574`.
- **No existe receipt nativo**: no hay lineage en `<git-common-dir>/gentle-ai/review-transactions/v1/`
  ni topics `sdd/predicado-letras-un-caracter/review/*`. El ledger es un espejo no autoritativo;
  ningún gate pre-PR puede validar contra él.

## 4. Evidencia actual (código final, posterior a la corrección)

`docker version` → server 28.1.1. `KB_REQUIRE_INTEGRATION=1`, `--no-cov`, 229 archivos en lista
ordenada, chunks secuenciales en un solo proceso, exit code real por chunk:

| chunk | archivos | resultado | rc | s | sha256 log |
|---|---|---|---|---|---|
| unit-00 | 76 | 1040 passed | 0 | 75 | `9ada3a0d0d71` |
| unit-01 | 82 | 1370 passed | 0 | 87 | `f382064dc60b` |
| integ-00 | 23 | 378 passed, 1 skipped | 0 | 264 | `879b3e4ed78a` |
| integ-01 | 22 | 273 passed | 0 | 190 | `b772dc676afe` |
| integ-02 | 23 | 353 passed | 0 | 227 | `ddbdcbc4f7bf` |
| techos (xlsx/json memory, json time), sin filtro de marker | 3 | **16 passed**, 0 deselected | 0 | 1236 | `27391ca44291` |

Total **3430 passed, 1 skipped**. El skip es estático por diseño
(`@pytest.mark.skip` en `tests/integration/observability/test_e2e_auto_instrumentation.py:495`), no
un salteo por falta de Docker.

Gates verbatim de `.gitlab/ci/lint.yml`: `ruff check .` rc 0; `ruff format --check .` rc 0 (482
archivos); `mypy src` rc 0 (213 archivos); `lint-imports` rc 0 (3 kept, 0 broken).
`task ci:validate` rc 0 — citas: 1811 tipadas, 41 no resueltas preexistentes, "ninguna cita nueva
sin resolver". Frontend: `git diff --stat dev..HEAD -- apps/frontend` vacío.

## Hallazgos

- **WARNING** — la tarea 2.2 sigue sin tildar en `tasks.md`; esta corrida la satisface. Tildarla en archive.
- **WARNING** — sin receipt nativo de review (ver sección 3); el gate pre-PR no tiene contra qué validar.
- **SUGGESTION** — 4.1 (reingesta de los 14 PDFs en dev) queda abierta; el archive debe dejarla
  explícita como paso manual del usuario.
