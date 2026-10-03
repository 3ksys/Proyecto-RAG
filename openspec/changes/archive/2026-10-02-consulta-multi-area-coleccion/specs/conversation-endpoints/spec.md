# Delta for conversation-endpoints

Base: `openspec/specs/conversation-endpoints/spec.md`. Cambio: `consulta-multi-area-coleccion`
(carril Grande). Notación de alcance: `query-scope-selection` (encabezado).

Tres cosas cambian para estas rutas:

1. **El eje de alcance de la fila** pasa de `(scope_kind, area_id)` a General | selección de
   entradas (`query-scope-selection`). Listado, renombrado, auditoría de borrado y copia al compartir
   lo transportan entero.
2. **`conversations.collection_id` se retira** (alcance agrupado, regla 5). No viajaba en el cable
   (`api/schemas/conversations.py:92`); lo que cambia son los escenarios que la nombraban como
   precondición (`collection_id IS NULL`, filas legacy "en `col-1`"), que dejan de ser construibles.
3. **§5.6 retroactiva en TODA conversación** (Q1, Q2): cada lectura del detalle re-evalúa el acceso
   ACTUAL del lector y oculta los turnos cuyas citas no puede leer. Reemplaza el snapshot
   (`conversation-sharing-area-level §compartir-es-snapshot-y-el-riesgo-esta-aceptado`, REMOVED).

**Qué pierde el usuario que hoy tiene.** En sus propias conversaciones, deja de ver los turnos cuyas
citas vienen de carpetas que su Nivel ya no habilita (hoy los ve siempre), y los turnos legacy cuya
fuente ya estaba borrada al migrar o cuyo `source_url` está en más de una carpeta (fail-closed, Q2,
resuelto por el backfill de la migración). El receptor de una
compartida pierde la garantía de snapshot.

- **ADDED** `la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`.
- **MODIFIED** `listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`,
  `detalle-de-conversacion-con-turnos-acotados-por-limit`,
  `compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo`,
  `rastro-de-auditoria-del-borrado-en-una-sola-linea-de-log`,
  `compartir-conversacion-copia-con-el-scope-declarado-de-la-fila-origen` (se invierte el párrafo de
  snapshot), `toda-ruta-de-require-scope-declara-su-scope-o-esta-en-una-lista-razonada`.

`el-titular-de-conjunto-vacio-alcanza-su-propio-historial` **no cambia**: una conversación General
nacida con conjunto vacío no tiene citas, así que sus turnos son siempre visibles
(`§la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`, turnos sin citas), y su
repregunta General nunca degrada (`query-scope-selection §revocacion-entre-turnos-degrada-y-avisa`).

## ADDED Requirements

### Requirement: la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector

Trazabilidad: §5.6 (`docs/requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md:313-322`),
que deja abierta la elección snapshot/retroactiva; el usuario eligió **retroactiva** y la extendió a
**toda** conversación, propia y recibida (Q1).

En **cada** lectura de una conversación —`GET /conversations/{conversation_id}` y
`GET /conversations`— el servidor MUST evaluar cada turno contra el **conjunto legible actual del
lector**: las colecciones que sus grants vigentes le habilitan en el momento de la lectura
(`profile.collection_ids`, el mismo conjunto que resolvería General). La evaluación MUST NOT
depender del alcance de la conversación, de quién la creó ni de si es una copia compartida, y MUST
NOT reutilizar el resultado de una lectura anterior.

La procedencia de cada turno es `conversation_messages.source_collection_ids`
(`conversation-persistence §cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`). Un turno
es **visible** si y solo si su procedencia **no es `NULL`** y está **contenida** en el conjunto
legible del lector:

| `source_collection_ids` | Visibilidad |
|---|---|
| `'{}'` (sin citas: rechazo, falta de contexto, turno fallido con `answer` nulo — T8) | visible siempre |
| no vacío | visible sii **todas** sus colecciones están en el conjunto legible del lector |
| `NULL` (procedencia incierta: turno legacy que el backfill no pudo resolver, Q2) | **oculto** para todo lector |

Una colección borrada deja en la procedencia un id que ningún perfil contiene: el turno queda oculto.

**Turno oculto.** MUST seguir apareciendo en su posición, como marcador con `id`, `turn_index`,
`created_at` y `hidden: true`, y con `question`, `answer`, `sources`, `usage`, `confidence` y
`retrieval_agreement` nulos. El contenido MUST nulificarse en la propia consulta SQL, de modo que no
salga de la base. Ocupa su lugar en la ventana de `limit`/`before` como cualquier otro turno, y el
cursor `before` sigue siendo válido.

**Estado de acceso.** El detalle y cada fila del listado MUST traer
`access_state: "ok" | "partial" | "blocked"`, calculado sobre **todos** los turnos de la
conversación, no sobre la página: `ok` si ningún turno está oculto, `partial` si alguno lo está y
alguno no, y `blocked` si la conversación tiene al menos un turno y **ninguno** es visible.

**Conversación bloqueada.** Con `access_state: "blocked"` el detalle MUST responder HTTP 200 sin
contenido de ningún turno. MUST NOT responder 403 ni 404 por esta regla: la fila sigue siendo del
lector, y renombrarla, borrarla y listarla no cambian
(`§el-titular-de-conjunto-vacio-alcanza-su-propio-historial`, propiedad de cierre).

**Ocultar no es borrar.** Si el lector recupera el acceso, la lectura siguiente MUST volver a
mostrar el turno completo.

**El listado no excluye por esta regla.** `GET /conversations` MUST seguir devolviendo toda
conversación propia —también las recibidas por compartir, que son filas propias del receptor—,
incluidas las bloqueadas, con su `title` **original** sin modificar y su `message_count` sin cambios.
La marca visible de conversación bloqueada la agrega el cliente a partir de `access_state`
(`chat-query §una-conversacion-bloqueada-se-lista-con-su-titulo-y-la-marca-de-no-disponible`).
**Trade-off aceptado por el usuario** (2026-10-02, `exploration.md` Q3 de spec/design): el título
original —derivado de la primera pregunta, que puede estar oculta— queda visible; se eligió frente a
un título neutro.

**Un turno oculto MUST NOT alimentar ninguna repregunta.** Hoy el pipeline RAG no usa historial (C4
de la propuesta); si alguna vez lo usa, los turnos que este requirement oculta para el lector MUST
NOT llegar al retrieval ni a la generación de su repregunta.

