# Delta for api-endpoints

Base: `openspec/specs/api-endpoints/spec.md`. Cambio: `consulta-multi-area-coleccion` (carril
Grande). Notación de alcance: `query-scope-selection` (encabezado).

- **MODIFIED** `post-query`: el payload declara General o una selección; la repregunta ignora el
  alcance de forma legal del body; la respuesta agrega `scope_notice`.
- **MODIFIED** `delete-areas-rechaza-si-el-area-esta-en-uso`: el eje `conversaciones` decía
  *"existe alguna conversación que nombra una de sus carpetas"* —vía `conversations.collection_id`,
  columna que este cambio retira— *"o que tiene al Área como scope `area`"*. Pasa a leerse sobre la
  selección persistida; la procedencia por turno queda fuera de los ejes.

## MODIFIED Requirements

### Requirement: post-query

`POST /query` MUST validar el payload (`question`, el **alcance declarado** —`scope_kind:
"general" | "selection"` y, para una selección, `entries: [{area_id, sensitivities}]` con
`sensitivities` nulo para un área completa (`query-scope-selection
§el-alcance-es-general-o-una-seleccion-de-entradas-por-area`)—, `top_k`, y `conversation_id`
**opcional**), autorizar con `require_scope()` **sin permiso nombrado**, y retornar HTTP 200 con
`QueryResponse`. `scope_kind: "area"` MUST responder 403: un cliente viejo falla de forma visible en
el primer turno hasta recargar (`design.md` D2, costo declarado).

**El eje de autorización de este endpoint deja de ser un identificador de colección escalar.** El
payload MUST NOT transportar `project_id`, y el endpoint MUST NOT tomar ninguna decisión de
autorización ni de filtrado de retrieval a partir de un identificador de colección del body. El
conjunto de colecciones sobre el que se recupera lo devuelve `require_scope()` en el
`AuthorizedScope` para una consulta nueva, o la re-autorización del alcance persistido para una
repregunta; el handler MUST NOT rearmarlo por su cuenta. La secuencia normativa completa es de
`query-answering`, requirement `router-composition-root-set-tenant-guc-antes-de-retrieval`; este
requirement fija el **contrato HTTP**, no el orden interno.

**Entrada.** `conversation_id` MUST ser opcional y, cuando viene, MUST ser un UUID válido; un valor
mal formado MUST responder 422 en `application/problem+json`. Ausente ⇒ la conversación **nace con
esta pregunta** y con el alcance declarado, y el endpoint devuelve su id (D2: **no hay
`POST /conversations`**, para no elegir entre un endpoint de escritura que dejaría a un sujeto de
sólo lectura sin conversaciones y un segundo endpoint READ-que-escribe, y para no producir
conversaciones fantasma sin turnos). Presente ⇒ el turno se agrega a esa conversación con su alcance
**persistido**, y un alcance de forma legal en el body MUST ignorarse (uno de forma ilegal sigue
siendo 403)
(`query-scope-selection §la-seleccion-persistida-manda-en-cada-repregunta`). Un `conversation_id`
invisible bajo RLS —de otro dueño o inexistente— MUST responder **404, no 403** (ver
`conversacion-invisible-por-rls-responde-404-no-403` en `conversation-endpoints`).

**Una selección inicial con cualquier entrada fuera del mapa de acceso resuelto MUST responder 403**,
entera, en `application/problem+json`, **ANTES de invocar retrieval o generación**
(`query-scope-selection §la-seleccion-inicial-se-autoriza-entera-o-se-rechaza-con-403`). Esto cubre
en un solo mecanismo los dos casos que antes eran distintos: el área **ajena** (existe, pero el
sujeto no tiene grants) y el área **fantasma** (no es fila de `areas`). Los dos son 403 y son
indistinguibles desde afuera, preservando la propiedad de **no-oráculo** que las cláusulas retiradas
ya argumentaban: una respuesta distinguible convertiría al endpoint en un oráculo de existencia sobre
áreas y colecciones.

