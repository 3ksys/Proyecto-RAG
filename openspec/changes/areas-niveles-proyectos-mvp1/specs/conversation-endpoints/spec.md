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

`POST /projects/{project_id}/conversations/{conversation_id}/share` MUST autorizar con `Action.READ`
sobre la conversación propia del llamante, y MUST recibir un `recipient_user_id`.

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
la copia porque el par de identidad lo hacía coincidir por construcción.)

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
| `GET /projects/{project_id}/conversations` | `Action.READ` |
| `GET /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` |
| `PATCH /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` |
| `DELETE /projects/{project_id}/conversations/{conversation_id}` | `Action.READ` |

La razón de `Action.READ` en las cuatro anidadas **no** es una nota de desvío por ruta: es una regla
única, especificada en `autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones`.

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
ya provee.)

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
`conversation-persistence`: cada elemento con exactamente `id`, `title`, `updated_at` y
`message_count`, ordenados por `updated_at DESC` — y el orden lo mantiene la base, no el cliente.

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
(Previously: el aislamiento era *"por persona **y** por proyecto"*, el `project_id` del path era
obligatorio y particionaba el resultado —*"dos proyectos ⇒ dos listas disjuntas"*—, y una
conversación con `collection_id IS NULL` no aparecía en ningún listado de ninguna colección; el
requirement autorizaba con `Action.READ` sobre la colección del path.)

#### Scenario: listado devuelve la proyección angosta ordenada por actividad

- **GIVEN** un JWT válido y tres conversaciones propias con distintos `updated_at`
- **WHEN** `GET /conversations`
- **THEN** HTTP 200
- **AND** cada elemento tiene exactamente las claves `id`, `title`, `updated_at`, `message_count`
- **AND** el orden es `updated_at` descendente
- _Verificación pytest:_ `test_list_conversations_returns_narrow_projection_ordered_by_updated_at_desc`
  — test EXISTENTE, **cuerpo modificado** (misma propiedad, ruta nueva)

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

