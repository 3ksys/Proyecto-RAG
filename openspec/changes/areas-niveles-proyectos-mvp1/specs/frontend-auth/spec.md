# Delta: frontend-auth

> **Cambio:** `areas-niveles-proyectos-mvp1`. Delta obligatorio por el retiro del enum `Role`.
> `openspec/specs/frontend-auth/spec.md:644-660` define `useCan` como el **espejo literal** de la
> matriz del backend, listando los 5 valores del enum con sus tiers. Es el segundo mayor daño
> después de `rbac-authorization`: si el backend retira la matriz y este espejo queda, el frontend
> autoriza contra una tabla que ya no existe, y el requirement se contradice a sí mismo.
> **Secciones NO normativas:** `Destino de cada test citado`.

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
- _Verificación vitest:_ `test_use_can_returns_true_only_for_granted_named_permissions` — **a crear**, hereda la intención de `test_use_can_viewer_can_only_read`

#### Scenario: ningún permiso implica otro en el frontend

- **GIVEN** una identidad con un único permiso concedido
- **WHEN** se consultan los otros 10
- **THEN** los 10 retornan `false`
- _Verificación vitest:_ `test_use_can_does_not_infer_permissions` — **a crear**. Es la contraparte de `test_named_permissions_do_not_imply_each_other` del backend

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
- _Verificación vitest:_ `test_frontend_has_no_local_permission_table` — **a crear**. Sin este escenario, el espejo puede reaparecer sin que nada lo señale, que es cómo llegó a existir la primera vez

---

### Requirement: el-gate-de-acceso-del-frontend-define-acceso-por-tipo-de-sujeto

`authStore.setSession` MUST decidir si la identidad resuelta por `GET /me` puede usar la
aplicacion mirando **el eje de Areas y el sujeto Admin**, no unicamente `project_ids`.

La cuenta MUST estar `active` en todos los casos. Con la cuenta activa, MUST considerarse **con
acceso** cualquiera de estos tres sujetos:

1. **Admin** (`is_admin` verdadero). Siempre. El Admin no tiene Area ni Nivel por definicion, y en
   el arranque en frio existe ANTES de que exista cualquier configuracion de accesos: exigirle
   `area_access` no vacio dejaria afuera a la unica persona que puede otorgarselo a los demas.
2. **Sujeto Area+Nivel**: `area_access` no vacio.
3. **Sujeto del eje viejo**: `project_ids` no vacio. Este disyunto sobrevive SOLO mientras
   `role_grants` siga siendo la autoridad de los endpoints con `require()`, y MUST retirarse en el
   mismo cambio que los migra (unidad 2b.5).

MUST NOT exigir `project_ids` no vacio como condicion unica. Ese gate, combinado con el retiro del
grant por default del aprovisionamiento self-service, deja a **todo** usuario auto-aprovisionado
con `project_ids: []`: la sesion se borra y rebota a `/login` de forma permanente, y el remedio que
el modelo nuevo ofrece —un Admin le asigna Area y Nivel— no lo desbloquea porque el gate no mira
ese eje. El gate no es una decision de autorizacion (el backend sigue siendo la autoridad final por
endpoint) sino la respuesta a "esta persona puede usar la aplicacion".

La causa de `no_access` para "sin grant en ningun eje" MUST llamarse `no_access_grants`.
`empty_project_ids` MUST considerarse retirada: nombraba un solo eje y describia un remedio
(`role_grants`) que el modelo nuevo no puebla.

#### Scenario: un Admin sin areas ni colecciones entra igual

- **GIVEN** `GET /me` que responde `status: 'active'`, `is_admin: true`, `area_access: []` y `project_ids: []`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: true }` y `status` es `'authed'`
- _Verificacion vitest:_ `test_set_session_admits_an_admin_without_areas_or_projects`

#### Scenario: asignar Area y Nivel desbloquea a un usuario sin colecciones

- **GIVEN** `GET /me` que responde `status: 'active'`, `is_admin: false`, `project_ids: []` y `area_access` con al menos un area
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: true }` y `status` es `'authed'`
- _Verificacion vitest:_ `test_set_session_admits_a_level_subject_with_area_access_and_no_projects`

#### Scenario: un usuario del eje viejo no pierde el login

