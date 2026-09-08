# Delta: frontend-auth

> **Cambio:** `areas-niveles-proyectos-mvp1`. Delta obligatorio por el retiro del enum `Role`.
> `openspec/specs/frontend-auth/spec.md:644-660` define `useCan` como el **espejo literal** de la
> matriz del backend, listando los 5 valores del enum con sus tiers. Es el segundo mayor daño
> después de `rbac-authorization`: si el backend retira la matriz y este espejo queda, el frontend
> autoriza contra una tabla que ya no existe, y el requirement se contradice a sí mismo.
> **Secciones NO normativas:** `Destino de cada test citado`.
>
> **Ampliación de la pasada de specs del bloque 5.** El 4R encontró que el requirement ADDED del
> gate de acceso conservaba el disyunto del eje viejo —que la unidad 2b.5 ya había retirado del
> código— y citaba un test que hoy asevera lo contrario. Al grepear por **requirement** y no por
> capacidad apareció un tercero que ningún delta tocaba: `jwt-decodificado-a-claims`, que exige
> poblar en `claims` dos campos retirados en 2b.4. Los tres van en este delta: uno parcial habría
> dejado el spec principal contradiciéndose consigo mismo, que es el estado que `CLAUDE.md` ya
> registra como inusable de línea base.

## REMOVED Requirements

### Requirement: use-can-mapea-rol-a-permisos-espejando-el-backend

(Reason: el requirement existe para replicar en el frontend la matriz `rol × acción` de
`application/services/rbac.py`, que este cambio retira. Su contrato —`useCan(action: 'READ' |
'WRITE' | 'ADMIN' | 'DELETE', projectId?)` leyendo `authStore.claims.roles[projectId]`— depende de
tres cosas que dejan de existir a la vez: el enum de 5 valores, el tier ordenado entre ellos, y el
mapa `roles` en claims. ADR-038 ya había movido la autorización a Postgres por request; este delta
cierra el último consumidor del mapa de claims.)

(Migration: lo reemplaza `use-can-consulta-permisos-nombrados-resueltos-por-el-backend` en este
mismo delta. La **propiedad** que MUST sobrevivir es la doble defensa de AD-B6-4: el frontend
oculta controles por UX y el backend sigue siendo la autoridad final con 403. Los consumidores
`useCan("WRITE")` de `sources-management` y `useCan("DELETE")` de
`delete-affordance-gated-by-delete-tier` se reapuntan en el delta de esa capability. Los 5 tests
citados tienen destino individual en `Destino de cada test citado`.)

---

## ADDED Requirements

### Requirement: use-can-consulta-permisos-nombrados-resueltos-por-el-backend

`lib/auth/useCan.ts` MUST exportar un hook que responda **por permiso nombrado**, no por tier de
acción: recibe el identificador de uno de los 5 permisos de plataforma o de los 6 de
administración y retorna `boolean`.

MUST leer los permisos **ya resueltos** que llegan en la respuesta de identidad
(`la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad`, `level-access-grants`), que es la
única fuente de permisos del frontend. MUST NOT re-derivar permisos a partir de un rol, un nivel ni
ninguna tabla local: MUST NOT existir en el frontend ninguna tabla que mapee sujeto → permisos. Un
espejo local de la tabla del backend es precisamente lo que este delta retira.

MUST retornar `false` cuando la identidad es `null` (usuario no autenticado) y cuando el permiso
consultado no está en el conjunto resuelto — la ausencia significa denegado, igual que en el
backend. MUST ser lógica pura (sin efectos ni llamadas HTTP), testeable sin render de componentes,
y MUST NOT usar `any`.

Esta sigue siendo la implementación de la "doble defensa" de AD-B6-4: el backend es la autoridad
final (403), el frontend oculta los controles por UX.

#### Scenario: un permiso concedido retorna true y uno ausente retorna false

