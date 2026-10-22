# Tasks — `usuarios-buscador-orden-y-alta-honesta`

Carril **Chico** (sin migración, sin capability nueva, sin auth/RLS; solo frontend). Fuente
autoritativa: `specs/frontend-app-shell/spec.md` (ADDED
`la-tabla-de-usuarios-se-busca-y-se-ordena-sobre-el-dataset-completo` y
`el-alta-de-usuario-no-promete-un-mail-que-no-se-envia`). Un solo lote, escritor único. Origen: P-10
y UAT-54779 (U-02a).

- **Strict TDD**: cada unidad arranca con su test en RED observado por aserción y recién después GREEN.
- EOL por archivo (el árbol mezcla CRLF y LF): verificar con `git diff --stat`.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas estimadas | ~900 (tests ~450, lib ~200, componentes ~150, spec/tasks ~200) |
| Riesgo de presupuesto 400 líneas | Medium (la mitad son tests y artefactos de openspec) |
| Entrega | PR único sobre `dev` (preferencia del usuario: un PR por cambio) |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Medium

## Fase 1 — Unidad A: buscador y orden en `/users` (P-10)

- [x] 1.1 **Normalizador compartido** `lib/textSearch.ts` (`normalizeSearchText`: minúsculas + sin
  diacríticos + trim). RED en `tests/unit/lib/textSearch.test.ts`.
- [x] 1.2 **Filtro de búsqueda** `filterUsersBySearch` en `lib/users/usersFilter.ts`, por celda, con
  etiquetas inyectadas. RED en `tests/unit/lib/usersFilter.test.ts`.
- [x] 1.3 **Orden** `lib/users/usersSort.ts` (`sortUsers`, `toggleUsersSort`, `UsersViewState`,
  `DEFAULT_USERS_VIEW`, `SORTABLE_USER_COLUMNS`). RED en `tests/unit/lib/usersSort.test.ts`.
- [x] 1.4 **Componentes**: `UsersFilterBar` (caja de búsqueda), `UsersTable` (`SortHeaderButton` +
  `aria-sort`), `UsersTableSection` (filtrar → ordenar → paginar), `users/page.tsx` (estado `view`,
  reset a página 1). RED en `UsersFilterBar.test.tsx`, `UsersTable.test.tsx`, `users-page.test.tsx`.

## Fase 2 — Unidad B: el alta deja de prometer un mail (U-02a, UAT-54779)

- [x] 2.1 **Botón** "Crear usuario" / "Creando...". RED en `NewUserModal.test.tsx`.
- [x] 2.2 **Estado de éxito** con link, "Copiar link" (feedback "Copiado"; fallo → link visible) y
  "Listo". Los tests viejos que afirmaban el cierre automático se reemplazan.
- [x] 2.3 **Resolución tardía**: la resolución se ata al intento (ref de generación); cerrar o
  desmontar la invalida.
- [x] 2.4 Grep de `invitación`/`invitacion`/`mail`/`correo` en componentes y en la página de usuarios:
  ningún texto promete un mail enviado.

## Fase 3 — Cierre

- [x] 3.1 **Mutación**: (1) la búsqueda ignora el email; (2) normalizador sin plegado de acentos;
  (3) se ignora la dirección del orden; (4) la búsqueda no vuelve a la página 1; (5) se saltea el
  estado de éxito (el modal cierra como antes). Cada mutante muere por aserción.
- [x] 3.2 **Gates**: `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e`, vitest dirigido +
  guards transversales, suite completa de frontend una vez sin coverage,
  `python scripts/check-spec-citations.py`, `task ci:validate`.
- [x] 3.3 **Pendientes**: P-10 `[x]` y a "Cerrados"; U-02 registra U-02a cerrado y U-02b abierto.

## Evidencia de apply

