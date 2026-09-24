# Tasks: asignar-rol-administrador

**Carril**: Grande (autorización, sesiones y la invariante "siempre hay un Admin activo"; sin
migración). **Modo TDD estricto**: cada unidad lleva su RED **observado** antes del GREEN. Backend:
`uv run pytest ... -m "not memory" --no-cov` desde `apps/backend`, con `KB_REQUIRE_INTEGRATION=1`.
Frontend: `npm run test -- ...` y `npm run typecheck` desde `apps/frontend`.

> **Nota de tamaño — desviación declarada.** El skill fija 530 palabras; se excede igual que el
> `tasks.md` de `admin-acceso-completo-y-shell`: `openspec/config.yaml` §rules.tasks exige fases,
> numeración jerárquica y dependencias explícitas, y el ciclo tiene 5 deltas y ~35 verificadores.

> **Decisiones del orquestador incorporadas** (notas N1 y N2 en `design.md`): el piso
> `tokens_valid_from` sale del **reloj de la app** (`floor(time.time()) + 1`, parámetro del
> `UPDATE`), no de `now()` de Postgres; el degradado sin Área+Nivel **no entra a la app**
> (`no_access_grants`).

**Set dirigido transversal — va SIEMPRE en toda corrida de frontend** (abreviado `$GUARDS`):
`token-ledger token-contrast text-field no-light-mode-tokens no-viewport-height-in-app-shell-pages
no-app-shell-page-gutter native-control-themed-background`.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **1.700 – 2.300** autoradas (adiciones + borrados) |
| 400-line budget risk | **High** |
| Chained PRs recommended | Yes |
| Suggested split | PR 1 (clúster 1, backend) → PR 2 (clúster 2, frontend) |
| Delivery strategy | exception-ok |
| Chain strategy | **size-exception** (decisión vigente del usuario para ciclos Grande: un solo MR a `dev`; D10 además pide un solo despliegue) |

Decision needed before apply: No
Chained PRs recommended: Yes
Chain strategy: size-exception
400-line budget risk: High

**De dónde sale el número** (señales, no diff): `users.py` núcleo + ruta + log (~220); schema,
allowlist y comentarios (~50); unit de ruta (~150); integración con guarda, lock, piso, auditoría,
dos orgs y alta (~700); hook, texto puro, tipo (~120); modal y página (~200); tests de frontend
(~450). Los tests son el 60-70% de las líneas, como en el resto del repo.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| B1 | Cuerpo, gate inline y allowlist | PR 1 | `uv run pytest tests/unit/test_admin_role_route.py tests/unit/test_require_dependency.py tests/unit/test_users_router.py --no-cov` | N/A: la ruta se ejerce con dependencias sobrescritas; el runtime real lo cubre B2 | Quitar la ruta, `SetAdminRoleRequest` y la entrada de la allowlist |
| B2 | Núcleo transaccional: guarda, `FOR UPDATE`, limpieza, piso | PR 1 | `uv run pytest tests/integration/test_users_admin_role.py tests/integration/test_users_subject_assignment.py -m "not memory" --no-cov` | `docker version`; Postgres de testcontainers con dos conexiones `mobeats_app` (espera `wait_event_type='Lock'`) | Quitar `apply_admin_role_change`, sus tres SQL y `_revocation_floor`; sin datos ni migración |
| B3 | Auditoría del `PUT` y del alta | PR 1 | `uv run pytest tests/integration/test_users_admin_role.py tests/unit/observability/test_logging_bootstrap.py -m "not memory" --no-cov` | `configure_logging` real + `capsys` sobre el logger raíz | Quitar `_log_admin_role_change` y sus dos llamadas |
| B4 | Comentarios falsos de "acción AUDITADA" | PR 1 | `uv run pytest tests/integration/test_identity_provisioning.py -m "not memory" --no-cov` | N/A: solo comentarios | Revertir dos comentarios |
| F1 | Tipo, texto puro y hook | PR 2 | `npm run test -- adminRoleChange useSetAdminRole useAssignUserSubject $GUARDS` + `npm run typecheck` | N/A: `jsdom` + `QueryClient` de test; el efecto post-desmontaje se prueba con `unmount()` antes de resolver | Borrar `useSetAdminRole.ts`, `adminRoleChange.ts` y el tipo |
| F2 | Sección "Tipo de usuario", confirmación y mapeo de errores | PR 2 | `npm run test -- EditUserModal users-page $GUARDS` + `npm run typecheck` | N/A: sin e2e para este flujo; el backend real lo fijan B2/B3 | Revertir la sección del modal y `handleSetAdminRole` |

