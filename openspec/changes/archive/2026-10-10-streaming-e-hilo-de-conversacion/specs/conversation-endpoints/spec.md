# Delta for conversation-endpoints

Base: `openspec/specs/conversation-endpoints/spec.md`. Fuente: `proposal.md` §Scope "Feedback
persistido" y "Hilo", `design.md` D5 y D6. Semántica del voto: `answer-feedback` (capacidad nueva).

**Qué cambia.** (1) Aparece una sexta ruta de conversación propia, `PUT …/messages/{mid}/feedback`.
(2) `POST /query/stream` se suma a las rutas que escriben conversaciones y que la guarda de `sub`
vacío cubre. (3) El turno visible del detalle expone su voto y el oculto lo anula. (4) El historial
del pipeline deja de ser hipotético: la cláusula condicional "si alguna vez lo usa" de
`la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector` se vuelve vigente.

**No se modifican, y por qué:** `handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio`,
`conversacion-invisible-por-rls-responde-404-no-403`,
`esquemas-de-conversacion-no-exponen-owner-user-id-ni-org-id` y
`autorizacion-owner-scoped-sin-permiso-nombrado-una-regla-sin-excepciones` enuncian reglas para
**todo** handler de conversación propia; la ruta nueva las cumple sin cambiar su texto, y
`§la-ruta-de-feedback-y-el-stream-siguen-las-reglas-de-las-rutas-propias` lo fija con sus propios
escenarios. Sus conteos internos ("las cuatro rutas") ya estaban desfasados antes de este cambio
(deriva preexistente, no introducida acá). `radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva`
gobierna rutas `DELETE`; el feedback se borra con `PUT value: null` y no agrega ninguna.

## MODIFIED Requirements

### Requirement: rutas-de-conversacion-propia-sin-coleccion-en-el-path

**Ninguna ruta de conversación propia MUST llevar una colección en el path.** Las seis rutas son:

| Método y ruta | Auth |
|---|---|
| `GET /conversations` | `require_scope()`, sin permiso nombrado |
| `GET /conversations/{conversation_id}` | `require_scope()`, sin permiso nombrado |
| `PATCH /conversations/{conversation_id}` | `require_scope()`, sin permiso nombrado |
| `DELETE /conversations/{conversation_id}` | `require_scope()`, sin permiso nombrado |
| `PUT /conversations/{conversation_id}/messages/{message_id}/feedback` | `require_scope()`, sin permiso nombrado |
| `POST /conversations/{conversation_id}/share` | `require_scope("compartir_conversaciones")` |

`GET /collections/{collection_id}/conversations` MUST NOT existir. No se renombra a `/areas/{area_id}/…`
ni a ninguna otra forma anidada: ver A3.4 (no hay pantalla que lo pida) y, aunque la hubiera, un
listado anidado sería la misma promesa que el listado por persona con un filtro, y **dos caminos con
la misma promesa son dos lugares donde divergir**.
(Previously: el texto normativo prohibía `GET /projects/{project_id}/conversations`; tras el rename
el segmento retirado es de COLECCIÓN, así que la prohibición se reformula sobre
`/collections/{collection_id}/conversations`.)

**Que las cinco sin permiso nombrado no exijan capacidad NO es una nota de desvío por ruta: es una
regla única.** El vocabulario vigente de autorización son las cinco factories —`require(permiso)`,
`require_org(permiso)`, `require_admin_subject()`, `require_admin_subject_many()`,
`require_scope(permiso opcional)`— y en las cinco rutas la demanda MUST ser `require_scope()` **sin**
permiso nombrado. El argumento **sobrevive entero**:
consultar, renombrar, votar o borrar **lo propio** MUST NOT exigir un permiso de escritura ni de
borrado. Un sujeto que sólo puede leer contenido tiene conversaciones, las nombra, las vota y las
borra; gatearlas con una capacidad lo dejaría con conversaciones imborrables e irrenombrables. Es el
mismo criterio —qué acota el radio, no qué palabra se nombra— que fija
`radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` más abajo.

**Por qué `require_scope()` y por qué las otras cuatro factories MUST NOT usarse acá.** `require()`
fail-cierra sin `project_id` y relajarlo está **prohibido**
(`general-query-scope §la-autorizacion-de-scope-es-explicita-y-fail-closed`), así que una ruta sin
colección en el path no puede usarla. `require_org()` es admin-only y encerraría el propio historial
de un Miembro detrás de un permiso de administración — modo de falla silencioso en la dirección peor,
porque queda verde para quien lo escribe (que prueba con token de admin) y 403 para todos los demás.
`require_admin_subject()` es la misma objeción, más fuerte, y `require_admin_subject_many()` (su
variante sobre un conjunto de colecciones de la query) también. Queda `require_scope()`, que resuelve el
`AccessProfile` contra la base antes de autorizar, no exige ningún `project_id` en ningún lado del
request, y **acepta un scope que resuelve vacío** — que es la propiedad de la que depende A3.2.

