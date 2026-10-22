# Verify report — `alta-de-fuente-formatos-del-backend`

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
warnings: 2
suggestions: 1
requirements: 2/2
scenarios: 10/10
test_command: npx vitest run tests/unit/components/NewAreaSourceModal.test.tsx tests/unit/native-control-themed-background.test.ts tests/unit/token-ledger.test.ts tests/unit/components/text-field.test.tsx tests/unit/token-contrast.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/no-viewport-height-in-app-shell-pages.test.ts tests/unit/no-hardcoded-colors.test.ts --maxWorkers=3 --reporter=json
test_exit_code: 0
test_output_hash: sha256:099c63fc04a9308e99555c16979d22351dcdaf6763a0eea55a8b3dda7543f4ce
build_command: npm run lint && npm run typecheck && npm run typecheck:e2e && python scripts/check-spec-citations.py && task ci:validate
build_exit_code: 0
build_output_hash: sha256:b702643ce85eab4a333bd860a9f57f12b2fa6732bd00d32aad27c2b451d30daa
```

`test_output_hash` es el digest del archivo del reporter JSON de vitest (incluye marcas de tiempo, así
que no es reproducible byte a byte). `build_output_hash` es el digest de las salidas concatenadas de los
cinco gates estáticos, en el orden de `build_command`.

- Carril: **Chico** (sin migración, sin capability nueva, sin auth/RLS; solo frontend). Origen:
  UAT-54777 (OpenProject 54777), pendiente `U-01`. Rama `fix/uat-formatos-de-carga`, HEAD `2a9c4d02`,
  árbol limpio.
- Modo: **Strict TDD**, store híbrido. Verificación final independiente: no abre review, corrección ni
  mutación.
- Fecha: 2026-10-22. Corridas secuenciales, exit codes reales (salida redirigida a archivo, sin pipes
  sobre el runner). Vitest lanzado desde `apps/frontend` con cwd `C:\…` (unidad en mayúscula) y
  `--maxWorkers=3`; se cuentan los archivos que reportaron tests, no solo el exit code.
- Artefactos: `specs/sources-management/spec.md` (delta: 1 MODIFIED, 1 ADDED), `tasks.md`,
  `reviews/ledger.md`; Engram `sdd/alta-de-fuente-formatos-del-backend/apply-progress` (#3296). Sin
  `proposal` ni `design` (carril Chico): la coherencia se contrasta contra la "Decisión" del delta y las
  unidades de `tasks.md`.
- Commits del cambio: apply `53d09da1`; textos en voseo `a422b1d3` (orquestador); corrección
  `8fbd25a2` (RELIABILITY-002), `50bddee5` (RELIABILITY-001), `f3db19c2` (nota en tasks); ledger
  espejo `b9be724e`.

## Veredicto: **PASS WITH WARNINGS**

0 CRITICAL, 2 WARNING (W1 receipt nativo, W2 coverage por archivo; ambas limitaciones conocidas del
repo), 1 SUGGESTION. Ningún test falla, ningún escenario queda sin cubrir, ningún MUST colgado.

## Evidencia de ejecución (HEAD `2a9c4d02`)

| paso | comando | resultado | rc |
|---|---|---|---|
| dirigido | vitest: modal + 7 guards transversales (`native-control-themed-background`, `token-ledger`, `text-field`, `token-contrast`, `no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`, `no-hardcoded-colors`) | **8/8 archivos reportaron**, **69 passed**, 0 failed, 0 skipped; el modal 15/15 | 0 |
| escenario MODIFIED | vitest `tests/unit/app/sources-page.test.tsx` | **1/1 archivo**, 27 passed (incluye el verificador del escenario modificado) | 0 |
| lint | `npm run lint` | No ESLint warnings or errors | 0 |
| tipos | `npm run typecheck` | sin errores | 0 |
| tipos e2e | `npm run typecheck:e2e` | sin errores | 0 |
| citas | `python scripts/check-spec-citations.py` (raíz) | índice 3131 pytest / 2682 vitest-playwright; **2126 tipadas, 27 no resueltas**, ninguna nueva | 0 |
| CI | `task ci:validate` | yml OK; metrics health OK (ninguna fila desde la fecha de corte incumple); citas 2126/27 OK | 0 |
| backend | `git diff origin/dev...HEAD -- apps/backend` | **vacío** | - |

**Suite completa de frontend: citada, no re-corrida.** Corrió una vez en el apply, a `53d09da1`, sin
coverage: **207/207 archivos, 2247 passed, 2 skipped**, rc 0. Después de ese commit
(`git diff --name-only 53d09da1..HEAD`) solo cambiaron `NewAreaSourceModal.tsx`, su test, el allowlist
de `native-control-themed-background.test.ts` y artefactos de `openspec/`; los tres archivos de código
corrieron arriba, y el único otro consumidor del modal (`sources-page.test.tsx`) también.

## Spec compliance (1 delta, 2 requirements, 10 escenarios)

9 citas `_Verificación vitest:_` en el delta; las **9 resuelven a exactamente un `it("…")`** en
`apps/frontend/tests` (barrido sin truncar) y **las 9 corrieron en PASSED** en esta verificación. El
segundo escenario del MODIFIED se verifica por grep, como declara el propio spec.

| requirement | escenario | verificador | resultado |
|---|---|---|---|
| MODIFIED `alta-por-conector-retenida-sin-punto-de-entrada` | el botón "+ Nueva fuente" abre el modal V2 | `test_sources_page_nueva_fuente_button_opens_the_new_area_source_modal` (`sources-page.test.tsx:607`) | COMPLIANT |
| | el flujo por conector sigue existiendo | grep manual declarado en el spec; el delta no toca ese escenario | COMPLIANT (sin cambio) |
| ADDED `alta-por-area-valida-contra-los-formatos-del-backend` | PDF, DOCX y XLSX con su content_type | `test_new_area_source_modal_uploads_pdf_docx_and_xlsx_with_their_own_content_type` (`:280`) | COMPLIANT |
| | extensión no registrada nombrando las aceptadas | `test_new_area_source_modal_rejects_an_unregistered_extension_listing_the_accepted_ones` (`:308`) | COMPLIANT |
| | el tope es el del formato | `test_new_area_source_modal_enforces_the_cap_of_the_matched_format` (`:330`) | COMPLIANT |
| | texto de ayuda derivado | `test_new_area_source_modal_derives_the_dropzone_copy_from_the_formats` (`:371`) | COMPLIANT |
| | archivo elegido antes de los formatos | `test_new_area_source_modal_revalidates_a_file_chosen_before_the_formats_arrived` (`:409`) | COMPLIANT |
| | submit deshabilitado hasta que cargan | `test_new_area_source_modal_keeps_submit_disabled_until_the_formats_load` (`:432`) | COMPLIANT |
| | la consulta falla y no se adivina | `test_new_area_source_modal_keeps_submit_disabled_when_the_formats_fail` (`:446`) | COMPLIANT |
| | un 413 nombra el tamaño sin invitar a reintentar | `test_new_area_source_modal_shows_a_size_message_without_retry_on_413` (`:237`) | COMPLIANT |

Líneas de `apps/frontend/tests/unit/components/NewAreaSourceModal.test.tsx` salvo indicación. El
borde inclusivo del tope ("menor o igual al `max_bytes` de ese formato") lo fija además
`test_new_area_source_modal_accepts_a_file_of_exactly_the_format_cap`, que el delta no cita (no es un
escenario propio) y que pasó.

## Coherencia con el delta y las tareas

| decisión | evidencia | resultado |
|---|---|---|
| Formatos de `useSupportedFormats` con la colección de Área + Tipo de carpeta | `NewAreaSourceModal.tsx`; `submits_with_the_folder_id_as_collection_id` | OK |
| Extensión, `content_type` y tope por formato, sin hardcodear | mutantes 1-3 del apply muertos | OK |
| Validación derivada, recalculada al llegar los formatos | mutante 4 muerto; test de revalidación | OK |
| Sin lista por defecto si la consulta falla | `keeps_submit_disabled_when_the_formats_fail` | OK |
| 413 sin margen inventado en el cliente | corrección RELIABILITY-001; mutante C-2 muerto | OK |
| Sin cambios de backend | `git diff origin/dev...HEAD -- apps/backend` vacío | OK |
| MUST colgado corregido | el bloque MODIFIED difiere del canónico solo en "dropzone de `.csv`" → "zona de carga de archivo" | OK |
| `U-01` cerrado | `docs/planning/pendientes.md`: `- [x] **U-01**` bajo `## Cerrados`, en el commit del apply | OK |

