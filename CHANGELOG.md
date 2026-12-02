# Changelog

Todos los cambios notables de **Mobeats Knowledge Platform** se documentan en este archivo.

El formato sigue [Keep a Changelog 1.1.0](https://keepachangelog.com/es-ES/1.1.0/)
y el proyecto adhiere a [Semantic Versioning 2.0.0](https://semver.org/lang/es/).

> **Manejo de versión.** La versión canónica del producto vive en
> [`apps/backend/pyproject.toml`](apps/backend/pyproject.toml) (`version`). Cada release etiquetado
> (`vX.Y.Z`) debe coincidir con esa versión y con el encabezado de sección correspondiente en este archivo.
> Mientras el producto sea pre-1.0.0, la API y el contrato de despliegue pueden cambiar entre versiones menores.

## [Unreleased]

> **Estado al 2026-10-29 (auditado contra `origin/dev` en `cd11c20c`).** Todo lo de esta sección
> está **mergeado en `dev` y desplegado en AWS `dev`** (último deploy: merge `20d0f114`, Helm
> revisión 107, 2026-10-29), y **nada está liberado bajo un tag**: el último release sigue siendo
> `v0.12.0` (2026-08-18) y la versión canónica sigue en `0.12.0`. Los bloques en prosa de abajo
> cubren hasta el 2026-09-02 más `evaluate_answers`; lo entregado entre el 2026-09-03 y el
> 2026-10-28 (Drive, Áreas y Niveles, proyectos personales, streaming e hilo, usuarios e
> invitaciones, PPTX, XLS, etc.) está en las subsecciones **Added / Changed / Fixed / Security**,
> agrupado por tema. El detalle de cada cambio vive en `openspec/changes/archive/<fecha>-<cambio>/`.

**Evaluación de respuestas: herramienta de operador `evaluate_answers`; se retiran RAGAS y `eval/`**

`python -m mobeats_kb.infrastructure.ops.evaluate_answers` corre un dataset de conversaciones
multi-turno contra el pipeline real de query, compuesto como el turno T1 de `api/query_turn.py`
(GUC de la org con sujeto sintético `eval-runner`, `collection_ids` explícitos) y **sin escribir
nada** en la base: cada transacción se revierte. Mide hit@k, MRR y recall@k sobre `source_url`
distintos, validez de citas, declinación, TTFT y latencia; con `--judge` (por defecto) suma tres
puntajes juzgados por el modelo **primario** por `generate_tool`, distinto del rápido que genera.
Escribe un reporte JSON comparable entre corridas (agregados con dispersión, `anecdotal` con menos
de tres corridas, `dataset_sha256` y nunca la ruta del dataset) y sale 0/1/2; `--out` se rechaza
dentro de cualquier árbol de Git porque el reporte contiene respuestas sobre documentos reales.

**Estas métricas NO son RAGAS** y no son comparables con benchmarks RAGAS. Solo
`faithfulness_judged` (0,85) y `answer_relevance_judged` (0,80) se comparan contra el PRD §6.1;
las de retrieval se publican `unmapped`. El disparador de cross-encoder de ADR-028
(`context_precision < 0.75`) queda **sin instrumento**, anotado en el ADR.

Se borra `apps/backend/eval/` (el stub `ragas_eval.py`, que llamaba a `evaluate()` sin LLM y caía
en OpenAI, y nunca pudo correr en el pod porque la imagen instala `--no-dev`) y se quita `ragas`
del grupo dev: el lock pierde 25 paquetes, entre ellos `langchain-openai`, `openai` e `instructor`,
que solo `ragas` requería.

Procedimiento de operador, formato del dataset, regla PII y cómo comparar dos corridas:
`docs/setup/evaluate-answers-runbook.md`.

**Áreas, Niveles y Proyectos personales (MVP1) archivado: el eje organizacional entra a la línea base**

Se fusionaron los **21 deltas** de `areas-niveles-proyectos-mvp1` en `openspec/specs/`: **117
operaciones** —17 renombres, 62 modificaciones, 32 altas y 6 retiros con `Reason` y `Migration`—
sobre **16 capabilities existentes**, más **5 capabilities nuevas** copiadas literalmente del delta
(`areas-folders-levels`, `conversation-sharing-area-level`, `general-query-scope`,
`level-access-grants`, `personal-projects`). `openspec/specs/` pasa de 71 a **76 capabilities**, de
508 a **560 requirements** y de 1326 a **1611 escenarios**, contra una línea base medida sobre
`HEAD` antes de empezar. El conteo de requirements por capability reconcilia exacto en las 16
(`antes + agregados − removidos`), y cero `MISS`/`DUP` en las 117 operaciones.

El modelo que entra: el acceso deja de resolverse por un enum de rol y pasa a resolverse por
**sujeto** (Área+Nivel, o el rol Admin, único y global) contra una matriz **dispersa** de
`(sujeto, área destino, sensibilidad)` donde la ausencia de fila significa "sin acceso". Con eso
se retiran del spec la matriz rol→acción de `rbac-authorization`, los cinco roles del realm de
Keycloak, el `useCan` que espejaba roles en el frontend y la visibilidad de módulos por rol del
Home. Aparecen el modo **General** —un scope de conversación persistido, cuyo conjunto de
colecciones se **deriva** de los grants en vez de venir en el token—, el **Proyecto personal**
—agrupador no compartible, cuya eliminación no borra conversaciones— y el compartir acotado a
coincidencia **exacta** de Área y Nivel. El historial de conversaciones pasa a ser **por persona**
y deja de estar particionado por colección, que era la contradicción que impedía que una
conversación "vuelva al historial general" como piden UC-P3 y UC-P4.

**Este fue el segundo intento de archivado; el primero se bloqueó, y bloquearse fue lo correcto.**
Bajo la semántica OpenSpec un bloque `MODIFIED` **reemplaza el requirement entero**, así que un
bloque con menos escenarios de los que había los borra en silencio. El barrido encontró tres que
borraban escenarios normativos con **verificador vivo** —y dos de los tres se contradecían con la
prosa de su propio delta, que decía conservarlos—: la copy de login que nombra a Google, la ruta
viva a gestión de fuentes en el menú de usuario, y la forma de `Claims`. Los tres se restauraron
antes de fusionar. En esta pasada quedaron cinco caídas de escenarios más, y las cinco están
adjudicadas por ejecución: tres son relocalizaciones dentro del mismo delta y dos citaban
verificadores que **no existen en el repositorio** (`test_rls_projects_filtered_by_org_id`,
`test_analyst_creates_source_and_sees_queued_status`), o sea que eran citas colgadas y no
contratos vivos. Quedan anotadas en el preámbulo de cada spec para que la próxima lectura no las
cuente como pérdida silenciosa.

El barrido de citas post-merge sobre las 21 capabilities toca **678 citas normativas únicas**
(las que aparecen primeras en una línea `_Verificación …:_`, que es la única forma que afirma
"este test verifica este escenario"): **634 resuelven (93,5%)** y 44 no. De las 44, 18 llevan
puente explícito, 9 declaran su propia ausencia, 5 nombran el destino al que se reescriben, 3
tienen como instrumento real el typecheck y no un runner, y 9 quedan sin puente — **las 9 ya
estaban en `openspec/specs/` antes de este merge**, y una de ellas (`test_otel_purity`) es el
falso positivo conocido de nombre de archivo, no de función. Este archivado no agrega deuda de
citas.

Se archiva con dos declaraciones escritas, no con un receipt: el 4R completo cubrió el árbol hasta
su propia transacción de corrección, y los seis commits posteriores —cinco de ellos con **cero
cambio de producción**— quedan declarados uno por uno en `sdd/areas-niveles-proyectos-mvp1/archive-report`
(Engram). Queda abierto y también declarado: tres tareas de auditoría de Figma (`D.4`, `E.3`,
`E.4`), el gate de UI del alta de fuentes que hoy cumple **solo código muerto** —no es agujero de
seguridad, el backend exige el permiso en `POST /sources`, es la afordancia—, el E2E
`viewer_accede_sources_page_pero_no_ve_form` en `test.fixme`, el aviso al cliente por tres
endpoints que pasaron de cuatro roles a solo sujeto Admin, la verificación de datos productivos
fuera de dev, y la contradicción entre `types/api.ts` y el bloque de tipos del spec sobre cinco
campos opcionales de `Claims`.

**Multi-dominio de Google Workspace en el check de `hd`, y el self-service ejecutado por primera vez**

`GOOGLE_WORKSPACE_HD` pasa de un dominio único comparado por igualdad exacta a una **lista separada
por comas** con pertenencia exacta. El disparador fue concreto: una cuenta real `@tekiio.com` fue
rechazada contra el único `tekiio.com.ar` configurado, y el motivo quedó en el log del api con el
valor incluido (`token hd='tekiio.com'`). Ambos dominios resuelven a la MISMA organización, así que
no hubo mapa dominio→org, ni esquema nuevo, ni migración.

La forma elegida deja el campo como `str` y agrega una property derivada que parsea, hace `strip` y
**descarta blancos** — y ese descarte es la parte que importa: `"".split(",")` devuelve `['']`, que
es *truthy*, y un valor de solo comas hace que `not valor.strip()` **no dispare** mientras el
conjunto parseado queda vacío. Con el conjunto vacío el adapter saltea el check de `hd` por
completo y aceptaría cualquier cuenta de Google, personales incluidas: exactamente el fail-open que
la guarda de arranque existe para prevenir. La guarda ahora evalúa la **tupla filtrada**, nunca el
string crudo. La pertenencia es igualdad exacta contra el conjunto enumerado, **nunca por sufijo** —
el matcheo por sufijo en dominios es un bypass de autenticación clásico y está prohibido por
requirement, no por convención.

Verificado en dev el 2026-09-02 con `prueba.mobeats@tekiio.com`, y en el mismo login se ejercitó
por **primera vez** el auto-aprovisionamiento embarcado en el ciclo anterior: hasta ese momento
nunca había corrido, porque todos los logins previos eran de usuarios ya aprovisionados. La fila
quedó con `granted_via='self_service'`, que es el único marcador que distingue el alta automática
de una creada por admin — y ningún endpoint lo expone, así que confirmarlo exigió consultar la base.

**Los seis cambios pendientes quedaron archivados: `openspec/specs/` vuelve a ser una línea base
confiable**

Mientras un cambio no se archiva, sus requirements no están en `openspec/specs/`, así que cada
delta nuevo se escribe contra una línea base que no refleja el código — y eso se acumula. Se
archivaron los seis en el orden que las dependencias de spec obligan, y el orden no era cosmético:
`claims-custom-decodificados` va 3 → 7 → 9 escenarios en la secuencia correcta, y al revés daría
3 → 9 → **7**, perdiendo dos escenarios sin que nada lo reporte.

`openspec/specs/` pasa de 70 a **72 capabilities**, de 469 a **508 requirements** y de 1191 a
**1326 escenarios**, verificado contra una línea base tomada antes de empezar. Dos capabilities
nuevas: `identity-provisioning` (13 requirements) y `backend-session-tokens` (9).

**Confianza en la existencia del proyecto — guardas simétricas frontend/backend**

Cierra **W8**: un `project_id` presente en el JWT (`claims.project_ids`) pero ausente como fila real
de `projects` ya no llega al `INSERT` de `conversations` — el composition root de `POST /query`
verifica su existencia (`SELECT 1 FROM projects WHERE id = :project_id AND org_id = :org_id`) ANTES
de resolver la conversación, invocar retrieval o generar con el LLM, y responde 403 sin escribir
nada. Antes: 500 genérico por violación de la FK compuesta, emitido **después** de pagar la
generación completa. En el frontend, `authStore.setSession` ahora valida la FORMA de `project_ids`
en el mismo límite donde decodifica el JWT (no solo su presencia): normaliza un string único a un
array de un elemento, y rechaza el token completo (`malformed_token`) si algún elemento no es un
string o si cualquier elemento — escalar o dentro de un array — está en blanco. Esto cierra la causa
del lado cliente que podía alimentar ese mismo defecto: sin la guarda, un `project_id` truncado a un
carácter podía auto-seleccionarse, persistirse, y bloquear toda consulta posterior con 403.

**Conversaciones — borrado duro (hard delete) con aislamiento por proyecto (backend)**

`DELETE /projects/{id}/conversations/{id}` ejecuta borrado duro (sin `deleted_at`) de una conversación propia y todos sus turnos en una transacción única. Responde 204 en éxito, 404 para desconocida/ajena/ya borrada (indistinguible). La implementación incluye: migración `a8b9c0d1e2f3` que concede `DELETE` en `conversations` y `conversation_messages` sin nueva política (la existente `FOR ALL USING` ya lo acota por dos ejes); compuerta de tres ejes con `SELECT … FOR UPDATE` que cierra `(id, project_id, owner_sub+org_id vía RLS)` antes de cualquier destructivo; tres statements ordenados en transacción; 404 levantado **dentro** de `session.begin()` para atomicidad; una línea de auditoría INFO con org_id/project_id/conversation_id/turns_deleted (sin owner_sub, que está barrado de projections por privacidad). Autoriza con `Action.READ`, la única ruta destructiva del backend con ese nivel. El borrado discrimina dos call sites opuestos del mismo `ConversationVanishedError` (410 terminal en `/query`, 409 retryable en el DELETE handler), con docstring que reconcilia ambas semanticas. Cierra W2 parcialmente: no hay DELETE, pero W2 (conversaciones derivadas de fuente borrada, employee offboarding sin admin-visible purge path, source→turn no-cascade) queda narrowed, no closed.

**Conversaciones — memoria de consultas por persona (backend y frontend)**

Cada consulta en `/query` se persiste como un turno en una conversación, con dueño individual y aislamiento RLS por persona y proyecto. El listado ordena por actividad (último turno), el detalle acota la ventana de turnos, y el renombrado es trivial. Backend: migración de dos tablas (`conversations` y `conversation_messages`) en RLS de dos ejes (organización y persona), un tercer GUC (`app.current_user_sub`), adaptador de persistencia puro alineado con el patrón de puertos, tres rutas de lectura de conversación (`GET /projects/{id}/conversations`, detail y PATCH para renombrado). Frontend (slice b): `ChatPanel` acepta `conversationId` opcional; al montar resuelve la más reciente vía lista ordenada por `updated_at DESC`; cada turno persiste con `id: string` (no `Date.now()`); la carga de historial tiene su propia fase `"loading"` distinta de `"empty"` y `"processing"`; `/query` request y response portan `conversation_id` y `message_id`; el voto de feedback persiste en memoria durante la sesión de panel, con desviación declarada: recarga pierde el voto pero preserva el answer.

**Diálogos y navegación de conversaciones — chrome del sidebar y navbar (frontend, slice a)**

El sidebar adopta una segunda variante bajo `/chat` que renderiza la lista de conversaciones del proyecto activo con renombrado inline en el navbar. Nuevas capabilities: hook `useConversations(projectId)` que fetcha la lista por actividad; hook `useRenameConversation(projectId)` que envía PATCH al servidor y ambos invalidan la query key del sidebar bajo `conversation-mutations-invalidate-sidebar-list-query`; ruta dinámica `/chat/[conversationId]` renderiza el historial de turnos; `?new=1` abre un composer en blanco para iniciar conversación nueva. Navbar: nuevo left slot que renderiza el título activo de conversación con activación (click o Enter/Space) para editar inline, commit en Enter/blur, cancel en Escape o título vacío; new AppNav icon-only mode para el rail del sidebar; double-module-icon highlight en `/chat` como desviación declarada (pertenece a per-module-routing, fuera de scope) — **RESUELTA despues**, al darle al Asistente de Proyecto su propia ruta `/project-assistant`: era el unico fix que el propio requirement admitia, y `aria-current-exclusivity` quedo intacta porque nunca fue el problema. Dos constantes de fallback: "Untitled conversation" en English (verbatim, no traducido) cuando el primer turno fue pregunta vacía; deviations de rename-activation-affordance y Plus-icon vs literal-plus (ambas en Figma ya resuelta o inferida). Se retira el botón "＋ Nuevo chat" de ChatComposer, reemplazado por el sidebar's "Nueva consulta".

### Added

**Usuarios — editar el nombre de un usuario** (`edit-user-display-name`, OpenProject #55744)

- **Sección «Nombre» en el modal de Usuarios**, con su propio botón «Guardar nombre», separado de
  «Guardar cambios» del Área y el Nivel. Disponible para todo estado, para un administrador y para
  uno mismo. Al guardar, el modal sigue abierto y muestra «Nombre actualizado.»; si el renombrado es
  quien está usando la aplicación, el topbar y el saludo toman el nombre nuevo de la respuesta, sin
  volver a iniciar sesión ni otra petición.
- **`PUT /users/{user_id}/display-name`** con `{"display_name": …}`: misma clave que crear,
  desactivar y borrar (`crear_editar_desactivar_usuarios`, sin clave nueva). Recorta antes de medir,
  exige 1..200 caracteres y escribe **solo** `display_name`; el mismo valor es un no-op. 404 sin
  `code` para un id inexistente o de otra organización. Un renombre efectivo deja una línea
  `user_lifecycle_changed` con `action=renamed`, solo con ids (nunca nombres).
- **`POST /users`**: el nombre derivado (nombre + apellido) pasa a tener el mismo tope de 200
  caracteres (422 sin `code`).
- El login ya no puede pisar un nombre editado: queda fijado por tests (el único escritor en el
  camino de identidad sigue siendo el alta self-service).

**Fuentes — reintentar una fuente fallida desde la tabla** (`reintentar-fuentes-fallidas`)

- **Botón «Reintentar» por fila** en «Gestión de fuentes», para el sujeto Admin, en las fuentes
  `failed` cuyo fallo es transitorio: `embedding_throttled`, `orphaned`, `persistence_failed`,
  `enqueue_failed`, `storage_failed` y `timeout_failed`. La fuente vuelve a «En cola» y se
  reprocesa con el mismo job que la subida y la sincronización de Drive, sin volver a subir el
  archivo —lo que antes era imposible para una fuente de Drive—. Mientras el pedido viaja, la fila
  muestra un indicador; si el servidor lo rechaza (la fuente cambió de estado, su fallo no admite
  reintento o la cola no respondió) el panel lo explica.
- **`POST /collections/{collection_id}/sources/{source_id}/retry`**: mismo permiso que subir y
  borrar fuentes (sin clave de permiso nueva). Responde 202 con el job encolado; 404 si la fuente no
  existe en esa colección, está borrada o es de otra organización; 409 si no está `failed` o su
  código no está en la lista cerrada (`parse_failed`, `no_text_extracted`, `drive_fetch_failed`,
  `drive_too_large`, `invalid_job_payload` y `unknown` no se reintentan: repetirlos falla igual); 503
  si el encolado falla, en cuyo caso la fuente vuelve a `failed` con su diagnóstico anterior.
- **Botón «Actualizar fuentes»** junto al selector de colecciones: recarga la tabla sin recargar la
  página y conserva filtros, página y selección.

**Ingesta y observabilidad — saturación de embeddings visible y recuperable**
(`resiliencia-throttling-embeddings`)

- **Logs exportados por OTLP.** `configure_otel` registra un `LoggerProvider` con el mismo
  `Resource` que las trazas y cuelga del logger raíz el handler de
  `opentelemetry-instrumentation-logging==0.63b1`, junto al de stdout (sin duplicados). Cada log
  emitido dentro de un span lleva `trace_id`/`span_id`; los loggers propios del exportador
  (`opentelemetry.*`, `grpc*`) no se exportan, el nivel sigue a `LOG_LEVEL`, y una falla al armar el
  pipeline de logs no tumba las trazas ni el proceso. Con el endpoint inalcanzable, emitir logs no
  bloquea y el apagado queda acotado.
- **Pipeline `logs` en el collector**, espejo de `traces` por perfil. **En el perfil AWS
  (`values-aws.yaml`) el collector exporta los logs solo a `debug`**, igual que las trazas: el
  pipeline existe para que el export del SDK no reciba `Unimplemented`, pero **los logs de ese
  perfil no llegan a SigNoz**. Llegan a SigNoz solo por la rama `signoz.enabled` del template, que
  se renderiza únicamente con el collector habilitado. En AWS `dev`, `values-dev.yaml` no usa
  collector: el api y el worker exportan trazas y logs directo a signoz-dev (configurado, todavía
  no validado en un despliegue).
- **Comando de operación** `python -m mobeats_kb.infrastructure.ops.reenqueue_failed_sources`:
  re-encola fuentes `failed` de una organización (`--org-id` obligatorio; `--collection-id`,
  `--source-id`, `--failure-code`, `--dry-run`). Corre con el rol de la app bajo RLS, pasa
  `failed`→`queued` solo si la fila sigue `failed` al escribir, y si el encolado falla devuelve la
  fuente a `failed` con su diagnóstico previo.
- **Motivo de falla en la tabla de fuentes**: el chip de estado de una fila fallida abre, con
  mouse o teclado, el motivo y el identificador de correlación, con la misma copia que la lista.
  El panel es un popover flotante (`@radix-ui/react-popover`) que no estira la fila ni queda
  recortado por la tabla.

**Identidad — IdP Google Workspace y token de sesión propio** (`identity-authz-and-areas`,
`google-idp-and-backend-session`; ADR-038)

- En AWS `dev` el IdP pasa de Cognito a **Google Workspace** (`auth.issuer:
  "https://accounts.google.com"` en `values-dev.yaml`; los valores de Cognito quedan comentados
  como rollback). `POST /auth/session` canjea el code (`HttpCodeExchangeAdapter`), valida el ID
  token de Google, resuelve la persona contra Postgres y recién entonces emite un **token de sesión
  propio RS256** de 8 h (`RS256SessionTokenAdapter`, `session_token_ttl_seconds`). La autorización
  se lee de la base en cada request, no de claims del IdP.
- **Revocación por estado** (`users.status` + `users.tokens_valid_from`) en lugar de la blacklist de
  `jti` en Valkey, que se retira junto con `POST /auth/logout`.

**Áreas, Niveles y Proyectos personales (MVP1, código)** (`areas-niveles-proyectos-mvp1`,
`adr-040-rename-restante`; ADR-040)

- Rename `projects → collections` y `role → level` en esquema, código y API (`GET /collections`,
  `/collections/{collection_id}/sources/...`). Acceso por **sujeto** (Área + Nivel, o Admin) contra
  la matriz dispersa `level_area_access` (área destino × sensibilidad P/R/C); se dropea
  `role_grants`.
- Pantallas de administración (solo Admin): **Áreas** y Subáreas (`/areas`, `/subareas`), alias de
  Nivel, **Roles y permisos** (`/areas/{area_id}/levels/{level_number}/...`, `/admin/permissions`,
  `/admin/content-access/...`) y **Usuarios** (`/users`, `PATCH /users/{user_id}` asigna sujeto).
- **Proyectos personales** (`/personal-projects`, adjuntar/desadjuntar conversaciones) y "Nueva
  consulta" dentro de un proyecto (`nueva-consulta-en-proyecto-personal`).
- **Asignar o quitar el rol Administrador** desde Usuarios (`PUT /users/{user_id}/admin`), con
  auditoría `admin_role_changed`, cierre de sesión del degradado y protección del último Admin
  (`asignar-rol-administrador`).
- **Borrar Áreas** (`DELETE /areas/{area_id}`) con motivos de "en uso" cerrados en un 409, y orden
  de las listas (`areas-eliminar-y-ordenar`); los accesos de Nivel ya no bloquean el borrado y se
  eliminan en la misma transacción (`areas-accesos-no-bloquean-borrado`).

**Google Drive — sincronización de unidad compartida** (`drive-shared-drive-sync`,
`drive-sync-event-log`, `drive-sync-cambios-de-la-unidad`, `drive-sync-aislar-cambio-y-alertar`)

- Vincular una carpeta de Drive por Área y sensibilidad (`PUT /areas/{area_id}/folders/{sensitivity}/link`),
  validada con una lectura real; sincronización incremental por cursor vía Workload Identity
  Federation, sin claves guardadas. Corre como cron de `arq` en el worker (`run_drive_sync`,
  minutos 5/20/35/50) y al vincular. Los nativos de Google se exportan: Docs → DOCX, Sheets → XLSX,
  **Slides → PDF** (`NATIVE_EXPORT_MIMES`). Nunca borra fuentes.
- Apagado por defecto (`driveSyncEnabled: false` en `values.yaml`), **encendido solo en `dev`**.
  Necesita además `DRIVE_SYNC_DATABASE_URL` (rol `mobeats_drive_sync`); sin él el cron sale
  `disabled`.
- **Bitácora "Sincronización de documentos"** (`/drive-sync-log`, solo Admin) sobre un log de
  eventos append-only con RLS (`GET /drive-sync-events`), con selección de varias colecciones,
  nombre de archivo por evento y aviso de "N corridas fallidas seguidas" (`run_health`).

**Consulta**

- **Alcance de la consulta**: "General" o una selección de varias Áreas y carpetas (P/R/C),
  persistida en la conversación; la revocación de accesos aplica retroactivamente
  (`consulta-multi-area-coleccion`).
- **Streaming de la respuesta** por SSE (`POST /query/stream`; `POST /query` sigue como fallback) e
  **hilo de conversación**: las repreguntas ven los últimos `historyTurns` turnos (3 en `dev`) y se
  reescriben antes del retrieval. **Voto de feedback persistido**
  (`PUT /conversations/{conversation_id}/messages/{message_id}/feedback`)
  (`streaming-e-hilo-de-conversacion`).
- **Fragmento exacto en el panel de Fuentes**: cada chip de cita abre el texto del chunk citado
  (`fragmentos-en-panel-de-fuentes`).
- El historial de conversaciones es **por persona** (`/conversations`, ya no
  `/projects/{id}/conversations`).

**Usuarios e invitaciones** (`usuarios-invitacion-y-borrado`, `encender-invitaciones-dev`,
`texto-invitacion`, `usuarios-buscador-orden-y-alta-honesta`)

- Invitación por mail vía **AWS SES**, reenvío para pendientes (`POST /users/{user_id}/invitation`),
  borrado de pendientes (`DELETE /users/{user_id}`) y desactivar/reactivar
  (`PUT /users/{user_id}/deactivation`, corta las sesiones). El envío está apagado en el chart base
  (`invitationEmailEnabled: false`) y **encendido en `dev`**.
- Buscador (sin acentos) y orden por columna en la tabla de Usuarios; el alta muestra el link para
  copiar en vez de prometer un mail.

**Ingesta — PPTX y XLS** (`ingesta-pptx`, `ingesta-xls`)

- **`.pptx`** con extractor propio (`PPTXParser`, `zipfile` + `defusedxml`): texto de diapositivas,
  tablas y notas del orador; clasificado no tabular; rige el tope global de 25 MiB.
- **`.xls` / `.xlt`** (Excel 97-2003) con `xlrd==2.0.2` (`XLSParser`), compuerta de firma OLE2,
  tope de 12 MiB y proyección C1 idéntica a XLSX; clasificado tabular (le aplica el guard de
  agregación).
- El backend acepta hoy 9 tipos de contenido (`_REGISTRY` en `parser_factory.py`): PDF, DOCX, TXT,
  Markdown, JSON, XLSX, CSV, PPTX y XLS. Validados en `dev` el 2026-10-29 PPTX y XLS.

**Operación**

- `python -m mobeats_kb.infrastructure.ops.access_report --org-id <uuid>`: reporte de solo lectura
  de quién alcanza qué colección por Área, Nivel y sensibilidad, sin emails (`reporte-accesos`).
- `python -m mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs`: re-ingesta de PDFs
  afectados por texto con letras separadas.
- La imagen del api lleva el commit (`GIT_SHA`, label OCI `revision`), que `evaluate_answers`
  registra en su reporte (`git-sha-en-la-imagen`).
- Jobs manuales de CI `reset:dev-wipe` / `reset:dev-seed` (vaciado y resiembra de `dev`, runbook
  `docs/setup/reset-dev-runbook.md`) y `logs:worker-dev`.
- Migraciones nuevas desde `v0.12.0`, en orden: `f7a8b9c0d1e2`, `a8b9c0d1e2f3` (conversaciones),
  `b9c0d1e2f3a4`, `c0d1e2f3a4b5`, `d1e2f3a4b5c6`, `e2f3a4b5c6d7`, `f3a4b5c6d7e8` (identidad),
  `a4b5c6d7e8f9`, `b5c6d7e8f9a0`, `c6d7e8f9a0b1` (dropea `role_grants`, destructiva),
  `d7e8f9a0b1c2`, `e8f9a0b1c2d3`, `f9a0b1c2d3e4` (MVP1), `a0b1c2d3e4f5`, `b1c2d3e4f5a6`,
  `c2d3e4f5a6b7`, `d3e4f5a6b7c8` (Drive), `e4f5a6b7c8d9` (backfill de accesos Admin),
  `f5a6b7c8d9e0` (Drive), `a6b7c8d9e0f1` (alcance de conversación), `b7c8d9e0f1a2` (feedback) y
  `c8d9e0f1a2b3` (estado de invitación).

**Identidad — multi-dominio, self-service y observabilidad del arranque**

- **Multi-dominio de Workspace** (`oidc-jwks-validation`): `GOOGLE_WORKSPACE_HD` acepta una lista
  separada por comas; la pertenencia es exacta contra el conjunto enumerado y el mensaje de rechazo
  **enumera todos** los dominios configurados junto con el `hd` del token. Esa enumeración no es
  cosmética: es el único lugar donde el valor de `hd` queda registrado (el cuerpo del 401 lo omite a
  propósito), y es lo que permite distinguir "dominio no listado" de "typo en una entrada" de "valor
  mal parseado" sin adivinar.
- **Línea de log al arrancar** que emite el conjunto efectivo de dominios. Antes del cambio, el
  valor del ConfigMap **era** el dominio efectivo y se confirmaba por inspección; con la lista, la
  frontera efectiva es un resultado de parseo que ningún proceso emitía. Un typo en una de dos
  entradas deja afuera a toda la población de ese dominio mientras la otra mitad sigue andando —
  falla parcial, sin rechazo de arranque y sin señal agregada.
- **`openspec/specs/identity-provisioning/`** (13 requirements) y
  **`openspec/specs/backend-session-tokens/`** (9), creadas al archivar la cadena de identidad.
- **`openspec/changes/archive/multi-domain-workspace-access/deploy-verification.md`** — artefacto de
  verificación propio del cambio. Existe porque el único chequeo post-deploy documentado usaba una
  cuenta del dominio que **ya funcionaba antes**, y una verificación así no puede distinguir
  "segundo dominio admitido" de "segundo dominio todavía rechazado".

**Ingesta — Markdown y decompresión segura de OOXML**

- `text/markdown` (`ingest-markdown-json-and-decompression-bound`) aliasea el `TXTParser` existente sin nueva clase ni dependencia. La sintaxis markdown **no** se strippea.
- `archive-decompression-bound` — bound compartido y format-agnostic que rechaza archivos OOXML (DOCX hoy) cuya decompresión acumulada cruza un cap configurable, ejecutado **antes** de que `python-docx` o sus sucesores materialicen el contenido. Cierra `RISK-002-CAP`: un zip bomb a 100 MiB de decompresión desde un upload de 5 MiB de brutos, vivo en producción antes de este cambio, ahora rechazado en 100 ms de lectura gobernada (no materialización completa).

**Ingesta — JSON con cuatro capas de acotación de memoria**

`application/json` (`ingest-json-source-type`) — aplanado por key-path (`ruta.de.clave: valor`), acotado en **cuatro** sitios de asignación:
1. Pre-parse: cap de bytes brutos (6 MiB, derivado de amplificación estructural ~45x en lista anidada).
2. Flatten: contador independiente de bytes de prefijo de key-path (rechaza ataques de nesting profundo + claves gigantes).
3. Flatten: contador de hojas (máximo 500.000 por documento).
4. Flatten: bytes de salida flatteneada (16 MiB).

Un intento anterior de este mismo formato escaló en review: sus caps de hojas y bytes de salida eran ciegos a otra forma de ataque — el prefijo del key-path se construía fuera de presupuesto, acumulando 100 niveles vivos en stack. Medido: 24,89 MiB de upload con una sola hoja daban 1331 MiB de pico. Esta entrega incluye la corrección: los cuatro caps son estructuralmente visibles, todos los ataques conocidos se rechazan antes de su worst-case.

**Persistencia — conversaciones con RLS de dos ejes**

Migración `f7a8b9c0d1e2` que crea `conversations` y `conversation_messages` bajo RLS de dos ejes (org/persona). Dos políticas en cada tabla, FK compuesta de tres columnas, índice de actividad `(org_id, owner_sub, project_id, updated_at DESC)`, trigger de `updated_at` con guarda recursión, y grants sin DELETE (borrado diferido). Tests de comportamiento verifican aislamiento: dos organizaciones, dos dueños en misma org, insert con dueño ajeno, y GUC ausente/vacío. La capacidad es **nueva** — ningún dato previo, downgrade acepta pérdida declarada.

**API — tres rutas anidadas de conversación**

`GET /projects/{id}/conversations` (listado por actividad), `GET /projects/{id}/conversations/{id}` (detalle con ventana de turnos), `PATCH /projects/{id}/conversations/{id}` (renombrado). Las tres autorizan con `Action.READ` — el título no es conocimiento compartido del proyecto, y RLS cierra por `owner_sub`. Composition root: `require()` → `set_tenant_guc()` (ahora tres GUCs) → adaptador por-request → operación.

**POST /query — persistencia en transacción viva**

`POST /query` gana `conversation_id` opcional en entrada. Sin él, nace conversación; con él, turno se agrega. Título derivado de la **primera** pregunta sin LLM, truncado con reglas exactas (≤80 caracteres, elipsis adentro, palabra completa si cabe). Turno guarda `question`, `answer` (nullable), dos campos de confianza `confidence` y `retrieval_agreement`, `sources` y `usage`. Las escrituras (crear conversación, insertar turno, `UPDATE updated_at` del padre) corren en la **misma transacción**, en ese orden al final. Si el pipeline RAG falla, turno se persiste con `answer=NULL` y es reintentable. Errores de persistencia rechazan con error, no con 200 falso.

### Changed

- **Comando de operación `reenqueue_failed_sources`** (`reintentar-fuentes-fallidas`): ahora
  re-encola **solo** fuentes con un código reintentable —el resto lo reporta `NOT_ELIGIBLE`— y usa
  el mismo caso de uso y la misma lista cerrada que el botón «Reintentar».
- **Copia de los seis fallos reintentables** (`reintentar-fuentes-fallidas`): en vez de mandar a
  volver a subir el archivo o a avisarle al equipo, invitan a tocar «Reintentar». `timeout_failed`
  lo ofrece como primer intento y sigue sugiriendo dividir un archivo muy grande; `storage_failed` y
  `orphaned` conservan «si vuelve a pasar, avisale al equipo».
- **Autoprovisionamiento sin acceso por defecto** (MVP1): la fila de `users` del self-service se
  crea **sin sujeto y sin ningún acceso**; ya no existe el grant `viewer` org-scoped que se
  expandía a toda colección. Alguien tiene que asignarle Área y Nivel.
- **Rebrand Tekiio** de la UI (paleta, tipografía, wordmark) y **un único sidebar** en toda la app,
  con la pregunta de cada turno fija mientras se lee su respuesta (`rebrand-tekiio-ui`,
  `chat-shell-unificado`). Se quita el selector "Colección" del chat, que no filtraba nada
  (`hide-chat-collection-selector`); lo reemplaza el selector de alcance por Área y carpeta.
- Administración (Áreas, Usuarios, Roles, Fuentes, Sincronización) **solo para Admin**
  (`admin-acceso-completo-y-shell`); "proyecto" pasa a "colección" en Fuentes y el menú de Drive se
  llama "Sincronización de documentos" (`bitacora-usable-y-colecciones`).
- **Sesión compartida entre pestañas** por `BroadcastChannel` (el token sigue fuera de
  `localStorage`) y **logout que revoca en el servidor** (`DELETE /auth/session`, sube
  `tokens_valid_from`); un Admin puede crear proyectos personales
  (`sesion-multipestana-y-proyectos-admin`).
- **Latencia de `/query`**: el `query_analyzer` corre en paralelo con un nodo compuesto
  `retrieval` (embedder → retriever → reranker); en las repreguntas el retrieval espera la
  reescritura del analyzer. Trazas de `dev` a signoz-dev con un span por paso
  (`query-latency-baseline`, `paralelo-retrieval-y-conteo-fuentes`). La píldora de fuentes cuenta
  documentos, no fragmentos.
- **Gestión de fuentes**: selector de varias colecciones ("Todas" por defecto)
  (`selector-multiple-de-colecciones`); el alta de fuente acepta los formatos y topes que publica
  `GET /collections/{collection_id}/sources/formats` en vez de solo CSV
  (`alta-de-fuente-formatos-del-backend`, UAT-54777).
- Gate de CI `lint:spec-citations` (`scripts/check-spec-citations.py`) también lee citas con
  calificador y multilínea.

**Requirement `post-query` en `api-endpoints`** — amplía payload y salida con `conversation_id` y `message_id`, reconcilia el stub de B3 con la respuesta real de B5; ahora también responde 403 (no 500) si el `project_id` existe en el token pero no en la tabla `projects`, ANTES de invocar retrieval o generación (fix W8, `query-project-existence-check`).

**Requirement `router-composition-root-set-tenant-guc-antes-de-retrieval` en `query-answering`** — expande la secuencia de 7 a 12 pasos: guarda de `sub` vacío en borde, verificación de existencia de `project_id` contra `projects` (nuevo paso 6, fix W8), resolución de `conversation_id` bajo RLS ANTES de retrieval, y persistencia de turno en la transacción viva con touch explícito del padre.

**Requirement `jwt-decodificado-a-claims` en `frontend-auth`** — `authStore.setSession` valida la FORMA de `project_ids`, no solo su presencia: normaliza string único a array de 1, rechaza forma inesperada/array con elementos no-string/elemento en blanco (`frontend-claims-shape-guard`).

### Fixed

- **Ingesta bajo saturación de Bedrock** (`resiliencia-throttling-embeddings`): el throttling de
  embeddings (`ThrottlingException`, `TooManyRequestsException`) ya no termina en
  `persistence_failed`, cuya copia mandaba a «Sobrescribir» —imposible para una fuente de Drive—
  como les pasó a 8 fuentes el 2026-11-12. El adapter reintenta con espera creciente, cancelable y
  con un warning por reintento (paciente en el worker, acotada en la API); botocore queda en
  `standard` con 2 intentos. Si la saturación sigue, el job se re-encola con espera de 120/300/600 s
  (la fuente queda `queued`, sin error en la traza del span), y en el último intento la fuente
  termina `failed` con su propio código, `embedding_throttled`, y una copia que nombra al equipo y
  al identificador. El perfil AWS (`values-aws.yaml`) pasa a **un solo** worker
  (`replicaCount: 1`, con `max_jobs = 1`). Lo que queda abierto: I-09, I-10 e I-11 en
  `docs/planning/pendientes.md`.
- **Drive**: un cambio a nivel de unidad (sin id de archivo) hacía que Drive respondiera 400 y el
  cursor se trabara en cada corrida; se saltean y se loguean (`drive_sync_change_skipped`). Un
  cambio problemático ya no aborta la corrida entera (evento `change_isolated`). Vincular una
  carpeta ya vinculada devuelve 409 `drive-folder-already-linked` nombrando dónde está.
- **Áreas**: `POST /areas` crea las filas de acceso del Admin (con backfill en la migración
  `e4f5a6b7c8d9`), que faltaban y producían un falso "ninguna de tus colecciones tiene una carpeta
  vinculada". Los path params de Áreas y Roles son UUID y la sensibilidad se limita a P/R/C (422 en
  vez de 500), y una carrera contra `DELETE /areas` da 404.
- **Citas**: los chips se resuelven antes del markdown (el énfasis junto a una cita ya no se
  rompe), y se reconocen citas "(fuente: X)" con paréntesis en el nombre del archivo
  (`citas-antes-del-markdown`, `citas-con-parentesis`).
- **Chat**: markdown con estilos explícitos y sin desborde horizontal de la página
  (`chat-markdown-y-desborde`); scroll del chat (`bitacora-nombres-y-scroll-del-chat`).
- **PDF**: el parser re-une texto con letras separadas ("l e t r a s") respetando los límites de
  palabra (`extraccion-pdf-letras-separadas`, `predicado-letras-un-caracter`).
- **Fuentes**: como mucho 4 pedidos de listado por colección en vuelo (`fuentes-carga-acotada`).

### Security

- **Forma de nombres XML en XLSX** (`xlsx-forma-nombres`, cierra S-07): el guard de forma de PPTX
  pasa a `xml_shape_guard.py`, compartido con XLSX (`xlsx_max_tag_bytes`,
  `xlsx_max_xml_name_chars`, `xlsx_max_part_distinct_names`, regla NUL); el libro se abre siempre
  por `_load_workbook` sobre el zip gobernado. S-08 y S-09 siguen abiertos
  (`docs/planning/pendientes.md`).
- **Matriz de accesos en el retrieval** (`matriz-acceso-retrieval`): test de integración exhaustivo
  Área × Nivel × sensibilidad contra pgvector y OpenSearch reales, sin fugas; verificado además de
  punta a punta en `dev` el 2026-10-29 con un usuario real.
- **Sin acceso por defecto al autoaprovisionarse** (ver Changed): cierra la restricción "el modelo
  de sensibilidad tiene que aterrizar antes de ingestar contenido restringido" de los abiertos al
  2026-09-02.
- Desactivar un usuario o quitarle el rol Admin **corta sus sesiones** (sube `tokens_valid_from`).

- **Fail-open por blancos en la frontera de autenticación (cerrado):** `not valor.strip()` **no** es
  equivalente a "el conjunto parseado está vacío". Medido: `','`, `' , '` y `',,'` hacen que la
  guarda no dispare mientras la lista filtrada queda vacía, y con la lista vacía el adapter saltea
  el check de `hd` y acepta cualquier cuenta de Google. Ambas guardas de arranque evalúan ahora la
  tupla filtrada. Cubierto por mutación: devolver la guarda a truthiness del string crudo mata un
  test dedicado.
- **Sin matcheo por sufijo en dominios:** la pertenencia es igualdad exacta contra el conjunto, y un
  subdominio de un dominio permitido **rechaza**. Es un requirement negativo explícito para que un
  refactor futuro no "generalice" a `endswith`, que es un bypass clásico. Cubierto por mutación.
- **`in` contra una tupla, nunca contra un string:** `'tekiio.co' not in 'tekiio.com'` da `False`, o
  sea que contra un string un token con `hd='tekiio.co'` **pasaría** la guarda. La anotación
  `tuple[str, ...]` es lo que sostiene esa propiedad y `mypy` la vigila en los 12 sitios de
  construcción.

- **OOXML zip-bomb (`RISK-002-CAP`):** `archive-decompression-bound` rechaza cualquier archivo OOXML cuya decompresión acumulada cruza el cap (100 MiB por defecto), antes de materializar el archivo en memoria. Ataca el vector: un zip pequeño (5 MiB) que descomprime a órdenes de magnitud más (100+ MiB) cuando `python-docx` intenta abrirlo. La lectura gobernada aborta al instant de cruzar el cap, sin esperar a acabar de leer todos los miembros.
- **JSON memory amplification (cuatro capas):** pre-parse input byte cap (6 MiB) rechaza documentos que amplifican ~45x en parse, bounds independientes en construcción de prefijo, conteo de hojas y bytes de salida previenen acumulación de stack / multiplicación de output. Un documento que pasa los cuatro caps garantiza que peak de worker no cruza 300 MiB.
- **RLS dual-axis cierre:** un turno sin su conversación es imposible (FK compuesta), un turno ajeno es invisible (política sobre dos ejes), un insert con dueño ajeno es rechazado por `WITH CHECK`.
- **Boundary guard:** `sub` vacío es 403 antes de abrir transacción, fail-closed que espeja el patrón de `project_id` ausente.
- **Conversation invisible:** 404 no 403, indistinguible de inexistente, sin oráculo de existencia.
- **Project existence gate (cierra W8):** un `project_id` presente en el token pero ausente de `projects` responde 403 antes de invocar retrieval o el LLM — ya no llega a la FK compuesta del `INSERT` ni paga generación para terminar en 500. Mismo código de estado que la membresía ausente (`proyecto-invisible-retorna-403`), sin distinguir "no existe" de "no sos miembro" (no existence oracle). Defensa en profundidad medida, no inferida: `projects` es FORCE RLS y el rol de app es `NOBYPASSRLS`, así que el eje `org_id` de la consulta queda re-impuesto por Postgres aunque el SQL lo omitiera.
- **Frontend `project_ids` shape guard:** `authStore.setSession` rechaza el token completo si `project_ids` no es un string no-vacío ni un array de strings no-vacíos — cierra tanto crashes (`TypeError` en `useCan`, `roleLabel`, `ProjectSelector`) como una clase de bug silencioso (matching por substring, o un `project_id` de un carácter auto-seleccionado y persistido) que el backend nunca ve porque ocurre enteramente en el cliente.

### Known Issues

- **W1** — `aggregate_guard` fail-open puede emitir 500 en vez de respuesta degradada; diferido a diseño separado.
- **W2** — **NARROWED, NO CLOSED**: borrado de conversación es ahora self-service (nueva ruta DELETE), pero: (1) no hay camino de purga por operador; (2) fuente borrada no cascadea a turnos que la citan; (3) conversaciones de empleado que se fue quedan inalcanzables para cualquier admin bajo RLS. Tres superficies no resueltas.
- **W7** — conflicto de `turn_index` devuelve 409 con detail opaco; no es reproducible en serie, diferido a paginación por cursor.
- **H16** — spec cita `NULLIF` como defensa única de `sub` vacío; `CHECK (owner_sub <> '')` la cierra de forma independiente. Cosmético: requirement se cumple; redacción de precisión pendiente.
- ~~**W8**~~ — **CERRADO** por `query-project-existence-check` + `frontend-claims-shape-guard` (ver headline de arriba). Ya no hay `project_id` fantasma que llegue a la FK compuesta.
- **S2** — escritura muerta en `api/routers/query.py:253`: `conversation_id` se asigna y se sobrescribe más abajo sin leerse en el medio. Es la única asignación que no proviene de la base, en un archivo cuyos comentarios repiten que el id debe ser siempre el leído de la fila.
- **S3** — `question` no tiene cota de longitud y ahora se persiste de forma durable **incluso cuando la generación falla**. Cualquier llamador con el rol mínimo puede escribir texto de tamaño arbitrario sin pagar coste de LLM. Clasificado SUGGESTION en el ledger; vale revisar esa clasificación, porque es un vector de abuso de recursos, no sólo una imprecisión.
- **READ-002** — `ConversationVanishedError` sirve dos significados opuestos (410 terminal en `/query` vs 409 retryable en DELETE handler); necesita docstring largo para reconciliar; una tercera ubicación wired por nombre solo podría equivocar el contrato.
- **RELI-001** (`conversation-hard-delete`) — sin test standing para el `RuntimeError` net que convierte divergencia gate/statement en rollback.
- **RELI-002** — sin test de concurrent DELETE-vs-DELETE race.
- **RESI-003** (`conversation-hard-delete`) — sin métrica para generaciones LLM descartadas en el path 410.
- **RELI-001** (`query-project-existence-check`, distinto del RELI-001 de arriba — IDs de ledger no son globalmente únicos entre cambios) — la cláusula `AND org_id = :org_id` del paso 6 de `router-composition-root-set-tenant-guc-antes-de-retrieval` no se puede aislar con ningún test caja-negra: `projects` es FORCE RLS y el rol de app es `NOBYPASSRLS`, así que Postgres re-impone la misma restricción aunque el SQL la omitiera — toda respuesta HTTP es idéntica con o sin la cláusula. Se mantiene como defensa en profundidad documentada en el propio código, no como brecha de cobertura de tests.
- **RESI-002 residual** (`query-project-existence-check`) — `insert_conversation` no traduce una violación de FK a un error de dominio. Inalcanzable en producto hoy (no existe endpoint self-service de DELETE para `projects`); si la fila desaparece entre el paso 6 y el `INSERT` final, un `IntegrityError` crudo se vuelve 500 con traceback completo vía el handler genérico existente.
- **RESI-003** (`frontend-claims-shape-guard`, distinto del RESI-003 de arriba) — un token rechazado por la guarda de forma de `project_ids` es invisible para operadores: el rechazo ocurre client-side, antes de cualquier llamada al backend, y el frontend no tiene SDK de error-tracking ni error boundary de React. Preexistente (el camino `missing_claims` tiene el mismo perfil de visibilidad); este cambio agrega una vía más al mismo canal ciego, no crea uno nuevo.

#### Abiertos al 2026-09-02 — identidad, auth y archivado

- **RESIL-001** (`google-idp-and-backend-session`) — **CRITICAL, DECISIÓN DE PRODUCTO PENDIENTE.** Un
  401 pasó a ser rutinario (el token de sesión vence a las 8 h) y no hay degradación elegante. Tres
  superficies: la copy `sessionExpired` no tiene **ninguna** referencia en código, así que nadie la
  ve nunca; `ChatPanel` suprime su único banner de error en 401; y por lo tanto **una generación
  larga que cruce el vencimiento desaparece en silencio**, sin decirle a la persona que su sesión
  terminó ni que su pregunta se perdió. Sobrevivió al archivado a propósito: archivar mergea specs,
  no cierra hallazgos. Requiere decidir qué ve el usuario, no un fix técnico.
- ~~**Contradicción viva en `openspec/specs/frontend-auth/spec.md`**~~ — **resuelta el 2026-09-02** (el spec dice hoy "cuerpo reconciliado" en las dos filas). Texto original: **un spec que se contradice a sí
  mismo no sirve como línea base, y la próxima feature se va a escribir contra él.** Tres
  referencias a `silentRenew` siguen exigiendo "llamar `authStore.clear()` y luego intentar
  `silentRenew()`" (`api-client-adjunta-bearer-y-maneja-errores-http`) y "llamar `silentRenew()` o
  limpiar" (`token-en-memoria-nunca-localStorage`), contra el requirement nuevo
  `un-401-termina-la-sesion-en-vez-de-intentar-recuperarla`. Ningún delta autorizaba editarlas al
  archivar, así que quedaron. **Sexta instancia** de la clase MUST-colgado que el `CLAUDE.md`
  rastrea. Necesita su propio cambio.
- ~~**`openspec/specs/jwt-revocation/spec.md` quedó como capability VACÍA**~~ — **borrado el 2026-09-07** por decisión del usuario (razonamiento en ADR-038). Texto original: sus cuatro requirements
  se retiraron con `REMOVED` + `Reason` + `Migration` (Google no emite `jti`, así que no hay clave
  estable para blacklistear; la revocación se mudó a `users.status` / `users.tokens_valid_from`). El
  archivo se conservó con un registro no normativo en vez de borrarlo, porque `openspec/config.yaml:73`
  exige avisar antes de un merge destructivo. **Borrarlo o dejarlo es decisión del usuario.**
- ~~**El modelo de sensibilidad MUST aterrizar ANTES de ingestar contenido restringido.**~~ **Resuelto por MVP1**: el self-service ya no crea ningún grant y el acceso sale de la matriz Área × Nivel × sensibilidad (ver Changed y Security). Texto original: El grant por
  defecto del self-service es `viewer` **org-scoped**, y se expande **dinámicamente** a toda
  colección de la org, incluidas las que todavía no existen. Hoy resolvió a exactamente una porque
  solo hay una. Consecuencia: el momento en que se ingesta contenido restringido, queda legible por
  toda cuenta auto-aprovisionada. Es la restricción más importante que hereda la próxima feature.
- **La tarea 4.5 de `google-idp-and-backend-session` sigue abierta** — corregir el pedido a
  infraestructura cuya línea "ningún client secret" es falsa. Ese documento ya circuló, y la
  corrección es **necesaria antes de pedir el client de producción**. Las otras seis tareas de gate
  de esa lista estaban sin tildar pero **sí se ejecutaron** (Docker, suite completa, gates
  estáticos, mutación, `ci:validate`, 4R): era bookkeeping viejo, no trabajo pendiente.
- **RESIL-005** — el intercambio de código no tiene retry ni cliente HTTP pooleado.
- **RISK-003** — el `hd` se compara tal cual: sin normalización de mayúsculas ni punto final del
  FQDN. La dirección de falla es **fail-closed** y el valor desplegado es minúscula, así que no hay
  defecto vivo; pero la falla que produce es justo la que este cambio vino a arreglar (una cuenta
  legítima rechazada), y aparece como un 401 sin explicación en vez de un error de configuración.
  Cambiar la semántica de matcheo de una frontera de autenticación merece su propia decisión.
- **RDBL-006** — `OIDCAuthAdapter.__init__` tiene seis parámetros posicionables. Agregar `*` es
  seguro porque todos los llamadores usan keywords, y habría evitado el costo real ya pagado: el
  cambio de firma forzó ediciones en **12** sitios de construcción, 8 de los cuales la planificación
  no había anticipado.
- **El borde `<` del piso de revocación está cubierto SOLO por integración.** Mutación medida
  (`<` → `<=`): **sobrevive** los 9 tests unitarios de `test_identity_adapter_guards.py` y **muere**
  en `test_identity_provisioning.py` (5 failed). El borde está cubierto y no hizo falta fix, pero
  sin el daemon de Docker esos tests se auto-saltean y el mutante sobrevive en silencio. Importa
  porque `iat == tokens_valid_from` ocurre en la primera request post-login, no es un caso raro:
  con `<=` cada alta nueva fallaría.
- **Seis citas de test colgadas que no se pueden arreglar sin adivinar** — dos en
  `conversation-endpoints` cuyos candidatos reales no se parecen a lo citado, y cuatro en
  `api-endpoints` sin ningún candidato. Elegir qué test verifica un requirement es análisis, no
  bookkeeping, y **una cita equivocada parece verificada**, que es peor que una colgada. Auditoría
  repo-wide re-medida: **106 de 1062 citas únicas (10%)** no resuelven, concentradas en
  `ollama-helm-deploy` (19), `rag-evaluation` (16) y `rag-graph` (14) — esos tres son 49 de las 106,
  lo que sigue sugiriendo capabilities retiradas cuyo spec quedó.
- **`test_logging_bootstrap.py:226`** cita `main.py:98` para la llamada a `configure_logging`, que
  ahora vive en `:136`. Preexistente, no causado por los cambios de esta tanda.

#### Abiertos tras la auditoría de documentación del 2026-09-02

- **El módulo Cognito de Terraform sigue provisionándose en cada `apply` — DECIDIDO: se deja.**
  `infra/terraform/main.tf:80-87` invoca `module "cognito"` sin comentar, sus outputs siguen
  exportados (`outputs.tf:59,64,69,99`), `scripts/provision_cognito_users.sh` es ejecutable, y el
  **Pre-Token Lambda sigue declarado** (`modules/cognito/lambda.tf:37`,
  `pre_token_generation_config` en `modules/cognito/main.tf:105`). O sea que un `apply` recrearía el
  user pool **y** la Lambda. Está retirado como IdP, **no desmantelado como infraestructura**, y eso
  cuesta plata. **Decisión del usuario (2026-09-02): NO se retira, puede servir a futuro.** Queda
  registrado acá para que no se vuelva a levantar como hallazgo. Nota: el bloque comentado de
  `values-dev.yaml:151-157` es el plan de rollback declarado, así que el módulo tiene un destino real.
- ~~**Ningún ADR documenta la adopción de Bedrock, y el repo ya tiene tres ADRs sobre ese mismo eje.**~~ **Resuelto**: existe `docs/adr/ADR-039-bedrock-como-proveedor-de-llm-y-embeddings-en-dev.md`. Texto original:
  ADR-022 (embeddings bge-m3), ADR-023 (adapter Ollama) y ADR-026 (puerto LLM con adapter Claude)
  describen configuración que **no está desplegada**: `values-dev.yaml` elige Bedrock tres veces.
  Alguien que lea ADR-023 concluiría que Ollama sirve los embeddings en dev. Es la misma clase de
  defecto que esta tanda persiguió —prosa afirmando un estado previo— pero al nivel de decisión de
  arquitectura, que es donde más cuesta: es el documento que se consulta ANTES de tocar el área.
  Falta un ADR-039 con el razonamiento (costo, latencia, no operar un node group de GPU,
  disponibilidad regional) — ése no lo puede inventar un agente.
- **`openspec/specs/auto-instrumentation/spec.md` tiene un MUST INALCANZABLE.** Tres lugares exigen
  `OpenSearchInstrumentor().instrument()` y la dependencia `opentelemetry-instrumentation-opensearch-py`,
  mientras el mismo archivo (`:392-403`) **ya declaraba la decisión reconciliada** vía `aiohttp-client`,
  que es lo que producción implementa (`telemetry.py:133,156`). Y el `THEN` que pide
  `db.system == "elasticsearch"` **no se puede satisfacer** con aiohttp-client, que emite atributos
  HTTP. Peor: el test unitario que verifica ese escenario mockea `AioHttpClientInstrumentor`, o sea
  que **el test contradice al spec que lo cita**. Tres opciones, y elegir es del usuario: (i)
  reescribirlo contra los atributos HTTP realmente observables, (ii) retirarlo y mover la cobertura
  de timing de OpenSearch al span inline `rag.retriever` donde ya vive, o (iii) dejarlo como
  requirement explícitamente no satisfecho.
- **Nada compara los tipos de TypeScript contra los schemas de Pydantic.** `AD-B6-5` exige que un
  "drift test" falle si el contrato del backend cambia. `tsc --noEmit` **no** satisface eso: solo
  chequea la consistencia interna del frontend. Así que un cambio de contrato del backend puede
  embarcar en verde. Cerrar el hueco es un cambio, no una reconciliación de documentación.
- **No hay `.dockerignore` en ningún lado**, y `apps/frontend/Dockerfile:28` es `COPY . .`. Verificado:
  `apps/frontend/.next/cache/webpack/` **contiene `silentRenew`**, código retirado. Hoy no es
  load-bearing porque el build recompila, pero es el mecanismo por el que un artefacto viejo entra al
  contexto de build — y agregar un `.dockerignore` puede cambiar el build si excluye algo necesario,
  así que no es limpieza gratis.
- **Los cinco tests de smoke de observabilidad siguen sin poder fallar si la instrumentación se
  rompe** — y ahora eso está dicho en sus nombres, sus docstrings y el spec. Es una limitación
  documentada, no un defecto oculto. La cobertura real de "los cuatro instrumentors se instalan"
  vive en `tests/unit/observability/test_auto_instrumentation.py:36`, y el nuevo
  `test_real_request_produces_auto_instrumented_http_root_with_children` pinea la forma del span raíz
  de FastAPI. Los hijos de SQLAlchemy/Redis/httpx/OpenSearch **siguen sin verificar**: requieren
  Postgres, OpenSearch y Ollama vivos.
- **`docs/interactives/aws-architecture-dev.html` quedó rancio a propósito.** Es SVG inline hecho a
  mano con coordenadas absolutas, y el texto del panel vive en un array JS aparte: editar solo el JS
  dejaría el diagrama contradiciendo al panel **dentro del mismo archivo**, peor que estar
  uniformemente desactualizado. Y su propia instrucción "regenerá el HTML" **no tiene tooling detrás**
  — no hay generador en el repo. Decisión pendiente: re-autorarlo o retirarlo y quedarse con el `.md`.
- **`docs/planning/integracion-sales-pipeline-rag.md`** sigue diciendo "Formatos: 11 → 3" y llama a
  eso su "mayor incógnita de esfuerzo". Son **7** formatos embarcados, así que el hueco real es solo
  PPTX más imágenes/OCR y ese dimensionamiento es mucho más chico.

## [0.12.0] - 2026-08-18

Release de **ingesta tabular y respuesta honesta**: la plataforma pasa de 3 a **7 tipos de
archivo** (entran Markdown, JSON, XLSX y CSV), las preguntas de agregación sobre una fuente
tabular se **rechazan explícitamente** en vez de contestarse con un total calculado sobre una
muestra, y el número que el chat mostraba como "confianza" pasa a llamarse por lo que siempre
midió. Cierra además el vector de zip bomb `RISK-002-CAP`, que estaba **vivo en producción** vía
DOCX.

> **Alcance de esta sección.** Absorbe todo lo que estaba en `[Unreleased]` (los dos cambios de
> gestión de fuentes) **más el resto del trabajo mergeado a `dev` desde `v0.11.0`**, que estaba
> desplegado en AWS `dev` sin entrada en este archivo: detección de duplicados, saneamiento NUL +
> logging, redacción de credenciales, Markdown/JSON, y el lote de performance y robustez del
> worker. Nada de eso quedó taggeado antes, así que todo entra acá.

### Added

**Ingesta — cuatro formatos nuevos**

El registry de parsers ([`parser_factory.py`](apps/backend/src/mobeats_kb/infrastructure/parsers/parser_factory.py))
es la **única autoridad** de membresía: `GET /projects/{id}/sources/formats` y el chequeo 415 de la
subida derivan de él, y el selector del frontend se actualiza solo. Los 7 tipos registrados hoy son
PDF, DOCX, TXT, **Markdown**, **JSON**, **XLSX** y **CSV**.

- **Markdown** (`text/markdown`) — aliasea el `TXTParser` existente: mismo singleton, sin clase
  nueva ni dependencia. La sintaxis markdown **no** se strippea.
- **JSON** (`application/json`) — aplanado por key-path (`ruta.de.clave: valor`), acotado en
  **cuatro** sitios de asignación, no en uno. Un intento anterior de este mismo formato escaló en
  review: sus caps de hojas y de bytes de salida eran estructuralmente ciegos a otra forma de
  ataque — el prefijo del key-path se construía **fuera de todo presupuesto** y cada nivel quedaba
  vivo en el stack. Medido: 24,89 MiB de upload con **una sola hoja** daban **1331 MiB** de pico,
  peor que el ataque original de 994 MiB. La lección que quedó: acotar los costos **visibles** no
  es acotar el costo.
- **XLSX** (`.xlsx`, `ingest-xlsx-source-type`) — `openpyxl` en modo read-only sobre
  `iter_rows(values_only=True)`, con un bound de memoria de **tres capas** (el cap de zip OOXML
  reusado, una lectura gobernada de `[Content_Types].xml`, una lectura gobernada de la tabla de
  shared strings, y un `ProjectionBudget`), **siete caps derivados de mediciones** y un techo de
  política de 300 MiB. Cap de subida propio de 12 MiB, más estricto que el global de 25 MiB.
- **CSV** (`text/csv`, `ingest-csv-source-type`) — sobre el módulo `csv` de la stdlib más
  `charset-normalizer`, que **ya estaba presente**: cero dependencias nuevas. Detección de
  cabecera por inferencia de tipos y detección de delimitador **O(n)**, consciente de comillas,
  sobre un conjunto **cerrado** de candidatos. Cinco caps. Cap de subida propio de 6 MiB.

  > **`csv.Sniffer` fue removido como vector de agotamiento de recursos**, no descartado por
  > estilo: su heurística por regex backtrackea catastróficamente sobre input crafteado — medido,
  > **13,7-15,3 s de tiempo de worker síncrono desde un upload de 64 KiB**, sobre un worker
  > `max_jobs=1` donde los tramos síncronos anulan el `job_timeout`.

  Sin alias MIME: un `.tsv` no es seleccionable en el picker (decisión de producto **no confirmada
  por el usuario**), aunque un `.tsv` subido como `text/csv` parsea bien porque el tab está en el
  conjunto de candidatos.

- **Proyección C1 para XLSX y CSV** — una línea por fila, con la cabecera **repetida** en cada
  línea y puntuación terminal, para que los cortes de chunk caigan en bordes de fila. Validado con
  datos reales en `dev`: una consulta puntual devolvió el `Saldo` exacto eligiendo bien entre
  cuatro columnas numéricas hermanas (Debe, Haber, Saldo, Imp. origen). En CSV, **solo 1 de 10
  fragmentos recuperados venía del CSV y alcanzó**, precisamente porque cada fila se describe a sí
  misma.

**Guard de agregación sobre fuentes tabulares** (`tabular-aggregation-guard`)

- **Las preguntas de agregación sobre una fuente tabular ahora se rechazan con una explicación**,
  en vez de responderse con un total calculado sobre el top-k recuperado. El caso que lo motivó:
  una consulta de "total de débitos" se contestaba con `17.395.265,76` a confianza `0,90` — un
  orden de magnitud abajo, cuando la sola fila 35 del origen ya tenía `Debe = 2,01E+08`. El
  retrieval devuelve top-k, nunca todas las filas; el número era plausible y estaba mal.
  Nodos `aggregate_guard`/`aggregate_decline` post-rerank, kill switch `AGGREGATE_GUARD_ENABLED`
  (default `true`) y **fail-open** ante fallo del lookup (`rag.guard_degraded`).
- **Campo `retrieval_agreement` en la respuesta de `/query`** — aditivo. Es el nombre correcto del
  número que `confidence` venía exponiendo: **concordancia entre los retrievers fusionados por
  RRF**, nunca calidad de la respuesta ni suficiencia del contexto. Solo la etiqueta estaba mal.
- **El badge del chat dice lo que mide** — nombra la concordancia de búsqueda en lugar de
  "Alta/Media/Baja confianza". Los umbrales numéricos y el mapa de colores **no cambian**. En el
  camino de rechazo el badge renderiza "Sin dato" (`null`) y no se listan fuentes.

**Gestión de fuentes**

- **Subida e ingesta de fuentes desde la UI** (`web-source-upload-and-delete`, merge `50b0dbfd`) —
  `POST /projects/{id}/sources/upload` multipart con lectura acotada y cap de 25 MiB (413/415/422/400),
  `GET /projects/{id}/sources/formats` derivado del registry de parsers, y un selector de tipos de
  archivo en el form.
- **Borrado de fuentes con confirmación y purga** — `DELETE /projects/{id}/sources/{source_id}`
  (`Action.DELETE`, 204 idempotente, 409 por timeout de lock). Purga el objeto raw de S3 y **todas**
  las referencias del índice de OpenSearch. No es borrado de nivel compliance: el texto de los
  chunks sobrevive en Postgres bajo `deleted_at`.
- **Vallas borrado-vs-ingesta** — re-chequeo bajo row lock antes de la **primera escritura de
  cualquier tipo** del pipeline, no sólo antes de persistir chunks. Cierra la carrera en que un
  borrado commiteado durante un job en vuelo dejaba chunks consultables o recreaba un objeto raw ya
  purgado.
- **Columna `sources.storage_key`** + migración `d5e6f7a8b9c0`, con la invariante de identidad de
  clave: el basename sanitizado es el único nombre de archivo que llega a `config`.
- **Detección de nombre duplicado al subir** (`source-duplicate-detection`) — diálogo de decisión
  (cancelar / sobrescribir / renombrar) con `suggest_available_name`. La consulta selecciona sólo
  columnas no sensibles, **nunca** el blob `config`.
- **Límites de tiempo por operación en el `apiClient`** (`sources-debt-paydown`, merge `c7024e22`) —
  un único chokepoint de `fetch` con `AbortController` y un tramo por tipo de operación.
- **Campo `failure_code` en el listado de fuentes** — conjunto **cerrado** derivado en el servidor. La
  excepción cruda **nunca** cruza al cliente: queda en los logs y el frontend renderiza la copy. La
  query selecciona sólo `config->>'error'`, nunca el blob completo, porque `config` también guarda
  `api_key` para las fuentes `openproject`.
- **`content_type` y nombre derivados del archivo elegido** — el `content_type` sale del registry de
  formatos (MIME primero, extensión como respaldo) y el nombre se completa con el nombre del archivo
  sin la última extensión, sólo si está vacío. El select sigue visible como override y ofrece siempre
  una opción vacía, para que un estado sin tipo no se represente eligiendo la primera opción real.
- **Tokenizer BGE-m3 horneado en la imagen** — el builder baja `tokenizer.json` con
  `ADD --checksum=sha256:…` desde una revisión pineada de `BAAI/bge-m3` y el runtime lo carga de disco.
  La ingesta **ya no sale a Hugging Face en runtime**. Mueve [ADR-025](docs/adr/ADR-025-bge-token-counter-infra.md)
  de aspiración a comportamiento desplegado. Verificado en el worker desplegado: el archivo en la imagen
  tiene exactamente los 17098108 bytes de la revisión fijada.

**Operación del worker**

- **Reconciliador de fuentes huérfanas** — cron de `arq` cada 15 minutos (`unique=True`,
  `run_at_startup=False`) que cierra la última puerta del agujero "`queued` para siempre": un
  OOMKill no ejecuta handlers (SIGKILL) y `arq` suelta el job al agotar `max_tries`; en ambos casos
  la fila quedaba no-terminal y nadie la volvía a mirar. Lectura cross-tenant acotada por la policy
  del rol reconciliador, **escritura scopeada** por org, una transacción por org.
- **Job de Helm para la migración, con el rol owner** — la migración se corría a mano y falló de la
  forma previsible: `kubectl exec` al pod de la api corre alembic con el `DATABASE_URL` de *ese*
  pod, que en `dev` no apunta al RDS externo. La causa de fondo no es comodidad: la migración
  necesita un DSN de **owner** que ningún workload tiene cableado, porque la app corre como
  `mobeats_app` (NOBYPASSRLS, sin DDL) a propósito.
- **`processing` se escribe también en la primera ingesta** — antes sólo lo escribía el camino de
  re-ingesta, así que una primera subida iba `queued` → `completed` sin nada en el medio y un job
  trabajando era indistinguible de uno perdido. Va en **transacción propia y commiteada**: escrito
  dentro del `session.begin()` del pipeline habría sido invisible hasta que el job terminara, o sea
  el mismo badge inútil.
- **Relevamiento de casos de uso RAG con análisis técnico por grupo** (`docs/planning/use-cases/`) —
  el relevamiento de mercado del equipo de análisis (`casos-de-uso-rag-empresas.md`, 30 casos en 6
  grupos + 4 funcionalidades transversales, con complejidad y notas por caso) más un análisis
  detallado por grupo (`01`-`06`) contrastado contra el código real de v0.11.0. Cada análisis
  documenta qué cubre la plataforma hoy (con evidencia en archivos), los gaps, y un catálogo
  acumulado de building blocks (BB1-BB35) con ranking de apalancamiento cruzado (doc `06`, §7).
  Hallazgos verificados destacables: el RLS solo aísla por `org_id` (el aislamiento por proyecto es
  100% capa de aplicación), el historial de versiones de ADR-021 es inalcanzable vía puertos (MinIO
  sobrescribe el RAW, OpenSearch borra físicamente), el campo `author` del PRD nunca se implementó,
  el conector OpenProject es solo schema, y `filters` del `query_analyzer` es código muerto.

### Changed

- **`confidence` queda DEPRECADO — pero se sigue emitiendo siempre.** El campo **nunca se remueve**
  en este cambio, deliberadamente: durante un rollout una pestaña vieja del navegador sigue leyendo
  el schema anterior, y `undefined !== null` es `true` en JS, así que un campo ausente entra en la
  rama que llama `confidence.toFixed(2)` y **rompe la pestaña en pleno rollout**. Nuevos
  consumidores deben usar `retrieval_agreement`; ambos campos llevan el mismo valor y ambos son
  `null` en el camino de rechazo de agregación.
- **`Embedding` compacto: 266,2 MiB → 34,5 MiB por ingesta.** `Embedding.values` era
  `tuple[float, ...]`; un float de CPython es un objeto de 24 bytes y la tupla guarda punteros de 8,
  así que un vector de 1024 dims costaba 32 KiB. Empaquetado como **float32** son 4 KiB — ocho veces
  menos. Medido sobre la carga real (8.485 chunks de un JSON de 5,6 MiB): **231,7 MiB menos**, que
  era la mitad de la memoria del job y se retenía todo el tramo final.
- **Indexado en OpenSearch por `_bulk` en vez de un `PUT` por chunk.** Un JSON de 5,6 MiB producía
  8.485 `PUT` HTTP secuenciales; medido en `dev`, la latencia por request se degradó de 0,011 s a
  0,624 s y terminó en un `ConnectionTimeout` que cortó el indexado **a mitad**. Como la escritura
  es best-effort, la fuente igual quedaba `completed`: un documento con la mitad del BM25 faltante,
  que se detecta mucho peor que si faltara entero. `index_bulk` se agrega al puerto **no abstracto**,
  con un default que itera sobre `index()`, para no romper todos los fakes de `SearchPort` de la
  suite — que es justo el incentivo para saltearse el puerto.
- **Chunking: búsqueda galopante, de O(n²) a O(n log k).** `_find_end_joined` buscaba binariamente
  con `hi = len(words)`, o sea el final del documento entero: la primera prueba de **cada** chunk
  unía y tokenizaba ~la mitad de lo que quedaba para tirarlo. Amplificación medida (chars entregados
  al contador / chars de entrada): 27,8x a 48 K y **243,0x a 776 K** — se duplica al duplicar la
  entrada.
- **Límite de memoria del worker a 1536Mi** (`requests` sigue en 512Mi). El pico real medido es
  **851,3 MiB**; contra 1Gi eran 172,7 MiB de margen (17%), contra 1536Mi son 684,7 MiB (44,6%). Se
  descartó la alternativa de bajar el cap de JSON de 6 a ~4 MiB porque le saca capacidad al
  **producto** para resolver algo que la infraestructura absorbe gratis: el nodo es `m7g.large`
  (8 GiB) y la suma de límites del namespace pasa de 1,25 a 2,25 GiB, verificado con
  `helm template`.
- **El bucle local de tests unitarios pasó de 6:42 a 1:06**, y el setup de cada módulo de
  integración de ~4-7 s a ~0,3 s. `pytest-xdist` en los unitarios (402 s → 204 s en 12 cores), base
  **template** por sesión que cada módulo clona con `CREATE DATABASE ... TEMPLATE`, y `alembic` que
  chequea `alembic_version` antes de lanzar el subproceso. `xdist` **no** se aplica a integración, y
  queda escrito por qué: los fixtures de OpenSearch y S3 son `scope="session"` con guards
  fail-closed, y el reset de Valkey es `FLUSHDB`.
- **El job `test:backend:memory` corre sin coverage** — el `--cov` global costaba ~3x el runtime
  (160,14 s vs 53,81 s) y reportaba un 37% de cobertura que no significa nada viniendo de 9 tests.
  Es además el único lugar de la suite donde instrumentar es contraproducente por definición: esos
  tests miden pico de memoria y wall-clock, justo lo que el tracer infla.
- **`openspec/specs/` ya no está vacío.** Primera ejecución de la fase archive del proyecto: los **11**
  cambios acumulados fueron archivados y sus **65** deltas consolidados en **57 capabilities**
  (340 requisitos, 811 escenarios). En los specs mergeados el encabezado es `## Requirements`, no
  `## ADDED Requirements` — un spec principal no es un delta.
  **Rompe enlaces**: lo que apuntaba a `openspec/changes/<nombre>/` ahora vive en
  `openspec/changes/archive/<nombre>/`. Detalle y salvedades en
  [`ARCHIVE-REPORT-2026-08-12.md`](openspec/changes/archive/ARCHIVE-REPORT-2026-08-12.md).

### Fixed

- **`RISK-002-CAP` — el cap de subida acotaba bytes COMPRIMIDOS, y el vector estaba VIVO en
  producción vía DOCX.** Los 25 MiB se validaban sobre el stream que llegaba, pero un archivo con
  forma de zip (OOXML) podía expandirse **sin límite** aguas abajo, ya dentro del parser.
  `infrastructure/parsers/archive_bounds.py` hace una lectura gobernada (`.open(entry)` + chunks de
  64 KiB, **nunca** confía en `ZipInfo.file_size`) con un cap acumulado de 100 MiB
  (`Settings.ooxml_max_decompressed_bytes`) y un límite de 1024 miembros (`Settings.ooxml_max_members`).
  El helper es agnóstico de formato — XLSX lo reutiliza sin cambios.
- **El arranque del worker imprimía el password de Valkey en texto plano.** La línea era anterior,
  pero estaba **inerte** mientras los records `INFO` se descartaban; arreglar el logging la convirtió
  en una fuga en cada boot. `redact_dsn()` conserva esquema, usuario, host, puerto y path, y
  reemplaza sólo el password, más un guard repo-wide que barre todo `logger.*` que toque un
  `settings.*url|dsn`. **El token expuesto se rotó** (`scripts/rotate-valkey-token.sh` + job
  `rotate:valkey-dev`).
- **Todo el logging `INFO` de `mobeats_kb.*` se descartaba en silencio, en la API y en el worker**
  (`I-LOG-1`, `83bc7cb`). Ningún proceso configuraba un handler: un `logger.info(...)` no tenía
  handler propio, propagaba al raíz, el raíz tampoco tenía, y caía en `logging.lastResort` — **que
  sólo emite WARNING o superior**. El log de rama del tokenizer (`RESIL-005`), agregado justamente
  para hacer observable un fallback silencioso a la red, nunca se imprimía.
  [`api/logging_config.py`](apps/backend/src/mobeats_kb/api/logging_config.py) agrega un
  `StreamHandler` al logger **raíz**, invocado desde los dos composition roots. Nunca llama
  `dictConfig`, para no pisar los handlers de namespace de `arq`/`uvicorn`.
  **Lección transferible: un test con `caplog` prueba que la llamada ocurre, nunca que el registro
  se emite** — `caplog` engancha su propio handler y puentea la configuración real del proceso.
- **Bytes `NUL` (U+0000) llegaban a la persistencia** (`I-NUL-1`) — saneados en un único choke point
  (tras `parser.parse()`, antes del guard de texto vacío), para que Postgres y OpenSearch reciban
  siempre el mismo texto por chunk. Sanear en cualquiera de los dos adapters quedaba descartado por
  corrección: la escritura a OpenSearch es best-effort y una divergencia ahí no fallaría el job ni
  dejaría rastro.
- **Un job cancelado por timeout quedaba "en cola" para siempre.** `arq` cancela la tarea con
  `asyncio.CancelledError`, que hereda de `BaseException`, así que el `except Exception` de
  `ingest.py` **nunca la veía** y no se escribía ningún estado. Un job cancelado a las 8h29m dejó su
  `Source` en `queued` de forma permanente, con silencio en las dos puntas. Rama dedicada
  `except asyncio.CancelledError` **arriba** de la genérica, con centinela `timeout_failed` y copy
  propia en el frontend.
- **Una subida que expiraba afirmaba que la fuente no se había creado.** El texto era idéntico al de un
  rechazo confirmado del servidor, cuando el objeto en S3, la fila en `sources` y el job encolado pueden
  existir igual. Ahora la copy dice que el resultado es desconocido y pide revisar la lista, y el listado
  se refresca ante un timeout. Los 426 tests verdes no podían detectarlo: un test **fijaba** el
  comportamiento equivocado, afirmando la copy genérica para un error sin `status`.
- **UUIDs no canónicos en el path del `DELETE` filtraban contenido recuperable.** Devolvían 204 sin purgar
  nada de OpenSearch, sobre una fila que el listado ya ocultaba. Ambas purgas se manejan ahora desde el id
  canónico de la fila, no desde el string del path.
- **El cap de subida no era exigible.** Con `File(...)` de FastAPI, Starlette ya había spooleado el cuerpo
  antes de que el handler pudiera medirlo. Reemplazado por una lectura acotada que corta en el límite.
- **El pre-chequeo de duplicados contra el cache del cliente bloqueaba el submit al servidor**
  (`18490f0`) — para un duplicado correctamente cacheado el bloqueo era **permanente**, no una
  degradación temporal.
- **Re-triage de los 14 findings informativos diferidos** (`b73eb03`) — verificados uno por uno
  contra el código actual: 11 vigentes, 1 ya resuelto, y 2 con las citas podridas. El de mayor peso
  (`R2-007`): la cita que respaldaba el invariante `I-DUP-3` apuntaba a un rango sin relación con
  `config`, y estaba podrida en 4 lugares incluido un spec **normativo**. La garantía se sostiene
  (`_LIST_SOURCES_SQL` selecciona `s.config->>'error'`, nunca el blob que guarda `api_key`); lo roto
  era el puntero. Ahora se cita el **símbolo**, no un rango de líneas.

### Deuda técnica / pendientes

Backlog abierto post-0.10.0 (algunas arrastradas de las *Known limitations* de B8). Sin orden de prioridad estricto.

**Fuentes**
- **Carrera TOCTOU en la detección de duplicados por nombre** (`source-duplicate-detection`) —
  el chequeo de `(project_id, name)` corre a nivel aplicación, sin constraint única en la base de
  datos (decisión deliberada de esta iteración). Dos creaciones concurrentes con el mismo nombre
  pueden pasar ambas el chequeo y coexistir como dos fuentes activas con el mismo nombre. La
  ventana es más ancha en el camino multipart (`POST .../sources/upload` — abarca toda la subida
  del archivo, I-DUP-2) que en el JSON (`POST .../sources` — chequeo y `INSERT` en la misma
  transacción). Limitación aceptada y documentada, no un defecto a resolver acá — probada
  directamente en `tests/integration/test_duplicate_name_race.py::test_concurrent_same_name_creates_can_both_succeed`.
- **Dos overwrites simultáneos del mismo `source_id` bloquean, no fallan** (`source-duplicate-detection`) —
  `repoint_manual_payload` (design.md D8) no tiene `lock_timeout`, a diferencia del `DELETE`
  (`source_repository.py`, `SET LOCAL lock_timeout` vía `Settings.delete_lock_timeout_ms`, CF-2).
  El segundo request de overwrite espera a que el primero commitee o haga rollback en vez de
  recibir un 409 por timeout. Riesgo de latencia aceptado y documentado, no de corrección — la
  UPDATE guardada (`WHERE ... AND deleted_at IS NULL AND source_type = 'manual'`) sigue siendo
  segura bajo esa espera.

**CI/CD**
- **Build siempre-on** — `build:api`/`build:frontend` rebuildean en cada push a `dev`, incluso commits de solo-docs. El filtro por `changes` quedó DIFERIDO: `rules:changes` es inconsistente en los merge commits de `dev` (ver `infra.yml`) → riesgo de deploy stale silencioso. El fix robusto depende del runner in-VPC (abajo).
- **Runner dedicado dentro de la VPC del EKS** — `deploy:dev` usa un túnel SSM best-effort (el jump host rota). Un runner in-VPC elimina el túnel y habilita cache de registry + build selectivo seguro.
- **Security scan** — sumar trivy sobre las imágenes ECR + `pip-audit` / `npm audit`, antes de prod.
- **Camino a prod sin cablear** — `qa-gate` y `deploy-prod` son placeholders; `build` no corre en `main` (no hay imágenes prod).

**RAG / recuperación y agregación**
- **El ranking es hoy la capa más débil de la plataforma — prioridad de backlog, no una nota al pie.** Una consulta que **no nombra su fuente** trae documentos que no vienen al caso: medido en la validación de CSV en `dev`, **9 de 10 fragmentos recuperados eran de fuentes irrelevantes**, con concordancia `0,50`. La respuesta salió bien igual, pero porque **un** fragmento se bastaba a sí mismo, no porque la búsqueda funcionara. La colisión es genuina, no espuria: la fuente XLSX hermana realmente contiene filas `Liquidación` y detalles `303 FACTURA` superpuestos. El relabel de `retrieval_agreement` hace este problema **más visible**, no menor.
- **El guard de agregación NO cubre preguntas de orden ni de extremo.** "El primer registro", "el más grande", "el último movimiento" necesitan **todas** las filas (o específicamente una) exactamente igual que un total, pero no son sumas, conteos ni promedios: el clasificador de intent las marca `query`, no `aggregate`, y el guard no las rechaza. Observado en `dev`: "el primer registro" devolvió "no hay información suficiente" a `0,50` — el dato estaba, el mecanismo no llegaba. El arreglo es plausiblemente chico (ampliar la definición de intent agregado) pero **tensiona con el desempate query-biased** que el guard usa deliberadamente para no sobre-rechazar; hay que medirlo contra la suite de near-miss antes de tocarlo.
- **Los agregados sobre fuentes NO tabulares quedan sin guardia**, por construcción — exposición registrada, no defecto. Un agregado sobre una transcripción o un `.docx` no se rechaza. **No retesteado en `dev`.**
- **El volumen real de preguntas de agregación sigue sin medir** (`NOT MEASURED`), y eso es el diseño: la telemetría `rag.intent` que este release emite es el instrumento que lo va a medir. Las cuatro opciones diferidas (traer todas las filas de una fuente acotada, precomputar agregados en ingesta, un camino de query estructurada, recalibrar la confianza por completitud) están gateadas a esa medición. Restricción conocida: no existe cap por fuente, un XLSX puede llegar legalmente a 220.000 filas / 80 MiB, y la fuente JSON de `dev` ya tiene 8.485 chunks.

**RAG / datos**
- **El techo de 300 MiB de XLSX es un ancla de política medida con `tracemalloc`, no un `VmHWM` de Linux al tope.** La medición real en `dev` (baseline 410,5 MiB, `peak_process` 481,2 MiB, 70,7 MiB sobre baseline, cero OOMKills) viene de un workbook **chico** — 216 chunks en 10,71 s. Un workbook cerca de los caps (~200.000 filas × 12 columnas) **nunca se midió en Linux**, así que el techo en sí **no está validado** contra el límite del pod. Los 70,7 MiB no deben leerse como evidencia de que el techo se sostiene. En CSV el techo es directamente **analítico**: no hubo test de presión de memoria.
- **Dos ítems de calidad de proyección en CSV/XLSX.** Una cabecera con una columna **sin nombre** (`...,Contrato,,Imp.Origen`) se etiqueta por letra de columna y produce `L: ARS` — honesto pero inútil para recuperación. Y una celda vacía se **omite** en vez de renderizarse como ausencia explícita (decisión D-P6, tomada **sin confirmación del usuario**), lo que es discutible para datos contables donde "Debe: 0" y "Debe ausente" no significan lo mismo.
- **Connector de Google Drive** — la ingesta en AWS fue por script batch; falta el connector automático.
- **OCR de PDFs escaneados** — los PDFs sin capa de texto no se parsean. PPTX y OCR quedan **pospuestos por decisión explícita**, no abandonados.
- **Rotar el secret master de RDS**.
- **Validar calidad de Haiku en español** — el `generator` corre en Haiku 4.5; validar con más queries del corpus antes de darlo definitivo (revertir = `bedrockFastModelId`).

**Auth / seguridad**
- **Relevamiento de roles finos** — Tekiio accede con `viewer` genérico; definir qué personas necesitan `analyst`/`qa`/etc. (el RBAC ya soporta los 5 roles; solo se actualiza `roles_json`).
- **WAF para prod** — se sacó el filtro de IP del ALB (Cognito es el gate); sumar WAF como control de red flexible en prod.
- **MFA en Cognito** — el pool lo soporta; evaluar activarlo para prod.
- **Silent renew degradado con Cognito** — `prompt=none` no refresca transparente; al expirar el token el usuario re-loguea.

**Frontend / UX**
- **Grounding-scope (Phase 4) — DIFERIDO, no empezado.** Ojo con la redacción anterior de este ítem: decía que los checkboxes y el hover-excerpt "son de UI" y faltaba cablearlos, lo que sugiere que la interfaz existe y está desconectada. **No es así**: la afordancia nunca se construyó. `DocumentsSidebar` es read-only y lo declara en su docstring, hay un test que asserta que NO se renderizan checkboxes (`test_no_grounding_checkboxes_rendered`), y `lib/citations.ts` deriva los títulos del basename de la URL sin leer nunca `excerpt`/`page`. O sea que nadie ve una opción que no funcione. Construirlo es un feature de punta a punta y una decisión de producto, no un cableado pendiente: (a) afordancia de selección en el panel de Fuentes; (b) filtrado por documento en el retrieval — hoy `RetrievalPort.semantic_search(query_vector, project_id, top_k)` no acepta filtro por fuente, así que cambia el puerto, el adapter pgvector y el schema de `POST /query`; (c) servir el excerpt real del chunk para el hover.

**Observabilidad**
- **Observabilidad OFF en dev** — la imagen del OTel collector migró a GHCR (`ErrImagePull` en Docker Hub) y no hay backend OTLP; reactivar con la imagen de GHCR + endpoint OTLP externo.
- **Desviación de toggles de B7 sin resolver** — el requisito `doble-toggle-por-perfil-correcto` ([`openspec/specs/signoz-helm-deploy/spec.md`](openspec/specs/signoz-helm-deploy/spec.md), nota `DESVIACIÓN CONOCIDA`) manda `observability.enabled: true` / `otelCollector.enabled: true`, y `charts/mobeats-kb/values-local.yaml:326,333` tienen `false`. **No fue descuido**: el comentario del propio archivo explica que con `observability.enabled: true` y sin Service del collector, el exporter OTLP de la api reintenta y degrada a CrashLoop. Los otros dos perfiles sí satisfacen la tabla. Decisión pendiente: enmendar el requisito para registrar la excepción del perfil demo, o restaurar el values.

**Tests / calidad**
- **CSV se entregó con UNA sola lente de review, no con el 4R completo** — excepción de tier registrada, bajo la directiva vigente de velocidad sobre profundidad. Las reglas del repo escalan a 4R cualquier cambio de más de 400 líneas de producción, y CSV terminó en ~851. Corrió **sólo `review-risk`**; **fiabilidad, resiliencia y legibilidad nunca se barrieron**. Vale notar que esa única lente encontró **dos CRITICAL**, ambos confirmados por ejecución directa: `charge_output` cobraba bytes UTF-8 mientras CPython retiene `str` en UCS-4 ante cualquier carácter astral (4,00x medido — un cap de 36 MiB permitía ~144 MiB residentes), y el vector DoS de `csv.Sniffer`. Que una sola lente rindiera eso es exactamente el argumento para que las otras tres se corran.
- **2 tests de `ChatPanel` en cuarentena (`it.skip`)** — el mock da `isSuccess`+`data` pero el panel renderiza la respuesta desde el historial de mensajes (al enviar), no del data; reescribir simulando el submit. El componente funciona en prod.
- **Flake de vitest en Windows — NO REPRODUCIBLE (investigado 2026-07-28).** El ítem decía que `ChatComposer`/`ChatPanel`/`CreateSourceForm` daban timeouts intermitentes con el pool default y que había que fijar `--pool=threads` en la config. **No se pudo reproducir**: 11 corridas verdes seguidas con el pool default (3 sobre los archivos señalados en aislamiento + 8 de suite completa), 294 passed / 2 skipped en todas. Descartadas las explicaciones fáciles: vitest **nunca se actualizó** (4.1.8 desde el scaffold, o sea el flake se observó con esta misma versión), y los 2 tests de `ChatPanel` en cuarentena lo están por otro motivo documentado (el mock del `isSuccess`), no por flakiness. Tampoco se cambió el pool a `threads`: medido, no es materialmente más rápido (35.0 s vs 33.3 s de promedio, con una varianza intra-pool de hasta 10.4 s que se come la diferencia), y `forks` es el default de vitest por aislamiento — apartarse sin evidencia sería cargo cult. **Dato relevante para quien lo retome**: el workaround `--pool=threads` NO está escrito en ninguna parte del repo, y CI corre `npm test` → `vitest run` con el pool DEFAULT, siempre en verde. O sea que el pipeline nunca usó la mitigación y aun así no falla, lo que apunta a que era una condición local de la máquina Windows y no un problema del suite. Si reaparece: capturar el log del timeout ANTES de cambiar config, y anotar la carga de la máquina.

## [0.11.0] - 2026-07-29

Release de **confiabilidad**: se cierra el falso verde de CI (la integración ahora se
ejercita de verdad, con gate que lo hace irreversible), se destraba el **retrieval
híbrido en AWS** —que venía degradado a semantic-only en silencio desde B8— y se suma
**logout server-side** con revocación inmediata de JTI.

### Added

- **Gate de cobertura de integración** — el suite de integración ya no puede saltarse en
  silencio. `tests/support/integration_gate.py` + hooks en `conftest.py` imprimen **siempre**
  un resumen cuando hay tests de integración skipeados, y con `KB_REQUIRE_INTEGRATION=1`
  cualquier skip falla la sesión. Arranca **apagado**: sin la variable, el resultado del
  pipeline no cambia (solo se suma la línea de aviso al log). Dos exenciones explícitas:
  `requires_docker_cluster` (tests que necesitan un **cluster** Postgres dedicado, no solo
  una base — los roles son cluster-wide) y los skips declarados por el autor
  (`@pytest.mark.skip`/`skipif`), que son exclusiones deliberadas y no fallas de entorno.

- **La cobertura de integración ahora se ejercita de verdad en CI, y no puede volver a
  saltarse en silencio** — `test:backend` levanta Postgres (pgvector), Valkey, MinIO y
  OpenSearch como `services:` del job, y `KB_REQUIRE_INTEGRATION=1` hace que un skip por
  falta de infraestructura FALLE el job. Antes las ~23 suites de integración se colectaban,
  se skipeaban una por una y `pytest` salía 0: el pipeline daba verde sin haber ejercitado
  RLS multi-tenant, pgvector, la cola ARQ ni la blacklist de JWT. Verificado en dev: 998
  tests, los 2 únicos skips restantes son exenciones explícitas.
- **`scripts/validate-ci-yaml.py` (+ `task ci:validate`)** — valida el contrato de GitLab CI
  antes del push: que cada item de `script` sea un string, y que los nombres de variables de
  job sean identificadores exportables por bash. Corre LOCAL por necesidad: cuando un archivo
  de pipeline es inválido GitLab no ejecuta NINGÚN job, así que un job de CI que lo validara
  nunca llegaría a correr. Las dos clases de error que cubre ya rompieron el pipeline una vez
  cada una.

- **Logout server-side: revocación inmediata del JTI** — nuevo `POST /auth/logout` que revoca
  el token con el que se llama. Antes el logout era 100% client-side: se borraba la sesión OIDC
  del navegador pero el access token seguía VÁLIDO hasta expirar, así que quien lo hubiera
  capturado podía seguir usándolo. Toda la infraestructura de revocación ya existía sin usar
  (`BlacklistPort`, `ValkeyBlacklistAdapter` con TTL = exp - now, `AuthPort.revoke`, y la
  consulta fail-closed de `is_revoked` en cada request): faltaba únicamente la ruta HTTP, así
  que `revoke` era código muerto. El frontend ahora la llama desde `logout()`, **best-effort**:
  si el backend falla el logout local sucede igual, porque abortarlo dejaría al usuario
  atrapado con la sesión abierta — peor que el comportamiento anterior. Revoca el `jti` de los
  claims YA verificados (nunca uno del body) y no tiene gate de RBAC, porque cerrar tu propia
  sesión no es una acción privilegiada y gatearla dejaría sin salida al rol `viewer`, que es
  con el que accede Tekiio.

### Changed

- **Los servicios de infraestructura de los tests son dual-mode: testcontainer o servicio
  externo** — `tests/support/{postgres,valkey,s3,opensearch}_endpoint.py` unifican fixtures que
  estaban duplicadas en 14 módulos. En local siguen usando testcontainers; con
  `KB_TEST_*_HOST` se conectan a servicios provistos, que es lo que permite correr integración
  en un runner sin daemon Docker. Cada uno trae un guard **fail-closed** para que una variable
  mal apuntada a una instancia real se detenga en vez de destruir datos: Valkey se niega a
  `FLUSHDB` una base con keys, MinIO a usar un bucket con objetos (y sólo borra el bucket si lo
  creó él), y OpenSearch a tocar un cluster que ya tenga índices bajo `mobeats-kb-chunks*` —
  que es el nombre de índice de PRODUCCIÓN. NOTA sobre el runner: medido con un job probe, es
  **docker+machine PRIVILEGIADO con `network_mode = "host"`**, no Kubernetes executor como dice
  ADR-010. O sea `docker:dind` era técnicamente viable; se eligió igual el camino de servicios
  externos porque no depende de privilegios (revocables), evita Docker anidado y evita la
  fricción de testcontainers+Ryuk dentro de dind. **ADR-010 quedó desactualizado y conviene
  corregirlo.**
- **Fixtures Postgres dual-mode: testcontainer o servicio externo** —
  `tests/support/postgres_endpoint.py` unifica las fixtures que estaban duplicadas en 12
  módulos de integración. En local siguen usando testcontainers; con `KB_TEST_POSTGRES_HOST`
  se conectan a un Postgres ya provisto (un `services:` de CI), provisionando **una base
  throwaway por fixture** para preservar el aislamiento que daba un contenedor por módulo.
  Es seguro porque la migración RLS crea el rol `mobeats_app` de forma idempotente. Colapsa
  además el armado de URL, el subprocess de `alembic upgrade head` y el retry de conexión
  (los tres estaban copiados en ~10 archivos). Modo externo ~2.4x más rápido: no arranca un
  contenedor por módulo.

- **Los fakes de `LLMPort` HEREDAN del puerto en vez de duck-typearlo** — los 5 fakes del
  suite (`_FakeLLM` de conftest, `_FakeLLM` de test_query_endpoint, `_FakeLLMValidate`,
  `_FakeLLMAdapter`, `_FakeLLMAdapterB3`) ahora extienden `LLMPort`. Mientras eran
  duck-typed, cada método nuevo del puerto podía driftear en silencio en cualquiera de
  ellos — y así fue: cuando el puerto ganó `generate_with_usage`, faltó en 3 fakes y dejó
  7 tests de integración rotos que nadie vio porque la integración no corría en CI.
  Heredando, Python exige los métodos abstractos al instanciar y los concretos llegan
  gratis, así que los overrides redundantes de `generate_with_usage` se borraron. El bug
  deja de ser posible en vez de depender de un test que haya que acordarse de correr.
  GOTCHA al migrar: el default del puerto llama `generate(system, messages, max_tokens,
  temperature)` **posicionalmente**, así que hubo que corregir las firmas `(self, system,
  messages, **kwargs)` que de otro modo explotaban con `TypeError`.

### Fixed

- **Login en bucle infinito sin ningún mensaje de error** — un usuario provisionado sin los
  custom attributes en el IdP (`custom:org_id` / `custom:project_ids`) quedaba rebotando entre
  `/login` y `/auth/callback` para siempre, con la pantalla de login en blanco y la consola
  vacía. Tres fallas mudas encadenadas: `authStore.setSession()` descartaba el token con un
  `clear()` que no devolvía ni logueaba nada; `handleCallback()` navegaba a `/chat` **igual**,
  aunque el store hubiera quedado `anon`, y ahí el `AuthGuard` lo pateaba de vuelta a `/login`
  (el IdP seguía con sesión válida, así que el siguiente intento volvía al callback). Ahora
  `setSession` devuelve el motivo (`missing_claims` con los claims faltantes / `expired` /
  `malformed_token`), `handleCallback` sólo va a `/chat` cuando la sesión quedó realmente
  autenticada y si no redirige con `?error=<código>` + un `console.error` que nombra los claims
  ausentes, y la página de login muestra el mensaje correspondiente — `no_access` (falta
  provisioning: el usuario no puede hacer nada, tiene que verlo un operador) se distingue de
  `invalid_token` y de `callback_failed` (falló el intercambio del code). `silentRenew` tenía el
  mismo agujero: podía resolver bien y recibir un token que el store rechazaba, dejando al
  usuario en una página protegida con el store en `anon`; ahora también redirige con el motivo.
  Del review salieron dos endurecimientos más: un claim **presente pero vacío** (`org_id: ""`,
  `project_ids: []`) se rechaza igual que uno ausente — antes llegaba a `authed` con scope vacío y
  el usuario entraba sin ver nada, porque la RLS lo dejaba afuera de todas las filas —, y el guard
  de códigos de error usa `Object.hasOwn` en vez de `in`, que recorría la cadena de prototipos y
  dejaba pasar `?error=constructor` resolviendo a una función en lugar de a un mensaje.
- **Runbook de alta de usuarios: comandos que no corrían y tenant equivocado** — los comandos
  manuales de `docs/setup/auth-access.md` (§4 Opción B y §5) usaban la sintaxis shorthand
  `Name=…,Value=…` para `custom:roles_json`, que el AWS CLI **no puede parsear** cuando el valor
  es JSON: fallaban con `Expected: '=', received: '"'`. Peor, la doc daba como tenant de dev los
  UUIDs del seed job (`…a1` / `…b1`) mientras que `provision_cognito_users.sh` usa el tenant real
  de Tekiio (`455de1e7…` / `0a258514…`), que es donde están ingestados los docs — seguir la doc a
  mano daba un usuario que loguea bien y no ve nada, porque la RLS lo deja afuera. Ahora los
  comandos pasan `--user-attributes` como lista JSON (verificado: la forma vieja muere en el
  parseo, la nueva llega hasta la validación de credenciales) y la tabla de tenants dice cuál usar
  para usuarios reales.
- **`generate_with_usage` faltante en 3 fakes de LLM** — el nodo `generator` migró a
  `LLMPort.generate_with_usage` (B8-usage), pero los fakes del suite son duck-typed y **no
  heredan** la implementación default del puerto. 7 tests de integración de `/query` fallaban
  con `AttributeError`, sin que nadie lo viera porque el suite nunca corrió en CI. Corregidos
  `_FakeLLM` (conftest), `_FakeLLM` de `test_query_endpoint` (clase **local** que tapaba a la
  compartida) y `_FakeLLMValidate`. Se agrega un guard que deriva la superficie de `LLMPort`
  con `inspect`, para que el próximo método del puerto falle en un unit test rápido en vez de
  romper en silencio un test de integración.
- **URL con base hardcodeada en `test_vector_persistence`** — armaba la URL de conexión con
  `_DB_NAME` en lugar de la base real, así que contra un Postgres externo apuntaba a una base
  inexistente y el assert de RLS fallaba con *"database does not exist"* en vez de la
  violación de política. Ahora deriva la base de la conexión viva.

- **Retrieval híbrido caía a semantic-only en AWS por firmar un header hop-by-hop** — el
  dominio OpenSearch managed devolvía `403 The request signature we calculated does not
  match`, el `retriever` atrapaba la excepción y seguía con semantic-only, así que el RAG
  perdía el aporte de BM25 **sin ningún síntoma visible** (y con OTel apagado en dev, el
  atributo `rag.lexical_degraded` tampoco se veía). Cadena de causa, verificada leyendo el
  código de las libs instaladas: `opensearchpy/_async/http_aiohttp.py` hace
  `headers.setdefault("connection", "keep-alive")`; esos headers se le pasan tal cual al
  signer; botocore **no** excluye `connection` al firmar (su `SIGNED_HEADERS_BLACKLIST` es
  solo `expect`/`transfer-encoding`/`user-agent`/`x-amzn-trace-id`); y aiohttp manda
  `Connection: close` en el cable. Se firmaba un valor y se enviaba otro. El fix envuelve el
  signer para excluir los headers hop-by-hop (RFC 9110 §7.6.1), que no deben firmarse: no
  describen el mensaje de punta a punta y cualquier proxy puede reescribirlos. Verificado
  con el signer REAL de botocore: sin el fix, `SignedHeaders` es
  `connection;content-type;host;x-amz-content-sha256;x-amz-date;x-amz-security-token` —
  idéntico al que AWS reportó en el 403 de dev — y con el fix `connection` desaparece
  mientras `content-type` se sigue firmando.

## [0.10.0] - 2026-07-02

Restyle **Tekiio** del frontend (sources-first + branding), indicador de usuario y logout, email
de invitación de Cognito branded, script de provisioning de usuarios, **LLM por-nodo** (Haiku en el
hot path, Sonnet como safety-net), docs de arquitectura AWS y endurecimiento del CI (frontend en el
pipeline). Todo sobre el deploy de B8 (EKS privado, embeddings por Bedrock).

### Added

- **Restyle Tekiio del frontend — sources-first (P1/P2/P3)** — tokens de marca navy/teal/naranja en
  `globals.css` + `tailwind.config.ts`, tipografías vía `next/font` (Familjen Grotesk + Inter),
  app-shell navy con nav + wordmark **TEKIIO** y branding en el home (reemplaza "Mobeats"). Layout
  **two-pane** en `/chat` (chat + panel de Fuentes con search/filtro/contexto) + follow-up chips.
  Migración a primitivos **shadcn** (badge/skeleton/etc). Purga de blue/indigo → tokens semánticos.
- **Citas `[n]` inline + cards de fuentes** — chips teal `[n]` dentro de la respuesta (markdown),
  cards de fuentes numeradas agrupadas/dedupeadas por documento, pill "Fundamentado en N fuentes" y
  estado "sin contexto" cuando no hay grounding.
- **Panel de Documentos + `GET /projects/{id}/sources`** — endpoint read-only que lista las fuentes
  embebidas del tenant (con `chunk_count`, gateado por RLS + `require READ`) y panel de Documentos en
  `/sources` (hook `useSources`).
- **Indicador de usuario logueado + logout** — el header muestra el usuario (email/nombre del claim)
  y dispara el logout OIDC contra Cognito.
- **Email de invitación de Cognito branded (Tekiio)** — `AdminCreateUser` con subject
  "RAG Tekiio - Nuevo usuario" y body HTML con link a la plataforma
  (`admin_create_user_config.invite_message_template` en Terraform). Update **in-place** del pool.
- **Script de alta de usuarios en Cognito** — `scripts/provision_cognito_users.sh`: provisioning
  idempotente con `custom:org_id`/`custom:project_ids`/`custom:roles_json` (defaults = tenant real
  Tekiio dev) + doc de auth/roles/acceso.
- **Frontend en el CI** — `lint:frontend` (ESLint + `tsc --noEmit`) y `test:frontend` (vitest) en el
  pipeline (`node:20-bookworm-slim`, cache de npm por `package-lock.json`, `rules:changes` de
  `apps/frontend/**`). Cierra el gap: los tests del frontend (oidc, badge de tokens, RBAC) entran a CI.
- **Docs de arquitectura AWS (B8)** — diagrama + servicios + costos reales de dev, vista HTML
  interactiva (`docs/interactives/`), topología SVG con columna de prod + alertas de costo (AWS
  Budgets) y cotización de prod actualizada a v2.0.0.
- **Scripts de ops desde CloudShell** — `scale-worker.sh` (túnel SSM + escalar worker) y
  `kubectl-dev.sh` (túnel SSM efímero + passthrough de `kubectl`) para operar el EKS privado sin
  bastion. `.gitattributes` fuerza LF en `*.sh` (evita que el CRLF de Windows rompa los scripts en Linux).

### Changed

- **LLM por-nodo en Bedrock (Haiku en el hot path)** — `query_analyzer` + `generator` corren en
  **Haiku 4.5** (`bedrockFastModelId`, id versionado y verificado en Bedrock); el `validator` se
  mantiene en **Sonnet 4.6** (safety-net estricto). ~3x más barato en el camino caliente
  (~US$0.006/query) sin debilitar la validación. Revertir = quitar `bedrockFastModelId`.
- **ALB sin filtro de IP** — se removió el filtro de IP del ALB; **Cognito (OIDC) es el gate** de
  acceso, habilitando el acceso distribuido de Tekiio. (WAF queda como deuda para prod.)
- **CI más estable y rápido** — `kubectl` pineado al minor del cluster (`stable-1.34.txt`, respeta la
  skew policy ±1) en `addons:preflight` y `deploy:dev`; cache de `uv` compartido (por `uv.lock`) en
  `lint:backend`/`test:backend` (evita re-bajar ~170 paquetes por corrida); `lint`/`test` corren
  siempre en `dev`/`main` (el `rules:changes` era flaky en los merge commits).

### Fixed

- **Cognito exige `sms_message` en `invite_message_template`** — aunque la entrega sea EMAIL, la API
  valida `sms_message` (len>=6, con `{username}`+`{####}`); sin él, el apply fallaba con
  `InvalidParameterException`. Agregado (no se usa en la práctica; satisface la validación).
- **`provision_cognito_users.sh`: atributos con JSON** — el shorthand `Name=X,Value={JSON}` rompía con
  el valor JSON de `custom:roles_json` (`ParamValidation`); se construyen los `--user-attributes` con `jq`.
- **Regresión de markdown en las respuestas** — la inyección de chips `[n]` había quitado
  `react-markdown` (las respuestas salían como texto plano); restaurado el render markdown
  (`react-markdown` + `remark-gfm`) manteniendo las citas inline, **sin `rehype-raw`** (XSS-safe).
- **Fake LLM adapters sin `generate_with_usage`** — los tests de integración fallaban porque los
  fakes no exponían `generate_with_usage`; agregado para alinear con el puerto real.
- **Fixtures de tests del frontend desactualizados** — emitían el claim viejo `roles` (objeto); el
  frontend (`authStore.setSession`) parsea `roles_json` (string JSON) desde el cambio de auth → 8
  tests (useCan × 7 + authStore × 1) quedaban rojos. Actualizados a `roles_json`.
- **Deuda de lint pre-existente (ruff/mypy)** — resuelta para dejar `lint:backend` verde.

## [0.9.0] - 2026-06-30

Despliegue en AWS (**Bloque 8**). El RAG completo corre en **Amazon EKS** (`dev`, cuenta 828876761290,
`us-east-1`) sobre servicios **managed** (RDS Postgres+pgvector, ElastiCache Valkey, OpenSearch, S3, Amazon
Bedrock, Cognito) y un **frontend público con HTTPS + login Cognito + filtro por IP + DNS**. El despliegue es
**CI-driven end-to-end**: imágenes a ECR con BuildKit/OIDC, `plan`/`apply` de Terraform por OIDC, y
`deploy:dev` (Helm) atravesando el endpoint **privado** del EKS por un **túnel SSM** desde el runner (sin
bastion, sin exponer el API server). El RAG en AWS deja de depender de Ollama self-hosted: los embeddings van
por **Cohere Embed Multilingual v3** en Bedrock a demanda, detrás del mismo `EmbeddingPort` (segundo adaptador
+ switch por provider — demostración del patrón hexagonal), sin tocar el dominio ni el índice `pgvector(1024)`.
Verificado con Strict TDD; **demo end-to-end OK** (login → chat citado con badge de tokens/costo → logout).

### Added

- **`BedrockEmbeddingAdapter` (B8)** — adaptador AWS-native de `EmbeddingPort` (sibling de
  `OllamaEmbeddingAdapter`): Cohere Embed Multilingual v3 en Amazon Bedrock vía `boto3` `bedrock-runtime`
  `invoke_model` envuelto en `asyncio.to_thread` (boto3 es síncrono; NO usa `AsyncAnthropicBedrock`, que es
  Claude-specific). Cliente boto3 lazy + inyectable; `input_type` inferido del método (`embed`→`search_query`,
  `embed_batch`→`search_document`); guard defensivo de **1024 dims** (= bge-m3 → no toca `pgvector(1024)`);
  errores botocore mapeados a la jerarquía `EmbeddingAdapterError` (no se filtra al dominio). Auth por la AWS
  credential chain (IRSA), sin API key. 12 tests con boto3 mockeado (no toca AWS).
- **Switch `EMBEDDING_PROVIDER` (B8)** — `get_embedding_adapter()` (query) y `_worker_startup` (ingesta,
  import lazy de boto3) branchean por `embedding_provider` (`ollama` default | `bedrock`); settings nuevas
  `embedding_provider` / `bedrock_embedding_model`. Default `ollama` → local/dev 100% backward-compatible. El
  guardrail AST de `boto3` se amplía a `infrastructure/adapters/embedding/`.
- **Tags de Kubernetes en subnets vía `aws_ec2_tag` (B8)** — `infra/terraform/network-tags.tf`:
  `kubernetes.io/role/elb=1` (públicas), `internal-elb=1` (privadas) y `cluster/<name>=shared` (todas), para
  el auto-discovery del AWS Load Balancer Controller. Usa `aws_ec2_tag` (no `aws_subnet`) porque la red es
  read-only del stack `vpcs` de Tekiio — taggea sin tomar ownership del recurso.
- **Change openspec `bloque-8-deploy-aws` (B8)** — proposal + design (ADRs, con el **supersede a B4**:
  de "swap solo por Helm values" a "segundo adaptador + switch por provider") + specs
  (`bedrock-embedding-adapter`, `embedding-provider-switch`) + tasks.
- **Build de imágenes a ECR con BuildKit (Fase B, B8)** — `build:api` (automático en push a `dev`) y
  `build:frontend` (manual) en GitLab CI con **BuildKit rootless** (`moby/buildkit:rootless`,
  `--oci-worker-no-process-sandbox`, sin Docker privilegiado; kaniko fue archivado en jun-2025) + push a
  ECR autenticado por **OIDC** (web identity, sin claves) + el ECR credential helper de AWS. `build:api`
  **validado en el CI** (imagen `mobeats-kb-dev/api` pusheada a ECR). `build:frontend` pasa los `NEXT_PUBLIC_*`
  como build-args (OIDC de Cognito ya cableado; `API_URL`/`REDIRECT_URI` esperan el dominio de dev, con un
  guard que falla claro si faltan — Next.js los embebe en build-time).
- **Add-ons del cluster por IRSA (Fase C, B8)** — **AWS Load Balancer Controller** (provisiona los ALB de los
  Ingress) y **EBS CSI driver** (volúmenes EBS), instalados por Helm con **IRSA** (roles `terraform` dedicados,
  `use_name_prefix=false` → nombre exacto para anotar el SA, sin claves estáticas). **SSM** habilitado en el
  node group de la app → acceso al endpoint **privado** del EKS sin bastion (base del túnel del CI). Jobs CI
  `addons:preflight` (valida `kubectl` contra el cluster privado) y `addons:runner-netinfo` (diagnostica la red
  del runner). Values + runbook de los 3 add-ons.
- **Migración de datos + secrets gestionados (Fase D, B8)** — **External Secrets Operator** sincroniza AWS
  Secrets Manager → K8s Secrets (postgres/valkey/app), sin secretos en el chart. **Job de migración Alembic**
  (con `alembic.ini` en la imagen del api) corre las migraciones contra RDS antes del rollout. Node group a
  **Graviton arm64** (`m7g`) — alinea la arquitectura con las imágenes buildeadas en el runner arm64.
- **Chart listo para AWS (Fase E, B8)** — `values-dev.yaml`: SA del backend con **IRSA** (Bedrock/S3/OpenSearch
  sin claves), env vars de Bedrock/OpenSearch, in-cluster deps OFF (managed services) y `frontend` toggle.
  `ExternalSecret` `app-secret` para los secretos de la app + runbook de preparación en CloudShell.
- **Auth real con Cognito (Fase F, B8)** — **Cognito** como IdP en AWS (reemplaza Keycloak): **Pre-Token-
  Generation Lambda (V2_0)** inyecta los custom claims (`org_id`, `project_ids`, `roles_json`) en el ID token;
  el backend valida el **ID token** (no el access token — el `aud` + los custom claims SOLO viven ahí) y acepta
  `at_hash` (`verify_at_hash=False`, Cognito lo incluye). Logout por el **hosted UI de Cognito** (`/logout`)
  porque Cognito no expone `end_session_endpoint` (gateado por `NEXT_PUBLIC_COGNITO_DOMAIN` → fallback a
  `signoutRedirect` en local/Keycloak). Seed Job org+project para las FK de `sources`/`chunks`.
- **Frontend público con HTTPS + DNS (Fase F, B8)** — frontend deployado en el cluster, servido por un **ALB
  compartido** (`IngressGroup` vía `alb.ingress.kubernetes.io/group.name`) con **host-based routing**:
  `rag-kb-dev.tekiio.mobeats.io` (frontend) y `api-rag-kb-dev.tekiio.mobeats.io` (api) en un único ALB. **Cert
  ACM wildcard** `*.tekiio.mobeats.io` **auto-validado por Route53** (DNS validation, bloquea hasta `ISSUED`);
  redirect 80→443 (`ssl-redirect`) y **filtro por IP** (`inbound-cidrs`). DNS por registros **ALIAS A** en
  Route53 → ALB. Terraform: `data` de la hosted zone, cert + validación, callbacks/logout HTTPS de Cognito.
- **Deploy CI-driven por túnel SSM (B8)** — `deploy:dev` (Helm, manual) corre desde el runner contra el endpoint
  **privado** del EKS abriendo un **port-forward SSM** (`AWS-StartPortForwardingSessionToRemoteHost`) a través
  de un **jump host** del cluster (descubierto por tag `eks:cluster-name` + `SSM Online`) → `localhost:6443`.
  `helm upgrade --install --atomic` con rollout de api/worker/frontend. Auth OIDC (sin claves); imágenes
  verificadas en ECR antes del deploy.
- **Tokens usados + costo de generación en el chat (B8)** — `LLMResult` (texto + modelo + `input_tokens`/
  `output_tokens`) en `LLMPort`; `generate_with_usage` en `BedrockAdapter` (lee `resp.usage`, fuente única);
  servicio `pricing.estimate_generation_cost_usd` (rates por modelo: `claude-sonnet-4-6` $3/$15 por 1M). El
  `usage` se propaga por el `RAGState` → `QueryResponse` → **badge** inline en el frontend
  (`N tokens (entrada · salida) · ~US$ · modelo`). Solo generación (no embeddings).

### Changed

- **CI de Terraform sin `-upgrade` (B8)** — los 3 `init` de `.gitlab/ci/infra.yml` (validate/plan/apply)
  usan el lock fijo en vez de re-resolver la última versión en cada corrida → builds reproducibles.
- **Docs alineados (B8)** — runbook, plan de deploy, `estado-actual.md` y los READMEs de `infra/terraform/`
  reflejan embeddings por Bedrock + node group Ollama eliminado.
- **Tracking openspec reconciliado** — `bloque-3-api-ingesta` y `bloque-4-embeddings`: tasks marcadas como
  hechas (releases `v0.4.0`/`v0.5.0`), que estaban sin marcar pese al código en `main`.
- **Despliegue CI-driven sobre EKS privado (B8)** — el endpoint del API server queda **privado** (sin acceso
  público); `plan`/`apply` (Terraform) y `deploy:dev` (Helm) corren por OIDC desde el CI, el deploy a través del
  túnel SSM. No hay `kubectl` manual contra el cluster en el flujo normal.
- **OpenSearch best-effort en AWS (B8)** — ingesta y query **degradan a semantic-only** (pgvector) si OpenSearch
  no responde, en vez de romper el pipeline. El retrieval híbrido (BM25 + SigV4) queda como deuda (ver abajo).

### Removed

- **Node group Ollama del EKS (B8)** — con embeddings por Bedrock no se necesita Ollama self-hosted en AWS;
  se elimina el node group de `eks_managed_node_groups` (el `m6i.large` se termina → ahorro de cómputo en dev).
  Reversible vía git. El intento inicial de scaled-to-zero NO apagaba el nodo: el módulo `terraform-aws-modules/eks`
  ignora `scaling_config.desired_size` (`ignore_changes`, lo gestiona el autoscaler).

### Fixed

- **Lock drift de Terraform (B8)** — `.terraform.lock.hcl` fijado a `aws 6.52.0` con hashes
  **multi-plataforma** (incluido `linux_arm64`, el runner del CI). El lock estaba en `6.51.0` pero la config
  requiere `>= 6.52.0` (módulo eks v21.24), así que `terraform init` sin `-upgrade` fallaba con
  `control_plane_egress_mode is not expected` (el CI lo tapaba con `-upgrade`).
- **`exec format error` en AWS (Fase D, B8)** — el node group estaba en `x86_64` y las imágenes se buildean
  `arm64` en el runner Graviton; se pasó el node group a **Graviton arm64**.
- **URL de Alembic con passwords URL-encoded (Fase D, B8)** — se escapa `%` en la URL (el `ConfigParser` de
  `alembic.ini` interpola `%`), evitando que passwords con caracteres especiales rompan la migración.
- **Rol de app compatible con RDS (Fase D, B8)** — re-assert del rol `mobeats_app` gateado por superuser
  condicional (RDS no otorga `SUPERUSER`).
- **Valkey auth token URL-safe (Fase E, B8)** — token generado sin caracteres especiales (`special=false`) para
  que `REDIS_URL` no se corrompa al parsearse.
- **InvokeModel cross-region para inference profiles (Fase E, B8)** — la policy IAM del backend permite
  `bedrock:InvokeModel` sobre los `foundation-model` de las 3 regiones del inference profile `us.*`
  (`us-east-1`/`us-east-2`/`us-west-2`); sin esto Claude Sonnet 4.6 (perfil regional) daba `AccessDenied`.
- **Observabilidad apagada en `dev` (Fase E, B8)** — la imagen del OTel collector
  (`otel/opentelemetry-collector-contrib`) ya no está en Docker Hub (OTel migró a GHCR) → `ErrImagePull`; con
  `observability.enabled=false` el api pone `OTEL_ENABLED=false` (sin exportar, sin ruido) y el collector no se
  despliega. Reactivar en B9 con la imagen de GHCR + backend OTLP externo.
- **Chunks dentro del límite de Cohere/Bedrock (Fase F, B8)** — el chunking respeta el tope de **2048 chars** de
  `cohere.embed-multilingual-v3` en Bedrock (la ingesta de PDF/DOCX excedía y fallaba el embedding).
- **Ingesta resiliente a cortes del port-forward (Fase F, B8)** — `ingest_aws.py` reintenta para sobrevivir
  cortes del túnel durante la ingesta batch (Cognito + S3 real).
- **`deploy:dev` endurecido tras review adversarial (B8)** — `helm repo add` de los 5 subcharts (Helm los
  requiere aunque estén con `condition:false`), jump host filtrado por tag (no el primer SSM cualquiera),
  `session-manager-plugin` por `rpm --nodeps`, guard de `IMAGE_TAG`, verificación de imágenes en ECR,
  `--atomic`, `KUBECONFIG` aislado, `trap` que cierra la sesión SSM, e instalación de `tar`/`gzip`
  (`amazon/aws-cli` es slim y Helm viene `.tar.gz`).

### Known limitations / deuda (Bloque 8)

- **Retrieval híbrido OpenSearch (SigV4) deshabilitado en AWS** — corre **semantic-only** (pgvector); la
  autenticación SigV4 contra OpenSearch managed quedó best-effort. Re-habilitar BM25 + RRF en AWS es deuda.
- **Connector de Google Drive** — la ingesta en AWS fue por script batch (S3 real); el connector automático
  queda pendiente.
- **Secret master de RDS sin rotar** — rotación del secret master de RDS pendiente.
- **OCR de PDFs escaneados** — los PDFs sin capa de texto no se parsean (sin OCR).
- **Silent renew degradado con Cognito** — `prompt=none` no refresca de forma transparente; al expirar el token
  el usuario re-loguea (aceptable para dev).
- **`qa-gate` / `deploy-prod` placeholders** — el camino a prod (`main`) no está cableado.
- **Skew de versión de `kubectl`** — `deploy:dev` no pinea la versión de `kubectl` (warning de skew); pinear.
- **2 tests pre-existentes de `ChatPanel`** — fallan desde antes del feature de tokens (no introducidos por B8).

## [0.8.0] - 2026-06-11

Observabilidad distribuida (**Bloque 7**). Trazabilidad end-to-end del pipeline RAG sobre OpenTelemetry:
collector y SigNoz desplegados vía Helm con doble toggle, backend instrumentado con auto-instrumentación
FastAPI/SQLAlchemy/Redis/httpx, spans custom en `ClaudeAdapter` y en cada nodo del grafo LangGraph
(con `opentelemetry-api` inline como concern cross-cutting), y un test de pureza AST-walk que confina el
SDK pesado (`opentelemetry.sdk`/`exporter`) fuera de las capas puras. Verificado con Strict TDD;
`test_span_nesting` valida la traza distribuida anidada de punta a punta.

Entorno local end-to-end (**local-run / Path A**). Habilita correr el RAG completo en local (data-services en
Docker Desktop K8s + backend/worker como procesos locales) con un LLM real sin cuenta de Anthropic: nuevo
proveedor **Gemini en Vertex AI** y un adaptador **Ollama** local, ambos detrás de `LLMPort` (cero cambios en
dominio/RAG — demostración del patrón hexagonal). Incluye endurecimiento de los charts locales, robustez de la
ingesta en CPU y del manejo de errores upstream, y mejoras de UX del chat (historial, markdown, selector con nombre).

### Added

- **OTel Collector + SigNoz vía Helm (B7.1, ADR-035)** — doble toggle en el chart umbrella:
  `otelCollector.enabled` activa el collector liviano (`otel/opentelemetry-collector-contrib:0.115.0`,
  ~256Mi) — entra incluso en `values-local-minimal.yaml`; `signoz.enabled` activa el subchart SigNoz
  completo (`v0.127.1`, ClickHouse + query-service + frontend) solo en `values-local.yaml` (perfil full
  ≥16GB). Ambos OFF en `values-aws.yaml` (SigNoz Cloud/CloudWatch en B8) y en defaults (fail-safe). El
  config del collector declara la extensión `health_check` (:13133) — sin ella las probes fallan y el pod
  entra en CrashLoopBackOff.
- **`configure_otel` — bootstrap idempotente del backend (B7.2)** — función en
  `api/telemetry.py`; no-op cuando `OTEL_ENABLED=false` (cero overhead); idempotente (lock + flag);
  registra `TracerProvider` global + exportador OTLP gRPC (:4317) hacia el collector.
  Auto-instrumentación: FastAPI (`FastAPIInstrumentor`), SQLAlchemy (vía `sync_engine`, NO asyncpg —
  evita doble conteo), Redis, httpx, y aiohttp-client (captura OpenSearch — `AsyncOpenSearch` usa
  aiohttp por defecto). `OTEL_SERVICE_NAME` inline por workload
  (`mobeats-kb-api`/`-worker`/`-rag`); `service.version` reconciliado a `0.8.0` (única fuente:
  `mobeats_kb.__version__`).
- **Spans custom — `ClaudeAdapter` (B7.3a)** — span `llm.generate` con atributos
  `llm.model`, `llm.input_tokens`, `llm.output_tokens`, `llm.cache_read_input_tokens`,
  `llm.latency_ms` (latency seteada también en el path de error). `anthropic` sigue confinado a
  `infrastructure/adapters/llm/` (import-linter KEPT).
- **Spans custom — nodos RAG (B7.3b, AD-B7-1)** — span inline `rag.<nodo>` en los 5 nodos del grafo
  LangGraph (`query_analyzer`, `retriever`, `reranker`, `generator`, `validator`); cada nodo importa
  `from opentelemetry import trace` **directamente** — la API de OTel es un concern cross-cutting (no-op
  sin provider). Los spans auto (DB/httpx) anidan correctamente bajo el span del nodo vía propagación de
  contexto OTel a través del `asyncio.gather`.
- **Span raíz `rag.pipeline` (B7.3c)** — span padre creado en los routers `query.py` y `validate.py`
  alrededor de la ejecución del grafo; atributos `project.id`/`org.id` (de los Claims, nunca del body),
  `rag.retrieval_latency_ms`. Traza anidada verificada por
  `tests/unit/observability/test_span_nesting.py` (`InMemorySpanExporter` + `SimpleSpanProcessor`): un
  único `trace_id` + jerarquía `rag.pipeline → rag.<nodo> → llm.generate` con `parent_id` correcto.
- **Frontera de pureza OTel (B7.3d, AD-B7-3)** — `tests/unit/test_otel_purity.py`: AST-walk sobre
  `rag/`, `application/`, `ports/` y `domain/` que falla el gate si algún módulo importa
  `opentelemetry.sdk` o `opentelemetry.exporter` (permite `opentelemetry.trace`/`context`). Enforcement
  vía test custom porque import-linter no puede forbidear subpaquetes externos; import-linter queda SIN
  CAMBIOS (3 contratos KEPT). Ver ADR-036.
- **LLM multi-proveedor (local-run)** — `VertexGeminiAdapter` (SDK `google-genai`, Gemini vía Vertex AI con
  service account) y `OllamaLLMAdapter` (chat local) implementan `LLMPort`. Switch por `LLM_PROVIDER`
  (`claude` | `ollama` | `vertex_gemini`) en `get_llm_adapter`; el `input_schema` de las tools (JSON Schema)
  va verbatim a `FunctionDeclaration.parameters_json_schema`. SDK de Google confinado a infra (import-linter KEPT).
- **`GET /projects` (local-run)** — devuelve `id`+`name` de los proyectos del token (RLS por GUC) para poblar
  el selector del frontend con el nombre legible en vez del UUID.
- **UX del chat (frontend, local-run)** — historial de preguntas/respuestas en `ChatPanel`, render de
  **markdown** en las respuestas (viñetas/negritas/párrafos), botón "nuevo chat", selector de proyecto con
  nombre (`useProjects`) y auto-selección del primero. Auto-login de demo gateado por
  `NEXT_PUBLIC_DEV_AUTOLOGIN` (OFF por default — temporal, ver deuda).
- **Tooling local** — targets de Taskfile (`worker`, `seed:tenant`, `seed:source`, `pf:keycloak`, `pf:ollama`),
  scripts `seed_tenant.py`/`seed_source.py` y `docs/architecture/estado-actual.md`.

### Fixed

- **Ingesta en CPU sin timeouts (local-run)** — `embed_batch` divide en sub-lotes y el worker usa un timeout
  de embedding desacoplado (180s) + `max_jobs=1`, evitando que documentos grandes (50+ chunks) revienten el
  timeout por contención de CPU. `source_url` cae al `filename` cuando el config no lo trae.
- **Errores de IA visibles en el browser (local-run)** — handlers dedicados mapean `LLMError` /
  `EmbeddingAdapterError` a **503 con headers CORS** (corren en el `ExceptionMiddleware`, debajo del CORS
  middleware), en vez del catch-all `Exception` → 500 que sale SIN CORS y el browser reporta como un "CORS
  error" opaco.
- **Charts locales (local-run)** — `startupProbe` en Keycloak (evita CrashLoop en el primer boot), readiness
  del init de Ollama, `postInitSQL` de Postgres (rol/DB de Keycloak + SUPERUSER del owner para migraciones) y
  recursos en `values-local`.

### Known limitations / deuda

- **Auto-login de demo (local-run)** — el bypass de la pantalla de Keycloak (`NEXT_PUBLIC_DEV_AUTOLOGIN`)
  bakea credenciales throwaway en el bundle del cliente cuando está ON. Es solo para demo/local (OFF por
  default); revisar si se mantiene gateado o se remueve antes de cualquier despliegue no-local.

### Known limitations / deuda (Bloque 7)

- **`rag.faithfulness_score` null en runtime** — RAGAS es offline-only (`eval/ragas_eval.py`,
  `--llm-mock`); el atributo no se puede poblar en el path caliente sin una segunda llamada LLM
  (viola SLA P95 2000ms). Diferido a B8 con evaluación asíncrona fuera de banda.
- **B7.4 (OTel frontend) diferido** — instrumentación del SPA Next.js con `@opentelemetry/sdk-web`
  y propagación de `traceparent` header no implementada en este bloque.
- **B7.5 (dashboards + alertas P1/P2/P3) diferido** — los dashboards SigNoz (latencia P95,
  tasa de error, token usage) y las alertas por umbral quedan para B8 junto con la
  instrumentación del frontend.
- **Verificación runtime de SigNoz no cubierta por el gate automático** — confirmar que el
  receiver OTLP está activo y que los traces aparecen en la UI de SigNoz requiere un cluster
  vivo con port-forward (`task pf:signoz`); no es reproducible en CI sin un cluster real.
- **Deuda de lint pre-existente del backend (`CI lint:backend`) independiente de B7** — los
  errores de `ruff`/`mypy` arrastrados de bloques anteriores no son introducidos por B7 y se
  atacan por separado.

## [0.7.0] - 2026-06-08

Frontend SPA (**Bloque 6**). Interfaz de usuario completa sobre la base RAG de B5: autenticación OIDC PKCE sin client_secret, chat sobre `/query` con respuestas citadas y badge de confianza, gestión de fuentes, RBAC doble defensa (backend = autoridad; UI oculta controles por rol), CORS en el backend, i18n es/en, y suite E2E Playwright. Verificado con Strict TDD adaptado; cobertura Vitest ≥ 80% en `components/`, `lib/`, `stores/`; 13 escenarios Playwright verdes (prod build, sin Keycloak real).

### Added

- **Next.js 14 App Router (ADR-031)** — scaffold completo en `apps/frontend/`: TailwindCSS + utilidades estilo shadcn (`class-variance-authority`/`clsx`/`tailwind-merge`), atoms hand-rolled sin primitivos `@radix-ui/*` en el bundle (shadcn CLI inicializado via `components.json`), Zustand (`authStore`, `projectStore`), TanStack Query v5, Vitest + RTL (unit), Playwright (E2E), next-intl v4 (es/en). TypeScript `strict`. Producción via imagen Docker multi-stage standalone. Frontera arquitectónica: `lib/api/` único HTTP, `lib/auth/` único token, componentes puros verificados por ESLint `no-restricted-imports`.
- **OIDC PKCE + token en memoria (ADR-032)** — `lib/auth/oidc.ts` con `oidc-client-ts`: Authorization Code + PKCE, `userStore` + `stateStore` en `sessionStorage` (NUNCA `localStorage` — vector XSS). `authStore` guarda el token en Zustand memory; rehidratación síncrona al cargar el bundle + fallback `useEffect`. Silent renew proactivo ~60s antes del `exp`. `setSession` valida `exp` y rechaza tokens expirados. Tests E2E verifican `localStorage` vacío post-login y post-reload.
- **Chat sobre `/query` (B6.3)** — `ChatPanel` + `ChatComposer` + `MessageBubble` + `SourceCitation` + `ConfidenceBadge`. `useQueryKnowledge` (TanStack Query mutation, POST `/query`, `top_k: 10`). `ConfidenceBadge` mapea `confidence` float|null → verde ≥ 0.7, amarillo ≥ 0.4, rojo < 0.4, gris null. `ProjectSelector` poblado desde `claims.project_ids`.
- **Gestión de fuentes (B6.4)** — `CreateSourceForm` + `SourceTypeSelector` + `SourceConfigFields`. 5 tipos de source con config discriminada (google_drive, openproject, transcript, video, manual). `useCreateSource` (POST `/projects/{id}/sources`). Oculto para viewer vía `useCan('WRITE')`. Sin polling de `/jobs` (queued status renderizado estáticamente).
- **RBAC doble defensa (ADR-033)** — `useCan(action, projectId)` espeja `rbac.py` exactamente. `data-testid="add-source-btn"` + `data-testid="create-source-form"` invisibles para viewer; `data-testid="confidence-badge"` visible para todos (READ permitido).
- **CORS en el backend (ADR-034)** — `CORSMiddleware` en `api/main.py` con `allow_origins=[settings.frontend_origin]` (default `http://localhost:3000`), `allow_credentials=True`. Aditivo; los 667 tests de B0-B5 + 5 tests de CORS nuevos = 672 tests verdes. `NEXT_PUBLIC_*` como build-args Docker (baked en el bundle estático en build time).
- **i18n es/en (next-intl v4)** — `lib/i18n/request.ts` con locale por cookie `NEXT_LOCALE`, default `es`. `messages/{es,en}.json`. Timezone configurado en `getRequestConfig` + `NextIntlClientProvider` para evitar markup mismatches en SSR.
- **Playwright E2E — 13 escenarios (B6.6)** — Suite completa sin Keycloak real ni backend real: mock OIDC via sessionStorage injection (`loginAs` helper, JWT RS256-shaped, no verificación de firma), mock backend via `page.route`. Escenarios: analyst loguea → pregunta → ve respuesta con fuentes + confidence badge verde (0.82); viewer no ve control de alta de source; unauthenticated → redirige a /login; token NEVER en localStorage (post-login + post-reload); Authorization Bearer en POST /query; `window.__authStore` para introspección en tests (expuesto vía `NEXT_PUBLIC_E2E_TEST=true`). Ejecuta contra production build (no dev — evita HMR instability).
- **ADRs**: ADR-031 (stack frontend Next.js 14), ADR-032 (OIDC PKCE token en memoria), ADR-033 (frontera arquitectónica atomic design + ESLint + useCan), ADR-034 (CORS backend + NEXT_PUBLIC_* build-time).

### Known limitations / follow-ups (Bloque 6)

- **E2E OIDC mock**: el suite E2E usa inyección de fake-JWT en `sessionStorage` + `page.route` mocks (no Keycloak real ni mock-OIDC-server con `/.well-known`/JWKS). El flujo PKCE completo y la verificación de firma RS256 tienen cobertura **UNIT** (`tests/unit/lib/auth/oidc.test.ts`); la E2E de esos paths queda diferida a B8 (prod-smoke con Keycloak real). Ver spec `frontend-e2e` §"Nota de reconciliación (B6 F4 — MVP)".
- **webServer E2E**: corre `next start` (producción standalone en proceso Node). El runtime del container real (`node server.js` en imagen Docker) se valida vía `docker build`/smoke — no via Playwright.
- **B6.5 (generación de documentos)**: diferido. El endpoint `POST /documents/generate` retorna 202 con `job_id`; la UI de generación no fue implementada en B6.

## [0.6.0] - 2026-06-07

RAG Engine (**Bloque 5**). Pipeline completo de consulta sobre la base de conocimiento: retrieval
híbrido (pgvector cosine + OpenSearch BM25) fusionado con RRF, generación con grounding estricto
vía Claude, y endpoints `/query` + `/validate/test-case` cableados bajo RLS multi-tenant.
Verificado con Strict TDD; cobertura de los módulos B5 ≥ 90%; `import-linter` 3/3 KEPT.

### Added

- **`LLMPort` extendido + `ClaudeAdapter` (ADR-026)** — `generate_tool(system, messages, tools,
  tool_choice) -> dict` agregado al ABC `LLMPort` para structured output (usado por
  `query_analyzer` y `validator`). `ClaudeAdapter` en `infrastructure/adapters/llm/`; modelo
  default `claude-sonnet-4-6` (swappable a Bedrock por config); prompt caching efímero SOLO
  en `system` (prefijo estable; el contexto de chunks varía por query → no se cachea); mapeo
  de errores (`RateLimitError`/`APITimeoutError` →
  `LLMUnavailableError`, `APIError` → `LLMResponseError`). `anthropic` confinado a
  `infrastructure/adapters/llm/` (import-linter).
- **`RetrievalPort` + `PgVectorRetrievalAdapter` cosine (ADR-027)** — puerto nuevo (ISP: no
  extiende `ChunkRepositoryPort` ni `SearchPort`); `RetrievedChunk` frozen dataclass
  (`chunk_id/text/source_url/chunk_index/score`); query cosine SQL con operador `<=>` de
  pgvector, `score = 1 - distance`; filtra `embedding IS NULL` y `deleted_at IS NOT NULL`; RLS
  via GUC seteado por el caller (router) — sin GUC → 0 filas (fail-closed).
- **Retrieval híbrido + RRF reranker + confidence (ADR-028, ADR-029)** — `retriever` node lanza
  búsqueda semántica (pgvector) y léxica (BM25 OpenSearch) en paralelo (`asyncio.gather`);
  reranker RRF puro `k=60`, rank base 1, `score = Σ 1/(k+rank)`, sin normalización de scores
  heterogéneos, función estable para swap futuro a cross-encoder; `confidence =
  min(1.0, top1_rrf / (2/(k+1)))` derivado de scores RRF (sin 2ª llamada LLM, respeta SLA P95
  2000ms); `confidence: float | None` en `QueryResponse` (aditivo). `confidence = 0.0` si no
  hay hits.
- **Grafo LangGraph 5 nodos (ADR-030)** — `build_graph(*, llm, embedding, search, retrieval)`
  en `rag/graph.py`; `RAGState` TypedDict; nodos: `query_analyzer` (intent + filtros via
  `generate_tool`), `retriever`, `reranker`, `generator` (grounding estricto PRD §5.3, citas
  `source_url`/`chunk_index`, declara falta de contexto si no hay chunks), `validator`
  (valida `test_case: dict` via `generate_tool`); `route_by_intent` + `route_after_rerank`;
  ports inyectados (nodos nunca importan `infrastructure`); composition root en
  `api/routers/query.py`. Orden de capas corregido: `api > application > rag > ports > domain`.
- **`/query` + `/validate/test-case` cableados** — reemplazan los stubs
  `not_implemented_until_b5`; `POST /query` responde `{answer, sources:[{source_url,
  chunk_index}], confidence: float, status:"ok"}`; `POST /validate/test-case` con
  `test_case: dict` responde `{is_valid, issues, suggestions}`; RLS multi-tenant (org-A no ve
  chunks de org-B por el path HTTP real); `set_tenant_guc` seteado antes del retrieval
  (patrón `sources.py`); grounding declara falta de contexto cuando no hay chunks;
  `viewer` → 403 en escritura, sin token → 401 RFC 7807.
- **RAGAS offline eval** — `eval/ragas_eval.py` (script standalone, NO pytest); dataset
  `eval/dataset/ragas_dataset.json` (3 entradas: question/ground_truth/contexts/answer);
  métricas: `faithfulness`/`answer_relevancy`/`context_precision`/`context_recall`; `--llm-mock`
  corre sin red ni API key; script existente fuera del gate principal (`uv run pytest tests/`
  no lo colecta). `ragas` en `[dependency-groups] dev`.
- **ADRs**: ADR-026 (LLMPort/ClaudeAdapter), ADR-027 (RetrievalPort/pgvector cosine),
  ADR-028 (RRF reranking), ADR-029 (confidence heurística RRF), ADR-030 (LangGraph RAG graph).

### Changed

- `pyproject.toml` — dev dep `ragas` agregado; `jiter` ajustado a 0.13.0 por compatibilidad
  transitiva con `ragas`.
- `ports/llm_port.py` — método abstracto `generate_tool` agregado al ABC `LLMPort`; jerarquía
  `LLMError`/`LLMUnavailableError`/`LLMResponseError` movida al módulo del puerto (es el
  contrato del puerto, no del adapter).
- `api/schemas/query.py` — `confidence: float | None` agregado a `QueryResponse` (aditivo);
  `suggestions: list[str] | None` agregado a `ValidateResponse`.

## [0.5.0] - 2026-06-07

Embeddings (**Bloque 4**). Vectorización de los chunks de B3 (pgvector) + indexado léxico
(OpenSearch BM25) — el sustrato del retrieval híbrido de B5. Write-only: B4 escribe, B5 lee.
Verificado con Strict TDD (537 tests; cobertura de los módulos B4 ≥ 90% — 92.67%; `import-linter`
3/3 KEPT).

### Added

- **Embeddings BGE-m3 vía Ollama (ADR-022/ADR-023)** — `OllamaEmbeddingAdapter` (`EmbeddingPort`) por
  HTTP a `POST /api/embed` (key `embeddings` plural), valida dim **1024**, jerarquía de excepciones
  tipada (`EmbeddingAdapterError`→timeout/connection/response/dimension), timeout configurable. Chart
  Helm de Ollama (`mobeats-kb-ollama:11434`, imagen pinada, warm-up de bge-m3) + settings
  `ollama_base_url`/`embedding_model`/`ollama_timeout_seconds`.
- **Columna `chunks.embedding vector(1024)` + índice HNSW (ADR-022)** — migración aditiva
  (`CREATE EXTENSION IF NOT EXISTS vector` + columna nullable + índice HNSW parcial
  `m=16/ef_construction=64/vector_cosine_ops WHERE deleted_at IS NULL`). `persist_chunks` escribe el
  vector en el INSERT (literal pgvector + `CAST`).
- **Indexado BM25 en OpenSearch (ADR-024)** — `OpenSearchSearchAdapter` (`SearchPort`) write-only:
  índice compartido `mobeats-kb-chunks` con metadata multi-tenant (`org_id`/`project_id`/`source_id`/
  `language` keyword + `text` BM25), `index`/`delete`/`delete_by_term`. **Consistencia dual-write**: en
  re-ingestión se borran los docs de la source (`delete_by_term` por `source_id`, con refresh previo)
  antes de re-indexar — los chunk ids cambian por versión, así que la idempotencia por doc_id no basta;
  sin esto OpenSearch acumularía docs huérfanos (ruido BM25 para B5).
- **`BgeTokenCounter` (ADR-025)** — tokenizer real de BGE-m3 (lib `tokenizers` standalone, en
  `infrastructure/tokenizers/`) inyectable en el `ChunkingService`; default sigue `CharTokenCounter`
  (regresión B3 intacta).
- **Pipeline integrado** — `IngestDocumentUseCase` gana `embedding_port`/`search_port` opcionales
  (default `None` = pipeline B3 **idéntico**); el worker los crea en `_worker_startup` y los inyecta.
  Orden `embed → persist → index` dentro de la txn; un fallo (embed/index) → `Source` `failed` +
  dead-letter (manejo de B3 reusado).
- **E2E (testcontainers)** — Postgres+pgvector + OpenSearch + Ollama fake (servidor HTTP real):
  ingesta → chunk con `embedding vector(1024)` en pgvector + doc en OpenSearch BM25; re-ingestión sin
  huérfanos (`indexed_ids == active_ids`); aislamiento RLS del write; regresión B3 (`ports=None`).
- **ADRs**: ADR-022 (BGE-m3/1024/HNSW), ADR-023 (Ollama adapter), ADR-024 (OpenSearch BM25 +
  dual-write consistency), ADR-025 (BgeTokenCounter en infra).

### Changed

- `pyproject.toml` — dep de runtime `tokenizers`; `tokenizers` agregado a `forbidden_modules` del
  contrato hexagonal (httpx/opensearch-py ya estaban). Roadmap corregido: BGE-m3 768 → **1024**.
- Fixtures de testcontainers Postgres migrados a `pgvector/pgvector:pg16` (la migración B4 usa el tipo
  `vector`); `test_chunks_persistence_rls` actualizado (la columna `embedding` existe tras B4).

### Known limitations / deuda (no bloqueante)

- `ollama_adapter` 87% de cobertura (ramas defensivas: cliente propio vs inyectado, fallbacks de error).
- Telemetría del worker reporta `chunks_count=0` aunque persista N (arrastre de B3).
- Consistencia OpenSearch **eventual** vía reproceso: la ventana de fallo post-index se cierra al
  reprocesar (el `delete_by_term` limpia huérfanos antes de re-indexar); no se usa 2PC (índice
  derivado — PG es la fuente de verdad, OpenSearch es reconstruible).
- Scenarios del chart de Ollama verificados con `helm template`/`helm lint` (sin tests pytest dedicados).

## [0.4.0] - 2026-06-06

API skeleton + Ingesta (**Bloque 3**). Endpoints protegidos por RBAC sobre el sustrato de
B1/B2 + el pipeline de ingesta asíncrono completo (cola → descarga de storage → parseo →
chunking → persistencia de chunks bajo RLS). Verificado end-to-end con Strict TDD (cobertura
agregada de los módulos B3 ≥ 90%; `import-linter` 3/3 contratos KEPT). Habilita B4 (embeddings
sobre los chunks) y B5 (query/generación reales).

### Added

- **API skeleton (4 endpoints, design §2)** — `POST /projects/{id}/sources` (201, encola la
  ingesta), `POST /query` y `POST /validate/test-case` (200 con contrato estable
  `status="not_implemented_until_b5"`), `POST /documents/generate` (202 con `job_id` +
  `status_url`). Todos detrás de `require(Action)` (RBAC de B2): `viewer` → 403 en escritura.
- **RFC 7807 (`application/problem+json`)** — handlers de error con cuerpo de 5 claves
  (`type`/`title`/`status`/`detail`/`instance`) y **whitelist anti-leak** (no se filtran
  excepciones internas ni el rol/acción denegado). `config` inválido → 422; no autenticado →
  401; sin permiso → 403.
- **`SourceConfig` discriminated union (ADR-003 materializado)** — Pydantic
  `Field(discriminator="type")` para `manual` / `google_drive` / `openproject` / `transcript` /
  `video`; `type` desconocido o campos faltantes → 422 antes de encolar. La entidad
  `Source.config` queda `dict` opaco (el handler hace `model_dump()`).
- **Cola Arq (ADR-019)** — `ArqQueueAdapter` (`QueuePort`), `WorkerSettings` (`max_tries=4`,
  retry con backoff, `job_timeout=300`), **dead-letter explícito** en la lista Valkey
  `arq:dead-letter`, **tenant en el payload** (`org_id`/`project_ids`/…) para aplicar
  `set_tenant_guc` en el worker. **No fail-open:** un job fallido marca la `Source` `failed` en
  una txn independiente que sobrevive al rollback de la txn de datos.
- **Tablas `sources` + `chunks` con RLS** — migración Alembic con `FORCE ROW LEVEL SECURITY`,
  políticas por `org_id`, **FKs compuestas** `(project_id, org_id)` / `(source_id, org_id)`
  (integridad cross-tenant), columnas `version` + `deleted_at`, índice parcial
  `ix_chunks_source_active`.
- **`StoragePort` adapter S3 (`aioboto3`)** — `put/get/delete_object` async; MinIO local ↔ S3
  AWS por settings (`storage_*`), credenciales por IAM/IRSA en AWS; errores de red/cliente
  traducidos a `StorageUnavailableError` (agnóstico del SDK).
- **Parsers PDF/DOCX/TXT (ADR-020)** — interfaz `Parser` (`parse(bytes) -> str`) +
  `ParserFactory` por `content_type`; PDF→`pypdf`, DOCX→`python-docx`, TXT→`charset-normalizer`.
  Formato no soportado / sin texto / corrupto → `Source` `failed`, nunca crash del worker (R5).
- **`ChunkingService` con `TokenCounter` inyectable** — `CharTokenCounter` (~4 chars/token) como
  default de B3; deja el tokenizer real de BGE-m3 enchufable en B4 sin reescribir el pipeline.
- **Pipeline de ingesta** — `IngestDocumentUseCase` (depende sólo de puertos) + worker
  `run_ingest_source`: descarga el raw de `StoragePort` por `storage_key` → parsea → chunkea →
  persiste chunks (sin embedding) bajo RLS → marca la `Source` `completed`/`failed`.
  `transcript`/`video` → `pending_transcription` (Whisper diferido, G7). El endpoint
  `POST /sources` **persiste la fila `Source`** (`status="queued"`) vía `SourceRepositoryPort`
  (adapter `SQLASourceRepository`, mismo patrón que el worker con `ChunkRepositoryPort`) en una
  txn commiteada antes de encolar, cerrando el gap de FK `chunks → sources`.
- **Re-ingesta: versioning + soft-delete (ADR-021)** — nunca `DELETE FROM chunks`; los chunks
  viejos se marcan `deleted_at = now()` y se inserta la versión nueva con `version` bumpeada,
  todo en una txn (queries concurrentes ven un set consistente). `has_active_chunks` distingue
  re-ingesta de ingesta inicial.
- **E2E HTTP → chunks (B3.12)** — 7 escenarios sobre el path real (TestClient + JWT RS256 real →
  RBAC → `QueuePort` inline → `run_ingest_source` → Postgres + MinIO testcontainers → chunks bajo
  RLS), incluyendo aislamiento cross-tenant (org-B ve 0 chunks de org-A) y consecutividad de
  `chunk_index` con fuente multi-chunk.
- **ADRs**: ADR-019 (worker Arq: retry/dead-letter/tenant), ADR-020 (parsers de documentos),
  ADR-021 (re-ingesta: versioning + soft-delete).

### Changed

- `pyproject.toml` — deps de runtime `arq`, `aioboto3`, `pypdf`, `python-docx`,
  `charset-normalizer`; `boto3`/`aioboto3`/`botocore`/`pypdf`/`docx`/`charset_normalizer`
  agregados a `forbidden_modules` del contrato hexagonal "Only adapters touch infrastructure
  SDKs".

### Known limitations / deuda (no bloqueante)

- El **upload del raw a storage está diferido a B4** (conectores `google_drive`/`openproject` y/o
  upload multipart): en B3 el pipeline asume que el raw ya está en `mobeats-kb-raw`.
- Telemetría del worker reporta `chunks_count=0` aunque persista N (ADR-019).
- Falta política de **purga/retención** de chunks soft-deleted + raw huérfano en MinIO (ADR-021).

## [0.3.0] - 2026-06-04

Auth & RBAC (**Bloque 2**). Identidad OIDC agnóstica + autorización por proyecto sobre el
sustrato de B1 (Valkey para revocación, Postgres para RLS). Todo el flujo verificado
end-to-end con Strict TDD (187 tests; cobertura de los módulos de auth ≥ 90%). Habilita
B3 (endpoints protegidos) y B6 (login del frontend).

### Added

- **RBAC service** (`application/services/rbac.py`) — autorización por membresía a proyecto
  (`project_ids`) + matriz rol×acción para los 5 roles (`org_admin`, `project_manager`,
  `analyst`, `qa`, `viewer`); `ForbiddenError` → 403 sin filtrar rol/acción. Aislamiento
  cross-project verificado (un rol en un proyecto no autoriza en otro).
- **Revocación de JWT** (AD-002) — `BlacklistPort` + `ValkeyBlacklistAdapter` con TTL =
  `exp − now`, **fail-closed**: si Valkey no responde, deniega (401), nunca fail-open.
- **Validación OIDC** (`OIDCAuthAdapter`) — firma vía JWKS con allowlist `RS256` chequeada
  ANTES de resolver la clave (rechaza `alg=none` y confusión de algoritmo), valida
  `iss`/`aud`/`exp`/`nbf` con `require_*`, consulta la blacklist en `verify_token`, JWKS
  cacheado con refresh anti-stampede ante `kid` desconocido.
- **Middleware JWT + composition root** — `get_current_claims` (Bearer → `AuthPort` →
  `Claims` en `request.state`); handlers `AuthError`→401 / `ForbiddenError`→403 con body
  genérico (sin oracle) + `WWW-Authenticate: Bearer`; `OIDCAuthAdapter` como singleton
  (`lru_cache`), `audience` desde `Settings` (`mobeats-backend`).
- **RLS multi-tenant** — migración Alembic con tablas `orgs`/`users`/`projects`/
  `project_roles`, `ENABLE` + `FORCE ROW LEVEL SECURITY`, políticas por `org_id` con
  deny-by-default, FKs compuestas `(id, org_id)` que impiden grants cross-tenant, rol de
  app sin `BYPASSRLS`; propagación de tenant vía `SET LOCAL` GUC (no global). Aislamiento
  2-orgs + no-fuga por pool verificados contra Postgres real (testcontainers).
- **Keycloak** (ADR-018) — IdP local vía imagen oficial `quay.io/keycloak/keycloak`
  (first-party template, no Bitnami) + realm declarativo (`mobeats`, 5 roles, client
  confidencial `mobeats-backend` + client público `mobeats-frontend`, mappers de claims);
  base `keycloak` dedicada en el Postgres CNPG. `keycloak.enabled` off en minimal/AWS
  (Cognito es el IdP en AWS). Realm endurecido: sin ROPC, sin implicit flow, brute-force
  protection, client público sin secret.
- **ADRs**: ADR-016 (Valkey), ADR-017 (imagen pgvector + `postInitApplicationSQL`),
  ADR-018 (imagen oficial de Keycloak).

### Changed

- `pyproject.toml` — dev-deps de testing: `fakeredis`, `pytest-httpx`; coverage en modo
  branch; `jose` agregado a `forbidden_modules` del contrato hexagonal "Domain is pure".
- Contrato import-linter "Domain is pure" extendido a `mobeats_kb.ports`.

### Fixed

- **Bypass de `aud`** — `python-jose` no rechaza el claim `aud` ausente por defecto;
  agregado `require_aud`/`require_iss`/`require_sub` a `jwt.decode`.

## [0.2.0] - 2026-06-02

Infraestructura base en Kubernetes (**Bloque 1**). Los cuatro servicios de datos
(Postgres+pgvector, Valkey, OpenSearch, MinIO) corriendo, persistentes y verificados en el cluster
local mediante el smoke test de conectividad. Sigue sin haber funcionalidad de usuario — habilita B2
(Auth), B3 (Ingesta) y B4 (Embeddings).

### Added

- **Postgres 16 + pgvector vía CloudNativePG** — recurso `Cluster` CR materializado en
  `charts/mobeats-kb/templates/postgres-cluster.yaml`. Imagen community
  `ghcr.io/cloudnative-pg/postgresql:16` con extensión `vector` activada vía
  `bootstrap.initdb.postInitApplicationSQL`. Servicios CNPG: `mobeats-kb-postgres-rw` (read-write),
  `-ro` (read-only), `-r` (any). Ver ADR-017.
- **Valkey standalone** — store de protocolo Redis (cache + cola Arq + blacklist JWT).
  Chart `valkey-io/valkey-helm` v0.9.4 (Linux Foundation, no Bitnami), modo standalone con
  persistencia `hostpath`. Service: `mobeats-kb-valkey:6379`. Ver ADR-016.
- **OpenSearch single-node estabilizado** — configuración estable en Docker Desktop: `sysctlInit`
  (`vm.max_map_count=262144`), heap `-Xmx512m` (perfil minimal) / `-Xmx1g` (full), QoS Guaranteed
  (`limit == request`), `plugins.security.disabled: true`. Service: `opensearch-cluster-master:9200`.
- **MinIO standalone + bucket bootstrap** — modo standalone (1 pod), bucket `mobeats-kb-raw`
  creado vía `buckets:` del chart con configuración anti-timeout. Service: `mobeats-kb-minio:9000/9001`.
- **Kubernetes Secrets para credenciales dev** — 4 Secrets (`mobeats-kb-postgres-secret`,
  `mobeats-kb-valkey-secret`, `mobeats-kb-minio-secret`, `mobeats-kb-opensearch-secret`) generados
  por `charts/mobeats-kb/templates/secrets.yaml` con `global.createDevSecrets: true`. Patrón listo
  para External Secrets → AWS Secrets Manager en B8 (sin cambios en consumidores).
- **ConfigMaps de endpoints** — 4 ConfigMaps (`mobeats-kb-postgres-config`, `-valkey-config`,
  `-opensearch-config`, `-minio-config`) con hosts, puertos y nombres de base/bucket no-sensibles.
- **Smoke test de conectividad B1** (`task smoke`) — Job Kubernetes como `helm test` hook que
  verifica los 4 servicios desde dentro del cluster: Postgres+pgvector (`SELECT extversion`),
  Valkey (`PING → PONG`), OpenSearch (`_cluster/health` green/yellow + índice BM25), MinIO
  (`health/live` + bucket `mobeats-kb-raw`). Sale con código != 0 si cualquier check falla.
  Script en `scripts/smoke-test.sh`.
- **Probes explícitas de OpenSearch** en `values-local.yaml` y `values-local-minimal.yaml`:
  `readinessProbe` apuntando a `/_cluster/health?wait_for_status=yellow`, `livenessProbe` a
  `/_cluster/health`, ambas con `initialDelaySeconds: 60` para el arranque de la JVM.
- **Port-forward tasks en Taskfile** — `task pf:postgres`, `task pf:valkey`,
  `task pf:opensearch`, `task pf:minio` para acceso local durante el desarrollo.
- **ADR-016** (`docs/adr/ADR-016-valkey-redis-protocol-store.md`) — decisión sobre Valkey
  como store de protocolo Redis; justificación frente a Bitnami (`bitnamilegacy`), Redis
  community y operators.
- **ADR-017** (`docs/adr/ADR-017-operand-image-pgvector-postinitsql.md`) — decisión sobre
  imagen community CNPG `:16` + `postInitApplicationSQL`; documenta el bug
  `postInitSQL`→base `postgres` encontrado y corregido en B1.
- **Documentación de acceso local** — `docs/setup/local-k8s.md` ampliado con secciones:
  Port-Forwards (comandos copy-paste para los 4 servicios), Dev Credentials (extracción desde
  Secrets vía `base64 -d`), Visualización en Lens (pods, PVCs, CRDs CNPG), Reset limpio
  (PVCs huérfanos + borrado correcto del Cluster CR).

### Changed

- **Credenciales dev** migradas de texto plano en `values-local.yaml` a Kubernetes Secrets
  (`templates/secrets.yaml`). Los sub-charts consumen los Secrets vía `existingSecret` —
  `minio.rootUser`/`rootPassword` eliminados del plano.
- **Taskfile webhook race fix** — `task up` y `task up:minimal` instalados en dos fases:
  Phase 1 deploya el operator CNPG sin el Cluster CR (`--set cloudnative-pg.cluster.enabled=false`);
  espera a que el operator Deployment esté Ready (webhook disponible); Phase 2 re-aplica con el
  Cluster CR habilitado. Fix idempotente.
- **`NOTES.txt`** del chart umbrella: sección Redis actualizada a Valkey (ADR-016).
- **`values-local-minimal.yaml`** — agregado comentario de RAM budget (suma de `limits.memory`
  de los 4 servicios: ~2 GiB, dentro del presupuesto de 8 GB Docker Desktop).

### Fixed

- **CrashLoopBackOff de OpenSearch** (160 restarts en B0) — causas: `vm.max_map_count` insuficiente
  en el kernel Docker Desktop VM, heap JVM sin acotar respecto al `resources.limits.memory`, security
  plugin en estado inconsistente. Corregido con `sysctlInit.enabled: true`, `opensearchJavaOpts`
  acotado, `plugins.security.disabled: true`.
- **pgvector instalado en la base incorrecta** — `bootstrap.initdb.postInitSQL` ejecuta en la base
  `postgres` (superuser), no en `mobeats_kb`. Corregido cambiando a `postInitApplicationSQL`, que
  ejecuta en la base de la aplicación. Ver ADR-017.

## [0.1.0] - 2026-06-01

Fundación del repositorio y tooling (**Bloque 0** del roadmap de 9 bloques). Este release **no entrega
funcionalidad de usuario**: materializa las decisiones arquitectónicas y fija las convenciones sobre las
que se construyen los bloques B1–B8. Entrega el esqueleto ejecutable y las convenciones del proyecto.

### Added

- **Topología monorepo** — estructura raíz `apps/{backend,frontend}/`, `charts/`, `infra/terraform/`,
  `docs/`, `scripts/` y tooling cross-platform (Windows 11 first).
- **Esqueleto hexagonal del backend** (`apps/backend/src/mobeats_kb/`) con capas `domain/`, `ports/`,
  `application/`, `infrastructure/adapters/`, `api/` y `rag/`, respetando la regla de dependencia
  unidireccional `api → application → domain` (dominio puro: solo stdlib + pydantic).
  - 6 puertos (interfaces ABC): `StoragePort`, `AuthPort`, `LLMPort`, `QueuePort`, `SearchPort`,
    `EmbeddingPort`.
  - Entidades de dominio: `Organization`, `Project`, `ProjectRole`, `Source`, `User`, `Chunk`.
  - Value objects: `Embedding`, `enums`, `ids`; excepciones base de dominio.
  - Casos de uso placeholder: `ingest_document`, `query_knowledge`, `generate_document`,
    `validate_test_case`; servicios `chunking` y `rbac`.
  - Endpoint `/health` y test de imports que verifica el layout hexagonal.
- **Empaquetado Python con `uv`** — `pyproject.toml` con `ruff` + `mypy` + `pytest` + `import-linter`
  configurados, `uv.lock`, `.python-version` (3.12) y `Dockerfile` del backend.
- **Scaffold Helm umbrella** (`charts/mobeats-kb/`) cloud-agnostic, con el patrón de swap
  `values-local.yaml` ↔ `values-aws.yaml` (`enabled:false` + `external*`). Dependencias declaradas a
  CloudNativePG (Postgres+pgvector) y a los charts oficiales de OpenSearch, Redis y MinIO — **sin Bitnami**.
- **Scaffold de infraestructura** — árbol `infra/terraform/{modules,environments}/` (estructura vacía;
  el provisioning AWS real es B8).
- **ADRs** (`docs/adr/`) registrando las decisiones ya tomadas: AD-001 (Python + FastAPI),
  AD-008 (cola Arq, Celery fallback), AD-011 (CloudNativePG + charts oficiales), AD-012 (package manager
  `uv`), AD-013 (task runner Taskfile), AD-015 (K8s local Docker Desktop + Lens).
- **Documentación de convenciones y setup** — `docs/conventions/` (naming `mobeats-kb-*`, namespaces,
  labels K8s, tags de imagen SemVer + branch-shortSHA), `docs/setup/` (K8s local) y `scripts/`.
- **Roadmap de implementación** — `docs/planning/implementation-roadmap-v0.1.0.md`: plan maestro de 9
  bloques (B0–B8), decisiones-gate y mapa de dependencias.
- **Artefactos SDD del Bloque 0** — `openspec/changes/bloque-0-fundacion/` con proposal, design, tasks y
  8 specs delta (repo-structure, backend-skeleton, helm-scaffold, local-k8s, dev-tooling,
  naming-conventions, ci-cd-scaffold, adrs-docs).
- **Higiene de repo** — `.editorconfig` y `.gitignore`.

### Changed

- **README** reescrito: prerrequisitos (uv, task, kubectl, helm, docker, lens), instalación, flujo de
  desarrollo local sobre Kubernetes y resumen de la arquitectura hexagonal.
- **Documento de arquitectura** actualizado al pivote cloud-agnostic + Kubernetes
  (`docs/architecture/mobeats-knowledgebase-architecture.md`).
- **Configuración SDD** (`openspec/config.yaml`) alineada al pivote.

### Removed

- `docs/architecture/overview.md` — reemplazado por
  `docs/architecture/mobeats-knowledgebase-architecture.md`.

[Unreleased]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.9.0...dev
[0.9.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.8.0...v0.9.0
[0.8.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.7.0...v0.8.0
[0.7.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.6.0...v0.7.0
[0.6.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.5.0...v0.6.0
[0.5.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.4.0...v0.5.0
[0.4.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.3.0...v0.4.0
[0.3.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.2.0...v0.3.0
[0.2.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/compare/v0.1.0...v0.2.0
[0.1.0]: https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/tags/v0.1.0