- **GIVEN** una identidad cuyo conjunto resuelto contiene `compartir_conversaciones` y no `crear_proyectos`
- **WHEN** se consulta cada uno de los dos permisos
- **THEN** `compartir_conversaciones` retorna `true`
- **AND** `crear_proyectos` retorna `false`
- _Verificación vitest:_ `test_use_can_returns_true_only_for_granted_named_permissions` —
  comparte propiedad con el par `"devuelve true con el permiso concedido"` /
  `"devuelve false para OTRO permiso del mismo sujeto"` (`useCan.hook.test.tsx`): juntos verifican
  que el permiso concedido resuelve `true` y uno ausente resuelve `false` para el mismo sujeto.
  Hereda la intención de `test_use_can_viewer_can_only_read`

#### Scenario: ningún permiso implica otro en el frontend

- **GIVEN** una identidad con un único permiso concedido
- **WHEN** se consultan los otros 10
- **THEN** los 10 retornan `false`
- _Verificación vitest:_ `test_use_can_does_not_infer_permissions`. Es la contraparte de `test_named_permissions_do_not_imply_each_other` del backend

#### Scenario: sin identidad, todo retorna false

- **GIVEN** la identidad en `null` (usuario no autenticado)
- **WHEN** se consulta cualquier permiso
- **THEN** retorna `false`
- _Verificación vitest:_ `test_use_can_returns_false_when_no_claims` — test EXISTENTE, **a reapuntar** (la propiedad es idéntica; cambia el argumento)

#### Scenario: un permiso desconocido retorna false, no lanza

- **GIVEN** una identidad con su conjunto resuelto
- **WHEN** se consulta un identificador de permiso que no existe en el modelo
- **THEN** retorna `false` sin lanzar excepción
- _Verificación vitest:_ `test_use_can_returns_false_for_missing_role` — test EXISTENTE, **a reapuntar** conservando el nombre (probaba lo mismo: ausencia → `false`)

#### Scenario: no existe una tabla de permisos en el frontend

- **GIVEN** el árbol de `apps/frontend`
- **WHEN** se busca un mapa literal de sujeto a permisos, o los literales del enum retirado
- **THEN** no aparece ninguno
- _Verificación vitest:_ `test_frontend_has_no_local_permission_table`. Sin este escenario, el espejo puede reaparecer sin que nada lo señale, que es cómo llegó a existir la primera vez

---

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

#### Scenario: un Admin sin areas entra igual (control positivo del disyunto 1)

