# Exploración: lote #2b — el dominio de conversación

> Fase `sdd-explore`. Investigación únicamente. Destinatario: `sdd-propose`.
> Artifact store `hybrid`. Espejo de Engram `sdd/figma-conversation-domain/exploration` (#2115).
> Árbol inspeccionado: `dev` @ `a19a9e8`, limpio — con el lote #2a ya mergeado y archivado.
>
> **Dos correcciones del orquestador sobre el reporte de la fase**, verificadas antes de aterrizar
> este documento:
> 1. El encabezado original decía haber inspeccionado `feat/figma-shell-home-migration` @ `a87020d`.
>    Es falso: el documento cita `SourcesDrawer`, `AnswerFeedbackControls`, `EmptyQueryState`,
>    `lib/chat/queryPhase.ts` y el `CitationChip` local de `MessageBubble` — todos artefactos de
>    #2a que no existen en ese árbol. Leyó el árbol correcto; la referencia estaba mal.
> 2. En §8 el reporte citaba `projectIds.length > 1`. El código dice `> 0`
>    (`app/(app)/chat/page.tsx:60-63`). El defecto es real y con `> 0` es **más** fácil de
>    disparar, no menos. Corregido abajo.

## 0. Resumen ejecutivo — tres hallazgos que cambian el diseño

1. **No existe ninguna fila en `users`, ni en dev ni en prod.** La tabla la crea la migración B2
   pero ningún código de producción la lee ni la escribe; `scripts/seed_tenant.py:86,94` siembra
   sólo `orgs` y `projects`. `claims.sub` tiene CERO ocurrencias en `apps/backend/src`. Una
   `conversations.user_id` con FK compuesta a `users(id, org_id)` —el patrón de cada tabla del
   repo— fallaría en el primer INSERT.
2. **La lista de conversaciones y `ChatPanel` viven en dos caches de TanStack Query distintas.**
   `QueryClientProvider` raíz en `app/providers.tsx:102`; `chat/page.tsx:32-43` monta un SEGUNDO
   `QueryClient` anidado. El sidebar cuelga del layout `(app)` ⇒ provider raíz. Invalidar
   `["conversations", …]` desde `ChatPanel` no refrescaría el sidebar.
3. **El riel de iconos hace visible un defecto ya fijado por test.** Los dos módulos apuntan al
   mismo `href: "/chat"` (`lib/navigation/modules.ts:48,56`) y `AppNav.tsx:80,96,108-111` quita
   `aria-current` a ambos pero mantiene el estilo activo en LOS DOS. En un riel de dos iconos eso
   son dos iconos resaltados; Figma muestra uno.

**Verificación independiente del orquestador** — los tres confirmados: `claims.sub` y SQL contra
`users` dan 0 en `apps/backend/src`, y `users` sólo aparece en las dos migraciones que la crean;
los dos `QueryClientProvider` están en `providers.tsx:102` y `chat/page.tsx:40`; los dos `href:
"/chat"` están en `modules.ts:48,56` y el estilo activo cuelga de `isActive`, no de
`isCurrentPage`.

Alcance recomendado: dividir #2b en dos changes encadenados, costura en el contrato HTTP (§7).

## 1. El camino de `/query` de punta a punta

Frontend: `lib/api/useQueryKnowledge.ts:44-62` (`useMutation`, `QueryInput = {project_id,
question}` líneas 21-24, `top_k` hardcodeado 10 en línea 55, acotado por `QUERY_TIMEOUT_MS`);
`types/api.ts:21-74` (`QueryRequest`/`QueryResponse`, `QuerySource {source_url, chunk_index}`
líneas 33-36, tipos a mano no generados de OpenAPI por AD-B6-5); `ChatPanel.tsx:130-152`.

Backend: `api/routers/query.py:58-140` — composition root `require(Action.READ)` → `sm()` →
`session.begin()` → `set_tenant_guc(conn, claims)` → `PgVectorRetrievalAdapter(conn)` +
`PostgresSourceFormatReader(conn)` → `QueryKnowledgeUseCase.execute(...)` → `QueryResponse`.
`api/schemas/query.py:44-141`: `top_k` acotado `gt=0, le=100`; `confidence` DEPRECADO pero jamás
se deja de emitir (cadena de fallo exacta documentada en el docstring líneas 84-103).
`application/use_cases/query_knowledge.py:126-131` devuelve exactamente
`{"answer","sources","confidence","usage"}`.

Qué necesita además una conversación y hoy no existe: identidad y título de la conversación,
orden del turno, marca de última actividad para ordenar la lista, dueño (§4), y opcionalmente el
voto de feedback (hoy `useState` en `ChatPanel.tsx:140`, declarado fuera de alcance por #2a —
NO absorberlo por inercia).

`POST /query` hoy no acepta ni devuelve identificador de conversación; el contrato está declarado
en `openspec/specs/api-endpoints/spec.md:177` (`post-query`) y espejado a mano en `types/api.ts`.

## 2. Precedente de modelado de dominio (agregado `Source`, leído completo)

Entidad `domain/entities/source.py`: `@dataclass(frozen=True)`, sólo stdlib, ids como VO tipados;
los campos con default se declaran AL FINAL y con su razón en el docstring (líneas 28-37);
`created_at` está en la entidad pero NO se persiste (columna con `DEFAULT now()`, docstring de
`SourceRepositoryPort.insert` líneas 124-126).

Ids `domain/value_objects/ids.py`: `OrgId/ProjectId/SourceId/ChunkId/UserId`, todos el mismo
molde — frozen dataclass con `value: str`, guard de no-vacío en `__post_init__`, classmethod
`generate()` con `uuid.uuid4()`, `__str__`. `ConversationId` va acá. `UserId` (líneas 88-104) ya
existe y NO tiene consumidores.

Puerto `ports/source_repository_port.py`: `abc.ABC`, métodos async; import de la entidad sólo bajo
`TYPE_CHECKING` (20-21); las lecturas NO devuelven la entidad sino dataclasses frozen angostas de
proyección (`DeletedSourceRef`, `ActiveSourceRef`, esta última con angostura por seguridad —
nunca `config`, que puede llevar `api_key`); contrato repetido en cada método: corre dentro de una
transacción ya abierta con el GUC ya seteado, el caller es dueño del ciclo de vida (116-119);
errores de dominio del puerto en el puerto (`SourceLockTimeoutError`, 92-109).

Adaptador `infrastructure/persistence/postgres/source_repository.py`: **NO hay modelos
declarativos de SQLAlchemy en ningún lugar del repo** — `env.py:46` fija `target_metadata = None`.
Constantes `sa.text(...)` a nivel de módulo (45-50, 117-120). Nunca commit/rollback, nunca setea
el GUC. `RETURNING id::text` para devolver el id canónico leído de la fila, no el string del
caller (corrección RISK-001, `source_repository_port.py:26-46`).

Desvío a conocer: `GET /projects/{project_id}/sources` NO pasa por el puerto — su SQL vive inline
en `api/routers/sources.py:254-281` (`_LIST_SOURCES_SQL`). Hay precedente de las dos formas; la
documentada como correcta es el puerto ("deuda #1 / B3 refactor").

Import-linter, `apps/backend/pyproject.toml:227-313`, exactamente 3 contratos: capas
`api→application→rag→ports→domain`; pureza de `domain/application/ports/rag` (sin sqlalchemy,
asyncpg, redis, boto3, httpx, jose, …); `mobeats_kb.infrastructure` sólo lo tocan adaptadores
(`api/` es composition root y sí puede). Tipar el puerto con `AsyncConnection` sin `TYPE_CHECKING`
ROMPE el build.

## 3. Convenciones de Alembic

Ubicación: `alembic.ini:11` → `script_location = src/mobeats_kb/infrastructure/persistence/postgres`;
versiones en `.../postgres/versions/`. Nombre `YYYYMMDD_NNNN_<revid>_<slug>.py`. Cadena de
revisiones hex a mano y legible: `a1b2c3d4e5f6` → `b3c4d5e6f7a8` → `c4d5e6f7a8b9` →
`d5e6f7a8b9c0` → `e6f7a8b9c0d1` (head); el siguiente natural es `f7a8b9c0d1e2`. Sin autogenerate:
todo `op.execute("""…""")`. Plantilla `postgres/script.py.mako`.

Receta de RLS para tabla nueva (de `20260605_0001_b3c4d5e6f7a8`), en este orden:
`CREATE TABLE` con `org_id uuid NOT NULL REFERENCES orgs(id)`; `UNIQUE (id, org_id)` si algo la
referenciará con FK compuesta; `FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)`
(cierra la fuga cross-tenant R3/R7 — la validación de FK no está sujeta a RLS);
`GRANT SELECT, INSERT, UPDATE, DELETE … TO mobeats_app`; `ENABLE` **y** `FORCE ROW LEVEL
SECURITY`; `CREATE POLICY tenant_isolation_<t> … FOR ALL USING/WITH CHECK (org_id = NULLIF(
current_setting('app.current_org_id', true), '')::uuid)`. **`NULLIF` es load-bearing** con
corrección real detrás (`20260603_0001:170-177`): tras el reset de `SET LOCAL` en conexión de
pool el GUC devuelve string vacío, no NULL, y el cast crudo levantaría un 500 en vez de filtrar
0 filas. `downgrade()` en orden inverso: políticas → índices → tablas en orden de FK.

`updated_at`: TRIGGER, no `SET` por statement (`20260816_0001:96-117`), `BEFORE UPDATE … FOR EACH
ROW WHEN (pg_trigger_depth() = 0)`; su razón: una columna que cada escritor debe recordar tocar va
a estar mal en silencio. Una conversación lo necesita para ordenar la lista por actividad ⇒
reusar este patrón.

Tests: SÍ existe reversibilidad — `tests/integration/test_vector_persistence.py:348`
`test_migration_downgrade_removes_column_and_index`, baja a revisión EXPLÍCITA (`alembic downgrade
b3c4d5e6f7a8`, línea 385) y vuelve a subir a head (línea 435). **NO existe** ningún test de head
único de Alembic (`grep` de `alembic heads`: cero). Precedente de test de política por rol:
`tests/integration/test_reconciler_role_policy.py`.

## 4. Cómo llegan `org_id` y el usuario — y el hallazgo bloqueante

Cadena: `get_current_claims` → `Claims` (`ports/auth_port.py:14-24`: `sub, org_id, project_ids,
roles, jti, exp, raw`) → `require(action)` (`api/dependencies/rbac.py:93-160`, devuelve `Claims`,
resuelve `project_id` de path o body en `_resolve_project_id` 49-90, `project_id=""` da 403
explícito, fail-closed garantizado por el guardrail
`test_no_protected_endpoint_allows_optional_project_id`) → `set_tenant_guc(conn, claims)`
(`tenant_guc.py:41-62`, `set_config(..., true)` = SET LOCAL, setea `app.current_org_id` y
`app.current_project_ids`). Invariante: `org_id` SIEMPRE de claims, NUNCA del body
(`routers/query.py:100`). Dato: `app.current_project_ids` se setea y NINGUNA política lo consume.

Hallazgo bloqueante, verificado por tres caminos: `grep` de `claims\.sub|FROM users|INSERT INTO
users` sobre `apps/backend/src` = cero; `grep` de `\busers\b` = sólo las migraciones que crean la
tabla; `scripts/seed_tenant.py:86,94` inserta `orgs` y `projects` y NO `users`. La tabla existe,
tiene RLS y `UNIQUE (id, org_id)` listo para FK compuesta, y está VACÍA en cualquier entorno
real. No existe mapeo `sub ↔ users.id` en ninguna parte.

## 5. Opciones consideradas

**5.1 Persistencia del turno.** **A** `/query` recibe `conversation_id` opcional y persiste en la
misma transacción (un round trip, imposible perder el turno, GUC ya armado / modifica el contrato
declarado `post-query`, mete escritura en un endpoint hoy READ, transacción larga). **B**
endpoint separado `POST /conversations/{id}/messages` (`/query` intacto, RBAC limpio, transacción
corta / dos round trips y si el segundo falla el turno se pierde en silencio). **C** reemplazar
`/query` por `POST /conversations/{id}/query` (semántica limpia / rompe `post-query`, el E2E y la
spec `use-query-knowledge-mutation-solo-en-lib-api`). **Recomendación A**, y decidir
EXPLÍCITAMENTE si `/query` sigue siendo `Action.READ` cuando escribe.

**5.2 Llave de tenencia.** **A** `org_id`+`project_id` sin usuario (cero trabajo nuevo, RLS actual
alcanza / cada miembro vería las consultas de los demás — Figma dice "TUS consultas"). **B**
`owner_sub text NOT NULL` sin FK (no necesita provisioning, `sub` ya viene verificado, se puede
agregar GUC `app.current_user_sub` + política / rompe la simetría del repo, `sub` opaco no se une
a nada, política nueva con su test, migración futura si llega provisioning). **C** provisionar
`users` en el primer login con FK compuesta (simetría total / es un change propio: mapeo,
idempotencia, cambio de email, `display_name`, RLS en tabla que nadie escribe). **Recomendación
B**, declarada como desvío consciente con su razón y su costo. **A** falsifica el producto que
Figma muestra; **C** bloquearía #2b entero.

**5.3 Forma de tablas.** **A** dos tablas `conversations` + `conversation_messages` (normalizado,
paginar es trivial, `sources`/`usage` en `jsonb` como `sources.config`). **B** una tabla con
`turns jsonb` (migración mínima / reescribe el array en cada turno, sin índice ni paginación por
turno, contradice el precedente `sources`/`chunks`). **Recomendación A** — `chunks` respecto de
`sources` es el mismo patrón, ya probado con RLS.

**5.4 Ruta y estado del frontend** (acoplado: `AppTopBarClient` se monta en
`app/(app)/layout.tsx:51`, FUERA de cualquier página). **A** ruta
`app/(app)/chat/[conversationId]/page.tsx` + `layout.tsx` anidado (deep-link y back/forward
gratis, recargar mantiene la conversación / hay que decidir qué hace `/chat` pelado y evitar
montar dos navbars). **B** `conversationStore` de zustand sin cambio de ruta (nada de routing /
recargar pierde la conversación, que es justo lo que #2b viene a arreglar). **C** `leftSlot` por
props y el topbar se mueve a cada ruta (explícito / duplica el montaje y `AuthGuard` envuelve el
shell entero por threat matrix documentada en `layout.tsx:14-19`). **Recomendación A**.

**5.5 Riel de iconos.** `AppNav.tsx:93-116` renderiza siempre `{item.icon}{item.label}` sin forma
de esconder el label. **Recomendación**: extender `AppNav` con prop opcional, siguiendo el
precedente explícito del propio archivo (`AppNav.tsx:7-9`: `icon` y `orientation` se agregaron así,
"ambos OPCIONALES y con default al comportamiento previo exacto"). Una molécula nueva duplicaría la
lógica de exclusividad de `aria-current`, que es la parte delicada. Pero queda el blocker de §0.3.

## 6. Frontend hoy y qué cambia

`ChatPanel.tsx`: `:99-103` `ChatMessage {id: number; question; response}` ⇒ `id` pasa a UUID
(`string`); `:131` `useState<ChatMessage[]>([])` ⇒ `useQuery` de los turnos; `:137`
`openSourcesForMessageId: number|null` ⇒ `string|null`; `:140` `feedback: Record<number,…>` ⇒
`Record<string,…>` o persistencia (decisión de producto); `:142-152` `onSuccess` con `id:
Date.now()` ⇒ el id viene del servidor; `:162-165` `deriveQueryPhase({historyLength, isPending})`
⇒ **REGRESIÓN CONCRETA**: falta el estado "cargando historial", así que `historyLength===0 &&
!isPending` ⇒ `"empty"` ⇒ `EmptyQueryState` PARPADEA en cada recarga; `lib/chat/queryPhase.ts:22-29`
necesita una entrada más y hay que re-verificar el invariante de un solo `role="status"`;
`:172-178` `handleNewChat()` ⇒ "crear conversación + navegar", y el `＋ Nuevo chat` del composer
(`ChatComposer.tsx:101-107`, con su `TODO(#2b)`) es lo que `+ Nueva consulta` reemplaza ⇒ #2b DEBE
emitir delta sobre `new-chat-button-retained-as-documented-transitional-deviation`
(`openspec/specs/chat-query/spec.md:652`); `:268-274` un solo `SourcesDrawer` en la raíz, sin
cambio de forma.

Se reusa sin rehacer: `SourcesDrawer`, `AnswerFeedbackControls`, `EmptyQueryState`, `FollowUpChips`,
`MessageBubble` con su `CitationChip`, `IconTooltipButton`, `FeedbackConfirmation`, la fase
derivada, `UserQuestionBubble` con `bg-accent`/`text-accent-foreground`.

Dos caches: `app/providers.tsx:29-34,102` (raíz, `staleTime: 60_000`) vs
`app/(app)/chat/page.tsx:32-43` (anidado, `mutations: {retry: false}`); el sidebar cuelga de
`app/(app)/layout.tsx:37` ⇒ raíz. Síntoma: la primera consulta de una conversación nueva no
aparece en el sidebar hasta recargar. Salida más limpia: retirar el provider anidado y mover
`mutations: {retry: false}` a los defaults del raíz, verificando antes que ningún test dependa del
aislamiento. Hooks a copiar: `lib/api/useSources.ts:24-36` y `lib/api/useDeleteSource.ts:69-89`.

`AppTopBar.tsx:27-49`: puro, `{name, roleLabel, className}`, `"flex h-[54px] shrink-0 items-center
justify-end gap-3"`. `justify-end` NO es accidental — la cabecera (13-17) documenta la corrección
del Lote 9 contra Figma `1868:2726` que revirtió un `justify-between` previo. Agregar `leftSlot?`
y volver a `justify-between` REGRESA esa corrección; la forma segura es conservar `justify-end` y
dar `mr-auto` al slot. `AppTopBarClient.tsx:22-30` inyecta name/roleLabel y se monta una sola vez
en `layout.tsx:51`.

`AppSidebar.tsx:30-56`: puro, `w-[309px]`, wordmark + `<h2>TUS MÓDULOS</h2>` (clases
`text-xs font-semibold uppercase tracking-wide`, línea 43) + un `AppNav` vertical.
`AppSidebarClient.tsx:42-58` inyecta `usePathname()` + `visibleModules`. `layout.tsx:37` monta UN
`AppSidebarClient` para TODAS las rutas de `(app)` ⇒ hay que conmutar variante por pathname (menos
invasivo, ya lee `usePathname()`) o partir el shell en layouts por segmento. Frontera de pureza:
átomos/moléculas puros, sólo organismos leen hooks/stores, cada organismo puro con su `*Client`.

Gate de coverage: `vitest.config.ts:15,18-22`, `include: ["components/**","lib/**","stores/**"]`,
80% lines/statements, GLOBAL no por archivo.

## 7. Alcance — recomendación

**Dividir #2b en dos changes encadenados, costura en el contrato HTTP.** #2a movió 50 archivos y
+3285/−1461 en `apps/frontend` SIN tocar backend; #2b agrega sobre un frontend comparable una
migración con RLS, entidad, puerto, adaptador, esquemas, endpoints y suite de integración contra
PostgreSQL real.

**#2b-1 `conversation-domain-backend`** (cero UI): entidad + ids, `ConversationRepositoryPort` con
dataclasses de proyección, adaptador, migración `f7a8b9c0d1e2` con la receta de §3 + trigger de
`updated_at`, `api/schemas/conversations.py`, `api/routers/conversations.py`, `include_router` en
`main.py`, modificación de `/query` si se adopta 5.1-A. Tests: unitarios + integración de RLS
(precedentes `test_chunks_persistence_rls.py`, `test_list_sources_rls.py`) + reversibilidad
(precedente `test_vector_persistence.py:348`). Rollback: revert + `alembic downgrade f7a8b9c0d1e2`.

**#2b-2 `figma-conversation-domain-ui`**, probablemente en 2 slices: (a) chrome — sidebar
`tipo=Agente de Soporte`, `AppTopBar.leftSlot`, navbar `tipo=solo nombre` y `tipo=editar nombre`,
rename inline, ruta `chat/[conversationId]`, hooks de lista/crear/renombrar; (b) historial del
servidor — `ChatPanel`, `queryPhase` con estado de carga, unificación del `QueryClient`, retiro del
`＋ Nuevo chat` y su delta.

Por qué esta costura: es la única que produce dos piezas verificables de forma independiente. Una
partición "chrome vs. dominio" deja al chrome sin nada que listar; una partición vertical por
feature toca migración, puerto, adaptador, router y frontend tres veces sobre los mismos archivos.

Deuda de Fase 0: `FIXVAL-001/002` viven en `apps/frontend/tests/unit/components/text-field.test.tsx`
⇒ Fase 0 de #2b-2, junto con los deltas de spec. #2b-1 arranca con una Fase 0 corta: el guard de
head único de Alembic, la única deuda de backend encontrada.

## 8. Deuda de Fase 0 — verificación ítem por ítem

`FIXVAL-001`: **sigue aplicando verbatim**. `text-field.test.tsx:175` llama `readFileSync(...)`
desnudo mientras su hermano de 151-157 lo envuelve A PROPÓSITO, con el comentario que explica por
qué (una entrada obsoleta debe reportarse como fallo de aserción legible).

`FIXVAL-002`: **sigue aplicando verbatim**. `text-field.test.tsx:176`: `if (!/<input/.test(content))`,
`content` es el archivo entero con comentarios. Arreglo: reusar `stripComments` de
`tests/unit/token-ledger.test.ts` (existe desde `RELI-003`), no escribir uno nuevo.

`chat-query:269` (MUST de `SourceCitation`): **sigue aplicando y es peor de lo descrito**. La nota
de procedencia está en `openspec/specs/chat-query/spec.md:33-42` y el MUST vivo en `:269`, pero no
es una línea: son `:269`, `:274`, `:277`, `:286` (título de escenario), `:295-299` (escenario
entero sobre un componente inexistente), `:374`, `:405`, `:518`, más la nota de testing en `:79`.
El árbol shipea `CitationChip` local de `MessageBubble` + `SourceGroupList` en `SourcesDrawer`, y
"Fuente #2" no se renderiza en ninguna parte. Necesita `MODIFIED` amplio, no un parche.

`textfield-primitive-lands-adoption-deferred`: **sigue aplicando, con un matiz que cambia el
arreglo**. `openspec/specs/frontend-design-system/spec.md:329` sigue diciendo "3 archivos" y
enumerando `ChatPanel.tsx`, PERO las líneas 337-347 YA llevan una nota de corrección (VER-003 /
`RELI-006`) con la aritmética a 2. Lo que NO está corregido es el ESCENARIO de `:356-365`: su
título dice "los tres call sites" y su GIVEN nombra `ChatPanel.tsx` y "recortado a esos tres",
mientras el test que nombra afirma 2 (`text-field.test.tsx:137-140`). El `MODIFIED` debe tocar el
escenario, no sólo el párrafo, y la aritmética ya está escrita.

VER-002 (`fontSize`): **sigue aplicando**. La resolución de VER-001 metió `title-lg` en
`LANDED_WITHOUT_CONSUMER`, o sea que el CÓDIGO ya es coherente; falta que el TEXTO del requirement
`m3-batch2a-token-additions` diga la excepción.

Va en #2b: VER-005 (la cláusula sobre `1873:18805` — el string no existe en el árbol y
`SourceGroupList` no monta tooltip), VER-007 (dos frases falsas sobre "buscar fuentes" en
`app/(app)/chat/page.tsx:8-13` y el `proposal.md` archivado de #2a), VER-009 (comentario stale en
`components/ui/text-field.tsx:9`), VER-010 (escenario de `elevation-2` dice "CSS compilado" y el
test mira `tailwind.config.ts`).

NO va en #2b: VER-004 (el reporte lo declara cerrado por la resolución de VER-001 con la tabla
recontada — **el orquestador lo verificó al archivar: la tabla stale ya no existe en la spec
principal, así que está efectivamente cerrado**); VER-006/VER-008 (bookkeeping de proceso de #2a);
`RELI-001` (cerrarlo exige volver requeridas `onOpenSources`/`actions` y borrar ramas, o sea
REVERTIR la Decisión 3 de `design.md` de #2a — y #2b reescribe `ChatPanel`, así que la tentación de
hacerlo "de paso" es real); `RELI-002` (restituir búsqueda/filtrado en `/sources`, capacidad de
producto que espera decisión del usuario).

`authStore.ts:163` — ¿lo toca #2b? Verificado: `project_ids: decoded.project_ids as string[]` sin
`Array.isArray`, mientras el hermano `roles_json` (138-158) sí tiene parseo defensivo con
`console.warn` y fail-closed. `canDoAnywhere` (`lib/auth/useCan.ts:99`) hace
`claims.project_ids.some(...)` ⇒ `TypeError` sobre un string. **#2b transita el camino pero no lo
empeora y no debería absorberlo**: ya está vivo hoy porque `AppSidebarClient.tsx:46` llama
`visibleModules` → `canDoAnywhere` y el sidebar se monta en TODAS las rutas de `(app)`; el riel de
#2b consume el mismo selector sin alcance nuevo.

**Segundo síntoma, distinto y peor, que el follow-up quizá no registró**: `chat/page.tsx:51,60-63`
hace `claims?.project_ids ?? []`, después `projectIds.length > 0` y `projectIds[0]` — sobre un
string `.length` es la cantidad de caracteres y `[0]` es el primer CARÁCTER, o sea que NO explota:
elige un `project_id` inventado de un carácter y lo guarda en `projectStore`. #2b llavea la lista
por `activeProjectId`, así que heredaría ese id basura. Sigue diferible como change propio; anotar
este segundo síntoma en el follow-up.

## 9. Huecos de Figma — CORREGIDO 2026-08-21

> **La versión anterior de esta sección era falsa y bloqueó el slice (a) sin motivo.** Se conserva
> el error abajo porque explica cómo se produjo. Verificado consultando el archivo real
> (`fileKey 7325bmdNoMfqj4s4vtkvyV`), no el dump.

### El error: se acusó al diseño de lo que era una limitación del instrumento

La sección afirmaba: *"El XML crudo demuestra el hueco: sidebar y navbar aparecen ÚNICAMENTE como
`<instance>` SIN HIJOS — cero geometría interna de las dos piezas centrales del lote"*, y concluía
que era *"un hueco real, no una falla de lectura"*.

No se sigue. Contado sobre
`openspec/changes/archive/figma-support-agent-migration/reference/figma-metadata-raw.xml`:

| Elemento | Total | Self-closing |
|---|---|---|
| `<instance>` | 70 | **70** |
| `<frame>` | 62 | **0** |

`get_metadata` **no desciende dentro de instancias de componente** — su documentación dice que
devuelve node IDs, tipos, posiciones y tamaños, nada más. Los internos viven en la definición del
componente. La ausencia era uniforme en toda una categoría, y eso acusa al instrumento; si
reflejara el diseño, algunas instancias tendrían hijos y algunos frames no.

**Regla general:** ausencia uniforme en una categoría ⇒ revisar la herramienta. Ausencia dispersa
⇒ revisar el contenido. Y no declarar un bloqueo por tercero sin haber usado el instrumento que sí
ve el dato (`get_design_context` o un screenshot del nodo).

### Resuelto — 6 de los 9 ítems eran legibles todo el tiempo

Evidencia: screenshots de los nodos.

- **Riel y panel** (`1873:18636`): rail de iconos + separador vertical + panel, `309×916`.
- **Fondo activo del icono del riel**: caja redondeada con fondo elevado, visible en el render.
  Los valores exactos de token y radio salen de `get_design_context` sobre el nodo, no de prosa.
- **Label de sección**: `AGENTE DE SOPORTE`, mayúsculas con tracking, tratamiento atenuado.
- **Truncado de títulos**: **una línea con elipsis**, no dos con clamp. Resuelve la duda sobre el
  alto de fila.
- **Navbar `tipo=solo nombre`** (`1873:17397`): título a la izquierda **con chevron**, bloque de
  usuario (rol + avatar) a la derecha. Contenido en los dos extremos, que es la razón por la que el
  `leftSlot` necesita `mr-auto` y no `justify-between`.
- **Navbar `tipo=editar nombre`** (`1875:20292`): input con borde visible y cursor dentro del
  título, **sin botones de confirmar/cancelar** ⇒ se confirma con Enter o blur. Contesta la
  pregunta textual de la versión anterior.

Además, relevante para D4: **`+ Nueva consulta` existe en el diseño del sidebar**, así que la
acción que reemplaza al `＋ Nuevo chat` no es conjetura.

### Sigue abierto — 3 ítems, y son los que esta sección ya dudaba

1. **Qué contiene el dropdown** del navbar `tipo=solo nombre`. El chevron está colapsado en ese
   frame; el menú abierto tiene que vivir en otro nodo o no existir. Es el único con peso real para
   el chrome.
2. **Estado vacío de la lista.** Ningún frame lo muestra.
3. **Estado activo/seleccionado de una fila.** Ninguna fila aparece resaltada en el render.

### Sobre el ancho del sidebar: 309 es correcto (corrección de una corrección)

Una revisión intermedia de este documento afirmó que el sidebar medía `312` y no `309`. **Era
falso.** El `312` salía de las dimensiones del PNG que devuelve `get_screenshot`, que incluye unos
3px renderizados FUERA de los límites del frame.

La medida de layout es `309`, y es consistente en las cuatro instancias del sidebar de los cuatro
estados (`1873:18636`, `1873:18654`, `1873:18720`, `1873:18763`). Además el frame vecino
(`modelo - pregunta - checklist`) arranca en `x=308`, o sea 1px de solape: hay un borde.

**Regla:** las dimensiones del PNG de un screenshot NO son la especificación de layout. Un stroke o
un efecto se rinden fuera del frame y inflan el bitmap. Para una medida que va a un spec, usar
`get_metadata` (o `get_design_context`), nunca el tamaño de la imagen.

### El dropdown NO está diseñado — verificado estructuralmente

Los 4 estados de `tus consultas` (`1873:18619`, `1873:18637`, `1873:18655`, `1873:18676`) y
`renombrar - tus consultas` (`1873:18721`) usan cada uno una instancia DISTINTA de navbar
(`1873:20220`, `1885:20833`, ..., `1875:20241`, `1875:20303`) y **ninguno contiene un menú
expandido** como hijo ni como overlay. Sumado a que el inventario de 7 variantes de navbar no
incluye ninguna de tipo "dropdown abierto", la conclusión es que el chevron existe como afordancia
y **su contenido no está diseñado**.

Esto NO se concluyó buscando nodos llamados "dropdown" o "menú" — esa búsqueda sería inválida por
la misma ceguera a instancias descrita arriba. Se concluyó recorriendo la estructura de los frames,
que sí exponen sus hijos.

Queda como pregunta para diseño, y es la ÚNICA con peso real para el chrome del slice (a). Un
camino que no requiere esperar: especificar el slice sin el menú — el chevron puede quedar fuera de
alcance o inerte hasta que exista — en vez de bloquear el lote entero por una afordancia.

Ya está fijo y no hay que volver a preguntar: geometría del shell (navbar `x=24, y=16, 1572×54`;
sidebar `309×916`), inventario de las 7 variantes de navbar con node-ids y tamaños, los 4 estados
de `tus consultas`, que `renombrar` es el estado 4 con el navbar en `tipo=editar nombre` y edición
inline (no modal), y el copy verbatim de los 5 tooltips, los chips de ambos estados y la
confirmación de feedback.

Advertencias heredadas: los tokens `M3/sys/light/*` existen en el archivo y NO se consumen nunca
(dark-only; #2a dejó `no-light-mode-tokens.test.ts`), y `Property 1=Variant2` es un state layer al
16% cuya semántica sigue sin definir (Supuesto B, pregunta para la diseñadora desde #2a).

## 10. Preguntas abiertas que necesitan al usuario

1. **¿De quién es una conversación?** (§5.2) De la persona o del proyecto. **Bloquea la migración.**
2. **¿`POST /query` sigue siendo `Action.READ` si ahora escribe?** Hoy un `viewer` puede consultar.
3. **¿Qué hace `/chat` sin `conversationId`?** Redirigir a la última, crear una nueva, o estado
   vacío. Afecta routing y E2E.
4. **¿De dónde sale el título?** Figma muestra títulos con contenido que parecen derivados de la
   primera pregunta. ¿Truncado, generado por LLM (llamada extra con costo y latencia), o "Nueva
   consulta" hasta que se renombra?
5. **¿Se persiste el feedback en este lote?** Hoy `useState`; #2a lo declaró fuera de alcance con
   `localStorage` rechazado por razón explícita.
6. **¿Se borran conversaciones?** Figma no muestra afordancia, pero el dropdown del navbar es
   candidato natural. Si sí: ¿soft delete como `sources.deleted_at` o hard delete?
7. **Trazabilidad de PRD.** `openspec/config.yaml:47` exige referencia explícita a la sección del
   PRD. `docs/requirements/prd-knowledge-platform-v1.0.0.md` NO tiene sección de persistencia de
   conversaciones (línea 89: "Stateless services: toda la sesión se maneja vía JWT"). El ancla real
   que sí existe está en el relevamiento de casos de uso: **BB14 — "Estado/historial por usuario
   interno"** (`docs/planning/use-cases/03-onboarding-rrhh.md:223`, "sigue sin existir ningún
   campo/tabla de historial"), con `03-onboarding-rrhh.md:43` ("`/query` es stateless; sin
   historial de conversación server-side") y `06-desarrollo-it.md:420-428` clasificando la familia
   BB1/BB14 como "el gap ARQUITECTÓNICO más transversal de todo el relevamiento". `sdd-propose`
   debería citar BB14 y declarar que el PRD v1.0.0 no cubre esta capacidad.

## 11. Riesgos

- La tabla `users` vacía es un blocker de DISEÑO, no de implementación (§4). Descubrirlo en
  `sdd-apply` significa descubrirlo con la migración ya escrita.
- Tamaño: #2b es más grande que #2a, y #2a movió ~4700 líneas sin backend. Sin la partición de §7
  el cambio no es revisable como una unidad.
- Doble resaltado del riel: los dos módulos apuntan a `/chat` y `AppNav.tsx:108-111` resalta TODOS
  los matches. La única salida real es que los `href` difieran, o sea ROUTING POR MÓDULO — que es
  "decisión zanjada 7" del lote #1, diferida. #2b puede toparse con un requisito de fidelidad que
  sólo se cierra desbloqueando un ítem diferido de otro lote. Los paliativos (marcar el primero, o
  ninguno) contradicen Figma o contradicen `AppNav.tsx:18-26`.
- Las dos caches de TanStack Query: el síntoma es sutil y en tests con un solo `QueryClient` no
  aparece.
- `EmptyQueryState` parpadeando en cada recarga: `deriveQueryPhase` no tiene estado de carga y su
  invariante de un solo `role="status"` está fijado por spec y por test.
- Transacción larga en `/query`: con 5.1-A pasa de lectura larga a ESCRITURA larga, que compite por
  locks de otra manera.
- `confidence` no se puede quitar: `api/schemas/query.py:84-103` documenta la cadena de fallo y
  `ChatPanel.test.tsx` la tiene fijada. El turno persistido debe seguir emitiendo los DOS campos.
- Alembic sin guard de head único, justo cuando se agrega la primera migración en meses sobre una
  rama que convivirá con `dev`.
- El `MODIFIED` de `chat-query` es más grande de lo que parece: 6+ sitios y un escenario entero.
  Un delta parcial deja el corpus igual de contradictorio, con la firma de haberlo arreglado.
- Tentación de arrastrar `RELI-001` mientras se reescribe `ChatPanel`.
