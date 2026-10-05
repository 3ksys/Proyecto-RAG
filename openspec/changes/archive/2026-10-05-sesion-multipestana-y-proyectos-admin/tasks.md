# Tasks: sesion-multipestana-y-proyectos-admin

**Carril**: Grande (autenticación del frontend, autorización de `POST /personal-projects` y
revocación server-side en el logout; sin migración, design V3). **Modo TDD estricto**: cada unidad
lleva su RED **observado** antes del GREEN, y el refactor después. Backend: `uv run pytest ... -m "not memory" --no-cov`
desde `apps/backend`, con `KB_REQUIRE_INTEGRATION=1`. Frontend: `npm run test -- ...` y
`npm run typecheck` desde `apps/frontend`.

> **Nota de tamaño — desviación declarada.** El skill fija 530 palabras; se excede igual que el
> `tasks.md` de `asignar-rol-administrador`: `openspec/config.yaml` §rules.tasks exige fases,
> numeración jerárquica y dependencias explícitas, y el ciclo tiene 5 deltas y 53 escenarios.

**Set dirigido transversal — va SIEMPRE en toda corrida de frontend** (`$GUARDS`):
`token-ledger token-contrast text-field no-light-mode-tokens no-viewport-height-in-app-shell-pages
no-app-shell-page-gutter native-control-themed-background`.

**Docker**: `docker version` (nunca los puertos) antes del clúster 1 y del clúster 4. Las unidades
que lo necesitan llevan **[docker]**.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **2.000 – 2.700** autoradas (adiciones + borrados) |
| 400-line budget risk | **High** |
| Chained PRs recommended | Yes |
| Suggested split | PR 1 (clúster 1, backend) → PR 2 (clústeres 2-3, frontend) |
| Delivery strategy | single-pr, con `size:exception` ya aceptado por el usuario |
| Chain strategy | **size-exception** (preferencia vigente: un solo PR por cambio, nunca encadenado; D7 además pide un solo despliegue) |

Decision needed before apply: No
Chained PRs recommended: Yes
Chain strategy: size-exception
400-line budget risk: High

**De dónde sale el número** (señales, no diff): ruta `DELETE` + log + docstring (~90); gate de
`personal_projects.py` + docstrings (~60); `test_auth_session_revocation.py` (~400); tests de
personal-projects e inventario (~90); `sessionHandoff.ts` (~230) y su test (~600); `oidc.ts` (~70) y
su test (~170); `canCreatePersonalProject` + Panel + Picker (~90) y sus tests (~150); `providers` +
test (~100); e2e (~150); ADR, `estado-actual` (~80). Los tests son el 60-70%, como en el resto del repo.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| B1 | Gate local del Admin en `POST /personal-projects` | PR 1 | `uv run pytest tests/integration/test_personal_projects_endpoints.py tests/unit/test_require_dependency.py tests/unit/services/test_access_resolution.py -m "not memory" --no-cov` | [docker] Postgres de testcontainers como `mobeats_app` | Volver a `require_scope("crear_proyectos")` y borrar `_can_create_personal_project` |
| B2 | `DELETE /auth/session`: piso, `GREATEST`, solo la fila propia | PR 1 | `uv run pytest tests/integration/test_auth_session_revocation.py -m "not memory" --no-cov` | [docker] resolver real (`PostgresIdentityAdapter`) + `_app_clock` congelado | Quitar la ruta y su SQL; sin datos ni migración |
| B3 | Auditoría `session_revoked` después del commit | PR 1 | igual que B2 + `tests/unit/observability/test_logging_bootstrap.py` | [docker] `configure_logging` real + `capsys` sobre el logger raíz | Quitar la llamada de log |
| B4 | Inventario y docstrings del backend | PR 1 | `uv run pytest tests/unit/test_require_dependency.py --no-cov` | N/A: inventario y texto | Revertir la entrada y los docstrings |
| H1 | `parseSessionMessage`, nonce y constantes | PR 2 | `npm run test -- sessionHandoff $GUARDS` | N/A: puro | Borrar `sessionHandoff.ts` |
| H2 | Quien pide: CAS, espera, rutas excluidas, adopción | PR 2 | igual que H1 | N/A: bus falso + timers falsos; la latencia real la mide E1 | ídem |
| H3 | Quien responde, logout recibido, `stop()`, `broadcastLogout` | PR 2 | igual que H1 | N/A: bus falso | ídem |
| H4 | Fronteras de import y rutas de `app/(auth)` | PR 2 | igual que H1 | N/A: estructural | Borrar los dos tests estructurales |
| L1 | `logout()` revoca, limpia y avisa | PR 2 | `npm run test -- oidc logout-page useAuth providers authStore client $GUARDS` | N/A: `fetch` espiado; el backend real lo fija B2 | Revertir `logout()` y `revokeServerSession` |
| F1 | `canCreatePersonalProject` + hook | PR 2 | `npm run test -- canCreatePersonalProject useCan $GUARDS` | N/A: puro | Borrar el archivo |
| F2 | Panel y Picker con `canCreate` y copy neutro | PR 2 | `npm run test -- projects-page ConversationProjectPickerFlow $GUARDS` + `npm run typecheck` | N/A: jsdom | Revertir los tres componentes |
| P1 | `Providers` arranca el handoff | PR 2 | `npm run test -- providers AuthGuard $GUARDS` | N/A: jsdom + canal falso | Quitar el `useEffect` |
| E1 | e2e de dos páginas + GIVEN ampliado | PR 2 | `npx playwright test session-handoff unauthenticated` | Playwright, un contexto con dos páginas (primera medición de los 400 ms) | Borrar `session-handoff.spec.ts` |
| D1 | ADR-038 y `estado-actual.md` | PR 2 | N/A: documentación | N/A | Revertir los dos documentos |