#### Scenario: un turno propio que cita una carpeta revocada se oculta

- **GIVEN** una conversación propia con tres turnos: el primero cita `Tecnología/P`, el segundo
  `Tecnología/C` y el tercero `Tecnología/P`
- **WHEN** el dueño pierde `(Tecnología, C)` y abre el detalle
- **THEN** HTTP 200, el primero y el tercero vienen completos y el segundo viene con `hidden: true`,
  su `id`, su `turn_index`, su `created_at` y `question`, `answer` y `sources` nulos
- **AND** `access_state == "partial"`
- _Verificación pytest (integración, Postgres real, frontera de seguridad — cubierta también por
  mutación; requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_an_own_turn_citing_a_revoked_folder_is_hidden_on_read`

#### Scenario: un turno que cita dos carpetas se oculta si falta cualquiera

- **GIVEN** un turno que cita `Tecnología/P` y `Marketing/C`
- **WHEN** el lector conserva `(Tecnología, P)` y pierde `(Marketing, C)`
- **THEN** el turno viene oculto — no basta con leer una de sus carpetas
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_turn_is_hidden_when_any_of_its_cited_folders_is_unreadable`

#### Scenario: recuperar el acceso vuelve a mostrar el turno

- **GIVEN** el turno oculto del escenario anterior
- **WHEN** un Admin le devuelve `(Marketing, C)` al lector y éste abre el detalle otra vez
- **THEN** el turno viene completo, con su pregunta, su respuesta y sus citas
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_regaining_access_shows_the_hidden_turn_again`

#### Scenario: un turno sin citas es siempre visible

- **GIVEN** un turno con `source_collection_ids = '{}'` (falta de contexto) y otro fallido con
  `answer` nulo y `'{}'`
- **WHEN** el lector no tiene ninguna carpeta habilitada
- **THEN** los dos vienen completos y `access_state == "ok"`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_turn_without_citations_is_always_visible`

#### Scenario: sin ningún turno visible la conversación se bloquea con 200

- **GIVEN** una conversación propia cuyos dos turnos citan sólo `Tecnología/C`
- **WHEN** el dueño pierde `(Tecnología, C)` y abre el detalle
- **THEN** HTTP 200 con `access_state == "blocked"` y ningún contenido de turno
- **AND** `GET /conversations` la sigue listando con su `title` original y `access_state == "blocked"`,
  y `PATCH` y `DELETE` sobre ella responden 2xx
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_conversation_with_no_visible_turn_is_blocked_but_stays_listed_and_deletable`

#### Scenario: el estado bloqueado se calcula sobre toda la conversación, no sobre la página

- **GIVEN** una conversación de tres turnos donde sólo el `turn_index` 0 es visible
- **WHEN** `GET /conversations/{id}?limit=2`
- **THEN** los dos turnos de la página vienen ocultos y `access_state == "partial"`, no `"blocked"`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_access_state_is_computed_over_every_turn_not_the_page`

#### Scenario: una procedencia NULL se oculta para todo lector

- **GIVEN** un turno con `source_collection_ids IS NULL` —el backfill de la migración no resolvió su
  fuente (`conversation-persistence §la-migracion-conserva-el-significado-de-cada-conversacion-legacy`)—
- **WHEN** lo lee un usuario con acceso a todas las carpetas de la organización
- **THEN** el turno viene oculto
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación; requiere
  Docker y `KB_REQUIRE_INTEGRATION=1`):_ `test_a_turn_with_null_provenance_is_hidden_for_every_reader`

#### Scenario: una colección borrada oculta los turnos que la citan

- **GIVEN** un turno con procedencia `{col-X}` y la colección `col-X` borrada después
- **WHEN** lo lee un usuario con acceso a todas las carpetas que quedan
- **THEN** el turno viene oculto
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_turn_citing_a_deleted_collection_is_hidden`

#### Scenario: los turnos ocultos ocupan su lugar en la ventana

- **GIVEN** una conversación de tres turnos con `turn_index` 0, 1 y 2, el 2 oculto
- **WHEN** `GET /conversations/{id}?limit=2`
- **THEN** vienen los turnos 1 (completo) y 2 (oculto), en ese orden
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_hidden_turns_keep_their_place_in_the_detail_window`

---

## MODIFIED Requirements

### Requirement: listado-de-conversaciones-propias-por-persona-ordenado-por-actividad

`GET /conversations` MUST devolver HTTP 200 con la proyección angosta de la capacidad
`conversation-persistence`: cada elemento con exactamente `id`, `title`, `updated_at`,
`message_count`, `project_id` —el agrupador personal, `null` cuando la conversación no está
agrupada—, el **eje de alcance** —`scope_kind` (`"general" | "selection"`) y
`scope_entries: [{area_id, area_name, sensitivities}]`, vacío en modo General, con `sensitivities`
`null` para un área completa, en el **orden persistido**— y `access_state`
(`§la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`). Ordenados por
`updated_at DESC` — y el orden lo mantiene la base, no el cliente. El
mismo esquema es el cuerpo del renombrado (`PATCH`), que devuelve esa misma proyección. MUST NOT
incluir ningún identificador de colección
(`query-scope-selection §la-seleccion-viaja-como-pares-area-sensibilidad-y-nunca-como-colecciones`).

**El eje de alcance viaja porque la pantalla lo muestra por fila, y sin él no es construible.** El
historial del sidebar y el detalle de proyecto rotulan **cada** conversación con su alcance (Figma
`2395:20846`, P7). Cada `area_name` MUST resolverse del lado del servidor, en la misma consulta del
listado y sin N+1, como fija `conversation-persistence`: el cliente **no puede** resolverlo contra un
catálogo, porque el único que existe (`GET /areas`) está gateado contra un permiso de Admin
(`api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas`) y el sidebar lo usa todo
usuario. Resolverlo acá cuesta **cero** requests extra: la etiqueta llega en la misma respuesta que
la fila.

**`scope_entries` MUST estar presente siempre, vacío en modo General.** MUST NOT omitirse ni
venir ausente: un campo ausente hace indistinguible "es General" de "el servidor no lo mandó", que es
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
`owner_user_id` es el `sub` del solicitante, **cualquiera sea su alcance**: una selección de una o
varias áreas, el modo General, o agrupadas en un Proyecto personal — incluidas las bloqueadas por
`§la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`. La respuesta MUST NOT
incluir conversaciones de otro dueño, ni siquiera dentro de la misma organización. Es el *historial
general del usuario* que UC-P3 y UC-P4 nombran como el lugar al que una conversación **vuelve**
cuando sale de un proyecto.

