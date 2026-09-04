# Delta: conversation-endpoints

> **Cambio:** `areas-niveles-proyectos-mvp1`, **PR3c** (el eje de identidad de `conversations`).
>
> **Este delta no estaba en el plan y es obligatorio.** `design.md` Addendum 1 decide mover el eje de
> identidad de `conversations` de `(id, collection_id)` a `(id)` bajo la RLS de `owner_user_id` que ya
> existe, porque una conversación en modo General tiene `collection_id IS NULL` y el par la vuelve
> ilegible, incontinuable, inrenombrable, imborrable e incompartible para su propio dueño. Tres
> requirements normativos vigentes dicen lo contrario. `apply` se bloqueó en vez de ejecutar: escribir
> el código antes que el spec habría dejado el **séptimo** MUST colgado de este repo.
>
> **Secciones NO normativas de este delta:** `Nota de detección` y `Alcance: lo que este delta NO toca`.

## Nota de detección (NO normativo)

`apply` mutó los **siete** predicados de identidad de `conversation_repository.py`, un eje por mutante,
con revert verificado por hash en las siete rondas (baseline `136 passed`, rc=0). **Seis de siete
sobreviven**: no existe ninguna cobertura del eje de colección para `_FIND_OWN_CONVERSATION_SQL`,
`_TOUCH_CONVERSATION_SQL`, `_GET_CONVERSATION_SQL`, `_RENAME_CONVERSATION_SQL`,
`_DELETE_CONVERSATION_SQL` ni `_FIND_OWN_FOR_SHARE_SQL`. El único mutante que muere es
`_DELETE_GATE_SQL`, y lo mata `test_delete_with_wrong_project_id_destroys_nothing_and_returns_404`,
que es exactamente el escenario del MUST que este delta modifica.

Consecuencia que fija el alcance de los escenarios de abajo: **sin escenarios nuevos, el movimiento
del eje se embarcaría casi entero invisible.** Cada requirement modificado trae su verificación con
nombre concreto y grepeable.

## Alcance: lo que este delta NO toca (NO normativo)

- ~~**El listado**~~ **RESUELTO en este mismo delta, unidad 3.5** (sección
  `El listado pasa a ser por persona`, más abajo). El párrafo original decía que la contradicción
  entre `ix_conversations_owner_activity` (keyeado por persona desde PR1) y el endpoint (por
  colección) necesitaba su propio delta; un delta por capability es UNO, así que entra acá.
- **La escritura** de `collection_id` (`_INSERT_CONVERSATION_SQL`, `_INSERT_SHARED_CONVERSATION_SQL`)
  no es identidad: puebla la columna de pertenencia y se conserva.
- **El 403 por `project_id` fuera de `claims.project_ids`** (`api-endpoints/proyecto-invisible-retorna-403`)
  no cambia: se resuelve antes de tocar la base y sigue siendo la frontera de membresía.

---

## RENAMED Requirements

### Requirement: compuerta-de-tres-ejes-con-for-update-antes-de-cualquier-statement-destructivo → compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo

(Reason: el nombre afirma un conteo de ejes que deja de ser cierto. La compuerta pasa a cerrar `id`
más los dos GUC de RLS, y dejar "tres ejes" en el slug sería la misma clase de defecto que este ciclo
ya corrigió al renombrar `el-eje-de-proyecto-no-lo-cubre-rls…`: un nombre stale que **contradice** el
cuerpo del requirement que titula.)
(Migration: bloque completo reescrito en `## MODIFIED Requirements` bajo el nombre nuevo. Las dos
referencias cruzadas vivas —ambas dentro de
`borrado-duro-de-conversacion-propia-devuelve-204-y-elimina-sus-turnos`— se actualizan en este mismo
delta. Las citas del slug viejo en `openspec/changes/archive/**` son registro histórico y MUST NOT
tocarse.)

### Requirement: listado-de-conversaciones-propias-por-proyecto-ordenado-por-actividad → listado-de-conversaciones-propias-por-persona-ordenado-por-actividad

(Reason: el slug afirma que el listado está particionado **por proyecto**, y eso deja de ser cierto
—y ya era falso contra otro delta de este mismo cambio, ver `El listado pasa a ser por persona`—.
Mismo criterio que el rename de arriba: un nombre stale que contradice el cuerpo del requirement que
titula es la clase de defecto que este ciclo ya corrigió dos veces.)
(Migration: bloque completo reescrito en `## MODIFIED Requirements` bajo el nombre nuevo. Las citas
vivas del slug viejo están en tres encabezados de archivos de test
—`tests/integration/test_conversation_endpoints.py:5`, `tests/unit/test_conversations_endpoint.py:5`,
`src/mobeats_kb/api/schemas/conversations.py:5`— y MUST actualizarse en el mismo commit. Las citas en
`openspec/changes/archive/**` son registro histórico y MUST NOT tocarse.)

---

## MODIFIED Requirements

### Requirement: compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo

La compuerta MUST ejecutarse **dentro de `session.begin()`** con un `SELECT … FOR UPDATE` que
identifique la fila por **`id`** y la acote por los dos GUC de RLS (`org_id` y `owner_user_id`, vía la
política `tenant_owner_isolation_conversations`). El `SELECT` aterriza en ninguna fila si falla
cualquiera de esos ejes — la compuerta devuelve `None` inmediatamente sin ejecutar ningún `DELETE`.

