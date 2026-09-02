# Delta for identity-provisioning

> Trazabilidad: `proposal.md` Scope §1, Approach, Decision A, Decision B, Risks #2/#3/#5, Success
> Criteria.
>
> Este delta se APILA sobre `openspec/changes/google-idp-and-backend-session/specs/identity-
> provisioning/spec.md` (aún no archivado), que agregó `resolucion-de-identidad-por-id-de-usuario`
> (per-request, read-only) y `el-email-del-llamante-es-la-fuente-de-display`. Esta capa agrega el
> aprovisionamiento en sí, agrega `display_name` como segunda fuente de saludo, y refuerza —sin
> cambiarlo— que el camino per-request sigue sin escribir ni aprovisionar.
>
> Y supersede `mobeats-identity-rol-de-lectura-pre-guc` de
> `openspec/changes/identity-authz-and-areas/specs/identity-provisioning/spec.md`, cuyo conjunto
> exacto de columnas del GRANT quedó falso al agregar `display_name`.

## ADDED Requirements

### Requirement: aprovisionamiento-self-service-en-el-primer-login

`resolve()` MUST provisionar, en vez de rechazar, un `email` verificado por el IdP que no tiene
fila en `users` (hoy la rama `CODE_UNKNOWN_USER`). El INSERT MUST ocurrir DENTRO de la misma
transacción `mobeats_app` que la rama de usuario existente ya abre — no una segunda transacción
ni un segundo método de puerto — para que `_effective_permissions` siga siendo una única
implementación de "qué puede ver esta persona" para los dos caminos.

La fila nueva MUST insertarse directamente como `status='active'`, con el `idp_subject`
verificado y `activated_at=now()` (Decisión B): el subject ya fue probado ANTES de que la fila
exista, así que `pending` —que codifica "invitado, aún no probado"— no aplica acá.

El grant por default MUST ser `scope_type='org'`, `role='viewer'`, con `granted_via='self_service'`
(Decisión A, columna nueva y aditiva en `role_grants`) — MUST NOT depender de la coincidencia
implícita `granted_by IS NULL`, porque el bootstrap CLI también deja esa columna en NULL por un
motivo distinto (`role='org_admin'`).

`org_id` MUST resolverse desde un campo de `Settings` validado junto con `google_workspace_hd`
(no una tabla). `display_name` (columna `NOT NULL`) MUST poblarse con el claim `name` del perfil
verificado cuando esté presente, y con la parte local del email cuando no lo esté.

**Invariante declarado — el default es seguro SOLO hasta que exista contenido restringido.** El
grant expande dinámicamente a TODAS las collections del org, incluidas las que no existen
todavía, y `viewer` ya alcanza para leerlas. Este sistema MUST NOT ingerir material restringido en
la estructura actual antes de que exista un modelo de sensibilidad/áreas: si ocurre, cada usuario
auto-aprovisionado lo lee desde su primer request, sin señal ni distinción de auditoría. El
disparador es la PRIMERA ingesta restringida, no una fecha.

El aprovisionamiento MUST NOT ampliar quién puede entrar. `hd`/`email_verified` ya se exigen en la
capa criptográfica ANTES de que `resolve()` se llame; un token que falla cualquiera de los dos
nunca llega a esta rama.

**La carrera de primer login, en los DOS índices únicos.** Un INSERT concurrente para el mismo
login (mismo email, mismo `idp_subject`) puede violar `users.email` UNIQUE o `users.idp_subject`
UNIQUE — cuál de los dos lo reporta depende del orden de evaluación de Postgres, no es
determinístico. La recuperación MUST NOT condicionarse a cuál constraint disparó: MUST capturar la
violación (23505) sin distinguir el índice, releer por `_lookup(email)`, y CONTINUAR por la rama
de usuario existente — que puede a su vez necesitar activar una fila `pending` creada
concurrentemente por un ADMIN, no por otro login self-service. Este re-lookup es distinto al de
`_activate_pending`, que relee por un `user_id` que ya tiene: acá no existe `user_id` todavía, la
única llave disponible es el email.

#### Scenario: un email verificado sin fila se aprovisiona activo con su grant por default

- **GIVEN** un token con `hd`/`email_verified` válidos y un email sin fila en `users`
- **WHEN** se resuelve la identidad
- **THEN** existe una fila `users` con `status='active'`, `idp_subject` = el `sub` del token, y
  `display_name` tomado del claim `name`