**La colección MUST NOT ser un filtro del listado, ni una partición (A3).** El listado MUST NOT
aceptar ningún parámetro de colección. Dos razones, y la primera basta:

1. **No hay columna que filtrar.** `conversations.collection_id` se retiró en
   `consulta-multi-area-coleccion`; antes ya era un eje que envejecía hacia cero, porque `/query`
   nunca la escribía (Addendum 2) — la clase R1 de estructura inerte que este repo ya registró.
2. **No tiene consumidor.** Ninguna pantalla del corpus se organiza por carpeta de sensibilidad. La
   premisa *"la pantalla de un área lo necesita"* era falsa; ver A3.4.

**El área tampoco es un filtro en este cambio, y se declara para que apply no lo invente (A3).** El
listado MUST NOT aceptar un parámetro de área. El área viaja como **etiqueta por fila** (las entradas
del eje de alcance, arriba), que es lo único que el corpus pide; no hay ningún requirement, caso de
uso ni frame que pida un historial filtrado por área. Agregarlo ahora sería sustituir un eje inerte
por otro. Cuando llegue la pantalla que lo pida, entra con ella y con el índice que lo sirva.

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
(Previously: el eje de scope por fila era `scope_kind`, `area_id` y `area_name` —un único área, los
dos últimos `null` en General—, y el aislamiento mencionaba "el modo General (`collection_id IS
NULL`)". Antes: el aislamiento era *"por persona **y** por proyecto"*, el `project_id` del path era
obligatorio y particionaba el resultado —*"dos proyectos ⇒ dos listas disjuntas"*—, y una
conversación con `collection_id IS NULL` no aparecía en ningún listado de ninguna colección; el
requirement autorizaba con `Action.READ` sobre la colección del path. Cada elemento llevaba
**exactamente cuatro** campos y luego cinco, con `project_id`; y hasta A3 el listado aceptaba **dos**
filtros —colección y proyecto personal—.)

#### Scenario: listado devuelve la proyección angosta ordenada por actividad

- **GIVEN** un JWT válido y tres conversaciones propias con distintos `updated_at`
- **WHEN** `GET /conversations`
- **THEN** HTTP 200
- **AND** cada elemento tiene exactamente las claves `id`, `title`, `updated_at`, `message_count`,
  `project_id`, `scope_kind`, `scope_entries` y `access_state`
- **AND** el orden es `updated_at` descendente
- _Verificación pytest:_ `test_list_conversations_returns_narrow_projection_ordered_by_updated_at_desc`
  — test EXISTENTE, **cuerpo modificado** (`scope_entries` y `access_state` reemplazan a
  `area_id`/`area_name`)

#### Scenario: las entradas viajan resueltas y la fila General trae un arreglo vacío

Sin esta pareja, la enumeración de claves de arriba la pasa igual un arreglo cableado a vacío
—y también la pasa una respuesta a la que le **falta** la fila General, porque el escenario no cuenta
filas.

- **GIVEN** dos conversaciones propias, una con `[Tecnología:toda, Marketing:{C}]` y otra en modo General
- **WHEN** `GET /conversations`
- **THEN** la respuesta trae **dos** elementos
- **AND** la primera trae `scope_kind == "selection"` y dos `scope_entries` en ese orden:
  `Tecnología` con `sensitivities: null` y `Marketing` con `sensitivities: ["confidencial"]`, cada
  una con su `area_name` real
- **AND** la General trae `scope_kind == "general"` y `scope_entries` **presente** y vacío
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_list_conversations_resolves_entry_area_names_and_keeps_general_rows_with_no_entries` —
  **reapuntado** desde `test_list_conversations_resolves_area_name_and_keeps_general_rows_with_null`

#### Scenario: el JSON declara el arreglo de entradas incluso en General

- **GIVEN** una conversación propia en modo General
- **WHEN** `GET /conversations` y se inspeccionan las claves del elemento en el JSON crudo
- **THEN** la clave `scope_entries` está presente, con valor `[]`
- _Verificación pytest:_ `test_list_conversations_emits_the_entries_key_as_an_empty_array_not_omitted`
  — **reapuntado** desde `test_list_conversations_emits_area_keys_as_explicit_null_not_omitted`

#### Scenario: project_id viaja por fila y distingue agrupada de no agrupada

Sin esta pareja, un `project_id` cableado a `null` pasa el escenario de arriba exactamente igual que
la implementación correcta, y UC-P3 sigue sin poder ofrecer "quitar" desde el historial.

- **GIVEN** dos conversaciones propias, una agrupada en el proyecto personal `p-1` y otra sin agrupar
- **WHEN** `GET /conversations`
- **THEN** la fila de la agrupada trae `project_id == "p-1"` y la de la otra trae `project_id: null`
- **AND** el renombrado de la agrupada (`PATCH`) devuelve un cuerpo con el mismo `project_id`
- _Verificación pytest:_ `test_list_rows_carry_project_id_null_when_ungrouped_and_set_when_grouped`

#### Scenario: el filtro por proyecto personal devuelve sólo las de ese proyecto

- **GIVEN** conversaciones propias en el proyecto `p-1`, en `p-2` y una sin agrupar
- **WHEN** se pide el listado filtrado por `p-1` y luego por `p-2`
- **THEN** cada respuesta contiene exactamente las de su propio proyecto
- **AND** la conversación sin agrupar no aparece en ninguna de las dos
- _Verificación pytest:_ `test_list_conversations_project_filter_returns_only_that_project`

#### Scenario: el listado sin filtro de proyecto es superconjunto estricto del filtrado

Control positivo del anterior: sin él, una implementación que ignore el filtro y una que lo aplique
siempre pasan el escenario de arriba por caminos distintos, y ninguna se distingue de la correcta.

- **GIVEN** las mismas conversaciones
- **WHEN** se pide `GET /conversations` sin filtro de proyecto y luego filtrado por `p-1`
- **THEN** la respuesta sin filtro contiene **todas**, incluidas las de `p-2` y la sin agrupar
- **AND** la filtrada contiene sólo las de `p-1`
- _Verificación pytest:_ `test_unfiltered_list_is_a_strict_superset_of_the_project_filtered_one`

#### Scenario: el listado no acepta ningún parámetro de colección ni de área (A3)

Control negativo del retiro. Sin él, dejar el parámetro de colección cableado y sin documentar pasa
todos los escenarios de arriba, y el eje inerte sobrevive.

- **GIVEN** el esquema de la ruta `GET /conversations` después de este cambio
- **WHEN** se enumeran sus parámetros de query
- **THEN** están `limit` y el filtro por proyecto personal, y **ninguno más**
- **AND** una request que envíe un parámetro de colección o de área MUST NOT alterar el resultado
- _Verificación pytest:_ `test_list_conversations_accepts_no_collection_or_area_parameter`

#### Scenario: filtrar por un proyecto ajeno devuelve vacío, no contenido ajeno

- **GIVEN** un proyecto personal de otra persona de la misma organización, con conversaciones
  agrupadas en él
- **WHEN** el solicitante pide el listado filtrado por el id de ese proyecto
- **THEN** HTTP 200 con cero elementos — nunca 403, y nunca una fila ajena
- _Verificación pytest:_ `test_filtering_by_a_foreign_project_returns_an_empty_list`

#### Scenario: el listado filtrado por proyecto camina el índice parcial

Sin este escenario, `ix_conversations_project_activity` sigue siendo estructura inerte: existe, su
definición se verifica, y ninguna consulta lo usa.

- **GIVEN** al menos 200 conversaciones sembradas de una misma persona, una parte agrupada en `p-1`,
  y `ANALYZE` corrido
- **AND** `SET LOCAL enable_seqscan = off`
- **WHEN** se pide el `EXPLAIN (FORMAT JSON)` de la consulta de listado filtrada por `p-1`
- **THEN** la cadena externa del plan es `Limit → … → Index Scan` sobre
  `ix_conversations_project_activity`, sin ningún nodo `Aggregate`/`HashAggregate` en el medio
- _Verificación pytest:_ `test_project_filtered_list_plan_scans_the_partial_project_activity_index`

#### Scenario: limit fuera de rango responde 422

- **GIVEN** un JWT válido
- **WHEN** `GET /conversations?limit=0` y luego con `limit=101`
- **THEN** las dos respuestas son HTTP 422 en formato `application/problem+json`
- _Verificación pytest:_ `test_list_conversations_limit_out_of_range_returns_422` — test EXISTENTE,
  **cuerpo modificado**

#### Scenario: una conversación General aparece en el listado de su dueño

Es la razón por la que el eje del listado se movió, y es el escenario que hace operable a la unidad
3.5: sin él, `/query` en modo General crea una fila que ninguna pantalla puede volver a producir y el
usuario la pierde en cuanto recarga.

- **GIVEN** una conversación propia en modo General
- **WHEN** `GET /conversations`
- **THEN** HTTP 200 y esa conversación está en la lista
- **AND** el mismo `id` resuelve en el detalle, el `PATCH` de título y el `DELETE`
- _Verificación pytest:_ `test_a_general_conversation_appears_in_its_owners_list` — test EXISTENTE,
  **fixture modificado** (ya no siembra `collection_id`)

#### Scenario: el listado devuelve filas de todo alcance, sin partición (A3)

La propiedad que fijaba la partición por colección se retiró con el eje; lo que queda es la
propiedad opuesta y verificable: que el alcance **no** acote nada.

- **GIVEN** tres conversaciones propias: una con `[Tecnología:toda]`, otra con `[Marketing:{C}]` y una
  tercera en modo General
- **WHEN** `GET /conversations`
- **THEN** HTTP 200 y las **tres** están en la respuesta
- _Verificación pytest:_ `test_list_conversations_returns_rows_of_every_scope_without_partition` —
  **reapuntado** desde `test_list_conversations_returns_rows_of_every_collection_and_of_none`, cuyo
  fixture sembraba filas legacy con `collection_id`, columna retirada

#### Scenario: una conversación bloqueada sigue en el listado

- **GIVEN** una conversación propia y una recibida por compartir, cuyos detalles hoy responden
  bloqueados
- **WHEN** `GET /conversations`
- **THEN** las dos aparecen con su `title` original —sin ningún texto agregado por el servidor—, su
  `message_count` sin cambios y `access_state == "blocked"`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_a_blocked_conversation_stays_in_the_list_with_its_title_and_count`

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
  test EXISTENTE, sin cambios (`conversation-persistence` ya lo declara así). _Nota de apply
  (B2b):_ el cuerpo sólo cambió en el diccionario de binds (`readable` entra, el `collection_id`
  sobrante sale) porque la sentencia ahora liga el conjunto legible; la aserción —cadena externa
  `Limit → … → Index Scan` sin `Aggregate`— no cambió y sigue verde: las entradas y los conteos
  de `access_state` son subconsultas escalares (`SubPlan`), evaluadas sólo para las filas que
  pasan el `LIMIT`. Lo mismo vale para el escenario del índice parcial de arriba.

### Requirement: detalle-de-conversacion-con-turnos-acotados-por-limit

`GET /conversations/{conversation_id}` MUST autorizar con `require_scope()` sin permiso nombrado y
devolver HTTP 200 con la conversación y sus turnos ordenados por `turn_index ASC`. MUST aceptar
`limit` (con default y máximo duro, mismo criterio que el listado) y `before` para acotar la
ventana; fuera de rango MUST responder 422. Cada turno MUST evaluarse contra el acceso actual del
lector, y la visibilidad de cada turno y el `access_state` MUST seguir
`§la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`.

El detalle MUST traer además `scope`: `kind` (`"general" | "selection"`) y
`entries: [{area_id, area_name, sensitivities, available}]` en el orden persistido, donde
`available` se calcula **en cada lectura** con el perfil del lector y las mismas reglas de
`query-scope-selection §revocacion-entre-turnos-degrada-y-avisa`. Es lo que pinta el selector de
solo lectura y lo que habilita o no el composer (`chat-query
§selector-area-de-consulta-en-una-conversacion-existente`).
(Previously: la ruta era `GET /projects/{project_id}/conversations/{conversation_id}` y autorizaba
con `Action.READ` —enum retirado por PR2b—; A3 retira el segmento de colección y fija la factory
vigente. Hasta `consulta-multi-area-coleccion` todo turno se emitía completo, sin re-evaluar el
acceso del lector.)

Cada turno **visible** MUST emitir **los dos** campos de confianza —`confidence` y
`retrieval_agreement`— con el mismo valor: `confidence` está deprecado pero **no se puede dejar de
emitir** (`api/schemas/query.py:84-103` documenta la cadena de fallo exacta y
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

- **GIVEN** una conversación con un turno visible persistido con `confidence = 0.78`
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
  vacío— con una conversación propia de dos turnos nacida en modo General, sin citas
- **WHEN** `GET /conversations/{id}`
- **THEN** HTTP 200 con los dos turnos completos — nunca 403 — y `access_state == "ok"`
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_owner_with_an_empty_authorized_set_can_open_their_own_conversation`

#### Scenario: el detalle marca cada entrada del alcance como disponible o no

- **GIVEN** una conversación con `[Tecnología:toda, Marketing:{C}]` cuyo lector perdió `(Marketing, C)`
- **WHEN** `GET /conversations/{id}`
- **THEN** `scope.kind == "selection"` y `scope.entries` trae `Tecnología` con `available: true` y
  `Marketing` con `available: false`, en ese orden y con sus `area_name`
- **AND** al devolverle el grant, la lectura siguiente trae las dos con `available: true`
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_detail_scope_entries_report_availability_computed_on_each_read`

### Requirement: compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo

La compuerta MUST ejecutarse **dentro de `session.begin()`** con un `SELECT … FOR UPDATE` que
identifique la fila por **`id`** y la acote por los dos GUC de RLS (`org_id` y `owner_user_id`, vía la
política `tenant_owner_isolation_conversations`). El `SELECT` aterriza en ninguna fila si falla
cualquiera de esos ejes — la compuerta devuelve `None` inmediatamente sin ejecutar ningún `DELETE`.

La compuerta MUST NOT filtrar por ningún eje de alcance —ni la selección de la conversación ni la
procedencia de sus turnos— ni por `project_id`, y **el `DELETE` del padre MUST llevar exactamente el
mismo predicado de identidad que la compuerta**. La simetría es normativa: es la propiedad, no el
conteo de ejes, la que impide la pérdida de datos (ver el párrafo siguiente). Las entradas de la
selección (`conversation_scope_entries`) MUST borrarse con un `DELETE` **explícito**, en la misma
transacción, **después** del de turnos y **antes** del del padre; su FK hacia `conversations` es
`NO ACTION` y MUST NOT ser `ON DELETE CASCADE`, de modo que un padre borrado sin borrar sus
entradas falle con 23503 en vez de dejar huérfanos silenciosos (mismo principio que
conversation-hard-delete D1). La procedencia de los turnos es una columna del turno y desaparece con
él.
(Previously: decía "MUST NOT filtrar por `collection_id` ni por `project_id`" y no mencionaba la
selección ni la procedencia, que no existían; antes, la compuerta MUST filtraba sobre "las tres
columnas de aislamiento: `id`, `project_id` (directo) y los dos GUC", y el `DELETE` del padre repetía
ese par.)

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

**Compuerta primero, siempre.** El borrado pasa a ser compuerta + `DELETE` de turnos + `DELETE` de
entradas de la selección + `DELETE` del padre, en ese orden. Colapsarlo —borrar sin compuerta
previa— sigue siendo una regresión de pérdida de
datos y no un refactor, por la misma razón de siempre: sin la compuerta, el `DELETE` de turnos corre
antes de saber si el padre es alcanzable.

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
- **AND** los tres siguientes son, en orden, el `DELETE` de turnos, el de entradas de la selección y
  el del padre
- _Verificación pytest:_ `test_delete_executes_gate_before_any_destructive_statement` — test EXISTENTE,
  **aserción modificada** (cuatro statements en vez de tres)

#### Scenario: borrar el padre sin borrar sus entradas falla con 23503

- **GIVEN** una conversación con dos entradas de selección
- **WHEN** se ejecuta por SQL un `DELETE` del padre y de sus turnos sin borrar las entradas
- **THEN** el `DELETE` del padre falla con SQLSTATE `23503` y no queda ninguna entrada huérfana
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`; mata al mutante
  que quita el `DELETE` hijo o agrega `ON DELETE CASCADE`):_
  `test_deleting_the_parent_without_its_scope_entries_fails_with_23503`

