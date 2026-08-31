# Delta for identity-provisioning

> Trazabilidad: `design.md` D4, D5 y PRD :122.
>
> El `IdentityResolverPort` actual resuelve **por email**, que es el claim que traía el ID
> token de Google. El token de sesión propio no lleva email (`backend-session-tokens`
> §el-token-de-sesion-no-lleva-autorizacion), así que el camino per-request necesita resolver
> por el id de usuario de la aplicación.
>
> Esto parte la resolución en dos momentos con propiedades distintas, y ahí hay una mejora que
> no era el objetivo: hoy `resolve()` puede ejecutar un **write** (activar un usuario
> `pending`) en el camino de CADA request. Con la resolución partida, esa activación ocurre una
> sola vez, en el login.

## ADDED Requirements

### Requirement: resolucion-de-identidad-por-id-de-usuario

`IdentityResolverPort` MUST exponer una resolución por **id de usuario de la aplicación**,
además de la existente por email. MUST devolver la misma `ResolvedIdentity` que la resolución
por email — `user_id`, `org_id`, `status`, `project_ids`, `roles`, `email`, `org_role` — de modo
que el middleware y todo lo que consume `Claims` no cambien.

MUST rechazar con `IdentityResolutionError` cuando: no existe usuario con ese id,
`users.status` no es `active`, o el `iat` recibido es anterior a `users.tokens_valid_from`.
Un `iat` ausente MUST ser un rechazo, no un pase: es la misma guarda fail-closed que la
resolución por email ya aplica.

MUST NOT escribir. La activación de un usuario `pending` pertenece al login, no al camino
per-request: es el único momento en que existen el email y el `idp_subject` verificados por el
IdP para hacerlo con evidencia. Un camino de lectura que además escribe es un camino que puede
fallar por escritura en cada request de cada usuario.

MUST resolver los grants efectivos con la MISMA lógica que la resolución por email. Duplicarla
haría que los dos caminos pudieran divergir en permisos, que es exactamente la clase de
defecto que nadie encuentra hasta que un usuario ve algo que no le corresponde.

#### Scenario: un usuario activo resuelve a la misma identidad que por email

- **GIVEN** un usuario `active` con grants conocidos
- **WHEN** se lo resuelve por su `user_id` con un `iat` válido
- **AND** se lo resuelve por su `email` con el mismo `iat`
- **THEN** las dos `ResolvedIdentity` son equivalentes en `user_id`, `org_id`, `status`,
  `project_ids`, `roles`, `email` y `org_role`
- **AND** la igualdad de `email` MUST ir acompañada de una aserción sobre su VALOR: dos cadenas
  vacías también son iguales, así que la comparación sola no distingue "los dos caminos
  coinciden" de "ninguno de los dos lo trae"
- **AND** este escenario es el que impide que los dos caminos divergan en permisos
- _Verificación pytest:_ `test_resolve_by_user_id_matches_resolve_by_email`

#### Scenario: un usuario inactivo es rechazado

- **GIVEN** un usuario con `status = 'inactive'`
- **WHEN** se lo resuelve por `user_id`
- **THEN** lanza `IdentityResolutionError`
- _Verificación pytest:_ `test_resolve_by_user_id_rejects_inactive_user`

#### Scenario: un id inexistente es rechazado

- **GIVEN** un `user_id` que no corresponde a ninguna fila
- **WHEN** se lo resuelve
- **THEN** lanza `IdentityResolutionError`
- _Verificación pytest:_ `test_resolve_by_user_id_rejects_unknown_id`

#### Scenario: un iat anterior a tokens_valid_from es rechazado

- **GIVEN** un usuario `active` con `tokens_valid_from` seteado
- **WHEN** se lo resuelve con un `iat` anterior a ese instante
- **THEN** lanza `IdentityResolutionError`
- _Verificación pytest:_ `test_resolve_by_user_id_rejects_stale_iat`

#### Scenario: un iat ausente es rechazado, no ignorado

- **GIVEN** un usuario `active` con `tokens_valid_from` seteado
- **WHEN** se lo resuelve sin `iat`
- **THEN** lanza `IdentityResolutionError`
- **AND** tratar la ausencia como "no hay nada que comparar" convertiría la revocación por
  `tokens_valid_from` en algo que se elude omitiendo un claim
