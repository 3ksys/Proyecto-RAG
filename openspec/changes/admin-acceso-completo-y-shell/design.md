# Design: admin-acceso-completo-y-shell

**Carril**: Grande (datos de grants en producción, autorización de seis rutas, alcance de dos
pantallas). **Insumos**: `proposal.md` y los nueve deltas de `specs/`. Este documento **cierra
D1..D6** del proposal con su propia numeración y agrega **D7..D12**, que son las decisiones que el
brief dejó para `design`.

> **Nota de tamaño**: el skill fija 800 palabras. Se excede a propósito, igual que el design de
> `drive-sync-event-log`: `openspec/config.yaml` §rules.design exige ADRs con justificación,
> diagramas de secuencia e impacto en multi-tenancy y RBAC. Desviación declarada.

---

## Enfoque técnico en una frase

El Admin recibe sus filas de grant **al crear un área** (misma transacción que el alta) y **por
una migración de datos** que completa las áreas existentes con ids deterministas y visibilidad que
no depende del GUC; las seis rutas de fuentes y bitácora pasan a `require_admin_subject()`, con un
guard estructural; y el frontend monta el contenido de `/sources` y `/drive-sync-log` **sólo** detrás
de un gate por forma de sujeto, de modo que para un Miembro ninguna consulta llega a existir.

> **Ampliación de alcance (fase `tasks`, 2026-09-23, decisión del usuario).** `AdminSubjectGate`
> (D10) cubre las **cinco** pantallas de administración, no sólo dos: se suman `/areas`,
> `/areas/[areaId]`, `/users`, `/roles-permissions` y sus dos subpáginas. Las subpáginas dejan su
> `canDo("configurar_roles_y_permisos")` por el gate de sujeto (equivalentes en todo estado real;
> una sola regla), y `/users` deja de disparar `GET /users` para un Miembro. El backend de esas
> pantallas ya exigía el sujeto Admin (`require_org` / `is_admin`); sin cambios de servidor. Delta:
> `frontend-app-shell §las-pantallas-de-administracion-son-solo-del-admin`. **Consecuencia para
> D12 B**: con `/areas` y `/roles-permissions` envueltas, el `return` de esas páginas resuelve a
> `AdminSubjectGate`, así que la derivación de componentes raíz del guard de gutter MUST mirar a
> través del gate (tomar su hijo), o la anti-vacuidad de los seis se pone roja.

## Verificaciones y contradicciones contra el brief y los specs

Leídas en el árbol, no asumidas.

| # | Afirmación | Veredicto |
|---|---|---|
| **V1** | Brief: verificar el rol de migración "en las migraciones existentes que ya siembran datos, p. ej. la de la semilla de `access_matrix`" | **Falsa.** La semilla **no es una migración**: es `scripts/seed_access_matrix.py`, que corre `charts/.../reset-seed-job.yaml` (sólo dev), **una org por invocación** (`--org-id`), con `set_config('app.current_org_id', …, true)` dentro de la transacción (`:157-158`). Ninguna migración siembra datos de tenant bajo `FORCE`. Lo que sí está medido en el repo: el rol de migración es el master de RDS, que es `rds_superuser` y **no** superusuario ni `BYPASSRLS`, así que `FORCE` lo filtra (`tests/integration/test_reset_dev_wipe.py:6-17`). El contenedor de tests arranca con `postgres`, que **sí** bypassea: un test ingenuo pasa donde producción completa cero. Ver **D8**. |
| **V2** | Brief y spec: reusar "el componente de acceso denegado de roles-permissions" / "el mismo tratamiento que ya dan las rutas de Roles y permisos" | **Cierta a medias.** No hay componente: es JSX duplicado en `roles-permissions/admin/page.tsx:23-35` y `roles-permissions/area/[areaId]/page.tsx:33-45` (y una copia parecida en `users/page.tsx:234`). Y la lista **`/roles-permissions` no tiene gate**: `RolesList` se monta y el 403 cae en el banner genérico. Ver **D10**. |
| **V3** | Brief: "qué pasa mientras `/me` carga" | **Ya lo cubre el shell.** `AuthGuard` no renderiza el shell hasta `status === 'authed'` (`AuthGuard.tsx:50-58`), y `claims` y `status` se escriben en el **mismo** `set()` (`authStore.ts:368`). Dentro del shell la página nunca monta con `claims === null`. El gate igual trata ese caso (defensa en profundidad, y es el caso del test unitario). |
| **V4** | Proposal (riesgos): "la opción vacía del `<select>` cae bajo el guard textual de fondo" | **Falsa.** `native-control-themed-background` escanea `<input|textarea|select>` (`:66`), no `<option>`. Lo que importa es no tocar el `bg-background` del tag `<select>`. |
| **V5** | Proposal: `POST /areas` en `areas.py:256-277` | **Líneas corridas.** Ahí están las constantes SQL; el handler es `create_area`, `:454-539`. |
| **V6** | Brief: si se retira la clave hay que reescribir `api-endpoints:136-145`, `conversation-endpoints:1047`, `rbac-authorization:108` | Cierto, pero esos usan la clave como **ejemplo del mecanismo** `require(permiso)`, que sigue existiendo. Y un hallazgo que el brief no nombra: después de este cambio, **`require()` con permiso nombrado no tiene ningún llamador de producción** — `sources.py:148` y `:702` eran los únicos. El parámetro sobrevive sólo en tests y scenarios. Se declara, no se borra (ver riesgos). |
| **V7** | Spec (`level-access-grants`, completado): "MUST cubrir cada organización con su tenant nombrado" | **El mecanismo prescripto no alcanza.** `orgs` también tiene `FORCE` con política `id = GUC` (`20260603_0001:180`): enumerar las orgs para nombrar cada tenant exige un bypass de todos modos, y una verificación corrida bajo el mismo GUC es ciega a la misma falla. **Se reescribió ese párrafo del delta** para que exija la propiedad, no el mecanismo. Ver **D8**. |
| **V8** | Spec: "un alta rechazada no deja grants del Admin huérfanos" | **No puede fallar contra el mutante realista.** El `INSERT` del área es la primera sentencia y el nombre repetido aborta antes de cualquier fila Admin; además la FK `(area_id, org_id) → areas` (`mvp1_access_model:213`) hace imposible una fila Admin sin su área. Ampliar el conteo es un **pin de regresión**, no un matador de mutantes. Se declara así. |
| **V9** | PRD vs. retirar `gestionar_fuentes_propias` | Retirarla contradice el PRD: §3 lista *"agregar/desactivar fuentes propias"*, la tabla de contradicciones §7 fila 2 cierra *"Son **5** permisos de plataforma"*, y §5.4 deja **sin definir** qué es una fuente propia. Y hay precedente vivo: **`marcar_no_relevante` ya no tiene consumidor** (grep: sólo catálogo, schema, `PlatformPermissionsPanel` y la unión de `useCan`). Pesa en **D7**. |
| **V10** | Brief: ampliar el guard de gutter "a componentes que hacen de raíz de página" | Escanear todo `components/` da un **falso positivo**: `SourcesFilterBar.tsx:122` es un `<input>` con `h-full pl-10 pr-3`, que la heurística de raíz del guard lee como raíz. Ver **D12**. |
| **V11** | Riesgo no escrito: sembrar filas Admin podría volver **inborrable** toda área | **Verificado que no.** El chequeo "en uso" de `DELETE /areas` une por `subject_level_id` (NULL en la fila Admin) y filtra `subject_kind = 'level'` (`areas.py:300-311`), y `_DELETE_LEVEL_ACCESS_TARGETING_AREA_SQL` borra también las filas Admin. Se fija con un test (D9). |