**Paralelismo.** Clúster 1 (backend) y clústeres 2-3 (frontend) no comparten archivos ni contrato
en tiempo de test (el `fetch` del revoke se espía; D7 cubre el backend viejo). **Paralelizables
solo con worktrees aislados** (`9_parallel_writers`, con `--note`); por default, secuenciales.
Clúster 2 → 3 es **estrictamente secuencial**: `providers.tsx` y el e2e consumen `startSessionHandoff`.
Clúster 4 va último, siempre.

---

## Clúster 1 — Backend D2 + D3  *(sin dependencias; un batch, 4 unidades)* [docker]

**Checkpoint del orquestador al cerrar.** Spec: `personal-projects §crear-proyecto-…` (MODIFIED),
`rbac-authorization §autorizacion-por-sujeto-y-permiso-nombrado` (MODIFIED),
`backend-session-tokens §delete-auth-session-…` (ADDED).

**Unidad B1 — gate local del Admin** (D5)
- [x] 1.1 RED `tests/integration/test_personal_projects_endpoints.py`: `test_an_admin_subject_without_platform_keys_can_create_one`
      (`is_admin=True`, sin claves; 201 y `owner_user_id` del Admin). Refuerzo no nombrado por el spec:
      un Miembro sin la clave recibe 403 con un sessionmaker que **falla si se abre** ("antes de abrir la sesión").
- [x] 1.2 Pin (nace verde): ampliar `test_admin_subject_does_not_hold_member_platform_permissions`
      (`tests/unit/services/test_access_resolution.py:409`) para cubrir `ver_consumo` además de
      `crear_proyectos`, como dice el escenario ampliado; mismo nombre. Rojo por mutación en 4.4.
- [x] 1.3 GREEN `api/routers/personal_projects.py`: `_can_create_personal_project(profile)` (D5),
      `create_personal_project` con `Depends(require_scope())` y el chequeo en la **primera línea**
      (`ForbiddenError("Forbidden")`). Docstrings del módulo (`:33-58`, cuatro vías → cinco) y del handler (`:233-237`).
- [x] 1.4 `test_personal_projects_endpoints.py:32-47` (encabezado) y `_PERSONAL_PROJECT_REASON`
      (`test_require_dependency.py:2129`): una sola edición, no partir (V8). *Commit*: `feat(proyectos): el Admin crea proyectos personales con un predicado local`

**Unidad B2 — `DELETE /auth/session`** (D3.a, D3.c) — archivo nuevo `tests/integration/test_auth_session_revocation.py`,
fixtures como `mobeats_app`, resolver **real**.
- [x] 1.5 RED: `test_delete_auth_session_returns_204_and_revokes_the_callers_token`,
      `test_delete_auth_session_floor_is_the_next_second_with_frozen_clock` (monkeypatch de
      `admin_role_audit._app_clock` a `1_800_000_000.4`; `iat` `…000` y uno viejo → 401, `…001` pasa),
      `test_login_in_the_same_second_as_logout_is_rejected` (`POST /auth/session` con ID token de `iat` = ese segundo → 401).
- [x] 1.6 RED: `test_delete_auth_session_touches_only_the_callers_row` (otro usuario de la misma org y uno
      de otra org), `test_delete_auth_session_never_lowers_a_higher_floor`,
      `test_delete_auth_session_without_a_valid_bearer_is_401_and_writes_nothing` (sin header y segundo `DELETE`).