- **AND** existe un `role_grants` con `scope_type='org'`, `role='viewer'`,
  `granted_via='self_service'`
- **AND** la request continúa sin 401
- _Verificación pytest (integración, testcontainers):_
  `test_login_unknown_email_provisions_active_user_with_self_service_grant`

#### Scenario: sin claim name, display_name cae a la parte local del email

- **GIVEN** un token verificado sin claim `name`
- **WHEN** se aprovisiona
- **THEN** `display_name` es la parte local del email, nunca `NULL`
- _Verificación pytest:_ `test_provisioning_falls_back_to_email_local_part_when_name_claim_is_absent`

#### Scenario: el grant por default alcanza collections creadas DESPUÉS del aprovisionamiento

Este es el mecanismo concreto detrás del invariante declarado: demuestra por qué el default deja
de ser seguro en cuanto existe contenido restringido, en vez de dejarlo como nota de prosa.

- **GIVEN** un usuario recién aprovisionado con su grant `org`/`viewer`
- **WHEN** se crea una collection nueva en ese org, sin ningún grant adicional
- **THEN** el usuario la ve en `project_ids` con rol `viewer`
- _Verificación pytest:_ `test_self_service_viewer_sees_collections_created_after_provisioning`

#### Scenario: un token que falla la verificación criptográfica nunca crea una fila

- **GIVEN** un token con `email_verified=false` o con `hd` distinto del configurado
- **WHEN** se intenta el login
- **THEN** HTTP 401 y CERO filas nuevas en `users`
- **AND** el aprovisionamiento no es un segundo punto de entrada: es inalcanzable sin pasar antes
  por la verificación criptográfica
- _Verificación pytest (integración):_
  `test_login_with_failed_crypto_checks_never_creates_a_user_row`

#### Scenario: dos primeros logins concurrentes para el mismo email producen una sola fila

- **GIVEN** dos requests concurrentes de login para el mismo email nuevo, mismo `sub`
- **WHEN** ambas intentan aprovisionar
- **THEN** exactamente una fila `users` y un `role_grants` existen al final
- **AND** ninguna de las dos requests recibe 500
- _Verificación pytest (integración, dos sesiones concurrentes):_
  `test_concurrent_first_logins_for_the_same_new_email_create_exactly_one_user`

#### Scenario: la carrera contra una fila pending creada por un admin activa esa fila, no falla

El perdedor de la carrera no siempre es "otro login self-service" — puede ser un admin creando la
fila por `POST /users` en el mismo instante.

- **GIVEN** un admin crea una fila `pending` para un email justo mientras esa persona hace su
  primer login con Google
- **WHEN** el aprovisionamiento self-service colisiona contra esa fila
- **THEN** la request de login termina activando la fila `pending` (`status='active'`,
  `idp_subject` seteado), en vez de fallar
- _Verificación pytest (integración):_
  `test_provisioning_race_against_a_concurrently_admin_created_pending_row_activates_it`

#### Scenario: la recuperación es idéntica sin importar cuál índice único disparó

- **GIVEN** una colisión reportada por el índice de `idp_subject` en vez del de `email` (mismo
  email, mismo sub, pero Postgres evalúa ese índice primero)
- **WHEN** se recupera
- **THEN** el resultado es idéntico al de la colisión por email: una sola fila, sin 500
- **AND** esto prueba que la recuperación no asume cuál de los dos índices disparó
- _Verificación pytest (unit, IntegrityError simulada por índice):_
  `test_provisioning_recovers_identically_regardless_of_which_unique_index_raised`

---

### Requirement: el-display-name-del-llamante-es-la-fuente-de-saludo

`GET /me` MUST devolver `display_name`, leído de `users.display_name`. Hoy esa columna existe pero
NO está en el GRANT de `mobeats_identity` (`GRANT SELECT (id, org_id, email, status, idp_subject,
tokens_valid_from)`), así que el saludo cae a la parte local del email o, en el peor caso, al UUID
interno. Una migración aditiva MUST otorgar `GRANT SELECT (display_name) ON users TO
mobeats_identity` — mismo patrón con el que `email` se agregó.

`display_name` MUST viajar en `ResolvedIdentity` como campo REQUERIDO, sin default — mismo
criterio que `email`: un default vacío dejaría compilar a un resolver que se olvida de poblarlo, y
el síntoma sería el saludo roto, no un error. MUST NOT viajar en `Claims` — dato de display con un
solo lector, igual que `email` y `status`.

#### Scenario: GET /me devuelve el display_name real