**Quién lo rechaza, y en qué punto.** Para una consulta nueva lo rechaza `require_scope()` en el
**paso 1** de la secuencia. Por ser una dependencia de FastAPI corre **antes de que el handler abra
la sesión y la transacción** — o sea **más temprano** que el chequeo retirado, que corría dentro de
`session.begin()`. La clase de defecto se cierra **por derivación, no por chequeo posterior**:
`AccessProfile` se resuelve contra la base en cada request, así que un id que no es fila **no puede
entrar** al conjunto autorizado. El `SELECT 1` existía porque el eje viejo venía de
`claims.project_ids` —un valor del **token**, que puede nombrar una fila borrada—; con el conjunto
derivado no queda un valor de token que verificar. Para una repregunta, el alcance persistido se
re-autoriza después de resolver la conversación y antes del retrieval; sin ninguna parte disponible
responde **403 con el `type` propio de revocación de alcance**
(`query-scope-selection §revocacion-entre-turnos-degrada-y-avisa`), distinguible del 403 genérico.

**La guarda de costo se preserva, no sólo se reemplaza.** El control retirado no era sólo de
autorización: verificaba que un alcance inalcanzable **no cuesta ni una búsqueda ni un token de
generación**. Esa propiedad MUST seguir verificada, en la consulta nueva y en la repregunta, y tiene
escenario propio abajo, con el test **reapuntado y no borrado**.

**`ausente` y `vacío` MUST NOT colapsarse.** Un área concedida cuyo conjunto resuelto de colecciones
es vacío es un alcance **legítimo**: responde 200 con 0 chunks, nunca 403 (ver
`general-query-scope`). Sólo el área **ausente del mapa resuelto** es 403.

**Salida.** `QueryResponse` MUST agregar `conversation_id` y `message_id`, los dos UUID en formato
string generados por el servidor, y `scope_notice: {unavailable_folder_count,
unavailable_area_count} | null`, no persistido. MUST seguir emitiendo
`answer`, `sources`, `status`, `usage` y **los dos** campos de confianza: `confidence` **y**
`retrieval_agreement`. `confidence` está deprecado pero **no se puede dejar de emitir** —
`api/schemas/query.py` documenta la cadena de fallo exacta (el campo ausente llega como `undefined` a
una pestaña ya abierta, la guarda `confidence !== null` es verdadera y `confidence.toFixed(2)`
revienta) y `apps/frontend/tests/unit/ChatPanel.test.tsx` la fija.

**El endpoint MUST seguir siendo de lectura de contenido aunque escriba (D3), y eso es una decisión
declarada, no una omisión.** La fila que se escribe es el turno propio de quien pregunta: un efecto
colateral de una acción que ya está autorizado a ejecutar. Exigir un **permiso nombrado de
escritura** le negaría a un sujeto que sólo puede leer la posibilidad de consultar, una regresión real
de producto fijada por escenario en `query-answering`. La frontera real de la escritura la impone RLS
por `owner_user_id`, no el código de aplicación. `require_scope()` MUST NOT recibir un permiso
nombrado. MUST evaluarse como decisión por la lente de review.

(Previously: el payload declaraba `scope_kind` y, cuando `scope_kind = 'area'`, `area_id` —un único
área—; ese scope se autorizaba en el paso 1 también con `conversation_id`; y la respuesta no traía
aviso de degradación. Antes: el payload incluía `project_id` y el endpoint autorizaba con
`require(Action.READ)`; un `project_id` fuera de `claims.project_ids` respondía 403 por
`coleccion-invisible-retorna-403`, y un `project_id` presente en `claims.project_ids` **pero ausente
como fila real en `projects`** respondía 403 por un `SELECT 1 FROM projects` que se retiró.)

> **Reconciliado con design §2.1 (B3.2) — nota histórica, se conserva:** campo `question` (no
> `query_text`); respuesta con `status: "not_implemented_until_b5"` (no `job_id: null`). El status
> explícito le dio a B6 una forma estable contra la cual desarrollar.
>
> **Reconciliación con el árbol vigente:** la forma stub de B3 ya **no** es lo que el endpoint
> responde — `query-answering` la reemplazó por completo (`stub-not-implemented-reemplazado`,
> `contrato-completo-post-query-json-schema`) y el handler real devuelve `status: "ok"`.
> `not_implemented_until_b5` sobrevive únicamente como **default del modelo Pydantic**, nunca como
> respuesta del endpoint.

