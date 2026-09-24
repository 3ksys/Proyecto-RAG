# Delta for frontend-auth

Base: `openspec/specs/frontend-auth/spec.md`.

- **MODIFIED** `el-gate-de-acceso-del-frontend-define-acceso-por-tipo-de-sujeto`: cómo se refrescan
  los claims después de un cambio de tipo (`design.md` D3). El gate en sí no cambia: la definición de
  "tiene acceso" es la misma. Se copia entero.

`logout-limpia-token-y-revoca-sesion` **no cambia**: su *"revocar una sesión server-side … es
exclusivamente una acción de ADMIN … nunca algo que el botón de logout del propio usuario dispare"*
sigue cierto. Quien se quita el rol a sí mismo lo hace siendo Admin, por `PUT /users/{user_id}/admin`,
no por el botón de logout.

## MODIFIED Requirements

### Requirement: el-gate-de-acceso-del-frontend-define-acceso-por-tipo-de-sujeto

`authStore.setSession` MUST decidir si la identidad resuelta por `GET /me` puede usar la
aplicacion mirando **el eje de Areas y el sujeto Admin**, y nada mas.

**Definicion de "tiene acceso".** La cuenta MUST estar `active`, Y ADEMAS el sujeto MUST caer en uno
de estos **dos** casos:

1. **Admin** (`is_admin` verdadero). Siempre. El Admin no tiene Area ni Nivel por definicion, y en
   el arranque en frio existe ANTES de que exista cualquier configuracion de accesos: exigirle
   `area_access` no vacio dejaria afuera a la unica persona que puede otorgarselo a los demas.
2. **Sujeto Area+Nivel**: `area_access` presente y no vacio.

Formalmente: `active AND (is_admin OR area_access no vacio)`. La conjuncion con `active` MUST
evaluarse en los dos casos: `is_admin` MUST NOT pasar por encima del ciclo de vida de la cuenta.
Un `area_access` **ausente** de la respuesta MUST tratarse como vacio (denegado), no como
desconocido: fail-closed es la unica lectura segura de un campo que no llego.

**No hay un tercer disyunto, y su retiro es la unidad 2b.5 de este mismo cambio.** Existio uno
—"sujeto del eje viejo", con el conjunto de colecciones del token no vacio— y era deuda con fecha:
sobrevivio solo para que nadie perdiera el login mientras `role_grants` seguia siendo la autoridad de
los endpoints con `require()`. Con `role_grants` dropeada (2b.4) ese conjunto dejo de poblarse y de
viajar en la respuesta de identidad, asi que el disyunto se habria vuelto un **eje muerto decidiendo
el login**: su modo de falla no es un error sino un `[]` que el gate lee como "sin acceso", o sea la
misma expulsion total que el disyunto se agrego para evitar, esta vez sin que nada lo diga. Por eso
el gate MUST NOT leer ningun conjunto de colecciones del sujeto para decidir el acceso, ni siquiera
como disyunto adicional.

Que queden dos disyuntos y no tres NO abre un agujero: este gate no es una decision de autorizacion
—el backend sigue siendo la autoridad final por endpoint, con 403— sino la respuesta a "esta persona
puede usar la aplicacion".

La causa de `no_access` para "sin grant en ningun eje" MUST llamarse `no_access_grants`.
`empty_project_ids` MUST considerarse retirada: nombraba un solo eje y describia un remedio
(`role_grants`) que el modelo nuevo no puebla.

**Los claims se refrescan por re-login, no por un mecanismo nuevo.** Los claims salen de `GET /me`
solo en `setSession`. Un cambio de tipo (`api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto`)
sube el piso de revocación del afectado **en los dos sentidos**, así que su próxima request recibe
401, el cliente limpia la sesión y el login siguiente vuelve a pasar por este gate con el tipo nuevo.
Por eso el frontend MUST NOT agregar un refetch de `GET /me` al recuperar el foco, ante un 403 ni por
temporizador para cubrir este caso: sería un mecanismo nuevo, corriendo para todos los usuarios, para
un evento que la revocación ya cubre. Consecuencias que MUST cumplirse:

- El **promovido** entra como Admin en su login siguiente (disyunto 1), sin Área ni Nivel.
- Aquel a quien se le **quitó el rol** queda sin áreas, así que su login siguiente MUST resolver
  `no_access` con causa `no_access_grants` hasta que se le asigne Área y Nivel.
- Quien se **quita el rol a sí mismo** no espera a una próxima request: su sesión MUST limpiarse
  (`authStore.clear()`) al confirmarse el cambio
  (`frontend-app-shell §el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`).
