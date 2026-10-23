# Apply progress — `usuarios-invitacion-y-borrado`

Carril **Grande**. Lotes: B1 hecho (1.0-1.8, 9/9); B2a hecho (2.1-2.7, 7/7); B2b hecho (3.0-3.6, 7/7); B3 hecho (4.1-4.5, 5/5); B4 hecho (5.1-5.8, 8/8); gates hechos (6.1-6.4, 4/4); cierre 8.1-8.2 hecho; review 4R (7.1-7.2) hecho por el orquestador con ledger espejo, sin receipt nativo; corrección post-4R (7.3) hecha; mutación final (7.4) hecha; verify (7.5) pendiente.
Mismo contenido que las secciones "Evidencia B1", "Evidencia B2a", "Evidencia B2b", "Evidencia B3", "Evidencia B4" y "Evidencia de gates" de `tasks.md`; Engram `sdd/usuarios-invitacion-y-borrado/apply-progress`.

## B1 — migración, errores, dominio y ciclo de vida (apply, 2026-10-23)

Modo Strict TDD. RED observado por aserción (rc=1) en todos los casos; ningún RED por error de
colección. Integración siempre con `KB_REQUIRE_INTEGRATION=1` y `docker version` = 28.1.1.

| Unidad | Test | RED (rc, motivo por aserción) | GREEN (rc) | Commit |
|---|---|---|---|---|
| 1.0 | — (`alembic heads` = `b7c8d9e0f1a2 (head)`, Docker 28.1.1) | n/a | n/a | — |
| 1.1 | `test_user_invitation_migration_upgrades_and_downgrades_to_b7c8d9e0f1a2` | 1 — `assert {} == {'invitation_…': …}` (forma de columnas vacía) | 0 | `e7430d47` |
| 1.1 | `test_invitation_recent_sends_check_rejects_more_than_five` | 1 — `assert '42703' == '23514'` (columna inexistente, no CHECK) | 0 | `e7430d47` |
| 1.1 | `test_invitation_last_error_check_rejects_a_code_outside_the_closed_set` | 1 — `assert '42703' == '23514'` | 0 | `e7430d47` |
| 1.1 | `test_mobeats_identity_has_no_privilege_on_the_invitation_columns` | 1 — `assert {…3 columnas} <= set()` | 0 | `e7430d47` |
| 1.2 | `test_user_management_error_maps_each_code_to_its_status_and_extensions` (×8) | 1 — `assert 422 == 500` / `409 == 500` / `429 == 500` (sin handler → catch-all) | 0 | `77f7381c` |
| 1.2 | `test_user_management_error_detail_never_contains_ids_or_emails` | 1 — `assert 422 == 500` | 0 | `77f7381c` |
| 1.2 | `test_user_management_error_details_are_fixed_and_distinct_per_code` (extra) | 1 — `assert 1 == 8` (un solo detail genérico) | 0 | `77f7381c` |
| 1.3 | `test_allowed_email_domain_ignores_case_and_rejects_subdomains_and_suffixes` (×15) | 1 — stub `return True`: 10 casos de rechazo fallan `assert True is False` | 0 | `d4e7bae2` |
| 1.3 | `test_post_users_rejects_an_email_outside_the_workspace_domains_with_sorted_domains` | 1 — `assert 500 == 422` (la ruta abrió la sesión) | 0 | `d4e7bae2` |
| 1.3 | `test_post_users_accepts_any_domain_when_the_workspace_domains_are_empty` | **fijación** (ya pasaba: no había chequeo). Mutación M3 (`if not allowed: return False`) → rc=1 `assert 422 == 201`; revertido con `cp`, sha256 `71e3cdc6…` igual antes/después | 0 | `d4e7bae2` |
| 1.3 | `test_post_users_domain_check_runs_before_the_duplicate_check` (integ.) | 1 — `assert 409 == 422` | 0 | `d4e7bae2` |
| 1.4 | `test_delete_users_removes_a_pending_user_with_204` | 1 — `assert 405 == 204` | 0 | `ec7767df` |
| 1.4 | `test_delete_users_on_a_non_pending_user_returns_409_and_keeps_the_row` | 1 — `assert 405 == 409` | 0 | `ec7767df` |
| 1.4 | `test_delete_users_on_self_returns_422` | 1 — `assert 405 == 422` | 0 | `ec7767df` |
| 1.4 | `test_delete_users_rejects_without_permission_unknown_cross_org_and_non_uuid_ids` | 1 — `assert 405 == 403` | 0 | `ec7767df` |
| 1.4 | `test_delete_users_referenced_by_a_foreign_key_returns_409_not_500` | 1 — `assert 405 == 409` | 0 | `ec7767df` |
| 1.4 | `test_delete_users_racing_the_first_login_never_deletes_an_active_user` | 1 — `AssertionError: the DELETE never waited on the row lock; it answered 405` | 0 | `ec7767df` |
| 1.4 | `test_every_destructive_route_declares_its_containment` | 1 — ruta registrada sin fila: el guard falla nombrando `DELETE /users/{user_id} (demand='crear_editar_desactivar_usuarios')` | 0 | `ec7767df` |
| 1.5 | `test_deactivation_body_rejects_non_bool_missing_and_extra_fields` (×4) | 1 — `assert 404 == 500` (control: ruta inexistente) | 0 | `771b72d1` |
| 1.5 | `test_deactivation_of_an_active_user_moves_the_floor_and_returns_401_next` | 1 — `assert 404 == 200` | 0 | `771b72d1` |
| 1.5 | `test_deactivation_of_a_pending_user_leaves_it_inactive` | 1 — `assert 404 == 200` | 0 | `771b72d1` |
| 1.5 | `test_reactivation_returns_pending_without_idp_subject_and_active_with_it` | 1 — `assert 404 == 200` | 0 | `771b72d1` |
| 1.5 | `test_deactivation_to_the_current_state_is_a_noop_without_floor_or_audit` | 1 — `assert 404 == 200`. Su mitad de auditoría se comprobó tras 1.6 con mutación (`if outcome.changed:` → `if True:`) → rc=1 `a no-op MUST NOT emit the audit line`; revertido, sha256 `5b283a9c…` igual | 0 | `771b72d1` |
| 1.5 | `test_deactivation_on_self_returns_422` | 1 — `assert 404 == 422` | 0 | `771b72d1` |
| 1.5 | `test_deactivation_without_permission_returns_403` | 1 — `assert 404 == 403` | 0 | `771b72d1` |
| 1.5 | `test_concurrent_deactivation_of_the_two_last_admins_leaves_one_active` | 1 — stub fake-it: `assert False is True` (`first.changed`) | 0 | `771b72d1` |
| 1.5 | `test_deactivation_and_admin_role_change_take_locks_in_the_same_order` | 1 — `AssertionError: T2 never waited on a lock`. Además M10 (objetivo antes que el conjunto Admin) → rc=1 `DeadlockDetectedError`; revertido, sha256 `e98c651d…` igual | 0 | `771b72d1` |
| 1.6 | `test_user_lifecycle_audit_lines_carry_ids_and_statuses_only` | 1 — `assert 0 == 3` | 0 | `80603e61` |
| 1.6 | `test_rejected_lifecycle_actions_emit_no_audit_line` | 1 — su control final `assert 0 == 1` (una acción efectiva SÍ se audita) | 0 | `80603e61` |
| 1.7 | `test_deactivation_endpoint_returns_401_on_the_next_request_by_id` | **fijación**; RED observado antes de 1.5: `assert 404 == 200` (ruta inexistente) | 0 | `faf2d52c` |
| 1.7 | `test_login_of_a_deactivated_user_with_self_service_on_returns_401_without_a_new_row` | **fijación**; RED antes de 1.5: `assert 404 == 200` | 0 | `faf2d52c` |
| 1.7 | `test_reactivating_a_never_logged_in_user_returns_it_to_pending_and_login_activates_it` | **fijación**; RED antes de 1.5: `assert 404 == 200` | 0 | `faf2d52c` |
| 1.7 | `test_a_token_issued_before_deactivation_stays_rejected_after_reactivation` | **fijación**; RED antes de 1.5: `assert 404 == 200` | 0 | `faf2d52c` |
| 1.7 | `test_login_after_deleting_a_pending_user_self_provisions_without_subject` | **fijación**; RED antes de 1.4: `assert 405 == 204` | 0 | `faf2d52c` |
| 1.7 | `test_login_after_deleting_a_pending_user_without_self_service_returns_401` | **fijación**; RED antes de 1.4: `assert 405 == 204` | 0 | `faf2d52c` |

**Gates del lote (1.8), desde `apps/backend`:** `uv run ruff check .` rc=0 · `uv run ruff format --check .`
rc=0 (527 archivos) · `uv run mypy src` rc=0 (234 archivos) · `uv run lint-imports` rc=0 (3 contratos).
pytest dirigido `--no-cov`, sin pipe: unit (`test_users_router`, `test_email_domain`,
`test_rfc7807_handlers`, `test_destructive_route_authorization`, `test_alembic_single_head`,
`test_claims_are_not_an_authorization_input`, `test_require_dependency`,
`test_require_admin_subject_many`, `test_admin_role_route`, `test_identity_adapter_guards`) **195
passed**, rc=0; integración con `KB_REQUIRE_INTEGRATION=1` (`test_user_invitation_migration` 4,
`test_users_lifecycle` 17, `test_users_admin_role` + `test_users_subject_assignment` 27) **48
passed, 0 skipped**, rc=0; `test_identity_provisioning.py` completo **63 passed** (57 existentes + 6
nuevos; incluye las regresiones `test_deactivating_user_blocks_next_request_without_logout` y
`test_tokens_valid_from_invalidates_older_iat_tokens`), rc=0;
`test_missing_iat_is_rejected_when_tokens_valid_from_is_set` (unit) 1 passed. El grep sin `head` de
`routers.users`/`create_user`/`ListUsersResponse`/`UserManagementItem`/símbolos nuevos en `tests/`
devolvió 5 archivos, todos en el set dirigido.

**Desvíos declarados:** (1) `instance` del problema de `UserManagementError` es la PLANTILLA de la
ruta (`/users/{user_id}`), no el path concreto: el escenario "el detail no filtra ids" prohíbe el id
en CUALQUIER miembro, y el path concreto lo contiene. (2) Un test extra no citado por la spec:
`test_user_management_error_details_are_fixed_and_distinct_per_code`. (3) Tests de control extra
en `test_users_router.py`: `test_post_users_accepts_an_email_of_a_workspace_domain_in_any_case`;
en `test_email_domain.py`: `test_allowed_email_domain_with_no_configured_domain_restricts_nothing`
y `test_sorted_domains_orders_alphabetically`.

## B2a — invitación sin HTTP (apply, 2026-10-23)

Modo Strict TDD. Cada unidad arrancó con stub de firma final, así que todo RED fue un fallo por
aserción (rc=1), nunca un error de colección (rc=2). Solo tests unit: B2a no tiene consumidor HTTP.

