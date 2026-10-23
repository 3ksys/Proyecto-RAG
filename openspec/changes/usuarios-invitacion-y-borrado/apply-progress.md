# Apply progress — `usuarios-invitacion-y-borrado`

Carril **Grande**. Lotes: B1 hecho (1.0-1.8, 9/9); B2a hecho (2.1-2.7, 7/7); B2b, B3, B4 y gates pendientes.
Mismo contenido que las secciones "Evidencia B1" y "Evidencia B2a" de `tasks.md`; Engram `sdd/usuarios-invitacion-y-borrado/apply-progress`.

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
