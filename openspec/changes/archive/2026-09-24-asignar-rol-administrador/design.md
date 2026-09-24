# Design: asignar-rol-administrador

**Carril**: Grande (autorización, sesiones y la invariante "siempre hay un Admin activo"; sin
migración). **Insumos**: `proposal.md` y la exploración `sdd/asignar-rol-administrador/explore`.
Este documento cierra **D1..D6** del proposal y agrega **D7..D10**.

> **Nota de tamaño**: el skill fija 800 palabras. Se excede a propósito, igual que los designs
> anteriores: `openspec/config.yaml` §rules.design exige ADRs con justificación, diagramas e impacto
> en multi-tenancy y RBAC. Desviación declarada.

---

## Enfoque técnico en una frase

Una ruta nueva `PUT /users/{user_id}/admin`, gateada por un chequeo inline de `profile.is_admin`
(mismo molde que `GET /admin/permissions`), que dentro de **una** transacción bloquea con
`FOR UPDATE` las filas Admin activas de la organización, aplica la guarda del último Admin activo,
escribe `is_admin`, limpia Nivel y Sub-área, sube el piso de revocación del objetivo y, **después
del commit**, emite una línea de auditoría. `POST /users` con `is_admin=true` emite la misma línea.
En la UI, el control vive dentro de `EditUserModal`, con un paso de confirmación.

## Notas de la fase tasks (decisiones del orquestador, 2026-09-24)

- **N1 — El piso sale del reloj de la app, no de `now()` de Postgres.** El `iat` del token de sesión
  lo pone `int(time.time())` del proceso (`session_token_adapter.py:105`); si el piso sale del mismo
  reloj no hay desfase entre relojes. `identity-provisioning:707-709` ya midió que una base
  adelantada 1 s rechaza tokens. El piso se calcula en Python (UTC, `floor(t) + 1`) y viaja como
  parámetro del `UPDATE`. El test del techo congela el reloj de la app y afirma que un `iat` en el
  mismo segundo da 401 y uno en el segundo siguiente pasa. Afecta D3, D7 y la tabla de testing.
- **N2 — El degradado sin Área+Nivel no entra a la app.** `setSession` deniega con
  `no_access_grants` (`frontend-auth:1068`). Se corrigieron D3, D6 y "Las tres preguntas", que
  decían que entraba como "Sin asignar" con el menú mínimo.

## Verificaciones y contradicciones contra el brief y el árbol

| # | Afirmación | Veredicto |
|---|---|---|
| **V1** | Brief: D1 se puede resolver con `require_org("configurar_roles_y_permisos")` porque "equivale a `is_admin`" (`api-endpoints:1894`) | **Hoy es equivalente, pero el spec ya rechazó esa opción.** El mismo requirement (`api-endpoints:1889-1906`) registra que alguien ya cambió `GET /admin/permissions` a `require_org(...)` con ese razonamiento y **se revirtió**: la equivalencia depende de que D5 siga haciendo incondicional el mínimo. Si el mínimo se vuelve destildable, un gate por factory se vuelve destildable en silencio, que es justo lo que la decisión cerrada prohíbe. Decide **D1**. |
| **V2** | Brief: el alta con `is_admin=true` "tiene que usar el mismo gate" | **Ese gate ya forma parte del alta.** `require_org("crear_editar_desactivar_usuarios")` pasa por `is_permission_granted`, que para una clave de administración devuelve `is_admin and ...` (`access_resolution.py:293-294`). O sea que el alta ya exige **sujeto Admin ∧ clave de creación**. Agregar un chequeo inline repetido no tendría ningún mutante que lo mate (quitarlo no cambia nada). Ver **D5**. |
| **V3** | Proposal, criterios de éxito: "un Admin sin claves destildables igual puede operar" | **Vale para la API, no para la UI.** El control vive en `/users`, cuya lista exige `crear_editar_desactivar_usuarios` (`users.py:309`). Si esa clave está destildada, el Admin ve el 403 de la lista y no llega a la fila. **No hay bloqueo:** las claves de administración son globales al rol y `/roles-permissions/admin` sigue alcanzable para volver a tildarla. Se declara en el delta de `frontend-app-shell`. |
| **V4** | Proposal (Approach): "lock, lectura, guarda" | **`SELECT count(*) ... FOR UPDATE` es ilegal en Postgres**: `FOR UPDATE` no se permite con agregados. La guarda selecciona los `id` con `FOR UPDATE` y cuenta en Python. |
| **V5** | Brief: "degradar sube `tokens_valid_from`" | **Es el primer escritor de ese piso en la API** (el grep devuelve solo el INSERT de aprovisionamiento, `identity_adapter.py:273-278`). Y la comparación trunca: `iat < int(tokens_valid_from.timestamp())` (`:666`). Con `now()`, un token emitido **en el mismo segundo** sobrevive a la revocación. Ver **D3**. |
| **V6** | Proposal C4: los tests de frontend "dependen de D6" | **`EditUserModal.test.tsx:234` se rompe por mecánica**: `getByText(/administrador/i)` va a encontrar varios nodos cuando exista el botón "Quitar rol de administrador". La propiedad (a un Admin no se le ofrecen los selectores) sobrevive. Lo que hay que acotar es la consulta. `useAssignUserSubject.test.ts:22` es un comentario y solo cambia su referencia. |
| **V7** | Riesgo implícito: la política `identity_lookup_users` abre filas de otras organizaciones | **No aplica.** Es `TO mobeats_identity` (`20260824_0002:326-329`); `mobeats_app` solo ve `tenant_isolation_users`. La guarda corre bajo el GUC del request, así que `FOR UPDATE` bloquea solo filas de la propia organización. Se fija con un test de dos orgs. |
| **V8** | Proposal D4: "verificar las conversaciones de ámbito Área" | **Verificado: no hay nada que cambiar.** Ver **D4**. |