| Unidad | Test | RED (rc, motivo por aserción) | GREEN (rc) | Commit |
|---|---|---|---|---|
| 2.1 | `test_invitation_settings_default_to_disabled_and_empty` | 1 — `assert {'invitation_…': '<missing>', …} == {…}` (campos inexistentes) | 0 | `3e4bd1f2` |
| 2.1 | `test_invitation_email_enabled_accepts_a_coherent_configuration` (extra, control positivo) | 1 — `assert None is True` | 0 | `3e4bd1f2` |
| 2.1 | `test_invitation_email_enabled_requires_a_sender_with_at_sign` | 1 — `DID NOT RAISE ValidationError` | 0 | `3e4bd1f2` |
| 2.1 | `test_invitation_email_enabled_requires_a_ses_region` | 1 — `DID NOT RAISE ValidationError` | 0 | `3e4bd1f2` |
| 2.1 | `test_invitation_email_enabled_requires_an_https_frontend_origin` | 1 — `DID NOT RAISE ValidationError` | 0 | `3e4bd1f2` |
| 2.2 | `test_null_invitation_mailer_send_returns_failed_unexpected_without_raising` | 1 — stub devolvía `sent`: `assert SendOutcome(status='sent', …) == SendOutcome(status='failed', error='unexpected')` | 0 | `e7a6290a` |
| 2.2 | `test_fake_invitation_mailer_records_messages_and_returns_the_programmed_outcome` (extra) | **control del doble** (código de test, escrito junto con el doble; no es producción) | 0 | `e7a6290a` |
| 2.3 | `test_invitation_message_has_the_exact_subject_and_body` | 1 — `assert '' == 'Te dieron acceso a la Base de Conocimiento de Tekiio'` | 0 | `53cd27dc` |
| 2.3 | `test_invitation_message_falls_back_to_hola_and_un_administrador` (×4) | 1 — `assert False` (`''.startswith('Hola, Un administrador…')`) | 0 | `53cd27dc` |
| 2.3 | `test_invitation_message_strips_the_names_it_keeps` (extra, triangulación) | 1 — `assert False` | 0 | `53cd27dc` |
| 2.3 | `test_invitation_message_escapes_names_and_link_in_html` | 1 — `assert '&lt;script&gt;alert(1)&lt;/script&gt;' in ''` | 0 | `53cd27dc` |
| 2.3 | `test_invitation_message_html_has_no_remote_resources` | 1 — `assert ''` (guarda anti-vacuidad: un HTML vacío pasaría los tres `not in`) | 0 | `53cd27dc` |
| 2.4 | `test_retry_after_returns_cooldown_within_60_seconds` | 1 — stub "siempre rechaza": `assert (cooldown, 60) == (cooldown, 1)` | 0 | `62c15891` |
| 2.4 | `test_retry_after_allows_a_send_at_exactly_60_seconds` | 1 — stub "siempre rechaza": `assert (cooldown, 60) is None` | 0 | `62c15891` |
| 2.4 | `test_retry_after_returns_daily_limit_at_five_sends_in_24_hours` | 1 — `assert (cooldown, 60) == (daily_limit, 3600)` | 0 | `62c15891` |
| 2.4 | `test_retry_after_reports_the_longer_wait_when_both_limits_apply` (extra) | 1 — `assert (cooldown, 60) == (cooldown, 50)` | 0 | `62c15891` |
| 2.4 | `test_retry_after_forgets_sends_older_than_24_hours` | 1 — `assert (cooldown, 60) is None` (y, con el primer stub, la lista podada `assert (…) == (…)`) | 0 | `62c15891` |
| 2.5 | `test_ses_mailer_sends_the_exact_send_email_kwargs` | 1 — `assert SendOutcome(message_id=None) == SendOutcome(message_id='0100-ses-message-id')` | 0 | `fdd59655` |
| 2.5 | `test_ses_mailer_encodes_a_non_ascii_sender_name` (extra, triangulación del From) | 1 — `assert 0 == 1` (ninguna llamada a `send_email`) | 0 | `fdd59655` |
| 2.5 | `test_ses_mailer_omits_configuration_set_name_when_empty` | 1 — `assert 0 == 1` | 0 | `fdd59655` |
| 2.5 | `test_ses_mailer_maps_each_aws_error_to_its_closed_code` (×12) | 1 — `assert SendOutcome(status='sent') == SendOutcome(status='failed', error=…)` en los 12 | 0 | `fdd59655` |
| 2.5 | `test_ses_mailer_maps_an_unexpected_exception_to_failed_unexpected` | 1 — `assert SendOutcome(status='sent') == …unexpected` | 0 | `fdd59655` |
| 2.5 | `test_ses_mailer_total_ceiling_returns_timeout` | 1 — `assert SendOutcome(status='sent') == …timeout` | 0 | `fdd59655` |
| 2.6 | `test_get_invitation_mailer_returns_the_disabled_mailer_when_the_flag_is_off` | 1 — stub con selección invertida (M30): `assert False` (`isinstance(…, NullInvitationMailer)`) | 0 | `49ce16da` |
| 2.6 | `test_get_invitation_mailer_returns_the_ses_mailer_when_the_flag_is_on` | 1 — ídem: `assert False` (`isinstance(…, SesInvitationMailer)`) | 0 | `49ce16da` |

**Gates del lote (2.7), desde `apps/backend`, después de cada unidad y al final:** `uv run ruff check .`
rc=0 · `uv run ruff format --check .` rc=0 (539 archivos) · `uv run mypy src` rc=0 (240 archivos) ·
`uv run lint-imports` rc=0 (3 contratos KEPT; `aioboto3`/`botocore` solo en
`infrastructure/adapters/email/`). pytest dirigido `--no-cov`, sin pipe: los 5 archivos nuevos +
todos los `test_settings_*` + `test_s3_adapter` + `test_users_router` + `test_rfc7807_handlers` +
`test_email_domain` → **243 passed**, rc=0. Guardas que recorren `src/` (`rglob`): 8 archivos, **164
passed**, rc=0.

**Desvíos y contradicciones declarados:**
1. `tests/unit/test_s3_adapter.py::test_boto_not_imported_outside_adapter` (guarda AST existente)
   falló al aparecer `ses_invitation_mailer.py`: lista los directorios donde se permite el SDK de AWS.
   Se agregó `infrastructure/adapters/email` con comentario (commit `fdd59655`). El design ubica el
   adapter ahí, así que es la decisión deliberada que el comentario de la guarda pide, no un
   relajamiento; tasks.md no la preveía.
2. `retry_after(...)` devuelve `tuple[UserManagementErrorCode, int] | None`: `None` = permitido (el
   design dice solo `-> (code, seconds)`). Si los dos límites rechazan, gana la espera MÁS LARGA
   (empate → `invitation_daily_limit`): reintentar tras la corta volvería a dar 429. Se agregó
   `sends_after_claim(now, recent_sends)` (pura): el escenario "un envío de hace más de 24 h deja de
   contar" afirma la lista que deja el reclamo, y sin ella el mutante `24 hours → 24 minutes` no
   tenía cómo morir en unit.
3. `SendOutcome` tiene dos constructores de conveniencia (`SendOutcome.sent(id)`,
   `SendOutcome.failed(code)`); los campos son los del design.
4. El test de `NullInvitationMailer` vive en `test_invitation_mailer_composition.py` (tasks.md no le
   asignaba archivo; es uno de los cinco del lote).
5. El seam de test del adapter SES es `aioboto3.Session` del módulo (monkeypatch), no un parámetro de
   fábrica: así corre el camino real (`"sesv2"`, `region_name`, `config`). El techo es inyectable
   (`total_timeout_seconds`, default `SES_TOTAL_TIMEOUT_SECONDS = 8.0`).
6. El log de fallo del adapter lleva `error`, `aws_code` y el NOMBRE de la clase de la excepción
   (sin `str(exc)` ni `exc_info`); el de éxito lleva solo `message_id` — el adapter no conoce el
   `user_id`, que va en la línea `invitation_sent` de auditoría (B2b).
7. Tests extra no citados por la spec: `test_invitation_email_enabled_accepts_a_coherent_configuration`,
   `test_fake_invitation_mailer_records_messages_and_returns_the_programmed_outcome`,
   `test_invitation_message_strips_the_names_it_keeps`,
   `test_retry_after_reports_the_longer_wait_when_both_limits_apply`,
   `test_ses_mailer_encodes_a_non_ascii_sender_name`.

## B2b — invitación por HTTP (3.0-3.6, 7/7 hechas)

Commits: `37dc660e`, `5029b728`, `fa6290b8`, `88a9d55b`, `5aeaaf32`.

#### Evidencia B2b (apply, 2026-10-23)

Modo Strict TDD. Todo RED fue un fallo por aserción (rc=1), nunca error de colección. Integración
siempre con `KB_REQUIRE_INTEGRATION=1` (0 skipped) y `docker version` = 28.1.1. El reloj de la app
(`invitation_throttle._app_clock`) está congelado en 2027 en `test_users_invitation.py`, así que un
instante tomado de `now()` de Postgres se notaría.