La compuerta MUST NOT filtrar por `collection_id` ni por `project_id`, y **el `DELETE` del padre MUST
llevar exactamente el mismo predicado de identidad que la compuerta**. La simetría es normativa: es
la propiedad, no el conteo de ejes, la que impide la pérdida de datos (ver el párrafo siguiente).
(Previously: la compuerta MUST filtraba sobre "las tres columnas de aislamiento: `id`, `project_id`
(directo) y los dos GUC", y el `DELETE` del padre repetía ese par.)

**Por qué sacar el eje de colección NO reintroduce la pérdida de datos que esta compuerta existe para
impedir.** El peligro que fijó `conversation-hard-delete` —y que su escenario
`test_child_delete_by_conversation_id_is_not_project_scoped` caracteriza— **no es el eje de colección:
es el DESAJUSTE entre las dos mitades del borrado.** `conversation_messages` no tiene columna de
colección —su FK es `(conversation_id, org_id, owner_user_id)` y la ausencia es deliberada—, así que el
`DELETE` de turnos **no puede** acotarse por colección. El bug era la asimetría: compuerta con el eje +
hija sin el eje ⇒ con un `collection_id` equivocado los turnos se destruyen, el padre no matchea, se
commitea la destrucción y se responde 404. Turnos destruidos, y al caller se le informa que no pasó
nada. Quitar el eje de **las dos** mitades **elimina** el desajuste en vez de reintroducirlo: la
compuerta matchea, los dos `DELETE` corren sobre la misma fila y el 204 es veraz. Lo que sigue cerrando
el borrado es la política, que filtra por `org_id` **y** por `owner_user_id`: una conversación borrable
por el caller es **suya** (ver `conversacion-invisible-por-rls-responde-404-no-403`, cuyo escenario
`test_other_owner_conversation_delete_returns_404_and_leaves_it_intact` pasa a ser la cobertura
principal de esa frontera).

**Costo aceptado, declarado explícitamente.** El `collection_id` del path deja de ser un eje de
autorización del borrado: el dueño puede borrar su conversación desde el path de cualquier colección de
la que sea miembro. Se acepta porque el recurso es propio y porque es la única forma de que una
conversación General —que no tiene colección— sea borrable. La membresía en `claims.project_ids` sigue
gateando el acceso a la ruta con 403.

**¿Por qué `FOR UPDATE` acá?** El puerto no ejecuta el generador de LLM, así que no hay wait extenso.
La compuerta aterrizaría el delete side por cinco segundos mientras el `/query` en otra conexión
sostiene un `FOR KEY SHARE` en la fila, y la serialización es lo que hace que DELETE-side 23503 sea
**imposible en práctica** — inalcanzable. El `FOR UPDATE` marca la invariante: la destrucción es
atómica respecto a cualquier lectura de la familia de la fila. MUST NOT simplificarse a sólo `SELECT`
sin el `FOR UPDATE`, aunque lo hiciera pasar una simple suite: hay una prueba dedicada del interlock
(la reverse-interleave, `test_delete_blocks_until_inflight_query_turn_commits_then_returns_204`), y ese
test **MUST NOT** morir cuando se mutea el `FOR UPDATE`.

**Tres statements, no dos.** El borrado sigue siendo compuerta + `DELETE` de turnos + `DELETE` del
padre. Colapsarlo a dos —borrar turnos y padre sin compuerta previa— sigue siendo una regresión de
pérdida de datos y no un refactor, por la misma razón de siempre: sin la compuerta, el `DELETE` de
turnos corre antes de saber si el padre es alcanzable.

404 es **levantada dentro de `session.begin()`** — la transacción se abre y se cierra sólo si la
compuerta matcheó. Así "compuerta matcheó, luego statement falló, luego commit ocurrió" es imposible:
todos los statements están en la transacción y si alguno falla el `begin()` automático revuelca.

#### Scenario: la compuerta retorna None cuando el id no existe

- **GIVEN** un UUID que no corresponde a ninguna fila
- **WHEN** se invoca `delete_own(conversation_id)` desde el adaptador
- **THEN** devuelve `None`
- **AND** ningún `DELETE` fue ejecutado
- _Verificación pytest:_ `test_delete_gate_miss_rolls_back_and_never_commits` — test EXISTENTE, sin cambios

#### Scenario: la compuerta ejecuta FOR UPDATE antes de cualquier destructivo

- **GIVEN** espías de statements ejecutados
- **WHEN** se invoca `delete_own` exitosamente
- **THEN** el primer statement es el `SELECT … FOR UPDATE`
- **AND** el segundo y tercero son los dos `DELETE`
- _Verificación pytest:_ `test_delete_executes_gate_before_any_destructive_statement` — test EXISTENTE, sin cambios

#### Scenario: las dos mitades del borrado llevan el mismo predicado de identidad

Este escenario es la guarda anti-desajuste, y existe porque es la propiedad que reemplaza al eje
retirado. Un futuro que devuelva `collection_id` a la compuerta sin devolverlo al `DELETE` del padre
—imposible en la hija— reintroduce exactamente el bug de destruir y responder 404.

- **GIVEN** los statements de borrado del adaptador de conversación
- **WHEN** se inspecciona el texto SQL de la compuerta y el del `DELETE` del padre
- **THEN** los dos identifican la fila por `id` y **ninguno** de los dos nombra `collection_id` ni
  `project_id`
- **AND** el `DELETE` de turnos identifica por `conversation_id` solo
- _Verificación pytest:_ `test_delete_gate_and_parent_delete_share_the_same_identity_predicate` — **a crear**

#### Scenario: borrar la propia conversación desde el path de otra colección devuelve 204 y destruye sólo esa fila

Reemplaza a `compuerta con project_id errado no destruye nada y responde 404`: bajo el eje nuevo ese
`DELETE` ya no es un miss, es un acierto. El escenario se **reapunta** al comportamiento nuevo en vez de
borrarse, para que el eje siga teniendo un matador.

- **GIVEN** un caller miembro de `col-1` y de `col-2`, con una conversación propia en `col-1` con tres
  turnos, y otra conversación propia en `col-2`
- **WHEN** `DELETE /projects/col-2/conversations/{id-de-col-1}`
- **THEN** HTTP 204 sin cuerpo
- **AND** después de que la transacción cerró, la conversación de `col-1` y sus tres turnos no existen
- **AND** la conversación de `col-2` sigue existiendo intacta
- _Verificación pytest:_ `test_delete_own_conversation_from_another_collection_path_returns_204_and_destroys_only_that_row`
  — **reapuntado** desde `test_delete_with_wrong_project_id_destroys_nothing_and_returns_404`

#### Scenario: una conversación General sin colección es borrable por su dueño

Es la razón por la que el eje se mueve: bajo el par `(id, collection_id)` ninguna fila con
`collection_id IS NULL` matchea, así que la compuerta devolvía `None` y el dueño recibía 404 sobre su
propia conversación.

- **GIVEN** una conversación propia con `scope_kind = 'general'` y `collection_id IS NULL`, con dos turnos
- **WHEN** `DELETE /projects/{cualquier-colección-del-caller}/conversations/{id}`
- **THEN** HTTP 204 sin cuerpo
- **AND** la conversación y sus dos turnos no existen
- _Verificación pytest:_ `test_delete_a_general_conversation_with_null_collection_returns_204` — **a crear**

---

### Requirement: borrado-duro-de-conversacion-propia-devuelve-204-y-elimina-sus-turnos

`DELETE /projects/{project_id}/conversations/{conversation_id}` MUST realizar borrado duro —sin
`deleted_at`— de la conversación propia y todos sus turnos en una transacción única, responder HTTP
**204 sin cuerpo**, y responder **404 para desconocida/ajena/ya borrada** (indistinguible) e
**indistinguible** de inexistente.

El borrado MUST ser **acotado por compuerta de identidad** (ver `compuerta-de-identidad…`) y consistir
en exactamente tres statements ordenados en una sola transacción — **NO `ON DELETE CASCADE`** (ver
razón en `compuerta-de-identidad…`). La compuerta ejecuta un `SELECT … FOR UPDATE`, no deja registros
visibles si hay desacuerdo. El `RETURNING id::text` MUST devolver el id leído de la fila, no el
parámetro del cliente.

La conversación se identifica por `conversation_id` bajo la RLS de propietario. El `project_id` del
path MUST seguir usándose para autorizar la ruta (membresía en `claims.project_ids` ⇒ 403 si falta),
pero MUST NOT participar del predicado de identidad del borrado.
(Previously: el borrado MUST era "acotado por compuerta de tres ejes", y el `project_id` del path
formaba parte del predicado de identidad.)

#### Scenario: borrado de conversación propia devuelve 204 y la elimina junto a sus turnos

- **GIVEN** un JWT con rol `analyst` y una conversación propia con tres turnos
- **WHEN** `DELETE /projects/proj-1/conversations/{id}`
- **THEN** HTTP 204 sin cuerpo
- **AND** después de que la transacción cerró, la conversación y sus tres turnos no existen
- _Verificación pytest:_ `test_delete_own_conversation_returns_204_and_removes_it_from_list_and_detail`
  — test EXISTENTE, sin cambios

#### Scenario: borrado de conversación inexistente responde 404

- **GIVEN** un JWT válido y un UUID que no corresponde a ninguna fila
- **WHEN** `DELETE /projects/proj-1/conversations/{uuid-inexistente}`
- **THEN** HTTP 404 en formato `application/problem+json`
- _Verificación pytest:_ `test_second_delete_of_same_conversation_returns_404` — test EXISTENTE, sin cambios

---

### Requirement: compartir-conversacion-copia-verificando-acceso-del-destinatario-a-la-collection

`POST /projects/{project_id}/conversations/{conversation_id}/share` MUST autorizar con
`require("compartir_conversaciones")` —el permiso de plataforma que
`conversation-sharing-area-level §sin-permiso-de-compartir-la-accion-no-existe` ya exige— sobre la
conversación propia del llamante, y MUST recibir un `recipient_user_id`. La conversación origen la
acota la RLS de propietario, no el permiso: sin `compartir_conversaciones` la respuesta es 403, y
sobre una conversación ajena es 404 (ver el escenario de abajo).

**La colección que gobierna el compartir MUST leerse de la FILA ORIGEN, nunca del path.** La lectura
que resuelve la conversación propia para compartir MUST proyectar su `collection_id` junto con `id` y
`title`. Con ese valor, y **no** con el `project_id` del path, el endpoint MUST:

1. verificar que el destinatario tenga acceso efectivo a la colección de la fila origen (resuelto vía
   `identity-provisioning`); si no lo tiene, MUST rechazar con 403 y **no insertar ninguna fila**;
2. escribir el `collection_id` de la copia.

Esta comprobación es de autorización, no de forma: la FK `(collection_id, org_id)` se satisface con
cualquier colección del org, así que sin ella compartir sería una escalada de privilegio silenciosa
(R11).

**Por qué el path deja de servir, y por qué esto es una frontera de sensibilidad.** Bajo el eje viejo,
la lectura por el par `(id, collection_id)` forzaba que el path fuera igual a la colección de la fila,
y usar el path era seguro por accidente. Con la identidad en `id` solo, ese acople desaparece: un
sharer con acceso a `HIGH` y a `LOW`, y un destinatario con acceso sólo a `LOW`, podrían hacer
`POST /projects/LOW/conversations/{id-que-vive-en-HIGH}/share` — la lectura matchearía por `id`, el
chequeo del destinatario se haría contra `LOW`, y la copia aterrizaría en `LOW` **con el contenido de
`HIGH`**. Es una **degradación de sensibilidad**: contenido de una colección que el destinatario nunca
tuvo concedida. Leer la colección de la fila origen la cierra en las dos puntas —autorización y
destino— con un solo valor.

Una conversación General (`collection_id IS NULL`) no tiene colección que verificar; su compartir lo
gobierna `conversation-sharing-area-level` y MUST NOT resolverse tomando el path como sustituto.

Al éxito: MUST crear una conversación nueva con `owner_user_id` = destinatario, `shared_by_user_id` =
dueño original, `title` verbatim, `collection_id` = el de la fila origen, y todos los turnos existentes
copiados preservando `turn_index` (ver
`compartir-copia-preserva-la-secuencia-de-turn-index-sin-reusar-el-writer-normal` en
`conversation-persistence`). MUST responder HTTP 201 con el `id` de la copia. El original MUST NOT
modificarse.
(Previously: el endpoint verificaba el acceso del destinatario contra el `project_id` del **path** y la
copia se creaba en la colección del path; el requirement no decía de dónde salía el `collection_id` de
la copia porque el par de identidad lo hacía coincidir por construcción; y la autorización se enunciaba
como `Action.READ`, un enum retirado por PR2b que no tiene traducción literal — el permiso nombrado que
lo reemplaza ya estaba exigido por `conversation-sharing-area-level` y ya está en el código.)

#### Scenario: compartir a un destinatario con acceso a la collection crea la copia

- **GIVEN** una conversación propia de A en `col-1`, y B con grant efectivo sobre `col-1`
- **WHEN** A comparte con B
- **THEN** HTTP 201, existe una copia con `owner_user_id = B`, `shared_by_user_id = A`
- **AND** la conversación original de A no cambió
- _Verificación pytest (integración):_ `test_share_conversation_with_recipient_having_project_access_creates_copy`
  — test EXISTENTE, sin cambios

#### Scenario: compartir a un destinatario sin acceso a la collection es rechazado y no inserta nada

- **GIVEN** una conversación propia de A en `col-1`, y B **sin** `col-1` en su conjunto efectivo
- **WHEN** A intenta compartir con B
- **THEN** HTTP 403
- **AND** cero filas nuevas en `conversations` y `conversation_messages`
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación):_
  `test_share_conversation_to_recipient_without_project_access_rejected_and_writes_nothing` — test
  EXISTENTE, sin cambios