#### Scenario: las dos mitades del borrado llevan el mismo predicado de identidad

Este escenario es la guarda anti-desajuste, y existe porque es la propiedad que reemplaza al eje
retirado. Un futuro que devuelva un eje de alcance a la compuerta sin devolverlo al `DELETE` del
padre —imposible en la hija— reintroduce exactamente el bug de destruir y responder 404.

- **GIVEN** los statements de borrado del adaptador de conversación
- **WHEN** se inspecciona el texto SQL de la compuerta y el del `DELETE` del padre
- **THEN** los dos identifican la fila por `id` y **ninguno** de los dos nombra `collection_id`,
  `project_id`, la selección ni la procedencia
- **AND** el `DELETE` de turnos identifica por `conversation_id` solo
- _Verificación pytest:_ `test_delete_gate_and_parent_delete_share_the_same_identity_predicate`

#### Scenario: el borrado destruye la fila nombrada y sólo esa, sin importar el alcance de ninguna otra (A3)

Reemplaza a `compuerta con project_id errado no destruye nada y responde 404`: bajo el eje nuevo ese
`DELETE` ya no es un miss, es un acierto. **(A3)**: sin colección en el path, la propiedad que hay que
matar es que el borrado no arrastre filas vecinas.

- **GIVEN** un caller con una conversación propia con `[Tecnología:toda]` y tres turnos, otra propia
  con `[Marketing:{C}]`, y una tercera propia en modo General