(Previamente: la columna se llamaba `owner_sub` y el GUC `app.current_user_sub`. El reset total de
datos de D1 hace el rename gratuito ahora: sin backfill y sin migracion de datos previos. La
conducta que este requirement fija no cambia; cambia el nombre de la columna y del GUC que nombra.)

#### Scenario: POST /query con un sujeto de sólo lectura retorna 200 con el contrato ampliado

- **GIVEN** un JWT de un sujeto con acceso de contenido y sin ningún permiso de escritura
- **AND** un body con `question` y la selección `[A:toda]` con `A` concedida, sin `conversation_id`
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 200 con `status: "ok"`
- **AND** el body contiene `answer`, `sources`, `confidence`, `retrieval_agreement`,
  `conversation_id`, `message_id` y `scope_notice: null`
- **AND** `conversation_id` y `message_id` son UUID en formato string
- _Verificación pytest:_ `test_post_query_returns_200_with_conversation_and_message_ids` — test
  EXISTENTE, **cuerpo modificado** (el body declara una selección); el nombre se conserva porque la
  propiedad que asevera no cambió

#### Scenario: POST /query sin auth retorna 401

- **GIVEN** una request sin token
- **WHEN** se hace `POST /query`
- **THEN** la response es HTTP 401 problem+json
- _Verificación pytest (existente, sin renombrar):_ `test_post_query_no_auth_returns_401`

#### Scenario: POST /query sin conversation_id crea la conversación y devuelve su id

- **GIVEN** un JWT válido y ninguna conversación previa del solicitante
- **WHEN** se hace `POST /query` declarando un alcance autorizado y sin `conversation_id`
- **THEN** HTTP 200 con `conversation_id` y `message_id`
- **AND** el listado de conversaciones del solicitante devuelve exactamente una conversación, con ese
  `id`, `message_count == 1`, el título derivado de la pregunta y el alcance declarado
- _Verificación pytest:_ `test_post_query_without_conversation_id_creates_one_and_returns_ids` — test
  EXISTENTE, **cuerpo modificado** (el body declara el alcance)

#### Scenario: POST /query con conversation_id agrega el turno a la misma conversación

- **GIVEN** una conversación propia creada por un `POST /query` anterior
- **WHEN** se hace un segundo `POST /query` con ese `conversation_id` y sin alcance en el body
- **THEN** HTTP 200 y el `conversation_id` devuelto es el mismo
- **AND** el `message_id` devuelto es distinto del anterior
- **AND** el detalle de la conversación devuelve dos turnos con `turn_index` 0 y 1
- _Verificación pytest:_ `test_post_query_with_conversation_id_appends_turn_to_same_conversation` —
  test EXISTENTE, **cuerpo modificado** (la repregunta no envía alcance)

#### Scenario: POST /query con conversation_id de otro dueño retorna 404 y no escribe nada

- **GIVEN** dos personas de la misma organización y una conversación del dueño B
- **WHEN** el dueño A hace `POST /query` con el `conversation_id` de B
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** no se creó ninguna conversación nueva para A
- **AND** la conversación de B no ganó ningún turno
- _Verificación pytest:_ `test_post_query_with_foreign_conversation_id_returns_404_and_writes_nothing`
  — test EXISTENTE, **cuerpo modificado** (el body declara el alcance)

#### Scenario: POST /query con conversation_id mal formado retorna 422