---

## Decisiones arquitectónicas (ADR)

### D1 — El completado inserta toda fila Admin faltante (cerrada por el usuario)

Opción (a) del proposal. Se acepta que re-concede un destildado hecho por API directa, porque
`PUT /admin/content-access` no tiene llamador de producto. La reversibilidad exacta la da **D8**.

### D2 — Las seis rutas usan `require_admin_subject()` (cerrada por el usuario)

`GET/POST /collections/{id}/sources`, `POST .../sources/upload`, `GET .../sources/formats`,
`GET .../drive-sync-events`, más `DELETE .../sources/{id}`, que ya lo usaba. El reemplazo es
**directo**: la dependencia devuelve `Claims` igual que `require()`, resuelve el `collection_id` del
path antes que del body (`rbac.py:124-127`, así que el multipart de la subida no le afecta) y es
conjuntiva: colección en el conjunto resuelto **y** sujeto Admin (`rbac.py:493-499`).

`GET /collections` **no** se toca: alimenta el selector del chat.

Se reescriben dos docstrings que quedan falsos: `require_admin_subject` dice que `grep` devuelve
*"exactamente los tres endpoints del hueco"* (`rbac.py:472-474`), y el de
`RbacService.authorize_admin_subject` habla de TRES. Los ejemplos de `rbac.py:10` y `:175` usan
`create_source` con `require("gestionar_fuentes_propias")`, que deja de ser el código real.

### D3 — El Admin es el único que sube (cerrada por el usuario)

Mecanismo: el gate de sujeto de D2 en `POST .../sources/upload` y en `POST .../sources`, y en la UI
`useIsAdminSubject()` en lugar de `useCan("gestionar_fuentes_propias")` (`sources/page.tsx:110`,
`CreateSourceForm.tsx:272`). La sobrescritura corre dentro de `upload_source`, así que queda bajo
el mismo gate sin código propio (delta de `source-duplicate-detection`).

### D4, D5 — Diferidas (cerradas por el usuario)

Sin cambios. D4 sigue siendo el no-goal del proposal; D5 queda documentada como divergencia.

### D6 — El bucket sin colección se cierra por D2

`unattributed=true` pasa a leerlo sólo el Admin, que ya alcanza toda la org por sus grants.

### D7 — `gestionar_fuentes_propias` queda en el catálogo como clave **reservada, sin efecto**

| Opción | A favor | En contra |
|---|---|---|
| (a) Retirarla del catálogo | La pantalla de Roles no muestra un switch inerte | Contradice PRD §3 y §7 fila 2 (V9). **Rompe el contrato** de `PUT .../platform-permissions`: el schema es `extra="forbid"` con los 5 campos requeridos (`schemas/roles_permissions.py:62-79`), así que un frontend viejo recibe 422 durante el despliegue. Borrar las filas de `platform_permission_grants` es **irreversible** (el `downgrade` no puede saber qué Niveles la tenían destildada). Seis specs y el oráculo de `test_access_matrix_seed.py:457` a reescribir. Y cuando §5.4 se conteste, re-agregarla es **otro ciclo Grande** con re-siembra |
| (b) Dejarla sin efecto | Cero cambio de contrato, cero datos tocados, PRD intacto. Es el mismo estado que `marcar_no_relevante` ya tiene hoy | Un switch visible en `PlatformPermissionsPanel` que no gobierna nada |