#### Scenario: compartir desde el path de una colección más baja no degrada la sensibilidad de la copia

Frontera de sensibilidad. Este escenario existe porque el defecto que fija es invisible para toda la
suite actual: los dos escenarios de arriba usan un path que coincide con la colección de la fila, así
que pasan igual con la implementación correcta y con la incorrecta.

- **GIVEN** A con acceso a `HIGH` y a `LOW`, una conversación propia de A **en `HIGH`**, y B con acceso
  efectivo **sólo a `LOW`**
- **WHEN** A hace `POST /projects/LOW/conversations/{id-en-HIGH}/share` con `recipient_user_id = B`
- **THEN** HTTP 403 — el acceso del destinatario se evaluó contra `HIGH`, la colección de la fila
  origen, no contra `LOW`
- **AND** cero filas nuevas en `conversations` y `conversation_messages`
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación):_
  `test_share_from_a_lower_collection_path_does_not_downgrade_the_copy` — **a crear**

#### Scenario: el collection_id de la copia sale de la fila origen, no del path

Control positivo del anterior: sin él, una implementación que rechace todo con 403 lo pasaría.

- **GIVEN** A con acceso a `col-1` y `col-2`, una conversación propia de A **en `col-1`**, y B con
  acceso efectivo a `col-1` y a `col-2`
- **WHEN** A hace `POST /projects/col-2/conversations/{id-en-col-1}/share` con `recipient_user_id = B`
- **THEN** HTTP 201
- **AND** la copia de B tiene `collection_id = col-1` — el de la fila origen, **no** `col-2`
- _Verificación pytest (integración):_ `test_share_copy_takes_collection_id_from_the_source_row_not_the_path`
  — **a crear**

#### Scenario: el destinatario puede continuar su copia sin afectar el original

- **GIVEN** una copia recién compartida a B
- **WHEN** B hace `POST /query` con el `conversation_id` de la copia
- **THEN** el turno nuevo se agrega a la copia de B
- **AND** la conversación original de A no gana ningún turno
- _Verificación pytest:_ `test_recipient_can_continue_shared_copy_without_affecting_original` — test
  EXISTENTE, sin cambios

#### Scenario: compartir una conversación ajena responde 404, no 403

- **GIVEN** dos personas de la misma org, y una conversación del dueño B
- **WHEN** A intenta compartir el `conversation_id` de B
- **THEN** HTTP 404 (invisible bajo RLS, mismo criterio que
  `conversacion-invisible-por-rls-responde-404-no-403`)
- _Verificación pytest:_ `test_share_foreign_conversation_returns_404` — test EXISTENTE, sin cambios

---

## El listado pasa a ser por persona (NO normativo — fundamento de los dos bloques que siguen)

**La decisión de producto ya estaba tomada; lo que faltaba era escribirla en el spec.**
`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md` la fija tres veces:

- `:99` — *"Un proyecto puede agrupar conversaciones de **distintas áreas** — no está atado a una sola."*
- `:106-107` (UC-P4) — al eliminar un proyecto *"las conversaciones vuelven al **historial general del
  usuario**, intactas."*
- `:131-132` (UC-P3) — al quitar una conversación de un proyecto *"**persiste** en el historial general."*

