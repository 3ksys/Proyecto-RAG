# Tasks: predicado-letras-un-caracter

**Carril**: Chico (sin migración, sin capability nueva, sin auth/RLS; solo el parser PDF del backend).
Sin `proposal` ni `design`: el diseño viene resuelto en el brief del orquestador del 2026-10-08 y está
fijado en `specs/text-parsers/spec.md` (1 MODIFIED: `pdf-parser`, copia del requirement entero).
Cierra `SCOPED-001` de `openspec/changes/archive/2026-10-08-extraccion-pdf-letras-separadas/reviews/ledger.md`.
**Modo TDD estricto**: cada unidad lleva su RED **observado** (fallo por aserción, nunca por
colección/sintaxis) antes del GREEN. Backend: `uv run pytest <archivos> --no-cov` desde `apps/backend`.

**Fuera de alcance**: `has_letter_spaced_run` y el resto de `ops/reingest_letter_spaced_pdfs.py` no
cambian; el frontend tampoco (`git diff --stat dev..HEAD -- apps/frontend` MUST quedar vacío).

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **80 – 160** (tests y specs ~75%) |
| 400-line budget risk | **Low** |
| Chained PRs recommended | No |
| Delivery strategy | single-pr |
| Chain strategy | none |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: none
400-line budget risk: Low

### Suggested Work Units

| Unit | Goal | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|
| A | Predicado por tokens de un carácter + piso de letras | `uv run pytest tests/unit/test_pdf_letter_spaced_rejoin.py tests/unit/test_reingest_letter_spaced_pdfs_cli.py --no-cov` | N/A: función pura; el PDF sintético en memoria ya cubre `PDFParser.parse` | Revertir `pdf_parser.py` y los dos archivos de test |
| B | Specs y runbook | `task ci:validate` (incluye `check-spec-citations.py`) | N/A: solo documentación | Revertir el spec canónico y el runbook |

**Paralelismo**: un escritor, secuencial (A, B).

---

## Clúster 1 — Apply  *(un batch, 2 unidades)*

**Unidad A — predicado** (`§pdf-parser`)
- [x] 1.1 RED `test_pdf_letter_spaced_rejoin.py`: reemplazar `test_rejoin_counts_digits_and_punctuation_in_denominator_only`
      (codifica la regla vieja) por `test_rejoin_counts_digits_and_punctuation_as_single_characters`
      (`Resultado 99%`, cabecera `Fecha: Agosto 2026`, `Teléfono: 5512345678`); agregar
      `test_rejoin_requires_more_than_five_single_letters` (fila `1 2 3 4 5 6 7 8`, `a ) b ) c ) d ) e )` y
      `a b c d e 1 2 %` intactas; `a ) b ) c ) d ) e ) f )` → `a)b)c)d)e)f)`) y
      `test_rejoin_leaves_healthy_prose_with_low_single_character_ratio_untouched`. En
      `test_reingest_letter_spaced_pdfs_cli.py`: `test_rejoined_date_header_no_longer_has_a_letter_spaced_run`.
- [x] 1.2 GREEN `pdf_parser.py`: proporción sobre tokens de un carácter; constante nueva
      `LETTER_SPACED_MIN_LETTERS_EXCLUSIVE = 5`; docstring actualizado. Re-unión sin cambios.
      *Commit*: `fix(parsers): contar tokens de un caracter en el predicado de lineas letra-espaciadas` (`dd8d63d7`).
      **RED observado** (3 fallos por aserción, 17 passed): fecha sin re-unir, enumeración de 6 letras sin
      re-unir, `has_letter_spaced_run` True sobre la salida del parser. **GREEN**: 20 passed; además
      `test_text_parsers.py` + `test_parsers_do_not_sanitize_nul_themselves.py` 69 passed.

**Unidad B — specs y runbook**
- [x] 1.3 MODIFIED al canónico `openspec/specs/text-parsers/spec.md` §pdf-parser **ya** (el test renombrado
      dejaría una cita colgada y `check-spec-citations.py` falla); en el archive reaplicarlo es idempotente.