- **WHEN** `DELETE /conversations/{id-de-la-primera}`
- **THEN** HTTP 204 sin cuerpo
- **AND** después de que la transacción cerró, la primera, sus tres turnos y sus entradas de
  selección no existen
- **AND** la de `Marketing` —con sus entradas— y la General siguen existiendo intactas
- _Verificación pytest:_ `test_delete_destroys_only_the_named_conversation_regardless_of_collection`
  — test EXISTENTE, **fixture modificado** (ya no siembra `collection_id`, columna retirada)

#### Scenario: una conversación General es borrable por su dueño

Es la razón por la que el eje se movió: bajo el par `(id, collection_id)` ninguna fila sin colección
matcheaba, así que la compuerta devolvía `None` y el dueño recibía 404 sobre su propia conversación.

- **GIVEN** una conversación propia en modo General, con dos turnos
- **WHEN** `DELETE /conversations/{id}`
- **THEN** HTTP 204 sin cuerpo
- **AND** la conversación y sus dos turnos no existen
- _Verificación pytest:_ `test_delete_a_general_conversation_returns_204` — **reapuntado** desde
  `test_delete_a_general_conversation_with_null_collection_returns_204`

#### Scenario: el dueño sin ninguna colección autorizada puede borrar lo suyo (A3)