**Elegida: (b).** Lo que decide es la asimetría de reversibilidad: (b) se deshace cuando §5.4 tenga
respuesta (se cablea o se retira, con la definición en la mano); (a) destruye configuración y exige
una migración para volver. El costo de (b) ya existe en el producto con `marcar_no_relevante`, y
nadie lo reportó como defecto.

Consecuencias:

- `resolve_platform_permissions` y `is_permission_granted` no cambian: la clave sigue resolviéndose
  y viajando en `/me`, pero **ningún endpoint ni control la consulta**.
- **Delta nuevo**: `level-access-grants §cinco-permisos-de-plataforma-por-area-mas-nivel`
  (MODIFIED), que la declara reservada. Sin él, la fila *"Qué habilita: Agregar o desactivar
  fuentes propias"* quedaría afirmando algo falso.
- Los scenarios de `api-endpoints:136-145`, `conversation-endpoints:1047`,
  `rbac-authorization:108` y `frontend-auth:718` siguen válidos: usan la clave como ejemplo de
  mecanismo, y la clave sigue existiendo.

### D8 — El completado es una **migración Alembic**, con visibilidad sin GUC y ruptura ruidosa

| Opción | Por qué no |
|---|---|
| Script tipo `seed_access_matrix.py` | Una org por invocación, lo corre un humano, no queda en la historia del esquema y no tiene `downgrade`. El `deploy:dev` ya aplica migraciones solo (`migration-job.yaml:26-43`); un script exige un paso manual más |
| Migración por org con el GUC nombrado | Para enumerar las orgs hay que leer `orgs`, que tiene `FORCE` con `id = GUC` (V7). Y la verificación bajo el mismo GUC es ciega: si se pierde el `set_config`, el `INSERT` y el conteo de faltantes ven cero **los dos** y la migración "pasa" |
| **Migración con `NO FORCE` temporal + `row_security = off`** | **Elegida** |

Mecanismo, todo dentro de la transacción única de Alembic (`env.py:62-66`):

1. `ALTER TABLE areas NO FORCE ROW LEVEL SECURITY` y lo mismo en `level_area_access`. El dueño de
   la tabla deja de estar filtrado; `mobeats_app` **no** es dueño, así que para la app no cambia
   nada (`ENABLE` sigue).
2. `SET LOCAL row_security = off`. **Es el guard contra el cero silencioso**: si por cualquier
   motivo la RLS todavía aplicara al rol, Postgres **levanta un error** en vez de filtrar. Un rol
   que no es dueño falla antes, en el `ALTER TABLE`. No queda ningún camino que complete cero y
   salga con éxito.
3. `SELECT org_id, id FROM areas`; para cada área × sensibilidad sin fila Admin, `INSERT` con
   `ON CONFLICT (org_id, area_id, sensitivity) WHERE subject_kind = 'admin' DO NOTHING`. La
   `org_id` sale de la **misma fila** del área, así que un cruce entre tenants es imposible por
   construcción.
4. **Verificación dentro de la migración**: se cuentan los faltantes con la misma visibilidad;
   si queda alguno, `raise` y la migración aborta. Se imprime el conteo insertado por org (queda
   en los logs del Job).
5. `SET LOCAL row_security = on` (la transacción es única y sigue con otras revisiones) y
   `ALTER TABLE … FORCE ROW LEVEL SECURITY` en las dos tablas.

**Ids deterministas** para revertir exacto: `uuid5(_BACKFILL_NS, f"{org_id}|{area_id}|{sensitivity}")`,
con `_BACKFILL_NS` un UUID literal propio de la migración. Por qué este esquema y no otro:

- **Por `area_id`, no por nombre**: la semilla usa `uuid5(org, "admin-grant|<nombre>|<sens>")`
  (`access_matrix.py:253`), y el nombre es editable.
- **Namespace propio**: ninguna otra ruta puede producir esos ids. Ni la semilla, ni `POST /areas`
  (que usa `uuid4`, D9), ni un re-tildado por `PUT` (también `uuid4`).
- Las migraciones no importan código de la app (`access.py:17-20`): `uuid` es stdlib y los tres
  literales de sensibilidad se repiten a propósito, como en `mvp1_access_model:99`.

`downgrade()`: mismo `NO FORCE` + `row_security = off`, calcula los ids esperados para todo
área × sensibilidad y borra `WHERE subject_kind = 'admin' AND id = ANY(:ids)`. Una fila Admin
preexistente, una sembrada por `POST /areas` o una re-tildada por `PUT` tienen otro id, así que
sobreviven. Bajar esta revisión **reabre el defecto** para las áreas completadas; se documenta.

Revisión: `e4f5a6b7c8d9`, `down_revision = "d3e4f5a6b7c8"` (la cabeza actual, verificada).

### D9 — `POST /areas` siembra con el mismo SQL, pero **no** con el generador de ids de la semilla

- **SQL**: la misma forma que `roles_permissions.py:124-130` (`subject_kind = 'admin'`,
  `subject_level_id NULL`, `ON CONFLICT … WHERE subject_kind = 'admin' DO NOTHING`), declarada como
  constante propia de `areas.py`. No se importa la privada de otro router.
- **Misma transacción**: el loop va dentro del `async with sm() as session, session.begin()` de
  `create_area`, **después** de las carpetas. El `set_tenant_guc` ya está puesto (`:486`) y el
  `WITH CHECK` valida la org de cada fila.