| Unidad | Test | RED (rc, motivo por aserción) | GREEN (rc) | Commit |
|---|---|---|---|---|
| 3.0 | — (`docker version` = 28.1.1; árbol limpio en `00371470`) | n/a | n/a | — |
| 3.1 | `test_get_users_reports_invitations_enabled_from_the_flag` (×2) | 1 — `assert '<missing>' is False` / `is True` | 0 | `37dc660e` |
| 3.1 | `test_get_users_exposes_invitation_state_only_for_pending_users` (integ.) | 1 — `assert False` (`isinstance(invitation, dict)`, clave ausente) | 0 | `37dc660e` |
| 3.1 | `test_reactivation_returns_pending_without_idp_subject_and_active_with_it` (aserción nueva: un ex-`pending` reactivado lleva `invitation`) | 1 — `assert '<missing>' == {'last_error': None, …}` | 0 | `37dc660e` |
| 3.1 | `_LISTING_KEYS` += `invitation` en `test_deactivation_of_an_active_user_moves_the_floor_and_returns_401_next` y `test_put_admin_role_promote_clears_level_and_subarea_and_returns_the_listing_shape` | 1 — `assert {…'subject'} == {…'subject', 'invitation'}` | 0 | `37dc660e` |
| 3.1 | Regresión: `test_get_users_management_returns_subject_and_status`, `test_get_users_management_without_permission_returns_403` | verdes sin cambios | 0 | `37dc660e` |
| 3.2 | `test_post_users_with_the_flag_off_reports_disabled_and_never_sends` | 1 — `assert None == {'status': 'disabled'}` | 0 | `5029b728` |
| 3.2 | `test_post_users_response_carries_the_invitation_status` | 1 — `assert {…5 claves} == {…, 'invitation'}` | 0 | `5029b728` |
| 3.2 | `test_post_users_a_database_error_recording_the_failure_still_returns_201` (extra: escenario sin test nombrado de la spec) | 1 — `assert None == {'status': 'failed'}` | 0 | `5029b728` |
| 3.2 | `test_post_users_with_a_failing_mailer_still_returns_201_with_invitation_failed` (integ.) | 1 — `assert None == {'status': 'failed'}` | 0 | `5029b728` |
| 3.2 | `test_post_users_with_an_accepting_mailer_returns_201_sent_to_the_row_email` (integ.) | 1 — `assert None == {'status': 'sent'}` | 0 | `5029b728` |
| 3.2 | `test_post_users_sends_only_after_the_row_is_committed` (integ.) | 1 — `control: the mailer MUST have been called once` (`assert 0 == 1`) | 0 | `5029b728` |
| 3.2 | `test_a_stale_send_result_does_not_overwrite_a_later_claim` (integ.) | 1 — `assert None == {'status': 'failed'}` | 0 | `5029b728` |
| 3.3 | `test_resend_invitation_with_the_flag_off_returns_409_and_claims_nothing` | 1 — `assert 404 == 409` (ruta inexistente) | 0 | `fa6290b8` |
| 3.3 | `test_resend_invitation_without_permission_or_cross_org_sends_nothing` | 1 — `assert 404 == 403` | 0 | `fa6290b8` |
| 3.3 | `test_resend_invitation_sends_to_the_email_of_the_row` | 1 — `assert 404 == 200` | 0 | `fa6290b8` |
| 3.3 | `test_resend_invitation_ignores_any_recipient_in_the_request` | 1 — `assert 404 == 200` | 0 | `fa6290b8` |
| 3.3 | `test_resend_invitation_to_a_non_pending_user_returns_409_and_sends_nothing` | 1 — `assert 404 == 409` | 0 | `fa6290b8` |
| 3.3 | `test_resend_invitation_outside_the_workspace_domains_returns_422_and_keeps_the_row` | 1 — `assert 404 == 422` | 0 | `fa6290b8` |
| 3.3 | `test_resend_invitation_failure_exposes_only_the_closed_code` | 1 — `assert 404 == 200` | 0 | `fa6290b8` |
| 3.4 | `test_second_resend_within_60_seconds_returns_429_cooldown` | 1 — reclamo incondicional de 3.3: `assert 200 == 429` | 0 | `88a9d55b` |
| 3.4 | `test_sixth_send_within_24_hours_counting_the_signup_and_failures_returns_429` | 1 — `assert 500 == 429` (el 6.º envío violaba `users_invitation_recent_sends_max_check`) | 0 | `88a9d55b` |
| 3.4 | `test_two_concurrent_resends_claim_exactly_once` (dos sesiones; T1 retiene el lock) | 1 — `part 1: assert 200 == 429` | 0 | `88a9d55b` |
| 3.5 | `test_invitation_sent_audit_line_carries_ids_and_outcome_only` (integ.) | 1 — `assert 0 == 1` (ninguna línea `invitation_sent`). **Nota**: el primer RED se observó con la captura configurada en el fixture (ciega por el cambio de stream de capsys); se corrigió el arnés y el RED se re-observó válido quitando solo la llamada a `log_invitation_sent` (sha256 `a8ad07828bc9…` igual antes/después, restaurado con `cp`) | 0 | `5aeaaf32` |
| 3.5 | `test_invitation_logs_never_contain_the_email_on_the_real_root_logger` (unit) | 1 — control positivo `assert 0 == 2` (faltaban las dos líneas `invitation_sent`; el WARNING del adapter SÍ se vio) | 0 | `5aeaaf32` |

**Gates del lote (3.6), desde `apps/backend`:** `uv run ruff check .` rc=0 · `uv run ruff format --check .`
rc=0 (542 archivos) · `uv run mypy src` rc=0 (241 archivos) · `uv run lint-imports` rc=0 (3 KEPT).
pytest `--no-cov`, sin pipe, un archivo de integración por comando: unit (`test_users_router`,
`test_invitation_logging_pii`, `test_destructive_route_authorization`,
`test_invitation_mailer_composition`, `test_invitation_throttle`, `test_invitation_message`,
`test_ses_invitation_mailer`, `test_rfc7807_handlers`, `test_admin_role_route`,
`test_require_dependency`, `test_claims_are_not_an_authorization_input`,
`services/test_admin_role_audit`) **199 passed**, rc=0; integración `test_users_invitation` **16
passed**, `test_users_lifecycle` **17 passed**, `test_users_admin_role` **21 passed**,
`test_users_subject_assignment` **6 passed**, 0 skipped, rc=0 cada uno; guardas `rglob` (10
archivos) **224 passed**, rc=0. Grep sin `head` en `tests/` de
`create_user|CreateUserResponse|UserManagementItem|ListUsersResponse|user_lifecycle_audit|invitation_throttle|user_invitations|get_invitation_mailer|routers.users`:
7 archivos, todos en el set dirigido.

**Desvíos y contradicciones declarados:**
1. `invitation` vive en `UserManagementItem` (no un modelo nuevo `UserManagementRow`, que es el nombre
   del tipo del FRONTEND): toda ruta que responde "la misma forma que `GET /users`" (`PATCH /users/{id}`,
   `PUT …/admin`, `PUT …/deactivation`) lo lleva, calculado desde las mismas columnas; un ex-`pending`
   reactivado vuelve con su estado de invitación. Por eso `_LISTING_KEYS` de dos tests de B1 suma
   `invitation`.
2. `invitations_enabled` = `mailer.enabled` del mailer compuesto (el flag EFECTIVO), no el setting
   crudo: es lo que decide si el alta envía. El test unit lo fija con el doble por `dependency_overrides`.
3. Reloj: `invitation_throttle._app_clock` + `invitation_now()` + `sends_in_window(now, sends)` (nuevos,
   en el módulo de B2a). Un único `now` por request: lo usan el reclamo, el `retry_after` y
   `sends_last_24h`.
4. Orquestación en `api/user_invitations.py`: `ClaimedInvitation`, `claim_resend(conn, *, target_id,
   now, allowed_domains)` (lock → 404 → 409 → 422 → reclamo D4 → 429 con `retry_after` sobre la fila
   bloqueada), `actor_display_name`, `send_claimed_invitation(...)` (envío → registro guardado → línea
   de auditoría). Si el reclamo rechaza y `retry_after` dijera "permitido" (inalcanzable mientras SQL y
   función coincidan) responde 429 `invitation_cooldown` con 60 s (fail-closed).
5. El alta reclama en el `INSERT` (`CAST(:claimed_at AS timestamptz)`, `CAST(:recent_sends AS
   timestamptz[])`); con el flag apagado van `NULL` y `{}`. El nombre del actor solo se lee si el
   mailer está habilitado.
6. Un error de base al registrar el fallo se loguea en `mobeats_kb.invitations` como
   `invitation_failure_not_recorded: target_id error exception=<clase>`, nunca `str(exc)` (un error de
   CHECK de Postgres trae la fila con el email).
7. `log_invitation_sent` vive en `application/services/user_lifecycle_audit.py` (design D5); es también
   el log de éxito "user_id + MessageId" que pide la spec.
8. `ResendInvitationResponse = {status: "sent"|"failed", error: <código cerrado>|null}` (la clave
   `error` siempre presente, `null` si `sent`). `CreateUserResponse.invitation = {status}`.
9. Test extra: `test_post_users_a_database_error_recording_the_failure_still_returns_201`.
10. `test_two_concurrent_resends_claim_exactly_once` tiene dos partes: intercalado forzado (T1 =
    `claim_resend` real con el lock tomado, el segundo reenvío por HTTP espera en el lock → 429) y dos
    requests simultáneos reales (→ exactamente un 200, un 429, un mensaje).

**Para B4 (contrato fijado):** `GET /users` → `users[].invitation: {last_sent_at: ISO-8601 | null,
sends_last_24h: int, last_error: "timeout"|"rejected"|"throttled"|"unavailable"|"unexpected" | null} |
null` y `invitations_enabled: bool`; `POST /users` 201 → `invitation: {status: "sent"|"failed"|"disabled"}`;
`POST /users/{id}/invitation` sin cuerpo → 200 `{status, error}`; errores `invitations_disabled` (409),
`user_not_pending` (409), `email_domain_not_allowed` (422, `allowed_domains`), `invitation_cooldown` /
`invitation_daily_limit` (429, `retry_after_seconds` + header `Retry-After`), 403 sin permiso, 404 sin
`code`. `PATCH`/`PUT …/admin`/`PUT …/deactivation` también devuelven `invitation`.
**Para B3:** ningún setting nuevo en B2b (siguen los 5 de B2a).

## B3 — infra inerte y runbook (4.1-4.5, 5/5 hechas)

#### Evidencia B3 (apply, 2026-10-23)

Modo Strict TDD. Todo RED fue un fallo por aserción (rc=1), nunca error de colección. Tests
textuales (molde `test_drive_chart_wiring.py`): leen el `.tf`/yaml real, con los comentarios `#`
cortados para no confundir una mención con una concesión. Baseline previo (safety net) de los
tests de chart/config existentes: 76 passed.

| Unidad | Test | RED (rc, motivo por aserción) | GREEN (rc) | Commit |
|---|---|---|---|---|
| 4.1 | `test_iam_ses_statement_exists_only_when_the_identity_arn_is_set` | 1 — `no se encontro 'variable "ses_identity_arn" {'` (`assert -1 != -1`) | 0 | `43541f46` |
| 4.1 | `test_iam_ses_statement_is_conditioned_on_the_from_address` | 1 — `no se encontro 'dynamic "statement" {'` (`assert -1 != -1`). Primer GREEN dio rc=1 por un defecto del TEST (el regex de acciones levantaba la clave de condición `ses:FromAddress`); se acotó a la lista `actions = [...]` | 0 | `43541f46` |
| 4.2 | `test_dev_tfvars_ships_the_ses_variables_empty` (también exige que el root declare las 3 y las pase al módulo `iam`) | 1 — `ses_identity_arn MUST embarcarse vacia en dev.tfvars: []` | 0 | `701be8a4` |
| 4.3 | `test_invitation_settings_are_wired_in_the_app_configmap` (×5, parametrizado) | 1 — `INVITATION_… MUST estar cableada exactamente una vez: []` (`assert 0 == 1`) | 0 | `0817037c` |
| 4.3 | `test_no_invitation_setting_travels_by_secret` | **fijación** (verde antes del cambio: ninguna está en el Secret). Se comprobó que puede fallar agregando `SES_REGION: "us-east-1"` a `secrets.yaml` → rc=1 `assert ['SES_REGION'] == []`; restaurado con `cp`, sha256 `52f40b0a205df162` igual antes/después | 0 | `0817037c` |
| 4.3 | `test_every_invitation_setting_of_settings_py_is_wired_in_the_chart` | 1 — `… NO cableados en el chart: ['INVITATION_EMAIL_ENABLED', …, 'SES_REGION']` | 0 | `0817037c` |
| 4.3 | `test_invitation_settings_ship_disabled_in_values_and_values_dev` (×2: `values.yaml`, `values-dev.yaml`) | 1 — `assert '<missing>' is False` | 0 | `0817037c` |
| 4.3 | Regresión: `test_drive_chart_wiring.py`, `test_values_dev_observability.py`, `test_query_tuning.py`, `test_drive_port.py` | verdes sin cambios | 0 | `0817037c` |
| 4.4 | Runbook `docs/setup/invitaciones-ses-runbook.md` + entrada en `docs/setup/README.md` | n/a (docs) | n/a | `63bb4c2c` |

