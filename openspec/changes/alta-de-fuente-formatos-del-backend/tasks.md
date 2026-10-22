# Tasks — `alta-de-fuente-formatos-del-backend`

Carril **Chico** (sin migración, sin capability nueva, sin auth/RLS; solo frontend). Fuente
autoritativa: `specs/sources-management/spec.md` (MODIFIED
`alta-por-conector-retenida-sin-punto-de-entrada`, ADDED
`alta-por-area-valida-contra-los-formatos-del-backend`). Un solo lote, escritor único.

- **Strict TDD**: cada unidad arranca con su test en RED observado por aserción y recién después GREEN.
- EOL por archivo: `NewAreaSourceModal.tsx`, su test y `sources-management/spec.md` son CRLF;
  `docs/planning/pendientes.md` es LF. Verificar con `git diff --stat`.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas estimadas | ~450 (test ~200, componente ~120, spec delta ~160, tasks, pendientes) |
| Riesgo de presupuesto 400 líneas | Low (la mitad son artefactos de openspec y tests) |
| Entrega | PR único sobre `dev` |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Low

## Fase 1 — Lote único

- [x] 1.1 **Formatos del backend en el modal.** RED: los siete tests del requirement ADDED en
  `apps/frontend/tests/unit/components/NewAreaSourceModal.test.tsx`. GREEN: `NewAreaSourceModal`
  consume `useSupportedFormats(selectedFolder?.id)`, valida extensión y tope por formato (validación
  derivada, no guardada en estado), envía el `content_type` del formato, deriva el texto y el `accept`.
- [x] 1.2 **Tests viejos que afirmaban el comportamiento CSV-only.** `renders_...` deja de afirmar
  "Solo archivos .csv"; `rejects_a_non_csv_file` (usaba `.txt`, hoy válido) y `rejects_a_file_over_5mb`
  se reemplazan por los tests nuevos de extensión y tope.
- [x] 1.3 **Docstring del módulo** reescrito: sin "SOLO .CSV" ni la divergencia de 5 MB del Figma.
- [x] 1.4 **Mutación** (guard de upload): (1) extensión solo `.csv`; (2) tope global en vez del del
  formato; (3) `text/csv` siempre; (4) sin re-validación al llegar los formatos. Cada mutante muere
  por aserción.
- [x] 1.5 **Gates**: `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e`, vitest dirigido
  (modal + página + guards transversales), suite completa de frontend una vez sin coverage,
  `python scripts/check-spec-citations.py`, `task ci:validate`.
- [x] 1.6 **Pendientes**: `U-01` marcado `[x]` y movido a "Cerrados" en el mismo commit del fix.

## Evidencia de apply

Comando dirigido (desde `apps/frontend`, cwd con `C:` en mayúscula):
`npx vitest run tests/unit/components/NewAreaSourceModal.test.tsx --maxWorkers=3`.
Safety net antes de tocar nada: modal + `sources-page.test.tsx`, 2 archivos, **35 passed**.

### RED / GREEN

| Test | RED observado (antes del cambio) | GREEN |
|---|---|---|
| `renders_area_and_folder_type_selects_and_dropzone` | `Unable to find an element with the text: /para ver los formatos aceptados/i` | pasa |
| `submits_with_the_folder_id_as_collection_id` | `expected last "vi.fn()" call to have been called with [ 'col-r' ]` (no consultaba formatos) | pasa |
| `uploads_pdf_docx_and_xlsx_with_their_own_content_type` | `expected "vi.fn()" to be called 1 times, but got 0 times` (el `.pdf` se rechazaba) | pasa |
| `rejects_an_unregistered_extension_listing_the_accepted_ones` | `toHaveTextContent` falla: el alerta decía solo `.csv` | pasa |
| `enforces_the_cap_of_the_matched_format` | `Unable to find an accessible element with the role "alert"` | pasa |
| `derives_the_dropzone_copy_from_the_formats` | `Unable to find ... [data-testid="new-area-source-modal-formats-hint"]` | pasa |
| `revalidates_a_file_chosen_before_the_formats_arrived` | `expect(element).not.toBeInTheDocument()` (rechazo inmediato con la lista fija) | pasa |
| `keeps_submit_disabled_until_the_formats_load` | `Unable to find ... /cargando formatos aceptados/i` | pasa |
| `keeps_submit_disabled_when_the_formats_fail` | `Unable to find an accessible element with the role "alert"` | pasa |

RED: exit 1, **9 failed | 4 passed (13)**, todas por aserción o consulta (ningún error de colección;
los 4 controles verdes son los que no dependen del cambio). GREEN: exit 0, **13 passed (13)**.

`native-control-themed-background.test.ts` (guard transversal) rompió en el dirigido: su allowlist cita
el `<input type="file">` del modal **por número de línea** (271) y el bloque nuevo lo corrió a 330. Se
actualizó la línea; la razón del allowlist no cambia (el input sigue `hidden`).

### Mutación (backup con `cp` inmediatamente antes de cada mutante, revert con `cp`, sha256 verificado)

sha256 original de `NewAreaSourceModal.tsx`: `0e18b6198c8c86490d212e9d88cf1bb22c840cadf183ae0788e79e6510112dde`.

| # | Mutante | Aplicado | Resultado | Lo mata | Restaurado |
|---|---|---|---|---|---|
| 1 | extensión solo `.csv` en `matchFormat` | OK (1/1) | exit 1, 3 failed / 10 passed | `uploads_pdf_docx_and_xlsx...`, `enforces_the_cap...`, `revalidates...` | sha OK |
| 2 | tope global (`max` de los `max_bytes`) en vez del del formato | OK (1/1) | exit 1, 1 failed / 12 passed | `enforces_the_cap_of_the_matched_format` (no aparece el alerta de 12 MiB) | sha OK |
| 3 | `content_type: "text/csv"` siempre | OK (1/1) | exit 1, 1 failed / 12 passed | `uploads_pdf_docx_and_xlsx...` (`toHaveBeenCalledWith`) | sha OK |
| 4 | validar solo si había formatos al elegir el archivo (sin re-validación) | OK (3/3) | exit 1, 1 failed / 12 passed | `revalidates_a_file_chosen_before_the_formats_arrived` | sha OK |

### Gates

| gate | resultado |
|---|---|
| `npm run lint` | No ESLint warnings or errors, rc 0 |
| `npm run typecheck` | rc 0 |
| `npm run typecheck:e2e` | rc 0 |
| vitest dirigido (modal, `sources-page`, `CreateSourceForm`, `CreateSourceModal`, `token-ledger`, `text-field`, `token-contrast`, `no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`, `native-control-themed-background`, `no-hardcoded-colors`) | **11/11 archivos, 178 passed**, rc 0 |
| suite completa frontend, sin coverage, una vez | **207/207 archivos** (207 archivos de test en disco), **2247 passed, 2 skipped**, rc 0, 1264,6 s (máquina cargada con otros procesos) |
| `python scripts/check-spec-citations.py` | rc 0, 2126 tipadas, 27 no resueltas, ninguna nueva |
| barrido manual de citas del delta | 7/7 nombres `test_new_area_source_modal_*` resuelven a un `it("…")` |
| `task ci:validate` | rc 0 |
| E2E | ningún spec abre el modal (`analyst-flow.spec.ts` solo afirma el botón "Nueva fuente"): no afectado |