**El historial es POR PERSONA.** Y esto no es un hueco del modo General: contradice el listado actual
para **todas** las conversaciones, porque un proyecto que agrupa conversaciones de distintas áreas no
puede devolverlas a un historial particionado por colección.

**Tres cosas que este delta encontró y que refuerzan que se resuelve del lado del listado, no del índice:**

1. **La contradicción ya no es índice-vs-endpoint: es delta-vs-spec-vivo, dentro de este mismo cambio.**
   `conversation-persistence §indices-de-actividad-en-forma-final-por-persona-y-por-proyecto-personal`
   —requirement **ADDED por este cambio**— dice literalmente *"La clave MUST NOT incluir ningún eje de
   agrupamiento: el historial del MVP1 es por **persona** y abarca todas las áreas y el modo General,
   así que un índice keyeado por colección no puede servirlo"*, y su escenario
   `test_list_conversations_plan_scans_activity_index_without_aggregate_node` afirma que **el listado**
   camina ese índice. `conversation-endpoints:118-121` dice *"el aislamiento es por persona **y** por
   proyecto"*. Al archivar quedaban los dos vivos y opuestos.
2. **Medido por `apply`:** `_LIST_CONVERSATIONS_SQL` filtra `WHERE c.collection_id = :collection_id`,
   así que una fila con `collection_id IS NULL` no aparece en **ningún** listado. Sumado a que
   `/query` MUST NOT inventar un `collection_id` (ver el delta de `query-answering`), sin este bloque
   la unidad 3.5 crearía conversaciones que el usuario pierde al recargar la página.
3. **La premisa de `rutas-de-conversacion-anidadas-bajo-projects` dejó de ser cierta.** Ese
   requirement justifica el anidado diciendo que una ruta sin `project_id` en el path daría *"403
   sistemático salvo construyendo maquinaria RBAC nueva que consulte la base antes de autorizar"*.
   Esa maquinaria **ya existe**: `require_scope()` resuelve el `AccessProfile` contra la base antes
   de autorizar y MUST NOT exigir un `project_id`. Es la cuarta instancia de MUST colgado que este
   delta cierra, y el brief no la listaba.

**El filtro por colección SOBREVIVE, y deja de ser partición.** Se reencuadra en vez de borrarse: la
pantalla de un área lo sigue necesitando, y el escenario que hoy fija la disyunción entre dos
proyectos verifica una propiedad real —**que el filtro efectivamente filtre**— que no se puede perder
(ADR-040 Enmienda 1 pto. 2). Lo que se pierde es sólo la afirmación de que **no existe** ninguna vista
sin colección.