**Gates del lote (4.5):**
- `terraform` v1.15.6 (CI usa `hashicorp/terraform:1.15`), verbatim de `.gitlab/ci/infra.yml` con
  `TF_ROOT=infra/terraform`: `fmt -recursive -check` rc=0 · `init -backend=false -input=false` rc=0
  (providers ya en `.terraform/`; `.terraform.lock.hcl` sin cambios) · `validate` rc=0, "Success! The
  configuration is valid", con 2 warnings PREEXISTENTES de deprecación (`data.aws_region.current.name`)
  dentro del módulo de terceros `module.data.module.s3_raw`, ajenos al cambio.
- `helm` v4.2.0: `helm template charts/mobeats-kb -f charts/mobeats-kb/values-dev.yaml` rc=0 y sin
  `-f` rc=0; en los dos, dentro del ConfigMap `mobeats-kb-app-config`:
  `INVITATION_EMAIL_ENABLED: "false"`, `INVITATION_SENDER: ""`, `INVITATION_SENDER_NAME: ""`,
  `SES_REGION: ""`, `SES_CONFIGURATION_SET: ""`.
- pytest `--no-cov` dirigido (desde `apps/backend`): `test_iam_ses_wiring`, `test_invitation_chart_wiring`,
  `test_drive_chart_wiring`, `test_values_dev_observability`, `test_query_tuning`, `test_drive_port`,
  `test_reset_dev_guards`, `observability/test_logging_bootstrap`, `test_settings_invitation_email`
  **93 passed**, rc=0. Integración (lee `modules/iam/main.tf`): `test_reset_dev_wipe.py -k "reset_iam_policy_allows
  or grants_no_opensearch_verb"` con `KB_REQUIRE_INTEGRATION=1`, Docker 28.1.1: **2 passed**, rc=0.
  Grep sin `head` en `apps/backend/tests` de `configmaps.yaml|values-dev.yaml|modules/iam|dev.tfvars`:
  todos los archivos que los leen están en el set (el de `test_bootstrap_admin_cli.py` es un comentario).