---

## Decisiones arquitectónicas (ADR)

### D1 — Gate: chequeo inline de `profile.is_admin` más una entrada en la allowlist

| Opción | A favor | En contra |
|---|---|---|
| (a) Inline `if not profile.is_admin: raise ForbiddenError` + entrada razonada en `_NO_AUTHORIZATION_DECISION` | No depende de ninguna clave. Mismo molde que `GET /admin/permissions` | Una segunda entrada en la única vía de escape del guardián |
| (b) `require_org("configurar_roles_y_permisos")` | Factory estándar, sin tocar la allowlist | Depende de D5 (V1); el spec ya lo revirtió una vez |
| (c) `require_admin_subject()` | — | Exige `collection_id` (`rbac.py:510-512`) |

**Elegida: (a).** Lo que decide es que la decisión cerrada es "no por clave destildable". Con (b),
la independencia depende de un hecho ajeno (D5) y la ruptura aparecería lejos de acá. La entrada en
la allowlist cita el test que verifica el chequeo inline. Además se suma un **test estructural**:
la ruta MUST NOT depender de `require_org.`. Es la única forma de matar el mutante (b), que hoy es
equivalente en comportamiento.

**Se usa igual en los dos endpoints, en el sentido que importa**: el predicado que habilita a dar el
rol es el mismo, el sujeto Admin. En `PUT` va solo; en `POST` ya está dentro de `require_org` (V2).

### D2 — Guarda del último Admin activo, con `FOR UPDATE` sobre las filas Admin activas

**Admin activo** = `is_admin AND status = 'active'`. Un `pending` no cuenta (cerrada). **Predicado
único**: al pasar un objetivo que hoy es Admin a `is_admin=false`, MUST quedar **al menos un Admin
activo distinto del objetivo**. La autodegradación es el mismo predicado con `objetivo = actor`, no
una regla aparte.

| Opción | Por qué |
|---|---|
| **`SELECT id FROM users WHERE is_admin AND status='active' ORDER BY id FOR UPDATE`** | **Elegida.** Cualquier escritor que haga `UPDATE` sobre una fila Admin (incluido uno futuro que no conozca esta convención) se serializa con la guarda solo por el lock de fila. Funciona bajo RLS: `mobeats_app` tiene `UPDATE` sobre `users` y la política no tiene cláusula `FOR`, así que sus filas pasan el `USING` que `FOR UPDATE` exige |
| `pg_advisory_xact_lock(hashtext('admin-role:' \|\| org_id))` | Correcto, pero es una convención pura: un escritor que no tome el mismo lock no se serializa con nada. Una colisión de `hashtext` solo agrega serialización entre orgs |

Cómo resiste dos degradaciones cruzadas (A degrada a B y B degrada a A): T1 bloquea {A, B}; T2 espera
en la primera fila. T1 cuenta un Admin distinto de B, actualiza y hace commit. T2 despierta y, en
READ COMMITTED, `FOR UPDATE` **re-evalúa el `WHERE`** sobre la versión nueva: B ya no es Admin, así
que no vuelve. T2 cuenta cero Admins distintos de A y responde 409. `ORDER BY id` fija el orden de
adquisición, así que no hay deadlock. **Orden uniforme en toda llamada**: primero el conjunto Admin,
después `SELECT ... WHERE id = :id FOR UPDATE` del objetivo (cubre el objetivo `pending` o Miembro,
y dos promociones simultáneas del mismo Miembro: la segunda ve el estado nuevo y es idempotente).