Comando dirigido (desde `apps/frontend`, cwd con `C:` en mayúscula): `npx vitest run <archivos> --maxWorkers=3`.
Safety net antes de tocar nada: `NewUserModal`, `UsersTableSection`, `UsersTable`, `UsersFilterBar`,
`usersFilter`, `users-page` — 6 archivos, **94 passed**.

### Preguntas de diseño (antes de codificar)

- **(a) ¿Qué pierde el usuario?** El cierre automático del alta: ahora hace falta un click en "Listo".
  Es deliberado (el éxito tiene que mostrar el link). La tabla sin tocar conserva el orden de llegada
  (`ORDER BY u.email`), y el tercer click en un encabezado vuelve a él.
- **(b) ¿Async después de cerrar/desmontar?** La creación usa la promesa por llamada (`await
  onCreateUser`), no un `onSuccess` de hook. Cada envío toma un número de intento (`attemptRef`);
  abrir, cerrar o desmontar lo avanza, y un resultado viejo se descarta. La resolución nunca llama a
  `onOpenChange`. El `onSuccess` de nivel hook de `useCreateUser` solo invalida `["users"]`, que es
  correcto que sobreviva.
- **(c) ¿Controles que navegan a una URL congelada?** Ninguno: búsqueda y orden son estado local de la
  página, sin URL; el link del éxito es texto copiable, no navegación.

### RED / GREEN

| Unidad | Test | RED observado | GREEN |
|---|---|---|---|
| 1.1 | `test_normalize_search_text_folds_accents_and_case` | `expected 'Lucía FERNÁNDEZ' to be 'lucia fernandez'` | pasa |
| 1.1 | `test_normalize_search_text_trims_and_keeps_plain_text_unchanged` | `expected '  martin.gomez@tekiio.com ' to be ...` | pasa |
| 1.1 | `test_includes_search_term_matches_regardless_of_accents_on_either_side` | `expected false to be true` | pasa |
| 1.2 | `test_filter_users_by_search_matches_every_visible_text_column` | `expected [3 filas] to deeply equal [LUCIA]` | pasa |
| 1.2 | `test_filter_users_by_search_ignores_accents_and_case` | ídem | pasa |
| 1.2 | `test_filter_users_by_search_never_matches_raw_enum_values` | `expected [3 filas] to deeply equal []` | pasa |
| 1.2 | `test_filter_users_by_search_matches_within_one_cell_never_across_two` | ídem | pasa |
| 1.2 | `test_filter_users_by_search_with_a_blank_query_returns_every_user` | verde con el stub (identidad = conducta esperada) | pasa |
| 1.3 | `test_sort_users_null_key_keeps_the_fetch_order` | `expected [...] not to be [...]` (devolvía el mismo array) | pasa |
| 1.3 | `test_sort_users_orders_each_column_ascending_and_descending` | `display_name asc: expected ['zoe','ana',...] to deeply equal ['ana','bruno',...]` | pasa |
| 1.3 | `test_sort_users_status_sorts_by_visible_label_not_raw_enum` | `expected ['zoe',...] to deeply equal ['bruno','elena','zoe','ana']` | pasa |
| 1.3 | `test_sort_users_breaks_ties_by_name_ascending_in_both_directions` | ídem | pasa |
| 1.3 | `test_toggle_users_sort_cycles_asc_desc_unsorted` | `expected {sortKey: null} to match {sortKey: 'display_name'}` | pasa |
| 1.3 | `test_toggle_users_sort_switching_column_starts_ascending_and_keeps_the_search` | `toEqual` falla | pasa |
| 1.3 | `test_default_users_view_is_unsorted_with_an_empty_search` | verde con el stub (constante) | pasa |
| 1.4 | `test_users_filter_bar_renders_the_global_search_box` | `Unable to find role "textbox" name "Buscar en todas las columnas"` | pasa |
| 1.4 | `test_users_filter_bar_typing_calls_on_search_change` | ídem | pasa |
| 1.4 | `test_users_table_sets_aria_sort_only_on_sortable_columns` | `expected [null,null,null,null,null] to deeply equal ['none','descending',...]` | pasa |
| 1.4 | `test_users_table_sort_header_click_requests_the_next_sort_state` | `Unable to find role "button" name "Estado"` | pasa |
| 1.4 | `test_users_table_section_sorts_the_whole_list_before_paginating` | `expected ['Usuario 1',...] to deeply equal ['Usuario 10','Usuario 9',...]` | pasa |
| 1.4 | `test_users_table_section_search_and_subject_filter_combine` | `expected [1 fila] to have a length of 0` | pasa |
| 1.4 | `test_users_page_search_filters_rows_and_resets_to_page_1` | `Unable to find role "textbox" ...` | pasa |
| 1.4 | `test_users_page_search_resets_to_page_1_even_when_the_page_would_still_exist` | ídem | pasa |
| 1.4 | `test_users_page_search_combines_with_the_subject_filter` | ídem | pasa |
| 1.4 | `test_users_page_header_click_sorts_and_sets_aria_sort` | `toHaveAttribute("aria-sort","none")` falla | pasa |
| 1.4 | `test_users_page_sorting_resets_to_page_1` | `Unable to find role "button" name "Email"` | pasa |
| 1.4 | `test_users_page_untouched_table_keeps_the_fetch_order` | verde antes y después: guard de no-regresión | pasa |
| 2.1 | `test_new_user_modal_submit_button_says_crear_usuario_and_never_promises_an_invitation` | `toHaveTextContent("Crear usuario")` falla | pasa |
| 2.1 | `test_new_user_modal_submit_shows_pending_ui_and_disables_cancelar` | `toHaveTextContent("Creando...")` falla | pasa |
| 2.2 | `test_new_user_modal_success_shows_the_google_login_link_instead_of_closing` | `Unable to find [data-testid="new-user-modal-success"]` | pasa |
| 2.2 | `test_new_user_modal_copiar_link_writes_the_url_and_says_copiado` | `Unable to find role "button" name "Copiar link"` | pasa |
| 2.2 | `test_new_user_modal_copy_failure_keeps_the_link_visible` | ídem | pasa |
| 2.2 | `test_new_user_modal_listo_closes_the_modal` | `Unable to find role "button" name "Listo"` | pasa |
| 2.2 | `test_new_user_modal_reopen_after_success_shows_a_pristine_form` | `Unable to find [data-testid="new-user-modal-success"]` | pasa |
| 2.2 | `test_new_user_modal_default_on_create_user_resolves_and_shows_the_success_state` | ídem | pasa |
| 2.3 | `test_new_user_modal_late_resolution_after_close_does_not_show_success` | falla por el texto del botón; su valor de guard lo prueba el mutante 6 | pasa |

