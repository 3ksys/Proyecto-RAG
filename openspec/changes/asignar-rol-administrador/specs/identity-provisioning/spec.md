# Delta for identity-provisioning

Base: `openspec/specs/identity-provisioning/spec.md`.

- **MODIFIED** `bootstrap-del-primer-admin-por-comando-cli-idempotente`: la nota `:375-377` sigue siendo
  cierta (promover exige un Admin previo), pero decía "único camino" sin decir que es el del **primer**
  Admin; los siguientes llegan por `POST /users` o por `PUT /users/{user_id}/admin`
  (`proposal.md` C1, C2). Se copia entero. En la limpieza post-4R se agrega que, si el email ya es un
  Miembro con Nivel, el comando lo promueve limpiando Nivel y Sub-área (RESILIENCE-003).
- **MODIFIED** `aprovisionamiento-self-service-en-el-primer-login`: el párrafo `:571-573` afirma que
  asignar Área y Nivel *"es una acción auditada"*. **Es falso hoy y sigue siéndolo después de este
  cambio**: la auditoría por log cubre solo el cambio de **tipo** de sujeto, no el `PATCH`
  (`design.md` D8, que corrige el mismo texto en `identity_adapter.py:300` y
  `test_identity_provisioning.py:1279`). Solo cambia esa oración; el resto se copia textual.

`revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist` **no cambia**: `PUT /users/{user_id}/admin`
es un escritor más de `tokens_valid_from` y lo cumple tal como está escrito.

## MODIFIED Requirements

### Requirement: bootstrap-del-primer-admin-por-comando-cli-idempotente

MUST existir un comando de CLI (siguiendo el molde de `scripts/seed_tenant.py`) que cree el primer
usuario **administrador** con un email dado. MUST ser idempotente: correrlo dos veces sobre el
mismo email MUST NOT crear una fila duplicada ni fallar con un 500 de constraint — `users.email` es
`UNIQUE`.

El usuario creado MUST quedar marcado como administrador (sujeto Admin), MUST NOT recibir Área,
Sub-área ni Nivel (§3: los tipos son mutuamente excluyentes), y MUST quedar alcanzado por los 6
permisos de administración vigentes del rol, incluido el **permiso mínimo no destildable** —
`seis-permisos-de-administracion-con-minimo-no-destildable` en `level-access-grants`. Sin esa
garantía, el bootstrap puede producir un sistema sin ningún camino de vuelta desde la UI.

Si el email ya existe como Miembro —con Área, Sub-área y Nivel o sin ellos— el comando MUST marcarlo
como administrador **y** dejar `level_id` y `subarea_id` en `NULL` en la misma escritura, sin tocar su
`status`. Es el camino de **recuperación** cuando una organización se queda sin Admins, y ahí el
candidato natural es un Miembro que ya trabaja en ella: sin esa limpieza, `users_subject_shape`
rechaza la escritura y el camino falla justo cuando hace falta. La Sub-área no la cubre el CHECK, así
que su limpieza MUST sostenerla el comando.

El bootstrap es el camino del **primer** administrador, no de todos. Los siguientes MUST llegar
desde la aplicación, por un Admin ya existente: creados como administradores
(`api-endpoints §post-users-crea-usuario-pending-con-area-y-nivel-o-admin`) o promovidos desde un
usuario existente (`api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto`). Los dos exigen un
sujeto Admin previo, así que ninguno reemplaza al bootstrap en el arranque en frío.
(Previously: la nota decía que el bootstrap era *"el único camino para que exista el primer sujeto con
capacidad de asignar sujetos"* sin nombrar los caminos de los administradores siguientes; el alta con
`is_admin=true` ya existía y la promoción no.)

> Este requirement gana importancia con el delta: como el aprovisionamiento self-service ya no
> concede nada, **el bootstrap CLI pasa a ser el único camino para que exista el primer sujeto con
> capacidad de asignar sujetos**. Antes era una conveniencia; ahora es el arranque en frío. Sigue
> siendo cierto con la promoción desde la UI: promover exige un Admin que ya exista.

#### Scenario: el bootstrap crea el primer administrador en pending

- **GIVEN** ninguna fila en `users`
- **WHEN** se corre el comando con un email dado
- **THEN** existe una fila `status='pending'` marcada como administrador
- **AND** NO tiene Área, Sub-área ni Nivel asignados
- _Verificación pytest:_ `test_bootstrap_cli_creates_first_admin_pending_without_area_or_level` — test EXISTENTE, renombrado (el cuerpo ya aseveraba `is_admin is True` / `level_id is None` / `subarea_id is None` desde PR2b; solo el nombre de la función seguía diciendo `_with_org_grant`, así que fue rename puro, no reescritura)

#### Scenario: correr el bootstrap dos veces sobre el mismo email es idempotente

