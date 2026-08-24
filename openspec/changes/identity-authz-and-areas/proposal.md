# Propuesta: identity-authz-and-areas

**Carril:** Grande (migración + auth + RLS + permisos) → ciclo completo + 4R.
**Trazabilidad PRD:** §3 "Modelo RBAC", §3.1 "Jerarquía de Roles", §3.2 "Implementación Técnica"
(`docs/requirements/prd-knowledge-platform-v1.0.0.md:97-122`).
**Módulos afectados:** `apps/backend` (auth, RBAC, persistencia, migraciones), `apps/frontend`
(auth store, pantalla de Usuarios, build args), `charts/mobeats-kb`, `.gitlab/ci/build.yml`,
`infra/terraform/modules/cognito`.

---

## 1. El problema

Hoy los permisos viven en el token y el token los recibe de Cognito. Eso produce tres fallas
concretas, todas verificadas en el código:

1. **El requisito crítico del PRD está incumplido.** El PRD §3 (`:122`) exige: *"el acceso a un
   proyecto por parte de un usuario debe ser revocable en tiempo real […] sin necesidad de que el
   usuario haga logout"*. Con los permisos en el token eso es imposible: un ID token emitido vale
   hasta su `exp`, y la única revocación implementada es por `jti` en Valkey
   (`infrastructure/adapters/auth/valkey_blacklist_adapter.py:49-61`), que revoca **un token**, no
   **una persona**. Desactivar a alguien hoy no se puede hacer.
2. **No hay lugar en el esquema para un permiso de nivel organización**, aunque el PRD §3.1 (`:101`)
   diga que el RBAC es de dos niveles. `project_roles` tiene `PRIMARY KEY (user_id, project_id)`
   (`…/versions/20260603_0001_a1b2c3d4e5f6_rls_multitenant.py:107`): un grant de org no tiene dónde
   guardarse.
3. **La provisión de usuarios es manual y opaca.** El org, los proyectos y los roles se sostienen
   con atributos custom de Cognito (`custom:org_id`, `custom:project_ids`, `custom:roles_json`) que
   una Lambda copia al token (`infra/terraform/modules/cognito/lambda/pretoken.py:33-46`). La
   pantalla de Usuarios del frontend es 100% mock (`apps/frontend/types/users.ts:1-12`) porque no
   existe backend contra el cual cablearla.

Encima, el proveedor de identidad va a cambiar: la organización usa Google Workspace con correo
corporativo Tekiio, y federar Google detrás de Cognito agrega un salto sin aportar nada.

**No hay producción — solo AWS dev.** Es la razón por la que este cambio es viable ahora y no
después.

---

## 2. Decisiones

Cada decisión está tomada. Se registran acá con su alternativa rechazada para que la razón no se
pierda; no se reabren.

### D1 — Reset total de datos como precondición explícita

**Decisión:** se borran conversaciones **y** fuentes ingestadas; las collections se recrean con
información organizada.
**Consecuencia de diseño:** **NO hace falta migración de datos en ninguna parte.** Toda tabla
tocada por este cambio queda vacía antes de la migración de esquema.
**Alternativa rechazada:** migrar los datos existentes. Rechazada porque el contenido actual de dev
es material de prueba sin valor, y cada columna con semántica nueva (`owner_sub`, `users.status`,
`idp_subject`) exigiría un backfill inventado — un backfill que adivina es peor que una tabla vacía.

### D2 — Identidad: Google directo

**Decisión:** Google Workspace como IdP OIDC directo. **Cognito se retira.** Es el esquema final,
no una escala intermedia.
**Alternativa rechazada:** Google federado detrás de Cognito. Rechazada porque agrega un IdP, un
client secret y una Lambda para no resolver nada: los claims custom que Cognito inyecta son
exactamente lo que D3 deja de usar.

### D3 — Autorización desde la base de datos de la KB