- **Ids `uuid4`**, como todas las filas que `create_area` ya escribe. Reusar el generador de la
  semilla es un defecto concreto: está indexado por **nombre**, así que renombrar "Tecnología" a
  "Tech" y crear otra "Tecnología" produce un id repetido; el `ON CONFLICT` apunta al índice
  parcial, no a la PK, así que la PK revienta en `IntegrityError`, y el `except IntegrityError` de
  `:532-537` lo traduce a **409 "nombre repetido"**: una mentira. Reusar el namespace de D8 haría que
  el `downgrade` del completado borre filas que no insertó.

### D10 — Gate de ruta: `AdminSubjectGate` monta el contenido, no un `enabled` por consulta

- **Detección**: `claims.is_admin`, la forma del sujeto resuelta por `/me`. En componentes,
  `useIsAdminSubject()` (`useCan.ts:139`); en `UserMenuClient`, que ya lee `claims`, la función pura
  `isAdminSubject(claims)`.
- **Estructura**: organismo nuevo `components/organisms/AdminSubjectGate.tsx` con tres estados:

  | `claims` | Render |
  |---|---|
  | `null` | nada (el spinner de `AuthGuard` es lo visible) |
  | resuelto, no Admin | `<AccessDeniedNotice />` |
  | resuelto, Admin | `children` |

- La página envuelve **todo** su contenido: `SourcesPage` → `<AdminSubjectGate><SourcesPageProviders /></AdminSubjectGate>`,
  y lo mismo en `DriveSyncLogPage`. El `QueryClientProvider` y todos los hooks (`useCollections`,
  `SourcesPanel`, `useDriveSyncEvents` con su `refetchInterval`) viven **debajo** del gate: para un
  Miembro no existe ningún observer, así que no hay petición inicial, ni polling, ni botón
  "Actualizar". Un `enabled: isAdmin` por consulta dejaría cada consulta nueva a merced de que
  alguien se acuerde.
- **`AccessDeniedNotice`**: molécula pura nueva, con el copy y las clases **exactas** de las dos
  copias inline de roles-permissions (*"No tenés permisos para ver esta sección. Pedile a un
  administrador que te otorgue acceso."*, `role="alert"`, dentro de
  `<main className="flex min-h-full flex-col gap-4 py-8">`). Migrar las tres copias existentes a la
  molécula queda **fuera** del alcance (evita tocar tres pantallas y sus tests); se anota como deuda.
- **Menú**: entradas 4 y 5 envueltas en `isAdminSubject(claims) && (…)`, **conservando** el
  `onClick={() => setOpen(false)}`. Se reescriben los comentarios que afirman lo contrario
  (`UserMenuClient.tsx:8`, `:12-14`, `:40-42`, `:273`, `:293-310`) y el de `AppSidebarClient.tsx:11-23`
  (*"the shell always has a live route to `/sources`"*).
- **"+ Nueva fuente"**: `SourcesFilterBar` conserva su prop `canCreateSource`, que ahora recibe
  `useIsAdminSubject()`; sólo cambian sus docstrings (`:54-58`, `:87`).

### D11 — Orden de despliegue: todo en el mismo `deploy:dev`, sin orden que cierre las ventanas

El CI corre la migración **antes** del `helm upgrade` (`migration-job.yaml:26-31`), y api y
frontend viven en el mismo chart (`frontend-deployment.yaml`), así que se renuevan juntos con
rolling update. Ventanas, todas **fail-closed**:

| Ventana | Qué pasa | ¿Riesgo? |
|---|---|---|
| Migración aplicada, pods viejos | El código viejo lee las filas nuevas: el Admin ve más áreas **antes** del deploy | Ninguno; es lo que el spec manda |
| Migración aplicada, `POST /areas` viejo | Un área creada en esos segundos **queda sin filas Admin** y el completado ya corrió | **Real, acotado**: runbook post-deploy con la consulta de faltantes; se repara con `PUT /admin/content-access/{area}/{sens}`, que existe |
| Migración commiteada, `helm upgrade --atomic` revierte | La imagen vieja queda sirviendo contra la base migrada (`deploy.yml`, paso 10/10): cada área que cree **queda sin filas Admin**, y el completado no vuelve a correr | **Real, sin límite**: la ventana dura hasta el próximo deploy exitoso. Detección y reparación después de ese deploy: `docs/setup/admin-content-grants-runbook.md` (post-4R, RESILIENCE-001/002) |
| Frontend viejo, backend nuevo | Un Miembro ve las entradas y recibe 403 en las pantallas; el Admin no ve "Nueva fuente" | Ninguno: el backend manda |
| Frontend nuevo, backend viejo | El Admin ve "Nueva fuente" y la subida da 403; el Miembro ve acceso denegado donde el backend todavía serviría | Ninguno: más restrictivo |
| Pestañas con el bundle viejo | Igual que "frontend viejo" hasta recargar | Ninguno |

La migración toma `ACCESS EXCLUSIVE` sobre `areas` y `level_area_access` hasta el commit de Alembic:
bloquea lecturas de la app vieja por segundos. Aceptado.

### D12 — Arreglos A, B y C

- **A (scroll)**: en `app/(app)/layout.tsx` el contenedor queda `flex flex-1 flex-col pt-4`, el
  `<main>` pasa a `flex-1 overflow-y-auto px-6`, y `AppTopBarClient` se envuelve en
  `<div className="px-6">`. La barra queda en el borde derecho de la ventana, contenido y encabezado
  conservan 24px, el `<main>` sigue siendo el único scroller.