- **GIVEN** un JWT válido
- **WHEN** se hace `POST /query` con `conversation_id` que no es un UUID
- **THEN** HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_post_query_with_malformed_conversation_id_returns_422` — test
  EXISTENTE, **cuerpo modificado** (el body declara el alcance)

#### Scenario: un sujeto de sólo lectura conserva la consulta y por lo tanto puede tener conversaciones

- **GIVEN** un JWT de un sujeto sin ningún permiso nombrado de escritura y con acceso de contenido
- **WHEN** se hace `POST /query` sin `conversation_id`
- **THEN** HTTP 200 — D3: el endpoint escribe su propio turno pero MUST NOT exigir un permiso
  nombrado de escritura
- **AND** la conversación creada le pertenece y aparece en su listado
- _Verificación pytest:_ `test_post_query_with_viewer_role_persists_its_own_turn` — test EXISTENTE,
  **cuerpo modificado**; el nombre se conserva deliberadamente (ver `Destino de cada test citado`)

#### Scenario: la respuesta conserva los dos campos de confianza junto a los ids nuevos

- **GIVEN** un pipeline RAG que produce `confidence = 0.78`
- **WHEN** se hace `POST /query`
- **THEN** el body trae `confidence == 0.78` y `retrieval_agreement == 0.78`
- **AND** además `conversation_id` y `message_id`
- _Verificación pytest:_ `test_post_query_keeps_confidence_and_retrieval_agreement_with_conversation_ids`
  — test EXISTENTE, **cuerpo modificado** (el body declara el alcance)

#### Scenario: POST /query con un area_id fantasma responde 403 y no escribe nada

Reemplaza a `POST /query con project_id fantasma en projects responde 403 y no escribe nada`. Lo que
fija es que **un alcance inalcanzable se rechaza con 403 y no deja rastro escrito**. Es un escenario
**distinto** del de `query-answering` (`test_phantom_area_id_rejected_before_retrieval_and_llm`), que
verifica la guarda de **costo** con un LLM que revienta; éste verifica el **contrato HTTP** y la
ausencia de escrituras.

- **GIVEN** un JWT válido y un `area_id` que **no es fila** de `areas`
- **WHEN** `POST /query` sin `conversation_id` con `[ese area_id:toda]`
- **THEN** HTTP 403 en `application/problem+json`
- **AND** no se creó ninguna fila en `conversations`, en sus entradas ni en `conversation_messages`
- **AND** repetido con un `area_id` que **sí es fila** pero sobre la que el sujeto no tiene grants, la
  respuesta es **idéntica** — mismo status y mismo cuerpo, sin campo que distinga los dos casos
- _Verificación pytest:_ `test_post_query_with_phantom_area_id_returns_403_and_writes_nothing` —
  test EXISTENTE (`tests/integration/test_query_persists_turn.py:937`), **cuerpo modificado**

#### Scenario: un área concedida y existente responde 200 y SÍ escribe el turno

Control positivo del anterior, y la parte que una implementación degenerada rompe. Sin él, un handler
que responda 403 a **todo** alcance de área satisface el escenario del fantasma y su cláusula de
"no escribió nada" — el negativo pasa solo. Este escenario obliga a que el 403 discrimine.

- **GIVEN** un JWT de un sujeto con el área `A` concedida y `A` existente como fila, con al menos una
  colección clasificada
- **WHEN** `POST /query` sin `conversation_id` con `[A:toda]`
- **THEN** HTTP 200 con `conversation_id` y `message_id`
- **AND** quedó exactamente una fila nueva en `conversations`, una entrada de selección y una fila en
  `conversation_messages`
- _Verificación pytest:_ `test_post_query_with_a_granted_existing_area_returns_200_and_writes_the_turn`
  — test EXISTENTE, **cuerpo modificado**

#### Scenario: una repregunta con un área ajena en el body no responde 403

Contraparte de la regla de la repregunta: sin él, un handler que siga autorizando el body en el paso
1 pasa todos los escenarios de arriba, que no envían `conversation_id`.

- **GIVEN** una conversación propia con `[A:toda]` y un área `X` sin grants del sujeto
- **WHEN** `POST /query` con ese `conversation_id` y un body que declara `[X:toda]`
- **THEN** HTTP 200 contestada con el alcance persistido `[A:toda]`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_post_query_follow_up_with_a_foreign_area_in_the_body_is_not_403`

#### Scenario: el payload MUST NOT aceptar project_id como eje de autorización

