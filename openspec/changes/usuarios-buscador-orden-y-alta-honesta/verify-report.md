# Verify report — `usuarios-buscador-orden-y-alta-honesta`

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass_with_warnings
blockers: 0
critical_findings: 0
warnings: 2
suggestions: 0
requirements: 2/2
scenarios: 15/15
test_command: npx vitest run tests/unit/lib/usersFilter.test.ts tests/unit/lib/usersSort.test.ts tests/unit/lib/textSearch.test.ts tests/unit/components/UsersTable.test.tsx tests/unit/components/UsersTableSection.test.tsx tests/unit/components/UsersFilterBar.test.tsx tests/unit/components/NewUserModal.test.tsx tests/unit/app/users-page.test.tsx tests/unit/token-ledger.test.ts tests/unit/components/text-field.test.tsx tests/unit/token-contrast.test.ts tests/unit/no-light-mode-tokens.test.ts tests/unit/no-viewport-height-in-app-shell-pages.test.ts tests/unit/native-control-themed-background.test.ts tests/unit/no-hardcoded-colors.test.ts tests/unit/admin-screens-subject-gate.test.ts --maxWorkers=3 --reporter=json
test_exit_code: 0
test_output_hash: sha256:06d68756d0d099bf5e30e0ea6b9a2d69a143ebb3e0f99a1528869082f256da1a
build_command: npm run lint && npm run typecheck && npm run typecheck:e2e && python scripts/check-spec-citations.py && task ci:validate
build_exit_code: 0
build_output_hash: sha256:587bc09d5672894a4c786e03cffa7c2421c1ee63f5a35cd734b1498ba11054f9
```

`test_output_hash` es el digest del archivo del reporter JSON de vitest (incluye marcas de tiempo, así
que no es reproducible byte a byte). `build_output_hash` es el digest de las salidas concatenadas de los
cinco gates estáticos, en el orden de `build_command`.

- Carril: **Chico** (sin migración, sin capability nueva, sin auth/RLS; solo frontend). Origen:
  **P-10** (pedido del usuario) y **UAT-54779** (OpenProject 54779), parte **U-02a**. Rama
  `fix/uat-usuarios-tabla-y-alta`, HEAD `88e84ebf`, árbol limpio.
- Modo: **Strict TDD**, store híbrido. Verificación final independiente: no abre review, corrección ni
  mutación.
- Fecha: 2026-10-22. Corridas secuenciales, exit codes reales (salida redirigida a archivo, sin pipes
  sobre el runner). Vitest lanzado desde `apps/frontend` con cwd `C:\…` (unidad en mayúscula,
  confirmado con `process.cwd()`) y `--maxWorkers=3`; se cuentan los archivos que reportaron tests, no
  solo el exit code.
- Artefactos: `specs/frontend-app-shell/spec.md` (delta: 2 ADDED), `tasks.md`, `reviews/ledger.md`;
  Engram `sdd/usuarios-buscador-orden-y-alta-honesta/apply-progress` (#3305). Sin `proposal` ni
  `design` (carril Chico): la coherencia se contrasta contra el texto normativo del delta y las
  unidades de `tasks.md`.
- Commits del cambio: apply `d863105a`, `aca70069`, `3c85c6cd`, `581eab68`; corrección `4acd1cd2`
  (RELIABILITY-001), `329d102c` (RELIABILITY-002), `ee6e0892` (delta y tasks); ledger espejo
  `82d296dd`; filas de métricas `875d230a`, `65b52ea7`, `88e84ebf`.

## Veredicto: **PASS WITH WARNINGS**

0 CRITICAL, 2 WARNING (W1 receipt nativo, W2 coverage por archivo; ambas limitaciones conocidas del
repo), 0 SUGGESTION. Ningún test falla, ningún escenario queda sin cubrir, ningún MUST colgado.

## Evidencia de ejecución (HEAD `88e84ebf`)

| paso | comando | resultado | rc |
|---|---|---|---|
| dirigido | vitest: 8 archivos de usuarios (`usersFilter`, `usersSort`, `textSearch`, `UsersTable`, `UsersTableSection`, `UsersFilterBar`, `NewUserModal`, `users-page`) + 8 guards transversales (`token-ledger`, `text-field`, `token-contrast`, `no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`, `native-control-themed-background`, `no-hardcoded-colors`, `admin-screens-subject-gate`) | **16/16 archivos reportaron**, **197 passed**, 0 failed, 0 skipped | 0 |
| lint | `npm run lint` | No ESLint warnings or errors | 0 |
| tipos | `npm run typecheck` | sin errores | 0 |
| tipos e2e | `npm run typecheck:e2e` | sin errores | 0 |
| citas | `python scripts/check-spec-citations.py` (raíz) | índice 3131 pytest / 2742 vitest-playwright; **2134 tipadas, 27 no resueltas**, ninguna nueva | 0 |
| CI | `task ci:validate` | yml OK; metrics health OK (ninguna fila desde la fecha de corte incumple); citas 2134/27 OK | 0 |
| backend | `git diff origin/dev...HEAD -- apps/backend` | **vacío** | - |

Por archivo: `users-page` 41, `NewUserModal` 36, `usersFilter` 19, `UsersFilterBar` 15,
`UsersTableSection` 14, `UsersTable` 7, `usersSort` 7, `textSearch` 3; guards 55 (todos en PASSED).

**Suite completa de frontend: citada, no re-corrida.** Corrió una vez en el apply, sin coverage:
**209/209 archivos reportaron, 2282 passed, 2 skipped**, rc 0. Después del apply
(`git diff --name-only 3c85c6cd..HEAD`, fuera de `openspec/`) solo cambiaron `users/page.tsx`,
`UsersFilterBar.tsx`, `UsersTableSection.tsx`, `lib/users/usersFilter.ts` y los tests de
`users-page`, `NewUserModal`, `UsersFilterBar`, `UsersTableSection` y `usersFilter`: todos corrieron
arriba, junto con los guards transversales.

## Spec compliance (1 delta, 2 requirements, 15 escenarios)

35 citas `_Verificación vitest:_` en el delta, 35 únicas. Las **35 resuelven** contra
`apps/frontend/tests` (`git grep` sin truncar) y **las 35 corrieron en PASSED** en esta verificación
(cruce contra el reporter JSON, 0 problemas).

| requirement | escenario | verificadores | resultado |
|---|---|---|---|
| `la-tabla-de-usuarios-se-busca-y-se-ordena-sobre-el-dataset-completo` | la búsqueda matchea cada columna visible, sin acentos ni mayúsculas | `test_filter_users_by_search_matches_every_visible_text_column`, `..._ignores_accents_and_case` | COMPLIANT |
| | un término vacío no filtra y un valor crudo del enum no matchea | `test_filter_users_by_search_with_a_blank_query_returns_every_user`, `..._never_matches_raw_enum_values` | COMPLIANT |
| | cada columna ordena ascendente y descendente, y sin orden respeta la llegada | `test_sort_users_orders_each_column_ascending_and_descending`, `..._null_key_keeps_the_fetch_order`, `..._breaks_ties_by_name_ascending_in_both_directions`, `test_toggle_users_sort_cycles_asc_desc_unsorted` | COMPLIANT |
| | escribir en el buscador filtra la tabla y vuelve a la página 1 | `test_users_page_search_filters_rows_and_resets_to_page_1` | COMPLIANT |
| | el buscador se combina con el filtro por Acceso | `test_users_page_search_combines_with_the_subject_filter` | COMPLIANT |
| | el filtro Estado aísla "Activo" | `test_users_page_estado_activo_isolates_the_active_users`, `test_filter_users_by_search_activo_also_matches_inactivo_by_design`, `test_filter_users_by_status_activo_isolates_active_users_only`, `..._matches_each_status_exactly`, `..._todos_returns_every_user` | COMPLIANT |
| | Estado se combina con Acceso y con el buscador, y vuelve a la página 1 | `test_users_page_estado_combines_with_acceso_and_search`, `test_filter_users_by_status_combines_with_subject_and_search`, `test_users_table_section_filters_by_status_then_paginates_the_filtered_set`, `test_users_page_estado_change_resets_to_page_1` | COMPLIANT |
| | el filtro Estado ofrece el conjunto cerrado con las etiquetas de la fila | `test_users_page_estado_offers_the_closed_set_even_without_rows_in_that_state`, `test_user_status_filter_options_are_the_closed_set_with_the_pill_labels`, `test_users_filter_bar_renders_the_estado_dropdown_with_the_given_options`, `..._selecting_activo_calls_on_status_filter_change_with_active`, `..._estado_reflects_the_controlled_value` | COMPLIANT |
| | tocar un encabezado ordena la lista entera y lo anuncia con aria-sort | `test_users_page_header_click_sorts_and_sets_aria_sort`, `test_users_page_untouched_table_keeps_the_fetch_order`, `test_users_table_sets_aria_sort_only_on_sortable_columns` | COMPLIANT |
| `el-alta-de-usuario-no-promete-un-mail-que-no-se-envia` | el botón dice lo que hace | `test_new_user_modal_submit_button_says_crear_usuario_and_never_promises_an_invitation`, `..._submit_shows_pending_ui_and_disables_cancelar` | COMPLIANT |
| | el éxito muestra el link en vez de cerrar | `test_new_user_modal_success_shows_the_google_login_link_instead_of_closing` | COMPLIANT |
| | copiar el link, con y sin portapapeles | `test_new_user_modal_copiar_link_writes_the_url_and_says_copiado`, `..._copy_failure_keeps_the_link_visible` | COMPLIANT |
| | "Listo" cierra | `test_new_user_modal_listo_closes_the_modal` | COMPLIANT |
| | una creación tardía no contamina el modal reabierto | `test_new_user_modal_late_resolution_after_close_does_not_show_success` | COMPLIANT |
| | un rechazo tardío no pinta error en el modal reabierto | `test_new_user_modal_late_rejection_after_close_and_reopen_shows_no_error` | COMPLIANT |

## Coherencia con el delta y las tareas

| decisión | evidencia | resultado |
|---|---|---|
| Búsqueda por celda, sobre etiquetas visibles, sin acentos ni mayúsculas | `lib/users/usersFilter.ts`, `lib/textSearch.ts`; mutantes 1 y 2 del apply muertos | OK |
| Orden de tres estados, por etiqueta visible, desempate por nombre | `lib/users/usersSort.ts`; mutante 3 muerto | OK |
| Filtrar → ordenar → paginar, reset a página 1 en búsqueda, Estado y orden | `UsersTableSection.tsx`, `users/page.tsx`; mutantes 4 y C4 muertos | OK |
| Estado por valor exacto, conjunto cerrado con etiquetas de `getUserStatusConfig` | mutantes C2 y C3 muertos | OK |
| El buscador sigue por subcadena ("activo" ⊂ "Inactivo"), a propósito | `test_filter_users_by_search_activo_also_matches_inactivo_by_design` | OK |
| El alta no promete un mail; éxito con link, "Copiar link", "Listo" | `NewUserModal.tsx`; mutante 5 muerto; grep de `invitación`/`mail`/`correo` (tarea 2.4) | OK |
| Resolución y rechazo tardíos atados al intento | mutantes 6 y C1 muertos | OK |
| Sin cambios de backend | `git diff origin/dev...HEAD -- apps/backend` vacío | OK |
| Sin MUST colgado | el delta declara la búsqueda de texto normativo previo: ningún requirement describía el alta ni prometía un mail; ambos requirements son ADDED | OK |
| `P-10` cerrado | `docs/planning/pendientes.md`: `- [x] **P-10**` bajo `## Cerrados` | OK |
| `U-02` partido | sección `## UAT`: `U-02` sigue `- [ ]`, con **U-02a cerrado 2026-10-22** por este cambio y **U-02b** (SES + reenvío para `pending`, Grande, agrupar con P-01/P-02) **sigue abierto** | OK |