Sin `WHERE org_id` explícito: RLS hace ese trabajo en todo `users.py` (`:188-190`), y un filtro
redundante no tendría ningún mutante que lo mate. Lo que se fija es la propiedad (V7).

### D3 — Refresco: piso de revocación en **los dos sentidos** y `clear()` al autodegradarse

- **Backend**: todo cambio efectivo de tipo (promover **o** degradar) fija `tokens_valid_from` a un
  piso calculado **en Python con el reloj de la app** (UTC, techo al segundo siguiente:
  `floor(time.time()) + 1`) y pasado como parámetro `:floor` al `UPDATE`, **nunca** `now()` de
  Postgres (corregido en la fase `tasks`, ver "Notas de la fase tasks"). El techo al segundo
  siguiente cierra la ventana de V5 de forma determinística. Un re-login en menos de un segundo
  recibiría 401; en la práctica es imposible (ida y vuelta por el IdP).
- **Por qué también al promover** (extiende la decisión cerrada, no la reabre): los claims del
  frontend salen solo de `/me` en `setSession` (`authStore.ts`). Forzar el re-login es el **único
  mecanismo existente** que refresca los claims sin agregar código nuevo. Sin esto, el promovido ve
  la UI de Miembro, con botones que dan 403 (compartir, crear proyecto), hasta que recarga. No es un
  riesgo de seguridad (falla cerrado), pero confunde. **Es un punto de veto del usuario**: si se
  rechaza, se quita un término del `UPDATE` y el promovido refresca recargando.
- **El actor que se autodegrada**: su propio `PUT` ya estaba autorizado y responde 200. Su
  **siguiente** request recibiría 401, y `apiClient` haría `authStore.clear()` → `AuthGuard` →
  `/login` (`client.ts:216-245`). No se confía en que haya un siguiente request: el `onSuccess` **a
  nivel hook** llama a `authStore.getState().clear()` si `variables.userId === claims.sub` y
  `is_admin === false`. Es un efecto de sesión, no de componente, así que es correcto que sobreviva
  al desmontaje. Qué ve: la confirmación le avisa que se cierra su sesión; al confirmar aterriza en
  `/login`, y al volver a entrar **no entra a la app**: sin Área+Nivel, `setSession` deniega con
  `no_access` / `no_access_grants` (`frontend-auth:1068`). Recién cuando otro Admin le asigna Área y
  Nivel entra como Miembro, y cualquier URL de administración cae en `AdminSubjectGate` con claims
  frescos.
- **Descartado**: refetch de `/me` al recuperar el foco o ante un 403. Es un mecanismo nuevo en el
  store, que corre para todos los usuarios, para cubrir un evento raro que ya cubre la revocación.

### D4 — Conversaciones de ámbito Área: verificado, sin cambios

- `GET/PATCH/DELETE /conversations/{id}` y `GET /conversations` usan `require_scope()` sin permiso,
  y sin `scope_kind` en el cuerpo resuelven **General** (`rbac.py:340-362`). Leer, renombrar y
  borrar lo propio no depende del sujeto: **ninguno de los dos pierde su historial**.
- Continuar una conversación de Área re-autoriza el scope en cada `POST /query`. El **promovido**
  sigue pudiendo, porque el Admin tiene todas las áreas clasificadas por las filas Admin (el
  completado y `POST /areas` de `admin-acceso-completo-y-shell`). El **degradado** recibe 403 hasta
  que le asignen Área y Nivel, igual que cualquier "Sin asignar".
- Las copias ya compartidas persisten (snapshot, `compartir-es-snapshot-y-el-riesgo-esta-aceptado`).
- **`conversation-sharing-area-level` no se toca.** Queda un test de fijación opcional: el degradado
  sigue leyendo su conversación.

### D5 — Alta con `is_admin=true`: gate = clave de creación ∧ sujeto Admin, con auditoría

| Opción | Resultado para un Admin con `crear_editar_desactivar_usuarios` destildada |
|---|---|
| **(a) Conservar `require_org("crear_editar...")` (ya contiene el sujeto Admin, V2) y sumar el log** | No crea a nadie (ni Admin ni Miembro), igual que hoy; puede promover a un existente por `PUT`. **Elegida** |
| (b) Alta de Admin gateada solo por el sujeto Admin | Podría **crear usuarios** con la clave de creación destildada: queda **más** habilitado de lo que dice su configuración |
| (c) Agregar un chequeo inline repetido para `is_admin=true` | Mismo comportamiento que (a), con código que ningún mutante puede verificar |

El alta son dos actos: crear una fila (lo gobierna la clave) y dar el rol (lo gobierna el sujeto
Admin). La conjunción es la lectura correcta. Nadie gana por el alta un poder de dar el rol que no
tenga por `PUT`. **Cambios de código en `POST`**: solo la línea de auditoría después del commit,
cuando `body.is_admin`. La UI (`NewUserModal`) no cambia.