Sin este escenario, una implementación que **siga aceptando** `project_id` y lo use para filtrar
—además del alcance— pasaría todos los escenarios de arriba: el eje viejo seguiría vivo y nadie lo
vería, que es exactamente la forma del defecto que este cambio existe para cerrar.

- **GIVEN** un JWT de un sujeto con el área `A` concedida
- **WHEN** `POST /query` con un alcance válido **y además** un `project_id` de una colección que el
  sujeto NO puede leer
- **THEN** el `project_id` no tiene ningún efecto sobre la autorización ni sobre el conjunto
  recuperado — la respuesta es la misma que sin ese campo
- **AND** en ninguna respuesta el `project_id` enviado aparece reflejado
- _Verificación pytest:_ `test_post_query_ignores_a_project_id_in_the_body`

### Requirement: delete-areas-rechaza-si-el-area-esta-en-uso

> **Decisión del usuario (2026-09-25), ya no un supuesto.** El borrado de un Área se **bloquea, no
> se cascadea**, ante cualquier vínculo real. La única excepción son las subáreas **sin** usuarios:
> son un dato informativo (`areas-folders-levels §subareas-son-informativas`) y se borran junto con
> el Área. La nota anterior ("Bloquea a `sdd-tasks`… preguntarle a Tekiio") queda resuelta por esta
> decisión.

> **Decisión del usuario (2026-09-28): los accesos no bloquean.** Las filas de `level_area_access`
> son **configuración, no contenido**: dejan de ser un motivo de rechazo y se borran junto con el
> Área. En este modelo un rol es un Área con sus 3 Niveles fijos, así que "eliminar un rol" es
> eliminar el Área; las Áreas de la carga inicial traen accesos configurados en sus Niveles y, antes
> de esta decisión, borrarlas exigía apagar a mano todos los accesos de los 3 Niveles.

`DELETE /areas/{area_id}` MUST autorizar con `require_org(crear_editar_eliminar_areas)`. Un
`area_id` inexistente o no visible bajo RLS MUST responder **404**, antes de evaluar cualquier eje.

MUST responder **409**, sin borrar nada, si el Área está en uso por cualquiera de estos ejes. Si
aplica más de uno, el `code` MUST ser el del **primero** en este orden:

| # | `code` | El Área está en uso si… |
|---|---|---|
| 1 | `usuario_asignado` | algún usuario tiene como Nivel uno de los 3 Niveles del Área |
| 2 | `subarea_con_usuarios` | algún usuario tiene como subárea una subárea del Área |
| 3 | `carpeta_drive` | alguna de sus 3 carpetas tiene un link de Drive guardado (verificado o no) |
| 4 | `documentos` | existe algún documento en sus carpetas, **activo o borrado lógicamente** |
| 5 | `sincronizacion` | existe estado o historial de sincronización de Drive que nombra alguna de sus carpetas (incluida la carpeta de origen de un documento suspendido) |
| 6 | `conversaciones` | existe alguna fila de `conversation_scope_entries`, **de cualquier dueño**, con `area_id` = el Área —como área completa o por alguna de sus carpetas— |

La procedencia por turno (`conversation_messages.source_collection_ids`) **no** es un eje de esta
tabla y no bloquea el borrado: no lleva FK, y un turno que cita una colección borrada queda oculto
para todo lector (`conversation-persistence
§cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`).

**Ninguna** fila de `level_area_access` es un eje: ni las del sujeto Admin, ni las cuyo sujeto es un
Nivel del Área, ni las de un Nivel de **otra** Área cuyo destino es el Área. Los valores
`acceso_propio` y `acceso_cruzado` MUST NOT existir en el conjunto cerrado del `code`.

**Contrato del 409.** El cuerpo MUST ser `application/problem+json` con
`type="https://mobeats.io/problems/area-in-use"`, `status=409`, un `detail` **fijo** (el mismo para
todos los ejes) y el miembro de extensión `code` con un valor del conjunto cerrado de la tabla más
`en_uso` (siete valores). MUST NOT incluir conteos, ids, nombres de usuario ni de conversación, ni el nombre de una
restricción de la base.