**La frontera del recurso es la RLS de propietario** (`org_id` + `owner_user_id`, `FORCE`), no una
decisión de autorización sobre una colección. `require_scope()` decide si el sujeto puede operar;
la política decide sobre qué filas. En la ruta de feedback, además, el turno MUST ser visible para
el lector (`answer-feedback §un-turno-no-votable-responde-404-indistinguible`).
(Previously, `streaming-e-hilo-de-conversacion`: eran **cinco** rutas, cuatro sin permiso nombrado;
no existía la ruta de feedback.)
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
exactamente una de `require()` / `require_org()` / `require_admin_subject()` /
`require_admin_subject_many()` / `require_scope()`, nunca ninguna— MUST cubrir las seis rutas.

#### Scenario: las seis rutas de conversación existen sin ningún segmento de colección (A3)

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas registradas
- **THEN** existen `GET /conversations`, `GET|PATCH|DELETE /conversations/{conversation_id}`,
  `PUT /conversations/{conversation_id}/messages/{message_id}/feedback` y
  `POST /conversations/{conversation_id}/share`
- **AND** ninguna de las seis contiene el segmento `{project_id}` ni `{collection_id}`
- _Verificación pytest:_ `test_conversation_routes_carry_no_collection_segment` — test EXISTENTE,
  **cuerpo modificado** (seis rutas)

#### Scenario: no queda ninguna ruta de conversación anidada bajo collections (A3)

Control negativo del anterior. Sin él, **agregar** las rutas y **dejar** las anidadas pasa el
escenario de arriba entero, y el 403 que A3.2 cierra sigue vivo por la ruta vieja.

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se enumeran las rutas cuyo path empieza con `/collections/{collection_id}/`
- **THEN** ninguna de ellas es de conversación — sólo quedan las de `sources`
- _Verificación pytest:_ `test_no_conversation_route_remains_under_the_collections_prefix` — test
  EXISTENTE, sin cambios

#### Scenario: las seis autorizan con require_scope y ninguna con require (A3)

- **GIVEN** la app FastAPI después de este cambio
- **WHEN** se lee la factory de autorización de cada una de las seis rutas de conversación
- **THEN** las seis usan `require_scope`
- **AND** cinco de ellas no declaran ningún `permission_key`, y `POST …/share` declara
  `compartir_conversaciones`
- **AND** ninguna usa `require`, `require_org` ni `require_admin_subject`
- _Verificación pytest:_ `test_conversation_routes_all_authorize_with_require_scope` — test EXISTENTE,
  **cuerpo modificado** (seis rutas)

#### Scenario: el listado por persona no exige ser administrador

Este escenario existe porque el modo de falla es silencioso en la dirección equivocada: cablear la
ruta con `require_org()` la deja verde para quien la escribe —que suele probar con un token de
admin— y 403 para todos los demás.

- **GIVEN** un JWT de un Miembro de área **sin** ningún permiso de administración, con una
  conversación propia
- **WHEN** `GET /conversations`
- **THEN** HTTP 200 y la conversación aparece
- _Verificación pytest:_ `test_person_scoped_list_does_not_require_an_admin_subject`

#### Scenario: el guardrail de project_id opcional sigue en verde

- **GIVEN** las rutas de conversación después de este cambio
- **WHEN** corre el guardrail existente sobre todos los endpoints protegidos
- **THEN** pasa sin modificaciones: ninguna ruta admite `project_id` opcional
- _Verificación pytest (existente, sin renombrar):_ `test_no_protected_endpoint_allows_optional_project_id`

### Requirement: guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion

RLS filtra 0 filas cuando el GUC de usuario está vacío (fail-closed correcto para contención), pero
el **fallo ruidoso corresponde al borde**. Por lo tanto MUST existir una guarda explícita, en un
único lugar de la capa `api/`, que rechace un `claims.sub` vacío **ANTES de abrir la transacción**,
con el mismo criterio fail-closed que `_resolve_collection_id` le da a `collection_id=""`.

La guarda MUST aplicarse a los **ocho** handlers que leen, escriben o borran conversaciones: las
**seis** rutas de conversación, `POST /query` y `POST /query/stream`. MUST responder 403 en
`application/problem+json` —en `/query/stream`, antes de abrir el stream— y MUST NOT ejecutar ningún
SQL de negocio antes de rechazar. Así "una política que raje donde su hermana filtra" deja de ser
posible: el caso ruidoso nunca llega a la base.

