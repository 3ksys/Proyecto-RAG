# Delta for identity-provisioning

> **Capacidad nueva.** No existe `openspec/specs/identity-provisioning/spec.md` antes de este
> cambio — todo este archivo es `## ADDED Requirements`. Cubre el ciclo de vida de `users`, el rol
> `mobeats_identity`, la resolución de permisos a tres niveles de alcance, la revocación por estado
> y el bootstrap del primer admin. Trazabilidad: `design.md` §1.1, §2, §4, §5, §7 (S1/S7 bootstrap).
> **Fuera de alcance de este archivo:** el mail de invitación de D6 — no entra en este ciclo (razón:
> la plantilla vive en el user pool de Cognito, que se retira en S2; Google Workspace no invita apps
> de terceros; SES sería alcance de infra nuevo con acceso AWS que este ciclo no tiene). D6 funciona
> sin mail: el admin crea la fila, el usuario entra con Google, `pending` se resuelve en el primer
> login. Follow-up declarado, no un hueco.

## ADDED Requirements

### Requirement: ciclo-de-vida-de-usuario-por-estado-y-busqueda-por-email

El backend MUST resolver la identidad buscando en `users` por **email verificado** del IdP, nunca
por subject. El resultado MUST seguir la tabla de D6: sin fila → 401; `pending` → activa la fila
(`status='active'`, guarda `idp_subject`, setea `activated_at`) en ese mismo login y continúa;
`active` → continúa; `inactive` → 401.

#### Scenario: email sin fila en users es rechazado

- **GIVEN** un ID token con `email_verified=true` y un email sin fila en `users`
- **WHEN** se resuelve la identidad
- **THEN** HTTP 401
- _Verificación pytest:_ `test_login_unknown_email_returns_401`

#### Scenario: usuario pending se activa en el primer login exitoso

- **GIVEN** una fila `status='pending'`, `idp_subject=NULL` para ese email
- **WHEN** se resuelve la identidad con un `sub` de Google
- **THEN** la fila queda `status='active'`, `idp_subject` = ese `sub`, `activated_at` seteado
- **AND** la request continúa (no 401)
- _Verificación pytest (integración, testcontainers):_ `test_login_pending_user_activates_and_stores_idp_subject`

#### Scenario: usuario inactive es rechazado

- **GIVEN** una fila `status='inactive'`
- **WHEN** se resuelve la identidad
- **THEN** HTTP 401
- _Verificación pytest:_ `test_login_inactive_user_returns_401`

#### Scenario: usuario active con subject ya asignado y distinto es rechazado

- **GIVEN** una fila `active` con `idp_subject = "sub-A"`
- **WHEN** llega un token con `sub = "sub-B"` para el mismo email
- **THEN** HTTP 401 (el email no prueba identidad si el subject no coincide)
- _Verificación pytest:_ `test_login_active_user_with_mismatched_subject_returns_401`

#### Scenario: usuario active sin subject registrado es rechazado (coincidencia POSITIVA)

La guarda de subject MUST exigir coincidencia **positiva** (`idp_subject == sub`), no ausencia de
discrepancia. Una guarda de la forma `idp_subject is not None and idp_subject != sub` cortocircuita
sobre el NULL y **concede identidad resuelta, con `project_ids` y `roles`, para CUALQUIER `sub`** —
falla ABIERTA. Esta es la mitad de código de una defensa en dos capas.

- **GIVEN** una fila `status='active'` con `idp_subject IS NULL`
- **WHEN** llega un token con cualquier `sub`
- **THEN** HTTP 401
- _Verificación pytest (unit, fila entregada a mano):_
  `test_active_row_with_null_idp_subject_rejects_any_subject`

#### Scenario: la base hace imposible el estado `active` sin `idp_subject`

La otra mitad de la defensa. La capa de código es la que se olvida; la de base es la que no.

- **GIVEN** la migración de S1 aplicada
- **WHEN** un escritor intenta `INSERT` o `UPDATE` de una fila con `status='active'` y
  `idp_subject IS NULL`
- **THEN** Postgres MUST rechazar la escritura por la constraint
  `users_active_requires_idp_subject`
- _Verificación pytest (integración, testcontainers):_
  `test_active_row_without_idp_subject_is_rejected_by_the_database`

---

### Requirement: mobeats-identity-rol-de-lectura-pre-guc