- _Verificación pytest:_ `test_resolve_by_user_id_rejects_missing_iat`

#### Scenario: la resolución por id NO activa un usuario pending

- **GIVEN** un usuario con `status = 'pending'`
- **WHEN** se lo resuelve por `user_id`
- **THEN** lanza `IdentityResolutionError`
- **AND** la fila sigue en `pending` después de la llamada: no hubo escritura
- **AND** activar en el camino per-request requeriría un `idp_subject` que este token no lleva,
  así que la activación pertenece al login
- _Verificación pytest:_ `test_resolve_by_user_id_does_not_activate_pending`

---

### Requirement: el-email-del-llamante-es-la-fuente-de-display

`GET /me` MUST devolver el `email` del llamante, leído de su fila en `users`, además de
`org_id`, `status`, `project_ids` y `roles`.

El motivo no es completitud: es que sin ese campo **no queda ninguna fuente de nombre**. El
token de sesión lleva `iss`, `aud`, `sub`, `jti`, `iat` y `exp` y nada más
(`backend-session-tokens` §el-token-de-sesion-no-lleva-autorizacion), y su `sub` es `users.id`.
La cadena de display del frontend es `name` -> parte local del `email` -> `sub`, así que con las
dos primeras vacías la única rama alcanzable es `sub` y la UI saluda a la persona con su UUID
interno. Medido en dev el 2026-08-28: `¡Hola, 0c99af28-e957-4239-aad1-ce978e878abf!`.

`email` MUST viajar en `ResolvedIdentity` y NOT en `Claims`. `Claims` es el objeto que porta
permisos; esto es una etiqueta para un saludo, y tiene un solo lector — el mismo criterio con el
que `status` ya vive en `ResolvedIdentity` y no en `Claims`.

`email` MUST ser un campo requerido de `ResolvedIdentity`, sin default. Un default vacío dejaría
compilar y desplegar a un resolver que se olvide de poblarlo, y el síntoma no sería un error
sino el UUID de vuelta en el saludo — la regresión que este requirement existe para cerrar.

El frontend MUST preferir el `email` de `GET /me` sobre el claim homónimo del token, y MUST
tratar la cadena vacía como ausente en las dos fuentes. Lo primero porque la fila de la base es
la autoridad de identidad y un claim del token puede estar viejo; lo segundo porque un `email`
presente pero vacío haría renderizar `¡Hola, !` en vez de caer a la prioridad siguiente.

`users.display_name` queda FUERA de alcance y no por olvido: no está en el GRANT de columnas de
`mobeats_identity`, así que exponerlo exige una migración —y por lo tanto carril Grande— por un
saludo. Se agrupa con el próximo ciclo que ya lleve migración.

#### Scenario: GET /me devuelve el email del llamante

- **GIVEN** un usuario `active` con su fila en `users`
- **WHEN** `GET /me`
- **THEN** el body incluye `email` con el valor de la fila
- _Verificación pytest:_ `test_get_me_reflects_database_grants_not_token_claims`

#### Scenario: el frontend prefiere el email de /me sobre el del token

- **GIVEN** un token que trae un `email` distinto al de la respuesta de `GET /me`
- **WHEN** `setSession` resuelve la sesión
- **THEN** `claims.email` es el de `GET /me`
- _Verificación vitest:_ `prefers GET /me over the token's own email claim`

#### Scenario: el email del token es el fallback cuando /me no lo trae

- **GIVEN** un token con `email` y una respuesta de `GET /me` sin ese campo
- **WHEN** `setSession` resuelve la sesión
- **THEN** `claims.email` es el del token
- **AND** ese fallback cubre el modo IdP-token (Keycloak local) y un frontend nuevo contra un
  api anterior a este campo
- _Verificación vitest:_ `falls back to the token's email when /me omits it`

#### Scenario: un email vacío se trata como ausente, no como valor

- **GIVEN** ninguna de las dos fuentes con un valor no vacío
- **WHEN** `setSession` resuelve la sesión
- **THEN** `claims.email` queda ausente
- **AND** un string vacío haría renderizar `¡Hola, !` en vez de caer a la prioridad siguiente
- _Verificación vitest:_ `leaves email ABSENT rather than empty when neither source has a value`