**Red de seguridad.** Si la evaluación de los ejes no ve un vínculo y el borrado lo encuentra por
integridad referencial, MUST responder 409 con el mismo contrato y MUST NOT responder 500: una
violación de `conversation_scope_entries_area_id_org_id_fkey` —la única restricción del conjunto de
FKs de conversación que reconoce el borrado de área (`_CONVERSATION_FOREIGN_KEYS`)— MUST responder
`code="conversaciones"` (las conversaciones
son visibles sólo para su dueño, así que la evaluación no ve las ajenas); cualquier otra violación de
FK MUST responder `code="en_uso"`. En ambos casos no queda nada borrado.

**Concurrencia.** Una escritura concurrente que cree un vínculo MUST NOT terminar ni en un Área
borrada con el vínculo huérfano ni en un 500: o el borrado responde 409, o el vínculo falla.

Si ningún eje aplica, MUST borrar en la misma transacción el Área, sus 3 carpetas, sus 3 Niveles,
sus subáreas (todas sin usuarios a esta altura), las filas de `platform_permission_grants` de esos
Niveles y **toda** fila de `level_area_access` que cumpla alguna de estas dos condiciones, y
responder 204:

- su sujeto es uno de los 3 Niveles del Área, sea cual sea su destino (el Área misma u otra); o
- su destino es el Área, sea cual sea su sujeto (el Admin o un Nivel de otra Área).

Las filas de `level_area_access` de un Nivel de otra Área cuyo destino **no** es el Área MUST NOT
tocarse, ni las del Admin sobre otras Áreas. Las filas cuyo sujeto es un Nivel del Área MUST
borrarse **antes** que los Niveles: la FK `level_area_access → area_levels` no declara `ON DELETE`.

**Qué pierde el usuario (declarado).** El borrado elimina configuración de **otras** Áreas: los
accesos que sus Niveles tenían sobre el Área borrada. No se recuperan al volver a crear un Área con
el mismo nombre. Ningún usuario pierde acceso resuelto a contenido que siga existiendo: nadie tiene
asignado un Nivel del Área (eje 1) y sus carpetas no tienen documentos (eje 4). La confirmación de
la UI MUST avisarlo (`areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo`).

**Oráculo declarado.** `code="conversaciones"` revela a quien tiene
`crear_editar_eliminar_areas` que existe al menos una conversación de alguien sobre el Área; no
revela cuántas, de quién ni su contenido. Se acepta: es el motivo que el usuario necesita para
entender el rechazo.

(Previously: el eje 6 decía *"existe alguna conversación que nombra una de sus carpetas o que tiene
al Área como scope `area`"* —la carpeta vía `conversations.collection_id`, columna retirada en
`consulta-multi-area-coleccion`, y el área vía `conversations.area_id`—, y la red de seguridad
nombraba "la FK de `conversations` hacia las carpetas o hacia el Área". Antes: ocho ejes, con
`acceso_propio` y `acceso_cruzado` en las posiciones 2 y 3, y el borrado sólo alcanzaba las filas de
`level_area_access` del sujeto Admin sobre el Área; y antes tres ejes, 409 sin motivo legible, sin
borrar subáreas y sin red de seguridad.)

#### Scenario: borrar un Área sin ningún uso responde 204 y no deja rastro

- **GIVEN** un Área recién creada, sin usuarios asignados y sin ninguna fila de `level_area_access`
  que la mencione salvo las del Admin
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 204, y el Área, sus carpetas, sus Niveles y los grants del Admin sobre ella ya no existen
- _Verificación pytest:_ `test_delete_areas_without_use_returns_204` (`test_areas_write_surface.py`) — EXISTENTE

#### Scenario: los accesos de nivel se borran con el Área, y sólo ésos

- **GIVEN** un Área `T` con un acceso de su Nivel 1 hacia `T` y uno de su Nivel 2 hacia otra Área
  `M`; un acceso de un Nivel de `M` hacia `T`; un acceso de ese mismo Nivel de `M` hacia una tercera
  Área `F`, y uno de otro Nivel de `M` hacia `M`; y las filas del Admin sobre las tres Áreas