- **GIVEN** `GET /me` que responde `status: 'active'`, `is_admin: true`, `level: null` y `area_access: []`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: true }` y `status` es `'authed'`
- _Verificacion vitest:_ `test_set_session_admits_an_admin_without_areas_or_projects` — test
  EXISTENTE (`apps/frontend/tests/unit/stores/authStore.test.ts:237`), sin cambios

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
decidiendo el login.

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

---

## MODIFIED Requirements

### Requirement: jwt-decodificado-a-claims

> **Agregado en la pasada de specs del bloque 5.** Ningun delta de este cambio tocaba este
> requirement, y la unidad 2b.4 lo falsifico de frente: exigia poblar
> `authStore.claims.project_ids`/`roles` desde `GET /me`, y los dos campos se retiraron de la
> respuesta de identidad Y del tipo `Claims` (`apps/frontend/types/api.ts:320-361`, verificado por
> lectura). Sin este bloque, al archivar queda un MUST que ningun codigo puede satisfacer — la
> septima instancia de la clase MUST-colgado que `CLAUDE.md` cuenta.

`authStore` MUST dejar de derivar del payload decodificado del JWT cualquier campo que no sea
identidad. En su lugar, tras `setSession(token)`, MUST llamar `GET /me` y poblar `authStore.claims`
con la respuesta del backend: `org_id`, el **sujeto** (`is_admin`) y los **conjuntos de permisos
nombrados** ya resueltos (plataforma y administracion), mas el Nivel como dato de DISPLAY. `sub`,
`jti` y `exp` siguen decodificandose del token (identidad y expiracion), pero MUST NOT considerarse
fuente de permisos.

MUST NOT poblar —ni tipar— un conjunto de colecciones del sujeto ni un mapa de sujeto a rol en
`claims`: los dos se retiraron con `role_grants` y volver a leerlos seria reabrir el eje que este
cambio cierra. El conjunto de colecciones accesibles vive en el backend, es lo que filtra el
retrieval, y deliberadamente NO viaja al frontend (design D7).

(Previously: exigia poblar `authStore.claims.org_id`/`project_ids`/`roles` con la respuesta de `/me`,
y su escenario de camino feliz aseveraba que los tres reflejaban `/me` y no el payload del JWT. Antes
de eso, los campos se leian todos del JWT decodificado con `jwt-decode`, con validacion de forma del
conjunto de colecciones.)

Si `GET /me` falla (401/403/network), MUST llamar `authStore.clear()` y NO marcar
`status: 'authed'` — el mismo criterio fail-closed que el guard de claims ausentes.

La llamada a `GET /me` MUST tener un **timeout acotado** via `AbortController`. Un `fetch` pelado no
tiene cota propia: si el backend acepta la conexion y no responde nunca, la promesa nunca resuelve,
el store queda en `resolving` para siempre y `AuthGuard` —que trata `resolving` como
`authenticating`— muestra un spinner sin cota ni reintento. Al expirar, el timeout MUST tratarse
como el fallo de `/me` que ya esta manejado (limpiar sesion, fail-closed), **nunca** como un
`authed` optimista. El timer MUST limpiarse en el camino feliz, para que un timeout viejo no
desarme una sesion sana.

#### Scenario: un GET /me colgado se aborta y falla cerrado

- **GIVEN** un JWT valido y un `GET /me` que acepta la conexion y no responde nunca
- **WHEN** `authStore.setSession(jwt)` y transcurre `ME_REQUEST_TIMEOUT_MS`
- **THEN** la promesa resuelve `{ ok: false, reason: 'me_request_failed' }`, `status` es `'anon'`,
  y `accessToken`/`claims`/`sessionStorage` quedan limpios
- **AND** antes de que expire, `status` MUST seguir siendo `'resolving'` (la cota no dispara antes)
- **AND** una resolucion exitosa MUST NOT ser abortada por un timer viejo
- _Verificacion vitest (fake timers, sin temporizadores reales):_
  `aborts a hung GET /me and fails closed instead of pending forever` (`:460`),
  `passes an AbortSignal to fetch` (`:483`),
  `does not abort a request that already succeeded` (`:495`) — los tres EXISTENTES, sin cambios

#### Scenario: setSession decodifica identidad y puebla el sujeto desde GET /me

- **GIVEN** un JWT valido con `sub`, `jti` y `exp`, cuyo payload ademas trae un `org_id` senuelo y un
  mapa de roles senuelo (los campos que la version anterior de este requirement mandaba leer)
- **AND** `GET /me` que responde `status: 'active'` con otro `org_id`, el sujeto y sus permisos
  nombrados
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `authStore.claims.org_id` refleja la respuesta de `/me`, no el senuelo del JWT
- **AND** `sub`, `jti` y `exp` salen del token
- **AND** `claims` NO expone un conjunto de colecciones ni un mapa de roles — el senuelo del JWT no
  aparece por ninguna via
- _Verificacion vitest:_ `test_set_session_populates_permissions_from_get_me_not_jwt_payload` — test
  EXISTENTE (`:131`), sin cambios; su token senuelo es lo que hace que la asercion no pueda pasar por
  coincidencia

#### Scenario: un token sin org_id ni conjunto de colecciones se acepta igual

Control positivo del parrafo de MUST NOT: sin el, una implementacion que siguiera exigiendo esos
campos en el payload pasaria el escenario de arriba (donde el senuelo SI los trae) y rechazaria en
produccion todo token real, que ya no los lleva.

- **GIVEN** un JWT valido que trae unicamente `sub`, `jti` y `exp`
- **AND** `GET /me` que resuelve con acceso
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: true }` y `status` es `'authed'`
- _Verificacion vitest:_ `accepts a token WITHOUT org_id or project_ids at all` — test EXISTENTE
  (`:156`), sin cambios

#### Scenario: GET /me fallando limpia la sesion