- **GIVEN** el comando ya corrido una vez para un email
- **WHEN** se corre de nuevo con el mismo email
- **THEN** no se crea una segunda fila y el comando no falla con un error de constraint
- _Verificación pytest:_ `test_bootstrap_cli_rerun_on_existing_email_is_idempotent` — test EXISTENTE, sin cambios

#### Scenario: el bootstrap promueve a un Miembro existente con Nivel, limpiando su sujeto

- **GIVEN** un Miembro `active` con Área, Sub-área y Nivel
- **WHEN** se corre el comando con su email
- **THEN** el comando termina sin error, la fila queda administrador con Nivel y Sub-área en `NULL`, y sigue `active`
- _Verificación pytest:_ `test_bootstrap_cli_promotes_an_existing_member_with_a_level_clearing_the_subject`

#### Scenario: el administrador del bootstrap puede llegar a la pantalla de configuración

- **GIVEN** el primer administrador creado por el bootstrap, ya activado
- **WHEN** navega a la configuración de permisos de Admin
- **THEN** la pantalla carga (permiso mínimo no destildable)
- _Verificación pytest:_ `test_bootstrap_admin_can_reach_admin_config_screen` — creado en `test_identity_provisioning.py` (CLI real + primer login vía `adapter.resolve`, no una fila insertada a mano). Cierra el arranque en frío: sin este escenario, un bootstrap que no concede el mínimo produce un sistema inarrancable

#### Scenario: el administrador del bootstrap, ya activo, promueve a un segundo administrador

- **GIVEN** el administrador del bootstrap, ya activado, y un Miembro existente
- **WHEN** lo promueve por `PUT /users/{user_id}/admin`
- **THEN** la organización tiene dos administradores, y el segundo no pasó por el bootstrap
- _Verificación pytest:_ comparte propiedad con `test_put_admin_role_promote_clears_level_and_subarea_and_returns_the_listing_shape` (`api-endpoints`)

### Requirement: aprovisionamiento-self-service-en-el-primer-login

`resolve()` MUST provisionar, en vez de rechazar, un `email` verificado por el IdP que no tiene
fila en `users` (hoy la rama `CODE_UNKNOWN_USER`). El INSERT MUST ocurrir DENTRO de la misma
transacción `mobeats_app` que la rama de usuario existente ya abre — no una segunda transacción
ni un segundo método de puerto — para que `_effective_permissions` siga siendo una única
implementación de "qué puede ver esta persona" para los dos caminos.

La fila nueva MUST insertarse directamente como `status='active'`, con el `idp_subject`
verificado y `activated_at=now()` (Decisión B): el subject ya fue probado ANTES de que la fila
exista, así que `pending` —que codifica "invitado, aún no probado"— no aplica acá.

**El grant por default MUST ser el conjunto vacío.** Un usuario auto-aprovisionado MUST quedar
**sin sujeto asignado**: sin Área, sin Nivel y sin marca de administrador, y por lo tanto sin
ninguna fila de acceso de contenido y sin ningún permiso nombrado. MUST NOT recibir un grant de
alcance `org` ni ningún otro acceso amplio. La marca `granted_via='self_service'` MUST conservarse
para los grants que un Admin le asigne después, porque sigue siendo la única forma de distinguir el
origen sin depender de la coincidencia implícita `granted_by IS NULL` (Decisión A).
(Previously: el default era `scope_type='org'`, `role='viewer'`, `granted_via='self_service'`, con
un invariante en prosa que declaraba ese default seguro **solo** hasta la primera ingesta
restringida.)

`org_id` MUST resolverse desde un campo de `Settings` validado junto con `google_workspace_hd`
(no una tabla). `display_name` (columna `NOT NULL`) MUST poblarse con el claim `name` del perfil
verificado cuando esté presente, y con la parte local del email cuando no lo esté.

**El invariante de `:505-510` queda SATISFECHO por eliminación de su causa, no por implementar el
modelo.** El disparador que ese texto nombraba —la primera ingesta restringida— deja de importar
porque ya no hay un default que expanda. Un usuario recién aprovisionado consulta en modo General
sobre un conjunto vacío y recibe 0 chunks sin error, que es la degradación que
`general-query-scope` fija. **La fricción es deliberada**: alguien tiene que asignarle Área y
Nivel, y esa asignación es una acción deliberada de un Admin (UC-R1), no un efecto colateral de
loguearse. La asignación de Área y Nivel **no** deja una línea de auditoría; la auditoría por log
cubre solo el cambio de **tipo** de sujeto (`api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto`
y el alta de un administrador).
(Previously, en este párrafo: *"esa asignación es una acción auditada de un Admin"*, que era falso: el
`PATCH` que la asigna nunca emitió ningún registro.)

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

#### Scenario: un email verificado sin fila se aprovisiona activo y sin ningún acceso