- **GIVEN** un usuario `active` con `display_name` poblado
- **WHEN** `GET /me`
- **THEN** el body incluye `display_name` con el valor de la fila
- _Verificación pytest:_ `test_get_me_includes_display_name_from_the_database`

#### Scenario: el camino per-request también lo trae, no solo el login

- **GIVEN** ese mismo usuario, resuelto por `user_id` (camino per-request)
- **WHEN** se lee su identidad resuelta
- **THEN** `display_name` coincide con el valor de la fila, igual que en el login
- _Verificación pytest:_ `test_resolve_by_user_id_includes_display_name`

## MODIFIED Requirements

### Requirement: resolucion-de-identidad-por-id-de-usuario

(Previously: cubría que el camino per-request rechaza usuarios inactivos/inexistentes y nunca
activa un `pending`. Se agrega una guarda explícita de que tampoco aprovisiona — la capacidad
nueva de esta capability podría tentar a un futuro cambio a "unificar" ambos caminos.)

`IdentityResolverPort` MUST exponer una resolución por **id de usuario de la aplicación**, además
de la existente por email. MUST devolver la misma `ResolvedIdentity` que la resolución por email —
`user_id`, `org_id`, `status`, `project_ids`, `roles`, `email`, `display_name`, `org_role`— de modo
que el middleware y todo lo que consume `Claims` no cambien.

MUST rechazar con `IdentityResolutionError` cuando: no existe usuario con ese id, `users.status`
no es `active`, o el `iat` recibido es anterior a `users.tokens_valid_from`. Un `iat` ausente MUST
ser un rechazo, no un pase.

MUST NOT escribir, y MUST NOT aprovisionar. La creación de una fila nueva —igual que la activación
de una `pending`— pertenece al login: es el único momento en que existen el email y el
`idp_subject` verificados por el IdP para hacerlo con evidencia. Un `user_id` que no resuelve a
ninguna fila en este camino es un rechazo, nunca un disparador de aprovisionamiento: el `sub` de
un token de sesión propio no prueba nada por sí mismo —a diferencia del `sub` de Google en
`resolve()`— así que tratarlo como señal de aprovisionamiento abriría una vía para que un `sub`
forjado o rancio acuñe un usuario.

MUST resolver los grants efectivos con la MISMA lógica que la resolución por email.

#### Scenario: un usuario activo resuelve a la misma identidad que por email

- **GIVEN** un usuario `active` con grants conocidos
- **WHEN** se lo resuelve por su `user_id` con un `iat` válido
- **AND** se lo resuelve por su `email` con el mismo `iat`
- **THEN** las dos `ResolvedIdentity` son equivalentes en `user_id`, `org_id`, `status`,
  `project_ids`, `roles`, `email`, `display_name` y `org_role`
- _Verificación pytest:_ `test_resolve_by_user_id_matches_resolve_by_email`

#### Scenario: un usuario inactivo es rechazado

- **GIVEN** un usuario con `status = 'inactive'`
- **WHEN** se lo resuelve por `user_id`
- **THEN** lanza `IdentityResolutionError`
- _Verificación pytest:_ `test_resolve_by_user_id_rejects_inactive_user`

#### Scenario: un id inexistente es rechazado, nunca dispara aprovisionamiento

- **GIVEN** un `user_id` que no corresponde a ninguna fila
- **WHEN** se lo resuelve
- **THEN** lanza `IdentityResolutionError`
- **AND** no se crea ninguna fila `users` como consecuencia
- **AND** esto es deliberadamente distinto de `resolve(email=...)`, cuya rama
  `CODE_UNKNOWN_USER` ahora aprovisiona — los dos caminos divergen a propósito acá
- _Verificación pytest:_ `test_resolve_by_user_id_rejects_unknown_id_without_provisioning`

#### Scenario: un iat anterior a tokens_valid_from es rechazado

- **GIVEN** un usuario `active` con `tokens_valid_from` seteado
- **WHEN** se lo resuelve con un `iat` anterior a ese instante
- **THEN** lanza `IdentityResolutionError`
- _Verificación pytest:_ `test_resolve_by_user_id_rejects_stale_iat`

#### Scenario: un iat ausente es rechazado, no ignorado

- **GIVEN** un usuario `active` con `tokens_valid_from` seteado
- **WHEN** se lo resuelve sin `iat`
- **THEN** lanza `IdentityResolutionError`
- _Verificación pytest:_ `test_resolve_by_user_id_rejects_missing_iat`