Lote A — RED: puros 3 archivos, **13 failed | 10 passed** (8 preexistentes + 2 verdes por construcción);
componentes 4 archivos, **11 failed | 58 passed**. GREEN: **23/23** y **69/69**.
Lote B — RED: 1 archivo, **9 failed | 26 passed**. GREEN (modal + página): **72/72**.
Todos los RED por aserción o consulta; ningún error de colección (los módulos se crearon primero
como stubs con la firma final).

Tests reemplazados (afirmaban el comportamiento viejo): `test_new_user_modal_resolved_submit_calls_on_open_change_false`
→ `..._success_shows_the_google_login_link_instead_of_closing`;
`test_new_user_modal_default_on_create_user_resolves_and_closes_the_modal` → `..._resolves_and_shows_the_success_state`.
Ningún spec los citaba.

### Mutación (backup con copia inmediatamente antes de cada mutante, revert con copia, sha256 verificado)

Corrida final contra los bytes que se embarcan (después del commit del escape del regex):

| # | Mutante | Archivo (sha256 original) | Aplicado | Resultado | Lo mata | Restaurado |
|---|---|---|---|---|---|---|
| 1 | la búsqueda ignora el email | `usersFilter.ts` (`be3f65a9…`) | OK (1/1) | exit 1, 3 failed / 47 passed | `..._matches_every_visible_text_column`, `..._ignores_accents_and_case`, `test_users_page_search_resets_to_page_1_even_when_the_page_would_still_exist` | sha OK |
| 2 | normalizador sin plegado de acentos | `textSearch.ts` (`7c989ad9…`) | OK (1/1) | exit 1, 4 failed / 49 passed | `test_normalize_search_text_folds_accents_and_case`, `test_includes_search_term_...`, `..._ignores_accents_and_case`, `test_users_page_search_filters_rows_and_resets_to_page_1` | sha OK |
| 3 | se ignora la dirección del orden | `usersSort.ts` (`86281762…`) | OK (1/1) | exit 1, 4 failed / 53 passed | `..._orders_each_column_ascending_and_descending`, `..._breaks_ties_...`, `test_users_table_section_sorts_the_whole_list_before_paginating`, `test_users_page_header_click_sorts_and_sets_aria_sort` | sha OK |
| 4 | la búsqueda no vuelve a la página 1 | `users/page.tsx` (`e9362235…`) | OK (1/1) | exit 1, 1 failed / 36 passed | `test_users_page_search_resets_to_page_1_even_when_the_page_would_still_exist` | sha OK |
| 5 | se saltea el estado de éxito (cierra como antes) | `NewUserModal.tsx` (`0143a4c5…`) | OK (1/1) | exit 1, 7 failed / 28 passed | los 7 tests de éxito/copiar/listo/pending | sha OK |
| 6 | sin la guarda de intento (resolución tardía) | `NewUserModal.tsx` (`0143a4c5…`) | OK (1/1) | exit 1, 1 failed / 34 passed | `test_new_user_modal_late_resolution_after_close_does_not_show_success` | sha OK |