- **GIVEN** un token con `hd`/`email_verified` válidos y un email sin fila en `users`
- **WHEN** se resuelve la identidad
- **THEN** existe una fila `users` con `status='active'`, `idp_subject` = el `sub` del token, y
  `display_name` tomado del claim `name`
- **AND** NO existe ninguna fila de grant de contenido para ese usuario
- **AND** su conjunto resuelto de colecciones accesibles es vacío
- **AND** la request continúa sin 401
- _Verificación pytest (integración, testcontainers):_
  `test_login_unknown_email_provisions_active_user_with_self_service_grant` — test EXISTENTE, **a reescribir y renombrar** a `test_login_unknown_email_provisions_active_user_without_any_grant`. El nombre viejo afirma que se crea un grant, que es exactamente lo que este delta prohíbe

#### Scenario: sin claim name, display_name cae a la parte local del email

- **GIVEN** un token verificado sin claim `name`
- **WHEN** se aprovisiona
- **THEN** `display_name` es la parte local del email, nunca `NULL`
- _Verificación pytest:_ `test_provisioning_falls_back_to_email_local_part_when_name_claim_is_absent` — test EXISTENTE, sin cambios

#### Scenario: una collection creada después del aprovisionamiento NO es visible para el usuario nuevo

Este escenario es el **inverso exacto** del que reemplaza, y esa inversión es el punto: el
mecanismo que antes demostraba por qué el default dejaba de ser seguro ahora demuestra que ya no
expande.

- **GIVEN** un usuario recién aprovisionado, sin sujeto asignado
- **WHEN** se crea una collection nueva en ese org, sin ningún grant adicional
- **THEN** el usuario NO la ve en su conjunto de colecciones accesibles
- **AND** una consulta en modo General le devuelve 0 chunks, sin error
- _Verificación pytest:_ `test_self_service_user_does_not_see_collections_created_after_provisioning`
  (`test_identity_provisioning.py:1315`) — test EXISTENTE, reapuntado desde
  test_self_service_viewer_sees_collections_created_after_provisioning (invertido: el fail-open se
  cerró). **MUST NOT borrarse**: es el único test que prueba la propiedad de no-expansión, y
  borrarlo dejaría el fail-open sin guardia

#### Scenario: un token que falla la verificación criptográfica nunca crea una fila

- **GIVEN** un token con `email_verified=false` o con `hd` distinto del configurado
- **WHEN** se intenta el login
- **THEN** HTTP 401 y CERO filas nuevas en `users`
- **AND** el aprovisionamiento no es un segundo punto de entrada: es inalcanzable sin pasar antes
  por la verificación criptográfica
- _Verificación pytest (integración):_ `test_login_with_failed_crypto_checks_never_creates_a_user_row` — test EXISTENTE, sin cambios

#### Scenario: dos primeros logins concurrentes para el mismo email producen una sola fila

- **GIVEN** dos requests concurrentes de login para el mismo email nuevo, mismo `sub`
- **WHEN** ambas intentan aprovisionar
- **THEN** exactamente una fila `users` existe al final
- **AND** ninguna de las dos requests recibe 500
- _Verificación pytest (integración, dos sesiones concurrentes):_ `test_concurrent_first_logins_for_the_same_new_email_create_exactly_one_user` — test EXISTENTE, **a modificar** (hoy asevera además que existe un `role_grants`; esa aserción se retira)

#### Scenario: la carrera contra una fila pending creada por un admin activa esa fila, no falla

El perdedor de la carrera no siempre es "otro login self-service" — puede ser un admin creando la
fila por `POST /users` en el mismo instante.

- **GIVEN** un admin crea una fila `pending` para un email justo mientras esa persona hace su
  primer login con Google
- **WHEN** el aprovisionamiento self-service colisiona contra esa fila
- **THEN** la request de login termina activando la fila `pending` (`status='active'`,
  `idp_subject` seteado), en vez de fallar
- **AND** el sujeto que el admin le asignó (Área+Nivel o administrador) se conserva — el camino
  self-service MUST NOT sobreescribirlo con el default vacío
- _Verificación pytest (integración):_ `test_provisioning_race_against_a_concurrently_admin_created_pending_row_activates_it` — test EXISTENTE, **a modificar** (agregar la aserción de que el sujeto asignado sobrevive)

#### Scenario: la recuperación es idéntica sin importar cuál índice único disparó

- **GIVEN** una colisión reportada por el índice de `idp_subject` en vez del de `email` (mismo
  email, mismo sub, pero Postgres evalúa ese índice primero)
- **WHEN** se recupera
- **THEN** el resultado es idéntico al de la colisión por email: una sola fila, sin 500
- **AND** esto prueba que la recuperación no asume cuál de los dos índices disparó
- _Verificación:_ escenario EXISTENTE, sin cambios