- [x] 1.4 Runbook `docs/setup/reingest-letter-spaced-pdfs-runbook.md`, "Limitaciones conocidas": `SCOPED-001`
      cerrado para dígitos/puntuación; lo que queda es la línea con proporción de un carácter ≤ 0,7 que
      contiene más de 5 letras sueltas seguidas.
- [x] 1.5 Re-grepear, **sin `head`**, `openspec/specs/` y `docs/` por la redacción vieja (`denominador`,
      `de una letra`, `42%`, `SCOPED-001`). Grepear cada test nombrado en el delta contra el código.
      *Commit*: `docs(parsers): regla de un caracter en text-parsers y runbook de reingesta`

## Clúster 2 — Gates y suite

- [x] 2.1 Backend, verbatim de `.gitlab/ci/lint.yml`: `uv run ruff check .`, `uv run ruff format --check .`,
      `uv run mypy src`, `uv run lint-imports`.
      **Resultado**: ruff 0, `482 files already formatted`, mypy `no issues found in 213 source files`,
      lint-imports `3 kept, 0 broken`.
- [x] 2.2 **Suite backend UNA vez**, `--no-cov`, `KB_REQUIRE_INTEGRATION=1`, por lista ordenada de archivos en
      chunks < 10 min, secuencial; los tres archivos de techo en su propio chunk en background, sin filtro de marker.
      **Resultado parcial — integración BLOQUEADA**: Docker abajo al lanzar y en 4 chequeos posteriores
      (`docker version`: no existe `dockerDesktopLinuxEngine`). Corrido solo `tests/unit` (161 archivos):
      chunk 1 (79 archivos) **1156 passed**, rc 0, 90 s; chunk 2 (79 archivos) **1252 passed**, rc 0, 99 s;
      techos (`test_xlsx_memory_ceiling.py`, `test_json_memory_ceiling.py`, `test_json_time_ceiling.py`, sin
      filtro de marker) **16 passed**, rc 0, 845 s. Total unit 2424 passed, 0 skipped. **Pendiente**: los 68
      archivos fuera de `tests/unit` con Docker arriba (los re-corre el orquestador). No se tilda.
      **Cerrada en verify** (`verify-report.md` §4, commit `995b8fae`): Docker arriba, `KB_REQUIRE_INTEGRATION=1`,
      229 archivos en chunks secuenciales, **3430 passed, 1 skipped** (skip estático por diseño), techos
      **16 passed** sin filtro de marker, rc 0 en cada chunk. Tildada en archive.
- [x] 2.3 `git diff --stat dev..HEAD -- apps/frontend` vacío; `git diff --stat` proporcional; `task ci:validate`.
      **Resultado**: frontend 0 líneas de diff; `task ci:validate` rc 0 (citas: `OK: ninguna cita nueva sin resolver`).

## Clúster 2b — Corrección  *(una transacción; ledger en `reviews/ledger.md`)*

- [x] 2b.1 RELIABILITY-001 (CRITICAL) y RELIABILITY-003: el predicado pasa a ser la **unión** de la regla
      alfabética anterior, entera, y la regla de un carácter. RED (2 failed / 20 passed, por aserción):
      `test_rejoin_keeps_rejoining_five_letter_labels_of_the_alphabetic_ratio_rule`
      (`'F e c h a :' == 'Fecha:'`) y `test_rejoin_token_floor_is_strict_for_lines_with_five_letters`
      (`'a b c d e :' == 'abcde:'`). `test_rejoin_thresholds_are_strict` se parte en ese test de piso de
      tokens y `test_rejoin_ratio_threshold_is_strict`. GREEN: 22 passed; con `test_text_parsers.py` y
      `test_parsers_do_not_sanitize_nul_themselves.py`, 91 passed. Convergencia: la cabecera de fecha
      re-unida sigue sin corrida (`test_rejoined_date_header_no_longer_has_a_letter_spaced_run` verde).
      *Commit*: `fix(parsers): unir la regla alfabetica previa al predicado de un caracter` (`029e2574`).