- **GIVEN** un JWT valido pero `GET /me` responde 401
- **WHEN** `authStore.setSession(jwt)`
- **THEN** `authStore.clear()` es llamado y `status` no es `'authed'`
- _Verificacion vitest:_ `test_set_session_clears_store_when_get_me_fails` — test EXISTENTE, en sus
  tres variantes (`network error` `:330`, `HTTP 401` `:342`, `HTTP 403` `:351`), sin cambios

---

### Requirement: copy-de-login-refleja-google-y-el-modelo-de-acceso-post-s1

La clausula de los tres mensajes de "sin acceso" se conserva entera. Cambia SOLO la segunda
vinieta: `errorNoProjectAccess` MUST corresponder a la causa `no_access_grants` (antes
`empty_project_ids`) y MUST nombrar la accion del operador del modelo NUEVO —**asignar un Area y
un Nivel**—, no "otorgar acceso a una coleccion".

(Previously: la vinieta decia *"`errorNoProjectAccess` — causa `empty_project_ids`. MUST nombrar la
accion del operador (otorgar acceso a una coleccion)"*.)

Otorgar acceso a una coleccion es una fila de `role_grants`, o sea el eje que el modelo de Areas y
Niveles **no puebla**: la copy le indicaba al operador una accion que no desbloquea al usuario. Un
mensaje que nombra el remedio equivocado es peor que uno generico, porque manda a hacer trabajo que
no arregla nada.

El identificador del codigo de error (`no_project_access`) se CONSERVA: renombrarlo arrastraria las
claves de mensaje y los dos locales sin ningun cambio de conducta. Lo que estaba mal era la accion
que nombraba, no la etiqueta.

> **Los dos scenarios restaurados** (`la copy nombra Google...` y `el generico honesto...`) se
> copian **verbatim** del requirement base (`openspec/specs/frontend-auth/spec.md:846` y `:864`).
> No cambian con este delta: la prosa de arriba dice que la clausula de los tres mensajes se
> conserva entera, y un bloque `MODIFIED` reemplaza el requirement completo, asi que omitirlos los
> borraria. Sus verificadores estan vivos: `test_login_copy_names_google_as_the_real_idp`
> (`apps/frontend/tests/unit/messages/login-copy.test.ts:50`),
> `test_login_copy_no_longer_mentions_keycloak` (idem `:45`) y
> `the honest-generic message does not promise a specific fix` (idem `:86`).

#### Scenario: la copy nombra Google y no nombra un IdP retirado

- **GIVEN** los dos locales
- **WHEN** se lee `auth.loginWith`
- **THEN** contiene "google"
- **AND** no contiene "keycloak" ni "cognito"
- _Verificación vitest:_ `test_login_copy_names_google_as_the_real_idp`,
  `test_login_copy_no_longer_mentions_keycloak`

#### Scenario: cada causa distinguible nombra la accion del operador

- **GIVEN** los dos locales
- **WHEN** se leen `errorInactiveAccount` y `errorNoProjectAccess`
- **THEN** el primero nombra reactivar y el segundo nombra **asignar** (Area y Nivel)
- **AND** ninguno de los dos afirma que se asigna "una organizacion"
- _Verificacion vitest:_ `names the operator action for each distinguishable cause`,
  `test_error_no_access_copy_reflects_post_s1_access_model`

#### Scenario: el genérico honesto no promete un arreglo específico

- **GIVEN** los dos locales
- **WHEN** se lee `errorAccessCheckFailed`
- **THEN** el texto no afirma que reintentar/volver a iniciar sesión resolverá el problema
- _Verificación vitest:_ `the honest-generic message does not promise a specific fix`

---

### Requirement: tipos-ts-espejan-contrato-backend-frozen

> **Reescrito en la pasada de PR6 (bloque de escritura de Áreas/Roles).** El `MODIFIED` anterior de
> este requirement (este mismo cambio) era **parcial**: reemplazaba el requirement entero de
> `openspec/specs/frontend-auth/spec.md:701-800` conservando solo la prosa del enum retirado y
> perdiendo el bloque de tipos (`QueryRequest`/`QueryResponse`/`QuerySource`/`SourceConfigType`/
> `CreateSourceRequest`/`CreateSourceResponse`/`ProblemDetail`), el MUST del test de drift, los tres
> scenarios de tipo y la nota del hueco de verificación conocido. Este bloque los conserva **todos**
> y además reconcilia `QueryRequest`/`QueryResponse` contra el `MODIFIED Requirements: post-query` de
> `api-endpoints` de este mismo cambio (payload por scope en vez de `project_id`; `conversation_id`,
> `message_id` y `retrieval_agreement` en la respuesta) — sin esta reconciliación el mirror describiría
> un contrato que este mismo cambio ya reemplazó en el backend.

`types/api.ts` MUST definir las interfaces TypeScript que espejan exactamente los schemas Pydantic
frozen del backend y el contrato ya resuelto de identidad. MUST NOT usar `any` en estos tipos. Los
tipos obligatorios son:

```typescript
// Espeja authStore.claims, poblado desde GET /me (jwt-decodificado-a-claims). NO es el payload del
// JWT: sub/jti/exp salen del token; org_id, is_admin, level y los permisos nombrados salen de /me.
interface Claims {
  sub: string;
  org_id: string;
  jti: string;
  exp: number;
  is_admin: boolean;
  level: { number: 1 | 2 | 3; alias: string | null } | null;
  platform_permissions: PlatformPermissionKey[];
  admin_permissions: AdminPermissionKey[];
}

type PlatformPermissionKey =
  | 'crear_proyectos'
  | 'compartir_conversaciones'
  | 'gestionar_fuentes_propias'
  | 'marcar_no_relevante'
  | 'ver_consumo';

type AdminPermissionKey =
  | 'crear_editar_eliminar_areas'
  | 'crear_editar_subareas'
  | 'vincular_carpetas_drive'
  | 'configurar_roles_y_permisos'
  | 'crear_editar_desactivar_usuarios'
  | 'asignar_area_subarea_nivel';

// Espeja el conjunto de accesos por (área, sensibilidad) que viaja en GET /me
// (la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad, level-access-grants). Ausencia de
// fila para un área ⇒ esa área no aparece en el arreglo (fail-closed, no un booleano en false).
interface AreaAccess { area_id: string; area_name: string; sensitivities: Array<'P' | 'R' | 'C'>; is_own_area: boolean; }

// Espeja QueryRequest / QueryResponse (api/schemas/query.py), reconciliado contra el MODIFIED
// Requirements: post-query de api-endpoints de este mismo cambio: el payload declara un scope, no
// un project_id, y la respuesta agrega conversation_id/message_id junto a los dos campos de
// confianza.
interface QueryRequest {
  question: string;
  scope_kind: 'area' | 'general';
  area_id?: string; // MUST venir cuando scope_kind === 'area'; ausente en 'general'
  top_k?: number;
  conversation_id?: string;
}
interface QueryResponse {
  answer: string | null;
  sources: QuerySource[];
  status: string;
  confidence: number | null;
  retrieval_agreement: number | null;
  conversation_id: string;
  message_id: string;
}
interface QuerySource { source_url: string; chunk_index: number; [key: string]: unknown; }

// Espeja CreateSourceRequest / CreateSourceResponse (api/schemas/sources.py + source_config.py)
type SourceConfigType = 'google_drive' | 'openproject' | 'transcript' | 'video' | 'manual';
// (un tipo discriminado por SourceConfigType con los campos exactos de cada modelo)
interface CreateSourceRequest { name: string; config: SourceConfig; }
interface CreateSourceResponse { source_id: string; job_id: string; status: string; }

// Espeja ProblemDetail RFC 7807 (para ApiError)
interface ProblemDetail { type: string; status: number; detail: string; title?: string; }
```

MUST NOT existir un tipo, unión de literales ni constante que enumere los valores del enum `Role`
retirado (`org_admin`, `project_manager`, `analyst`, `qa`, `viewer`, `none`). El mapa
`claims.roles: Record<string, string>` MUST retirarse del contrato de identidad, **y con él el campo
que tipaba el conjunto de colecciones del sujeto**: los dos se retiraron juntos con `role_grants` en
la unidad 2b.4, y dejar uno tipado mientras el otro se va deja un campo que ninguna respuesta puebla
y que el próximo lector va a tomar por vigente. `AreaAccess` no es ese campo: tipa accesos por
`(área, sensibilidad)`, no un identificador de colección — `jwt-decodificado-a-claims` retira el
segundo, no el primero, y `level-access-grants` exige tipar el primero.
(Previously: la nota de reconciliación declaraba que los valores posibles de `Claims.roles` eran
los literales de `Role` y que `useCan` normalizaba contra ellos; los puntos 3 y 4 de esa nota
justificaban `DELETE` para `org_admin`/`project_manager` y `WRITE` para `qa`. El bloque de tipos
listaba `Claims` con seis campos, dos de ellos el mapa de roles y el conjunto de colecciones, y una
nota de reconciliación afirmaba que ese espejo "SIGUE siendo exacto". `QueryRequest` transportaba
`project_id`; `QueryResponse` no tenía `conversation_id`/`message_id`/`retrieval_agreement`.)

> Las notas de reconciliación 2, 3 y 4 del archivo original quedan **obsoletas** con este delta:
> las tres razonan sobre la tabla de tiers. Se retiran junto con el requirement que las sostenía.

MUST existir un test de tipo (compile-time via `tsc --noEmit`) o un test de runtime que construya un
objeto de cada tipo y verifique que TypeScript lo acepta sin errores. El test de drift (AD-B6-5)
MUST fallar si alguien cambia los campos del contrato sin actualizar `types/api.ts`.

#### Scenario: el contrato de identidad no menciona el enum retirado

- **GIVEN** los tipos TS del contrato de identidad
- **WHEN** se buscan los literales del enum retirado
- **THEN** no aparece ninguno
- **AND** no existe el campo `roles` ni `project_ids` en `Claims`
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` en `apps/frontend`
  (`apps/frontend/package.json:10`, gate de CI en `.gitlab/ci/lint.yml:53`) más
  `test_frontend_has_no_local_permission_table` — test EXISTENTE, sin cambios

#### Scenario: Claims acepta todos los campos del backend y rechaza campos extra sin indice

> **Restaurado del requirement base** (`openspec/specs/frontend-auth/spec.md:752`). El encabezado de
> este bloque declara conservar "los tres scenarios de tipo" y este faltaba, asi que el `MODIFIED` lo
> habria borrado. El literal del **WHEN** se actualiza al `Claims` de arriba -sin `roles` ni
> `project_ids`, con `is_admin`, `level`, `platform_permissions` y `admin_permissions`- porque
> copiarlo verbatim contradiria al primer scenario de este mismo requirement, que exige que esos dos
> campos NO existan. La propiedad verificada es la misma: la forma de `Claims` es exacta.

- **GIVEN** `types/api.ts` con la interfaz `Claims`
- **WHEN** `const c: Claims = { sub: 'u', org_id: 'o', jti: 'j', exp: 1, is_admin: false, level: { number: 1, alias: null }, platform_permissions: [], admin_permissions: [] }`
- **THEN** TypeScript compila sin error (`tsc --noEmit` exit 0)
- **AND** agregarle a ese literal un campo que `Claims` no declara MUST NOT compilar - `Claims` no
  tiene firma de indice
- _Verificacion (typecheck, NO vitest):_ **el verificador de este scenario ES `npm run typecheck`**
  (`tsc --noEmit`, `apps/frontend/package.json:10`), con gate de CI en `.gitlab/ci/lint.yml:53`. No
  existe ni debe citarse un test de vitest: la forma de una interfaz TypeScript se borra en
  compilacion, asi que un test de runtime no puede verificarla. La forma se ejercita de verdad
  porque `apps/frontend/stores/authStore.ts:343` construye un literal `const claims: Claims = { ... }`:
  si a `Claims` le falta o le sobra un campo requerido, ese literal deja de compilar. (El base cita
  `:301` para ese literal; hoy esta en `:343`.)

#### Scenario: QueryResponse acepta los dos campos de confianza junto a los ids de conversación

Reemplaza al escenario `QueryResponse acepta confidence null y float`: la propiedad —`confidence`
admite `null` y `float`— se conserva íntegra; lo que se agrega es que el mismo objeto también deba
llevar `retrieval_agreement`, `conversation_id` y `message_id`, que es lo que el `post-query`
reescrito de `api-endpoints` exige emitir siempre.

- **GIVEN** `types/api.ts` con `QueryResponse`
- **WHEN** `const r: QueryResponse = { answer: 'resp', sources: [], status: 'ok', confidence: null, retrieval_agreement: null, conversation_id: 'c-1', message_id: 'm-1' }`
- **AND** `const r2: QueryResponse = { ..., confidence: 0.82, retrieval_agreement: 0.82 }`
- **THEN** ambos compilan sin error (`tsc --noEmit` exit 0)
- **AND** un literal que omite `conversation_id` o `message_id` MUST NOT compilar
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` / `.gitlab/ci/lint.yml:53`.
  `QueryResponse` se consume tipado en `apps/frontend/lib/api/useQueryKnowledge.ts:74` y
  `apps/frontend/components/organisms/ChatPanel.tsx:164` — test EXISTENTE
  `test_query_response_type_requires_conversation_and_message_ids`, **a crear** (compile-time)

#### Scenario: SourceConfig es un union discriminado por type con los 5 tipos del backend

- **GIVEN** `types/api.ts` con `SourceConfig`
- **WHEN** se construyen objetos para los 5 tipos: `google_drive`, `openproject`, `transcript`, `video`, `manual`
- **THEN** TypeScript acepta cada uno con sus campos propios y rechaza campos invalidos
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` / `.gitlab/ci/lint.yml:53`.
  `SourceConfig` se consume tipado en
  `apps/frontend/components/molecules/SourceConfigFields.tsx:37` — test EXISTENTE, sin cambios

#### Scenario: el conjunto de accesos por área y sensibilidad y los permisos nombrados están tipados

- **GIVEN** la respuesta de identidad y `Claims`
- **WHEN** se inspecciona su tipo
- **THEN** expone `AreaAccess[]`, `platform_permissions: PlatformPermissionKey[]` y
  `admin_permissions: AdminPermissionKey[]`, sin `any`
- **AND** un literal de `AreaAccess` que omite `sensitivities` MUST NOT compilar
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` en `apps/frontend` — test EXISTENTE
  `test_frontend_has_no_local_permission_table`, más `test_area_access_type_requires_sensitivities`,
  **a crear** (compile-time)

> **Hueco de verificación conocido, heredado sin cambios de la versión anterior de este requirement
> y NO cerrado por esta reescritura.** `tsc --noEmit` valida que el frontend sea coherente
> **consigo mismo**, no contra los schemas Pydantic del backend ni contra el `MODIFIED Requirements:
> post-query` de `api-endpoints`. Nada automatizado compara las dos definiciones hoy, así que un
> cambio de contrato en el backend —incluido el que este propio cambio introduce en `post-query`—
> puede embarcar con el typecheck verde si el mirror de arriba no se actualiza a mano. Se registra
> como hueco de verificación conocido; cerrarlo (por ejemplo generando los tipos desde los schemas
> Pydantic, o un test de contrato compartido) es un cambio propio, no una reconciliación, y por eso
> no se resuelve acá.

---

## Destino de cada test citado (NO normativo)

| Test citado | Línea | Destino |
|---|---|---|
| `test_use_can_viewer_can_only_read` | `:669` | **Retirado.** Razón: `viewer` no es un sujeto del modelo nuevo. Hereda su intención `test_use_can_returns_true_only_for_granted_named_permissions` |
| `test_use_can_analyst_can_read_and_write_not_admin` | `:676` | **Retirado.** Razón: afirma una posición en un tier ordenado que deja de existir |
| `test_use_can_org_admin_can_all_actions` | `:683` | **Retirado.** Razón: ídem. La propiedad "el Admin tiene todo por default" vive ahora en el backend (`test_admin_subject_holds_every_admin_permission_by_default`), que es donde se puede destildar |
| `test_use_can_returns_false_when_no_claims` | `:690` | **Reapuntado**, mismo nombre: sin identidad → `false` |
| `test_use_can_returns_false_for_missing_role` | `:697` | **Reapuntado**, mismo nombre: permiso ausente → `false` |