**Decisión:** los permisos se resuelven leyendo la BD en cada request. Los claims dejan de ser la
fuente de verdad de permisos; el token solo prueba **quién** es el que llama.
**Alternativa rechazada:** seguir con claims + Lambda pre-token. Rechazada por el punto 1 del
problema: es la causa raíz de que el requisito de revocación en tiempo real del PRD sea
insatisfacible.
**Nota:** esto invalida el PRD §3.2 `:117` ("claims incluyen `org_id`, `project_ids[]`, `roles[]`")
y `:118` ("RBAC Service: microservicio Node.js" — ya reemplazado por `RbacService` en Python,
ADR-001). El spec delta debe corregir ambos.

### D4 — ARCOR es un **área**, no un cliente

**Decisión:** sigue habiendo **un solo org**. `Claims.org_id` se queda como `str` singular
(`ports/auth_port.py:19`) y **multitenancy NO se toca**: ni las políticas RLS existentes, ni las
FKs compuestas, ni el rol `mobeats_app`.
**Alternativa rechazada:** un org por cliente. Rechazada porque convertiría un cambio de
autorización en un cambio de multitenancy, y el PRD §3.2 `:116` ya arrastra una idea peor en la
misma dirección ("user pools separados por organización").

### D5 — Solo dos roles se asignan por ahora

**Decisión:** `org_admin` (Administrador) y `viewer` (solo lectura). `project_manager`, `analyst` y
`qa` siguen en el vocabulario (enum, CHECK de la BD, union TS, espejo de permisos del frontend) pero
**no se asignan** hasta que sus permisos estén definidos.
**Alternativa rechazada:** borrar los tres roles no usados. Rechazada porque el vocabulario existe
en **cuatro copias** —`domain/value_objects/enums.py:28-33`, el CHECK de
`…a1b2c3d4e5f6_rls_multitenant.py:50`, `apps/frontend/types/users.ts:27` y el espejo de permisos
`apps/frontend/lib/auth/useCan.ts:30-35`— y una de las cuatro es una migración. Sacarlos cuesta
igual que agregarlos y el PRD §3.1 los define.

### D6 — La creación de usuario NO depende del login; el login VALIDA contra lo creado

**Decisión:** un admin crea el usuario (email + rol) → mail de invitación → el usuario se autentica
con Google → el backend busca por **email verificado**:

| Estado en `users` | Resultado del login |
|---|---|
| no existe | **deniega** (401) |
| `pending` | **activa** en el primer login exitoso y guarda el subject del IdP |
| `active` | pasa |
| `inactive` | **deniega** (401) |

La búsqueda va por **email y NO por subject**, porque el admin conoce el email y no el futuro
subject de Google.
**Alternativa rechazada:** auto-provisión en el primer login (JIT). Rechazada porque cualquiera con
una cuenta del dominio entraría sin que un admin lo haya decidido, y el rol tendría que adivinarse.

### D7 — La forma del grant es `(usuario, alcance, rol)`

**Decisión:** tabla de grants nueva con alcance ∈ {org, área, collection}.
**Alternativa rechazada:** un `project_id` nullable en `project_roles`. Rechazada por dos razones
duras: Postgres no admite NULL en clave primaria, así que rompe `PRIMARY KEY (user_id, project_id)`
(`…a1b2c3d4e5f6:107`); y erosiona las FKs compuestas que esa migración construyó **a propósito**
para impedir grants cruzados entre orgs (`…a1b2c3d4e5f6:92-98`). Parchear el caso del admin obliga
a rehacerlo cuando llegan las áreas.

### D8 — El filtrado por área se resuelve a un conjunto de `project_id` en tiempo de resolución

**Decisión:** un grant de área se expande al conjunto de collections de esa área en el momento en
que se resuelve la identidad, y alimenta el `claims.project_ids` que ya consumen `RbacService`
(`application/services/rbac.py:69`) y el GUC de proyecto. **No** se agrega `area` como campo
indexado del chunk.
**Alternativa rechazada:** `area` como campo del mapping de OpenSearch. Rechazada porque exige
cambio de mapping **más reindex completo**, y la herramienta para aplicar un mapping nuevo **no
existe**: `ensure_index` hace `indices.create(..., ignore=400)`
(`infrastructure/adapters/search/opensearch_adapter.py:224-226`), que sobre un índice existente es
un no-op silencioso, y no hay ningún `put_mapping` en el backend.
**Corrección al enunciado original** (ver §5): el costo de **índice** es cero, el de **código de
consulta** no.