- [x] 1.7 GREEN `api/routers/auth.py`: `DELETE /auth/session` con `Depends(get_current_claims)`,
      `set_tenant_guc`, `UPDATE users SET tokens_valid_from = GREATEST(tokens_valid_from, :floor) WHERE id = :sub`
      con `:floor = revocation_floor()`; 204 sin cuerpo.

**Unidad B3 — auditoría** (logger raíz real: `configure_logging` con reset + `capsys`; **nunca `caplog`**)
- [x] 1.8 RED `test_delete_auth_session_audit_line_after_commit_and_none_without_a_row`. **Fixture de
      `rowcount 0` (verificado construible):** el resolver real da 401 a un `sub` sin fila, así que esa
      corrida sobrescribe `get_auth_port` + `get_identity_resolver` con un `_FixedResolver` de `user_id`
      inexistente en una org existente (patrón `test_users_admin_role.py:341-345`). Decirlo en el docstring.
- [x] 1.9 GREEN: `session_revoked: org_id=%s user_id=%s via=logout` en `mobeats_kb.audit`, `INFO`,
      **después** del commit y solo con `rowcount == 1`. *Commit*: `feat(auth): el logout revoca las sesiones del propio usuario`

**Unidad B4 — inventario y docstrings**
- [x] 1.10 `("DELETE","/auth/session")` en `_NO_AUTHORIZATION_DECISION` (`test_require_dependency.py:915`),
      motivo "actúa solo sobre la fila del propio llamante, como `GET /me`", citando
      `test_delete_auth_session_touches_only_the_callers_row`. Verde: `test_every_route_carries_an_authorization_decision`.
- [x] 1.11 Docstring del router `auth.py` (dos rutas; solo `POST` sin autenticación). Opcional:
      docstring de `_can_view_usage` (`conversations.py:355`) apuntando a la lista de `rbac-authorization`.
      *Commit*: `docs(auth): inventario y docstrings de DELETE /auth/session`

## Clúster 2 — Handoff y logout del cliente  *(sin dependencias; un batch, 5 unidades)*

**Checkpoint del orquestador al cerrar.** Spec: `frontend-auth §la-sesion-se-entrega-…` (ADDED),
`§token-en-memoria-…`, `§logout-limpia-token-y-revoca-sesion` (MODIFIED). Todos los tests nuevos en
`tests/unit/lib/auth/sessionHandoff.test.ts` salvo L1.

- [x] 2.1 **H1** RED→GREEN `lib/auth/sessionHandoff.ts`: `parseSessionMessage`, nonce (`randomUUID`,
      respaldo `getRandomValues`), `HANDOFF_WAIT_MS`, `OFFER_MIN_REMAINING_MS`, `HANDOFF_EXCLUDED_PATHS`.
      `test_handoff_ignores_foreign_late_and_malformed_messages` (tabla de formas inválidas; la parte "tardía" se completa en 2.2).
- [x] 2.2 **H2** RED→GREEN `startSessionHandoff(deps)` como pedidor: `test_handoff_adopts_the_first_offer_matching_the_pending_nonce`,
      `test_handoff_times_out_at_400ms_and_clears_only_while_authenticating`,
      `test_handoff_does_not_request_on_excluded_routes_stored_token_or_missing_channel`,
      `test_handoff_adoption_writes_only_session_storage`; `console.warn("[auth] session handoff refused:", …)` (D4).
- [x] 2.3 **H3** RED→GREEN responder, logout recibido, `stop()` y `broadcastLogout()`:
      `test_handoff_responder_requires_authed_and_60s_margin_and_sends_only_the_access_token`,
      `test_handoff_received_logout_clears_without_rebroadcast`,
      `test_handoff_has_no_import_side_effects_and_survives_strict_mode_restart`.
- [x] 2.4 **H4** RED→GREEN estructurales: `test_session_handoff_import_boundaries`,
      `test_every_auth_group_page_is_in_handoff_excluded_paths` (enumera `app/(auth)/**/page.tsx`;
      anti-vacuidad: ≥ 3 páginas). *Commit*: `feat(auth): entrega de la sesión entre pestañas por BroadcastChannel`
- [x] 2.5 **L1** RED `tests/unit/lib/auth/oidc.test.ts`: **reemplazar** `describe("logout — no server-side revocation call exists anymore")` /
      `it("never calls fetch, regardless of outcome")` (`:473-489`) por
      `revokes the server session with the pre-clear token and never calls /auth/logout`; agregar
      `clears and broadcasts even when the revocation fails or hangs` y `broadcasts logout without a fetch when there is no token`;
      ampliar `test_logout_calls_clear_then_signout_redirect` (revoke exitoso y fallido). Sin tocar:
      `clears the session and does not attempt signoutRedirect`, `removes the token from sessionStorage`.