---

## Clúster 1 — Backend  *(sin dependencias; un batch, 4 unidades)*

`docker version` **antes** de empezar (nunca los puertos). **Checkpoint del orquestador al cerrar.**
Spec: `api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto`, `§post-users-crea-usuario-pending-…`
(MODIFIED); `identity-provisioning` (dos MODIFIED); `level-access-grants` (dos MODIFIED).

- [x] 1.1 Reconciliar el delta con N1: en `specs/api-endpoints/spec.md`, el escenario *"el piso no
      deja vivo un token del mismo segundo"* (`:165-170`) dice "posterior a `now()`"; reescribir
      GIVEN/THEN con el reloj de la app congelado (mismo segundo → 401, segundo siguiente → pasa),
      conservando el nombre del verificador. *Commit*: `docs(openspec): el piso de revocación sale del reloj de la app`

**Unidad B1 — cuerpo, gate y allowlist**
- [x] 1.2 RED `tests/unit/test_admin_role_route.py`: `test_put_admin_role_rejects_an_invalid_body_with_422`
      (parametrizado `{}`, `{"is_admin":"true"}`, `{"is_admin":1}`, campo extra; sessionmaker que
      falla si se abre), `test_put_admin_role_route_depends_on_no_require_org` (dependant recursivo,
      patrón `test_destructive_route_authorization.py`; anti-vacuidad: la ruta MUST existir) y
      `test_put_admin_role_non_admin_gets_403_before_touching_the_database` (refuerzo del "antes de
      cualquier lectura"; no lo nombra el spec).
- [x] 1.3 GREEN: `SetAdminRoleRequest` (`StrictBool`, sin default, `extra="forbid"`) en
      `api/schemas/users.py` y su docstring `:263-271` apuntando al requirement nuevo; ruta
      `PUT /users/{user_id}/admin` en `api/routers/users.py` con `if not profile.is_admin: raise
      ForbiddenError` **antes** del sessionmaker; entrada razonada en `_NO_AUTHORIZATION_DECISION`
      (`test_require_dependency.py:905`) que cita el test del chequeo inline. No hay snapshot ni
      conteo de la allowlist: solo el chequeo de rutas vivas (`:1074`) y de entradas rancias (`:1095`).
      *Commit*: `feat(usuarios): ruta PUT /users/{id}/admin con gate de sujeto Admin`

**Unidad B2 — núcleo transaccional**  (fixtures como `mobeats_app`, patrón `test_users_subject_assignment.py`)
- [x] 1.4 RED `tests/integration/test_users_admin_role.py`: `test_put_admin_role_promote_clears_level_and_subarea_and_returns_the_listing_shape`,
      `..._demote_clears_a_residual_subarea`, `..._member_with_every_platform_permission_gets_403_and_row_unchanged`,
      `..._admin_with_every_toggleable_admin_key_off_can_promote_and_demote`, `..._unknown_or_foreign_user_returns_404`,
      `..._noop_does_not_write_raise_the_floor_or_log` (parte de escritura y piso).
- [x] 1.5 RED guarda: `test_put_admin_role_demoting_the_last_active_admin_returns_409_and_changes_nothing`,
      `..._self_demotion_succeeds_when_another_active_admin_exists`, `..._pending_admin_does_not_count_for_the_guard`,
      `..._admins_of_another_org_do_not_count_for_the_guard` (dos orgs);
      `test_promoted_user_reaches_the_admin_areas_without_seeding_any_row` (conteos de `level_area_access`
      y `platform_permission_grants` iguales).
- [x] 1.6 RED concurrencia: `test_put_admin_role_concurrent_cross_demotions_leave_exactly_one_active_admin`
      — T1 llama `apply_admin_role_change` sin commit; T2 en una tarea; esperar con timeout a que el
      pid de T2 figure con `pg_stat_activity.wait_event_type='Lock'`; commit de T1; exactamente un
      200 y un 409, un Admin activo. La aserción final no depende del tiempo.
- [x] 1.7 RED piso: `test_put_admin_role_revokes_older_tokens_on_promote_and_on_demote` (`iat` 60 s
      atrás → 401 en los dos sentidos; `iat` ≥ piso pasa) y `test_put_admin_role_floor_is_the_next_whole_second`
      (reloj de la app congelado en `1_800_000_000.4` por monkeypatch del punto de inyección; `iat`
      `1_800_000_000` → 401, `1_800_000_001` → pasa; piso guardado con fracción cero).
- [x] 1.8 GREEN en `users.py`: `_revocation_floor(now=time.time) -> datetime` (UTC, `floor + 1`);
      `_LOCK_ACTIVE_ADMINS_SQL` (`SELECT id … WHERE is_admin AND status='active' ORDER BY id FOR UPDATE`,
      cuenta en Python, V4), `_SELECT_USER_FOR_UPDATE_SQL`, `_UPDATE_ADMIN_ROLE_SQL` (solo
      `is_admin`, `level_id`, `subarea_id`, `tokens_valid_from = :floor`); `LastActiveAdminError`,
      `RoleChangeOutcome`, `apply_admin_role_change(conn, *, target_id, make_admin)` sin commit;
      handler con 409; docstring del módulo (cinco rutas). *Commit*: `feat(usuarios): promover y quitar el rol con guarda del último Admin activo`

**Unidad B3 — auditoría**
- [x] 1.9 RED (logger raíz real: `configure_logging` con reset + `capsys`, precedente
      `tests/unit/observability/test_logging_bootstrap.py`; **nunca `caplog`**):
      `test_admin_role_change_emits_one_audit_line_after_commit` (dos líneas, `INFO`, sin email),
      `test_admin_role_change_rejected_or_noop_emits_no_audit_line`, `test_post_users_admin_emits_the_audit_line_and_member_does_not`.
- [x] 1.10 Pines del gate del alta: `test_post_users_admin_by_admin_without_the_creation_key_returns_403`,
      `test_post_users_admin_by_a_member_returns_403`. **Nacen verdes** (V2: el gate ya existe); su
      rojo se prueba por mutación en 3.3, no en RED.
- [x] 1.11 GREEN: `_log_admin_role_change(...)` sobre `logging.getLogger("mobeats_kb.audit")`,
      formato `key=value` de D8, llamado **después** de salir de `session.begin()` en el `PUT` (solo
      si `changed`) y en `create_user` cuando `body.is_admin` (`via=post_users`, `before_is_admin=absent`).
      *Commit*: `feat(usuarios): auditar el cambio de rol y el alta de administradores`

**Unidad B4 — comentarios**
- [x] 1.12 `identity_adapter.py:300` y `test_identity_provisioning.py:1279`: la auditoría cubre el
      cambio de **tipo**, no la asignación por `PATCH`. `test_users_router.py:905, :1056, :1080` **sin
      tocar**, en el set dirigido. *Commit*: `docs(identidad): la asignación de Área y Nivel no se audita`

## Clúster 2 — Frontend  *(depende solo del contrato D7; un batch, 4 tareas)*

**Checkpoint del orquestador al cerrar.** Spec: `frontend-app-shell §el-modal-de-usuario-cambia-…`
(ADDED), `§las-pantallas-de-administracion-…` (MODIFIED); `frontend-auth §el-gate-de-acceso-…`.

- [x] 2.1 RED→GREEN `lib/users/adminRoleChange.ts` (pura) + `SetAdminRoleRequest` en `types/api.ts`:
      `test_admin_role_change_text_differs_for_promote_demote_and_self_demote`
      (`tests/unit/lib/users/adminRoleChange.test.ts`; los dos de quitar dicen que no se entra hasta
      tener Área y Nivel, N2).
- [x] 2.2 RED→GREEN `lib/api/useSetAdminRole.ts`: `test_use_set_admin_role_puts_is_admin_to_the_admin_route`,
      `..._self_demotion_clears_the_session_even_after_unmount` (`unmount()` antes de resolver),
      `..._demoting_another_user_does_not_clear_the_session` (invalida `["users"]`). `onSuccess`
      **a nivel hook**, nunca por llamada. Comentario de `useAssignUserSubject.test.ts:22`.
      *Commit*: `feat(usuarios): hook useSetAdminRole y texto de confirmación`
- [x] 2.3 RED→GREEN `EditUserModal.tsx` (props `onSetAdminRole`, `isSelf`; `view: "form"|"confirm"`;
      sección fuera de la rama del catálogo; botón nuevo sin `edit-user-modal-submit-btn`):
      `test_edit_user_modal_offers_convert_to_admin_for_a_member`, `..._offers_remove_admin_for_an_admin`,
      `..._role_section_shows_even_with_areas_notice`, `..._confirmation_lists_losses_and_cancel_does_not_call`,
      `..._confirm_calls_on_set_admin_role_with_the_opposite_value`. Acotar `:234` de
      `test_edit_user_modal_explains_why_instead_of_offering_the_three_fields` al texto explicativo.
      Reescribir docstring `:30-32` y `:129`, y el texto `:166-167`.
- [x] 2.4 RED→GREEN `app/(app)/users/page.tsx`: `handleSetAdminRole` (409, 403, 404, genérico) e
      `isSelf` desde `claims.sub`; `test_users_page_maps_409_on_admin_role_to_the_last_admin_message`
      con claims de sujeto Admin. *Commit*: `feat(usuarios): asignar y quitar el rol de administrador desde Usuarios`

## Clúster 3 — Gates, suite completa y mutación  *(último, contra el código que se embarca)*

- [ ] 3.1 `docker version` y `KB_REQUIRE_INTEGRATION=1`. Gates estáticos verbatim del CI: `ruff check`,
      `ruff format --check`, `mypy`, import-linter, `npm run lint`, `npm run typecheck`.
- [ ] 3.2 **Suite completa UNA vez**: backend partido por lista ordenada de archivos, `--no-cov`, con
      `test_xlsx_memory_ceiling.py`, `test_json_memory_ceiling.py` y `test_json_time_ceiling.py`
      aparte; sin pipear el runner. Frontend con coverage en background. **Nunca en paralelo entre
      sí**; contar archivos que reportaron aserciones, no solo el exit code.
- [ ] 3.3 Mutación backend: borrar el chequeo inline del `PUT`; moverlo después de abrir la sesión;
      gate por `require_org("configurar_roles_y_permisos")` (lo mata solo el estructural); relajar
      el gate del alta; borrar la guarda, `>= 2`, contar al objetivo, quitar `status='active'`;
      quitar `FOR UPDATE`; piso sin `+ 1` y piso con `now()` de Postgres; borrar cada llamada de log,
      `.info`→`.debug` en cada una, loguear dentro de la transacción, loguear siempre en el alta;
      filtro del test estructural que no matchea nada.
- [ ] 3.4 Mutación frontend: `clear()` movido a callback por llamada; comparar contra el id
      equivocado; sección anidada bajo la rama del catálogo; valor no invertido; confundir
      autodegradación con degradación en `adminRoleChange`.
- [ ] 3.5 Higiene: backup re-tomado **inmediatamente antes** de cada ronda, verificado por hash antes
      de mutar y después de revertir; revertir con `cp`, jamás `git checkout --`; muerte por
      **aserción** (pytest `rc == 1`, no `rc == 2`).
- [ ] 3.6 `task ci:validate`. Commits convencionales en español, sin atribución de IA. Push, PR y
      merge son del usuario.

---

## Para el archive — texto normativo fuera de bloques (ajuste a mano)

- Ningún texto normativo fuera de los bloques MODIFIED queda falso: `identity-provisioning:572` y
  `level-access-grants:253-254` están dentro de requirements copiados enteros.
- **Tests renombrados: ninguno.** `test_edit_user_modal_explains_why_instead_of_offering_the_three_fields`
  cambia su consulta, no su nombre.
- Deriva preexistente, opcional: `identity-provisioning:702` cita la guarda en `identity_adapter.py:243`;
  hoy está en `:666`.
- Re-grepear las citas por número de línea de los cinco specs **después** de fusionar.

## Deuda declarada, fuera de alcance

- ~~Carrera `PATCH` contra promoción (500 por `users_subject_shape`, falla cerrado): `FOR UPDATE` en
  `_SELECT_USER_SQL` del `PATCH` queda para otro cambio (design, Riesgos).~~ Cerrada en la limpieza
  post-4R (RESILIENCE-001, ver `apply-progress.md`).

## Advertencias de escritura que aplican a todo apply

- Finales de línea mezclados **por archivo**: `io.open(..., newline="")`, y `git diff --stat`
  proporcional al cambio.
- Un reemplazo que no matchea se ve igual que uno exitoso: `assert` sobre el match.
- Un grep truncado con `head` se ve igual que uno completo: barrido de verificación después y sin `head`.
