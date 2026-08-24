# Delta for frontend-auth

> Trazabilidad: `design.md` §7 refinamiento 2 (GET /me adelantado a S1), §7 S2 (copy de login).
> D2/D3: el IdP ya no es fuente de permisos; `org_id`/`project_ids`/`roles` se leen de `GET /me`.

## MODIFIED Requirements

### Requirement: jwt-decodificado-a-claims

`authStore` MUST dejar de derivar `org_id`, `project_ids` y `roles` del payload decodificado del
JWT. En su lugar, tras `setSession(token)`, MUST llamar `GET /me` y poblar
`authStore.claims.org_id`/`project_ids`/`roles` con la respuesta del backend. `sub`, `jti` y `exp`
siguen decodificándose del token (identidad y expiración), pero MUST NOT considerarse fuente de
permisos.

(Previamente: los cuatro campos —`org_id`, `project_ids`, `roles`, y el resto— se leían todos del
JWT decodificado con `jwt-decode`, con la validación de forma de `project_ids` descrita en el
requirement base. Tras D3, el token solo prueba identidad; los permisos vienen de la BD vía
`GET /me`.)

Si `GET /me` falla (401/403/network), MUST llamar `authStore.clear()` y NO marcar
`status: 'authed'` — el mismo criterio fail-closed que el guard de claims ausentes.

#### Scenario: setSession decodifica identidad y puebla permisos desde GET /me

- **GIVEN** un JWT válido con `sub`
- **AND** `GET /me` responde `{org_id, project_ids: ["p-1","p-2"], roles: {...}}`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `authStore.claims.org_id`/`project_ids`/`roles` reflejan la respuesta de `/me`, no el
  payload del JWT
- _Verificación vitest:_ `test_set_session_populates_permissions_from_get_me_not_jwt_payload`

#### Scenario: GET /me fallando limpia la sesión

- **GIVEN** un JWT válido pero `GET /me` responde 401
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `authStore.clear()` es llamado y `status` no es `'authed'`
- _Verificación vitest:_ `test_set_session_clears_store_when_get_me_fails`

## ADDED Requirements

### Requirement: copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1

`messages/{es,en}.json` MUST actualizar `loginWith` para referirse al IdP real (Google), en vez de
Keycloak. `errorNoAccess` MUST describir el modelo post-S1: un admin crea la fila de usuario y le
asigna un rol — no "una organización y un proyecto" (hay un solo org, D4). Los dos locales MUST
actualizarse en el mismo cambio; una clave sin traducción degrada a next-intl mostrando la clave
cruda en runtime.

#### Scenario: loginWith ya no menciona Keycloak

- **GIVEN** los dos locales `es.json`/`en.json`
- **WHEN** se lee la clave `loginWith`
- **THEN** ninguno de los dos menciona "Keycloak"
- _Verificación vitest:_ `test_login_copy_no_longer_mentions_keycloak`

#### Scenario: errorNoAccess describe el modelo de acceso post-S1

- **GIVEN** los dos locales
- **WHEN** se lee `errorNoAccess`
- **THEN** el texto no afirma que se asigna "una organización" (falso tras D4/S1)
- _Verificación vitest:_ `test_error_no_access_copy_reflects_post_s1_access_model`