- `uv run ruff check .` rc=0 · `uv run ruff format --check .` 544 archivos ya formateados ·
  `python scripts/check-spec-citations.py` rc=0 (2169 citas, 27 no resueltas, "ninguna cita nueva sin
  resolver") · `task ci:validate` rc=0.

**Desvíos y contradicciones declarados:**
1. `explore.md` §hallazgo 4 dice que el frontend de dev está detrás de un filtro por IP; hoy
   `values-dev.yaml` tiene `albInboundCidrs: "0.0.0.0/0"` (sin filtro). El runbook lo documenta como
   advertencia condicional ("si se restringe…"), no como estado actual.
2. El output `ses_send_enabled` del módulo NO se re-exporta en el root (el design no lo pide): no
   aparece en el `terraform output` de `apply:dev`. El runbook lo dice.
3. `test_dev_tfvars_ships_the_ses_variables_empty` también fija el pasaje root → módulo y las
   variables del root (`default = ""`): sin eso, un valor en `dev.tfvars` se vería configurado y no
   concedería nada.
4. `test_invitation_settings_are_wired_in_the_app_configmap` exige además que `INVITATION_EMAIL_ENABLED`
   NO lleve `default` en el template (SCOPED-001: `false | default true` no se podría apagar).
5. Riesgos SIN verificar contra AWS, anotados en "Limitaciones conocidas" del runbook: (a) en sandbox,
   SES podría evaluar también el permiso sobre la identidad del DESTINATARIO, que el statement no
   cubre; (b) el backend manda `FromEmailAddress` como `"Nombre" <dirección>` y la condición compara
   `ses:FromAddress` con la dirección sola. El paso de verificación del runbook distingue los dos
   (`AccessDeniedException` + ARN del destinatario; o aislar con `invitationSenderName: ""`).
6. Reloader no está instalado y el chart no tiene checksum del ConfigMap: un cambio solo de values no
   reinicia los pods. El runbook pide confirmar el reinicio tras `deploy:dev`.

**Para B4:** B3 no cambia ningún contrato HTTP; el de B2b sigue vigente. Con el flag apagado (estado
embarcado), `GET /users` responde `invitations_enabled = false`.

## B4 — frontend (5.1-5.8, 8/8 hechas)

Commits: `0861970f`, `a68b9235`, `d79b71dc`, `573b15c8`, `55796be6`, `63590490`, `13a10898`.

#### Evidencia B4 (apply, 2026-10-23)

Modo Strict TDD. vitest desde `apps/frontend` con cwd `C:/` en mayúscula y `--maxWorkers=3`; cada
corrida contó archivos que reportaron tests. Todo RED fue un fallo dentro del test (aserción o
`TestingLibraryElementError` por elemento ausente, rc=1), nunca un error de colección: cada unidad
arrancó con stub de firma final cuando el módulo no existía. Safety net previo: 11 archivos de
usuarios, 193 passed y **2 fallos preexistentes** en `usersWireContract.test.ts`
(`UserManagementItem`/`CreateUserResponse`: el backend de B2b ya emitía `invitation` y
`types/api.ts` no) — eran el RED de 5.1.

| Unidad | Test | RED (rc, motivo) | GREEN (rc) | Commit |
|---|---|---|---|---|
| 5.1 | `test_user_action_error_maps_each_code_to_its_copy` | 1 — stub: `expected [] to deeply equal [ 'email_domain_not_allowed', …(7) ]` | 0 | `0861970f` |
| 5.1 | `test_user_action_error_joins_allowed_domains_with_o` | 1 — stub: `expected '' to be 'tekiio.com'` | 0 | `0861970f` |
| 5.1 | `test_wire_contract_field_names_match` (filas existentes `UserManagementItem`, `CreateUserResponse`) | 1 — preexistente: `expected [ …(2) ] to deeply equal [ …(3) ]` (falta `invitation`) | 0 | `0861970f` |
| 5.1 | `test_wire_contract_field_names_match` (5 filas nuevas, extra: `InvitationState`, `ListUsersResponse`, `CreateUserInvitation`, `ResendInvitationResponse`, `DeactivationRequest`) | 1 — contra `types/api.ts` de HEAD (restaurado con `cp`, sha256 `eb82ff5ff1ec84c3` igual antes/después): `no se encontró export interface …` / `expected [ 'users' ] to deeply equal [ 'invitations_enabled', 'users' ]` | 0 | `0861970f` |
| 5.2 | `test_use_delete_user_deletes_the_user_route_and_only_invalidates_users` | 1 — stub sin API: `expected "vi.fn()" to be called 1 times, but got 0 times` | 0 | `a68b9235` |
| 5.2 | `test_use_set_user_deactivation_puts_the_deactivation_route_and_only_invalidates_users` | 1 — stub: `expected 1st "vi.fn()" call … called only 0 times` | 0 | `a68b9235` |
| 5.2 | `test_use_resend_invitation_posts_the_invitation_route_and_only_invalidates_users` | 1 — stub: `expected "vi.fn()" to be called 1 times, but got 0 times` | 0 | `a68b9235` |
| 5.3 | `test_new_user_modal_success_text_follows_the_invitation_status` | 1 — `sent: expected 'Usuario creado. Todavía no enviamos i…' to be 'Usuario creado. Le enviamos una invit…'` (la fila `disabled` pasó: confirma que la aserción exacta coincide con la copia vigente) | 0 | `d79b71dc` |
| 5.3 | `test_new_user_modal_shows_the_domain_rejection_built_from_allowed_domains` | 1 — `toHaveTextContent`: alerta sin la copia de dominio | 0 | `d79b71dc` |
| 5.3 | `test_users_page_new_user_modal_shows_the_invitation_status_the_creation_reports` (extra, costura página→modal) | 1 — `toHaveTextContent` vacío | 0 | `d79b71dc` |
| 5.3 | `test_users_page_new_user_modal_relays_the_domain_rejection_by_its_code` (extra) | 1 — `toHaveTextContent` vacío (la página aplanaba el 422 a la copia genérica) | 0 | `d79b71dc` |
| 5.3 | Regresión: los 8 tests existentes que nombra la tarea | verdes sin cambios | 0 | `d79b71dc` |
| 5.4 | `test_edit_user_modal_offers_lifecycle_actions_by_status` | 1 — `expected [] to deeply equal [ 'Reenviar invitación', …(2) ]` | 0 | `573b15c8` |
| 5.4 | `test_edit_user_modal_hides_deactivate_for_self_with_a_note` | 1 — `Unable to find an element with the text: No podés desactivar tu propio usuario.` | 0 | `573b15c8` |
| 5.4 | `test_edit_user_modal_delete_confirmation_warns_and_cancel_does_not_call` | 1 — `Unable to find … role "button" and name "Eliminar usuario"` | 0 | `573b15c8` |
| 5.4 | `test_edit_user_modal_deactivate_confirmation_calls_once_with_deactivated_true` | 1 — `Unable to find … "Desactivar usuario"` | 0 | `573b15c8` |
| 5.4 | `test_edit_user_modal_reactivate_calls_once_with_deactivated_false` | 1 — `Unable to find … "Reactivar usuario"` | 0 | `573b15c8` |
| 5.4 | `test_edit_user_modal_delete_confirm_calls_once_and_closes` (extra) | 1 — `Unable to find … "Eliminar usuario"` | 0 | `573b15c8` |
| 5.4 | `test_edit_user_modal_rejected_deactivation_shows_the_copy_of_its_code_and_stays_open` (extra) | 1 — `Unable to find … "Desactivar usuario"` | 0 | `573b15c8` |
| 5.5 | `test_edit_user_modal_hides_resend_invitation_when_invitations_are_disabled` | 1 — `expect(element).not.toBeInTheDocument()` (5.4 dibujaba Reenviar para todo `pending`) | 0 | `55796be6` |
| 5.5 | `test_edit_user_modal_resend_shows_the_sent_or_failed_result_inline` | 1 — `sent: expected "vi.fn()" to be called 1 times, but got 0 times` | 0 | `55796be6` |
| 5.5 | `test_edit_user_modal_resend_429_shows_the_copy_of_its_code` | 1 — `Unable to find role="alert"` | 0 | `55796be6` |
| 5.5 | `test_edit_user_modal_late_action_result_after_close_does_not_touch_the_reopened_modal` (eliminar, desactivar, reenviar y cambio de tipo; resolución y rechazo) | 1 — `delete/resolve: expected "vi.fn()" to not be called at all, but actually been called 1 times` (el `mountedRef` dejaba que un "Eliminar" viejo cerrara el modal reabierto) | 0 | `55796be6` |
| 5.5 | Regresión: cambio de tipo y autodegradación (incl. `test_edit_user_modal_role_change_resolving_after_unmount_touches_nothing`) | verdes sin cambios | 0 | `55796be6` |
| 5.6 | `test_user_table_row_shows_the_invitation_state_under_the_status_pill_only_for_pending` | 1 — `Unable to find an element by: [data-testid="user-table-row-invitation"]` | 0 | `63590490` |
| 5.6 | `test_filter_users_by_search_ignores_the_invitation_line` | 1 — control anti-vacuidad contra stub: `expected null to be 'Invitación no enviada'`. Su parte de filtro es **fijación** (el buscador ya leía celdas explícitas); comprobado que puede fallar con la mutación "agregar `invitationLineText(user)` a las celdas del buscador" → rc=1 `expected [ { id: 'pedro', … } ] to deeply equal []` (un primer intento con `require` murió por resolución de módulo y se descartó como evidencia); revertido con `cp`, sha256 `37b6703249e6f673` igual antes/después | 0 | `63590490` |
| 5.6 | `test_users_page_delete_closes_the_modal_without_refetching_the_deleted_id` (hook REAL contra `apiClient` mockeado) | 1 — `expected "vi.fn()" to be called 1 times, but got 0 times` | 0 | `63590490` |
| 5.6 | `test_users_page_wires_deactivation_through_use_set_user_deactivation` (extra) | 1 — `expected "vi.fn()" to be called 1 times, but got 0 times` | 0 | `63590490` |
| 5.6 | `test_users_page_offers_resend_only_with_invitations_enabled_and_shows_its_result` (extra) | 1 — `Unable to find … "Reenviar invitación"` | 0 | `63590490` |
| 5.6 | `test_use_users_maps_no_field_the_wire_response_does_not_carry` (aprobación actualizada: + `invitation`) y `test_use_users_fetches_get_users_and_maps_the_subject_verbatim` | 1 — `expected [ …(2) ] to deeply equal [ …(3) ]` / `[ { id: 'u-1', …(4) } ] to deeply equal [ { …(5) } ]` | 0 | `63590490` |
| 5.6 | `test_use_users_maps_the_invitation_state_verbatim` (extra) | 1 — `expected undefined to deeply equal { …(3) }` | 0 | `63590490` |
| 5.6 | `test_use_invitations_enabled_reads_the_flag_from_the_same_listing` (extra) | 1 — stub: `true: expected false to be true` | 0 | `63590490` |
| 5.7 | Retiro D10: `DeactivateUserModal.tsx` y su test borrados | n/a (borrado). Barrido DESPUÉS del borrado, sin truncar: 0 en `apps/`, 0 en `openspec/specs/` | tsc 0 | `13a10898` |

**Gates del lote (5.8), desde `apps/frontend`:** `npm run lint` rc=0 ("No ESLint warnings or errors") ·
`npm run typecheck` rc=0 · `npm run typecheck:e2e` rc=0. vitest dirigido `--maxWorkers=3`, 37
archivos (todos los de usuarios, los 7 hooks de `/users`, `ShareConversationModal`, `FormModalShell`,
los dos modales hermanos y las guardas `token-ledger`, `text-field`, `token-contrast`,
`no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`, `native-control-themed-background`,
`no-hardcoded-colors`, `admin-screens-subject-gate`): **37/37 archivos reportaron tests, 425 passed**,
rc=0. E2E: `grep` de `Usuarios|NewUserModal|EditUserModal` en `tests/e2e` = 0 → ningún spec e2e
afectado, no se corrió. Desde la raíz: `python scripts/check-spec-citations.py` rc=0 (2169 citas, 27
no resueltas, "ninguna cita nueva sin resolver") · `task ci:validate` rc=0. Los 27 títulos vitest del
delta `frontend-app-shell` resuelven contra el código (0 faltantes; patrón con `it`/`it.each`/`test`).
Grep de `mountedRef` en `openspec/specs/`: 0 (insumo para 8.2).

**Desvíos y contradicciones declarados:**
1. `invitations_enabled` se lee con un hook nuevo `useInvitationsEnabled()` en `lib/api/useUsers.ts`:
   comparte clave `["users"]` y `queryFn` con `useUsers` y difiere sólo en el `select` (un request,
   una caché). `useUsers()` conserva su forma pública (`UserRecord[]`), así que ningún consumidor
   cambió. Ni tasks.md ni el design nombraban el mecanismo.
2. `UserRecord.invitation` es **obligatorio** (espejo del cable): obligó a sumar `invitation: null` a
   los fixtures de 7 archivos de test (incluidos `UsersTable`, `UsersTableSection`, `usersSort`,
   `userSubject`, que no estaban en la lista de la tarea) — sólo datos, ninguna aserción tocada.
   Además, en 5.1, el `invitation` obligatorio del cable sumó el campo a fixtures de 4 tests de hooks.
3. `userActionErrorCopy` devuelve `null` para un `email_domain_not_allowed` sin `allowed_domains`
   utilizable (la spec no da copia para ese caso): cae en el criterio genérico.
4. Criterio genérico de las acciones nuevas (spec: "el mismo que la asignación de Área y Nivel"): la
   página relaya TAL CUAL un rechazo con `code` conocido (el modal lo explica) y, si no, mapea por
   status: 403 "No tenés permisos para gestionar usuarios.", 404 "Este usuario ya no existe.
   Actualizá la lista.", resto "No se pudo {eliminar el usuario|desactivar al usuario|reactivar al
   usuario|reenviar la invitación}. Intentá de nuevo." Copias nuevas no listadas en la spec.
5. Copias de la vista de confirmación no fijadas por la spec: títulos "Eliminar usuario" /
   "Desactivar usuario" / "Reactivar usuario", la línea `{nombre} · {email}` (la que ya usa el cambio
   de tipo) y el botón "Confirmar" ("Confirmando..." en curso), heredado de `DeactivateUserModal`.
   Reactivar en verde (`bg-success`); Eliminar/Desactivar en `bg-destructive`.
6. El default de `onResendInvitation` (montaje sin página) resuelve `failed`, no `sent`: un mock
   que no envía no afirma que envió.
7. En `sent` el modal de alta muestra la URL en una línea propia (la copia de `sent` no tiene
   `{link}` y la spec exige la URL visible en los tres estados).
8. El rechazo del reenvío se muestra en la alerta común del modal (`role="alert"`), y el resultado
   `sent`/`failed` inline bajo el botón (`role="status"`).
9. `test_users_page_delete_closes_the_modal_without_refetching_the_deleted_id` corre el
   `useDeleteUser` REAL contra `apiClient` mockeado (por eso `users-page.test.tsx` mockea
   `@/lib/api/client` conservando el resto del módulo). `eslint` directo sobre ese archivo marca
   `no-restricted-imports` igual que el precedente `areas-pages.test.tsx`; `npm run lint` no cubre
   `tests/` y da 0.
10. Tests extra no citados por la spec: `test_wire_contract_field_names_match` ×5 filas nuevas,
    `test_edit_user_modal_delete_confirm_calls_once_and_closes`,
    `test_edit_user_modal_rejected_deactivation_shows_the_copy_of_its_code_and_stays_open`,
    `test_users_page_new_user_modal_shows_the_invitation_status_the_creation_reports`,
    `test_users_page_new_user_modal_relays_the_domain_rejection_by_its_code`,
    `test_users_page_wires_deactivation_through_use_set_user_deactivation`,
    `test_users_page_offers_resend_only_with_invitations_enabled_and_shows_its_result`,
    `test_use_users_maps_the_invitation_state_verbatim`,
    `test_use_invitations_enabled_reads_the_flag_from_the_same_listing`.
11. Gotcha de entorno: `grep` de Git Bash reporta 0 `\r` en archivos CRLF (los finales de línea se
    verificaron con Python en modo binario; 12 archivos tocados son CRLF y se preservaron).

**Para gates (fase 6):** M35-M38 quedan para la mutación final (7.4). Los símbolos de M35 son los
cuatro handlers con `attemptRef` de `EditUserModal` (`handleConfirmLifecycle` cubre eliminar y
desactivar/reactivar; `handleResendInvitation`; `handleConfirmRoleChange`; `handleSubmit`); M36 es la
condición `isPendingUser && invitationsEnabled`; M38 es `userActionErrorCopy`.

## Gates y cierre (6.1-6.4, 8.1-8.2, 6/6 hechas)

#### Evidencia de gates (fase 6, 2026-10-23, sobre `a78c49cc`)

**6.1 Estáticos** (verbatim de `.gitlab/ci/lint.yml` e `infra.yml`), todos rc=0:

| Gate | rc | Salida decisiva |
|---|---|---|
| `uv run ruff check .` | 0 | All checks passed! |
| `uv run ruff format --check .` | 0 | 544 files already formatted |
| `uv run mypy src` | 0 | no issues found in 241 source files |
| `uv run lint-imports` | 0 | Contracts: 3 kept, 0 broken |
| `npm run lint` | 0 | No ESLint warnings or errors |
| `npm run typecheck` | 0 | — |
| `npm run typecheck:e2e` | 0 | — |
| `python scripts/check-spec-citations.py` | 0 | 2169 citas, 27 no resueltas, ninguna nueva |
| `task ci:validate` | 0 | 8 yml OK; `metrics.py health --strict` OK |
| `terraform fmt -recursive -check` (v1.15.6) | 0 | — |
| `terraform init -backend=false -input=false` | 0 | — |
| `terraform validate` | 0 | Success (2 avisos de deprecación de `aws_region.name` en el módulo externo `s3_raw`, preexistentes) |

**6.2 Suite backend completa, una vez** (`docker version` 28.1.1; `KB_REQUIRE_INTEGRATION=1`; `--no-cov`;
`-rsxX`; chunks por lista ordenada de archivos, secuenciales, en background; rc leído del proceso,
sin pipe). `--collect-only`: **3868 tests en 260 archivos**; la partición de archivos se verificó
exacta (`diff` vacío contra la lista colectada) y la suma esperada por chunk da 3868.

| Chunk | Contenido | Archivos | rc | Resultado | Wall |
|---|---|---|---|---|---|
| c1 | `tests/test_*.py` + unit 1-91 | 93 | 0 | 1411 passed | 144 s |
| c2 | unit 92-182 | 91 | 0 | 1344 passed | 84 s |
| c3 | integración 1-18 | 18 | 0 | 283 passed, 1 skipped | 175 s |
| c4 | integración 19-36 | 18 | 0 | 226 passed | 194 s |
| c5 | integración 37-55 | 19 | 0 | 320 passed | 186 s |
| c6 | integración 56-73 | 18 | 0 | 267 passed | 210 s |
| c7 | `test_xlsx_memory_ceiling.py` | 1 | 0 | 7 passed | 630 s |
| c8 | `test_json_memory_ceiling.py` | 1 | 0 | 8 passed | 111 s |
| c9 | `test_json_time_ceiling.py` | 1 | 0 | 1 passed | 8 s |
| **Total** | | **260** | | **3867 passed + 1 skipped = 3868 = colectados** | ~29 min |

El único skip es la exención declarada en `.gitlab/ci/test.yml`:
`tests/integration/observability/test_e2e_auto_instrumentation.py:495` (`@pytest.mark.skip`, sin
instrumentor OTel para `opensearch-py`). La segunda exención que nombra el comentario de CI (cluster
Postgres dedicado) no apareció como skip. Incluye la migración up/down de 1.1
(`test_user_invitation_migration.py`, en la integración, 0 fallos). Nota: c7 tardó 630 s, por encima
del objetivo de 10 min por chunk; corrió en background, así que no se cortó.

**6.3 Suite frontend completa, una vez, después de la de backend** (cwd
`C:\Users\HP\...\apps\frontend` con `C:` en mayúscula, `npx vitest run --maxWorkers=3`, sin
coverage, en background): rc=0, **Test Files 212 passed (212)** contra **212** archivos
`*.test.{ts,tsx}` en disco fuera de `tests/e2e/`; **Tests 2317 passed | 2 skipped (2319)**; 346 s.
Los 2 skips son `it.skip` preexistentes de `tests/unit/ChatPanel.test.tsx:776` y `:809`, ajenos a
este cambio. Un primer intento se **descartó**: el `.cmd` generado con `printf` convirtió `\a` y `\f`
del path en caracteres de control, el `cd /d` falló, vitest corrió desde la raíz del repo sin la
configuración del frontend (224 archivos, errores de alias `@/`) y el `.cmd` igual salió 0. El
reintento usa `cd /d ... || exit /b 99` y propaga el rc de vitest.

**8.1** `docs/planning/pendientes.md` (LF preservado): P-11 y U-02 cerrados 2026-10-23 y movidos a
"Cerrados"; nuevo **U-03** "Encender el envío de invitaciones en dev" (bloqueado por el checklist
SES de `explore.md`, apunta al runbook, primero a verificar: `ses:FromAddress` contra el remitente
con nombre visible). Commit `a78c49cc`.

**8.2** `rg` sin `head` en `openspec/specs/`: `DeactivateUserModal` 0, `DeactivateUserTarget` 0,
`mountedRef` 0. Ningún MUST colgado. En los deltas del cambio solo aparecen en los preámbulos que
justifican el retiro (no normativos).

## Corrección post-4R (7.3, una transacción, 2026-10-23)

Inicio `76f7a1ec` (árbol limpio). Modo Strict TDD. Integración con `KB_REQUIRE_INTEGRATION=1` y
Docker 28.1.1; vitest desde `C:\...\apps\frontend` (C: en mayúscula), `--maxWorkers=3`. Un commit
por unidad (frontera de rollback). Ledger congelado: RISK-001, RESILIENCE-001, RELIABILITY-001/002/003,
READABILITY-001 (WARNING) y READABILITY-002/003/004 (SUGGESTION). Fuera de alcance por decisión:
READABILITY-005 (orden de locks, ya fijado por test). RISK-002 aceptado por el usuario: sin código,
registrado en `design.md` §Riesgos aceptados.

### RED/GREEN por unidad

| Unidad (hallazgo) | Test | RED (rc, motivo por aserción) | GREEN (rc) | Commit |
|---|---|---|---|---|
| U1 (RISK-001) | `test_deactivation_never_lowers_a_floor_already_in_the_future` | 1 — `the floor went DOWN to 2027-01-15 08:00:01+00:00: deactivation MUST use GREATEST` | 0 (9 passed, bloque de desactivación) | `e378cf76` |
| U2 (RESILIENCE-001) | `test_use_create_user_bounds_the_call_by_the_invitation_tier_not_the_default`, `test_use_resend_invitation_bounds_the_call_by_the_invitation_tier_not_the_default` | 1 — `expected undefined to be 20000` | 0 | `7492f7a7` |
| U2 | `test_use_create_user_invalidates_users_when_the_creation_times_out`, `test_use_resend_invitation_invalidates_users_when_the_resend_times_out` | 1 — `expected "invalidateQueries" to be called 1 times, but got 0 times` | 0 | `7492f7a7` |
| U2 | `test_use_create_user_does_not_invalidate_users_on_a_server_rejection`, `test_use_resend_invitation_does_not_invalidate_users_on_a_server_rejection` | triangulación (pasaban antes: el hook no tenía `onError`); su valor lo prueban los mutantes `if (true)` | 0 | `7492f7a7` |
| U2 | `test_user_action_timeout_copy_never_invites_a_retry_and_says_what_to_check`, `test_user_action_timeout_copy_is_null_for_anything_that_is_not_a_timeout` | 1 — `expected 'undefined' to be 'function'` | 0 | `7492f7a7` |
| U2 | `test_users_page_new_user_modal_timeout_says_the_user_may_exist_and_never_invites_a_retry` | 1 — `toHaveTextContent`: se veía "No se pudo crear el usuario. Intentá de nuevo." | 0 | `7492f7a7` |
| U2 | `test_users_page_resend_timeout_says_the_invitation_may_have_left_and_never_invites_a_retry` | 1 — `Unable to find an element with the text: El reenvío tardó demasiado…` | 0 (4 archivos, 63 passed) | `7492f7a7` |
| U3 (RELIABILITY-001) | `test_resend_prunes_sends_older_than_24_hours_and_keeps_only_the_new_claim`, `test_resend_with_four_recent_sends_drops_the_one_outside_the_window[exactly_24h,older_than_24h]` | **fijación** (el SQL ya era correcto; el hallazgo era falta de cobertura). Puede fallar: 5 mutantes muertos, abajo | 0 | `a68017bf` |
| U4 (RELIABILITY-002) | `test_resend_at_exactly_60_seconds_after_the_last_send_is_allowed`, `test_resend_at_59_seconds_after_the_last_send_returns_429_cooldown` | **fijación**. 3 mutantes muertos, abajo | 0 (21 passed en el archivo) | `67a3ec08` |
| U5 (RELIABILITY-003) | `test_invitation_line_uses_the_viewer_local_date ($zone)` ×3 (`UTC`, `America/Argentina/Buenos_Aires`, `Asia/Tokyo`) | **fijación**. Los dos mutantes SOBREVIVÍAN al fixture viejo (`usersFilter.test.ts`, 20 passed) y mueren con el nuevo | 0 (3 passed) | `0ae9665d` |
| U6 (READABILITY-001) | `test_delete_users_openapi_summary_does_not_promise_deactivation` | 1 — `assert 'deactivat' not in 'delete a pe... deactivated'` | 0 (42 passed en `test_users_router.py`) | `b439850d` |
| U7 (READABILITY-002/003/004) | — docstrings y helper de test | N/A: sin comportamiento de producción | 0 (26 passed: throttle unit + invitación integ.) | `067ae46b` |
| U8 (RISK-002 aceptado) | — `design.md` §Riesgos aceptados | N/A: documento | — | `e1074d02` |

### Decisiones de las unidades

- **U1**: `_DEACTIVATE_USER_SQL` escribe `GREATEST(tokens_valid_from, :floor)`, igual que el logout.
  `GREATEST` de Postgres ignora NULL, así que un piso nulo queda en `:floor` (no hace falta
  `COALESCE`). Nuevo escenario en `api-endpoints`: "desactivar con un reloj atrasado no baja el piso".
- **U2**: `USER_INVITATION_TIMEOUT_MS = 20_000` en `lib/api/client.ts` junto a los otros tiers, con la
  derivación: 8 s de `SES_TOTAL_TIMEOUT_SECONDS` + 10 s del presupuesto por defecto para las dos
  transacciones + 2 s de margen. Los dos hooks lo pasan por llamada y, en `onError` a nivel hook,
  invalidan `["users"]` SÓLO si `isTimeoutError` (los hooks sí pueden importar `client.ts`). La copia
  vive en `lib/users/userActionErrors.ts` (`userActionTimeoutCopy`, puro, lee el marcador estructural
  `timeout === true`); la página la aplica ANTES de su fallback "Intentá de nuevo" en `handleCreateUser`
  y `handleResendInvitation`. Los componentes no cambian (muestran el `message` del `Error` que les
  relaya la página) y siguen sin importar `client.ts`. Dos escenarios nuevos en `frontend-app-shell`.
- **U5**: determinismo elegido: cada caso fija `process.env.TZ` y lo restaura en `afterEach`. Medido
  en Node 24.13: asignar `process.env.TZ` en tiempo de ejecución cambia la zona en el mismo proceso.
  Cada caso afirma primero `getTimezoneOffset()` de la zona pedida (0 / 180 / -540): si un runtime
  ignorara la asignación, el test falla en vez de pasar con la zona del host. Fixtures que cruzan la
  medianoche en los dos sentidos y el fin de mes. Bajo `TZ=UTC` (CI) ningún fixture puede distinguir
  `getDate` de `getUTCDate`: por eso no alcanzaba con elegir otro instante. Escenario nuevo en
  `frontend-app-shell`.
- **U7**: el helper de espera de lock de `test_users_invitation.py` devuelve el snapshot real de
  `pg_stat_activity` (inline: el de `test_users_lifecycle.py` usa `_activity_observer` y constantes
  propias del módulo, no es trivial compartirlo).

### Mutantes (todos: backup `cp` justo antes, exactamente un match, hash distinto, revertido con `cp`, sha256 igual)

| Mutante | Archivo | Tests | Resultado |
|---|---|---|---|
| quitar `GREATEST` | `users.py:_DEACTIVATE_USER_SQL` | U1 | muerto rc=1: `the floor went DOWN to 2027-01-15 08:00:01+00:00` |
| quitar el filtro de la poda | `user_invitations.py:_CLAIM_INVITATION_SQL` | U3 | muerto rc=1: `Expected 200, got 500` (6 elementos, CHECK `cardinality <= 5`) |
| conteo `24 hours`→`48 hours` | ídem | U3 | muerto rc=1: `Expected 200, got 429` |
| conteo `>`→`>=` | ídem | U3 | muerto rc=1 en `[exactly_24h]`: `Expected 200, got 429` |
| poda `>`→`>=` | ídem | U3 | muerto rc=1 en `[exactly_24h]`: `Expected 200, got 500` |
| poda `24 hours`→`48 hours` | ídem | U3 | muerto rc=1: `Expected 200, got 500` |
| cooldown `<=`→`<` | ídem | U4 | muerto rc=1: `Expected 200, got 429` (60 s exactos) |
| cooldown `60`→`59` | ídem | U4 | muerto rc=1: `Expected 429, got 200` (59 s) |
| cooldown `60`→`61` | ídem | U4 | muerto rc=1: `Expected 200, got 429` |
| `useCreateUser` sin el tier | `useCreateUser.ts` | U2 | muerto rc=1 (3 tests): `expected "vi.fn()" to be called with arguments` |
| `useCreateUser` `onError` nunca invalida | ídem | U2 | muerto rc=1: `invalidateQueries … 0 times` |
| `useCreateUser` `onError` siempre invalida | ídem | U2 | muerto rc=1: `to not be called at all, but actually been called 1 times` |
| `useResendInvitation` sin el tier | `useResendInvitation.ts` | U2 | muerto rc=1 (2 tests): `expected undefined to be 20000` |
| `useResendInvitation` nunca invalida | ídem | U2 | muerto rc=1: `invalidateQueries … 0 times` |
| `useResendInvitation` siempre invalida | ídem | U2 | muerto rc=1: `to not be called at all` |
| página: alta sin copia de timeout | `app/(app)/users/page.tsx` | U2 | muerto rc=1: `Expected element to have text content` |
| página: reenvío sin copia de timeout | ídem | U2 | muerto rc=1: `Unable to find an element with the text: El reenvío tardó demasiado…` |
| marcador `=== true` → truthy | `userActionErrors.ts` | U2 | muerto rc=1: `expected 'La creación tardó demasiado. Puede qu…' to be null` (`{timeout: "true"}`) |
| tier `20_000`→`10_000` | `client.ts` | U2 | muerto rc=1 (2 tests): `expected 10000 to be 20000` |
| `getDate`→`getUTCDate` | `invitationLine.ts` | U5 | sobrevive al fixture viejo (20 passed); muerto rc=1 con el nuevo, host TZ Buenos Aires Y host `TZ=UTC` (Buenos Aires y Tokio fallan: `expected '…06/10' to be '…05/10'`) |
| `getMonth`→`getUTCMonth` | ídem | U5 | sobrevive al fixture viejo; muerto rc=1 con host Buenos Aires y host `TZ=UTC`: `expected '…31/11' to be '…31/10'` |

Que el host `TZ=UTC` llega a Node se verificó aparte (`TZ seen by node: UTC UTC`); control sin
mutar con host `TZ=UTC`: 3 passed.

### Contradicciones con el brief (con evidencia)

- El brief pedía describir RISK-002 como "auditado por id" con alta y borrado: el alta en sí NO tiene
  línea de auditoría propia (`UserLifecycleAction = Literal["deleted", "deactivated", "reactivated"]`
  en `user_lifecycle_audit.py`). Lo auditado por id es el borrado (`user_lifecycle_changed`,
  `action=deleted`) y cada envío, incluido el del alta (`invitation_sent`, `via=post_users`). La nota
  de `design.md` lo dice así.
- `tasks.md` 7.5 dice "129 escenarios": en `76f7a1ec` había **130** encabezados `#### Scenario` en
  los 6 deltas. Esta corrección agrega 4 → **134**.
- `scripts/check-spec-citations.py` sólo indexa citas de `openspec/specs/`, no de los deltas del
  cambio (las citas tipadas siguen en 2169). Las 16 citas nuevas de los deltas se verificaron con las
  funciones del propio checker (`build_js_index`/`build_python_index` + `resolves`): todas resuelven.

### Gates después de todas las unidades (sobre `0ae9665d`)

- Backend: `ruff check .` rc=0; `ruff format --check .` rc=0 (544 archivos); `mypy src` rc=0 (241
  archivos); `lint-imports` rc=0 (3 kept, 0 broken).
- Frontend: `npm run lint` rc=0; `npm run typecheck` rc=0; `npm run typecheck:e2e` rc=0.
- `python scripts/check-spec-citations.py` rc=0 (2169 tipadas, 27 no resueltas, ninguna nueva) y
  `task ci:validate` rc=0.
- Backend dirigido (todo archivo que referencia un símbolo cambiado, grep sin `head`):
  `test_identity_provisioning`, `test_users_admin_role`, `test_users_invitation`, `test_users_lifecycle`,
  `test_destructive_route_authorization`, `test_invitation_logging_pii`, `test_invitation_throttle`,
  `test_rfc7807_handlers`, `test_users_router` → **225 passed**, 0 skipped, rc=0, 90 s.
- Suite backend completa: **NO se re-corrió**. El diff de backend es una expresión SQL, un string de
  OpenAPI y docstrings; los 9 archivos que tocan esos símbolos corrieron arriba.
- Suite frontend completa, UNA vez, en background (porque `lib/api/client.ts` lo importa cada hook y
  una fábrica `vi.mock` sin el export nuevo es invisible a un set dirigido): **Test Files 213 passed
  (213)** = 213 archivos en disco fuera de `tests/e2e/`; **2330 passed | 2 skipped** (los `it.skip`
  preexistentes de `ChatPanel.test.tsx`); +13 contra los 2317 de 6.3 = los 13 tests nuevos; 305 s.
- `git diff --stat 76f7a1ec..0ae9665d`: 19 archivos, +652/-36, proporcional (sin reescrituras de EOL).

## Mutación final (7.4, 2026-10-23, sobre `6b3d2ea0`)

Código embarcado: `git diff --stat e59c54ee 6b3d2ea0 -- apps infra` vacío, o sea que el código de
producción es el mismo que vio la corrección. Docker arriba (`docker version` 28.1.1),
`KB_REQUIRE_INTEGRATION=1`. Harness `invmut_harness.py` (scratchpad, prefijo `invmut-`): por
mutante, backup con copia de bytes tomado justo antes, sha256 antes, **cada reemplazo con
exactamente un match** (conteo; un MISS/MULTI aborta sin tocar el archivo — hubo 0 en el dry-run de
los 60), hash distinto y texto nuevo presente verificados, solo los archivos de test relevantes,
reversión con copia de bytes (nunca `git checkout --`) y sha256 igual al original verificado en
**60/60**. Finales de línea respetados por archivo (CRLF en `users.py`, `settings.py`,
`dependencies/__init__.py`, `error_handlers.py`, `main.tf`, el inventario y los dos modales).

Controles sin mutar: backend, los 14 archivos de test juntos → **258 passed, 0 skipped**, rc=0;
frontend, los 3 archivos → **Test Files 3 passed (3)**, 89 tests, rc=0 (cwd con `C:` mayúscula,
`--maxWorkers=3`).

Muerto = rc=1 con el test esperado entre los fallidos. Ningún mutante dio rc=2 ni error de colección.

| Mutante | Archivo:símbolo | Mutación | Test(s) | Resultado | Evidencia |
|---|---|---|---|---|---|
| M1a | `email_domain.py:allowed_email_domain` | sin `casefold()` del lado del email | `test_allowed_email_domain_ignores_case_and_rejects_subdomains_and_suffixes` | muerto | 2 failed: `assert False is True` |
| M1b | ídem | sin `casefold()` del lado permitido | ídem | muerto | 1 failed: `assert False is True` |
| M2 | ídem | pertenencia exacta → `endswith` | ídem | muerto | 3 failed: `assert True is False` (`x@sub.tekiio.com`) |
| M3 | ídem | tupla vacía → rechazo | `test_post_users_accepts_any_domain_when_the_workspace_domains_are_empty` | muerto | 9 failed: `Expected 201, got 422` |
| M4 | `users.py:create_user` | dominio después del chequeo de duplicado | `test_post_users_domain_check_runs_before_the_duplicate_check` | muerto | `existing: 409` |
| M5 | `users.py:_DELETE_PENDING_USER_SQL` | sin `AND status = 'pending'` | `test_delete_users_racing_the_first_login_never_deletes_an_active_user` | **equivalente** (ver abajo) | 18 passed |
| M6 | `users.py:_SELECT_USER_STATUS_FOR_UPDATE_SQL` | sin `FOR UPDATE` | ídem | **equivalente** (ver abajo) | 18 passed |
| M7 | ídem | M5 + M6 | ídem | muerto | `order 1: 204` (borró un `active`) |
| M8a | `users.py:delete_pending_user` | sin `_forbid_self_action` | `test_delete_users_on_self_returns_422` | muerto | `Expected 422, got 204` |
| M8b | `users.py:apply_deactivation_change` | sin `_forbid_self_action` | `test_deactivation_on_self_returns_422` | muerto | `Expected 422, got 200` |
| M9 | ídem | `if not others` → `if False` | `test_concurrent_deactivation_of_the_two_last_admins_leaves_one_active` | muerto | `['200', '200']` |
| M10 | ídem | objetivo `FOR UPDATE` antes del conjunto de Admins | `test_deactivation_and_admin_role_change_take_locks_in_the_same_order` | muerto | `DeadlockDetectedError` dentro del test (mismo modo que en B1) |
| M11 | `users.py:_DEACTIVATE_USER_SQL` | no escribe `tokens_valid_from` | `test_a_token_issued_before_deactivation_stays_rejected_after_reactivation` | muerto | `a token issued before the deactivation MUST stay refused after reactivating` (+ el test del piso) |
| M12 | ídem (llamada) | `revocation_floor()` → `datetime.now(UTC)` | `test_deactivation_of_an_active_user_moves_the_floor_and_returns_401_next` | muerto | el piso afirmado no coincide (`datetime(... 15:56:57.212322)`) |
| M13 | `users.py:_REACTIVATE_USER_SQL` | `CASE` → siempre `'active'` | `test_reactivation_returns_pending_without_idp_subject_and_active_with_it`, `test_reactivating_a_never_logged_in_user_returns_it_to_pending_and_login_activates_it` | muerto | los dos: `never logged: 500` |
| M14 | `users.py:apply_deactivation_change` | el no-op escribe igual | `test_deactivation_to_the_current_state_is_a_noop_without_floor_or_audit` | muerto | `a no-op MUST NOT write` |
| M15 (pura 0) | `invitation_throttle.py:INVITATION_COOLDOWN` | 60 → 0 | `test_retry_after_returns_cooldown_within_60_seconds` | muerto | `assert None == (INVITATION_COOLDOWN, 1)` |
| M15 (pura 59) | ídem | 60 → 59 | ídem | muerto | ídem |
| M15 (pura 61) | ídem | 60 → 61 | `test_retry_after_allows_a_send_at_exactly_60_seconds`, `..._within_60_seconds` | muerto | 3 failed: `(…, 2) == (…, 1)` |
| M15 (SQL 0) | `user_invitations.py:_CLAIM_INVITATION_SQL` | `'60 seconds'` → `'0 seconds'` | `test_second_resend_within_60_seconds_returns_429_cooldown` | muerto | `Expected 429, got 200` |
| M16 (pura) | `invitation_throttle.py:retry_after` | `>= 5` → `> 5` | `test_retry_after_returns_daily_limit_at_five_sends_in_24_hours` | muerto | `assert None == (INVITATION_DAILY_LIMIT, 3600)` |
| M16 (SQL) | `_CLAIM_INVITATION_SQL` | `< 5` → `<= 5` | `test_sixth_send_within_24_hours_counting_the_signup_and_failures_returns_429` | muerto | `Expected 429, got 500` (el CHECK `cardinality <= 5`) |
| M17 (pura) | `invitation_throttle.py:INVITATION_WINDOW` | 24 h → 24 min | `test_retry_after_forgets_sends_older_than_24_hours` | muerto | 3 failed |
| M17 (SQL conteo) | `_CLAIM_INVITATION_SQL` | conteo `'24 hours'` → `'24 minutes'` | `test_sixth_send_…` | muerto | `Expected 429, got 500` |
| M17 (SQL poda) | ídem | poda `'24 hours'` → `'24 minutes'` | `test_sixth_send_…` (+ los dos de la poda) | muerto | `Expected 429, got 200` |
| M18 | `user_invitations.py:_RECORD_INVITATION_ERROR_SQL` | un `failed` devuelve el cupo (`array_remove`) | `test_sixth_send_…` | muerto | 2 failed (incluye el esperado) |
| M19 | `users.py:create_user` | el alta no reclama (`recent_sends = []`) | `test_sixth_send_…` | muerto | 3 failed (incluye el esperado) |
| M20 | `_CLAIM_INVITATION_SQL` | sin `AND u.status = 'pending'` | `test_resend_invitation_to_a_non_pending_user_returns_409_and_sends_nothing` | **equivalente** (ver abajo) | 21 passed |
| M21 | `user_invitations.py:claim_resend` | sin el chequeo de estado previo | ídem | muerto | `429` en vez de 409 |
| M22a | `users.py:resend_invitation` | destinatario = email del actor | `test_resend_invitation_sends_to_the_email_of_the_row` | muerto | `['u.…@tekiio.com'] == ['ana.…@tekiio.com']` |
| M22b | ídem | destinatario = `email` del cuerpo del request | `test_resend_invitation_ignores_any_recipient_in_the_request` | muerto | `['otro@tekiio.com'] == ['ana.…']` |
| M23 | `_RECORD_INVITATION_ERROR_SQL` | sin `AND invitation_last_sent_at = :claimed_at` | `test_a_stale_send_result_does_not_overwrite_a_later_claim` | muerto | `a stale send result MUST NOT overwrite a later claim` |
| M24 | `users.py:create_user` | `send()` dentro de la transacción | `test_post_users_sends_only_after_the_row_is_committed` | muerto | 3 failed (incluye el esperado) |
| M25 | `ses_invitation_mailer.py:send` | sin el `except Exception` | `test_ses_mailer_maps_an_unexpected_exception_to_failed_unexpected` | muerto | la excepción escapa del puerto (`RuntimeError: socket closed…`) |
| M26 | ídem | sin `asyncio.timeout` | `test_ses_mailer_total_ceiling_returns_timeout` | muerto | `CancelledError` en vez de `failed/timeout` |
| M27a | `ses_invitation_mailer.py:_failed` | `str(exc)` en el WARNING | `test_invitation_logs_never_contain_the_email_on_the_real_root_logger` | muerto | `MUST NOT carry the email` |
| M27b | ídem | `exc_info=True` | ídem | muerto | ídem |
| M27c | `user_invitations.py:_record_failure` | `str(exc)` en `invitation_failure_not_recorded` (agregado en 7.4) | **nuevo** `test_unrecorded_invitation_failure_logs_never_contain_the_email` | **sobrevivió → muerto con test nuevo** | antes: 1 passed; después: `MUST NOT carry the email` |
| M28 | `ses_invitation_mailer.py:_send_email_kwargs` | `ConfigurationSetName` siempre | `test_ses_mailer_omits_configuration_set_name_when_empty` | muerto | `'ConfigurationSetName' not in {…}` |
| M29a | `invitation_message.py:build_invitation_message` | sin `html.escape` del destinatario | `test_invitation_message_escapes_names_and_link_in_html` | muerto | `'<script' not in …` |
| M29b | ídem | sin `html.escape` del que invita | ídem | muerto | `'<img' not in …` |
| M29c | ídem | sin `html.escape` del `href` | ídem | muerto | `href="…&quot;onmouseover…"` ausente |
| M30 | `dependencies/__init__.py:get_invitation_mailer` | selección invertida | `test_get_invitation_mailer_returns_the_disabled_mailer_when_the_flag_is_off` | muerto | `assert False` |
| M31 | `settings.py:_require_coherent_invitation_email` | sin el requisito `https://` | `test_invitation_email_enabled_requires_an_https_frontend_origin` | muerto | `DID NOT RAISE ValidationError` |
| M32a | `iam/main.tf` `SesSendInvitation` | `for_each = [1]` | `test_iam_ses_statement_exists_only_when_the_identity_arn_is_set` | muerto | `for_each = var.ses_identity_arn == ""…` ausente |
| M32b | ídem | sin la `condition` `ses:FromAddress` | `test_iam_ses_statement_is_conditioned_on_the_from_address` | muerto | `no se encontro 'condition {'` |
| M33 | `test_destructive_route_authorization.py:DESTRUCTIVE_ROUTE_INVENTORY` | fila de `DELETE /users/{user_id}` borrada | `test_every_destructive_route_declares_its_containment` | muerto | `every route whose HTTP method includes DELETE MUST bound…` |
| M34 | `error_handlers.py` (handler `UserManagementError`) | extensiones `null` en vez de ausentes | `test_user_management_error_maps_each_code_to_its_status_and_extensions` | muerto | 8 failed |
| M35 submit/éxito | `EditUserModal.tsx:handleSubmit` | sin la guarda de `attemptRef` del éxito | **nuevo** `test_edit_user_modal_late_subject_assignment_after_close_does_not_touch_the_reopened_modal` | **sobrevivió → muerto con test nuevo** | antes: 47 passed; después: `resolve: expected "vi.fn()" to not be called` |
| M35 submit/error | ídem | sin la guarda del `catch` | ídem (nuevo) | **sobrevivió → muerto con test nuevo** | antes: 47 passed; después: `reject: expect(element).not.toBeInTheDocument()` |
| M35 rol/éxito | `EditUserModal.tsx:handleConfirmRoleChange` | sin la guarda del éxito | `test_edit_user_modal_late_action_result_after_close_does_not_touch_the_reopened_modal` | muerto | 2 failed (+ `…role_change_resolving_after_unmount_touches_nothing`) |
| M35 rol/error | ídem | sin la guarda del `catch` | ídem | muerto | `role/reject: … not.toBeInTheDocument()` |
| M35 ciclo/éxito | `EditUserModal.tsx:handleConfirmLifecycle` | sin la guarda del éxito (eliminar, desactivar, reactivar) | ídem | muerto | `delete/resolve: expected "vi.fn()" to not be called` |
| M35 ciclo/error | ídem | sin la guarda del `catch` | ídem | muerto | `delete/reject: …` |
| M35 reenvío/éxito | `EditUserModal.tsx:handleResendInvitation` | sin la guarda del éxito | ídem | muerto | `resend/resolve: …` |
| M35 reenvío/error | ídem | sin la guarda del `catch` | ídem | muerto | `resend/reject: …` |
| M36 | `EditUserModal.tsx` | sin `&& invitationsEnabled` | `test_edit_user_modal_hides_resend_invitation_when_invitations_are_disabled` | muerto | `not.toBeInTheDocument()` |
| M37 éxito | `NewUserModal.tsx:handleSubmit` | sin la guarda del éxito | `test_new_user_modal_late_resolution_after_close_does_not_show_success` | muerto | 1 failed |
| M37 error | ídem | sin la guarda del `catch` | `test_new_user_modal_late_rejection_after_close_and_reopen_shows_no_error` | muerto | 1 failed |
| M38 | `userActionErrors.ts:userActionErrorCopy` | decide por `status` (409/422/429) | `test_user_action_error_maps_each_code_to_its_copy` | muerto | `invitation_daily_limit: expected 'Ya enviamos…' to be 'Ya se enviaron 5…'` |

**Totales: 60 mutantes** — 54 muertos por tests existentes, 3 sobrevivientes no equivalentes
muertos con 2 tests nuevos (M27c, M35 submit éxito/error), 3 equivalentes por redundancia
(M5, M6, M20), 0 inválidos, 0 sobrevivientes abiertos.

**Mutantes de la corrección (7.3)**: muertos en la transacción `76f7a1ec..e59c54ee`, evidencia en
"Corrección post-4R → Mutantes" (21 filas: U1 1, U3 5, U4 3, U2 10, U5 2). No se re-corrieron: el
código bajo ellos no cambió después (`git diff e59c54ee 6b3d2ea0 -- apps infra` vacío). Los dos de U4
`60`→`59`/`61` del SQL y los de la poda cubren la mitad SQL de M15/M17 que esta tabla no repite.

**Equivalentes, con razonamiento sobre el código.**

- **M5** (`DELETE` sin `AND status = 'pending'`): el `SELECT status … FOR UPDATE`
  (`users.py:415`, ejecutado en `:472`) bloquea la fila y el chequeo `status != "pending"` → 409
  (`:476-477`) corre sobre esa versión bloqueada, en la misma transacción que el `DELETE` (`:479`).
  Un primer login concurrente que la pasa a `active` espera ese lock hasta el commit, así que entre el
  chequeo y el `DELETE` el estado no puede cambiar: la cláusula del `DELETE` nunca filtra nada que el
  chequeo no haya filtrado antes.
- **M6** (`SELECT` sin `FOR UPDATE`): queda la cláusula `WHERE … AND status = 'pending'` del `DELETE`
  (`users.py:416`). En READ COMMITTED, si el login confirmó `active` entre el chequeo y el `DELETE`,
  Postgres re-evalúa la condición sobre la versión nueva de la fila y borra 0 filas; el
  `rowcount != 1` → 409 `user_not_pending` (`:484-486`) da la misma respuesta. Ninguna diferencia
  observable desde afuera. **M7 (las dos juntas) muere**: el par es necesario, cada mitad sola no.
- **M20** (reclamo sin `AND u.status = 'pending'`): `claim_resend` lee la fila con
  `_SELECT_INVITATION_TARGET_SQL … FOR UPDATE` (`user_invitations.py:62-65`, ejecutado en `:124`) y
  rechaza con 409 todo no-`pending` (`:127-128`) antes del `UPDATE` del reclamo (`:135`), en la misma
  transacción. Con la fila bloqueada nadie cambia su estado entre ambos, así que la cláusula del SQL
  nunca decide. Que la otra guarda sí carga peso lo prueba **M21** (sin el chequeo previo): muere con
  429 en vez de 409.

**Tests nuevos (TDD estricto: RED contra el mutante, GREEN contra el código real).**

| Test | Mutante | RED | GREEN | Commit |
|---|---|---|---|---|
| `test_edit_user_modal_late_subject_assignment_after_close_does_not_touch_the_reopened_modal` (`EditUserModal.test.tsx`) | M35 submit éxito y error | rc=1, 1 failed / 47 passed, por aserción: `resolve: expected "vi.fn()" to not be called at all` y `reject: expect(element).not.toBeInTheDocument()` | rc=0 (1 passed con `-t`; archivo completo 48 passed) | `b36fb9c8` |
| `test_unrecorded_invitation_failure_logs_never_contain_the_email` (`test_invitation_logging_pii.py`) | M27c | rc=1, 1 failed / 1 passed: `invitation logs MUST NOT carry the email or its local part` | rc=0 (2 passed) | `08ab4f5c` |

REFACTOR del test de PII: el flujo alta + reenvío se extrajo a `_signup_then_resend` para que lo usen
los dos tests; M27a y M27b se re-corrieron después y siguen muertos (ahora fallan los dos tests). La
aserción de fuga va ANTES de la del nombre de clase: en el primer orden M27c moría por
`exception=DBAPIError` y no por la fuga, que era lo que había que probar.

Gates del lado tocado: backend `ruff check .` rc=0, `ruff format --check .` rc=0 (544), `mypy src`
rc=0, `lint-imports` 3 kept; frontend `npm run lint` rc=0, `npm run typecheck` rc=0. Prettier no es
gate (el archivo ya tenía diferencias en HEAD); el bloque nuevo no agrega ninguna.

**Contradicciones con el brief.**

- El ledger (`reviews/ledger.md`) y el brief dicen "30 mutantes muertos" en la corrección; la tabla
  de evidencia de 7.3 tiene **21 filas** (U1 1, U3 5, U4 3, U2 10, U5 2). Acá se citan 21.
- M33 "quitar la fila": se borró la fila entera (13 líneas), no se renombró la clave.
- M27c no estaba en la tabla: es el segundo WARNING del mismo camino (`_record_failure`) y
  sobrevivía, así que se agregó y se mató.