- **WHEN** `DELETE /areas/{T}`, como `mobeats_app` bajo RLS
- **THEN** HTTP 204, y de `level_area_access` desaparecen **exactamente** los tres primeros accesos y
  las 3 filas del Admin sobre `T`
- **AND** siguen existiendo los accesos de `M` hacia `F` y hacia `M`, y las 6 filas del Admin sobre
  `M` y `F`
- _Verificación pytest (integración):_
  `test_delete_areas_deletes_the_level_grants_of_its_levels_and_those_targeting_it`
  (`test_areas_write_surface.py`)

#### Scenario: con accesos y un eje que sigue bloqueando, gana el eje y no se borra ningún acceso

- **GIVEN** un Área con un acceso propio, un acceso de otra Área que la apunta y un usuario asignado
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code="usuario_asignado"`, y el conjunto de filas de `level_area_access` de
  la organización es idéntico al de antes
- _Verificación pytest (integración):_
  `test_delete_areas_with_grants_is_still_blocked_by_a_remaining_axis_and_keeps_them`
  (`test_areas_write_surface.py`)

#### Scenario: un Área con subáreas sin usuarios se borra junto con ellas

- **GIVEN** un Área sin uso con dos subáreas y ningún usuario apuntando a ellas
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 204, y ni el Área ni sus dos subáreas existen
- _Verificación pytest:_ `test_delete_areas_deletes_its_subareas_without_users`

#### Scenario: cada eje bloquea con su propio code y no borra nada

- **GIVEN** un Área cuyo único vínculo es el del eje `E` de la tabla (uno por caso, los seis; el eje
  6 probado con una selección que la nombra como área completa y con otra que nombra sólo una de sus
  carpetas)
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code = E`, y el Área, sus carpetas, sus Niveles y sus subáreas siguen existiendo
- _Verificación pytest (integración, uno por eje):_ `test_delete_areas_blocked_by_assigned_user`
  (EXISTENTE), `test_delete_areas_blocked_by_a_subarea_with_users`,
  `test_delete_areas_blocked_by_a_linked_drive_folder`, `test_delete_areas_blocked_by_documents_even_soft_deleted`,
  `test_delete_areas_blocked_by_sync_state_or_history`,
  `test_delete_areas_blocked_by_a_selection_naming_one_of_its_folders` (**reapuntado** desde
  `test_delete_areas_blocked_by_an_own_conversation_in_its_folder`, cuyo fixture usaba
  `conversations.collection_id`) y `test_delete_areas_blocked_by_an_area_scoped_conversation`
  (**fixture modificado**: una entrada de área completa)

#### Scenario: con varios ejes, gana el de mayor prioridad

- **GIVEN** un Área con un usuario asignado, un link de Drive y un documento
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code="usuario_asignado"`
- **AND** sin el usuario, el mismo caso responde `code="carpeta_drive"`
- _Verificación pytest:_ `test_delete_areas_reports_the_highest_priority_reason`

#### Scenario: una conversación ajena, invisible para el admin, bloquea por la red de seguridad

- **GIVEN** un Área cuya carpeta `P` es nombrada por la selección de una conversación de **otro**
  usuario, y otra Área nombrada como área completa por una conversación ajena
- **WHEN** el admin hace `DELETE /areas/{id}` sobre cada una
- **THEN** HTTP 409 con `code="conversaciones"` en las dos, sin 500, y nada fue borrado
- _Verificación pytest (integración, `mobeats_app` + RLS real — requiere Docker y
  `KB_REQUIRE_INTEGRATION=1`):_ `test_delete_areas_blocked_by_another_owners_conversation_via_the_foreign_key`
  — test EXISTENTE, **fixture modificado** (entradas de selección en vez de `collection_id`/`area_id`;
  mata al mutante que deja el nombre de la FK fuera del frozenset)

#### Scenario: un turno que cita una carpeta del Área no bloquea su borrado

- **GIVEN** un Área sin ningún uso de la tabla —ninguna selección la nombra y sus fuentes ya no
  existen, ni siquiera borradas lógicamente—, y un turno de una conversación General cuyo
  `source_collection_ids` incluye una de sus colecciones
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 204, y la lectura siguiente de esa conversación muestra el turno oculto
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_turn_provenance_does_not_block_area_deletion`