## Tareas

Fase 1: 1.1-1.4; Fase 2: 2.1-2.4; Fase 3: 3.1-3.3. **Todas marcadas, 0 `- [ ]`.** La corrección
(RELIABILITY-001 y RELIABILITY-002) está registrada con su RED/GREEN en `tasks.md`.

## Ledger (`reviews/ledger.md`)

Un lente (`review-reliability`), dos WARNING deterministas (`RELIABILITY-001`, `RELIABILITY-002`),
ambos `verified`; una transacción de corrección (`875d230a..ee6e0892`); un validador acotado con
veredicto `approve` sin filas nuevas. Estado terminal `approved`. **Sin receipt nativo** (espejo, W1).

## Hallazgos

### CRITICAL

Ninguno.

### WARNING

- **W1**: sin receipt nativo de review (los lineages de este repo nunca pasan de la génesis). La
  aprobación descansa en el ledger espejo. Limitación conocida, no bloquea por sí sola.
- **W2**: sin coverage por archivo cambiado: la suite completa corrió sin coverage (regla del repo) y
  el dirigido tampoco lo mide. La unidad de cobertura es la mutación: **10/10 mutantes muertos por
  aserción** (6 del apply, C1-C4 de la corrección; C1 sobrevivía antes del test de la corrección).

