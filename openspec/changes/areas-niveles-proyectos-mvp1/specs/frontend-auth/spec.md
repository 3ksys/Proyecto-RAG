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

## MODIFIED Requirements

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
