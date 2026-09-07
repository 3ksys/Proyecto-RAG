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
> **Addendum 3 (4R sobre los 74 commits) — el eje se desanida del todo.** Dos hallazgos CRITICAL
> verificados mostraron que mover la identidad a `(id)` sin mover la RUTA deja el trabajo a mitad de
> camino: el listado por colección sólo puede devolver filas legadas, y un titular de conversaciones
> cuyo conjunto autorizado es **vacío** no tiene ningún valor legal para el segmento `{project_id}`,
> así que acumula historial que no puede leer, renombrar ni borrar. Ver
> `Addendum 3 — las cinco rutas propias se desanidan y el filtro de colección se retira`, más abajo.
>
> **Secciones NO normativas de este delta:** `Nota de detección`, `Alcance: lo que este delta NO toca`,
> `El listado pasa a ser por persona`, `El invariante de las rutas destructivas se reencuadra` y
> `Addendum 3`.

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
- ~~**El 403 por `project_id`**~~ **CORREGIDO por el Addendum 3.** El párrafo original decía que ese
  403 "no cambia: sigue siendo la frontera de membresía". Sigue siendo la frontera de membresía **para
  las rutas de CONTENIDO** (`api-endpoints/proyecto-invisible-retorna-403`, `GET|POST
  /projects/{project_id}/sources`), y ahí no se toca. Deja de aplicarse a las rutas de **conversación
  propia**, que ya no llevan ese segmento — ver el Addendum 3.

---

## Addendum 3 — las cinco rutas propias se desanidan y el filtro de colección se retira (NO normativo)

Fundamento de los bloques normativos de este delta que llevan la marca **(A3)**. Los dos hallazgos
que lo abren vienen del 4R sobre los 74 commits; los dos se verificaron de primera mano contra el
código, y **uno de los dos corrigió la premisa con la que llegó**.

### A3.1 — El listado por colección sólo puede devolver filas legadas

`_LIST_CONVERSATIONS_SQL` ya tolera el filtro ausente desde la unidad 3.5
(`conversation_repository.py:390-391`, `CAST(:collection_id AS uuid) IS NULL OR …`), así que el
listado **por persona** no está roto. Lo que está roto es el filtro cuando se lo BINDEA, que es
exactamente lo único que hace `GET /projects/{project_id}/conversations`: `/query` es el único
llamador de `insert_conversation` (`query.py:423`) y una conversación nacida ahí no recibe **ningún**
`collection_id` (`query.py:95-98`, Addendum 2). `collection_id = <uuid>` contra `NULL` nunca es
verdadero, así que esa ruta devuelve 200 con lista vacía para **toda fila nueva** y sólo puede
acertar sobre filas legadas.

### A3.2 — Un conjunto autorizado vacío deja al dueño sin ninguna ruta a lo suyo

Con `profile.collection_ids == ()`:

1. `POST /query` **pasa**: `require_scope()` resuelve General por default (`rbac.py:319`, `:366`),
   General siempre pasa la puerta de pertenencia (`rbac.py:205-207`) y `authorize_scope` devuelve el
   conjunto vacío, que es un scope **legítimo** (§`general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error`).
   Responde 200 con 0 chunks y **persiste** la conversación.
2. Esa fila aparece en `GET /conversations`, que autoriza con `require_scope()` y se acota por RLS
   de propietario.
3. Abrirla, renombrarla, borrarla o compartirla exige hoy el segmento `{project_id}`, y `require()`
   llama `rbac.authorize(profile, collection_id=…)`, que rechaza con 403 cualquier colección fuera
   del conjunto resuelto (`rbac.py:259-273`). Con el conjunto vacío **ningún valor puede pasar**, y
   `GET /projects` no devuelve ninguno para poner en la URL.

**El resultado es el estado que `api/routers/conversations.py:90-97` declara textualmente como
"actively WRONG"** — *"a permanently undeletable row, the exact inverse of what W2 wants"*—, alcanzado
por el eje de **pertenencia a colección** en vez del de permiso nombrado.

**Y no es un caso de borde de aprovisionamiento: es una clase de usuario que este mismo cambio
declara de primera.** §`general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error` nombra al
*"Miembro de área cuyo Nivel no tenga ninguna carpeta habilitada en ninguna área (§5.3)"*. Ese sujeto
**tiene** Área y Nivel, está correctamente aprovisionado, y su conjunto es vacío igual. Por eso el
defecto **no se puede cerrar aprovisionando** —ni con un Área+Nivel por default, ni bloqueando al
usuario sin área—: la configuración que lo produce es legal y está especificada.

### A3.3 — Qué se decidió, y por qué el segmento no defiende nada

**Las cinco rutas de conversación propia MUST dejar de llevar una colección en el path.** El
segmento `{project_id}` ya perdió las tres funciones que alguna vez tuvo, cada una en un lugar
distinto de este mismo delta:

| Función que tenía | Dónde se perdió |
|---|---|
| Identificar la fila | `compuerta-de-identidad…` — el adaptador identifica por `id` bajo la RLS de propietario |
| Ser la frontera de sensibilidad | `compartir-conversacion…` — la colección la lee de la **fila origen**, nunca del path |
| Particionar el listado | `listado-…-por-persona…` — el listado es por persona |

Lo que quedaba era un chequeo de pertenencia a una colección **ajena al recurso**, gateando el
acceso de una persona a **lo suyo**. Retirarlo **no ensancha nada**, y el argumento es de conjuntos,
no de estilo:

- **El conjunto de filas alcanzables no cambia.** Antes y después es *las propias*, y lo impone
  `tenant_owner_isolation_conversations` (`org_id` + `owner_user_id`, `FORCE`) en la base, no el
  handler. Es la misma contención sobre la que `GET /conversations` ya se apoya y la que el
  inventario de `radio-de-destruccion…` ya declara para el `DELETE`.