**La guarda MUST vivir en las factories, no en los routers, y por eso el desanidado no la mueve.**
Las cinco factories la tienen —`require_scope()` incluida (`rbac.py::require_scope`, el
`if not claims.sub` de su `_dep`)—, así que cambiar de
`require()` a `require_scope()` conserva la cobertura sin copiarla. Copiarla por router serían N
copias mañana, y quien se olvide de una embarca un artefacto de RLS en vez de un 403.
(Previously, `streaming-e-hilo-de-conversacion`: la guarda cubría **seis** handlers —las cinco rutas
de conversación y `POST /query`—; no existían la ruta de feedback ni `POST /query/stream`.)
(Previously: la guarda cubría **cinco** handlers —las **cuatro** rutas anidadas más `POST /query`— y
el escenario positivo invocaba `GET /projects/{project_id}/conversations`, una ruta que A3 retira.)

Para el borrado la guarda es además lo que evita el peor caso: un `sub` vacío que llegara a la base
haría que la compuerta del borrado no matcheara y el caller recibiría un 404 sobre una conversación
que **sí** es suya.

#### Scenario: un sub vacío es rechazado con 403 antes de tocar la base

- **GIVEN** un JWT válido cuyo claim `sub` es la cadena vacía
- **WHEN** se invoca cada una de las ocho rutas (las seis de conversación, `POST /query` y `POST /query/stream`)
- **THEN** la respuesta es HTTP 403 en formato `application/problem+json`, y en `/query/stream` no se emite ningún evento
- **AND** no se ejecutó ningún statement de negocio contra PostgreSQL (verificado con un espía de
  statements: sólo pudo correr, como máximo, el arranque de la conexión)
- **AND** en el caso del `DELETE`, ninguna fila de `conversations` ni de `conversation_messages` fue
  eliminada, y en el del `PUT` de feedback ningún voto cambió
- _Verificación pytest:_ `test_empty_sub_claim_returns_403_before_opening_transaction` — test
  EXISTENTE, **cuerpo modificado** (misma propiedad, ocho rutas)

#### Scenario: un sub presente no es afectado por la guarda

Control positivo, sin el cual una guarda que rechace **todo** pasa el escenario de arriba entero.

- **GIVEN** un JWT válido con `sub` no vacío
- **WHEN** se invoca `GET /conversations`
- **THEN** la respuesta es HTTP 200
- _Verificación pytest:_ `test_non_empty_sub_claim_passes_the_edge_guard` — test EXISTENTE, sin cambios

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
`created_at` y `hidden: true`, y con `question`, `answer`, `sources`, `usage`, `confidence`,
`retrieval_agreement` y `feedback` nulos. El contenido MUST nulificarse en la propia consulta SQL, de
modo que no salga de la base. Ocupa su lugar en la ventana de `limit`/`before` como cualquier otro
turno, y el cursor `before` sigue siendo válido.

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