### D9 — `owner_sub` pasa a ser el id de usuario de la KB

**Decisión:** el subject del IdP vive como columna mutable en `users`; `conversations.owner_sub`
pasa a guardar el id de usuario de la KB.
**Alternativa rechazada:** seguir guardando el subject del IdP. Rechazada porque un cambio de
proveedor obligaría a reescribir la historia; con esta forma es un `UPDATE` por usuario.

### D10 — Compartir un chat es una **copia**, no un acceso compartido

**Decisión:** compartir hace un `INSERT` de una copia de la conversación con `owner_sub` = el
destinatario. **Cero cambios de política RLS.** El aislamiento se mantiene **por construcción**: la
copia es del destinatario, así que su propia política se la muestra sin excepciones ni subconsultas.

**Es una foto, y eso es la semántica elegida — no una limitación a disculpar.** Si el dueño sigue
conversando, el destinatario no ve lo nuevo. Si el destinatario responde, sigue **su copia**, que ya
era independiente desde el instante en que se creó, y nunca toca el original. "Te comparto este
chat" significa exactamente eso: te doy lo que tengo hasta acá.

**Alternativa rechazada:** acceso compartido, con tabla `conversation_shares` y política
`owner_sub = GUC OR EXISTS (SELECT 1 FROM conversation_shares …)`. Rechazada por dos razones. (1)
Reabre el aislamiento **por persona** que la migración de conversaciones se comprometió
explícitamente a no tocar — y `conversations` + `conversation_messages` son las **únicas** dos tablas
del sistema aisladas por persona. (2) Mete un `EXISTS` en subconsulta dentro de una política que
corre en **cada** query de conversación, incluido el listado que el sidebar pide en cada navegación.
El mecanismo exacto de la copia está en `design.md` §7 S3b.

---

## 3. Alcance

**S1 — Autorización desde la BD (identidad sin tocar).** `users.status` + subject del IdP como
columna, tabla de grants, resolución de org/collections/roles desde la BD, `GET /me`, el frontend
deja de leer permisos del token, reset de datos. Cognito sigue siendo la identidad.

**S2 — Google como identidad.** Config OIDC, `jti` retirado, revocación por estado de persona,
rebuild del frontend, reemplazo de `devAutoLogin`, Cognito retirado. **Más la pantalla de login
mínima:** marca Tekiio y un botón "Continuar con Google". Con Google directo **no hay formulario de
credenciales** — la pantalla de consentimiento la pone Google. Es una pantalla **propia**, no la
migración de los 5 frames de la sección `login` del ledger, que siguen excluidos (§4) porque fueron
diseñados para un formulario que ya no existe. Ver la corrección 4 de §5: la pantalla **ya existe**
y lo que falta es menos de lo que parece.

**S3 — Endpoints de usuarios + cablear la pantalla de Usuarios + desbloquear "compartir".** CRUD de
usuarios y grants, autorización de alcance org, generalización del test guardián. **Y los 9 puntos
del lote F del ledger de Figma** (`openspec/metrics/figma-migration-ledger.json`) que están
bloqueados por **el mismo** endpoint de usuarios/destinatarios que S3 construye — se agrupan acá por
la regla de agrupar en un ciclo lo que comparte la necesidad de schema/endpoint:

| Ref | Qué | Pts |
|---|---|---:|
| F.26 + F.27 | modal "compartir chat", dos estados | 2 + 2 |
| F.31 | selector de destinatarios: cuatro filas, cada una una **persona** (nombre 14/20 medium + email 12/16 regular) | 2 |
| F.30 | menú de conversación con el ítem "Compartir". **Corrección mayor registrada en el ledger:** el frame está mal etiquetado como "Opciones proyecto" y en realidad es el menú chevron de conversación, con "Renombrar" + "Compartir". F.25 ya construyó el menú; lo único que falta es el ítem "Compartir" | 2 |
| F.28 | toast de "compartido". Se desbloquea de rebote: su único consumidor es el flujo de compartir | 1 |
| | **Total** | **9** |