MUST existir el rol de base `mobeats_identity`: `LOGIN`, `NOINHERIT`, `NOSUPERUSER`,
`NOBYPASSRLS`, con `GRANT SELECT` de exactamente `(id, org_id, email, status, idp_subject,
tokens_valid_from)` sobre `users`, y una política `identity_lookup_users` cuyo `USING` solo matchea
cuando `app.current_org_id` está vacío/ausente.

**Lo que esa política NO garantiza.** `tenant_isolation_users` es preexistente (migración B2), **no
lleva cláusula `TO`** —así que aplica también a este rol— y Postgres hace **OR** de las políticas
permisivas. El predicado efectivo de `mobeats_identity` sobre `users` es por lo tanto
`org_id = GUC` **OR** `GUC IS NULL`, **no** "solo con el GUC vacío". Con el GUC apuntando a un org
real, este rol **sí** ve las filas de ese org. No es exposición en este slice (la conexión de
identidad es un engine físicamente separado, `_lookup` corre **sin** GUC, y las seis columnas son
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

> **SUPERSEDIDO** por `## MODIFIED Requirements` →
> `Requirement: mobeats-identity-rol-de-lectura-pre-guc` en
> `openspec/changes/self-service-tekiio-provisioning/specs/identity-provisioning/spec.md`.
> Ese cambio agregó `display_name` al GRANT: el conjunto normativo son **siete** columnas y el
> test se llama `test_mobeats_identity_grant_covers_exactly_seven_columns`. El nombre citado abajo
> ya no resuelve a ningún test, y restaurar el conjunto de seis correría
> `REVOKE SELECT (display_name)` y rompería el saludo de `GET /me`. Se conserva el texto original
> como registro de lo que se embarcó en ESTA capa.

- **GIVEN** la migración de S1 aplicada
- **WHEN** se consulta `information_schema.column_privileges` para `mobeats_identity` sobre `users`
- **THEN** el conjunto de columnas con `SELECT` es exactamente `{id, org_id, email, status,
  idp_subject, tokens_valid_from}`
- _Verificación pytest:_ `test_mobeats_identity_grant_covers_exactly_six_columns`

---

### Requirement: resolucion-de-permisos-a-tres-niveles-mas-especifico-gana

La resolución de identidad MUST expandir los `role_grants` del usuario a `(collection_id, role)`
por los tres niveles de alcance (`org`, `area`, `collection`) y, ante colisión, MUST ganar el
alcance **más específico** (`collection > area > org`) — nunca el rol más permisivo. El resultado
alimenta `claims.project_ids` y `claims.roles`, que `RbacService` sigue consumiendo sin cambios.

#### Scenario: un grant de collection más específico degrada un grant de org más amplio

- **GIVEN** un usuario con grant `('org', NULL, 'org_admin')` y grant `('collection', 'c1',
  'viewer')`
- **WHEN** se resuelve su rol efectivo sobre `c1`
- **THEN** es `viewer`, no `org_admin`
- _Verificación pytest (unit, función pura):_ `test_collection_scope_wins_over_org_scope_even_if_less_permissive`

#### Scenario: un grant de área se expande al conjunto de collections del área

- **GIVEN** un área con dos collections y un grant `('area', area_id, 'analyst')`
- **WHEN** se resuelve
- **THEN** `claims.project_ids` incluye las dos collections con rol `analyst`
- _Verificación pytest:_ `test_area_grant_expands_to_its_collections`

#### Scenario: un grant de org sin grants más específicos cubre todas las collections del org

- **GIVEN** un usuario con solo `('org', NULL, 'viewer')` y tres collections en el org
- **WHEN** se resuelve
- **THEN** `claims.project_ids` incluye las tres, todas con rol `viewer`
- _Verificación pytest:_ `test_org_grant_covers_all_org_collections_when_no_more_specific_grant`

---

### Requirement: get-me-resuelve-identidad-permisos-y-colecciones-desde-la-base

`GET /me` MUST autorizar solo con `Depends(get_current_claims)` (sin `require()`) y devolver la
identidad del llamante — `org_id`, `status`, `project_ids`, `roles` — resuelta desde la BD, no del
token. MUST adelantarse a S1 para que el frontend pueda migrar antes de que Google deje de emitir
claims custom.

#### Scenario: GET /me devuelve la resolución de la base, no del token

- **GIVEN** un usuario con grants de BD que difieren de los claims custom todavía presentes en el
  token de Cognito
- **WHEN** `GET /me`
- **THEN** el body refleja los grants de BD
- _Verificación pytest:_ `test_get_me_reflects_database_grants_not_token_claims`

#### Scenario: GET /me sin autenticación responde 401

- **GIVEN** una request sin `Authorization`
- **WHEN** `GET /me`
- **THEN** HTTP 401
- _Verificación pytest:_ `test_get_me_without_token_returns_401`

---

### Requirement: activacion-idempotente-de-usuario-pending-bajo-concurrencia

La activación de un usuario `pending` MUST ser un `UPDATE ... WHERE id=:id AND status='pending'
RETURNING id` condicional; si devuelve 0 filas, MUST releerse el estado en vez de asumir fallo.

#### Scenario: dos requests concurrentes del mismo usuario pending activan sin duplicar ni fallar

- **GIVEN** dos sesiones concurrentes resolviendo el mismo usuario `pending` con el mismo `sub`
- **WHEN** ambas ejecutan la activación
- **THEN** exactamente una ejecuta el `UPDATE` condicional con éxito y la otra relee `status='active'`
  con el mismo `idp_subject` y continúa sin error

#### Scenario: dos requests concurrentes con `sub` DISTINTOS producen un rechazo limpio, no un 500

El riesgo que `design.md` R2 nombra no es el escenario de arriba —con el mismo `sub` la
aserción del perdedor es trivialmente cierta— sino **dos `sub` distintos** sobre la misma fila:
el modo de falla a descartar es una violación de `UNIQUE (idp_subject)` emergiendo como 500 en
vez del 401 que corresponde.

- **GIVEN** dos sesiones concurrentes resolviendo el mismo usuario `pending` con `sub` **distintos**
- **WHEN** ambas ejecutan la activación
- **THEN** exactamente una queda `active` con su `idp_subject`, y la otra MUST recibir
  `IdentityResolutionError` (→ 401), **nunca** un error de base de datos escapando como 500
- _Verificación pytest (integración, dos sesiones):_
  `test_concurrent_pending_activation_with_two_distinct_subjects`

---

### Requirement: revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist

Desactivar una persona (`UPDATE users SET status='inactive'`) MUST producir 401 en el próximo
request, sin depender de la vida del token. `UPDATE users SET tokens_valid_from = now()` MUST
invalidar cualquier token con `iat < tokens_valid_from`, incluso si la persona sigue `active`.

#### Scenario: desactivar a una persona bloquea su próximo request sin logout

- **GIVEN** un usuario `active` con un token válido y no expirado
- **WHEN** un admin hace `UPDATE users SET status='inactive'` y el usuario reintenta con el mismo
  token
- **THEN** HTTP 401
- _Verificación pytest (integración):_ `test_deactivating_user_blocks_next_request_without_logout`

#### Scenario: tokens_valid_from invalida un token con iat anterior sin desactivar a la persona

- **GIVEN** un usuario `active` con `tokens_valid_from = T`
- **WHEN** llega un token con `iat < T`
- **THEN** HTTP 401
- **AND** un token nuevo con `iat >= T` pasa
- _Verificación pytest (integración):_ `test_tokens_valid_from_invalidates_older_iat_tokens`

#### Scenario: un token SIN `iat` no puede saltear la revocación (fail-closed)

**Actualizado por S2 (`design.md` §5): `oidc_adapter.py` ahora valida con `require_iat: True`** — el
endurecimiento que este mismo escenario anticipaba como "alcance de S2" ya aterrizó (ver delta de
`oidc-jwks-validation`, requirement `require-iat-obligatorio-para-la-revocacion-por-tokens-valid-from`).
Un token sin `iat` MUST ser rechazado ya en la capa de criptografía, antes de llegar al resolver.

Este escenario sigue vivo como **defensa en profundidad, no redundancia decorativa**: prueba el
resolver de forma AISLADA, con un `iat=None` construido a mano (nunca un token real, que el
adaptador ya rechaza antes) — exactamente lo que exige la guarda que sobrevive en
`identity_adapter.py`. Las dos capas son deliberadas: si un refactor futuro relaja `require_iat` en
el adaptador OIDC, esta guarda sigue cerrando la ventana sin que nadie tenga que acordarse de las
dos a la vez.

- **GIVEN** un usuario con `tokens_valid_from` seteado (siempre, por el default de la columna)
- **WHEN** `PostgresIdentityAdapter.resolve` recibe `iat=None` directamente (bypaseando el
  adaptador OIDC, que ya no deja pasar este caso)
- **THEN** `IdentityResolutionError` — MUST rechazarse, no omitir el chequeo
- **AND** esto es defensa en profundidad respecto del `require_iat: True` del adaptador OIDC, no un
  sustituto — las dos capas se mantienen deliberadamente
- _Verificación pytest (unit, fila entregada a mano):_
  `test_missing_iat_is_rejected_when_tokens_valid_from_is_set`

---

### Requirement: la-conexion-de-identidad-se-verifica-en-el-arranque

`IDENTITY_DATABASE_URL` MUST NOT tener un default no vacío: un valor vacío o en blanco MUST ser un
error de arranque, **no** un default silencioso (design §8 R3). Esto es lo OPUESTO a
`reconciler_database_url`, que es vacío a propósito porque ese rol se crea `NOLOGIN` y un entorno
sin cablear es su estado esperado; `mobeats_identity` está en el camino caliente de **cada** request
protegido.

Además, el arranque de la API MUST **abrir** una conexión con el rol `mobeats_identity` y fallar
ruidosamente si no puede. `create_async_engine` es **lazy**: construir el engine no prueba nada. Sin
esta verificación, un rol dejado `NOLOGIN`, con la password equivocada o sin sus `GRANT` de columnas
pasaba el deploy en silencio y aparecía en el primer request real de un usuario como un 401
genérico — el mismo síntoma que un token inválido.

#### Scenario: IDENTITY_DATABASE_URL vacío es un error de arranque

- **GIVEN** `IDENTITY_DATABASE_URL` vacío o solo espacios
- **WHEN** se construye `Settings`
- **THEN** MUST fallar con `ValidationError` nombrando la variable
- **AND** `RECONCILER_DATABASE_URL` MUST seguir aceptando vacío (la asimetría es el punto)
- _Verificación pytest (unit):_ `test_empty_identity_database_url_is_rejected`,
  `test_blank_identity_database_url_is_rejected`,
  `test_identity_database_url_default_is_empty`,
  `test_reconciler_database_url_stays_optional`

#### Scenario: el arranque abre una conexión de identidad y aborta si falla

- **GIVEN** un rol `mobeats_identity` inalcanzable (sin `LOGIN`, password equivocada, sin grants)
- **WHEN** corre el `lifespan` de la API
- **THEN** MUST levantar un error que nombre el rol y `IDENTITY_DATABASE_URL`, abortando el arranque
- **AND** la verificación MUST correr **antes** de crear el pool de Arq, para que un rol mal
  configurado se reporte como sí mismo y no detrás de una falla de Valkey
- _Verificación pytest (unit):_ `test_lifespan_opens_an_identity_connection_at_startup`,
  `test_lifespan_fails_loudly_when_the_identity_connection_is_refused`,
  `test_identity_check_runs_before_the_arq_pool_is_created`,
  `test_identity_failure_message_names_the_role`

---

### Requirement: bootstrap-del-primer-admin-por-comando-cli-idempotente

MUST existir un comando de CLI (siguiendo el molde de `scripts/seed_tenant.py`) que cree el primer
usuario `org_admin` con un email dado. MUST ser idempotente: correrlo dos veces sobre el mismo
email MUST NOT crear una fila duplicada ni fallar con un 500 de constraint — `users.email` es
`UNIQUE`.

#### Scenario: el bootstrap crea el primer admin

- **GIVEN** ninguna fila en `users`
- **WHEN** se corre el comando con un email dado
- **THEN** existe una fila `status='pending'`, con un grant `('org', NULL, 'org_admin')`
- _Verificación pytest:_ `test_bootstrap_cli_creates_first_admin_pending_with_org_grant`

#### Scenario: correr el bootstrap dos veces sobre el mismo email es idempotente

- **GIVEN** el comando ya corrido una vez para un email
- **WHEN** se corre de nuevo con el mismo email
- **THEN** no se crea una segunda fila y el comando no falla con un error de constraint
- _Verificación pytest:_ `test_bootstrap_cli_rerun_on_existing_email_is_idempotent`
