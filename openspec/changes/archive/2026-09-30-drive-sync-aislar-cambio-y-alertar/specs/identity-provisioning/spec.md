# Delta for identity-provisioning

Base: `openspec/specs/identity-provisioning/spec.md`. Diseño autoritativo:
`openspec/changes/drive-sync-aislar-cambio-y-alertar/design.md` (D10, D11).

- **MODIFIED** `bootstrap-del-primer-admin-por-comando-cli-idempotente`: piso de revocación sólo cuando
  el tipo cambia de verdad, y una línea de auditoría. La limpieza de Sub-área residual se conserva.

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

**Piso de revocación y auditoría, sólo si el tipo cambia.** Cuando la escritura cambia `is_admin` de
verdad —una fila creada, o un Miembro promovido— el comando MUST, en esa misma escritura, subir
`tokens_valid_from` al piso compartido con `PUT .../admin`
(`api-endpoints §la-linea-de-auditoria-de-cambio-de-rol-tiene-una-sola-forma-para-sus-tres-origenes`):
el Miembro promovido MUST recibir 401 con su token actual y volver a iniciar sesión, igual que en
`put-users-admin-cambia-el-tipo-de-sujeto`. Después del commit MUST emitir exactamente **una** línea
`admin_role_changed` con `via=bootstrap_cli`, `actor_id=none` y el tipo anterior (`absent` si la fila
se creó).

Una corrida que **no** cambia `is_admin` —el email ya es administrador, con o sin Sub-área residual—
MUST NOT subir el piso ni emitir la línea: limpiar sólo una Sub-área residual no es un cambio de tipo,
igual que el no-op de `PUT .../admin`. La limpieza MUST seguir ocurriendo.

El comando MUST configurar el logging estándar del backend antes de escribir: sin eso, una línea
`INFO` de `mobeats_kb.audit` se descarta en silencio en un proceso de script.
(Previously: el bootstrap no tocaba `tokens_valid_from` ni dejaba ninguna línea de auditoría, y no
configuraba el logging; un Miembro promovido conservaba su token viejo con los claims de Miembro.)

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

#### Scenario: promover a un Miembro activo sube el piso y audita una vez

- **GIVEN** un Miembro `active` con un token que hoy pasa, y el logging real leído en el logger raíz, como el dueño no superusuario
- **WHEN** se corre el comando con su email
- **THEN** `tokens_valid_from` sube al piso y ese token recibe 401
- **AND** hay exactamente una línea `admin_role_changed` con `via=bootstrap_cli` y `actor_id=none`
- _Verificación pytest:_ `test_bootstrap_cli_promoting_an_active_member_moves_the_floor_and_audits_once` — **a crear** (`test_bootstrap_admin_cli.py`, `rls_owner_url`)

#### Scenario: repetir sobre un administrador no sube el piso ni audita

- **GIVEN** un email que ya es administrador
- **WHEN** se corre el comando otra vez
- **THEN** `tokens_valid_from` no cambia y no hay ninguna línea `admin_role_changed`
- _Verificación pytest:_ `test_bootstrap_cli_rerun_on_an_admin_neither_moves_the_floor_nor_audits` — **a crear** (mutación exigida: piso sólo ante un cambio)

#### Scenario: limpiar una Sub-área residual no sube el piso ni audita

- **GIVEN** un administrador con una `subarea_id` residual
- **WHEN** se corre el comando con su email
- **THEN** la Sub-área queda en `NULL`, y ni el piso ni la auditoría se mueven
- _Verificación pytest:_ `test_bootstrap_cli_residual_subarea_cleanup_neither_moves_the_floor_nor_audits` — **a crear**

#### Scenario: crear el primer administrador audita con tipo anterior absent

- **GIVEN** ninguna fila para el email, y el logging real leído en el logger raíz
- **WHEN** se corre el comando
- **THEN** hay exactamente una línea `admin_role_changed` con `before_is_admin=absent`
- _Verificación pytest:_ `test_bootstrap_cli_creating_the_first_admin_audits_before_is_admin_absent` — **a crear** (mutación exigida: quitar la configuración del logging)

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