## Tareas

Fase 1: 1.1-1.6 **todas marcadas** (`- [x]`). Corrección: C.1 y C.2 marcadas. **0 sin marcar.**

## Ledger (`reviews/ledger.md`)

Un lente (`review-reliability`), dos WARNING deterministas (`RELIABILITY-001`, `RELIABILITY-002`), una
transacción de corrección (`d758f2dd..f3db19c2`), un validador acotado con veredicto `approve` sin
filas nuevas. Estado terminal `approved`. **Sin receipt nativo** (espejo, W1).

## Hallazgos

### CRITICAL

Ninguno.

### WARNING

- **W1**: sin receipt nativo de review (los lineages de este repo nunca pasan de la génesis). La
  aprobación descansa en el ledger espejo. Limitación conocida, no bloquea por sí sola.
- **W2**: sin coverage por archivo cambiado: la suite completa corrió sin coverage (regla del repo) y
  el dirigido tampoco lo mide. La unidad de cobertura es la mutación: **6/6 mutantes muertos por
  aserción** (4 del apply, C-1 y C-2 de la corrección).

### SUGGESTION

- **S1**: `test_sources_page_nueva_fuente_button_opens_the_new_area_source_modal` afirma el diálogo y
  el select de Área, pero no la "zona de carga de archivo" ni el select de Tipo de carpeta que nombra
  el THEN modificado, y la ausencia de `SourceTypeSelector` la aproxima por la ausencia del título
  "Cargar nueva fuente". Preexistente (el cambio solo reescribió la palabra); la zona de carga la
  cubre `test_new_area_source_modal_renders_area_and_folder_type_selects_and_dropzone`.