### SUGGESTION

Ninguna.

## Strict TDD

| check | resultado | detalle |
|---|---|---|
| Evidencia TDD reportada | SÍ | tablas RED/GREEN del apply y de la corrección en `tasks.md` y en apply-progress #3305 |
| Todas las tareas con tests | SÍ | 1.1-1.4 y 2.1-2.3 con tests RED; 2.4 es grep; 3.1 mutación; 3.2 gates; 3.3 pendientes; RELIABILITY-001 y -002 con tests propios |
| RED confirmado (tests existen) | SÍ | los 35 títulos citados existen; RED por aserción o consulta, nunca por colección. Los verdes por construcción (`..._with_a_blank_query_...`, `test_default_users_view_...`, `..._todos_returns_every_user`, `..._activo_also_matches_inactivo_by_design`, `..._untouched_table_keeps_the_fetch_order`) están declarados y cubiertos por mutantes o describen conducta preexistente |
| GREEN confirmado (tests pasan) | SÍ | 197/197 en PASSED a HEAD, 16/16 archivos |
| Triangulación | SÍ | cuatro columnas de búsqueda con términos distintos; cuatro claves de orden en dos direcciones más empates; tres estados por igualdad exacta más "Todos"; resolución y rechazo tardíos por separado |
| Red de seguridad en archivos modificados | SÍ | 6 archivos, 94 passed antes de tocar nada |

**Capas**: unit puro 29 tests en 3 archivos (`usersFilter`, `usersSort`, `textSearch`); integración de
componente (Testing Library) 113 tests en 5 archivos; guards estáticos 55 tests en 8 archivos. E2E:
ningún spec de `tests/e2e` toca `/users` ni el modal de alta.

**Calidad de aserciones**: sin tautologías (`expect(true|false|1)`: 0 en los 8 archivos), sin
`toBeDefined()` sueltos. `users-page.test.tsx`: 5 `vi.mock` contra 80 `expect`; los demás, 0 mocks.
Bucles: `usersSort.test.ts:97` recorre las claves de un objeto literal no vacío;
`users-page.test.tsx:242` y `:299` (preexistentes) van precedidos por `toHaveLength` sobre la misma
colección, así que no son bucles fantasma. **0 CRITICAL, 0 WARNING.**

**Coverage por archivo cambiado**: no aplica (W2).

## Siguiente

`sdd-archive`: agregar los dos requirements ADDED al final de `openspec/specs/frontend-app-shell/spec.md`
con la nota "Modificado por", y probar que el gate de citas sigue en rc 0 sin no resueltas nuevas (las
tipadas deberían subir en 35). Push y PR son del usuario; no hay receipt nativo que validar (W1).