- **GIVEN** `GET /me` que responde `status: 'active'`, `is_admin: false`, `area_access: []` y `project_ids` no vacio
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: true }`
- _Verificacion vitest:_ `test_set_session_still_admits_a_legacy_role_grants_user_without_area_access`

#### Scenario: sin grant en ningun eje sigue siendo sin acceso

- **GIVEN** `GET /me` que responde `status: 'active'`, `is_admin: false`, `area_access: []` y `project_ids: []`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: false, reason: 'no_access', cause: 'no_access_grants' }` y `status` es `'anon'`
- _Verificacion vitest:_ `test_set_session_no_access_when_no_axis_grants_anything`

#### Scenario: `is_admin` no pasa por encima del ciclo de vida de la cuenta

- **GIVEN** `GET /me` que responde `status: 'inactive'` con `is_admin: true`
- **WHEN** `authStore.setSession(jwt)`
- **THEN** resuelve `{ ok: false, reason: 'no_access', cause: 'inactive_status' }`
- _Verificacion vitest:_ `test_set_session_denies_an_inactive_admin`

---

## MODIFIED Requirements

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

#### Scenario: cada causa distinguible nombra la accion del operador

- **GIVEN** los dos locales
- **WHEN** se leen `errorInactiveAccount` y `errorNoProjectAccess`
- **THEN** el primero nombra reactivar y el segundo nombra **asignar** (Area y Nivel)
- **AND** ninguno de los dos afirma que se asigna "una organizacion"
- _Verificacion vitest:_ `names the operator action for each distinguishable cause`,
  `test_error_no_access_copy_reflects_post_s1_access_model`

---

### Requirement: tipos-ts-espejan-contrato-backend-frozen

Los tipos TypeScript del contrato de identidad MUST espejar el contrato del backend sin acoplarse
a sus enums internos. La respuesta de identidad MUST tipar el conjunto de colecciones accesibles,
el conjunto de accesos por `(área, sensibilidad)` y el conjunto de **permisos nombrados** vigentes.

MUST NOT existir un tipo, unión de literales ni constante que enumere los valores del enum `Role`
retirado (`org_admin`, `project_manager`, `analyst`, `qa`, `viewer`, `none`). El mapa
`claims.roles: Record<string, string>` MUST retirarse del contrato de identidad.
(Previously: la nota de reconciliación declaraba que los valores posibles de `Claims.roles` eran
los literales de `Role` y que `useCan` normalizaba contra ellos; los puntos 3 y 4 de esa nota
justificaban `DELETE` para `org_admin`/`project_manager` y `WRITE` para `qa`.)

> Las notas de reconciliación 2, 3 y 4 del archivo original quedan **obsoletas** con este delta:
> las tres razonan sobre la tabla de tiers. Se retiran junto con el requirement que las sostenía.

#### Scenario: el contrato de identidad no menciona el enum retirado

- **GIVEN** los tipos TS del contrato de identidad
- **WHEN** se buscan los literales del enum retirado
- **THEN** no aparece ninguno
- **AND** no existe el campo `roles` en el tipo de identidad
- _Verificación:_ `npm run typecheck` en `apps/frontend` más `test_frontend_has_no_local_permission_table`

#### Scenario: el conjunto de accesos por área y sensibilidad está tipado

- **GIVEN** la respuesta de identidad
- **WHEN** se inspecciona su tipo
- **THEN** expone el conjunto de accesos `(área, sensibilidad)` y el de permisos nombrados, sin `any`
- _Verificación:_ `npm run typecheck` en `apps/frontend`

---

## Destino de cada test citado (NO normativo)

| Test citado | Línea | Destino |
|---|---|---|
| `test_use_can_viewer_can_only_read` | `:669` | **Retirado.** Razón: `viewer` no es un sujeto del modelo nuevo. Hereda su intención `test_use_can_returns_true_only_for_granted_named_permissions` |
| `test_use_can_analyst_can_read_and_write_not_admin` | `:676` | **Retirado.** Razón: afirma una posición en un tier ordenado que deja de existir |
| `test_use_can_org_admin_can_all_actions` | `:683` | **Retirado.** Razón: ídem. La propiedad "el Admin tiene todo por default" vive ahora en el backend (`test_admin_subject_holds_every_admin_permission_by_default`), que es donde se puede destildar |
| `test_use_can_returns_false_when_no_claims` | `:690` | **Reapuntado**, mismo nombre: sin identidad → `false` |
| `test_use_can_returns_false_for_missing_role` | `:697` | **Reapuntado**, mismo nombre: permiso ausente → `false` |