## Strict TDD

| check | resultado | detalle |
|---|---|---|
| Evidencia TDD reportada | SÍ | tablas RED/GREEN del apply y de la corrección en `tasks.md` y en apply-progress #3296 |
| Todas las tareas con tests | SÍ | 1.1/1.2 con 9 tests RED; 1.3 docstring y 1.6 pendientes no son comportamiento; 1.4 mutación; 1.5 gates; C.1 y C.2 con un test cada una |
| RED confirmado (tests existen) | SÍ | 11/11 títulos existen; los RED fallaron por aserción o consulta (exit 1), nunca por colección. C.1 tuvo su RED contra el mutante `>=` porque el código ya era correcto |
| GREEN confirmado (tests pasan) | SÍ | 15/15 del modal y el verificador de página en PASSED a HEAD |
| Triangulación | SÍ | tres formatos con su content_type; dos extensiones rechazadas; tope rechazado y aceptado con valores distintos; borde exacto en dos formatos más uno por encima |
| Red de seguridad en archivos modificados | SÍ | modal + `sources-page`: 35 passed antes de tocar nada |

**Capas**: integración de componente (Testing Library) 15 tests en 1 archivo + 27 en la página; los 7
guards son unit estáticos. E2E: ningún spec abre el modal.

**Calidad de aserciones**: sin tautologías; 4 `vi.mock` contra 56 `expect` en el test del modal. Los
cuatro bucles (`:290`, `:310`, `:322`, `:359`) recorren arrays literales no vacíos, así que no son
bucles fantasma. Las aserciones de ausencia (`not.toBeInTheDocument`) van siempre junto a una positiva
en el mismo test. **0 CRITICAL, 0 WARNING.**

**Coverage por archivo cambiado**: no aplica (W2).

## Siguiente

`sdd-archive`: reemplazar el bloque de `alta-por-conector-retenida-sin-punto-de-entrada` y agregar
`alta-por-area-valida-contra-los-formatos-del-backend` en `openspec/specs/sources-management/spec.md`
con la nota "Modificado por", y probar que el gate de citas sigue en rc 0 sin no resueltas nuevas.
Push y PR son del usuario; no hay receipt nativo que validar (W1).