### D6 — El control vive dentro de `EditUserModal`, con confirmación en el mismo modal

- **Dónde**: sección "Tipo de usuario" en `EditUserModal`, **independiente** del catálogo de Áreas
  (un 403 de `GET /areas` no la oculta: cambiar el rol no necesita el catálogo). A un Miembro se le
  ofrece "Convertir en administrador"; a un Admin, "Quitar rol de administrador", que reemplaza el
  texto "no está disponible todavía" (`:164-167`).
- **Descartada** una acción separada en la fila: Figma dibuja **un solo** slot por fila, y
  `arrow_forward` ya abre este modal (`users/page.tsx:45-50`). Una segunda acción es UI inventada.
- **Confirmación**: una vista interna (`view: "form" | "confirm"`) dentro del mismo
  `FormModalShell`, no un diálogo anidado. El texto sale de una función pura,
  `lib/users/adminRoleChange.ts`, según sentido y si el objetivo es uno mismo:
  - *Promover*: pierde Área, Sub-área y Nivel, los permisos de plataforma de su Nivel y la capacidad
    de compartir conversaciones; deja de figurar como destinatario; gana toda la administración; se
    cierra su sesión.
  - *Degradar a otro*: queda "Sin asignar" y **no puede entrar a la aplicación** hasta que se le
    asigne Área y Nivel (`setSession` deniega con `no_access_grants`); se cierra su sesión.
  - *Autodegradarse*: se cierra **tu** sesión, no vas a poder volver a entrar hasta que otro
    administrador te asigne Área y Nivel, y no vas a volver a ver esta pantalla.
- **Errores**: `UsersPage.handleSetAdminRole` mapea 409 → "No se puede quitar el rol: es el último
  administrador activo de la organización.", 403, 404 y el genérico, igual que `handleAssignSubject`.

### D7 — Contrato de `PUT /users/{user_id}/admin`

| Aspecto | Contrato |
|---|---|
| Cuerpo | `SetAdminRoleRequest { is_admin: StrictBool }`, **requerido y sin default** (`{}` sería una degradación silenciosa), `extra="forbid"` |
| 200 | `UserManagementItem`, la misma forma que una fila de `GET /users`. Promovido: `subject={is_admin:true}`. Degradado: sujeto vacío ("Sin asignar") |
| Idempotencia | Si el objetivo ya tiene el estado pedido: 200 con la fila actual, **sin** escritura, sin subir el piso y sin log |
| 401 / 403 | Sin token / sujeto no Admin (antes de tocar la base) |
| 404 | Objetivo inexistente o de otra org (RLS: mismo 404, sin oráculo) |
| 409 | La degradación dejaría cero Admins activos |
| 422 | Cuerpo inválido, campo extra, `is_admin` ausente o no booleano |

**Escritura única para los dos sentidos**:
`UPDATE users SET is_admin = :is_admin, level_id = NULL, subarea_id = NULL, tokens_valid_from = :floor WHERE id = :id`,
con `:floor` calculado en Python por el reloj de la app (D3).
Al degradar, también limpia una Sub-área residual (el CHECK no la cubre), así que "Sin asignar" se
cumple aunque la fila venga tocada a mano. `PATCH /users/{id}` y `_UPDATE_USER_SUBJECT_SQL` **no
cambian** (C4).

### D8 — Auditoría: una línea `key=value` en `mobeats_kb.audit`, **después del commit**

- Formato (el del repo, `sources.py:643`, sobre el handler raíz de `logging_config.py`):
  `logger.info("admin_role_changed: org_id=%s actor_id=%s target_id=%s before_is_admin=%s after_is_admin=%s before_level_id=%s before_subarea_id=%s via=%s", ...)`,
  con `via ∈ {put_admin_role, post_users}` (en el alta, `before_is_admin=absent`). Solo ids, sin
  email: el log no se vuelve un depósito de PII.
- **Después del commit**: una línea por un cambio revertido sería un registro de auditoría falso. No
  se loguean el 409, el no-op idempotente ni el alta de un Miembro.
- Nivel `INFO`: depende de que el nivel raíz siga en `INFO` (el default de `configure_logging`).
- Un helper único, `_log_admin_role_change(...)`, con dos llamadores. Se corrige "acción AUDITADA" en
  `identity_adapter.py:300` y `test_identity_provisioning.py:1279`: la asignación de Área y Nivel
  por `PATCH` **no** se audita, así que el texto pasa a decir que la auditoría cubre el cambio de
  **tipo** de sujeto.

### D9 — El núcleo transaccional es una función sobre una conexión

