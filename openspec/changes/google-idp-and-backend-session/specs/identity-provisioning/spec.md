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
por email — `user_id`, `org_id`, `status`, `project_ids`, `roles`, `org_role` — de modo que el
middleware y todo lo que consume `Claims` no cambien.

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
  `project_ids`, `roles` y `org_role`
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