Es el escenario de A3.2 sobre el borrado, y sin él el desanidado queda sin matador: con **una** sola
colección en el conjunto, la ruta anidada y la desanidada se comportan igual y ningún escenario las
distingue.

- **GIVEN** un Miembro de área cuyo Nivel no habilita ninguna carpeta —`profile.collection_ids` es
  vacío— con una conversación propia de dos turnos nacida de `POST /query` en modo General
- **WHEN** `DELETE /conversations/{id}`
- **THEN** HTTP 204 sin cuerpo — nunca 403
- **AND** la conversación y sus dos turnos no existen
- _Verificación pytest (integración, Postgres real — requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_owner_with_an_empty_authorized_set_can_delete_their_own_conversation`

### Requirement: rastro-de-auditoria-del-borrado-en-una-sola-linea-de-log

Después de que la transacción de `DELETE /conversations/{conversation_id}` cierra **exitosamente**,
MUST emitirse **exactamente una** línea de log en nivel **INFO**, espejando la línea de auditoría de
`delete_source`. El log MUST portar `org_id`, `conversation_id`, `turns_deleted` (el conteo exacto de
turnos que desaparecieron) y el **alcance de la fila borrada**: `scope_kind` y la lista de `area_id`
de sus entradas —vacía en General—. MUST NOT portar `owner_user_id` (se barró de projections y spans
por privacidad) ni ningún identificador de colección.

**El `project_id` sale del log y lo reemplaza el alcance de la fila (A3).** La línea vieja lo tomaba
del path, y ese segmento ya no existe. Reemplazarlo por el `collection_id` de la fila habría sido peor
que omitirlo —era `NULL` en toda fila nueva, y la columna se retiró en `consulta-multi-area-coleccion`—:
una columna de auditoría constante es ruido que aparenta ser dato. El alcance de la fila es el eje
honesto (Addendum 2) y está poblado siempre.
(Previously: la línea portaba `scope_kind`, y `area_id` cuando el scope era de área —un único área—.
Antes, la ruta era `DELETE /projects/{id}/conversations/{id}` y la línea MUST portaba `project_id`,
tomado del path.)

Esta línea se adopta como una **STATED ASSUMPTION** — el usuario **NO HA DECIDIDO** sobre este
punto (D6). El log no puede responder la pregunta *"quién la borró?"* porque `owner_user_id` está
explícitamente barrado de projections/spans. Y una operación que persiste las preguntas del usuario,
aunque sea de corta duración, puede llevar una **obligación de retención** que una línea de log no
satisface. Si el usuario descubre una necesidad de auditoría que nombre al actor o que persista el
contexto, la línea se modifica en un solo sitio (`api/routers/conversations.py`), reversible en una
línea.

#### Scenario: delete exitoso emite exactamente una línea de auditoría

- **GIVEN** un espía de logs en nivel INFO
- **WHEN** `DELETE /conversations/{id}` de una conversación propia con `[A:toda, B:{C}]` y dos turnos
- **THEN** se captura exactamente una línea INFO
- **AND** contiene `org_id`, `conversation_id`, `scope_kind`, los `area_id` `A` y `B`, y `turns_deleted=2`
- **AND** MUST NOT contener `project_id`, `owner_user_id` ni ningún id de colección
- _Verificación pytest:_ `test_delete_conversation_logs_one_audit_line_with_org_scope_and_turn_count`
  — test EXISTENTE, **cuerpo modificado** (dos entradas)

#### Scenario: el borrado de una conversación General audita scope general sin áreas

Control positivo del anterior: sin él, una línea con la lista de áreas cableada a un valor fijo pasa
el escenario de arriba igual que la correcta.

- **GIVEN** un espía de logs en nivel INFO y una conversación propia en modo General
- **WHEN** `DELETE /conversations/{id}`
- **THEN** la línea trae `scope_kind = "general"` y la lista de `area_id` vacía
- _Verificación pytest:_ `test_delete_of_a_general_conversation_audits_general_scope_with_no_area`

#### Scenario: fallo en gate emite cero líneas de auditoría

- **GIVEN** un espía de logs
- **WHEN** `DELETE` sobre un `conversation_id` inexistente (gate miss)
- **THEN** no se captura ninguna línea de auditoría
- _Verificación pytest:_ `test_delete_conversation_gate_miss_emits_no_audit_line` — test EXISTENTE,
  **cuerpo modificado** (misma propiedad, ruta nueva)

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

**Alternativa más estricta, evaluada y NO adoptada:** resolver el permiso del emisor contra las
carpetas de la **fila origen**. Se descarta porque no es expresable para una conversación General
—no nombra carpetas—, y una regla con un agujero en el modo que este cambio hace de primera clase es
peor que una regla uniforme. Si más adelante se quiere endurecer, es un cambio propio con su propio
delta.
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
fila con turnos que su **propio** Nivel ya no alcanza. Ya no es un riesgo aceptado: la copia se crea,
pero cada lectura del receptor —y del propio emisor— oculta los turnos cuyas citas no puede leer
(`§la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`,
`conversation-sharing-area-level §una-conversacion-compartida-se-revoca-retroactivamente-en-cada-lectura`).
Compartir MUST NOT re-evaluar ni filtrar turnos en el momento de copiar: la revocación ocurre en la
lectura, no en la copia.

**LO QUE LA FILA ORIGEN SÍ GOBIERNA ES EL DESTINO DE LA COPIA: ES FIDELIDAD, NO AUTORIZACIÓN (A4).**
La lectura que resuelve la conversación propia para compartir MUST proyectar el **alcance declarado
completo** de la fila —`scope_kind` y **todas** sus entradas, con su tipo y sus sensibilidades—
junto con `id` y `title`, y la copia MUST escribir ese alcance **verbatim**, en el mismo orden.
MUST NOT tomarlo de ningún otro lado, y MUST NOT dejarlo a los DEFAULT de columna. Las entradas
(`conversation_scope_entries`) MUST leerse bajo los GUC del emisor y escribirse con
`owner_user_id` = receptor, después del padre. Los turnos MUST copiarse con su
`source_collection_ids` verbatim, `NULL` incluido
(`conversation-persistence §la-copia-preserva-la-procedencia-de-cada-turno`).

Esa proyección **cambió de razón, no de valor**. Bajo el eje viejo era entrada de autorización; con la
identidad en `id` solo, el path ya no coincide con la colección de la fila, así que una copia armada
desde el request aterrizaría en un alcance cuyo contenido no lleva: la **fila mentirosa** que el
ADR-040 rechaza. Con el desanidado no queda ningún alcance en el request que se pueda sustituir,
pero el valor equivocado sigue siendo alcanzable por la otra vía, y ya ocurrió: al no nombrar
`scope_kind` ni `area_id`, toda copia nacía con el DEFAULT `'general'` y sin área — un scope **más
ancho** que el de la fila que copia, y sin síntoma hasta que algo lo lee.

**Ésa es la frontera de sensibilidad que sobrevive**, y es la razón por la que el escenario de
degradación se **reencuadra** en vez de borrarse (ADR-040 Enmienda 1 pto. 2: los tests no se borran,
se reapuntan a la propiedad). La forma vieja del peligro —el destinatario alcanza menos que el
emisor— quedó **inconstruible**: exige acceso asimétrico, y mismo Nivel lo prohíbe por la prueba de
arriba. La forma viva es la misma frase con otro sujeto: **la copia declara un alcance más ancho que
el del original** —General en vez de una selección, o un área completa en vez de carpetas
explícitas, o menos entradas—. Se fija abajo, con su control positivo sobre la rama General.

**El orden de los tres pasos es normativo (A4).** El endpoint MUST resolver la fila propia **primero**
(404 si no existe o es ajena), **después** el predicado de Área+Nivel (403), y sólo entonces escribir
la copia. Bajo el predicado viejo el orden lo forzaba una dependencia de datos —la comprobación
necesitaba la colección de la fila—; el predicado nuevo sólo necesita dos `user_id`, así que
**nada más que el orden de las líneas lo sostiene**. Invertirlo convierte el endpoint en un oráculo de
existencia: un 403 le confirmaría al llamante que la conversación de otra persona existe.

Una conversación General es compartible como cualquier otra: el predicado no la consulta, y su modo
General MUST sobrevivir la copia sin sustituirse por ninguna selección.

Al éxito: MUST crear una conversación nueva con `owner_user_id` = destinatario, `shared_by_user_id` =
dueño original, `title` verbatim, el alcance declarado de la fila origen, y todos los turnos
existentes copiados preservando `turn_index` y su procedencia (ver
`compartir-copia-preserva-la-secuencia-de-turn-index-sin-reusar-el-writer-normal` en
`conversation-persistence`). MUST responder HTTP 201 con el `id` de la copia. El original MUST NOT
modificarse.
(Previously: la proyección y la copia nombraban `collection_id`, `scope_kind` y `area_id` —un único
área—; el párrafo "El único caso…" declaraba ese caso como el riesgo de snapshot aceptado
(`conversation-sharing-area-level §compartir-es-snapshot-y-el-riesgo-esta-aceptado`, REMOVED en este
cambio); y la alternativa estricta se descartaba porque una General tenía `collection_id IS NULL`.
Antes: la ruta era `POST /projects/{project_id}/conversations/{conversation_id}/share`; el endpoint
verificaba el acceso efectivo del **destinatario a la colección de la fila origen**, no fijaba el
orden de los tres pasos y la autorización se enunciaba como `Action.READ`. A3 retiró el path y movió
la puerta a `require_scope("compartir_conversaciones")`; A4 retiró la comprobación por colección.)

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
- **AND** cero filas nuevas en `conversations`, en `conversation_messages` y en la selección para ese
  destinatario
- _Verificación pytest (integración, frontera de seguridad — cubierta también por mutación):_
  `test_share_to_a_rejected_recipient_writes_nothing` — **a renombrar** desde
  `test_share_conversation_to_recipient_without_project_access_rejected_and_writes_nothing` (mismo
  cuerpo; el nombre viejo describe el predicado retirado, y su propio docstring ya declara que "el
  nombre es más viejo que el predicado")

#### Scenario: la copia MUST NOT declarar un alcance más ancho que el de la fila origen (A4)

**Frontera de sensibilidad — es el reencuadre del escenario de degradación, no su reemplazo.** La
forma viva del peligro **ya ocurrió en el código** con el eje viejo: sin nombrar el alcance, la copia
nacía `'general'`, que es el más ancho. Con la selección hay más maneras de ensanchar —perder una
entrada, o convertir carpetas explícitas en área completa— y ningún otro escenario las ve.

- **GIVEN** una conversación propia de A con `[A1:toda, A2:{C}]`, y B en la misma Área y el mismo
  Nivel que A
- **WHEN** A hace `POST /conversations/{id}/share` con `recipient_user_id = B`
- **THEN** HTTP 201
- **AND** la copia de B tiene exactamente `[A1:toda, A2:{C}]`, en ese orden — **no** General, **no**
  `A2:toda` y **no** una sola entrada
- _Verificación pytest (integración, frontera de sensibilidad — cubierta también por mutación;
  requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_ `test_shared_copy_preserves_the_source_scope_kind_and_area`
  — test EXISTENTE (PR5), **cuerpo modificado** (dos entradas, una de carpetas explícitas)

#### Scenario: una conversación General se copia como General (A4)

Control positivo del anterior, y **no es simetría decorativa**: sin él, un writer que hardcodee una
selección cualquiera pasa el escenario de arriba entero.

- **GIVEN** una conversación propia de A en modo General, y B en la misma Área y el mismo Nivel que A
- **WHEN** A la comparte con B
- **THEN** HTTP 201
- **AND** la copia de B es General y no tiene ninguna entrada
- _Verificación pytest (integración):_ `test_share_a_general_conversation_succeeds_for_the_same_area_and_level`
  — test EXISTENTE (PR5), **aserción modificada** (sin `area_id`)

#### Scenario: la copia preserva la procedencia de cada turno

- **GIVEN** una conversación propia de A cuyos dos turnos tienen procedencia `{Tecnología/P}` y
  `{Tecnología/C}`, y B en la misma Área y Nivel
- **WHEN** A la comparte con B
- **THEN** los turnos de la copia tienen exactamente esa procedencia, turno por turno
- _Verificación pytest (integración, requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_share_copy_preserves_the_provenance_of_each_turn` — reemplaza a
  `test_share_copy_takes_the_collection_id_of_the_source_row`, cuya columna se retiró

#### Scenario: la lectura de la fila origen proyecta su alcance declarado completo (A4)

Guarda textual sobre la sentencia, no sobre el comportamiento. Existe porque los escenarios de
fidelidad de arriba son de integración y **se auto-saltean sin Docker**: sin esta guarda, quitar
el alcance de la proyección deja la suite verde en cualquier máquina sin daemon.

- **GIVEN** la lectura que resuelve la conversación propia para compartir
- **WHEN** se inspecciona lo que proyecta
- **THEN** proyecta `id`, `title`, `scope_kind` y las entradas de la selección, y **no** nombra
  `collection_id`
- _Verificación pytest (unit):_ `test_the_share_source_read_projects_the_whole_declared_scope_of_the_row`
  — test EXISTENTE, **aserción modificada** (sin `collection_id`, con las entradas)

#### Scenario: una conversación ajena responde 404 aunque el destinatario también sea inválido (A4)

Control de **orden**, y el orden dejó de estar sostenido por los datos: el predicado de Área+Nivel sólo
necesita dos `user_id`, así que nada impide evaluarlo antes de resolver la fila. Si se evalúa antes, un
403 le confirma al llamante que la conversación ajena existe. El escenario de 404 de abajo no lo ve —su
destinatario es válido, así que pasa con las dos órdenes.

- **GIVEN** una conversación de B, y un destinatario que el predicado de Área+Nivel rechazaría
- **WHEN** A intenta compartir el `conversation_id` de B con ese destinatario
- **THEN** HTTP 404 — nunca 403
- _Verificación pytest (integración, frontera de seguridad):_
  `test_share_of_a_foreign_conversation_is_404_even_when_the_recipient_is_ineligible`

#### Scenario: el destinatario puede continuar su copia sin afectar el original

- **GIVEN** una copia recién compartida a B
- **WHEN** B hace `POST /query` con el `conversation_id` de la copia
- **THEN** el turno nuevo se agrega a la copia de B, autorizado contra el alcance persistido de la
  copia y los grants actuales de B
- **AND** la conversación original de A no gana ningún turno
- _Verificación pytest:_ `test_recipient_can_continue_shared_copy_without_affecting_original` — test
  EXISTENTE, **cuerpo modificado** (la repregunta no envía alcance)

#### Scenario: compartir una conversación ajena responde 404, no 403

- **GIVEN** dos personas de la misma org, y una conversación del dueño B
- **WHEN** A intenta compartir el `conversation_id` de B
- **THEN** HTTP 404 (invisible bajo RLS, mismo criterio que
  `conversacion-invisible-por-rls-responde-404-no-403`)
- _Verificación pytest:_ `test_share_foreign_conversation_returns_404` — test EXISTENTE, sin cambios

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

**Las cinco rutas de conversación propia MUST estar en la lista razonada, con esta razón:** el alcance
de una conversación vive en su FILA —su selección persistida—, no en la URL ni en el body, y a la
altura de una dependencia todavía no hay transacción con la que leerlo; su frontera es la RLS de
propietario, no el alcance. `POST /query` MUST NOT estar en la lista: declara su alcance en el body
para la consulta que crea una conversación. Que en una repregunta ese alcance se ignore y mande el
persistido (`query-scope-selection §la-seleccion-persistida-manda-en-cada-repregunta`) no lo saca de
la mitad declarante: la declaración existe en su schema y decide la conversación nueva.
(Previously: la razón de la lista nombraba el scope de la fila como `scope_kind`/`area_id`, y
`POST /query` declaraba su scope en el body en todos los casos, sin distinguir la repregunta.)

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
- _Verificación pytest:_ `test_require_scope_routes_declare_a_scope_or_are_allowlisted`

#### Scenario: una ruta de require_scope sin scope y sin entrada en la lista falla el guardrail

Control positivo sin el cual la lista puede crecer sola: si el guardrail se implementa leyendo la
lista como fuente de verdad en vez de la app, nunca falla.

- **GIVEN** una app fixture con una ruta protegida por `require_scope()` que no declara `scope_kind`
  y **no** está en la lista razonada
- **WHEN** se corre el guardrail
- **THEN** falla, nombrando el método y el path de la ruta
- _Verificación pytest:_ `test_an_undeclared_require_scope_route_fails_the_guardrail`

#### Scenario: una entrada de la lista con razón vacía falla el guardrail

- **GIVEN** una app fixture cuya ruta de `require_scope()` figura en la lista con razón vacía
- **WHEN** se corre el guardrail
- **THEN** falla
- _Verificación pytest:_ `test_an_allowlist_entry_without_a_reason_fails_the_guardrail`

#### Scenario: una entrada rancia de la lista falla el guardrail (C1)

Mitad complementaria de la igualdad de conjuntos. Sin ella, la lista sigue excusando una ruta que
dejó de existir, y una excusa sin sujeto es exactamente lo que preaprueba a la próxima ruta que
reutilice ese método y path.

- **GIVEN** un inventario que allowlistea una ruta que la app ya no protege con `require_scope()`
- **WHEN** se corre el guardrail
- **THEN** falla, nombrando la entrada rancia
- _Verificación pytest:_ `test_a_stale_allowlist_entry_fails_the_guardrail`

#### Scenario: una ruta que declara su scope pero no está en el inventario falla el guardrail (C1)

**Es el escenario que un conteo no puede tener, y por eso es el matador de C1.** Una ruta que
declara `scope_kind` pasa el predicado de arriba sin figurar en ninguna lista; con un total, que
entre una y se vaya otra en el mismo commit deja el número intacto. Sólo la igualdad de conjuntos lo
ve.

- **GIVEN** una app fixture con una ruta de `require_scope()` que **sí** declara `scope_kind` en su
  body, y un inventario declarado que no la incluye
- **WHEN** se corre el guardrail
- **THEN** falla, nombrando la ruta que sobra en la app
- _Verificación pytest:_ `test_a_declaring_route_missing_from_the_inventory_fails_the_guardrail`

#### Scenario: control positivo — agregar una ruta a la factory y al inventario deja el guardrail verde (C1)

Sin él, un guardrail que falle siempre satisface los tres negativos de arriba, y —lo que C1 arregla—
uno que hardcodee un total quedaría rojo contra una app correcta sin que ningún escenario lo diga.

- **GIVEN** una app fixture con una ruta de `require_scope()` nueva, registrada también en el
  inventario declarado con su razón
- **WHEN** se corre el guardrail
- **THEN** pasa
- _Verificación pytest:_ `test_a_new_route_registered_in_the_inventory_keeps_the_guardrail_green`