`apply_admin_role_change(conn, *, target_id, make_admin) -> RoleChangeOutcome`, en `users.py`
(la guarda no necesita al actor: su predicado es "otro Admin activo distinto del objetivo"; el actor
solo va al log). No hace commit: el handler abre `session.begin()`, pone el GUC, la llama, sale del
bloque (commit) y **recién ahí** loguea. Así el test de concurrencia puede dejar abierta T1 con los
locks tomados mientras lanza T2.

### D10 — Despliegue: un solo PR, sin migración, sin orden que importe

Backend y frontend van en el mismo chart y se renuevan juntos. Todas las ventanas fallan cerrado:

| Ventana | Qué pasa |
|---|---|
| Frontend nuevo, backend viejo | El `PUT` da 404/405 → mensaje genérico. Sin efecto |
| Frontend viejo, backend nuevo | No hay control; la API existe y está gateada |
| Pestañas con el bundle viejo | Igual que "frontend viejo" hasta recargar |

---

## Diagramas de secuencia

### 1. Degradar (camino feliz y guarda)

```mermaid
sequenceDiagram
    participant C as Admin (actor)
    participant R as PUT /users/{id}/admin
    participant PG as Postgres (mobeats_app, RLS)
    C->>R: {is_admin: false}
    R->>R: profile.is_admin? si no, 403
    R->>PG: BEGIN; set_tenant_guc(org)
    R->>PG: SELECT id FROM users WHERE is_admin AND status='active' ORDER BY id FOR UPDATE
    R->>PG: SELECT ... FROM users WHERE id=:id FOR UPDATE
    alt no existe
        R-->>C: 404
    else ya tiene el estado pedido
        R-->>C: 200 fila actual (sin escribir ni loguear)
    else cero Admins activos distintos del objetivo
        R->>PG: ROLLBACK
        R-->>C: 409
    else ok
        R->>PG: UPDATE is_admin, level_id=NULL, subarea_id=NULL, tokens_valid_from=techo
        R->>PG: COMMIT
        R->>R: log admin_role_changed (via=put_admin_role)
        R-->>C: 200 UserManagementItem
    end
```

### 2. Dos degradaciones cruzadas

```mermaid
sequenceDiagram
    participant T1 as T1: A degrada a B
    participant PG as Postgres
    participant T2 as T2: B degrada a A
    T1->>PG: FOR UPDATE {A,B} (toma los dos)
    T2->>PG: FOR UPDATE {A,B} (espera en A)
    T1->>PG: otros activos sin B = {A} → UPDATE B; COMMIT
    PG-->>T2: re-evalúa WHERE: B ya no es Admin → devuelve {A}
    T2-->>T2: otros activos sin A = {} → 409
```

## Multi-tenancy y RBAC (obligatorio por `config.yaml` §rules.design)

| Aspecto | Cómo lo cumple |
|---|---|
| RLS | Toda lectura, lock y escritura corre como `mobeats_app` bajo `set_tenant_guc`. Los Admins de otra org no cuentan para la guarda ni se bloquean (V7, con test) |
| Sin atajo | El promovido gana acceso por las filas Admin **globales** que ya existen (`level_area_access`, `subject_kind='admin'`). No se siembra nada, y la resolución sigue sin mirar `is_admin` para el contenido |
| RBAC | Ninguna clave nueva ni reusada. El gate no depende de ninguna de las 6 (D1) |
| Escalada | Dar el rol exige el sujeto Admin en los dos caminos (D1, D5), y cada cambio deja una línea de auditoría (D8) |
| Invariante | Nunca cero Admins activos por esta vía, también bajo concurrencia (D2). El bootstrap sigue siendo el único camino del **primer** Admin |

## Interfaces / contratos

```python
# api/schemas/users.py
class SetAdminRoleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_admin: StrictBool  # requerido: sin default

# api/routers/users.py (forma, no código final)
class LastActiveAdminError(Exception): ...          # el handler lo traduce a 409

@dataclass(frozen=True)
class RoleChangeOutcome:
    row: UserManagementItem
    changed: bool
    before_is_admin: bool
    before_level_id: str | None
    before_subarea_id: str | None

async def apply_admin_role_change(
    conn: AsyncConnection, *, target_id: str, make_admin: bool
) -> RoleChangeOutcome: ...   # 404 como HTTPException, 409 como LastActiveAdminError
```

```ts
// lib/api/useSetAdminRole.ts
export interface SetAdminRoleVariables { userId: string; isAdmin: boolean }
// onSuccess (nivel hook): si es autodegradación → authStore.getState().clear();
// si no → invalidateQueries({ queryKey: ["users"] }). Nunca callbacks por llamada.
```

## Cambios de archivos