#### Scenario: la resolución por id NO activa un usuario pending

- **GIVEN** un usuario con `status = 'pending'`
- **WHEN** se lo resuelve por `user_id`
- **THEN** lanza `IdentityResolutionError`
- **AND** la fila sigue en `pending` después de la llamada: no hubo escritura
- _Verificación pytest:_ `test_resolve_by_user_id_does_not_activate_pending`

---

### Requirement: el-piso-de-revocacion-de-un-usuario-nuevo-sale-del-token

> Agregado por el ORQUESTADOR después de que `spec` y `design` corrieran en paralelo: `design`
> encontró este caso y `spec` no podía conocerlo. Sin este requirement, `tasks` no habría generado
> ningún test para él.

El INSERT de auto-aprovisionamiento MUST fijar `users.tokens_valid_from` derivándolo del `iat` del
token que se está por emitir (`to_timestamp(:iat)`), NOT del `DEFAULT now()` de la columna.

Y MUST rechazar el aprovisionamiento cuando el `iat` es `None`, en vez de caer al default: sin `iat`
no hay valor del cual derivar el piso, y aceptarlo dejaría al usuario nuevo con un piso puesto por el
reloj de la base — exactamente lo que este requirement evita.

**El motivo, medido y con una corrección declarada.** La guarda de revocación es
`iat < int(tokens_valid_from.timestamp())` (`identity_adapter.py:243`), o sea que **los dos lados se
truncan al segundo**. Por eso NO existe el problema de precisión de microsegundos que la primera
versión del design afirmaba: probado con la copia exacta de la guarda, una fila creada a `.001`, `.5`,
`.7` o `.999999` de segundo **pasa** en los cuatro casos.

Lo que sí rompe es que `now()` sale del reloj de **Postgres** y el `iat` del reloj del **proceso
Python**. Con la base adelantada ≥1 s respecto de la app, `int(floor)` supera al `iat` y **toda
request de esa sesión responde 401** tras un login exitoso. Medido: 0 s pasa; 1 s, 2 s y 5 s rechazan.

La activación por admin no expone esto porque `_ACTIVATE_PENDING_SQL` no toca `tokens_valid_from`: el
piso quedó fijado mucho antes que el token. **El auto-aprovisionamiento es el primer camino donde la
creación de la fila y la emisión del token son simultáneas**, y por lo tanto el primero donde el
acuerdo entre dos relojes decide si alguien puede usar la aplicación.

Derivar el piso del `iat` no corrige un truncamiento: elimina la dependencia de que dos relojes
coincidan, que es una propiedad que nadie puede garantizar.

#### Scenario: el piso de un usuario nuevo se deriva del iat, no del reloj de la base

- **GIVEN** un login de un `@tekiio.com.ar` sin fila en `users`
- **WHEN** el aprovisionamiento inserta la fila
- **THEN** `users.tokens_valid_from` es igual a `to_timestamp(iat)` del token emitido
- **AND** NO es el `now()` de la transacción
- _Verificación pytest:_ `test_provisioned_user_revocation_floor_comes_from_token_iat`

#### Scenario: con el reloj de la base adelantado, la primera sesión sigue funcionando

- **GIVEN** un reloj de base adelantado varios segundos respecto del que emite el `iat`
- **WHEN** un usuario nuevo se aprovisiona y usa su token
- **THEN** las requests siguientes NO dan 401
- **AND** este escenario falla si el INSERT vuelve a depender del `DEFAULT now()`
- _Verificación pytest:_ `test_provisioned_user_survives_database_clock_ahead_of_app_clock`

#### Scenario: sin iat no se aprovisiona

- **GIVEN** un token verificado cuyo `iat` es `None`
- **WHEN** llega a la rama de aprovisionamiento
- **THEN** lanza `IdentityResolutionError` y NO inserta ninguna fila
- **AND** aceptarlo dejaría el piso a merced del reloj de la base, que es lo que este requirement evita
- _Verificación pytest:_ `test_provisioning_refuses_a_token_without_iat`

---

### Requirement: mobeats-identity-rol-de-lectura-pre-guc