- **B (gutter)**: `p-8` → **`py-8`** en las siete raíces (conserva el ritmo vertical; es el mismo
  reemplazo que el guard ya documenta, `no-app-shell-page-gutter.test.ts:21-24`). El guard **deriva**
  los componentes raíz de las páginas: cada `app/(app)/**/page.tsx` cuyo `return <X … />` resuelve a
  un import de `@/components/`. Anti-vacuidad: el conjunto derivado MUST contener los seis
  (`HomeClient`, `AreasList`, `AreaDetail`, `RolesList`, `RoleAdminDetail`, `RoleAreaDetail`). No se
  escanea todo `components/` (V10). Las celdas de estado vacío (`SourcesTable.tsx:381`,
  `DriveSyncEventsTable.tsx:211`, `UsersTable.tsx:70`) ya quedan fuera por la regla de forma de raíz
  (ni `<main` ni `h-full`), así que no hace falta una exclusión explícita; el test la afirma igual.
- **C (selector)**: `hasSelection = activeCollectionId !== null && collectionIds.includes(activeCollectionId)`;
  `value={hasSelection ? activeCollectionId : ""}`; sin selección se agrega
  `<option value="" disabled>Elegí una colección</option>`; y `onChange` sólo llama a `onSelect`
  si el valor no es vacío. `disabled` impide elegirlo con el mouse; la guarda del `onChange` cubre el
  teclado y un DOM alterado. El `bg-background` del `<select>` no se toca.

---

## Diagramas de secuencia

### 1. Completado (D8)

```mermaid
sequenceDiagram
    participant J as migration Job (master RDS, dueño, sin BYPASSRLS)
    participant PG as Postgres
    J->>PG: ALTER TABLE areas / level_area_access NO FORCE RLS
    J->>PG: SET LOCAL row_security = off
    Note over J,PG: si la RLS todavía aplica => ERROR, nunca cero silencioso
    J->>PG: SELECT org_id, id FROM areas
    J->>PG: INSERT filas Admin faltantes (uuid5 propio) ON CONFLICT DO NOTHING
    J->>PG: SELECT count(faltantes)
    alt faltantes > 0
        J-->>J: raise (la migración aborta, deploy abortado)
    end
    J->>PG: SET LOCAL row_security = on
    J->>PG: ALTER TABLE ... FORCE RLS
    J->>PG: COMMIT (con el resto de la cadena de Alembic)
```

### 2. Alta de área (D9)

```mermaid
sequenceDiagram
    participant C as Admin
    participant A as POST /areas
    participant PG as Postgres
    C->>A: {name}
    A->>PG: BEGIN; set_tenant_guc(org)
    A->>PG: INSERT area; 3 Niveles (+5 permisos c/u); 3 carpetas
    A->>PG: 3 x INSERT level_area_access admin (uuid4) ON CONFLICT DO NOTHING
    alt nombre repetido
        PG-->>A: IntegrityError en el INSERT del área (primera sentencia)
        A-->>C: 409, nada persistido
    else ok
        A->>PG: COMMIT
        A-->>C: 201
    end
```

### 3. Un Miembro entra a `/sources` por URL (D10)

```mermaid
sequenceDiagram
    participant U as Miembro
    participant G as AuthGuard
    participant S as AdminSubjectGate
    participant P as SourcesPageProviders
    U->>G: /sources
    G-->>U: spinner mientras status = resolving
    G->>S: status = authed (claims + status en el mismo set)
    S-->>U: AccessDeniedNotice
    Note over S,P: P nunca se monta: cero observers, cero peticiones, cero polling
```

## Multi-tenancy y RBAC (obligatorio por `config.yaml` §rules.design)

| Aspecto | Cómo lo cumple |
|---|---|
| RLS en `POST /areas` | Las filas Admin se escriben bajo el GUC del request; el `WITH CHECK` rechaza una org ajena |
| RLS en el completado | `NO FORCE` sólo cambia al **dueño**; la app (`mobeats_app`, no dueña) sigue filtrada. `FORCE` se restaura en la misma transacción y un test lo afirma sobre `pg_class`. La `org_id` de cada fila sale de su área |
| Sin atajo de administrador | La resolución sigue sin tomar `is_admin` (`test_admin_without_grants_retrieves_nothing` intacto). El acceso nuevo sale de **filas** |
| RBAC | Ninguna clave nueva, ninguna de las 6 de administración reusada. `require_admin_subject()` es conjuntiva: un Admin fuera de su conjunto resuelto recibe 403 |
| Superficie reducida | El bucket sin colección de la bitácora y los nombres de archivo de Drive dejan de llegar a los Miembros (D6) |
| Superficie ampliada | El Admin gana todas las áreas clasificadas en `GET /collections`, bitácora y chat. Es lo que `level-access-grants:98` manda. Colecciones sin sensibilidad y proyectos personales ajenos siguen fuera |

## Interfaces / contratos

```python
# versions/20260923_0001_e4f5a6b7c8d9_backfill_admin_area_grants.py (forma, no código final)
_BACKFILL_NS = uuid.UUID("<literal fijo>")
_SENSITIVITIES = ("publico_interno", "restringido", "confidencial")  # repetidos a propósito

def _backfill_id(org_id: str, area_id: str, sensitivity: str) -> str:
    return str(uuid.uuid5(_BACKFILL_NS, f"{org_id}|{area_id}|{sensitivity}"))

def _without_rls(conn) -> ContextManager: ...   # NO FORCE + row_security=off ... on + FORCE
def _insert_missing(conn) -> dict[str, int]: ... # conteo insertado por org
def _assert_no_missing(conn) -> None: ...        # raise si queda algún faltante
```

