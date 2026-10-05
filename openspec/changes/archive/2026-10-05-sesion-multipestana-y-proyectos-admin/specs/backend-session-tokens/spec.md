# Delta for backend-session-tokens

Base: `openspec/specs/backend-session-tokens/spec.md`. Fuente: `design.md` D3.a y D3.c (cerradas).

- **ADDED** `delete-auth-session-revoca-las-sesiones-del-propio-llamante`.

Coherente **sin cambio** con: `identity-provisioning §revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist`
(la guarda `iat < tokens_valid_from` es la que hace efectivo el piso), `api-endpoints
§require-org-para-endpoints-de-alcance-organizacion` (la ruta entra por `_NO_AUTHORIZATION_DECISION`)
y `api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto` (mismo piso, "estrictamente posterior al
segundo del cambio"). `POST /auth/logout` sigue retirado (ADR-038): MUST NOT registrarse.

## ADDED Requirements

### Requirement: delete-auth-session-revoca-las-sesiones-del-propio-llamante

`api/routers/auth.py` MUST exponer `DELETE /auth/session`, autenticada con `get_current_claims`. Un
token ausente, vencido o revocado MUST recibir 401 de la dependencia sin que el handler corra.

**Efecto.** MUST subir el piso de revocación **solo de la fila del llamante** —`WHERE id = claims.sub`,
como `mobeats_app` bajo `set_tenant_guc`— a `GREATEST(tokens_valid_from, revocation_floor())`.
`revocation_floor()` MUST ser la misma implementación que usa el cambio de tipo de sujeto (el segundo
siguiente al reloj de la app). `GREATEST` MUST impedir que un piso ya más alto baje.

**Respuesta.** 204 sin cuerpo, también si la escritura no afectó ninguna fila. La ruta no tiene
cuerpo ni parámetros: MUST NOT responder 403, 404, 409 ni 422. Un segundo `DELETE` con el mismo token
MUST recibir 401 (su `iat` quedó bajo el piso). No hay rate limiting.

**Consecuencias del piso al segundo (MUST cumplirse así):** muere todo token del usuario con
`iat <= floor(t)`, incluido uno emitido en ese mismo segundo en otro dispositivo; y un login que
termina en ese mismo segundo recibe 401 en `POST /auth/session`, porque el `iat` del ID token de Google
se compara contra el piso. Reintentar el login funciona. **Pérdida aceptada:** el logout cierra las
sesiones del usuario en todos sus dispositivos.

**Auditoría.** Después del commit, y solo si se actualizó una fila, MUST emitir exactamente una línea
`INFO` en `mobeats_kb.audit`: `session_revoked: org_id=%s user_id=%s via=logout`. Solo
identificadores, nunca el token.

**Inventario de autorización.** La ruta MUST figurar en `_NO_AUTHORIZATION_DECISION` con un motivo que
diga que actúa solo sobre la fila del propio llamante, como `GET /me`. El docstring de `auth.py`
MUST dejar de decir que `POST /auth/session` es la única ruta del router y que el router no tiene
dependencia de autenticación: solo `POST` va sin ella.

#### Scenario: el logout responde 204 y el token del llamante deja de valer

- **GIVEN** un usuario `active` con un token válido
- **WHEN** `DELETE /auth/session` con ese token, y luego cualquier request con el mismo token
- **THEN** 204 sin cuerpo, y la request siguiente recibe 401
- _Verificación pytest (integración):_ `test_delete_auth_session_returns_204_and_revokes_the_callers_token` (`tests/integration/test_auth_session_revocation.py`, a crear)

#### Scenario: el piso es el segundo siguiente, con reloj congelado

- **GIVEN** el reloj de la app congelado en `1_800_000_000.4`
- **WHEN** `DELETE /auth/session` y luego se resuelven tokens con `iat` `1_800_000_000` y `1_800_000_001`
- **THEN** el de `…000` (y uno más viejo) recibe 401, y el de `…001` pasa
- _Verificación pytest (integración):_ `test_delete_auth_session_floor_is_the_next_second_with_frozen_clock` (`test_auth_session_revocation.py`, a crear)

#### Scenario: un login en el mismo segundo del logout recibe 401

- **GIVEN** el reloj congelado y un logout ya hecho en ese segundo
- **WHEN** termina un login cuyo ID token tiene `iat` igual a ese segundo
- **THEN** `POST /auth/session` responde 401
- _Verificación pytest (integración):_ `test_login_in_the_same_second_as_logout_is_rejected` (`test_auth_session_revocation.py`, a crear)

#### Scenario: solo cambia la fila del llamante

- **GIVEN** el llamante, otro usuario de su misma organización y uno de otra organización
- **WHEN** el llamante hace `DELETE /auth/session`
- **THEN** los otros dos conservan su `tokens_valid_from` intacto
- _Verificación pytest (integración):_ `test_delete_auth_session_touches_only_the_callers_row` (`test_auth_session_revocation.py`, a crear)

#### Scenario: un piso ya más alto no baja

- **GIVEN** un usuario con `tokens_valid_from` sembrado en el futuro
- **WHEN** hace `DELETE /auth/session` con un token emitido después de ese piso
- **THEN** `tokens_valid_from` no cambia
- _Verificación pytest (integración):_ `test_delete_auth_session_never_lowers_a_higher_floor` (`test_auth_session_revocation.py`, a crear)

#### Scenario: sin bearer, o con un token ya revocado, responde 401 y no escribe

- **GIVEN** una request sin `Authorization`, o un segundo `DELETE` con el mismo token
- **WHEN** `DELETE /auth/session`
- **THEN** 401, y la fila del usuario no cambia
- _Verificación pytest (integración):_ `test_delete_auth_session_without_a_valid_bearer_is_401_and_writes_nothing` (`test_auth_session_revocation.py`, a crear)

#### Scenario: una línea de auditoría tras el commit, ninguna sin fila

- **GIVEN** el logger raíz real capturado con `capsys` (nunca `caplog`)
- **WHEN** `DELETE /auth/session` actualiza la fila, y en otra corrida no actualiza ninguna
- **THEN** la primera deja exactamente una línea `session_revoked: … via=logout` y la segunda ninguna
- _Verificación pytest (integración):_ `test_delete_auth_session_audit_line_after_commit_and_none_without_a_row` (`test_auth_session_revocation.py`, a crear)

#### Scenario: la ruta figura razonada en el inventario de autorización

- **GIVEN** la app con `DELETE /auth/session` registrada
- **WHEN** corre el guardián de decisiones de autorización
- **THEN** la ruta figura en `_NO_AUTHORIZATION_DECISION` con su motivo, y el guardián queda verde
- _Verificación pytest:_ `test_every_route_carries_an_authorization_decision` — test EXISTENTE (`tests/unit/test_require_dependency.py`), sin cambios en su cuerpo