**Un turno oculto MUST NOT alimentar ninguna repregunta ni aceptar un voto.** El pipeline RAG usa
historial desde `streaming-e-hilo-de-conversacion`: los turnos que este requirement oculta para el
lector MUST NOT llegar a la reescritura, al retrieval ni a la generación de su repregunta
(`query-answering §el-historial-del-hilo-respeta-d8-y-saltea-turnos-fallidos`), y MUST NOT poder
votarse (`answer-feedback §un-turno-no-votable-responde-404-indistinguible`). El historial, el voto
y esta lectura MUST usar **el mismo** predicado de visibilidad, no tres copias.
(Previously: "Hoy el pipeline RAG no usa historial (C4 de la propuesta); si alguna vez lo usa, los
turnos que este requirement oculta para el lector MUST NOT llegar al retrieval ni a la generación de
su repregunta"; el marcador oculto no tenía `feedback` porque no existía.)

#### Scenario: un turno propio que cita una carpeta revocada se oculta

- **GIVEN** una conversación propia con tres turnos: el primero cita `Tecnología/P`, el segundo
  `Tecnología/C` y el tercero `Tecnología/P`
- **WHEN** el dueño pierde `(Tecnología, C)` y abre el detalle
- **THEN** HTTP 200, el primero y el tercero vienen completos y el segundo viene con `hidden: true`,
  su `id`, su `turn_index`, su `created_at` y `question`, `answer`, `sources` y `feedback` nulos
- **AND** `access_state == "partial"`
- _Verificación pytest (integración, Postgres real, frontera de seguridad — cubierta también por
  mutación; requiere Docker y `KB_REQUIRE_INTEGRATION=1`):_
  `test_an_own_turn_citing_a_revoked_folder_is_hidden_on_read` — test EXISTENTE, **cuerpo modificado** (afirma también `feedback` nulo, con el turno votado de antemano)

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

#### Scenario: lectura, historial y voto comparten el predicado de visibilidad

Sin este escenario, tres implementaciones del predicado pueden divergir y la que diverge es la que
fuga: una lectura correcta convive con un historial o un voto que deja pasar el turno oculto.

- **GIVEN** el código del repositorio de conversación
- **WHEN** se inspeccionan la consulta de detalle, la de historial y el `UPDATE` de feedback
- **THEN** las tres construyen la condición de visibilidad desde la misma función, y mutarla deja rojos a la vez los tests de lectura oculta, de historial D8 y de feedback D8
- _Verificación pytest (unit + mutación):_ `test_detail_history_and_feedback_share_one_visibility_predicate` — **a crear**

## ADDED Requirements

### Requirement: el-turno-visible-expone-su-feedback

Cada turno **visible** del detalle (`GET /conversations/{conversation_id}`) MUST traer
`feedback: {value: "up" | "down", comment: string | null} | null` con el voto persistido de su dueño
(`null` sin voto). Un turno oculto MUST traer `feedback: null`
(`§la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`). La fecha del voto MUST NOT
exponerse. El listado (`GET /conversations`) MUST NOT exponer votos.

#### Scenario: el detalle trae el voto de cada turno visible

- **GIVEN** una conversación con un turno `up`, uno `down` con comentario y uno sin voto
- **WHEN** el dueño lee el detalle
- **THEN** los tres traen `feedback` con `{value: "up", comment: null}`, `{value: "down", comment: <texto>}` y `null` respectivamente
- _Verificación pytest (integración):_ `test_detail_turns_expose_their_feedback` — **a crear**

#### Scenario: el listado no expone votos

- **GIVEN** la misma conversación
- **WHEN** `GET /conversations`
- **THEN** ninguna fila tiene la clave `feedback` en ningún nivel
- _Verificación pytest (integración):_ `test_conversation_list_does_not_expose_feedback` — **a crear**

### Requirement: la-ruta-de-feedback-y-el-stream-siguen-las-reglas-de-las-rutas-propias

`PUT /conversations/{conversation_id}/messages/{message_id}/feedback` MUST seguir el patrón de
composition root de `§handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio`
(GUC antes del primer SQL, adaptador por-request, `org_id` y `sub` sólo de los claims), MUST responder
404 —nunca 403— ante una conversación o turno invisible
(`§conversacion-invisible-por-rls-responde-404-no-403`), y su respuesta MUST NOT incluir
`owner_user_id` ni `org_id` (`§esquemas-de-conversacion-no-exponen-owner-user-id-ni-org-id`).
En el inventario de `§toda-ruta-de-require-scope-declara-su-scope-o-esta-en-una-lista-razonada`, la
ruta de feedback MUST figurar en la lista razonada con la misma razón que las otras rutas de
conversación propia, y `POST /query/stream` MUST figurar entre las que declaran su alcance en el body,
igual que `POST /query`.

#### Scenario: el PUT de feedback setea el GUC antes de su primer SQL

- **GIVEN** espías de `set_tenant_guc` y del adaptador de conversación
- **WHEN** se vota con éxito
- **THEN** `set_tenant_guc` se llamó antes del primer método del adaptador
- _Verificación pytest:_ `test_conversation_handlers_set_guc_before_any_conversation_sql` — test EXISTENTE, **cobertura ampliada** a la ruta de feedback

#### Scenario: el inventario de require_scope incluye las dos rutas nuevas

- **GIVEN** la app de producción
- **WHEN** corre el guardrail del inventario
- **THEN** pasa con la ruta de feedback en la lista razonada (razón no vacía) y `POST /query/stream` entre las que declaran scope
- _Verificación pytest:_ `test_require_scope_routes_declare_a_scope_or_are_allowlisted` — test EXISTENTE, **inventario ampliado**

#### Scenario: la respuesta del voto no filtra identidad ni tenant

- **GIVEN** un `PUT` de feedback exitoso
- **WHEN** se inspecciona el cuerpo
- **THEN** no contiene `owner_user_id` ni `org_id`
- _Verificación pytest:_ `test_conversation_responses_omit_owner_user_id_and_org_id` — test EXISTENTE, **cobertura ampliada** a la ruta de feedback
