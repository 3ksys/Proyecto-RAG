# Proposal: asignar-rol-administrador

> Carril **Grande**: cambia quién puede otorgar acceso total a la organización. No trae migración de
> schema, pero toca autorización, sesiones y una invariante de la organización ("siempre hay un
> Admin"). Artefactos en español neutro, como el resto de `openspec/specs/`.
>
> **Trazabilidad al PRD** (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`):
>
> | Parte del cambio | Sección | Cobertura |
> |---|---|---|
> | Marcar a alguien como Administrador | UC-R1 (`:205-207`), tabla de tipos (`:150`) | **Parcial.** El PRD cubre la marca **en el alta** (y ya está implementada, ver C1). No dice cómo cambiarla después |
> | Admin y Miembro son tipos excluyentes: el Admin no tiene Área, Sub-área ni Nivel | `:150`, UC-R1 `:206-207` | **Cubierta.** Rige el borrado de Nivel y Sub-área al promover |
> | Nunca quedar sin forma de volver atrás desde la UI | §5.7 (`:324-329`), §6.4 (`:485-489`) | **Cubierta por analogía.** El PRD lo plantea para destildar permisos; degradar al último Admin es un segundo camino al mismo bloqueo |
> | Asignar y quitar el rol desde Usuarios, solo un Admin | — | **No cubierta.** Es una decisión del usuario que extiende el PRD |
> | Degradar invalida la sesión; auditoría por log | — | **No cubierta.** Son decisiones técnicas de seguridad |

## Intent

Hoy un usuario existente no puede cambiar de tipo. `PATCH /users/{id}` rechaza por contrato tanto un
cuerpo con `is_admin` como un objetivo que sea Admin (`api-endpoints/spec.md:1061-1068`;
`users.py:585`). Para promover o degradar a alguien hay que tocar la base a mano. Tampoco hay
ninguna guarda que impida quedarse sin administradores.

**Decisiones del usuario (cerradas):** desde Usuarios se puede **asignar y quitar** el rol
Administrador; **solo un Admin** puede hacerlo; no hay otra necesidad de schema, auth o permisos que
agrupar en este ciclo.

## Scope

### In Scope

1. **Endpoint dedicado** (p. ej. `PUT /users/{id}/admin` con `{is_admin}`). `PATCH /users/{id}`
   **no cambia**: sigue sin nombrar `is_admin`, y sus tests de ausencia siguen vigentes.
2. **Gate por sujeto Admin**, nunca por una clave destildable. El mecanismo se define en D1.
3. **Guarda del último Admin activo**: la organización nunca queda con cero Admins activos, y la
   guarda resiste degradaciones concurrentes (con lock). **Autodegradación** permitida solo si queda
   otro Admin activo.
4. **Promover** borra `level_id` y `subarea_id`. El CHECK `users_subject_shape` obliga el primero y
   no cubre el segundo. **Degradar** deja al usuario "Sin asignar"; después se le asigna Área+Nivel
   con el flujo existente.
5. **Degradar sube `tokens_valid_from`** del degradado (es una columna por usuario), y eso fuerza el
   re-login.
6. **Auditoría por log estructurado**: actor, objetivo, estado anterior y posterior. Se corrige el
   comentario falso "acción AUDITADA" (`identity_adapter.py:300`), que también está repetido en
   `test_identity_provisioning.py:1279`.
7. **UI en Usuarios**: control para asignar y quitar el rol, visible solo para el Admin. Al promover,
   una confirmación dice qué pierde el usuario: Área, Nivel, permisos de plataforma y la capacidad de
   compartir. Los errores de la guarda (último Admin) se muestran legibles.
8. **Alta de administradores (`POST /users` con `is_admin=true`)** — agregado por decisión del
   usuario (D5): emite el mismo log de auditoría que el cambio de rol, y dar el rol exige el mismo
   predicado de sujeto Admin. Cómo se cumple sin ampliar ni recortar lo que habilita la clave de
   creación: `design.md` D5.

### Out of Scope (no-goals explícitos)

| No-goal | Razón |
|---|---|
| Desactivar usuarios (`status='inactive'`) | Hoy no existe ningún escritor de ese estado (`page.tsx:33-43`); es otra capability |
| Tabla de auditoría persistente | Requiere migración. El log estructurado alcanza para este slice |
| Variantes o niveles del rol Admin | El PRD define Admin como rol único, sin variantes (`:483-484`) |
| Asignar Área+Nivel en el mismo acto de degradar | Se reusa el flujo existente de `PATCH` |
| ~~Cambiar el gate de `POST /users` con `is_admin=true`~~ | **Pasó al alcance** (ítem 8, D5 resuelta por el usuario) |
| Refresco en vivo de sesiones ajenas (push/websocket) | El backend ya lee `is_admin` de la base en cada request (`auth.py:129`) |

## Aclaraciones contra el árbol (contradicciones con el brief)

- **C1. El bootstrap NO es el único escritor de `is_admin=true`.** `POST /users` ya acepta
  `is_admin: bool = False` (`schemas/users.py:207`) y lo inserta (`users.py:409,438`). El checkbox
  de UC-R1 existe (`NewUserModal.tsx`), y el alta está protegida por
  `require_org("crear_editar_desactivar_usuarios")`, que **es destildable**. Esto trae tres
  consecuencias:
  - crear un Admin nuevo y promover uno existente quedarían con gates distintos (D5);
  - la escalada sin rastro **ya existe hoy** por el alta, así que la auditoría de este cambio no la
    cierra del todo;
  - la afirmación de la exploración ("hoy el único escritor es `bootstrap_admin.py:147`") es falsa.
- **C2. `identity-provisioning:375-377` no queda falso.** El texto dice que el bootstrap es el único
  camino para que exista el **primer** sujeto capaz de asignar sujetos, y eso sigue siendo cierto:
  promover exige un Admin previo. Basta con un delta que lo aclare; no hace falta reescribirlo.
- **C3. `require_admin_subject()` no sirve tal cual.** Exige `collection_id`
  (`test_require_dependency.py:971`), y este endpoint tiene alcance de organización. El precedente
  real es `GET /admin/permissions`: un chequeo inline de `profile.is_admin` más su entrada en la
  allowlist `_NO_AUTHORIZATION_DECISION` (`:935`). Hay una alternativa:
  `require_org("configurar_roles_y_permisos")`, la clave mínima **no destildable**, que según
  `api-endpoints:1894` se reduce exactamente a `is_admin`. Ver D1.
- **C4. Los tests de backend que fijan la ausencia NO se tocan.** Siguen protegiendo al `PATCH`, que
  no cambia: `test_users_router.py:905, :1056, :1080`. Los de frontend (`EditUserModal.test.tsx:227-246`
  y `useAssignUserSubject.test.ts:22`) dependen de dónde viva el control (D6). El docstring de
  `schemas/users.py:263-271` ("el cambio de tipo necesita su propia decisión y requirement") se
  actualiza para apuntar a este requirement.

## Las tres preguntas que el repo exige

1. **¿Qué pierde el usuario que hoy tiene?**
   - **El promovido** pierde su sujeto de Miembro (Área, Nivel y Sub-área), los permisos de
     plataforma (`crear_proyectos`, compartir) y la capacidad de compartir (`conversations.py:790`).
     Además deja de figurar en el buscador de destinatarios (`users.py:246`). Las copias ya
     compartidas persisten y sus proyectos personales siguen legibles.
   - **El degradado** pierde todo acceso hasta que le asignen Área+Nivel.
   - **Pregunta para design**: qué pasa con las conversaciones de ámbito Área de uno y de otro. La
     exploración no lo verificó (D4).
2. **¿Qué pasa si una operación async resuelve con el componente desmontado?**
   - La mutación puede resolver con el diálogo de confirmación ya cerrado. La invalidación de la
     lista de usuarios va a nivel hook. Ningún efecto sobre estado del componente puede vivir en un
     `onSuccess` de nivel hook, que sobrevive al desmontaje, ni en un callback por llamada, que se
     descarta con el siguiente `mutate`.
   - **La autodegradación** es el caso fuerte: la respuesta llega cuando la sesión propia ya quedó
     invalidada, y la UI no debe seguir mostrando pantallas de Admin.
3. **¿Qué controles navegan a URLs que el cambio congela?**
   - El degradado pierde `/users`, `/areas`, `/roles`, `/sources` y `/drive-sync-log`. Sus
     marcadores y pestañas abiertas caen en `AdminSubjectGate`, que tiene que resolver con los claims
     nuevos y no con los cacheados.
   - El promovido no ve las entradas de Admin del menú hasta que se refresque `/me`: el frontend
     solo lo pide en `setSession` (`authStore.ts:111,162`). Ver D3.

## Decisiones abiertas (se resuelven en `design`)

| # | Decisión | Nota |
|---|---|---|
| **D1** | Mecanismo del gate por sujeto | Chequeo inline con entrada en la allowlist (precedente `GET /admin/permissions`), o `require_org("configurar_roles_y_permisos")` (C3) |
| **D2** | Qué cuenta como "Admin activo" y cuál es el lock | **RESUELTA (usuario):** un `pending` (nunca inició sesión, p. ej. el del bootstrap) **no cuenta**. El lock lo fija `design.md` D2 |
| **D3** | Refresco del promovido y del actor que se autodegrada | Recargar, refetch de `/me` o re-login |
| **D4** | Conversaciones de ámbito Área del promovido y del degradado | Verificar contra `conversation-sharing-area-level` y `require_scope` |
| **D5** | Asimetría con `POST /users` (C1) | **RESUELTA (usuario):** el alta con `is_admin=true` entra en este ciclo, con el mismo log y el mismo gate que el cambio de rol (Scope, ítem 8). El mecanismo, en `design.md` D5 |
| **D6** | Dónde vive el control | Dentro de `EditUserModal` o como una acción separada de la fila |

## Capabilities

### New Capabilities
- Ninguna.

### Modified Capabilities
- `api-endpoints`: requirement nuevo para el endpoint dedicado (gate, guarda del último Admin, borrado de Nivel y Sub-área, suba de `tokens_valid_from`, log). `post-users-crea-usuario-pending-con-area-y-nivel-o-admin` (`:890`): gate explícito y log del alta con `is_admin=true` (D5). `patch-users-asigna-el-sujeto...` (`:1033`, `:1061-1068`) **no cambia**, salvo quizás una referencia cruzada.
- `identity-provisioning`: aclaración en `bootstrap-del-primer-admin...` (`:375-377`) (C2).
- `level-access-grants`: `el-admin-es-un-sujeto-de-la-misma-tabla-de-grants` (`:90`) y `seis-permisos...` (`:244`). Hay un segundo camino de bloqueo total, y la guarda lo cierra.
- `frontend-app-shell`: `las-pantallas-de-administracion-son-solo-del-admin` (`:844`). El control y el comportamiento después de un cambio de rol.
- `frontend-auth`: `el-gate-de-acceso-del-frontend...` (`:1055`). Los claims se refrescan después de un cambio de rol (D3).
- `conversation-sharing-area-level`: solo si D4 cambia algún comportamiento.

## Approach

Una transacción: `set_tenant_guc` → lock (D2) → lectura del objetivo → guarda → `UPDATE` que nombra
**solo** `is_admin`, `level_id`, `subarea_id` y, si degrada, `tokens_valid_from` → log estructurado.
El caso idempotente (ya tiene el rol pedido) responde sin escribir. En el frontend: un hook de
mutación con invalidación a nivel hook, un diálogo de confirmación con la lista de pérdidas y el
manejo de la autodegradación.

## Affected Areas

| Área | Impacto | Descripción |
|---|---|---|
| `apps/backend/src/mobeats_kb/api/routers/users.py` | Modified | Endpoint nuevo |
| `apps/backend/src/mobeats_kb/api/schemas/users.py` | Modified | Request y response; docstring `:263-271` |
| `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/identity_adapter.py` | Modified | Comentario `:300` |
| `apps/backend/tests/unit/test_require_dependency.py` | Modified | Solo si D1 elige la allowlist |
| `apps/frontend/components/organisms/EditUserModal.tsx` (o la fila de la tabla de Usuarios, D6), hooks de usuarios | Modified/New | Control, confirmación y hook |
| `apps/frontend/.../authStore.ts`, `AdminSubjectGate.tsx` | Modified | Según D3 |
| `openspec/specs/{api-endpoints,identity-provisioning,level-access-grants,frontend-app-shell,frontend-auth}` | Modified | Deltas |

## Risks

| Riesgo | Prob. | Mitigación |
|---|---|---|
| **Bloqueo total**: cero Admins activos | Alta sin guarda | Guarda en la misma transacción que la escritura, con test de integración y mutación sobre la guarda |
| **Carrera**: dos Admins se degradan a la vez y los dos pasan la guarda | Media | Lock (D2) y test concurrente con dos conexiones reales |
| **Escalada sin rastro** | Media | Log estructurado con actor y objetivo. C1: el alta ya permite escalar sin log (D5) |
| **Frontend rancio**: el degradado sigue viendo la UI de Admin | Alta sin D3 | Suba de `tokens_valid_from` más el gate con claims frescos |
| **Pérdida silenciosa al promover** (Nivel, Sub-área, permisos) | Alta sin UI | Confirmación explícita y la respuesta devuelve el sujeto resultante |
| **Gate destildable por error** | Baja | Test: un Admin sin `crear_editar_desactivar_usuarios` igual puede promover y degradar |

## Rollback Plan

Revertir el commit elimina el endpoint y la UI. No hay migración. Las filas ya promovidas o
degradadas quedan en un estado válido del CHECK y se corrigen con el mismo endpoint (antes del
revert) o por SQL. El log estructurado permite reconstruir qué cambió.

## Dependencies

- Docker arriba (`docker version`) y `KB_REQUIRE_INTEGRATION=1`: la guarda y la carrera se prueban
  contra Postgres real.

## Success Criteria

- [ ] Un Admin promueve a un Miembro, y la fila queda con `is_admin=true`, `level_id` y `subarea_id` en NULL.
- [ ] Un Admin degrada a otro Admin, que queda "Sin asignar", y su sesión vigente recibe 401.
- [ ] Un no-Admin recibe 403. Un Admin sin claves destildables igual puede operar.
- [ ] Degradar al último Admin activo responde con error, también bajo concurrencia. Las mutaciones sobre la guarda y el lock dan rojo.
- [ ] Cada cambio emite un log estructurado con actor, objetivo, antes y después.
- [ ] `PATCH /users/{id}` sigue rechazando `is_admin`, con sus tests de ausencia sin cambios.
- [ ] La UI avisa lo que se pierde antes de promover, y el autodegradado no ve pantallas de Admin.
- [ ] D1 a D6 quedan resueltas en `design.md`.

## Proposal question round

Las decisiones de producto están cerradas. Quedan dos preguntas que `design` no puede inventar:

| Pregunta | Supuesto si no se contesta |
|---|---|
| **C1/D5:** hoy, un Admin con `crear_editar_desactivar_usuarios` ya puede **crear** un Admin nuevo. ¿Se acepta esa asimetría con el gate de promover? | **Contestada:** no se acepta; el alta de Admin entra en el ciclo con el mismo log y el mismo gate |
| **D2:** ¿un Admin `pending` que nunca se logueó cuenta para la guarda? | **Contestada:** no cuenta; solo cuentan los `active` |