(Previously: el `GRANT SELECT` de `mobeats_identity` sobre `users` era **exactamente**
`{id, org_id, email, status, idp_subject, tokens_valid_from}` —seis columnas— y su escenario de
conjunto exacto citaba `test_mobeats_identity_grant_covers_exactly_six_columns`. La Fase 1 de este
cambio agregó `display_name` al GRANT y renombró ese test a `..._exactly_seven_columns`, así que el
conjunto normativo y la cita quedaron falsos. Se supersede acá en vez de editar el delta de
`identity-authz-and-areas` porque ese cambio ya se embarcó y los deltas de este repo se APILAN
sobre los no archivados.

El riesgo concreto que cierra: un lector que restaurara el conjunto de seis correría
`REVOKE SELECT (display_name)` y rompería el saludo de `GET /me` — la regresión que la pieza de
`display_name` de este mismo cambio existe para cerrar.)

MUST existir el rol de base `mobeats_identity`: `LOGIN`, `NOINHERIT`, `NOSUPERUSER`,
`NOBYPASSRLS`, con `GRANT SELECT` de exactamente `(id, org_id, email, status, idp_subject,
tokens_valid_from, display_name)` sobre `users`, y una política `identity_lookup_users` cuyo
`USING` solo matchea cuando `app.current_org_id` está vacío/ausente.

`display_name` entra por la MISMA razón que `email` en su momento: el token de sesión no lleva
ninguno de los dos (design D4), así que la lectura per-request (`resolve_by_user_id`) es el único
lugar donde el camino autenticado puede obtenerlos, y `GET /me` es su lector. El GRANT es
column-scoped y aditivo: no toca ninguno de los otros seis privilegios.

**Lo que esa política NO garantiza.** `tenant_isolation_users` es preexistente (migración B2), **no
lleva cláusula `TO`** —así que aplica también a este rol— y Postgres hace **OR** de las políticas
permisivas. El predicado efectivo de `mobeats_identity` sobre `users` es por lo tanto
`org_id = GUC` **OR** `GUC IS NULL`, **no** "solo con el GUC vacío". Con el GUC apuntando a un org
real, este rol **sí** ve las filas de ese org. No es exposición en este slice (la conexión de
identidad es un engine físicamente separado, `_lookup` corre **sin** GUC, y las siete columnas son
subconjunto de lo que `mobeats_app` ya lee), pero afirmar la propiedad prolija dejaría un invariante
que la base nunca hizo cumplir. **Angostar `identity_lookup_users` NO cierra la ventana con el GUC
puesto**: la política que habría que mover es `tenant_isolation_users`.

#### Scenario: mobeats_identity no ve nada con un GUC de org que no posee filas

- **GIVEN** una conexión como `mobeats_identity` con `app.current_org_id` seteado a un org **sin
  filas propias**
- **WHEN** se hace `SELECT` sobre `users`
- **THEN** 0 filas (ambas políticas deniegan, por la misma razón inequívoca)
- _Verificación pytest (integración, testcontainers):_ `test_mobeats_identity_sees_nothing_with_org_guc_set`

#### Scenario: con un GUC que SÍ matchea, mobeats_identity ve las filas de ese org

La conducta real de la combinación OR, fijada a propósito para que un cambio futuro no se apoye en
la propiedad que la base no cumple.

- **GIVEN** una conexión como `mobeats_identity` con `app.current_org_id` seteado a un org **que
  tiene filas**
- **WHEN** se hace `SELECT` sobre `users`
- **THEN** ve las filas de **ese** org (vía `tenant_isolation_users`), y **solo** de ese org — una
  fila de otro org sí sería una fuga cross-tenant
- _Verificación pytest (integración, testcontainers):_
  `test_mobeats_identity_with_a_matching_org_guc_sees_that_orgs_users`

#### Scenario: mobeats_app no ve nada sobre users sin el GUC de org puesto

- **GIVEN** una conexión como `mobeats_app` sin `app.current_org_id` seteado
- **WHEN** se hace `SELECT` sobre `users`
- **THEN** 0 filas (la política de `tenant_isolation_users` sigue aplicando; `identity_lookup_users`
  no lleva cláusula `TO mobeats_app`)
- _Verificación pytest:_ `test_mobeats_app_sees_nothing_without_org_guc`

#### Scenario: la migración crea el rol con las columnas exactas otorgadas

- **GIVEN** la migración de S1 más la de este cambio, ambas aplicadas
- **WHEN** se consulta `information_schema.column_privileges` para `mobeats_identity` sobre `users`
- **THEN** el conjunto de columnas con `SELECT` es exactamente `{id, org_id, email, status,
  idp_subject, tokens_valid_from, display_name}`
- **AND** restaurar el conjunto de seis rompería el saludo de `GET /me`, no solo un test
- _Verificación pytest:_ `test_mobeats_identity_grant_covers_exactly_seven_columns`