Dato relevante: **la app no tiene ningún primitivo de toast.** Lo único parecido es un bloque inline
ad hoc en `apps/frontend/components/organisms/ChatPanel.tsx:513-521` — que su propio docstring llama
"toast" (`:14`) sin serlo: no se auto-descarta, no apila y no usa portal. F.28 es **construir** el
primitivo, no reusarlo. (El ledger cita `ChatPanel.tsx:412-420` para ese alert; la referencia está
corrida — el alert está en `:513-521`.)

Con D10 resuelto (compartir = copia, sin cambios de política RLS), los 9 puntos entran en S3 con el
estimado de **+30-45 min**. La corrección 5 de §5 explica por qué el endpoint de destinatarios, por
sí solo, no alcanzaba.

**S4 — Áreas.** Tabla `areas`, `projects.area_id`, alcance `area` en los grants.

El orden y su justificación están en `design.md` §7 (S1 y S2 se refinan; ver §5).

---

## 4. Explícitamente FUERA de alcance

- **Multitenancy.** Sigue habiendo un solo org. No se toca ninguna política RLS existente, ni
  `Claims.org_id: str`, ni las FKs compuestas de `…a1b2c3d4e5f6`.
- **Migración de datos.** Precondición D1: no hay datos que migrar.
- **Los roles `project_manager`, `analyst`, `qa`.** Quedan en el vocabulario, sin asignarse (D5).
- **Retrieval multi-collection en una sola consulta — "preguntar y que busque en todas las
  collections del área".** **El área es alcance de AUTORIZACIÓN, no de retrieval.** Un grant de área
  decide *qué collections podés elegir*; no cambia *dónde busca una pregunta*, que sigue siendo una
  collection por consulta.
  **Por qué está afuera:** exigiría cambiar **los dos caminos de búsqueda**, y la pata semántica es
  estructuralmente de un proyecto. Concretamente: `RetrievalPort.semantic_search(query_vector,
  project_id: str, top_k)` (`ports/retrieval_port.py:64-69`) y su adaptador
  (`…/retrieval_adapter.py:71-76`) toman **un** `project_id`; el adaptador de OpenSearch construye
  `{"term": {campo: valor}}`, un valor exacto por campo, y **no existe** ninguna cláusula `terms`
  plural (`…/opensearch_adapter.py:386-387`); el retriever invoca las dos patas con un id
  (`rag/nodes/retriever.py:80-92`); y `_resolve_project_id` (`api/dependencies/rbac.py:49-90`) asume
  uno solo, con el test guardián detrás. Son cuatro superficies, una de ellas un port, más el
  fan-out de RRF que hoy compara dos rankings de un mismo proyecto.
  **Es el siguiente paso natural si el usuario lo pide**, y el índice **no** cuesta nada
  (`project_id` ya es `keyword`, `…/opensearch_adapter.py:67`: sin mapping nuevo, sin reindex). El
  costo es de código de consulta y de contrato de port, no de datos.
- **`area` como campo indexado del chunk** (D8).
- **Cache de la resolución de identidad.** Se mide primero; ver `design.md` §8 R6.
- **El campo `responsible`** de la pantalla mock de Usuarios (`apps/frontend/types/users.ts:58-66`):
  no tiene concepto de backend y no se inventa uno.
- **Los 7 nombres de rol del Figma.** Dos de ellos ("Líder de área Loc", "Líder de área Producto")
  nombran **área como si fuera un rol**; el implementador se negó y lo dejó escrito
  (`apps/frontend/types/users.ts:18-26`). Área no es un rol y no se reintroduce como tal.
- **La sección "Roles y permisos" del Figma — 3 frames, 9 puntos.** Excluida por el usuario el
  2026-08-23 y **sigue excluida**. La razón importa y va anotada: el vocabulario de roles del diseño
  es **otro modelo** —siete roles, incluyendo dos "líder de área" sin contraparte implementada— y
  las dos pantallas de detalle se llaman literalmente `detalle roles - lider de area` y
  `- consultor`, así que las pantallas **son sobre esos roles**
  (`figma-migration-ledger.json:38-70`). Como este cambio solo **asigna** `org_admin` y `viewer`
  (D5), migrar tres pantallas que describen siete roles sería dibujar permisos que la autorización
  no puede cumplir. Entra cuando se definan los otros cuatro roles y su permisología.