| Archivo | Acción | Decisión |
|---|---|---|
| `apps/backend/src/mobeats_kb/api/routers/users.py` | Modificar | Ruta `PUT`, `apply_admin_role_change`, tres constantes SQL, `_log_admin_role_change`, log en `create_user`, docstring del módulo (cinco rutas) — D1, D2, D3, D5, D7, D8, D9 |
| `apps/backend/src/mobeats_kb/api/schemas/users.py` | Modificar | `SetAdminRoleRequest`; el docstring `:263-271` apunta al requirement nuevo |
| `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/identity_adapter.py` | Modificar | Solo el comentario `:300` — D8 |
| `apps/backend/tests/integration/test_identity_provisioning.py` | Modificar | Solo el comentario `:1279` — D8 |
| `apps/backend/tests/unit/test_require_dependency.py` | Modificar | Entrada razonada en `_NO_AUTHORIZATION_DECISION` — D1 |
| `apps/backend/tests/unit/test_admin_role_route.py` | Crear | Test estructural (no `require_org.`), contrato del cuerpo y códigos con dependencias sobrescritas |
| `apps/backend/tests/integration/test_users_admin_role.py` | Crear | Guarda, lock, piso, auditoría, dos orgs, alta de Admin |
| `apps/frontend/lib/api/useSetAdminRole.ts` | Crear | D3, D6 |
| `apps/frontend/lib/users/adminRoleChange.ts` | Crear | Texto de la confirmación (pura) — D6 |
| `apps/frontend/types/api.ts` | Modificar | `SetAdminRoleRequest` |
| `apps/frontend/components/organisms/EditUserModal.tsx` | Modificar | Sección "Tipo de usuario", vista de confirmación, props `onSetAdminRole` e `isSelf`, docstring — D6 |
| `apps/frontend/app/(app)/users/page.tsx` | Modificar | `handleSetAdminRole` con el mapeo de estados; `isSelf` desde `claims.sub` — D6 |
| `apps/frontend/tests/unit/components/EditUserModal.test.tsx` | Modificar | Acotar `:227-246` (V6) y casos nuevos |
| `apps/frontend/tests/unit/lib/api/useSetAdminRole.test.ts`, `tests/unit/lib/users/adminRoleChange.test.ts` | Crear | — |
| `apps/frontend/tests/unit/lib/api/useAssignUserSubject.test.ts` | Modificar | Solo el comentario `:22` |

## Estrategia de testing: qué mata qué mutante

| Capa | Qué verifica | Mutante que muere |
|---|---|---|
| Unit | La ruta no depende de ningún `require_org.` (dependant recursivo, patrón de `test_destructive_route_authorization.py`) | Cambiar el gate a `require_org("configurar_roles_y_permisos")` (equivalente en comportamiento, D1) |
| Integración | Un Miembro **con los 5 permisos de plataforma** recibe 403 y la fila no cambia | Borrar el chequeo inline |
| Integración | Un Admin con **las 5 claves destildables apagadas** promueve y degrada (200) | Gatear por `crear_editar_desactivar_usuarios` u otra clave |
| Integración | Promover deja `is_admin=true`, `level_id` y `subarea_id` en NULL; la respuesta tiene la forma de `GET /users` | Olvidar limpiar la Sub-área (el CHECK no la ve) |
| Integración | Degradar a un Admin con una Sub-área residual (sembrada como owner) lo deja con el sujeto vacío | Limpiar solo al promover |
| Integración | Con 2 Admins activos, degradar uno da 200; degradar al último da 409 y no cambia nada | Borrar la guarda; `>= 2`; contar al objetivo |
| Integración | Admin activo A más Admin `pending` P: A se autodegrada → 409 | Quitar `status='active'` (D2) |
| Integración | Org B con Admins activos no salva al último Admin de la org A (409) | Guarda corrida sin GUC o por otro engine |
| Integración (**concurrencia**) | Dos Admins, T1 = A degrada a B sin commit, T2 = B degrada a A en una tarea. Se espera, con timeout, a que T2 figure esperando un lock (`pg_stat_activity.wait_event_type = 'Lock'` de su pid); commit de T1. Resultado: exactamente uno 200 y uno 409, y queda **un** Admin activo. La aserción final no depende del tiempo | Quitar `FOR UPDATE`: T2 no espera, los dos pasan y queda cero |
| Integración | Idempotencia: pedir el estado actual → 200, sin cambio de `tokens_valid_from` ni log | Escribir o loguear en el no-op |
| Integración | Un token con `iat` 60 s atrás: 200 antes; 401 después de degradar **y** después de promover | Quitar la suba del piso (en cada sentido) |
| Integración | Con el reloj de la app congelado (p. ej. `1_800_000_000.4`): un token con `iat` en ese mismo segundo recibe 401 y uno con `iat` en el segundo siguiente pasa; el piso guardado cae en un segundo entero | Usar el segundo truncado en vez del techo (V5); usar `now()` de Postgres (el reloj congelado deja de gobernar el piso) |
| Integración | Log real: `configure_logging` con reset + `capsys` sobre el **logger raíz**, no `caplog` (precedente `tests/unit/observability/test_logging_bootstrap.py`). Promover, degradar y alta de Admin emiten una línea con actor, objetivo, antes, después y `via`; el 409, el no-op y el alta de Miembro no emiten ninguna | Borrar la llamada en cada sitio; `.info`→`.debug`; loguear antes de la guarda o dentro de la transacción; loguear siempre en el alta |
| Integración | `POST /users` con `is_admin=true` por un Admin con la clave de creación destildada → 403; un Miembro → 403 | Relajar el gate del alta (D5) |
| Integración | `PATCH /users/{id}` sigue rechazando `is_admin` | Ya lo fijan `test_users_router.py:905, :1056, :1080`, **sin tocar** |
| Unit | Cuerpo `{}`, `{"is_admin":"true"}` y un campo extra → 422 | Default en `is_admin`; `bool` en vez de `StrictBool`; quitar `forbid` |
| Unit (ts) | Hook: `PUT /users/{id}/admin` con `{is_admin}`; invalida `["users"]`; autodegradación → `clear()` **aunque el componente se haya desmontado antes de resolver**; degradar a otro no llama a `clear()` | Mover el efecto a un callback por llamada; comparar contra el id equivocado |
| Unit (ts) | Modal: botón según el tipo; la confirmación lista las pérdidas; Cancelar no llama; Confirmar llama con el valor correcto; la sección aparece **con `areasNotice` puesto**; se muestra el 409 | Anidar la sección bajo la rama del catálogo; invertir el valor |
| Unit (ts) | `adminRoleChange`: tres textos (promover, degradar, autodegradarse) | Confundir autodegradación con degradación |
| Guards transversales | `token-ledger`, `text-field`, contraste, `no-light-mode`, `no-viewport-height-in-app-shell-pages` | Van **siempre** en el set dirigido |
| **Mutación obligatoria, al final** | El gate de los dos endpoints, la guarda, el `FOR UPDATE`, el techo del piso, las dos llamadas de log y su nivel | Backup re-tomado antes de cada ronda y verificado por hash; revertir con `cp`; distinguir exit 1 de exit 2 |

