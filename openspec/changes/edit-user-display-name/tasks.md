# Tasks — `edit-user-display-name`

Carril **Medio** (capability nueva que cruza backend y frontend; sin migración —`mobeats_app` ya tiene
`UPDATE` de tabla sobre `users`—, sin auth/RLS nueva, sin clave de permiso nueva): spec + tasks, sin
`proposal.md` ni `design.md`; el diseño está resuelto en los 3 deltas de `specs/`. OpenProject #55744.
Rama `feat/editar-nombre-usuario` desde `origin/dev`. **Un solo lote** de apply (backend y frontend
son ~9 unidades de código con dependencia solo por el contrato HTTP, ya fijado en el delta de
`api-endpoints`).

- **Strict TDD**: cada unidad arranca con su test en RED observado (fallo por aserción o por símbolo
  ausente, nunca por error de colección) y recién después GREEN. Los tests se nombran **exactamente**
  como los citan los escenarios de los deltas.
- **Prohibido** `git stash` y `git checkout --`. No se commitea dentro de apply.
- EOL por archivo: los nuevos son LF; antes de editar uno existente, mirar su EOL y preservarlo.
  Verificar con `git diff --stat` que el conteo sea proporcional al cambio.
- Integración (marcada **[Docker]**): `docker version` antes, y correr con `KB_REQUIRE_INTEGRATION=1`
  para que un salteo sea fallo.
- Auditoría: los tests leen el **logger raíz real** con la configuración de logging real, no solo
  `caplog` (`caplog` sobrevive al mutante `.info` → `.debug`).
- Copia de UI en **voseo**; prosa de openspec en español neutro.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas (estimadas) | ~900-1300; ~65% tests |
| Riesgo de presupuesto 400 líneas | High — aceptado: PR único (`size:exception`, preferencia del usuario) |
| PRs encadenados | No |
| Estrategia de entrega | single-pr |
| Estrategia de cadena | size-exception |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High

## Fase 1 — Backend

- [x] 1.1 **Cuerpo y tope compartido** (`api-endpoints` §put-users-display-name, §post-users-crea-usuario).
  RED en `apps/backend/tests/unit/test_users_router.py`:
  `test_display_name_request_strips_before_validating_the_length`,
  `test_display_name_request_rejects_missing_blank_non_string_and_extra_fields`,
  `test_post_users_caps_the_derived_display_name_at_200_characters`. GREEN en
  `apps/backend/src/mobeats_kb/api/schemas/users.py`: constante `DISPLAY_NAME_MAX_LENGTH = 200`;
  `RenameUserRequest` con `extra="forbid"`, validador `mode="before"` que recorta (y rechaza lo que no
  es `str`), y después `min_length=1, max_length=DISPLAY_NAME_MAX_LENGTH`; en `CreateUserRequest`, un
  validador que mide `f"{first_name.strip()} {last_name.strip()}"` contra la misma constante y nombra
  `first_name` y `last_name` en el error. Ningún `code` nuevo.
- [x] 1.2 **Acción de auditoría** (`api-endpoints` §las-acciones-de-ciclo-de-vida-se-auditan-solo-con-ids).
  En `apps/backend/src/mobeats_kb/application/services/user_lifecycle_audit.py`, agregar `"renamed"` a
  `UserLifecycleAction` y actualizar el docstring (renombre: `before_status == after_status`; nunca
  nombres). Sin función nueva. La verificación es de 1.3.
- [x] 1.3 **[Docker] Ruta `PUT /users/{user_id}/display-name`**. RED en
  `apps/backend/tests/integration/test_users_rename.py` (nuevo):
  `test_put_display_name_renames_and_returns_the_listing_shape`,
  `test_put_display_name_writes_only_the_display_name_column`,
  `test_put_display_name_allows_pending_inactive_admin_and_self_targets`,
  `test_put_display_name_with_the_current_value_is_a_noop_without_write_or_audit` (compara `xmin`),
  `test_put_display_name_without_the_user_management_key_returns_403` (Admin con la clave destildada y
  las demás concedidas, y un Miembro),
  `test_put_display_name_rejects_unknown_cross_org_and_non_uuid_ids`,
  `test_put_display_name_emits_one_renamed_audit_line_without_names`,
  `test_rejected_renames_emit_no_audit_line`,
  `test_get_me_reflects_a_rename_without_a_new_login`. GREEN en
  `apps/backend/src/mobeats_kb/api/routers/users.py`, con el molde de `set_user_deactivation`:
  `require_org("crear_editar_desactivar_usuarios")`; `set_tenant_guc` antes de todo SQL;
  `SELECT … FOR UPDATE` del objetivo (ausente → el mismo 404 sin `code` de las demás rutas de usuarios);
  si el valor recortado es idéntico → 200 sin `UPDATE`; si no, `UPDATE users SET display_name = :name
  WHERE id = :id` (**solo** esa columna); responde `UserManagementItem` con la misma forma que
  `GET /users`; `log_user_lifecycle_change(action="renamed", before_status=s, after_status=s)` **fuera**
  de `session.begin()`, solo si escribió. Declarar `responses` (404, 422) como las rutas vecinas.