- [x] 2b.2 RELIABILITY-002: delta y canónico de `text-parsers` (bloque `pdf-parser` idéntico) y runbook
      documentan el costo aceptado de la regla de un carácter (claves `1 A 2 B …`, fórmulas espaciadas,
      enumeraciones con más de 5 letras se fusionan) y que la regla anterior se conserva entera; se quita
      "qué pierde el usuario: nada". `task ci:validate` rc 0.
      *Commit*: `docs(parsers): predicado como union de reglas y costo aceptado de la regla de un caracter` (`62b61156`).
- [x] 2b.3 Gates: ruff 0, `482 files already formatted`, mypy `no issues found in 213 source files`,
      lint-imports `3 kept, 0 broken`. Suite completa e integración: NO corridas en esta transacción (las
      corre el orquestador).

## Clúster 3 — Review, mutación, verify, archive  *(orquestador; contra el código que se embarca)*

- [x] 3.1 Review: 1 lente `review-reliability`. Si hay corrección, un validador acotado del fix-delta.
      **Resultado**: 1 CRITICAL + 2 WARNING, corregidos en una transacción; validador acotado **approve**,
      0 SCOPED, sobre `6093761b..b009b1eb`. Ledger en `reviews/ledger.md`.
- [x] 3.2 Mutación. **Resultado**: 9 de 9 muertos por aserción (M1–M7 más M4a/M4b, cada lado de la
      proporción por separado), 0 sobrevivientes; tests que matan cada uno en `reviews/ledger.md`. Backup re-tomado antes de cada ronda, sha256 antes y después, revertir con `cp`:
      - M1: quitar el piso de letras → MUST morir `test_rejoin_requires_more_than_five_single_letters` (fila de dígitos re-unida).
      - M2: proporción de vuelta a solo letras alfabéticas → MUST morir
        `test_rejoin_counts_digits_and_punctuation_as_single_characters` y
        `test_rejoined_date_header_no_longer_has_a_letter_spaced_run` (la fecha no se re-une).
      - M3: piso de letras `> 5` → `>= 5` → MUST morir `test_rejoin_requires_more_than_five_single_letters`.
      - M4: proporción `> 0,7` → `>= 0,7` (constante compartida por las dos reglas) → MUST morir
        `test_rejoin_ratio_threshold_is_strict` (renombrado desde `test_rejoin_thresholds_are_strict` en 2b).
      - M5: quitar la regla alfabética del `or` → MUST morir
        `test_rejoin_keeps_rejoining_five_letter_labels_of_the_alphabetic_ratio_rule` (`F e c h a :` sin re-unir)
        y `test_rejoin_token_floor_is_strict_for_lines_with_five_letters`.
      - M6: quitar la regla de un carácter del `or` → MUST morir `test_rejoin_counts_digits_and_punctuation_as_single_characters`
        y `test_rejoined_date_header_no_longer_has_a_letter_spaced_run` (la cabecera de fecha sin re-unir).
      - M7: piso de tokens `> 5` → `>= 5` → MUST morir `test_rejoin_token_floor_is_strict_for_lines_with_five_letters`
        (`a b c d e` re-unida por la regla alfabética).
      - Nota: M1 y M3 siguen apuntando al piso de letras de la regla de un carácter; con la unión, la fila de
        dígitos de M1 sigue sin re-unirse por la regla alfabética (0 letras), así que M1 muere igual.
- [x] 3.3 Verify, `task ci:validate`, archive. Commits convencionales en español, sin atribución de IA.
      Push/PR/merge son del usuario.

## Clúster 4 — Paso manual post-deploy (dev)  *(ABIERTO al archivar: paso manual del usuario)*

- [ ] 4.1 Con la imagen nueva desplegada en el worker **y** en el lugar donde corre el módulo, re-correr el mismo
      comando de reingesta del runbook. Los 14 archivos ahora cambian con el parser nuevo, así que:
      dry-run → esperado **14 `FLAGGED`**; `--apply` → esperado **14 `OK`**, exit 0. Un tercer dry-run → 0 candidatas
      de esas 14.
      Si el dry-run marca **más de 14**, inspeccionar las extra con el diagnóstico enmascarado del runbook
      **antes** de `--apply`.