Las tres funciones se separan para que el test pueda llamar `_insert_missing` **sin** `_without_rls`
y afirmar el error (es la única forma de matar al mutante que borra el guard de `row_security`).

```tsx
// components/organisms/AdminSubjectGate.tsx
export function AdminSubjectGate({ children }: { children: React.ReactNode }) {
  const claims = useStore(authStore, (s) => s.claims);
  if (claims === null) return null;
  if (!isAdminSubject(claims)) return <AccessDeniedNotice />;
  return <>{children}</>;
}
```

## Cambios de archivos

| Archivo | Acción | Decisión |
|---|---|---|
| `apps/backend/.../postgres/versions/20260923_0001_e4f5a6b7c8d9_backfill_admin_area_grants.py` | Crear | D1, D8 |
| `apps/backend/.../api/routers/areas.py` | Modificar | Constante `_INSERT_ADMIN_GRANT_SQL` + loop en `create_area` — D9 |
| `apps/backend/.../api/routers/sources.py` | Modificar | 4 rutas a `require_admin_subject()`; docstrings `:5`, `:248`, `:759`, `:812` — D2, D3 |
| `apps/backend/.../api/routers/drive_sync_events.py` | Modificar | `require_admin_subject()`; docstring de RBAC — D2, D6 |
| `apps/backend/.../api/dependencies/rbac.py` | Modificar | Sólo docstrings (`:10`, `:175`, `:462-474`) — D2 |
| `apps/backend/.../application/services/rbac.py` | Modificar | Sólo el docstring de `authorize_admin_subject` — D2 |
| `apps/backend/.../domain/value_objects/access.py` | **Sin cambios** | D7 |
| `apps/backend/.../api/schemas/roles_permissions.py` | **Sin cambios** | D7: el contrato de `PUT .../platform-permissions` no se mueve |
| `apps/frontend/components/organisms/AdminSubjectGate.tsx` | Crear | D10 |
| `apps/frontend/components/molecules/AccessDeniedNotice.tsx` | Crear | D10 |
| `apps/frontend/app/(app)/sources/page.tsx` | Modificar | Gate + `useIsAdminSubject()` para "Nueva fuente" — D3, D10 |
| `apps/frontend/app/(app)/drive-sync-log/page.tsx` | Modificar | Gate — D10 |
| `apps/frontend/app/(app)/{areas,areas/[areaId],users,roles-permissions,roles-permissions/admin,roles-permissions/area/[areaId]}/page.tsx` | Modificar | Gate de sujeto — ampliación de alcance de D10 |
| `apps/frontend/components/organisms/UserMenuClient.tsx` | Modificar | Gate de entradas 4 y 5 + comentarios — D10 |
| `apps/frontend/components/organisms/CreateSourceForm.tsx` | Modificar | `useIsAdminSubject()` + docstrings — D3 |
| `apps/frontend/components/molecules/SourcesFilterBar.tsx` | Modificar | Sólo docstrings — D10 |
| `apps/frontend/components/organisms/AppSidebarClient.tsx` | Modificar | Sólo el comentario de la invariante C2 — D10 |
| `apps/frontend/app/(app)/layout.tsx` | Modificar | Gutter al scroller, margen propio del encabezado — D12 A |
| `apps/frontend/components/organisms/{HomeClient,AreasList,AreaDetail,RolesList,RoleAdminDetail,RoleAreaDetail}.tsx` | Modificar | `p-8` → `py-8` (siete raíces) — D12 B |
| `apps/frontend/components/molecules/CollectionSelector.tsx` | Modificar | Placeholder — D12 C |
| `apps/frontend/tests/unit/no-app-shell-page-gutter.test.ts` | Modificar | Derivación de raíces + encabezado `:13` con el slug nuevo — D12 B |
| `apps/frontend/tests/e2e/{viewer-flow,analyst-flow}.spec.ts`, `fixtures/mock-backend.ts`, `helpers/auth.ts` | Modificar | Fixture de sujeto Admin en el mock de `/me`; `loginAs('admin', …)` |
| `openspec/changes/admin-acceso-completo-y-shell/specs/level-access-grants/spec.md` | Modificar | MODIFIED `cinco-permisos-…` (D7) y párrafo del completado (V7) |

## Estrategia de testing: qué mata qué mutante