- [x] 2.6 **L1** GREEN `lib/auth/oidc.ts`: `logout()` en el orden de D3.b, `revokeServerSession` (`fetch`
      directo, `Bearer`, `keepalive`, `REVOKE_REQUEST_TIMEOUT_MS`, nunca rechaza, `console.warn` salvo 401);
      docstring de `logout` (citar por símbolo). Antes del GREEN, grepear `logout\(|lib/auth/oidc` en
      `tests/` y sumar los 8 archivos al set dirigido. *Commit*: `feat(auth): el logout revoca en el servidor y avisa a las otras pestañas`

## Clúster 3 — D2 frontend, wiring, e2e y documentación  *(depende del clúster 2; un batch, 5 unidades)*

**Checkpoint del orquestador al cerrar.** Spec: `personal-projects` (MODIFIED), `frontend-auth
§use-can-…` y `§auth-guard-…` (MODIFIED), `frontend-e2e` (ADDED + MODIFIED).

- [x] 3.1 **F1** RED→GREEN `lib/auth/canCreatePersonalProject.ts` (`canDo(...) || isAdminSubject(...)` y
      `useCanCreatePersonalProject()`): `test_can_create_personal_project_is_permission_or_admin`
      (`tests/unit/lib/auth/canCreatePersonalProject.test.ts`). `useCan.ts` no se toca.
- [x] 3.2 **F2** RED `tests/unit/app/projects-page.test.tsx`: `renders 'Nuevo proyecto' for an admin subject`,
      `empty state copy invites creating only with canCreate`; `tests/unit/components/ConversationProjectPickerFlow.test.tsx`:
      `picker empty state copy invites creating only with canCreate`. Textos exactos de la tabla del delta.
- [x] 3.3 **F2** GREEN: `PersonalProjectsPanel.tsx` y `ConversationProjectPickerFlow.tsx` usan el hook;
      `ConversationProjectPickerMenu.tsx` recibe `canCreate: boolean` **requerida**; copy y docstrings `:9-21`.
      Grepear `ConversationProjectPickerMenu` y actualizar cada call site. *Commit*: `feat(proyectos): el Admin ve "Nuevo proyecto" y el estado vacío no invita a crear sin permiso`
- [x] 3.4 **P1** RED→GREEN `app/providers.tsx`: `useEffect([])` que llama `startSessionHandoff` y devuelve
      `stop`; docstring. `test_providers_and_guard_wait_for_the_handoff_before_redirecting`
      (archivo existente `tests/unit/providers.test.tsx`; `AuthGuard` real, canal falso, timers falsos).
- [x] 3.5 **E1** `tests/e2e/session-handoff.spec.ts`: `pestana_nueva_entra_con_la_sesion_de_otra_pestana`
      (siembra de A con `page.addInitScript`; `localStorage` vacío en las dos; registrar la latencia) y
      `logout_en_una_pestana_cierra_las_demas`. En `tests/e2e/unauthenticated.spec.ts`, endurecer
      `toHaveURL(/\/login/)` a `/login` **sin** query en `ruta_protegida_sin_token_redirige_a_login` y
      `ruta_sources_sin_token_redirige_a_login` (nombres sin cambio). *Commit*: `test(e2e): sesión entre dos pestañas del mismo contexto`
- [x] 3.6 **D1** Addendum D3 en `docs/adr/ADR-038-google-idp-and-revocation-by-user-status.md` (`:88`,
      `:107-108`) y `docs/architecture/estado-actual.md` (`:536`, `:561-563`, más la fila `DELETE /auth/session`).
      Re-grepear citas por línea después. *Commit*: `docs(adr): el logout revoca por tokens_valid_from`

## Clúster 4 — Gates, suite completa y mutación  *(último, contra el código que se embarca)* [docker]

- [x] 4.1 `docker version` y `KB_REQUIRE_INTEGRATION=1`. Gates estáticos verbatim del CI: `ruff check`,
      `ruff format --check`, `mypy`, import-linter, `npm run lint`, `npm run typecheck`.
- [x] 4.2 **Suite completa UNA vez**: backend `--no-cov` partido por lista ordenada de archivos, con
      `test_xlsx_memory_ceiling.py`, `test_json_memory_ceiling.py` y `test_json_time_ceiling.py` aparte; sin
      pipear el runner. Frontend con coverage en background. **Nunca en paralelo entre sí**; contar
      archivos que reportaron aserciones, no solo el exit code. Playwright completo.