- [x] 1.4 **[Docker] El login no pisa el nombre** (`identity-provisioning` §un-nombre-editado-sobrevive-al-login).
  RED/GREEN en `apps/backend/tests/integration/test_identity_provisioning.py`:
  `test_first_login_of_a_renamed_pending_user_keeps_the_edited_name`,
  `test_login_after_a_rename_keeps_the_edited_name`. El código ya cumple (el único escritor es el
  `INSERT` de `identity_adapter.py`): se espera GREEN inmediato, así que el RED se observa con el
  mutante de 4.3, no omitiéndolo.
- [x] 1.5 **[Docker] Invitación posterior al renombre**. En
  `apps/backend/tests/integration/test_users_invitation.py`:
  `test_resend_invitation_after_a_rename_greets_with_the_new_name` (adapter de correo de prueba; el
  destinatario se lee de la fila). Mismo criterio que 1.4: GREEN esperado tras 1.3.

## Fase 2 — Frontend

- [x] 2.1 **Tipos**. En `apps/frontend/types/api.ts`: `RenameUserRequest { display_name: string }` y la
  constante `DISPLAY_NAME_MAX_LENGTH = 200` (espejo del backend, con comentario que lo cite).
- [x] 2.2 **Nombre de la sesión en el store**. RED en `apps/frontend/tests/unit/stores/authStore.test.ts`:
  `test_set_session_name_changes_only_the_name_and_never_the_auth_status`. GREEN en
  `apps/frontend/stores/authStore.ts`: una acción `setSessionName(name)` que, con sesión `authed`,
  reemplaza **solo** `claims.name` (sin red, sin tocar `status`, token ni el resto de `claims`) y sin
  sesión no hace nada. **No** reutilizar `setSession` (pasa por `resolving` y es fail-closed). Decisión
  del usuario posterior al spec: el nombre sale de la respuesta del `PUT`, no de releer `GET /me`.
- [x] 2.3 **Hook `useRenameUser`**. RED en `apps/frontend/tests/unit/lib/api/useRenameUser.test.ts` (nuevo):
  `test_use_rename_user_puts_the_display_name_route_and_invalidates_users`,
  `test_use_rename_user_sets_the_session_name_from_the_response_only_for_the_caller`,
  `test_use_rename_user_failure_leaves_the_session_untouched`. GREEN en
  `apps/frontend/lib/api/useRenameUser.ts`, copiado de `useSetUserDeactivation.ts`; `onSuccess` a nivel
  hook: invalidar `["users"]` y, si `userId === authStore.getState().claims?.sub` (leído al resolver),
  llamar a `setSessionName(row.display_name)` con la fila de la respuesta — el mismo patrón que
  `useSetAdminRole.ts`. Se aplica aunque el modal se haya desmontado (el efecto es de la sesión).
- [x] 2.4 **Sección "Nombre" del modal**. RED en `apps/frontend/tests/unit/components/EditUserModal.test.tsx`:
  `test_edit_user_modal_name_section_starts_with_the_current_name_and_save_disabled`,
  `test_edit_user_modal_save_name_is_disabled_for_a_blank_or_unchanged_trimmed_value`,
  `test_edit_user_modal_save_name_calls_rename_once_with_the_trimmed_value`,
  `test_edit_user_modal_name_edits_do_not_count_as_unsaved_subject_changes`,
  `test_edit_user_modal_rename_success_keeps_the_modal_open_with_the_new_name`,
  `test_edit_user_modal_rename_error_stays_inside_the_modal`,
  `test_edit_user_modal_late_rename_after_close_does_not_touch_the_reopened_modal`. GREEN en
  `apps/frontend/components/organisms/EditUserModal.tsx`: prop inyectada `onRenameUser(userId, name)`
  con default como las demás; `TextField` con `maxLength`; botón "Guardar nombre"; estado propio del
  nombre, **fuera** de `original`/`current` de `hasUnsavedChanges`; resultado atado a `attemptRef`;
  encabezado con el nombre guardado. Actualizar el docstring del archivo que explica por qué se había
  retirado "Nombre". Check normativo: grepear `openspec/specs/**` por la copia y los nombres tocados.