Los tests de integración corren con Docker arriba (`docker version`) y `KB_REQUIRE_INTEGRATION=1`,
como `mobeats_app` (patrón de `test_users_subject_assignment.py` y `test_duplicate_name_race.py`),
nunca como superusuario, que ignora RLS.

## Threat matrix

**N/A**: no hay shell, subprocesos, automatización de VCS/PR ni clasificación de ejecutables. La
frontera de autorización se trata en "Multi-tenancy y RBAC" y en la tabla de tests.

## Migración, despliegue y rollback

Sin migración. Un solo PR (D10). **Rollback**: revertir el commit quita la ruta y la UI. Las filas
promovidas o degradadas son estados válidos del CHECK y se corrigen por SQL; el log permite
reconstruir qué cambió. Un piso de revocación ya subido no se revierte (solo obliga a re-login).

## Las tres preguntas que el repo exige

1. **¿Qué pierde el usuario que hoy tiene?** El **promovido**: su sujeto de Miembro (Área, Nivel,
   Sub-área), los permisos de plataforma, la capacidad de compartir, su lugar en el buscador de
   destinatarios y **su sesión actual** (D3). Conserva su historial y sus proyectos personales (D4).
   El **degradado**: su sesión y **la entrada a la aplicación** (su login siguiente resuelve
   `no_access_grants`) hasta que le asignen Área y Nivel; conserva su historial. El **actor**, si se autodegrada: su sesión y el acceso
   a `/users`. Lo que **no** se pierde, verificado: conversaciones propias (D4) y copias ya
   compartidas.
2. **¿Qué pasa si la mutación resuelve con el modal desmontado?** El modal usa `mutateAsync` en su
   handler; lo que sigue al `await` (`setStatus`, `onOpenChange(false)`) es un no-op sobre un
   componente desmontado. El `onSuccess` **de nivel hook** sobrevive, y por eso lleva **solo**
   efectos que deben sobrevivir: invalidar `["users"]` y el `clear()` de la autodegradación. Esto es
   deseable: la sesión propia MUST cerrarse aunque el modal ya no esté. No hay callbacks por llamada
   (`mutate(v, {onSuccess})`), que se descartan con el siguiente `mutate`.