- [x] 4.3 Mutación backend D3: quitar el `UPDATE`; `floor(t)` sin `+1`; `now()` de Postgres; quitar o
      cambiar `WHERE id = :sub`; quitar `GREATEST`; ruta sin `get_current_claims`; `.info`→`.debug`;
      loguear antes del commit; loguear con `rowcount 0`; borrar la entrada del inventario.
- [x] 4.4 Mutación backend D2: `or`→`and`; quitar la rama Admin; quitar la rama del permiso; volver a
      `require_scope("crear_proyectos")`; borrar el chequeo; moverlo después de abrir la sesión;
      `is_permission_granted` que devuelva `true` al Admin sobre `ver_consumo` (lo mata 1.2).
- [x] 4.5 Mutación cliente D3: capturar el token después de `clear()`; `await` del revoke fuera de
      Keycloak; quitar `broadcastLogout()`; propagar el error; ir por `apiClient`; llamar `/auth/logout`;
      quitar `keepalive`; saltear `signoutRedirect` si el revoke falla.
- [x] 4.6 Mutación handoff: quitar el chequeo de nonce; `clear()` incondicional al vencer; `>=`→`>` y
      margen invertido; quitar cada ruta excluida; aceptar sin `parseSessionMessage`; reenviar el logout;
      responder en `resolving`; agregar una clave a la oferta; `stop()` sin devolver a `anon`; pedir con
      token guardado. D2 frontend: `||`→`&&`; solo `canDo`; copy con las ramas invertidas.
- [x] 4.7 Higiene: backup re-tomado **inmediatamente antes** de cada ronda, verificado por hash antes de
      mutar y después de revertir; revertir con `cp`, jamás `git checkout --`; muerte por **aserción**
      (pytest `rc == 1`, no `rc == 2`; vitest: el test nombrado en rojo, no un error de compilación).
- [x] 4.8 `task ci:validate`. Commits convencionales en español, sin atribución de IA. Push, PR y merge
      son del usuario.

---

## Trazabilidad — verificadores EXISTENTES que no se editan (van en el set dirigido de su clúster)

- Clúster 1: `test_create_project_forbidden_when_permission_is_off`, `test_a_member_holding_crear_proyectos_can_create_one`,
  `test_every_route_carries_an_authorization_decision`, `test_subject_without_grant_row_is_forbidden`,
  `test_named_permissions_do_not_imply_each_other`, `test_admin_subject_holds_every_admin_permission_by_default`,
  `test_usage_fields_present_for_admin_even_without_the_permission`.
- Clúster 2: `test_set_session_stores_in_session_storage_not_local_storage`, `test_clear_removes_token_from_session_storage`,
  `test_rehydrates_from_session_storage_and_never_writes_local_storage`.
- Clúster 3: `test_auth_guard_redirects_to_login_when_anon`, `test_auth_guard_renders_children_when_authed`,
  `test_auth_guard_shows_spinner_while_authenticating`, `new project form has no sharing configuration`,
  `test_use_can_does_not_infer_permissions`, `test_frontend_has_no_local_permission_table`, los `it` de
  `useCan.test.ts:62,82,107` y `useCan.hook.test.tsx:66,76`, `login_page_accesible_sin_autenticacion`.

## Para el archive — texto normativo fuera de bloques (ajuste a mano)

- **Fila 6 del mapa del encabezado de `openspec/specs/frontend-auth/spec.md`** ("ya NO hay revocación
  server-side"): se refresca **en el archive**, no en apply. Los specs principales los escribe solo el
  archive, y editarlo antes metería un spec principal en el target del review.
- **Tests renombrados: uno.** `never calls fetch, regardless of outcome` → `revokes the server session with the pre-clear token and never calls /auth/logout`;
  su cita en `openspec/specs/frontend-auth/spec.md:515-516` está dentro del bloque MODIFIED y se
  reemplaza al fusionar. Grepear el nombre viejo en todo el repo después.
- Re-grepear las citas por número de línea de los cinco specs **después** de fusionar.

## Advertencias de escritura que aplican a todo apply

- Finales de línea mezclados **por archivo**: `io.open(..., newline="")`, y `git diff --stat` proporcional al cambio.
- Un reemplazo que no matchea se ve igual que uno exitoso: `assert` sobre el match.
- Un grep truncado con `head` se ve igual que uno completo: barrido de verificación después y sin `head`.