#### Scenario: una violación de FK no mapeada responde en_uso, nunca 500

- **GIVEN** una violación de FK durante el borrado cuya restricción no es
  `conversation_scope_entries_area_id_org_id_fkey`
- **WHEN** `DELETE /areas/{id}`
- **THEN** HTTP 409 con `code="en_uso"` y el `detail` fijo, sin el nombre de la restricción
- _Verificación pytest:_ `test_delete_areas_maps_an_unknown_foreign_key_violation_to_en_uso`

#### Scenario: el 409 lleva el type propio y un code del conjunto cerrado por HTTP

- **GIVEN** un Área bloqueada por cualquier eje
- **WHEN** `DELETE /areas/{id}` a través de la app con sus handlers registrados
- **THEN** HTTP 409, `type="https://mobeats.io/problems/area-in-use"`, `code` en el conjunto cerrado
- **AND** el cuerpo no contiene ningún número ni ningún id
- **AND** el conjunto cerrado tiene siete valores, en el orden de la tabla más `en_uso`, sin
  `acceso_propio` ni `acceso_cruzado`
- _Verificación pytest:_ `test_area_in_use_error_maps_to_409_with_its_type_and_code`
  (`tests/unit/test_rfc7807_handlers.py`; quitar el registro del handler MUST ponerlo en rojo) y
  `test_area_in_use_priority_lists_the_six_axes_in_spec_order` (`tests/unit/services/test_area_deletion.py`)

#### Scenario: las filas del Área quedan bloqueadas antes de evaluar los ejes

- **GIVEN** un Área sin uso
- **WHEN** `DELETE /areas/{id}` mientras se registran las sentencias SQL de la transacción
- **THEN** la sentencia que bloquea el Área, sus Niveles, sus subáreas y sus carpetas precede a la
  evaluación de los ejes y a todo `DELETE`
- _Verificación pytest (integración):_ `test_delete_areas_locks_its_rows_before_evaluating_use`
  (listener `before_cursor_execute`; la concurrencia real queda cubierta además por la red de seguridad)

#### Scenario: un area_id inexistente es 404, no 409

- **GIVEN** un administrador con el permiso
- **WHEN** `DELETE /areas/{id}` con un id que no existe
- **THEN** HTTP 404
- _Verificación pytest:_ `test_delete_areas_unknown_id_returns_404_not_409` (`test_areas_write_surface.py`) — EXISTENTE

#### Scenario: un area_id mal formado es 422, no 500

- **GIVEN** un administrador con el permiso
- **WHEN** `DELETE /areas/{id}` con un id que no es UUID
- **THEN** HTTP 422 que nombra `area_id`, sin abrir una sesión de base de datos
- _Verificación pytest:_ `test_delete_areas_malformed_area_id_returns_422_without_touching_the_database`
  (`tests/unit/test_areas_router.py`). El resto de las rutas con id en el path sigue la misma regla:
  `los-ids-de-ruta-de-areas-y-roles-son-uuid-en-el-borde`.

#### Scenario: un escritor concurrente espera los bloqueos del borrado

- **GIVEN** un `DELETE /areas/{id}` detenido después de su último `FOR UPDATE`, con la transacción abierta
- **WHEN** otra transacción, como `mobeats_app` bajo RLS, asigna un usuario a un Nivel de esa Área
- **THEN** esa transacción aparece esperando un bloqueo (`wait_event_type = 'Lock'` en
  `pg_stat_activity`, leído desde una conexión `AUTOCOMMIT`)
- **AND** si el borrado confirma (204), la asignación termina en violación de FK y ningún usuario
  queda en un Nivel inexistente; si el borrado se rechaza (409), la asignación se completa
- _Verificación pytest (integración):_ `test_delete_areas_makes_a_concurrent_writer_wait_for_its_row_locks`
  (`tests/integration/test_area_deletion.py`; quitar el `FOR UPDATE` MUST ponerlo en rojo)