Mutante 4 lo mata **un solo** test, y es a propósito: en `..._filters_rows_and_resets_to_page_1` el
resultado cabe en una página y `clampPage` lo salva; solo el caso donde la página 2 sigue existiendo
distingue el reset explícito de la red de seguridad.

### Gates

| Gate | Resultado |
|---|---|
| `npm run lint` | rc 0, "No ESLint warnings or errors" |
| `npm run typecheck` | rc 0 |
| `npm run typecheck:e2e` | rc 0 |
| vitest dirigido + guards transversales (token-ledger, text-field, token-contrast, no-light-mode-tokens, no-viewport-height-in-app-shell-pages, native-control-themed-background, no-hardcoded-colors, admin-screens-subject-gate) | rc 0, **17/17 archivos, 196 passed** |
| suite completa de frontend, una vez, sin coverage, en background | rc 0, **209/209 archivos reportaron, 2282 passed, 2 skipped**, 360 s |
| `python scripts/check-spec-citations.py` | rc 0; además, las 20 citas del delta resuelven contra `apps/frontend/tests` (grep directo) |
| `task ci:validate` | rc 0 |
| e2e | ningún spec de `tests/e2e` toca `/users` ni el modal de alta: no aplica |
| allowlist por línea de `native-control-themed-background` | ninguna entrada apunta a los archivos tocados: sin cambios |

## Corrección (review de un lente, reliability) — una transacción

Ledger congelado con dos WARNING determinísticos. Start sha `875d230a`.

- **RELIABILITY-001** — la guarda de intento de la rama de **rechazo** de `NewUserModal.handleSubmit`
  no tenía test: solo la de resolución. Solo test, sin cambio de código. Commit `4acd1cd2`.
- **RELIABILITY-002** — buscar "activo" trae también "Inactivo" (subcadena sobre la etiqueta) y
  `/users` no tenía filtro de Estado. Se agrega el filtro **Estado** junto a Acceso (conjunto cerrado,
  etiquetas de `getUserStatusConfig`, comparación por valor exacto, AND con Acceso y buscador, vuelve
  a la página 1). El buscador **no** cambia de semántica: queda fijado por
  `test_filter_users_by_search_activo_also_matches_inactivo_by_design`. Commit `329d102c`.