`require_org()` **NO** sirve para la ruta sin colección: es admin-only (`rbac.py:491`, *"403 si el
sujeto no es Admin"*), y encerraría el propio historial de un Miembro detrás de un permiso de
administración. `require()` fail-cierra sin `project_id`, y relajarlo está prohibido. Queda
`require_scope()`, que es exactamente la hermana que `general-query-scope` designó para esto.

---

### Requirement: rutas-de-conversacion-anidadas-bajo-projects

Las rutas de conversación MUST estar anidadas bajo `/projects/{project_id}`, **salvo el listado de la
persona**, que MUST existir además sin colección en el path:

| Método y ruta | Auth |
|---|---|
| `GET /conversations` | `require_scope()`, sin permiso nombrado |
| `GET /projects/{project_id}/conversations` | `require()`, sin permiso nombrado |
| `GET /projects/{project_id}/conversations/{conversation_id}` | `require()`, sin permiso nombrado |
| `PATCH /projects/{project_id}/conversations/{conversation_id}` | `require()`, sin permiso nombrado |
| `DELETE /projects/{project_id}/conversations/{conversation_id}` | `require()`, sin permiso nombrado |

**Que las cuatro anidadas no exijan permiso nombrado NO es una nota de desvío por ruta: es una regla
única.** El vocabulario vigente de autorización son las cuatro factories —`require(permiso)`,
`require_org(permiso)`, `require_admin_subject()`, `require_scope(permiso opcional)`— y en las cuatro
anidadas la demanda MUST ser `require()` **sin** permiso nombrado: la pertenencia de la colección del
path al conjunto resuelto es la decisión de autorización completa, y la frontera del recurso es la RLS
de propietario (`org_id` + `owner_user_id`).

El argumento que sostiene la regla **sobrevive entero** y sigue siendo correcto: consultar, renombrar o
borrar **lo propio** MUST NOT exigir un permiso de escritura ni de borrado. Un sujeto que sólo puede
leer contenido tiene conversaciones, las nombra y las borra; gatearlas con una capacidad lo dejaría con
conversaciones imborrables e irrenombrables. Es el mismo criterio —qué acota el radio, no qué enum se
nombra— que fija `radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` más abajo.

La razón del anidado sigue siendo **mecánica, no estética**: `_resolve_project_id`
(`api/dependencies/rbac.py`) resuelve el `project_id` de path o body, y un `project_id` ausente
produce un 403 explícito, fail-closed, garantizado por el guardrail
`test_no_protected_endpoint_allows_optional_project_id`. Anidar reusa el precedente ya probado
`GET /projects/{project_id}/sources` y **no toca RBAC**.

**La excepción del listado por persona, y por qué ya no exige maquinaria nueva.** Una conversación en
modo General no tiene colección, así que **ninguna** ruta anidada puede listarla: no hay valor legal
para el segmento. Ese listado MUST autorizarse con `require_scope()`, que no resuelve ni exige un
`project_id` en ningún lado del request y resuelve el `AccessProfile` contra la base antes de
autorizar. `require()` MUST NOT usarse ahí (fail-cierra sin `project_id`, y relajarlo está prohibido)
y `require_org()` MUST NOT usarse ahí (es admin-only y encerraría el historial propio de un Miembro
detrás de un permiso de administración). La frontera del listado es RLS por `owner_user_id`, no una
decisión de autorización sobre una colección.
(Previously: las rutas eran **cuatro** y todas MUST empezaban con `/projects/{project_id}/`, con el
fundamento de que una ruta sin `project_id` en el path *"daría 403 sistemático salvo construyendo
maquinaria RBAC nueva que consulte la base antes de autorizar"* — maquinaria que `require_scope()`
ya provee. Además, la columna **Auth** enunciaba las cuatro anidadas como `Action.READ` y delegaba el
fundamento a `autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones`: el enum `Action` fue
retirado por PR2b —`grep "class Action" apps/backend/src/` devuelve cero, verificado—, así que la tabla
mezclaba vocabulario vigente en su primera fila con vocabulario inexistente en las otras cuatro. El
requirement delegado sigue VIVO con el enum en su propio slug y necesita su propio cambio; deja de
citarse como fuente del fundamento, que queda enunciado arriba en términos vigentes.)

El router MUST cablearse con `include_router` en `api/main.py`. El guardrail de `project_id` opcional
MUST seguir en verde sin modificarse, y el guardrail generalizado —todo endpoint protegido usa
exactamente una de `require()` / `require_org()` / `require_admin_subject()` / `require_scope()`,
nunca ninguna— MUST cubrir la ruta nueva.

#### Scenario: las rutas anidadas siguen registradas bajo el prefijo de proyecto

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas registradas
- **THEN** existen las cuatro rutas anidadas de conversación —incluido el `DELETE`— y todas empiezan
  con `/projects/{project_id}/`
- _Verificación pytest:_ `test_conversation_routes_are_nested_under_projects` — test EXISTENTE,
  **cuerpo modificado**: enumera las cuatro anidadas y MUST NOT afirmar que son todas las rutas de
  conversación

#### Scenario: existe un listado de conversaciones sin colección en el path

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas registradas
- **THEN** existe `GET /conversations`, sin ningún segmento de colección
- **AND** su dependencia de autorización es `require_scope()`, no `require()` ni `require_org()`
- _Verificación pytest:_ `test_person_scoped_conversation_list_route_exists_without_a_collection_segment`
  — **a crear**

#### Scenario: el listado por persona no exige ser administrador

Este escenario existe porque el modo de falla es silencioso en la dirección equivocada: cablear la
ruta con `require_org()` la deja verde para quien la escribe —que suele probar con un token de
admin— y 403 para todos los demás.

- **GIVEN** un JWT de un Miembro de área **sin** ningún permiso de administración, con una
  conversación propia
- **WHEN** `GET /conversations`
- **THEN** HTTP 200 y la conversación aparece
- _Verificación pytest:_ `test_person_scoped_list_does_not_require_an_admin_subject` — **a crear**

#### Scenario: el guardrail de project_id opcional sigue en verde

- **GIVEN** las rutas de conversación después de este cambio, incluida la no anidada
- **WHEN** corre el guardrail existente sobre todos los endpoints protegidos
- **THEN** pasa sin modificaciones: ninguna ruta admite `project_id` opcional
- _Verificación pytest (existente, sin renombrar):_ `test_no_protected_endpoint_allows_optional_project_id`

---

### Requirement: listado-de-conversaciones-propias-por-persona-ordenado-por-actividad

`GET /conversations` MUST devolver HTTP 200 con la proyección angosta de la capacidad
`conversation-persistence`: cada elemento con exactamente `id`, `title`, `updated_at`,
`message_count`, `project_id` —el agrupador personal, `null` cuando la conversación no está
agrupada—, `scope_kind`, `area_id` y `area_name` —el eje de scope; los dos últimos `null` en modo
General—, ordenados por `updated_at DESC` — y el orden lo mantiene la base, no el cliente. El mismo
esquema es el cuerpo del renombrado (`PATCH`), que devuelve esa misma proyección.

**El eje de scope viaja porque la pantalla lo muestra por fila, y sin él no es construible.** El
historial del sidebar y el detalle de proyecto rotulan **cada** conversación con su área (Figma
`2395:20846`). `area_name` MUST resolverse del lado del servidor, en la misma consulta, con el
`LEFT JOIN` que fija `conversation-persistence`: el cliente **no puede** resolverlo contra un
catálogo, porque el único que existe (`GET /areas`) está gateado contra un permiso de Admin
(`api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas`) y el sidebar lo usa todo
usuario. Resolverlo acá cuesta **cero** requests extra: la etiqueta llega en la misma respuesta que
la fila.

**`area_name` MUST estar presente siempre, con `null` en modo General.** MUST NOT omitirse ni venir
ausente: un campo ausente hace indistinguible "no tiene área" de "el servidor no lo mandó", que es
el mismo criterio por el que `project_id` es `null` explícito y no opcional.

**El nombre del PROYECTO no viaja, y es deliberado.** La fila lleva `project_id` y el cliente
resuelve su nombre contra el catálogo que ya carga: los proyectos personales son del propio
solicitante, así que ese catálogo es completo **por construcción** y no necesita un permiso que un
Miembro no tenga. Es la asimetría con `area_name`, y la razón es la alcanzabilidad del catálogo, no
una preferencia de estilo.

El parámetro `limit` MUST tener default y **máximo duro**, siguiendo el precedente `top_k`
(`gt=0, le=100`): fuera de rango MUST responder 422 en `application/problem+json`. No hay techo de
turnos ni paginación por cursor en este lote (Q5, diferido con razón registrada).

**El aislamiento es POR PERSONA.** La lista MUST contener todas las conversaciones cuyo
`owner_user_id` es el `sub` del solicitante, **cualquiera sea su scope**: de un área concreta, del
modo General (`collection_id IS NULL`) o agrupadas en un Proyecto personal. La respuesta MUST NOT
incluir conversaciones de otro dueño, ni siquiera dentro de la misma organización. Es el *historial
general del usuario* que UC-P3 y UC-P4 nombran como el lugar al que una conversación **vuelve**
cuando sale de un proyecto.

**La colección es un FILTRO OPCIONAL, no una partición.** El listado MUST aceptar un filtro de
colección; presente, MUST devolver sólo las conversaciones de esa colección; ausente, MUST NOT
restringir por colección. `GET /projects/{project_id}/conversations` MUST comportarse exactamente
como el listado por persona filtrado por `{project_id}`, y MUST NOT ser una implementación distinta:
dos caminos con la misma promesa son dos lugares donde divergir. El filtro MUST NOT tratarse como un
eje de autorización — la frontera sigue siendo RLS por `owner_user_id`, y filtrar por una colección
ajena no puede devolver nada que no sea del propio solicitante.

**El agrupador personal es un SEGUNDO filtro opcional, independiente del de colección.** El listado
MUST aceptar un filtro por proyecto personal; presente, MUST devolver sólo las conversaciones
agrupadas en ese proyecto; ausente, MUST NOT restringir por proyecto. Los dos filtros son ejes
distintos y MUST poder combinarse sin que uno anule al otro. Tampoco éste es un eje de autorización:
un proyecto ajeno no puede devolver nada, porque toda fila alcanzable ya está acotada por
`owner_user_id`.

**Por qué el filtro es necesario y filtrar del lado del cliente NO es equivalente.** Dos razones,
las dos verificables en el corpus:

1. **Este mismo cambio ya creó el índice que lo sirve, y hoy no hay consulta que lo camine.**
   `conversation-persistence §indices-de-actividad-en-forma-final-por-persona-y-por-proyecto-personal`
   ADDED `ix_conversations_project_activity` sobre `(org_id, owner_user_id, project_id,
   updated_at DESC)` parcial, y dice textualmente que *"sirve el detalle de un Proyecto personal, que
   es una consulta distinta"*. Sin este filtro esa consulta no existe en ninguna ruta: es estructura
   inerte, el mismo defecto que el repo ya registró como R1.
2. **El techo duro de `limit` hace que el filtrado en cliente omita en silencio.** `limit` tiene
   máximo duro 100 y no hay paginación por cursor (Q5, diferido). Una persona con más de 100
   conversaciones que abra el detalle de un proyecto vería sólo las que entraron en la página, sin
   nada que lo indique. Una pantalla que omite en silencio es peor que una ausente.

**Fuera de alcance, declarado para que apply no lo invente:** no hay filtro de "sin agrupar". Las
conversaciones que salen de un proyecto ya vuelven al listado sin filtro, que es lo que UC-P3 y UC-P4
piden; un tercer modo de filtro no lo pide ningún requirement.
(Previously: el aislamiento era *"por persona **y** por proyecto"*, el `project_id` del path era
obligatorio y particionaba el resultado —*"dos proyectos ⇒ dos listas disjuntas"*—, y una
conversación con `collection_id IS NULL` no aparecía en ningún listado de ninguna colección; el
requirement autorizaba con `Action.READ` sobre la colección del path. Además, cada elemento llevaba
**exactamente cuatro** campos y el único filtro aceptado era el de colección, de modo que ni el
agrupamiento de una fila ni el detalle de un proyecto personal eran descubribles por el cliente.
Luego pasó a **cinco**, con `project_id`, pero seguía sin transportar el eje de scope, así que la
etiqueta de área por fila no era construible desde el payload.)

#### Scenario: listado devuelve la proyección angosta ordenada por actividad

- **GIVEN** un JWT válido y tres conversaciones propias con distintos `updated_at`
- **WHEN** `GET /conversations`
- **THEN** HTTP 200
- **AND** cada elemento tiene exactamente las claves `id`, `title`, `updated_at`, `message_count`,
  `project_id`, `scope_kind`, `area_id`, `area_name`
- **AND** el orden es `updated_at` descendente
- _Verificación pytest:_ `test_list_conversations_returns_narrow_projection_ordered_by_updated_at_desc`
  — test EXISTENTE, **cuerpo modificado** (misma propiedad, ruta nueva, ocho claves)

#### Scenario: area_name viaja resuelto y la fila General lo trae null sin desaparecer

Sin esta pareja, la enumeración de claves de arriba la pasa igual un `area_name` cableado a `null`
—y también la pasa una respuesta a la que le **falta** la fila General, porque el escenario no cuenta
filas.

- **GIVEN** dos conversaciones propias, una sobre el área `Tecnología` y otra en modo General
- **WHEN** `GET /conversations`
- **THEN** la respuesta trae **dos** elementos
- **AND** el de área trae `scope_kind == "area"`, su `area_id` y `area_name == "Tecnología"`
- **AND** el General trae `scope_kind == "general"`, `area_id: null` y `area_name: null` —la clave
  **presente**, no ausente
- _Verificación pytest:_ `test_list_conversations_resolves_area_name_and_keeps_general_rows_with_null`
  — **a crear** (integración, Postgres real)

#### Scenario: el JSON declara area_name incluso cuando es null

- **GIVEN** una conversación propia en modo General
- **WHEN** `GET /conversations` y se inspeccionan las claves del elemento en el JSON crudo
- **THEN** `"area_name"` y `"area_id"` están entre las claves presentes, con valor `null`
- _Verificación pytest:_ `test_list_conversations_emits_area_keys_as_explicit_null_not_omitted` —
  **a crear**

#### Scenario: project_id viaja por fila y distingue agrupada de no agrupada

Sin esta pareja, un `project_id` cableado a `null` pasa el escenario de arriba exactamente igual que
la implementación correcta, y UC-P3 sigue sin poder ofrecer "quitar" desde el historial.

- **GIVEN** dos conversaciones propias, una agrupada en el proyecto personal `p-1` y otra sin agrupar
- **WHEN** `GET /conversations`
- **THEN** la fila de la agrupada trae `project_id == "p-1"` y la de la otra trae `project_id: null`
- **AND** el renombrado de la agrupada (`PATCH`) devuelve un cuerpo con el mismo `project_id`
- _Verificación pytest:_ `test_list_rows_carry_project_id_null_when_ungrouped_and_set_when_grouped` —
  **a crear**

#### Scenario: el filtro por proyecto personal devuelve sólo las de ese proyecto

- **GIVEN** conversaciones propias en el proyecto `p-1`, en `p-2` y una sin agrupar
- **WHEN** se pide el listado filtrado por `p-1` y luego por `p-2`
- **THEN** cada respuesta contiene exactamente las de su propio proyecto
- **AND** la conversación sin agrupar no aparece en ninguna de las dos
- _Verificación pytest:_ `test_list_conversations_project_filter_returns_only_that_project` — **a crear**

#### Scenario: el listado sin filtro de proyecto es superconjunto estricto del filtrado

Control positivo del anterior: sin él, una implementación que ignore el filtro y una que lo aplique
siempre pasan el escenario de arriba por caminos distintos, y ninguna se distingue de la correcta.

- **GIVEN** las mismas conversaciones
- **WHEN** se pide `GET /conversations` sin filtro de proyecto y luego filtrado por `p-1`
- **THEN** la respuesta sin filtro contiene **todas**, incluidas las de `p-2` y la sin agrupar
- **AND** la filtrada contiene sólo las de `p-1`
- _Verificación pytest:_ `test_unfiltered_list_is_a_strict_superset_of_the_project_filtered_one` —
  **a crear**

#### Scenario: los dos filtros son ejes independientes y componen

- **GIVEN** una conversación propia en la colección `col-1` agrupada en `p-1`, otra en `col-1` sin
  agrupar, y una tercera en `col-2` agrupada en `p-1`
- **WHEN** se pide el listado filtrado por `col-1` **y** por `p-1` a la vez
- **THEN** la respuesta contiene exactamente la primera
- _Verificación pytest:_ `test_collection_and_project_filters_compose_without_cancelling_each_other`
  — **a crear**

#### Scenario: filtrar por un proyecto ajeno devuelve vacío, no contenido ajeno

- **GIVEN** un proyecto personal de otra persona de la misma organización, con conversaciones
  agrupadas en él
- **WHEN** el solicitante pide el listado filtrado por el id de ese proyecto
- **THEN** HTTP 200 con cero elementos — nunca 403, y nunca una fila ajena
- _Verificación pytest:_ `test_filtering_by_a_foreign_project_returns_an_empty_list` — **a crear**

#### Scenario: el listado filtrado por proyecto camina el índice parcial

Sin este escenario, `ix_conversations_project_activity` sigue siendo estructura inerte: existe, su
definición se verifica, y ninguna consulta lo usa.

- **GIVEN** al menos 200 conversaciones sembradas de una misma persona, una parte agrupada en `p-1`,
  y `ANALYZE` corrido
- **AND** `SET LOCAL enable_seqscan = off`
- **WHEN** se pide el `EXPLAIN (FORMAT JSON)` de la consulta de listado filtrada por `p-1`
- **THEN** la cadena externa del plan es `Limit → … → Index Scan` sobre
  `ix_conversations_project_activity`, sin ningún nodo `Aggregate`/`HashAggregate` en el medio
- _Verificación pytest:_ `test_project_filtered_list_plan_scans_the_partial_project_activity_index` —
  **a crear**

#### Scenario: limit fuera de rango responde 422

- **GIVEN** un JWT válido
- **WHEN** `GET /conversations?limit=0` y luego con `limit=101`
- **THEN** las dos respuestas son HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_list_conversations_limit_out_of_range_returns_422` — test EXISTENTE,
  **cuerpo modificado**

#### Scenario: una conversación General aparece en el listado de su dueño

Es la razón por la que el eje del listado se mueve, y es el escenario que hace operable a la unidad
3.5: sin él, `/query` en modo General crea una fila que ninguna pantalla puede volver a producir y el
usuario la pierde en cuanto recarga.

- **GIVEN** una conversación propia con `scope_kind = 'general'` y `collection_id IS NULL`
- **WHEN** `GET /conversations`
- **THEN** HTTP 200 y esa conversación está en la lista
- **AND** el mismo `id` resuelve en el detalle, el `PATCH` de título y el `DELETE`
- _Verificación pytest:_ `test_a_general_conversation_appears_in_its_owners_list` — **a crear**

#### Scenario: el filtro por colección devuelve sólo las de esa colección

Reemplaza a `la misma persona con dos proyectos obtiene dos listas disjuntas`. La propiedad que ese
escenario fijaba —**que el eje de colección efectivamente acote**— se conserva; lo que deja de
afirmarse es que sea la partición del listado. Reencuadrado, no borrado.

- **GIVEN** un JWT cuyo acceso incluye `col-1` y `col-2`, y conversaciones propias en las dos
- **WHEN** se pide el listado filtrado por `col-1` y luego por `col-2`
- **THEN** ninguna conversación aparece en las dos respuestas
- **AND** cada respuesta contiene exactamente las conversaciones de su propia colección
- _Verificación pytest:_ `test_list_conversations_collection_filter_returns_only_that_collection` —
  **reapuntado** desde `test_list_conversations_is_scoped_per_project`

#### Scenario: el listado sin filtro es un superconjunto estricto del listado filtrado

Control positivo del anterior: sin él, una implementación que ignore el filtro **y** una que lo
aplique siempre pasan el escenario de arriba por caminos distintos, y ninguna de las dos se
distingue de la correcta.

- **GIVEN** conversaciones propias en `col-1`, en `col-2` y una en modo General
- **WHEN** se pide `GET /conversations` sin filtro y luego filtrado por `col-1`
- **THEN** la respuesta sin filtro contiene **todas**, incluida la General
- **AND** la filtrada contiene sólo las de `col-1` y **no** la General
- _Verificación pytest:_ `test_unfiltered_list_is_a_strict_superset_of_the_filtered_one` — **a crear**

#### Scenario: la ruta anidada es el listado filtrado, no una implementación aparte

- **GIVEN** las mismas conversaciones propias en `col-1`
- **WHEN** se comparan `GET /projects/col-1/conversations` y el listado por persona filtrado por
  `col-1`, con el mismo `limit`
- **THEN** los dos cuerpos son idénticos
- _Verificación pytest:_ `test_nested_route_matches_the_person_list_filtered_by_that_collection` —
  **a crear**

#### Scenario: el listado no incluye conversaciones de otro dueño de la misma organización

- **GIVEN** dos personas de la misma organización con conversaciones propias
- **WHEN** cada una hace `GET /conversations`
- **THEN** ninguna ve los `id` de la otra
- _Verificación pytest:_ `test_list_conversations_excludes_other_owners_same_org` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: sin token responde 401

- **GIVEN** una request sin header `Authorization`
- **WHEN** `GET /conversations`
- **THEN** HTTP 401 en formato `application/problem+json`
- _Verificación pytest:_ `test_list_conversations_without_token_returns_401` — test EXISTENTE,
  **cuerpo modificado**

#### Scenario: el listado sin filtro sigue caminando el índice por persona

- **GIVEN** al menos 200 conversaciones sembradas de una misma persona y `ANALYZE` corrido
- **AND** `SET LOCAL enable_seqscan = off`
- **WHEN** se pide el `EXPLAIN (FORMAT JSON)` de la consulta de listado sin filtro
- **THEN** la cadena externa del plan es `Limit → … → Index Scan` sobre
  `ix_conversations_owner_activity`, sin ningún nodo `Aggregate`/`HashAggregate` en el medio
- _Verificación pytest:_ `test_list_conversations_plan_scans_activity_index_without_aggregate_node` —
  test EXISTENTE, sin cambios (`conversation-persistence` ya lo declara así)

---

## El invariante de las rutas destructivas se reencuadra (NO normativo — fundamento del bloque final)

**El requirement estaba colgado ANTES de PR4, no lo rompió PR4.** Nombra `Action.READ` y `Action.DELETE`,
y el enum `Action` **no existe**: lo retiró PR2b (`grep "class Action" apps/backend/src/` devuelve cero,
verificado). Leerlo hoy como *"exigir una capacidad"* es una **interpretación**, no texto del spec. Es la
octava instancia de MUST colgado de este ciclo.

**Lo que PR4 sí hizo fue exponerlo.** `DELETE /personal-projects/{project_id}` y
`DELETE /personal-projects/{project_id}/conversations/{conversation_id}` se autorizan con
`require_scope()` sin permiso nombrado, así que bajo la **letra** vigente son dos rutas infractoras.

**Se descarta gatearlas con una capacidad, por dos razones que el propio corpus prueba:**

1. **Sería un bug de producto.** Gatear el borrado con `crear_proyectos` deja **huérfanos e imborrables**
   los proyectos de quien pierda ese permiso. Es exactamente el argumento que `delete_conversation` ya
   escribió en su docstring: *"un sujeto sin esa capacidad quedaría con una conversación permanentemente
   imborrable"*. Un permiso de **creación** no puede gobernar la limpieza.
2. **Sería semánticamente falso** en `DELETE /personal-projects/{id}/conversations/{id}`, que **no destruye
   nada**: su statement es `UPDATE conversations SET project_id = NULL … RETURNING id`
   (`personal_projects.py:169-171`). Es la operación que `personal-projects` describe como *"la conversación
   persiste en el historial general"*. Ponerle un permiso "destructivo" miente sobre lo que hace.

**Y el fundamento del requirement SÍ se cumple.** El miedo que declara es *"cualquiera que llegue a la ruta
podría destruir CUALQUIER fila, no solo la propia"*. La política de `personal_projects` filtra por `org_id`
**y** `owner_user_id` (`20260904_0001:132-135`, `FOR ALL`, `ENABLE` + `FORCE`) — **la misma contención**
sobre la que se apoya la excepción que el requirement ya concedía. El peligro no se borra: se reencuadra
(ADR-040 Enmienda 1 pto. 2).

---

## RENAMED Requirements (segundo bloque)

### Requirement: unica-ruta-destructiva-autorizada-con-action-read → radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva

(Reason: el slug nombra un enum **retirado** y afirma un conteo —"única"— que dejó de ser cierto: hoy hay
cuatro rutas de método `DELETE` y tres de ellas autorizan sin capacidad nombrada. Mismo criterio que los dos
renames de este delta: un nombre stale que contradice el cuerpo que titula.)
(Migration: bloque completo reescrito abajo. Las citas vivas del slug viejo están en
`tests/unit/test_destructive_route_authorization.py:4` y `:189` y MUST actualizarse en el mismo commit. Las
citas en `openspec/changes/archive/**` son registro histórico y MUST NOT tocarse.)

---

## MODIFIED Requirements (segundo bloque)

### Requirement: radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva

**La propiedad del corpus no es qué mecanismo de autorización usa cada ruta destructiva, sino qué acota su
radio de destrucción.** Toda ruta cuyo método HTTP sea `DELETE` MUST tener su radio acotado por al menos uno
de estos dos mecanismos, y MUST declararlo explícitamente:

- **Capacidad** — la dependencia de autorización exige un `permission_key` nombrado o el sujeto Admin; o
- **Propiedad bajo RLS** — una política `FORCE ROW LEVEL SECURITY` acota toda fila alcanzable por la ruta al
  `owner_user_id` del llamante, de modo que el radio máximo es *lo propio*.

Una ruta destructiva sin **ninguno** de los dos es el ofensor que este requirement existe para impedir:
quien llegue a la ruta podría destruir CUALQUIER fila, no sólo la propia. Ese sigue siendo el peligro fijado,
textual y sin debilitar.
(Previously: *"entre todas las rutas cuyo método HTTP es `DELETE`, exactamente una MUST autorizar con
`Action.READ` … todas las otras MUST autorizar con `Action.DELETE`"*. El enum `Action` fue retirado por PR2b,
así que la regla vieja no tenía traducción literal; el conteo "exactamente una" tampoco sobrevive a las dos
rutas de `personal-projects`.)

**Destruir no es desagrupar, y la regla MUST NOT tratarlos igual.** El método `DELETE` describe la semántica
HTTP del recurso, no la del dato. Una ruta que sólo **retira una pertenencia** —dejando la fila intacta y
alcanzable por su dueño— MUST declararse como no destructiva y MUST NOT exigir una capacidad de borrado por
el solo hecho de responder a `DELETE`. `personal-projects` ya exige que al quitar una conversación de un
proyecto *"persiste en el historial general"*, y que al eliminar un proyecto *"todas sus conversaciones MUST
volver al historial general, intactas"*: un permiso destructivo sobre esas rutas contradiría esos MUST.

**Inventario normativo de las rutas de método `DELETE`.** Esta tabla es el estado declarado; una ruta nueva
MUST agregarse acá en el mismo cambio que la crea.

| Ruta | ¿Destruye filas? | Qué acota su radio |
|---|---|---|
| `DELETE /projects/{project_id}/sources/{source_id}` | Sí — soft-delete de la fuente y sus chunks, purga de OpenSearch y del objeto raw | **Capacidad**: el permiso nombrado de borrado de fuentes (hoy, el sujeto Admin — hueco declarado en `api-endpoints/delete-source-action-delete-tier`) |
| `DELETE /projects/{project_id}/conversations/{conversation_id}` | Sí — **borrado duro e irreversible** de la fila y de todos sus turnos | **Propiedad bajo RLS**: `tenant_owner_isolation_conversations` (`org_id` + `owner_user_id`). Sin capacidad **por diseño**: exigir una dejaría al dueño con una conversación imborrable |
| `DELETE /personal-projects/{project_id}` | Sí, pero **sólo el agrupamiento** — nunca contenido | **Propiedad bajo RLS**: la política de `personal_projects` (`org_id` + `owner_user_id`, `FORCE`). Las conversaciones vuelven al historial general por `ON DELETE SET NULL (project_id)`, garantía de la base y no del handler |
| `DELETE /personal-projects/{project_id}/conversations/{conversation_id}` | **No** — desagrupa: nulea `conversations.project_id` | **Propiedad bajo RLS** sobre las dos tablas. Al no destruir, MUST NOT exigir una capacidad de borrado |

**Qué MUST aseverar el guard** (`tests/unit/test_destructive_route_authorization.py`):

1. **Reconoce las CUATRO factories de autorización**: `require()`, `require_org()`, `require_admin_subject()`
   y **`require_scope()`**. Hoy el clasificador ignora la cuarta y reporta las rutas de `require_scope` como
   *"ninguna decisión de autorización"* — que su propio docstring llama *"un ofensor distinto y peor"*. Eso es
   **falso**: `require_scope()` autoriza, y resuelve el `AccessProfile` contra la base antes de hacerlo. El
   clasificador quedó stale desde PR3c y MUST corregirse.
2. **`None` MUST seguir significando "ninguna decisión de autorización"** y MUST seguir siendo siempre ofensa.
   Colapsarlo con "autoriza sin capacidad nombrada" haría que una ruta destructiva sin guarda se leyera como
   la excepción legítima.
3. **Toda ruta de método `DELETE` registrada en la app MUST estar en el inventario de arriba.** Una ruta no
   declarada MUST hacer fallar el guard, aunque su autorización sea correcta: el modo de falla que este punto
   cierra es que alguien agregue la quinta ruta y nadie decida nada.
4. **El mensaje de falla MUST enumerar las rutas ofensoras** (método, path y demanda leída), no un conteo.

#### Scenario: toda ruta destructiva de la app declara qué acota su radio

- **GIVEN** la app FastAPI de producción
- **WHEN** se enumera toda ruta cuyo conjunto de métodos incluye `DELETE` y se lee la demanda de
  autorización del closure de la factory que la protege
- **THEN** hay al menos cuatro rutas — el guard no puede ser trivialmente cierto sobre una sola
- **AND** cada una coincide exactamente con su fila del inventario normativo: la misma clasificación
  destruye/desagrupa y el mismo mecanismo de contención
- **AND** ninguna reporta "ninguna decisión de autorización"
- _Verificación pytest:_ `test_every_destructive_route_declares_its_containment` — **reapuntado** desde
  `test_conversation_delete_is_the_only_destructive_route_without_a_capability`

#### Scenario: el clasificador reconoce las cuatro factories, incluida require_scope

Este escenario existe porque el defecto que fija **hoy está vivo y es silencioso en la dirección peor**: el
clasificador stale marca a las tres rutas de `require_scope` como "sin ninguna decisión de autorización".

- **GIVEN** una app fixture con cuatro rutas `DELETE`, una por factory: `require("gestionar_fuentes_propias")`,
  `require_org("...")`, `require_admin_subject()` y `require_scope("crear_proyectos")`
- **WHEN** se lee la demanda de cada una
- **THEN** las dos con permiso nombrado devuelven **ese** `permission_key`, la de Admin devuelve el sentinel
  de sujeto Admin, y **ninguna** devuelve `None`
- _Verificación pytest:_ `test_the_guard_recognizes_all_four_authorization_factories` — **a crear**

#### Scenario: control positivo — una ruta destructiva sin ninguna decisión de autorización sigue siendo detectada

Sin este escenario, arreglar el clasificador mal —haciendo que **nada** devuelva `None`— dejaría el guard
verde por dejar de detectar a **todos**. Es exactamente el modo de falla que PR2b ya documentó al leer la
free variable equivocada.

- **GIVEN** una app fixture con una ruta `DELETE` **sin ninguna dependencia de autorización**
- **WHEN** se corre el guard contra ella
- **THEN** falla
- **AND** el mensaje enumera el método y el path de la ruta ofensora, no sólo su cantidad
- _Verificación pytest:_ `test_a_destructive_route_with_no_authorization_decision_is_an_offender` — **a crear**

#### Scenario: una ruta destructiva no declarada hace fallar el guard

- **GIVEN** una app fixture con una ruta `DELETE` correctamente autorizada por `require_scope()` pero
  **ausente** del inventario normativo
- **WHEN** se corre el guard
- **THEN** falla, nombrando la ruta no declarada
- _Verificación pytest:_ `test_an_undeclared_destructive_route_fails_the_guard` — **a crear**

#### Scenario: exigir una capacidad no es ofensa

Control positivo que se conserva: sin él, la función de ofensores podría marcar a TODA ruta destructiva y el
test contra la app real seguiría pasando por coincidencia de orden.

- **GIVEN** una app fixture con una ruta `DELETE` protegida por el sujeto Admin y otra por un permiso nombrado
- **WHEN** se corre el guard
- **THEN** no reporta ninguna ofensa
- _Verificación pytest:_ `test_a_destructive_route_demanding_a_capability_is_not_an_offender` — test
  EXISTENTE, sin cambios

#### Scenario: desagrupar una conversación de un proyecto no destruye nada

Es la distinción que el requirement introduce, y sin este escenario "no destruye" queda como afirmación de
prosa que ninguna aserción sostiene.

- **GIVEN** una conversación propia con tres turnos, agrupada en un proyecto personal propio
- **WHEN** `DELETE /personal-projects/{project_id}/conversations/{conversation_id}`
- **THEN** HTTP 204
- **AND** después de que la transacción cerró, la conversación y sus tres turnos **siguen existiendo**
- **AND** aparece en `GET /conversations`, el historial general de su dueño, con `project_id` nulo
- _Verificación pytest (integración):_ `test_detaching_a_conversation_from_a_project_destroys_nothing` —
  **a crear**

#### Scenario: eliminar un proyecto personal no destruye sus conversaciones

- **GIVEN** un proyecto personal propio con dos conversaciones agrupadas
- **WHEN** `DELETE /personal-projects/{project_id}`
- **THEN** HTTP 204 y la fila del proyecto no existe
- **AND** las dos conversaciones siguen existiendo intactas y aparecen en `GET /conversations`
- _Verificación pytest (integración):_ `test_deleting_a_personal_project_leaves_its_conversations_intact` —
  **a crear**