- [x] 2.5 **Cableado de la pantalla**. RED en `apps/frontend/tests/unit/app/users-page.test.tsx`:
  `test_users_page_rename_updates_the_row_after_invalidation`. GREEN en
  `apps/frontend/app/(app)/users/page.tsx`: `useRenameUser()` → `onRenameUser`; actualizar el
  docstring de cableado real.

## Fase 3 — Documentación

- [x] 3.1 Agregar la ruta a los listados de `docs/setup/auth-access.md` y
  `docs/architecture/estado-actual.md` (hoy enumeran las rutas de `/users/{user_id}/…`), una entrada en
  `CHANGELOG.md`, y cerrar el ítem en `docs/planning/pendientes.md` si figura.

## Fase 4 — Gates (una sola vez, contra el código que se embarca)

- [x] 4.1 **Estáticos backend** (desde `apps/backend`): `uv run ruff check .`,
  `uv run ruff format --check .`, `uv run mypy`, `uv run lint-imports`. Si `ruff format` envuelve una
  línea con `# type: ignore`, verificar que el comentario siguió a su error.
- [x] 4.2 **Estáticos frontend** (desde `apps/frontend`): `npm run lint`, `npm run typecheck`.
- [x] 4.3 **Mutación obligatoria** (backup con `cp` inmediatamente antes de cada mutante, verificación
  por hash antes y después; confirmar que el mutante se **aplicó** y que el rojo es una aserción, no un
  error de colección):
  - gate: `require_org("crear_editar_desactivar_usuarios")` → otra clave de administración ⇒ rojo
    `test_put_display_name_without_the_user_management_key_returns_403`;
  - escritura: agregar `tokens_valid_from = now()` (u otra columna) al `UPDATE` ⇒ rojo
    `test_put_display_name_writes_only_the_display_name_column`;
  - no-op: quitar el corte por valor idéntico ⇒ rojo `test_put_display_name_with_the_current_value_is_a_noop_without_write_or_audit`;
  - auditoría: `.info` → `.debug` ⇒ rojo `test_put_display_name_emits_one_renamed_audit_line_without_names`;
  - recorte: validar la longitud antes de recortar ⇒ rojo `test_display_name_request_strips_before_validating_the_length`;
  - tope del alta: `>` → `>=` ⇒ rojo `test_post_users_caps_the_derived_display_name_at_200_characters`;
  - login: agregar `display_name = :name` al `UPDATE` de activación de `identity_adapter.py` ⇒ rojo
    `test_first_login_of_a_renamed_pending_user_keeps_the_edited_name`;
  - frontend: comparar sin recortar, incluir el nombre en `hasUnsavedChanges`, quitar el chequeo de
    `attemptRef` del renombre, aplicar el nombre a la sesión sin comparar con `claims.sub` ⇒ rojo en su
    test citado.
- [x] 4.4 **Tests dirigidos**: backend `tests/unit/test_users_router.py`,
  `tests/integration/test_users_rename.py`, `test_users_lifecycle.py`, `test_users_invitation.py`,
  `test_identity_provisioning.py`, `tests/unit/test_require_dependency.py` (guard de decisión de
  autorización), con `--no-cov`. Frontend: `EditUserModal.test.tsx`, `useRenameUser.test.ts`,
  `useSetUserDeactivation.test.ts`, `authStore.test.ts`, `users-page.test.tsx`,
  `userEditDirtyCheck` (si tiene test) **más los guards transversales**: `token-ledger.test.ts`,
  `components/text-field.test.tsx`, `token-contrast.test.ts`, `no-light-mode-tokens.test.ts`,
  `no-viewport-height-in-app-shell-pages.test.ts`. Contar archivos que reportaron, no solo el exit code.
- [x] 4.5 `task ci:validate`. La suite completa **no** corre en apply: la corre el pipeline de CI de
  este cambio (decisión del usuario).
- [x] 4.6 **Citas de specs**: `uv run --directory apps/backend python ../../scripts/check-spec-citations.py`;
  todo test citado por los deltas de este cambio MUST resolver contra el código.