3. **¿Qué controles navegan a URLs que el cambio congela?** El degradado pierde `/users`, `/areas`,
   `/roles-permissions` (y subpáginas), `/sources` y `/drive-sync-log`. Sus enlaces entrantes son
   las entradas del menú de `UserMenuClient`, ya gateadas por `isAdminSubject(claims)`. Como el
   re-login no lo deja entrar mientras siga "Sin asignar" (`no_access_grants`), no llega a ninguna
   de esas rutas. Una vez asignado Área y Nivel, su sesión nueva trae claims frescos, el menú se
   reconstruye, y un marcador, una pestaña vieja o el retorno del login a `/users` caen en
   `AdminSubjectGate` → acceso denegado dentro del shell: falla cerrado.

## Lo que `sdd-spec` necesita escribir

| Capability | Requirement | Qué |
|---|---|---|
| `api-endpoints` | **ADDED** `put-users-admin-cambia-el-tipo-de-sujeto` | D7 completo: gate por sujeto Admin independiente de las 6 claves; 404/409/422; idempotencia; limpieza de Nivel y Sub-área; piso en los dos sentidos; guarda con `pending` excluido y resistencia a la concurrencia; auditoría después del commit; `PATCH` intacto |
| `api-endpoints` | **MODIFIED** `post-users-crea-usuario-pending-con-area-y-nivel-o-admin` | Gate = clave de creación ∧ sujeto Admin, dicho explícito; auditoría del alta con `is_admin=true`; escenarios de 403 (Miembro, Admin sin la clave) |
| `api-endpoints` | `patch-users-...` y `get-permisos-...` | **Sin cambios**. La referencia cruzada vive en el requirement nuevo |
| `identity-provisioning` | **MODIFIED** `bootstrap-del-primer-admin-por-comando-cli-idempotente` | La nota `:375-377` aclara "el **primer**"; los siguientes llegan por `POST /users` o por el `PUT` |
| `level-access-grants` | **MODIFIED** `seis-permisos-de-administracion-con-minimo-no-destildable` | Segundo camino de bloqueo total (degradar al último Admin) y la guarda que lo cierra |
| `level-access-grants` | **MODIFIED** `el-admin-es-un-sujeto-de-la-misma-tabla-de-grants` | Escenario: el promovido alcanza las áreas del Admin sin que se siembre nada |
| `frontend-app-shell` | **MODIFIED** `las-pantallas-de-administracion-son-solo-del-admin` | Control en `EditUserModal`, confirmación con pérdidas, la autodegradación cierra la sesión, dependencia de la lista (V3) |
| `frontend-auth` | **MODIFIED** `el-gate-de-acceso-del-frontend-define-acceso-por-tipo-de-sujeto` | Los claims se refrescan por el re-login forzado; la autodegradación hace `clear()`; no hay refetch de `/me` |
| `conversation-sharing-area-level` | — | Sin cambios (D4) |

## Lo que `sdd-tasks` necesita saber

- **Dos clústeres**: (1) backend: schema, núcleo, ruta, log, alta, allowlist, comentarios y los dos
  archivos de test (≥ 4 unidades); (2) frontend: tipo, hook, texto puro, modal, página y tests. El
  (2) solo depende del contrato de D7.
- `test_require_dependency.py` puede tener un conteo o un snapshot de la allowlist: revisarlo al
  agregar la entrada.
- La mutación del gate, la guarda, el lock, el piso y el log se corre **al final**, contra el código
  que se embarca.

## Riesgos

- **Carrera `PATCH` contra promoción**: `PATCH` lee `is_admin` sin lock. Si una promoción hace commit
  en medio, su `UPDATE level_id` viola `users_subject_shape` → 500. Falla cerrado, sin estado
  inválido. Cerrarlo exige `FOR UPDATE` en `_SELECT_USER_SQL` de `PATCH`: queda fuera de alcance y
  declarado. **Cerrado en la limpieza post-4R** (RESILIENCE-001): el `PATCH` es el único lector de esa
  consulta, así que el `FOR UPDATE` se agregó ahí; el `PATCH` espera, re-lee y responde 422.
- **Auditoría solo por log**: se pierde si el proceso muere entre el commit y el log, o si el nivel
  raíz sube a `WARNING`. La tabla persistente es un no-goal.
- **Re-login forzado del promovido** (D3): decisión de diseño, sujeta a veto.
- **La UI depende de `crear_editar_desactivar_usuarios`** para listar (V3); se puede recuperar.
- **Dependencia de la re-evaluación de `FOR UPDATE` en READ COMMITTED**: si alguien sube el
  aislamiento a `SERIALIZABLE`, la T2 fallaría con un error de serialización en vez de un 409. El
  test de concurrencia lo detectaría.

## Preguntas abiertas

- [ ] **Piso de revocación al promover** (D3). Default elegido: sí. Si el usuario lo veta, el
      promovido refresca recargando.