- **El chequeo que se retira no excluía a ningún atacante.** Cualquiera con token válido y **una**
  colección lo pasaba eligiendo esa colección en el path — el propio delta lo declaró como costo
  aceptado (*"el dueño puede borrar su conversación desde el path de cualquier colección de la que
  sea miembro"*). Un chequeo que todo atacante pasa y que sólo excluye a titulares legítimos no es
  una defensa: es un filtro con el signo invertido.
- **El único conjunto que crece es el de CALLERS que llegan a lo propio**, y crece exactamente en la
  clase que A3.2 identifica.

**Mantener el path e ignorarlo NO es una alternativa.** Un segmento que no autoriza ni identifica
sigue exigiendo que el cliente ponga *algo* ahí, y el sujeto de A3.2 no tiene ningún valor que poner.
El desanidado no es cosmético: es lo que hace operable el arreglo.

### A3.4 — El filtro por colección se RETIRA, y NO lo reemplaza un filtro por área

Acá el delta corrige la premisa con la que llegó la decisión. **La premisa de que "la pantalla de un
área necesita el filtro" es falsa dos veces**, y la segunda no estaba en el hallazgo:

1. Es falsa para la **colección**, como decía el hallazgo: la colección es la carpeta de
   sensibilidad dentro de un área (`P`/`R`/`C`), y ninguna pantalla se organiza por sensibilidad.
   Sumado a A3.1, el filtro es estructura que envejece hacia cero — la clase R1 que este repo ya
   registró.
2. **Y también es falsa para el ÁREA**, que es la conclusión que se sigue del corpus y no de la
   intuición. Se barrieron `openspec/specs/**`, `openspec/changes/areas-niveles-proyectos-mvp1/**`
   y `docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md`: **no existe ningún
   requirement, caso de uso ni frame que pida un historial filtrado por área.** El área viaja como
   **etiqueta por fila**, no como filtro, y en las dos pantallas que la muestran
   (`chat-query §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`: sidebar y detalle de
   proyecto). La cita `casos-de-uso…:610` que parecía pedir un selector —`Todas`— está en la tabla
   *"Vocabulario que no coincide entre la UI y este documento"* y resuelve que **`Todas` es la
   etiqueta del modo General**, no una opción de filtro.

Agregar hoy un filtro por área sería **reemplazar un eje inerte por otro con nombre nuevo**: sin
consumidor, sin índice que lo sirva, y con el mismo defecto R1. Cuando aparezca la pantalla que lo
pida, entra con ella y con su índice.

**El control positivo no se pierde, y por eso el filtro se puede retirar sin dejar el listado sin
matador.** El argumento que sostenía al filtro de colección era que sin él *"un listado que ignore
el filtro satisface el escenario de 'la conversación nueva aparece' exactamente igual que el
correcto"*. Ese control lo da entero el **filtro por proyecto personal**, que es real, tiene
consumidor (UC-P3, el detalle de proyecto), tiene índice propio
(`ix_conversations_project_activity`), y ya trae en este delta su par de escenarios
—`test_list_conversations_project_filter_returns_only_that_project` y
`test_unfiltered_list_is_a_strict_superset_of_the_project_filtered_one`—. El listado queda con
**un** eje de filtro, y ese eje se usa.

**Lo que NO se pierde con el retiro:** ninguna fila. Las filas legadas con `collection_id` poblado
siguen apareciendo en el historial por persona, que no filtra. Lo único que se retira es la
capacidad de acotar por un eje que ninguna pantalla pide.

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

### Requirement: rutas-de-conversacion-anidadas-bajo-projects → rutas-de-conversacion-propia-sin-coleccion-en-el-path (A3)

(Reason: el slug afirma el anidado como la propiedad, y el anidado es exactamente lo que se retira.
Dejarlo sería el mismo defecto que los dos renames de arriba —un nombre que contradice el cuerpo que
titula— y el peor de los tres, porque este slug es el que un lector consulta para saber qué forma
tienen las rutas.)
(Migration: bloque completo reescrito en `## MODIFIED Requirements` bajo el nombre nuevo. Las citas
vivas del slug viejo están en `tests/unit/test_conversation_routes.py` y en el docstring de módulo de
`api/routers/conversations.py:9-17`, y MUST actualizarse en el mismo commit. Las citas en
`openspec/changes/archive/**` son registro histórico y MUST NOT tocarse.)

### Requirement: renombrado-autoriza-con-action-read-desvio-declarado → renombrado-de-conversacion-propia-no-exige-permiso-nombrado (A3)

(Reason: el slug nombra `Action.READ`, un enum **retirado por PR2b** (`grep "class Action"
apps/backend/src/` devuelve cero), y además declara un "desvío" que
`autorizacion-owner-scoped-…` ya convirtió en regla. Dos afirmaciones falsas en un nombre.)
(Migration: bloque completo reescrito en `## MODIFIED Requirements` bajo el nombre nuevo. Las citas
vivas del slug viejo MUST actualizarse en el mismo commit; las de `openspec/changes/archive/**` son
registro histórico y MUST NOT tocarse.)

### Requirement: autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones → autorizacion-owner-scoped-sin-permiso-nombrado-una-regla-sin-excepciones (A3)

(Reason: mismo enum retirado en el slug. **Este delta ya lo había diferido por escrito**
—`rutas-de-conversacion-…` dice *"sigue VIVO con el enum en su propio slug y necesita su propio
cambio"*— y ese diferimiento deja de ser sostenible: A3 cambia la factory de las cinco rutas que este
requirement gobierna, así que su cuerpo pasa a ser falso por dos razones en vez de una. Sería la
novena instancia de MUST colgado de este ciclo, y la primera declarada a sabiendas.)
(Migration: bloque completo reescrito en `## MODIFIED Requirements` bajo el nombre nuevo. La cita
viva del slug viejo está en `api/routers/conversations.py:78`, y MUST actualizarse en el mismo
commit.)

### Requirement: compartir-conversacion-copia-verificando-acceso-del-destinatario-a-la-collection → compartir-conversacion-copia-con-el-scope-declarado-de-la-fila-origen (A4)

(Reason: el slug afirma el predicado **retirado**. Desde PR5 el endpoint no verifica el acceso del
destinatario a ninguna colección: verifica coincidencia exacta de Área y Nivel
(`conversation-sharing-area-level §compartir-exige-coincidencia-exacta-de-area-y-nivel`), y la
colección dejó de ser entrada de autorización. Un slug que nombra la comprobación que ya no existe
es la **décima** instancia de MUST colgado de este ciclo, y se detectó por lectura del código, no
por un gate.)
(Migration: bloque completo reescrito en `## MODIFIED Requirements` bajo el nombre nuevo. Las citas
vivas del slug viejo están en `apps/backend/tests/integration/test_conversation_sharing.py:4` y `:936`
—verificadas por grep— y MUST actualizarse en el mismo commit, junto con el docstring de
`_FIND_OWN_FOR_SHARE_SQL` y el de
`test_the_share_source_read_projects_the_collection_of_the_row`, que todavía atribuyen la proyección
al chequeo del destinatario. Las de `openspec/changes/archive/**` son registro histórico y MUST NOT
tocarse.)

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

**El costo aceptado se volvió el argumento para retirar el path (A3).** Este párrafo declaraba que el
dueño podía borrar su conversación *"desde el path de cualquier colección de la que sea miembro"*, y
que la membresía seguía gateando la ruta con 403. Las dos mitades juntas dicen que el segmento no
excluye a nadie que tenga **una** colección y excluye por completo a quien no tenga **ninguna** —el
Miembro de §5.3—. Por eso la ruta pasa a `DELETE /conversations/{conversation_id}`, sin colección en
el path (ver A3.3 y `rutas-de-conversacion-propia-sin-coleccion-en-el-path`). Lo que gatea el borrado
es la política de propietario, y era lo único que lo gateaba de verdad.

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

#### Scenario: el borrado destruye la fila nombrada y sólo esa, sin importar la colección de ninguna otra (A3)

Reemplaza a `compuerta con project_id errado no destruye nada y responde 404`: bajo el eje nuevo ese
`DELETE` ya no es un miss, es un acierto. El escenario se **reapunta** al comportamiento nuevo en vez
de borrarse, para que el eje siga teniendo un matador. **(A3)**: sin colección en el path, la propiedad
que hay que matar es que el borrado no arrastre filas vecinas.

- **GIVEN** un caller con una conversación propia en `col-1` con tres turnos, otra propia en `col-2`, y
  una tercera propia en modo General
- **WHEN** `DELETE /conversations/{id-de-col-1}`
- **THEN** HTTP 204 sin cuerpo
- **AND** después de que la transacción cerró, la conversación de `col-1` y sus tres turnos no existen
- **AND** las de `col-2` y la General siguen existiendo intactas
- _Verificación pytest:_ `test_delete_destroys_only_the_named_conversation_regardless_of_collection`
  — **reapuntado** desde `test_delete_with_wrong_project_id_destroys_nothing_and_returns_404`

#### Scenario: una conversación General sin colección es borrable por su dueño

Es la razón por la que el eje se mueve: bajo el par `(id, collection_id)` ninguna fila con
`collection_id IS NULL` matchea, así que la compuerta devolvía `None` y el dueño recibía 404 sobre su
propia conversación.

- **GIVEN** una conversación propia con `scope_kind = 'general'` y `collection_id IS NULL`, con dos turnos
- **WHEN** `DELETE /conversations/{id}`
- **THEN** HTTP 204 sin cuerpo
- **AND** la conversación y sus dos turnos no existen
- _Verificación pytest:_ `test_delete_a_general_conversation_with_null_collection_returns_204` — **a crear**

#### Scenario: el dueño sin ninguna colección autorizada puede borrar lo suyo (A3)

Es el escenario de A3.2 sobre el borrado, y sin él el desanidado queda sin matador: con **una** sola
colección en el conjunto, la ruta anidada y la desanidada se comportan igual y ningún escenario las
distingue.

- **GIVEN** un Miembro de área cuyo Nivel no habilita ninguna carpeta —`profile.collection_ids` es
  vacío— con una conversación propia de dos turnos nacida de `POST /query` en modo General
- **WHEN** `DELETE /conversations/{id}`
- **THEN** HTTP 204 sin cuerpo — nunca 403
- **AND** la conversación y sus dos turnos no existen
- _Verificación pytest (integración, Postgres real):_
  `test_owner_with_an_empty_authorized_set_can_delete_their_own_conversation` — **a crear**

---

### Requirement: borrado-duro-de-conversacion-propia-devuelve-204-y-elimina-sus-turnos

`DELETE /conversations/{conversation_id}` MUST realizar borrado duro —sin
`deleted_at`— de la conversación propia y todos sus turnos en una transacción única, responder HTTP
**204 sin cuerpo**, y responder **404 para desconocida/ajena/ya borrada** (indistinguible) e
**indistinguible** de inexistente.

El borrado MUST ser **acotado por compuerta de identidad** (ver `compuerta-de-identidad…`) y consistir
en exactamente tres statements ordenados en una sola transacción — **NO `ON DELETE CASCADE`** (ver
razón en `compuerta-de-identidad…`). La compuerta ejecuta un `SELECT … FOR UPDATE`, no deja registros
visibles si hay desacuerdo. El `RETURNING id::text` MUST devolver el id leído de la fila, no el
parámetro del cliente.

La conversación se identifica por `conversation_id` bajo la RLS de propietario. **La ruta MUST NOT
llevar ninguna colección en el path (A3)** y MUST autorizarse con `require_scope()` sin permiso
nombrado: exigir una colección le negaba el borrado de lo propio al titular cuyo conjunto autorizado
es vacío, y no se lo negaba a nadie más.
(Previously: la ruta era `DELETE /projects/{project_id}/conversations/{conversation_id}`, el borrado
MUST era "acotado por compuerta de tres ejes", y el `project_id` del path formaba parte del predicado
de identidad. Luego dejó de identificar la fila pero MUST seguía autorizando la ruta con 403 por
membresía; A3 retira también eso.)

#### Scenario: borrado de conversación propia devuelve 204 y la elimina junto a sus turnos

- **GIVEN** un JWT con rol `analyst` y una conversación propia con tres turnos
- **WHEN** `DELETE /conversations/{id}`
- **THEN** HTTP 204 sin cuerpo
- **AND** después de que la transacción cerró, la conversación y sus tres turnos no existen
- _Verificación pytest:_ `test_delete_own_conversation_returns_204_and_removes_it_from_list_and_detail`
  — test EXISTENTE, **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: borrado de conversación inexistente responde 404

- **GIVEN** un JWT válido y un UUID que no corresponde a ninguna fila
- **WHEN** `DELETE /conversations/{uuid-inexistente}`
- **THEN** HTTP 404 en formato `application/problem+json`
- _Verificación pytest:_ `test_second_delete_of_same_conversation_returns_404` — test EXISTENTE,
  **cuerpo modificado**

#### Scenario: la ruta anidada de borrado ya no existe (A3)

Control negativo del desanidado. Sin él, agregar la ruta nueva y **dejar** la vieja pasa todos los
escenarios de arriba, y el segmento que A3 declara retirado sigue vivo y sigue devolviendo 403 al
titular de §5.3.

- **GIVEN** la app FastAPI de producción
- **WHEN** se enumeran las rutas registradas
- **THEN** ninguna ruta de conversación propia lleva el prefijo `/projects/{project_id}/`
- **AND** `DELETE /projects/{project_id}/conversations/{conversation_id}` responde 404 de ruta no
  registrada
- _Verificación pytest:_ `test_the_nested_conversation_routes_are_gone` — **a crear**

---

### Requirement: compartir-conversacion-copia-con-el-scope-declarado-de-la-fila-origen

`POST /conversations/{conversation_id}/share` MUST autorizar con
`require_scope("compartir_conversaciones")` —el permiso de plataforma que
`conversation-sharing-area-level §sin-permiso-de-compartir-la-accion-no-existe` ya exige— sobre la
conversación propia del llamante, y MUST recibir un `recipient_user_id`. La conversación origen la
acota la RLS de propietario, no el permiso: sin `compartir_conversaciones` la respuesta es 403, y
sobre una conversación ajena es 404 (ver el escenario de abajo).

**Por qué `require_scope(…)` y no `require(…)`, y por qué la puerta del permiso NO se debilita (A3).**
`require()` fail-cierra sin `project_id` y relajarlo está prohibido
(`general-query-scope §la-autorizacion-de-scope-es-explicita-y-fail-closed`), así que una ruta sin
colección en el path sólo puede usar la hermana explícita. La puerta del permiso sobrevive entera:
`authorize_scope` evalúa **dos** puertas en orden —pertenencia del scope, y después el
`permission_key` si la operación exige uno— y esta operación lo exige. Lo que cambia es **contra qué**
se resuelve el permiso: antes contra la colección del **path**, ahora contra el scope. Eso no
ensancha nada, porque la colección del path la elegía el llamante: un sharer con el permiso concedido
en cualquier colección de su conjunto ya podía nombrar esa colección en el path para satisfacer la
puerta. La resolución por scope dice en voz alta lo que ya era cierto y elimina el oráculo.

**Alternativa más estricta, evaluada y NO adoptada:** resolver el permiso del emisor contra la
colección de la **fila origen**. Se descarta porque no es expresable para una conversación General
—`collection_id IS NULL`, no hay contra qué resolver—, y una regla con un agujero en el modo que este
cambio hace de primera clase es peor que una regla uniforme. Si más adelante se quiere endurecer, es
un cambio propio con su propio delta.
(A4: el argumento original la describía como *"simétrico con el acceso del destinatario"*. Esa
simetría ya no existe —el destinatario no se resuelve contra ninguna colección—, así que la
alternativa queda descartada por su propia razón y no por paralelismo.)

**QUIÉN PUEDE RECIBIR NO LO DECIDE ESTE REQUIREMENT, Y NINGUNA COLECCIÓN PARTICIPA DE ESA DECISIÓN
(A4).** El predicato del destinatario es —entero y sin complemento—
`conversation-sharing-area-level §compartir-exige-coincidencia-exacta-de-area-y-nivel`: coincidencia
**exacta** de Área **y** Nivel entre emisor y destinatario. Este endpoint MUST evaluarlo en el
servidor, MUST rechazar con 403 y **no insertar ninguna fila** cuando no se cumple, y **MUST NOT**
agregarle ninguna comprobación sobre colecciones: ni la de la fila origen, ni una del request, ni el
conjunto efectivo del emisor o del destinatario.

**Por qué la comprobación por colección se RETIRA y no se conserva "por las dudas", y esto es una
prueba, no una preferencia.** Dos sujetos que coinciden exacto en (Área, Nivel) resuelven a **la
misma fila de `area_levels`** —`UNIQUE (org_id, area_id, level_number)` no deja una segunda fila a la
que resolver—, y `level_area_access` se keyea por `subject_level_id`. Sus conjuntos de grants son
por lo tanto **idénticos por construcción**, no parecidos. Una comprobación por colección no puede
entonces responder "no" para nadie a quien este predicado responda "sí": es una rama que ninguna
entrada legal alcanza. Conservarla sería un comentario que compila, más tests que pasarían por una
razón distinta a su nombre — el defecto que este repo ya pagó tres veces.

**El único caso que la comprobación vieja rechazaba y ésta admite** es un emisor compartiendo una
fila cuya colección su **propio** Nivel ya no alcanza. Eso es el riesgo de snapshot ya aceptado y
documentado (`conversation-sharing-area-level §compartir-es-snapshot-y-el-riesgo-esta-aceptado`), no
un agujero abierto en silencio.

**LO QUE LA FILA ORIGEN SÍ GOBIERNA ES EL DESTINO DE LA COPIA: ES FIDELIDAD, NO AUTORIZACIÓN (A4).**
La lectura que resuelve la conversación propia para compartir MUST proyectar el **scope declarado
completo** de la fila —`collection_id`, `scope_kind` y `area_id`— junto con `id` y `title`, y la copia
MUST escribir esos tres valores **verbatim**. MUST NOT tomarlos de ningún otro lado, y MUST NOT
dejarlos a los DEFAULT de columna.

Esa proyección **cambió de razón, no de valor**. Bajo el eje viejo era entrada de autorización; con la
identidad en `id` solo, el path ya no coincide con la colección de la fila, así que una copia armada
desde el request aterrizaría en una colección cuyo contenido no lleva: la **fila mentirosa** que el
ADR-040 rechaza. Con el desanidado no queda ninguna colección en el request que se pueda sustituir,
pero el valor equivocado sigue siendo alcanzable por la otra vía, y ya ocurrió: al no nombrar
`scope_kind` ni `area_id`, toda copia nacía con el DEFAULT `'general'` y sin área — un scope **más
ancho** que el de la fila que copia, y sin síntoma hasta que algo lo lee.

**Ésa es la frontera de sensibilidad que sobrevive**, y es la razón por la que el escenario de
degradación se **reencuadra** en vez de borrarse (ADR-040 Enmienda 1 pto. 2: los tests no se borran,
se reapuntan a la propiedad). La forma vieja del peligro —el destinatario alcanza menos que el
emisor— quedó **inconstruible**: exige acceso asimétrico, y mismo Nivel lo prohíbe por la prueba de
arriba. La forma viva es la misma frase con otro sujeto: **la copia declara un scope más ancho que el
del original**. Se fija abajo, con su control positivo sobre la rama General.

**El orden de los tres pasos es normativo (A4).** El endpoint MUST resolver la fila propia **primero**
(404 si no existe o es ajena), **después** el predicado de Área+Nivel (403), y sólo entonces escribir
la copia. Bajo el predicado viejo el orden lo forzaba una dependencia de datos —la comprobación
necesitaba el `collection_id` de la fila—; el predicado nuevo sólo necesita dos `user_id`, así que
**nada más que el orden de las líneas lo sostiene**. Invertirlo convierte el endpoint en un oráculo de
existencia: un 403 le confirmaría al llamante que la conversación de otra persona existe.

Una conversación General (`collection_id IS NULL`, `scope_kind = 'general'`, `area_id IS NULL`) es
compartible como cualquier otra: el predicado no la consulta, y su scope General MUST sobrevivir la
copia sin sustituirse por ninguna área.

Al éxito: MUST crear una conversación nueva con `owner_user_id` = destinatario, `shared_by_user_id` =
dueño original, `title` verbatim, el scope declarado de la fila origen, y todos los turnos existentes
copiados preservando `turn_index` (ver
`compartir-copia-preserva-la-secuencia-de-turn-index-sin-reusar-el-writer-normal` en
`conversation-persistence`). MUST responder HTTP 201 con el `id` de la copia. El original MUST NOT
modificarse.
(Previously: la ruta era `POST /projects/{project_id}/conversations/{conversation_id}/share`; el
endpoint verificaba el acceso efectivo del **destinatario a la colección de la fila origen** —primero
contra el `project_id` del path, después contra la fila— y esa verificación era el corazón del
requirement (R11); el requirement exigía proyectar sólo `collection_id`, no el scope declarado
completo; no fijaba el orden de los tres pasos, porque una dependencia de datos lo garantizaba; y la
autorización se enunciaba como `Action.READ`, un enum retirado por PR2b. A3 retiró el path y movió la
puerta a `require_scope("compartir_conversaciones")`; A4 retira la comprobación por colección —PR5 la
reemplazó en el código por coincidencia exacta de Área y Nivel— y reencuadra la mitad que sobrevive
como fidelidad del destino de la copia.)

#### Scenario: compartir a un destinatario del mismo Área y Nivel crea la copia (A4)

- **GIVEN** una conversación propia de A, y B en la **misma** Área y el **mismo** Nivel que A
- **WHEN** A comparte con B
- **THEN** HTTP 201, existe una copia con `owner_user_id = B`, `shared_by_user_id = A`
- **AND** la conversación original de A no cambió
- _Verificación pytest (integración):_ `test_share_creates_the_copy_when_area_and_level_match` —
  **a renombrar** desde `test_share_conversation_with_recipient_having_project_access_creates_copy`
  (misma propiedad, mismo cuerpo; el nombre viejo nombra el predicado retirado y **miente sobre lo
  que el test verifica**, que es justamente la forma de defecto que este repo ya pagó tres veces)

#### Scenario: un destinatario que el predicado rechaza no deja ninguna fila escrita (A4)

La mitad **transaccional** del rechazo, que es lo único que este requirement aporta: **qué causa** un
rechazo lo fija `conversation-sharing-area-level`, con sus cuatro escenarios y sus dos mutaciones
nombradas. Acá se fija que el rechazo ocurre **antes** de cualquier escritura. Sin este escenario, una
implementación que copie primero y valide después devuelve 403 y deja la copia en la base.

- **GIVEN** una conversación propia de A y un destinatario que el predicado de Área+Nivel rechaza
- **WHEN** A intenta compartir con él
- **THEN** HTTP 403
- **AND** cero filas nuevas en `conversations` y `conversation_messages` para ese destinatario
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación):_
  `test_share_to_a_rejected_recipient_writes_nothing` — **a renombrar** desde
  `test_share_conversation_to_recipient_without_project_access_rejected_and_writes_nothing` (mismo
  cuerpo; el nombre viejo describe el predicado retirado, y su propio docstring ya declara que "el
  nombre es más viejo que el predicado")

#### Scenario: la copia MUST NOT declarar un scope más ancho que el de la fila origen (A4)

**Frontera de sensibilidad — es el reencuadre del escenario de degradación, no su reemplazo.** La
forma vieja del peligro (el destinatario alcanza menos que el emisor) es **inconstruible** bajo
Área+Nivel: exige acceso asimétrico y mismo Nivel lo prohíbe. La forma viva es la misma frase con otro
sujeto, y **ya ocurrió en el código**: sin nombrar `scope_kind` ni `area_id`, la copia nacía
`'general'` sin área, que es el scope **más ancho** de los dos. No tiene síntoma hasta que algo la lee,
y ningún otro escenario de este requirement lo ve.

- **GIVEN** una conversación propia de A con `scope_kind = 'area'` y `area_id = A1`, y B en la misma
  Área y el mismo Nivel que A
- **WHEN** A hace `POST /conversations/{id}/share` con `recipient_user_id = B`
- **THEN** HTTP 201
- **AND** la copia de B tiene `scope_kind = 'area'` y `area_id = A1` — **no** `('general', NULL)`, que
  es el DEFAULT de columna, o sea "el writer nunca nombró las columnas"
- _Verificación pytest (integración, frontera de sensibilidad — cubierta también por mutación):_
  `test_shared_copy_preserves_the_source_scope_kind_and_area` — test EXISTENTE (PR5), sin cambios

#### Scenario: una conversación General se copia como General (A4)

Control positivo del anterior, y **no es simetría decorativa**: sin él, un writer que hardcodee
`('area', <cualquier área>)` pasa el escenario de arriba entero. Es la única rama donde el valor
correcto es el DEFAULT.

- **GIVEN** una conversación propia de A con `scope_kind = 'general'` y `area_id IS NULL`, y B en la
  misma Área y el mismo Nivel que A
- **WHEN** A la comparte con B
- **THEN** HTTP 201
- **AND** la copia de B tiene `scope_kind = 'general'` y `area_id IS NULL`
- _Verificación pytest (integración):_ `test_share_a_general_conversation_succeeds_for_the_same_area_and_level`
  — test EXISTENTE (PR5), sin cambios

#### Scenario: el collection_id de la copia sale de la fila origen (A4)

Control positivo de la fidelidad en la columna legacy: sin él, una implementación que rechace todo con
403 lo pasaría, y una que bindee `NULL` —que es lo que `POST /query` hace para cada fila que crea—
también. **El desanidado le quita el contrafáctico viejo**: sin `{project_id}` en el path ya no hay una
"colección del path" contra la cual contrastar, así que el valor equivocado a excluir pasa a ser `NULL`.

- **GIVEN** una conversación propia de A con `collection_id = col-1` (fila legacy), y B en la misma
  Área y el mismo Nivel que A
- **WHEN** A hace `POST /conversations/{id-en-col-1}/share` con `recipient_user_id = B`
- **THEN** HTTP 201
- **AND** la copia de B tiene `collection_id = col-1` — el de la fila origen, y **no** `NULL`
- _Verificación pytest (integración):_ `test_share_copy_takes_the_collection_id_of_the_source_row` —
  **a reapuntar** desde `test_share_copy_takes_collection_id_from_the_source_row_not_the_path`, cuyo
  cuerpo comparte por el path de `col-2` una fila que vive en `col-1`: con la ruta desanidada ese
  request **no es expresable**

#### Scenario: la lectura de la fila origen proyecta su scope declarado completo (A4)

Guarda textual sobre la sentencia, no sobre el comportamiento. Existe porque los dos escenarios de
fidelidad de arriba son de integración y **se auto-saltean sin Docker**: sin esta guarda, quitar
`scope_kind` de la proyección deja la suite verde en cualquier máquina sin daemon.

- **GIVEN** la sentencia que resuelve la conversación propia para compartir
- **WHEN** se inspecciona su lista de proyección
- **THEN** proyecta `id`, `title`, `collection_id`, `scope_kind` y `area_id`
- _Verificación pytest (unit):_ `test_the_share_source_read_projects_the_whole_declared_scope_of_the_row`
  — **a reapuntar** desde `test_the_share_source_read_projects_the_collection_of_the_row`, que hoy sólo
  asevera `collection_id` y cuyo docstring todavía atribuye la proyección al chequeo del destinatario,
  razón que PR5 retiró

#### Scenario: una conversación ajena responde 404 aunque el destinatario también sea inválido (A4)

Control de **orden**, y el orden dejó de estar sostenido por los datos: el predicado de Área+Nivel sólo
necesita dos `user_id`, así que nada impide evaluarlo antes de resolver la fila. Si se evalúa antes, un
403 le confirma al llamante que la conversación ajena existe. El escenario de 404 de abajo no lo ve —su
destinatario es válido, así que pasa con las dos órdenes.

- **GIVEN** una conversación de B, y un destinatario que el predicado de Área+Nivel rechazaría
- **WHEN** A intenta compartir el `conversation_id` de B con ese destinatario
- **THEN** HTTP 404 — nunca 403
- _Verificación pytest (integración, frontera de seguridad):_
  `test_share_of_a_foreign_conversation_is_404_even_when_the_recipient_is_ineligible` — **a crear**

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

~~**El filtro por colección SOBREVIVE**~~ **RETIRADO por el Addendum 3, y la premisa que lo sostenía
era falsa.** El párrafo original decía *"la pantalla de un área lo sigue necesitando"*. La colección
**es** la carpeta de sensibilidad dentro del área, no el área, y el barrido del corpus no encontró
ninguna pantalla organizada por sensibilidad — ni por área. La propiedad que este párrafo quería
conservar (ADR-040 Enmienda 1 pto. 2: *que el filtro efectivamente filtre*) **no se pierde**: la
sostiene el filtro por **proyecto personal**, que sí tiene consumidor e índice. Ver A3.4.

`require_org()` **NO** sirve para la ruta sin colección: es admin-only (`rbac.py:491`, *"403 si el
sujeto no es Admin"*), y encerraría el propio historial de un Miembro detrás de un permiso de
administración. `require()` fail-cierra sin `project_id`, y relajarlo está prohibido. Queda
`require_scope()`, que es exactamente la hermana que `general-query-scope` designó para esto.

---

### Requirement: rutas-de-conversacion-propia-sin-coleccion-en-el-path

**Ninguna ruta de conversación propia MUST llevar una colección en el path.** Las cinco rutas son:

| Método y ruta | Auth |
|---|---|
| `GET /conversations` | `require_scope()`, sin permiso nombrado |
| `GET /conversations/{conversation_id}` | `require_scope()`, sin permiso nombrado |
| `PATCH /conversations/{conversation_id}` | `require_scope()`, sin permiso nombrado |
| `DELETE /conversations/{conversation_id}` | `require_scope()`, sin permiso nombrado |
| `POST /conversations/{conversation_id}/share` | `require_scope("compartir_conversaciones")` |

`GET /projects/{project_id}/conversations` MUST NOT existir. No se renombra a `/areas/{area_id}/…`
ni a ninguna otra forma anidada: ver A3.4 (no hay pantalla que lo pida) y, aunque la hubiera, un
listado anidado sería la misma promesa que el listado por persona con un filtro, y **dos caminos con
la misma promesa son dos lugares donde divergir**.

**Que las cuatro sin permiso nombrado no exijan capacidad NO es una nota de desvío por ruta: es una
regla única.** El vocabulario vigente de autorización son las cuatro factories —`require(permiso)`,
`require_org(permiso)`, `require_admin_subject()`, `require_scope(permiso opcional)`— y en las cuatro
la demanda MUST ser `require_scope()` **sin** permiso nombrado. El argumento **sobrevive entero**:
consultar, renombrar o borrar **lo propio** MUST NOT exigir un permiso de escritura ni de borrado. Un
sujeto que sólo puede leer contenido tiene conversaciones, las nombra y las borra; gatearlas con una
capacidad lo dejaría con conversaciones imborrables e irrenombrables. Es el mismo criterio —qué acota
el radio, no qué palabra se nombra— que fija
`radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` más abajo.

**Por qué `require_scope()` y por qué las otras tres factories MUST NOT usarse acá.** `require()`
fail-cierra sin `project_id` y relajarlo está **prohibido**
(`general-query-scope §la-autorizacion-de-scope-es-explicita-y-fail-closed`), así que una ruta sin
colección en el path no puede usarla. `require_org()` es admin-only y encerraría el propio historial
de un Miembro detrás de un permiso de administración — modo de falla silencioso en la dirección peor,
porque queda verde para quien lo escribe (que prueba con token de admin) y 403 para todos los demás.
`require_admin_subject()` es la misma objeción, más fuerte. Queda `require_scope()`, que resuelve el
`AccessProfile` contra la base antes de autorizar, no exige ningún `project_id` en ningún lado del
request, y **acepta un scope que resuelve vacío** — que es la propiedad de la que depende A3.2.

**La frontera del recurso es la RLS de propietario** (`org_id` + `owner_user_id`, `FORCE`), no una
decisión de autorización sobre una colección. `require_scope()` decide si el sujeto puede operar;
la política decide sobre qué filas.
(Previously: las rutas eran **cuatro** y todas MUST empezaban con `/projects/{project_id}/`, con el
fundamento de que una ruta sin `project_id` en el path *"daría 403 sistemático salvo construyendo
maquinaria RBAC nueva que consulte la base antes de autorizar"* — maquinaria que `require_scope()`
ya provee. La columna **Auth** enunciaba las cuatro como `Action.READ`, un enum retirado por PR2b.
Luego el listado se desanidó y quedaron **cinco** rutas, cuatro anidadas con `require()` más
`GET /conversations` con `require_scope()`; A3 desanida las cuatro restantes, retira el listado por
colección y unifica la factory. El requirement
`autorizacion-owner-scoped-es-action-read-una-regla-sin-excepciones`, que este bloque había dejado
para "su propio cambio", entra en este delta bajo su nombre nuevo.)

El router MUST cablearse con `include_router` en `api/main.py`. El guardrail de `project_id` opcional
MUST seguir en verde sin modificarse, y el guardrail generalizado —todo endpoint protegido usa
exactamente una de `require()` / `require_org()` / `require_admin_subject()` / `require_scope()`,
nunca ninguna— MUST cubrir las cinco rutas.

#### Scenario: las cinco rutas de conversación existen sin ningún segmento de colección (A3)

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas registradas
- **THEN** existen `GET /conversations`, `GET|PATCH|DELETE /conversations/{conversation_id}` y
  `POST /conversations/{conversation_id}/share`
- **AND** ninguna de las cinco contiene el segmento `{project_id}`
- _Verificación pytest:_ `test_conversation_routes_carry_no_collection_segment` — **reapuntado** desde
  `test_conversation_routes_are_nested_under_projects`

#### Scenario: no queda ninguna ruta de conversación anidada bajo projects (A3)

Control negativo del anterior. Sin él, **agregar** las cinco rutas y **dejar** las anidadas pasa el
escenario de arriba entero, y el 403 que A3.2 cierra sigue vivo por la ruta vieja.

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas cuyo path empieza con `/projects/{project_id}/`
- **THEN** ninguna de ellas es de conversación — sólo quedan las de `sources`
- _Verificación pytest:_ `test_no_conversation_route_remains_under_the_projects_prefix` — **a crear**

#### Scenario: las cinco autorizan con require_scope y ninguna con require (A3)

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se lee la factory de autorización de cada una de las cinco rutas de conversación
- **THEN** las cinco usan `require_scope`
- **AND** cuatro de ellas no declaran ningún `permission_key`, y `POST …/share` declara
  `compartir_conversaciones`
- **AND** ninguna usa `require`, `require_org` ni `require_admin_subject`
- _Verificación pytest:_ `test_conversation_routes_all_authorize_with_require_scope` — **a crear**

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

- **GIVEN** las rutas de conversación después de este cambio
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

**La colección MUST NOT ser un filtro del listado, ni una partición (A3).** El listado MUST NOT
aceptar ningún parámetro de colección. Dos razones, y la primera basta:

1. **Sólo podría acertar sobre filas legadas.** `/query` es el único llamador de
   `insert_conversation` y no escribe `collection_id` (Addendum 2), así que el filtro es un eje que
   envejece hacia cero — la clase R1 de estructura inerte que este repo ya registró.
2. **No tiene consumidor.** Ninguna pantalla del corpus se organiza por carpeta de sensibilidad. La
   premisa *"la pantalla de un área lo necesita"* era falsa; ver A3.4.

**El área tampoco es un filtro en este cambio, y se declara para que apply no lo invente (A3).** El
listado MUST NOT aceptar un parámetro de área. El área viaja como **etiqueta por fila**
(`scope_kind`, `area_id`, `area_name`, arriba), que es lo único que el corpus pide; no hay ningún
requirement, caso de uso ni frame que pida un historial filtrado por área. Agregarlo ahora sería
sustituir un eje inerte por otro. Cuando llegue la pantalla que lo pida, entra con ella y con el
índice que lo sirva.

**El agrupador personal es el ÚNICO filtro del listado.** MUST aceptar un filtro por proyecto
personal; presente, MUST devolver sólo las conversaciones agrupadas en ese proyecto; ausente, MUST
NOT restringir por proyecto. MUST NOT tratarse como un eje de autorización: un proyecto ajeno no
puede devolver nada, porque toda fila alcanzable ya está acotada por `owner_user_id`.

**Por qué ese filtro es necesario y filtrar del lado del cliente NO es equivalente.** Dos razones,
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

**Fuera de alcance, declarado para que apply no lo invente:** no hay filtro de "sin agrupar", no hay
filtro por colección y no hay filtro por área. Las conversaciones que salen de un proyecto ya vuelven
al listado sin filtro, que es lo que UC-P3 y UC-P4 piden.
(Previously: el aislamiento era *"por persona **y** por proyecto"*, el `project_id` del path era
obligatorio y particionaba el resultado —*"dos proyectos ⇒ dos listas disjuntas"*—, y una
conversación con `collection_id IS NULL` no aparecía en ningún listado de ninguna colección; el
requirement autorizaba con `Action.READ` sobre la colección del path. Además, cada elemento llevaba
**exactamente cuatro** campos y el único filtro aceptado era el de colección, de modo que ni el
agrupamiento de una fila ni el detalle de un proyecto personal eran descubribles por el cliente.
Luego pasó a **cinco**, con `project_id`, pero seguía sin transportar el eje de scope, así que la
etiqueta de área por fila no era construible desde el payload. Y hasta A3 el listado aceptaba **dos**
filtros —colección y proyecto personal— y `GET /projects/{project_id}/conversations` MUST se
comportaba como el listado filtrado por su path; A3 retira el filtro de colección y esa ruta.)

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

#### Scenario: el listado no acepta ningún parámetro de colección ni de área (A3)

Control negativo del retiro. Sin él, dejar el parámetro de colección cableado y sin documentar pasa
todos los escenarios de arriba, y el eje inerte sobrevive.

- **GIVEN** el esquema de la ruta `GET /conversations` después de este cambio
- **WHEN** se enumeran sus parámetros de query
- **THEN** están `limit` y el filtro por proyecto personal, y **ninguno más**
- **AND** una request que envíe un parámetro de colección o de área MUST NOT alterar el resultado
- _Verificación pytest:_ `test_list_conversations_accepts_no_collection_or_area_parameter` — **a crear**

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

#### Scenario: el listado devuelve filas de toda colección y de ninguna, sin partición (A3)

Reemplaza a `la misma persona con dos proyectos obtiene dos listas disjuntas` y a
`el filtro por colección devuelve sólo las de esa colección`. La propiedad que aquellos fijaban —que
el eje de colección acotara— se retira con el eje; lo que queda es la propiedad opuesta y verificable:
que la colección **no** acote nada.

- **GIVEN** un JWT cuyo acceso incluye `col-1` y `col-2`, con una conversación propia legada en
  `col-1`, otra legada en `col-2` y una tercera en modo General con `collection_id IS NULL`
- **WHEN** `GET /conversations`
- **THEN** HTTP 200 y las **tres** están en la respuesta
- _Verificación pytest:_ `test_list_conversations_returns_rows_of_every_collection_and_of_none` —
  **reapuntado** desde `test_list_conversations_is_scoped_per_project`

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
| `DELETE /conversations/{conversation_id}` | Sí — **borrado duro e irreversible** de la fila y de todos sus turnos | **Propiedad bajo RLS**: `tenant_owner_isolation_conversations` (`org_id` + `owner_user_id`). Sin capacidad **por diseño**: exigir una dejaría al dueño con una conversación imborrable. Sin colección en el path **por diseño (A3)**: exigirla dejaba al dueño de conjunto vacío con una conversación imborrable por el otro eje |
| `DELETE /personal-projects/{project_id}` | Sí, pero **sólo el agrupamiento** — nunca contenido | **Propiedad bajo RLS**: la política de `personal_projects` (`org_id` + `owner_user_id`, `FORCE`). Las conversaciones vuelven al historial general por `ON DELETE SET NULL (project_id)`, garantía de la base y no del handler |
| `DELETE /personal-projects/{project_id}/conversations/{conversation_id}` | **No** — desagrupa: nulea `conversations.project_id` | **Propiedad bajo RLS** sobre las dos tablas. Al no destruir, MUST NOT exigir una capacidad de borrado |
| `DELETE /areas/{area_id}` | Sí — el Área con sus 3 carpetas fijas y sus 3 Niveles, pero **sólo si nada la usa** | **Capacidad**: `crear_editar_eliminar_areas`, y el handler es **fail-closed**: responde 409 si hay un usuario asignado a un Nivel del Área, si un Nivel del Área tiene algún grant como sujeto, o si un grant de OTRA Área la apunta. **Nunca cascadea** a contenido ni a acceso resuelto, así que el radio es *un Área sin uso* |
| `DELETE /subareas/{subarea_id}` | Sí — sólo la fila de la sub-área | **Capacidad**: `crear_editar_subareas`. `users.subarea_id` queda en NULL por `ON DELETE SET NULL`, y el acceso **no está indexado por sub-área**, así que no cambia el acceso resuelto de ningún sujeto |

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

---

## MODIFIED Requirements (tercer bloque — Addendum 3)

Estos cinco requirements **no estaban en este delta** y nombran la ruta anidada o el enum retirado en
su cuerpo normativo. Entran porque **la unidad es el requirement, no la capability**: dejarlos sería
la novena a la decimotercera instancia de MUST colgado de este ciclo, y tres de ellos viven en una
capability que ya tenía delta — exactamente el modo de falla que este ciclo ya pagó cuatro veces.

### Requirement: guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion

RLS filtra 0 filas cuando el GUC de usuario está vacío (fail-closed correcto para contención), pero
el **fallo ruidoso corresponde al borde**. Por lo tanto MUST existir una guarda explícita, en un
único lugar de la capa `api/`, que rechace un `claims.sub` vacío **ANTES de abrir la transacción**,
con el mismo criterio fail-closed que `_resolve_project_id` le da a `project_id=""`.

La guarda MUST aplicarse a los **seis** handlers que leen, escriben o borran conversaciones: las
**cinco** rutas de conversación y `POST /query`. MUST responder 403 en `application/problem+json` y
MUST NOT ejecutar ningún SQL de negocio antes de rechazar. Así "una política que raje donde su
hermana filtra" deja de ser posible: el caso ruidoso nunca llega a la base.

**La guarda MUST vivir en las factories, no en los routers, y por eso el desanidado no la mueve.**
Las cuatro factories la tienen —`require_scope()` incluida (`rbac.py:436-437`)—, así que cambiar de
`require()` a `require_scope()` conserva la cobertura sin copiarla. Copiarla por router serían N
copias mañana, y quien se olvide de una embarca un artefacto de RLS en vez de un 403.
(Previously: la guarda cubría **cinco** handlers —las **cuatro** rutas anidadas más `POST /query`— y
el escenario positivo invocaba `GET /projects/{project_id}/conversations`, una ruta que A3 retira.)

Para el borrado la guarda es además lo que evita el peor caso: un `sub` vacío que llegara a la base
haría que la compuerta del borrado no matcheara y el caller recibiría un 404 sobre una conversación
que **sí** es suya.

#### Scenario: un sub vacío es rechazado con 403 antes de tocar la base

- **GIVEN** un JWT válido cuyo claim `sub` es la cadena vacía
- **WHEN** se invoca cada una de las seis rutas (las cinco de conversación y `POST /query`)
- **THEN** la respuesta es HTTP 403 en formato `application/problem+json`
- **AND** no se ejecutó ningún statement de negocio contra PostgreSQL (verificado con un espía de
  statements: sólo pudo correr, como máximo, el arranque de la conexión)
- **AND** en el caso del `DELETE`, ninguna fila de `conversations` ni de `conversation_messages` fue
  eliminada
- _Verificación pytest:_ `test_empty_sub_claim_returns_403_before_opening_transaction` — test
  EXISTENTE, **cuerpo modificado** (misma propiedad, seis rutas, rutas nuevas)

#### Scenario: un sub presente no es afectado por la guarda

Control positivo, sin el cual una guarda que rechace **todo** pasa el escenario de arriba entero.

- **GIVEN** un JWT válido con `sub` no vacío
- **WHEN** se invoca `GET /conversations`
- **THEN** la respuesta es HTTP 200
- _Verificación pytest:_ `test_non_empty_sub_claim_passes_the_edge_guard` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

---

### Requirement: detalle-de-conversacion-con-turnos-acotados-por-limit

`GET /conversations/{conversation_id}` MUST autorizar con `require_scope()` sin permiso nombrado y
devolver HTTP 200 con la conversación y sus turnos ordenados por `turn_index ASC`. MUST aceptar
`limit` (con default y máximo duro, mismo criterio que el listado) y `before` para acotar la
ventana; fuera de rango MUST responder 422.
(Previously: la ruta era `GET /projects/{project_id}/conversations/{conversation_id}` y autorizaba
con `Action.READ` —enum retirado por PR2b—; A3 retira el segmento de colección y fija la factory
vigente.)

Cada turno MUST emitir **los dos** campos de confianza —`confidence` y `retrieval_agreement`— con el
mismo valor: `confidence` está deprecado pero **no se puede dejar de emitir**
(`api/schemas/query.py:84-103` documenta la cadena de fallo exacta y
`apps/frontend/tests/unit/ChatPanel.test.tsx` la fija). Un turno fallido MUST aparecer con
`answer: null` en vez de omitirse (Q4).

El detalle MUST devolver la ventana **más reciente** de turnos, no la más vieja. El orden de
SALIDA es `turn_index ASC`, pero la ventana que se acota con `limit` MUST ser la del final de la
conversación: abrir una conversación larga por sus turnos más viejos obliga al usuario a paginar
hasta donde estaba.

#### Scenario: el detalle devuelve los turnos en orden ascendente

- **GIVEN** una conversación propia con tres turnos
- **WHEN** `GET /conversations/{id}`
- **THEN** HTTP 200 y los turnos vienen ordenados por `turn_index` ascendente
- _Verificación pytest:_ `test_get_conversation_detail_returns_turns_ordered_by_turn_index_asc` —
  test EXISTENTE, **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: la ventana acotada es la más reciente, no la más vieja

Este escenario existe porque el anterior **no puede fallar por la razón que importa**. Con tres
turnos sembrados y un `limit` por default mayor que tres, `ORDER BY turn_index ASC LIMIT` y
`ORDER BY turn_index DESC LIMIT` seguido de invertir la tupla devuelven exactamente lo mismo. La
propiedad que distingue las dos implementaciones es `turnos > limit`, y ningún escenario la
ejercitaba.

Se pasa un `limit` explícito y pequeño en vez de sembrar `limit + 1` turnos con el default: una
fixture de 51 filas es lenta y la propiedad que hace falta es la relación entre las dos
cantidades, no un conteo absoluto.

- **GIVEN** una conversación propia con **tres** turnos, `turn_index` **0, 1 y 2**
- **WHEN** `GET /conversations/{id}?limit=2`
- **THEN** la respuesta trae los turnos `turn_index` **1 y 2**, en ese orden — los **dos últimos**
  de los tres sembrados
- **AND** MUST NOT traer el turno `turn_index` 0
- _Verificación pytest:_ `test_detail_window_is_the_most_recent_turns_not_the_oldest` — test
  EXISTENTE, **cuerpo modificado** (misma propiedad, ruta nueva)
- _Nota:_ una implementación con `ORDER BY turn_index ASC LIMIT 2` devolvería los turnos 0 y 1 y
  fallaría este escenario, que es exactamente su propósito
- _Numeración:_ `turn_index` es **base 0** — el agregado del `INSERT` es
  `COALESCE(MAX(m.turn_index) + 1, 0)`, así que el primer turno de una conversación es 0. El
  escenario se enuncia además de forma posicional ("los dos últimos de los tres sembrados") para que
  la intención sobreviva si la base cambiara. Si la fixture siembra a través del adaptador obtiene
  0/1/2 sola; si siembra por SQL crudo MUST fijar esos valores explícitamente

#### Scenario: cada turno emite confidence y retrieval_agreement

- **GIVEN** una conversación con un turno persistido con `confidence = 0.78`
- **WHEN** se consulta el detalle
- **THEN** el turno trae `confidence` y `retrieval_agreement`, los dos presentes y con el mismo valor
- _Verificación pytest:_ `test_detail_turn_emits_both_confidence_and_retrieval_agreement` — test
  EXISTENTE, **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: un turno fallido aparece con answer nulo

- **GIVEN** una conversación con un turno persistido con `answer = NULL`
- **WHEN** se consulta el detalle
- **THEN** ese turno aparece en la lista con `answer: null` y su `turn_index` en la secuencia
- _Verificación pytest:_ `test_detail_includes_failed_turn_with_null_answer` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: limit fuera de rango en el detalle responde 422

- **GIVEN** un JWT válido y una conversación propia
- **WHEN** se consulta el detalle con `limit=0` y luego con un `limit` por encima del máximo duro
- **THEN** las dos respuestas son HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_detail_limit_out_of_range_returns_422` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: el dueño sin ninguna colección autorizada puede abrir lo suyo (A3)

- **GIVEN** un Miembro de área cuyo Nivel no habilita ninguna carpeta —`profile.collection_ids` es
  vacío— con una conversación propia de dos turnos nacida en modo General
- **WHEN** `GET /conversations/{id}`
- **THEN** HTTP 200 con los dos turnos — nunca 403
- _Verificación pytest (integración, Postgres real):_
  `test_owner_with_an_empty_authorized_set_can_open_their_own_conversation` — **a crear**

---

### Requirement: renombrado-de-conversacion-propia-no-exige-permiso-nombrado

`PATCH /conversations/{conversation_id}` MUST aceptar `{ "title": ... }` y devolver HTTP 200 con la
conversación actualizada.

**Autoriza con `require_scope()` SIN permiso nombrado, y eso ya no es un desvío: es la regla.**
Razón: un permiso de escritura en este código gatea cambios al **conocimiento compartido** (fuentes,
documentos); el título de la conversación propia no es conocimiento compartido. La frontera real es
`owner_user_id` y la impone la base con RLS, no el código de aplicación. Exigir un permiso de
escritura dejaría a un sujeto de sólo lectura con conversaciones que no puede titular. Se lee junto a
`autorizacion-owner-scoped-sin-permiso-nombrado-una-regla-sin-excepciones`, que lo enuncia para las
cinco rutas más `POST /query`.
(Previously: la ruta era `PATCH /projects/{project_id}/conversations/{conversation_id}`, y el
requirement decía *"Autoriza con `Action.READ`, y esto es un desvío declarado (Q1/D5)"* nombrando
`Action.WRITE` y el rol `viewer`. El enum `Action` fue retirado por PR2b —`grep "class Action"
apps/backend/src/` devuelve cero, verificado— y la escalera monótona que lo sostenía no existe: el
desvío por ruta ya había sido reemplazado por una regla única. A3 retira además el segmento de
colección del path.)

`title` MUST validarse: no vacío después de recortar espacios y con el mismo máximo de largo que el
título derivado; violarlo MUST responder 422 en `application/problem+json`. El renombrado MUST
actualizar `updated_at` por el trigger, sin que el escritor lo mencione. El cuerpo de la respuesta
MUST ser la misma proyección angosta del listado.

#### Scenario: renombrar la conversación propia devuelve 200 con el título nuevo

- **GIVEN** un JWT con rol `analyst` y una conversación propia
- **WHEN** `PATCH /conversations/{id}` con `{"title": "Onboarding RRHH"}`
- **THEN** HTTP 200 y el body trae `title == "Onboarding RRHH"`
- **AND** `updated_at` quedó mayor que su valor anterior
- _Verificación pytest:_ `test_patch_conversation_title_returns_200_with_new_title` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: renombrar sube la conversación al tope de la lista — efecto aceptado, no bug

El trigger `BEFORE UPDATE` no distingue qué columna cambió, así que el `PATCH` de título mueve
`updated_at` igual que un turno nuevo y la conversación renombrada pasa al tope del orden
`updated_at DESC`. **Se acepta y se fija por escenario.**

Se acepta porque suprimirlo exigiría deshabilitar el trigger en ese statement — exactamente la
clase de cosa que cada escritor tendría que recordar, que es la razón textual por la que el
precedente (`sources_set_updated_at`) eligió un trigger en vez de un `SET` por statement.

Se fija por escenario porque sin él el comportamiento parece un defecto: quien mire la lista del
sidebar va a ver una conversación vieja saltar al tope tras un renombrado y no va a tener forma de
saber si es intencional.

- **GIVEN** dos conversaciones propias, la A con `updated_at` más viejo que la B
- **AND** el listado devuelve `[B, A]`
- **WHEN** `PATCH` del título de **A**
- **AND** se vuelve a pedir el listado
- **THEN** el orden es `[A, B]`
- _Verificación pytest:_ `test_rename_lifts_conversation_to_top_of_activity_order` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: un sujeto sin ningún permiso de escritura puede renombrar su propia conversación

- **GIVEN** un JWT de un Miembro de área sin ningún `permission_key` de gestión de contenido, y una
  conversación propia
- **WHEN** `PATCH /conversations/{id}` con un título válido
- **THEN** HTTP 200 — esta es exactamente la capacidad que la ausencia de permiso nombrado preserva
  y que exigir una capacidad habría negado
- _Verificación pytest:_ `test_patch_conversation_title_without_any_write_permission_returns_200` —
  **reapuntado** desde `test_patch_conversation_title_with_viewer_role_returns_200`

#### Scenario: un título vacío o sólo espacios responde 422

- **GIVEN** un JWT válido y una conversación propia
- **WHEN** `PATCH` con `{"title": "   "}` y luego con un título por encima del máximo de largo
- **THEN** las dos respuestas son HTTP 422 en formato `application/problem+json`
- **AND** el título persistido no cambió
- _Verificación pytest:_ `test_patch_conversation_invalid_title_returns_422_and_does_not_change_row`
  — test EXISTENTE, **cuerpo modificado** (misma propiedad, ruta nueva)

#### Scenario: el dueño sin ninguna colección autorizada puede renombrar lo suyo (A3)

- **GIVEN** un Miembro de área cuyo Nivel no habilita ninguna carpeta —`profile.collection_ids` es
  vacío— con una conversación propia nacida en modo General
- **WHEN** `PATCH /conversations/{id}` con un título válido
- **THEN** HTTP 200 — nunca 403
- _Verificación pytest (integración, Postgres real):_
  `test_owner_with_an_empty_authorized_set_can_rename_their_own_conversation` — **a crear**

---

### Requirement: autorizacion-owner-scoped-sin-permiso-nombrado-una-regla-sin-excepciones

Los handlers de conversación propia MUST autorizarse con `require_scope()` **sin permiso nombrado**
—la regla es única, no una desviación por ruta— y `POST /query` MUST hacer lo mismo. La única
excepción es `POST /conversations/{conversation_id}/share`, que exige
`compartir_conversaciones` porque compartir **sí** es una capacidad y
`conversation-sharing-area-level` la nombra.

Razón: el título y el contenido de la conversación propia no son conocimiento compartido de la
organización; la frontera real es `owner_user_id` y la impone la base con RLS. Un sujeto puede crear
conversaciones en `POST /query`, y si los handlers de lectura, renombrado o borrado exigieran una
capacidad de escritura o de borrado quedaría con filas que no puede ni titular ni eliminar.

**Y la regla MUST NOT reintroducirse por el eje de la colección.** Exigir que el llamante pertenezca
a una colección para llegar a **lo suyo** produce el mismo estado —una fila permanentemente
inalcanzable— por un eje distinto, y para el sujeto de §5.3 lo produce siempre. Ver A3.
(Previously: *"Los cuatro handlers de conversación (las cuatro rutas) MUST autorizarse con
**`Action.READ`**"*, con el fundamento enunciado contra `Action.WRITE`, `Action.DELETE` y el rol
`viewer`. El enum `Action` fue retirado por PR2b —`grep "class Action" apps/backend/src/` devuelve
cero, verificado—, así que el requirement gobernaba con vocabulario inexistente; el escenario
`test_conversation_handlers_all_authorize_with_action_read` no podía expresar la propiedad que decía
verificar. Además eran **cuatro** rutas y ahora son **cinco**, `share` no figuraba, y A3 cambia la
factory de `require()` a `require_scope()`.)

#### Scenario: las cinco rutas de conversación y POST /query autorizan sin permiso nombrado

- **GIVEN** la app FastAPI de producción
- **WHEN** se lee la demanda de autorización del closure de la factory que protege cada una de las
  seis rutas
- **THEN** las cinco sin capacidad —`GET /conversations`, `GET|PATCH|DELETE
  /conversations/{conversation_id}` y `POST /query`— devuelven `None` como `permission_key`
- **AND** `POST /conversations/{conversation_id}/share` devuelve `compartir_conversaciones`
- **AND** ninguna de las seis reporta "ninguna decisión de autorización"
- _Verificación pytest:_ `test_owner_scoped_handlers_demand_no_named_permission` — **reapuntado**
  desde `test_conversation_handlers_all_authorize_with_action_read`

#### Scenario: un sujeto sin ninguna capacidad de contenido ejerce las cinco rutas

Control positivo del anterior, y el que hace fallar una implementación que gatee cualquiera de las
cinco: leer la firma de una dependencia no prueba que el request llegue.

- **GIVEN** un JWT de un Miembro de área con **cero** `permission_key` de gestión de contenido y una
  conversación propia
- **WHEN** invoca el listado, el detalle, el renombrado y el borrado de esa conversación
- **THEN** las cuatro responden 2xx, nunca 403
- _Verificación pytest (integración):_ `test_a_subject_with_no_content_capability_can_use_all_own_conversation_routes`
  — **a crear**

---

### Requirement: rastro-de-auditoria-del-borrado-en-una-sola-linea-de-log

Después de que la transacción de `DELETE /conversations/{conversation_id}` cierra **exitosamente**,
MUST emitirse **exactamente una** línea de log en nivel **INFO**, espejando la línea de auditoría de
`delete_source`. El log MUST portar `org_id`, `conversation_id`, `turns_deleted` (el conteo exacto de
turnos que desaparecieron) y el **scope de la fila borrada** (`scope_kind`, y `area_id` cuando el
scope es de área). MUST NOT portar `owner_user_id` (se barró de projections y spans por privacidad).

**El `project_id` sale del log y lo reemplaza el scope de la fila (A3).** La línea vieja lo tomaba
del path, y ese segmento ya no existe. Reemplazarlo por el `collection_id` de la fila sería peor que
omitirlo: es `NULL` en toda fila nueva, así que la línea de auditoría diría `None` para el 100 % de
los borrados futuros — una columna de auditoría constante es ruido que aparenta ser dato. El
`(scope_kind, area_id)` de la fila es el eje honesto (Addendum 2) y está poblado siempre.
(Previously: la ruta era `DELETE /projects/{id}/conversations/{id}` y la línea MUST portaba
`project_id`, tomado del path.)

Esta línea se adopta como una **STATED ASSUMPTION** — el usuario **NO HA DECIDIDO** sobre este
punto (D6). El log no puede responder la pregunta *"quién la borró?"* porque `owner_user_id` está
explícitamente barrado de projections/spans. Y una operación que persiste las preguntas del usuario,
aunque sea de corta duración, puede llevar una **obligación de retención** que una línea de log no
satisface. Si el usuario descubre una necesidad de auditoría que nombre al actor o que persista el
contexto, la línea se modifica en un solo sitio (`api/routers/conversations.py`), reversible en una
línea.

#### Scenario: delete exitoso emite exactamente una línea de auditoría

- **GIVEN** un espía de logs en nivel INFO
- **WHEN** `DELETE /conversations/{id}` de una conversación propia de área con dos turnos
- **THEN** se captura exactamente una línea INFO
- **AND** contiene `org_id`, `conversation_id`, `scope_kind`, `area_id` y `turns_deleted=2`
- **AND** MUST NOT contener `project_id` ni `owner_user_id`
- _Verificación pytest:_ `test_delete_conversation_logs_one_audit_line_with_org_scope_and_turn_count`
  — **reapuntado** desde `test_delete_conversation_logs_one_audit_line_with_org_project_id_and_turn_count`

#### Scenario: el borrado de una conversación General audita scope general sin área

Control positivo del anterior: sin él, una línea con `area_id` cableado a un valor fijo pasa el
escenario de arriba igual que la correcta.

- **GIVEN** un espía de logs en nivel INFO y una conversación propia con `scope_kind = 'general'`
- **WHEN** `DELETE /conversations/{id}`
- **THEN** la línea trae `scope_kind = "general"` y `area_id` nulo
- _Verificación pytest:_ `test_delete_of_a_general_conversation_audits_general_scope_with_no_area` —
  **a crear**

#### Scenario: fallo en gate emite cero líneas de auditoría

- **GIVEN** un espía de logs
- **WHEN** `DELETE` sobre un `conversation_id` inexistente (gate miss)
- **THEN** no se captura ninguna línea de auditoría
- _Verificación pytest:_ `test_delete_conversation_gate_miss_emits_no_audit_line` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

---

## ADDED Requirements (Addendum 3)

### Requirement: el-titular-de-conjunto-vacio-alcanza-su-propio-historial

**Un titular cuyo conjunto autorizado de colecciones es vacío MUST poder ejercer las cinco rutas de
conversación propia sobre sus propias filas.** Ninguna ruta de conversación propia MUST exigir
pertenencia a una colección: si `POST /query` persiste una conversación para ese sujeto —y MUST
hacerlo, `general-query-scope §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error`—, entonces
esa fila MUST ser legible, continuable, renombrable, borrable y compartible por su dueño.

**La propiedad es de cierre, no de ruta:** todo estado que el sistema le permite CREAR a un sujeto,
el sistema MUST permitirle LEERLO y DESTRUIRLO. Una fila creable e inalcanzable es el estado que
`api/routers/conversations.py` ya declara *"actively WRONG"* —*"a permanently undeletable row"*— y
que este cambio cerró por el eje del permiso nombrado; A3 lo cierra por el eje de la colección.

**El conjunto vacío es una configuración LEGAL, no un error de aprovisionamiento**, y por eso el
defecto MUST NOT cerrarse aprovisionando ni rechazando: §5.3 admite un Miembro de área cuyo Nivel no
habilita ninguna carpeta, y `authorize_scope` tiene prohibido colapsar *scope vacío* con *scope
irresoluble*.

Este requirement MUST NOT leerse como permiso para relajar ninguna otra frontera: la frontera del
recurso sigue siendo la RLS de propietario, y las rutas de **contenido** (`/projects/{project_id}/…`)
conservan su 403 por membresía sin cambios.

#### Scenario: el ciclo completo de una conversación con conjunto autorizado vacío

Escenario de extremo a extremo, y es el que reproduce el defecto: cada paso por separado ya está
cubierto arriba, pero lo que estaba roto era la **secuencia** —se podía crear y listar, y no se podía
abrir ni borrar—.

- **GIVEN** un Miembro de área correctamente aprovisionado cuyo Nivel no habilita ninguna carpeta, de
  modo que `profile.collection_ids` es vacío
- **WHEN** hace `POST /query` en modo General, y luego, con el `conversation_id` que la respuesta
  devolvió: `GET /conversations`, `GET /conversations/{id}`, `PATCH /conversations/{id}` y
  `DELETE /conversations/{id}`
- **THEN** el `POST /query` responde 200 con 0 chunks y la conversación queda persistida
- **AND** las cuatro operaciones siguientes responden 2xx — **ninguna** responde 403
- **AND** después del `DELETE`, la fila y sus turnos no existen
- _Verificación pytest (integración, Postgres real):_
  `test_owner_with_an_empty_authorized_set_completes_the_full_conversation_lifecycle` — **a crear**

#### Scenario: control positivo — un titular con colecciones sigue teniendo el mismo ciclo

Sin este control, una implementación que rompa el caso normal para arreglar el vacío pasa el
escenario de arriba entero.

- **GIVEN** un Miembro con dos colecciones habilitadas
- **WHEN** ejecuta la misma secuencia sobre una conversación de área
- **THEN** las cinco operaciones responden 2xx y el borrado destruye la fila
- _Verificación pytest (integración):_ `test_owner_with_collections_completes_the_same_lifecycle` —
  **a crear**

#### Scenario: la frontera de propietario NO se relaja

Control negativo, y el que impide leer este requirement como una apertura.

- **GIVEN** dos personas de la misma organización, la segunda con `profile.collection_ids` vacío
- **WHEN** la segunda invoca `GET`, `PATCH` y `DELETE` sobre el `conversation_id` de la primera
- **THEN** las tres responden 404 —invisible bajo RLS, mismo criterio que
  `conversacion-invisible-por-rls-responde-404-no-403`— y nunca 200
- **AND** la conversación de la primera sigue existiendo intacta
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación):_
  `test_an_empty_set_subject_still_cannot_reach_another_owners_conversation` — **a crear**

---

### Requirement: toda-ruta-de-require-scope-declara-su-scope-o-esta-en-una-lista-razonada

`_resolve_conversation_scope` cae a **General** cuando el request no declara `scope_kind`, y su
propio docstring declara que la guarda contra el abuso de ese default *"todavía no existe"* y que la
DEBE escribir la unidad 3.5, *"en el mismo commit que le da a esta factory su primer endpoint"*. A3
suma a `require_scope()` las cuatro rutas de conversación propia que desanida, así que MUST existir
el guardrail `test_require_scope_routes_declare_a_scope_or_are_allowlisted`.

**Corrección C1 — ni este requirement ni el guardrail MUST nombrar un conteo absoluto de rutas.**
La primera redacción decía que A3 llevaba los endpoints de `require_scope()` *"de uno a seis"* y
pedía un escenario con *"exactamente seis entradas"*. **Era falso al escribirse y se verificó contra
la app:** el conteo omitía las **siete** rutas de `personal-projects` que PR4 registró en esta misma
factory, así que el conjunto ya era nueve antes de A3 y es trece después. Hardcodear seis habría
dejado el guardrail **rojo contra una app correcta**, que es peor que uno vacuo. Y el defecto no es
el número equivocado sino la clase: **cualquier ruta nueva sobre esta factory vuelve falso el
número el día que se agrega**, así que un conteo absoluto es un requirement que caduca solo. Lo que
se exige es una **igualdad exacta de conjuntos** contra un inventario declarado, que es
estrictamente más fuerte que cualquier total y no envejece.

El guardrail MUST enumerar toda ruta protegida por `require_scope()` y exigir que cada una **declare
un scope en su request** o **esté en una lista razonada**, con una razón escrita por entrada — el
mismo mecanismo que `_NO_AUTHORIZATION_DECISION`. Poner un endpoint de contenido en esta factory sin
declarar scope MUST ser un acto visible y revisable, nunca una omisión silenciosa.

**Las cinco rutas de conversación propia MUST estar en la lista razonada, con esta razón:** el scope
de una conversación vive en su FILA (`scope_kind`/`area_id`), no en la URL ni en el body, y a la
altura de una dependencia todavía no hay transacción con la que leerlo; su frontera es la RLS de
propietario, no el scope. `POST /query` MUST NOT estar en la lista: declara su scope en el body.

**El conjunto recorrido MUST derivarse de la app registrada**, nunca del inventario: un guardrail
que lee la lista como fuente de verdad no puede fallar nunca.

**El guardrail MUST NOT poder pasar por vacuidad.** Un guardrail que recorre un conjunto vacío pasa
sin poder fallar y además afirma que sí protege — la clase que este repo ya midió tres veces. Por eso
el guardrail MUST aseverar además que el conjunto recorrido **no está vacío** y que es **exactamente
igual** al inventario declarado. El inventario MUST tener sus **dos** mitades escritas —las rutas
allowlisteadas y las que declaran su scope— y las dos MUST ser disjuntas: sin la segunda mitad, una
ruta nueva que declare su scope entra sin que nadie la registre, y con un total en vez de un
conjunto una ruta que se va y otra que llega en el mismo commit se cancelan.

#### Scenario: toda ruta de require_scope declara scope o está allowlisteada con razón

- **GIVEN** la app FastAPI de producción
- **WHEN** se enumeran las rutas protegidas por `require_scope()`
- **THEN** el conjunto no está vacío y contiene `POST /query`
- **AND** es **exactamente igual** al inventario declarado — ninguna aserción nombra un total
- **AND** cada una declara `scope_kind` en su request o figura en la lista razonada con una razón no
  vacía
- _Verificación pytest:_ `test_require_scope_routes_declare_a_scope_or_are_allowlisted` — **a crear**

#### Scenario: una ruta de require_scope sin scope y sin entrada en la lista falla el guardrail

Control positivo sin el cual la lista puede crecer sola: si el guardrail se implementa leyendo la
lista como fuente de verdad en vez de la app, nunca falla.

- **GIVEN** una app fixture con una ruta protegida por `require_scope()` que no declara `scope_kind`
  y **no** está en la lista razonada
- **WHEN** se corre el guardrail
- **THEN** falla, nombrando el método y el path de la ruta
- _Verificación pytest:_ `test_an_undeclared_require_scope_route_fails_the_guardrail` — **a crear**

#### Scenario: una entrada de la lista con razón vacía falla el guardrail

- **GIVEN** una app fixture cuya ruta de `require_scope()` figura en la lista con razón vacía
- **WHEN** se corre el guardrail
- **THEN** falla
- _Verificación pytest:_ `test_an_allowlist_entry_without_a_reason_fails_the_guardrail` — **a crear**

#### Scenario: una entrada rancia de la lista falla el guardrail (C1)

Mitad complementaria de la igualdad de conjuntos. Sin ella, la lista sigue excusando una ruta que
dejó de existir, y una excusa sin sujeto es exactamente lo que preaprueba a la próxima ruta que
reutilice ese método y path.

- **GIVEN** un inventario que allowlistea una ruta que la app ya no protege con `require_scope()`
- **WHEN** se corre el guardrail
- **THEN** falla, nombrando la entrada rancia
- _Verificación pytest:_ `test_a_stale_allowlist_entry_fails_the_guardrail` — **a crear**

#### Scenario: una ruta que declara su scope pero no está en el inventario falla el guardrail (C1)

**Es el escenario que un conteo no puede tener, y por eso es el matador de C1.** Una ruta que
declara `scope_kind` pasa el predicado de arriba sin figurar en ninguna lista; con un total, que
entre una y se vaya otra en el mismo commit deja el número intacto. Sólo la igualdad de conjuntos lo
ve.

- **GIVEN** una app fixture con una ruta de `require_scope()` que **sí** declara `scope_kind` en su
  body, y un inventario declarado que no la incluye
- **WHEN** se corre el guardrail
- **THEN** falla, nombrando la ruta que sobra en la app
- _Verificación pytest:_ `test_a_declaring_route_missing_from_the_inventory_fails_the_guardrail` —
  **a crear**

#### Scenario: control positivo — agregar una ruta a la factory y al inventario deja el guardrail verde (C1)

Sin él, un guardrail que falle siempre satisface los tres negativos de arriba, y —lo que C1 arregla—
uno que hardcodee un total quedaría rojo contra una app correcta sin que ningún escenario lo diga.

- **GIVEN** una app fixture con una ruta de `require_scope()` nueva, registrada también en el
  inventario declarado con su razón
- **WHEN** se corre el guardrail
- **THEN** pasa
- _Verificación pytest:_ `test_a_new_route_registered_in_the_inventory_keeps_the_guardrail_green` —
  **a crear**