| Capa | Qué verifica | Instrumento | Mutante que muere |
|---|---|---|---|
| Integración | Las seis rutas rechazan a un Miembro **con los 5 permisos** | httpx, parametrizado por ruta | Volver **cada** ruta a `require()` / `require("gestionar_fuentes_propias")`, uno por caso |
| Integración | El Admin llega a las seis, incluida la subida | httpx | Gatear la subida por la clave de plataforma |
| Integración | Admin fuera de su conjunto ⇒ 403 | colección sin sensibilidad | Quitar la mitad de pertenencia de `authorize_admin_subject` |
| Unit | Guard estructural: toda ruta bajo `/collections/{collection_id}/sources*` y `/drive-sync-events` usa `require_admin_subject.` y ninguna `require.` | `app.routes` + `dependant` recursivo, patrón de `test_destructive_route_authorization.py:216`; **anti-vacuidad ≥ 6 rutas** | Una ruta nueva sin gate; un filtro de ruta que no matchea nada |
| Integración | `POST /areas` deja exactamente 3 filas Admin y el área entra en `GET /collections` del Admin | testcontainers | Borrar el loop; iterar 2 de 3 sensibilidades |
| Integración | **Renombrar y re-crear con el nombre viejo da 201**, no 409 | testcontainers | Reusar el generador de ids de la semilla (D9) — test de diseño, sin scenario de spec |
| Integración | Un área recién creada **se puede borrar** y no deja filas Admin | testcontainers | Contar filas Admin en el chequeo "en uso" (V11) — test de diseño |
| Integración | El Admin consulta en el chat un área creada por la UI | `/query` con chunks | Resolución que ignore las filas Admin |
| Integración | Completado: **dos orgs**, área sin filas y área con sólo `P`, corrido como **dueño sin superusuario ni BYPASSRLS** (fixture `rls_owner_url` de `test_reset_dev_wipe.py:123-158`); verificado con el superusuario | `_run_alembic(…, verb=…)` como en `test_drive_sync_event_log_rls.py:753-790` | Quitar `NO FORCE`; completar una sola org |
| Integración | Sin `_without_rls`, `_insert_missing` **levanta error**, no inserta cero | import del módulo de la migración | Borrar el `row_security = off` |
| Integración | `_assert_no_missing` levanta con un faltante sembrado | ídem | Borrar la verificación |
| Integración | `FORCE` restaurado en las dos tablas | `pg_class.relforcerowsecurity` | Olvidar el `ALTER … FORCE` final |
| Integración | Idempotencia fila por fila; filas de Nivel intactas; `downgrade` deja sólo la `P` preexistente | snapshots de `level_area_access` | Borrar todas las filas Admin en el `downgrade`; tocar filas de Nivel |
| Unit (ts) | Miembro con 5 permisos en `/sources` y `/drive-sync-log`: denegado y **cero** llamadas a fuentes, `/formats` y `drive-sync-events`, **con el intervalo de polling avanzado** | mock de `apiClient`, timers falsos | Renderizar `children` siempre; gatear por `useCan("gestionar_fuentes_propias")` |
| Unit (ts) | Con `claims === null` no se ve ni el contenido ni el denegado, y no sale ninguna petición | render sin `AuthGuard` | Mostrar el denegado mientras resuelve |
| Unit (ts) | Admin **sin** permisos de plataforma ve "Nueva fuente" | claims Admin | Gate por clave de plataforma |
| Unit (ts) | Menú: Miembro con 5 permisos ve sólo "Cerrar sesión"; orden completo para el Admin | `UserMenuClient.test.tsx` | Quitar el gate; perder un `onClick` al envolver |
| Unit (ts) | Selector: placeholder con `null` y con id ausente; la primera colección dispara `onSelect`; el placeholder nunca lo llama | RTL | Quitar el placeholder, el `disabled` o la guarda de `onChange` |
| Unit (ts) | Gutter: derivación encuentra las seis; `p-8` reintroducido en cada una de las siete raíces se reporta; la celda de estado vacío no | guard textual | Guard que no encuentra componentes |
| Unit (ts) | El gutter vive en el `<main>`, no en su contenedor; el encabezado tiene el suyo | `app-layout.test.tsx` | Devolver el `px-6` al contenedor |
| Guards transversales | `token-ledger`, `text-field`, contraste, `no-light-mode`, `no-viewport-height-in-app-shell-pages`, `native-control-themed-background` | ya existen | Van **siempre** en el set dirigido |
| **Mutación obligatoria, al final** | `require_admin_subject` en cada ruta; el guard estructural; la siembra de `POST /areas`; el completado (`NO FORCE`, `row_security`, verificación, `FORCE` final, `downgrade`); el gate de ruta; el guard de gutter en las siete raíces | backup re-tomado **inmediatamente antes** de cada ronda, verificado por hash; revertir con `cp`, jamás `git checkout --`; distinguir exit 1 de exit 2 | — |

## Threat matrix

**N/A** — no hay comandos de shell, subprocesos, automatización de VCS/PR ni clasificación de
archivos ejecutables. El cambio sí toca una frontera de **autorización**, y se trata en
"Multi-tenancy y RBAC" y en los tests de la tabla anterior, no en esta matriz.

## Migración, despliegue y rollback

1. Docker arriba (`docker version`) y `KB_REQUIRE_INTEGRATION=1` antes de cualquier unidad de
   persistencia.
2. Un solo PR con migración + backend + frontend; el CI aplica la migración antes del `helm upgrade`
   (D11).
3. **Runbook post-deploy** (`docs/setup/admin-content-grants-runbook.md`): consulta de áreas con
   menos de 3 filas Admin, corrida como dueño con `NO FORCE` + `row_security = off` dentro de una
   transacción que se revierte. **Corrección post-4R, medida**: `row_security = off` solo, con
   `FORCE` puesto, levanta `query would be affected by row-level security policy`; no alcanza.
   Esperado: cero. Si aparece alguna (ventanas de D11), se repara con `PUT /admin/content-access`
   por celda, o re-corriendo el completado (`downgrade d3e4f5a6b7c8` + `upgrade e4f5a6b7c8d9`)
   mientras `e4f5a6b7c8d9` sea el head.
4. **Rollback**: revertir el commit de la app deja las filas, que son inocuas y son lo que el spec
   manda. `alembic downgrade -1` borra **sólo** lo que el completado insertó y reabre el defecto;
   no se recomienda salvo que la migración misma sea el problema. El frontend (A, B, C y el gate) es
   revertible por separado.

## Las tres preguntas que el repo exige