(Previously: el requirement no decía cómo se refrescan los claims porque el tipo de sujeto no podía
cambiar mientras la sesión vivía.)

#### Scenario: un Admin sin areas entra igual (control positivo del disyunto 1)

- **GIVEN** `GET /me` que responde `status: 'active'`, `is_admin: true`, `level: null` y `area_access: []`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: true }` y `status` es `'authed'`
- _Verificacion vitest:_ `test_set_session_admits_an_admin_without_areas_or_projects` — test
  EXISTENTE (`apps/frontend/tests/unit/stores/authStore.test.ts:237`), sin cambios. Es también el
  login siguiente de un promovido

#### Scenario: asignar Area y Nivel desbloquea al sujeto (control positivo del disyunto 2)

- **GIVEN** `GET /me` que responde `status: 'active'`, `is_admin: false` y `area_access` con al menos un area
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: true }` y `status` es `'authed'`
- _Verificacion vitest:_ `test_set_session_admits_a_level_subject_with_area_access_and_no_projects` —
  test EXISTENTE (`:256`), sin cambios. El nombre conserva `_and_no_projects` a proposito: nombra el
  caso de negocio —"el sujeto no tiene ninguna coleccion asignada"— que es exactamente el que el gate
  viejo expulsaba

#### Scenario: un Miembro sin `area_access` y que no es Admin NO tiene acceso

Este escenario **invierte** al que decia "un usuario del eje viejo no pierde el login". La inversion
es el punto de la unidad 2b.5: dejar el escenario viejo verde habria exigido conservar un eje muerto
decidiendo el login. Es también el login siguiente de alguien a quien se le quitó el rol.

- **GIVEN** `GET /me` que responde `status: 'active'`, `is_admin: false`, `level: null` y `area_access: []`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: false, reason: 'no_access', cause: 'no_access_grants' }`
- **AND** `status` es `'anon'` y `claims` queda en `null` (la sesion se limpia, no se degrada)
- _Verificacion vitest:_ `test_set_session_denies_a_member_without_area_access` — test EXISTENTE
  (`:273`), **reapuntado** desde
  `test_set_session_still_admits_a_legacy_role_grants_user_without_area_access`, cuya asercion es
  exactamente la que se invierte

#### Scenario: `is_admin` ausente en la respuesta se lee como denegado, no como desconocido

Control del fail-closed del campo faltante, y distinto del anterior: ahi `is_admin` llega en `false`
explicito; aca **no llega**. Sin este escenario, una lectura truthy laxa (`me.is_admin` en vez de
`me.is_admin === true`) o un default optimista pasan el escenario de arriba y dejan entrar a
cualquiera contra una api que todavia no emite el campo.

- **GIVEN** `GET /me` que responde `status: 'active'` y `area_access: []`, **sin** la clave `is_admin`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: false, reason: 'no_access', cause: 'no_access_grants' }` y `status` es `'anon'`
- _Verificacion vitest:_ `test_set_session_no_access_when_no_axis_grants_anything` — test EXISTENTE
  (`:213`), sin cambios

#### Scenario: `is_admin` no pasa por encima del ciclo de vida de la cuenta

- **GIVEN** `GET /me` que responde `status: 'inactive'` con `is_admin: true`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: false, reason: 'no_access', cause: 'inactive_status' }`
- _Verificacion vitest:_ `test_set_session_denies_an_inactive_admin`

#### Scenario: la sesión revocada por un cambio de tipo se limpia en la próxima request

- **GIVEN** una sesión cuyo token quedó por debajo del piso de revocación por un cambio de tipo
- **WHEN** el cliente de API hace cualquier request y recibe 401
- **THEN** la sesión se limpia y no se intenta ninguna renovación
- _Verificacion vitest:_ comparte propiedad con `test_api_client_clears_and_attempts_no_renewal_on_401`
  (`tests/unit/lib/api/client.test.ts:159`) — test EXISTENTE, sin cambios. Del lado del backend, el 401
  lo fija `test_put_admin_role_revokes_older_tokens_on_promote_and_on_demote` (`api-endpoints`)

#### Scenario: quitarse el rol a uno mismo limpia la sesión sin esperar otra request

- **GIVEN** un Admin que se quita el rol a sí mismo y el backend responde 200
- **WHEN** la mutación resuelve, con o sin el modal todavía montado
- **THEN** `authStore.clear()` se llama y `status` deja de ser `'authed'`
- _Verificacion vitest:_ comparte propiedad con
  `test_use_set_admin_role_self_demotion_clears_the_session_even_after_unmount` (`frontend-app-shell`)