- **Los 5 frames de la sección `login` del Figma.** Diseñados para un formulario de credenciales que
  con Google directo no existe (`figma-migration-ledger.json:26-37`). La pantalla mínima de S2 es
  **propia**, no una migración de estos frames — no confundirlas.
- **F.29, el tooltip de "proyecto bloqueado" (1 pt).** Necesita un campo `status` en `Project`, y
  este cambio agrega `status` en `users`, **no** en `projects` (`GET /projects` devuelve solo
  `id` + `name`, `api/routers/projects.py:18-20`). **Podría** entrar como una columna más en la
  migración de S1 si el usuario lo pide; **no está incluido**.
- **Las tres variantes de navbar (F.32 / F.34 / F.35, 1 pt cada una).** Están marcadas
  `defer_to_consumer: true` (`figma-migration-ledger.json:164-193`). Si alguna pantalla de este
  cambio consume una, se construye con ella y se anota; si ninguna la consume, quedan pendientes.
  **No se construyen especulativamente:** este repo ya pagó una vez por un componente sin
  consumidor (`SourceCitation`), y el propio ledger lo cita como precedente (`:171`).
- **Producción.** No existe. Solo AWS dev.

---

## 5. Correcciones al enunciado de partida

Cinco afirmaciones de la conversación no sobreviven la verificación; ninguna invalida una decisión,
todas cambian el alcance o el orden. Las dos últimas llegaron con las decisiones de "compartir" y
la pantalla de login.

1. **"Costo en OpenSearch: cero" — cierto para el índice, falso para el código de consulta.**
   `project_id` ya es `keyword` en el mapping (`…/opensearch_adapter.py:67`), así que no hay cambio
   de mapping ni reindex. Pero **no existe un filtro `terms` (plural)**: `lexical_search` construye
   `{"term": {field: value}}`, un valor exacto por campo (`…/opensearch_adapter.py:386-387`). Y la
   pata semántica es igual de singular: `semantic_search(query_vector, project_id: str, top_k)`
   (`ports/retrieval_port.py:64-69`), invocada con **un** `project_id`
   (`rag/nodes/retriever.py:92`). Empujar un conjunto exige tocar las dos patas.
   **Resolución:** el área se resuelve a un conjunto **en la resolución de identidad**, que es donde
   sirve para autorizar y no cuesta nada (D8). El retrieval que barre un área entera queda fuera de
   alcance (§4).
2. **La migración del rol `mobeats_reconciler` es `e6f7a8b9c0d1` — el número es correcto, el título
   engaña.** Es `add_sources_updated_at`
   (`…/versions/20260816_0001_e6f7a8b9c0d1_add_sources_updated_at.py:119-196`): el segundo rol de BD
   viaja en la Parte 2 de una migración cuyo nombre solo menciona la Parte 1. El precedente existe y
   es exactamente el que `design.md` §3 reusa.
3. **La lógica de slicing S1→S2 tiene un hueco: S2 rompe el frontend.** El `authStore` rechaza un
   token sin `org_id`/`project_ids` con `missing_claims` → `no_access`
   (`apps/frontend/stores/authStore.ts:158-171`), el selector de proyectos se llena desde
   `claims.project_ids` (`apps/frontend/components/molecules/ProjectSelector.tsx:4-10`) y `useCan`
   lee `claims.roles[projectId]` (`apps/frontend/lib/auth/useCan.ts:58-61`). Google no emite ninguno
   de los tres. Entre S2 y S3 el frontend se queda sin lista de collections y con todos los
   permisos en `false`.
   **Resolución:** `GET /me` se adelanta a **S1**, donde el backend ya resolvió todo desde la BD y
   Cognito sigue emitiendo los claims — el frontend puede migrar a `/me` mientras las dos fuentes
   coinciden. Detalle en `design.md` §7.