1. **¿Qué pierde el usuario que hoy tiene?** Un **Miembro** pierde: las entradas 4 y 5 del menú
   (su menú queda sólo con "Cerrar sesión"), el contenido de `/sources` y `/drive-sync-log` (ve
   acceso denegado dentro del shell), la subida y la sobrescritura manual (403), el listado de sus
   fuentes, `/formats` y la bitácora por API, y el bucket sin colección. Sigue consultando en el
   chat según su alcance. Un Miembro con `gestionar_fuentes_propias` pierde la única superficie de
   subida (decisión del usuario). El **Admin** no pierde nada: gana áreas en `GET /collections`, en
   la bitácora, en Inicio y en el chat, y gana la subida. Riesgo de pérdida que se verificó y **no**
   ocurre: borrar áreas (V11).
2. **¿Qué pasa si una operación async resuelve con el componente desmontado?** La subida usa
   `mutateAsync` en un handler; lo que sigue al `await` es `resetForm()` y `onOpenChange(false)`,
   que sobre un componente desmontado son no-ops (sin navegación ni toast). El `onSuccess` de nivel
   hook de `useUploadSource` sólo invalida `["sources", id]` (`useUploadSource.ts:106-111`), inocuo
   aunque la pantalla ya no exista. La bitácora no tiene mutación (D15 de su design) y el polling
   muere con su observer. Para un Miembro no hay observer que desmontar: el gate nunca monta el
   subárbol. Lo que sí queda desfasado: tras `POST /areas`, el `claims.area_access` del Admin (que
   pinta las tarjetas de Inicio) no se refresca hasta recargar, porque `useCreateArea` sólo invalida
   `["areas"]`. Declarado, no se arregla acá.
3. **¿Qué controles navegan a la URL que el cambio congela?** `/sources` y `/drive-sync-log` tienen
   como **único** enlace entrante las dos entradas de `UserMenuClient` (grep sobre `app/`,
   `components/` y `lib/`: `AppSidebarClient.tsx` sólo lo nombra en un comentario). Un marcador o
   una URL directa de un Miembro cae en el acceso denegado, dentro del shell. Texto normativo fuera
   de bloques que el archivado debe ajustar: la "Nota de testing" de `frontend-app-shell:54`
   (*"el shell MUST mantener siempre una ruta viva a `/sources`"* → "para el sujeto Admin"), la de
   `sources-management:148` (`useCan("gestionar_fuentes_propias")` → sujeto Admin) y la frase de
   `drive-sync-event-log:340-341`.

## Lo que `sdd-tasks` necesita saber

- **Tres clústeres naturales** para batch de apply: (1) backend: migración + `POST /areas` + las
  seis rutas + guard estructural; (2) frontend de gate: `AdminSubjectGate`, `AccessDeniedNotice`,
  las dos páginas, menú, "Nueva fuente", e2e; (3) frontend de shell: A, B, C y el guard de gutter.
  El (3) no depende del backend.
- **Tests existentes que cambian de conducta** (lista de los deltas): `test_post_sources_analyst_returns_201`
  → `test_post_sources_admin_returns_201`; `test_a_member_with_gestionar_fuentes_propias_overwrites_but_cannot_delete`
  invierte; los de `test_upload_source_endpoint.py` pasan al sujeto Admin;
  `test_drive_sync_events_are_scoped_to_the_callers_collection` pasa a sujetos Admin;
  `test_user_menu_order_is_stable_when_gated_entries_are_hidden` y los de `sources-page.test.tsx`,
  `drive-sync-log-page.test.tsx` y `CreateSourceForm.test.tsx` renderizan como Admin. También
  `test_destructive_route_authorization.py`, que clasifica rutas por sujeto esperado.
- **Fixture de dueño sin bypass**: reusar `rls_owner_url` de `test_reset_dev_wipe.py`; sin él el
  test del completado corre como superusuario y no ve la falla de producción.
- **El completado va en el mismo commit que su test**, y la mutación de D8 se corre contra el
  código que se embarca.
- `test_level_exposes_exactly_five_platform_permissions` y el resto del catálogo **no cambian** (D7).

## Riesgos

- **Switch inerte** "Gestionar fuentes propias" en la pantalla de Roles (D7), igual que
  `marcar_no_relevante`. Un Admin puede creer que tildarlo habilita la subida de un Nivel.
- **`require(permiso)` sin llamador de producción** (V6): la rama sigue viva sólo por tests. Si
  alguien la simplifica "porque nadie la usa", los scenarios de `dependency-require-action` quedan
  colgados.
- **Ventana de despliegue** de D11: un área creada por un pod viejo después de la migración queda
  sin filas Admin. Mitigado por runbook, no por código.
- **Acoplamiento preexistente del modal "Nueva fuente"**: `NewAreaSourceModal` lista áreas con
  `GET /areas` (`asignar_area_subarea_nivel`) y carpetas con `GET /areas/{id}`
  (`crear_editar_eliminar_areas`). Un Admin con esas claves destildadas no puede elegir área y la
  subida le queda inalcanzable. No lo introduce este cambio; lo vuelve más visible, porque ahora el
  Admin es el único que sube.
- **`ACCESS EXCLUSIVE`** sobre `areas` y `level_area_access` durante la migración (segundos).

## Preguntas abiertas

- [ ] **Texto de ayuda en los switches reservados.** Una leyenda "Todavía sin efecto" junto a
      `gestionar_fuentes_propias` y `marcar_no_relevante` eliminaría el riesgo del switch inerte sin
      tocar el contrato. Es copy de producto; no entra en este ciclo salvo que el usuario lo pida.
- [ ] **PRD §5.4.** Cuando el cliente defina qué es una "fuente propia", `gestionar_fuentes_propias`
      se cablea o se retira. Ese es el disparador de salida de D7.