- Spec delta: el requirement de búsqueda gana el filtro Estado y tres scenarios; el del alta extiende
  la regla del intento tardío al rechazo, con un scenario. Las 35 citas del delta resuelven (grep
  directo) y `check-spec-citations` da OK.

### RED / GREEN de la corrección

| Unidad | RED | GREEN |
|---|---|---|
| 001 (test sobre código ya correcto) | el mutante "sin guarda en el `catch`" **sobrevivía** a la suite previa (35/35 passed); con el test nuevo, exit 1, **1 failed / 35 passed** por aserción (`not.toBeInTheDocument`) | código restaurado: 36/36 |
| 002 (stubs con firma final) | exit 1, **12 failed / 77 passed**, 4 archivos; todos por aserción o por query (`combobox "Estado"` inexistente), ningún error de colección | 89/89 |

No arrancaron en rojo, a propósito: `test_filter_users_by_status_todos_returns_every_user` (el stub
devolvía la lista entera, que es justo el caso "Todos") y
`test_filter_users_by_search_activo_also_matches_inactivo_by_design` (fija un comportamiento que ya
existía). Los dos quedan cubiertos por los mutantes de abajo o describen semántica preexistente.

### Mutación de la corrección (backup inmediatamente antes, revert con copia, sha256 verificado)

| # | Mutante | Archivo (sha antes = después) | Aplicado | Resultado | Lo mataron |
|---|---|---|---|---|---|
| C1 | sin la guarda de intento en el `catch` | `NewUserModal.tsx` (`0143a4c5…`) | OK (1/1) | antes del test: **sobrevive** (35/35); después: exit 1, 1 failed / 35 passed | `test_new_user_modal_late_rejection_after_close_and_reopen_shows_no_error` |
| C2 | el filtro Estado se ignora | `usersFilter.ts` (`37b67032…`) | OK (1/1) | exit 1, 6 failed / 83 passed | los 3 de `filterUsersByStatus` que filtran, `..._filters_by_status_then_paginates_...`, `test_users_page_estado_activo_isolates_the_active_users`, `test_users_page_estado_combines_with_acceso_and_search` |
| C3 | Estado por subcadena (`status.includes(filter)`: `"active"` está dentro de `"inactive"`) | `usersFilter.ts` (`37b67032…`) | OK (1/1) | exit 1, 4 failed / 85 passed | `..._activo_isolates_active_users_only`, `..._combines_with_subject_and_search`, `..._filters_by_status_then_paginates_...`, `test_users_page_estado_activo_isolates_the_active_users` |
| C4 | cambiar Estado no vuelve a la página 1 | `users/page.tsx` (`f1813434…`) | OK (1/1) | exit 1, 1 failed / 88 passed | `test_users_page_estado_change_resets_to_page_1` |

C3 se aplicó sobre el **valor** y no sobre la etiqueta: la función no recibe etiquetas, y la
subcadena sobre el valor es el mismo defecto ("active" ⊂ "inactive", como "Activo" ⊂ "Inactivo").

### Gates de la corrección

| Gate | Resultado |
|---|---|
| `npm run lint` | rc 0, "No ESLint warnings or errors" |
| `npm run typecheck` / `typecheck:e2e` | rc 0 / rc 0 |
| vitest dirigido (15 archivos de usuarios) + 8 guards transversales | rc 0, **23/23 archivos, 314 passed** |
| suite completa de frontend | **no se re-corrió**: los archivos tocados son solo la pantalla de usuarios, su modal y sus tests (ya corrió una vez en este cambio) |
| `python scripts/check-spec-citations.py` | rc 0 |
| `task ci:validate` | rc 0 |
| allowlist por línea de `native-control-themed-background` | ninguna entrada apunta a los archivos tocados; el `<select>` nuevo lleva `bg-background` |