4. **La pantalla de login mínima NO es una pantalla nueva: ya existe y funciona.**
   `apps/frontend/app/(auth)/login/page.tsx` tiene marca Tekiio (`h1: "Tekiio Knowledge Base"`,
   `:93`), un botón que dispara `login()` → `signinRedirect()` con PKCE (`:102-107`), el banner de
   error con su tabla exhaustiva de códigos (`:28-32`, `:94-101`) y la rama del spinner de
   `devAutoLogin` (`:75-88`).
   **Resolución:** S2 no diseña una pantalla, la **ajusta**, y el trabajo real es de copy: el rótulo
   del botón dice literalmente *"Iniciar sesión con Keycloak"* (`apps/frontend/messages/es.json:15`,
   `en.json:15`) y `errorNoAccess` dice *"…que te asigne una organización y un proyecto"*
   (`es.json:19`), que después de S1 es **falso** — el admin asigna una fila de usuario y un rol, no
   una organización. Los dos textos (× 2 locales) son parte de S2. Sigue valiendo lo que dijo el
   coordinador sobre no confundirla con los 5 frames excluidos: eso no cambia, solo cambia cuánto
   cuesta.
5. **"Compartir" no está bloqueado solo por un endpoint de destinatarios. Está bloqueado por la
   RLS.** El ledger describe el bloqueo desde el frontend ("needs a users/recipients endpoint that
   does not exist", `:114`, `:152`, `:162`) y eso es cierto pero incompleto. `conversations` está
   aislada **por persona**: su política compara `owner_sub` contra `app.current_user_sub`
   (`…/versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py:107`) y
   `conversation_messages` hereda el aislamiento por una FK de tres columnas (`:165-166`). **Un
   destinatario que no es el dueño recibe 0 filas, por diseño.** Construir el modal y el endpoint de
   destinatarios produce un botón que manda un mensaje que nadie puede abrir.
   **Consecuencia:** los 9 puntos no se desbloqueaban con un endpoint, se desbloqueaban con una
   **decisión sobre qué significa compartir** — una de cuyas dos respuestas era una migración con
   cambio de política RLS sobre las únicas dos tablas aisladas por persona. **Resuelto en D10:**
   copia/snapshot, cero cambios de política. Los 9 puntos quedan ejecutables en S3.

---

## 6. Plan de rollback

| Slice | Rollback |
|---|---|
| **S1** | `alembic downgrade` de la migración (tablas y columnas nuevas, sin datos que perder por D1) + revert del backend. Cognito nunca se tocó, así que el rollback devuelve la app al estado anterior sin pasos de infraestructura. El rol `mobeats_identity` sigue el contrato de `mobeats_reconciler`: `DROP OWNED BY` y el rol queda en pie (`…e6f7a8b9c0d1:199-224` documenta por qué no se dropea). |
| **S2** | Rebuild del frontend con el issuer/client de Cognito (`.gitlab/ci/build.yml:79-81`) + revert del backend + revert de los values de Helm. El user pool de Cognito **no se destruye hasta que S2 lleve una semana verde**: es el rollback. **Advertencia de Terraform, repetida dos veces en el código:** si un `plan` muestra `-/+ replace` sobre el user pool en vez de `~ update in-place`, PARAR. |
| **S3** | Revert del router + de la pantalla; la pantalla vuelve a mock. Más un `alembic downgrade` que dropea `conversations.shared_by_user_id`. **Ninguna política RLS se revierte** — D10 no cambió ninguna, que es justamente por qué se eligió. Las conversaciones copiadas antes del rollback **sobreviven** como conversaciones normales del destinatario: son filas legítimas con su dueño, indistinguibles de las propias una vez que se cae la columna de procedencia. Es aceptable (nadie pierde datos) y hay que decirlo, porque el rollback no des-comparte nada. |
| **S4** | `alembic downgrade` de la migración de áreas. Los grants de alcance área se borran con la columna; los de org y collection siguen intactos. |

**Punto de no retorno:** la destrucción del user pool de Cognito (final de S2). Antes de eso todo es
reversible con un rebuild.
