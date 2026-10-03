# Delta for query-answering

Base: `openspec/specs/query-answering/spec.md`. Cambio: `consulta-multi-area-coleccion` (carril
Grande). Notación de alcance: `query-scope-selection` (encabezado).

**Riesgo arquitectónico principal de la propuesta.** "El alcance persistido manda" (P5) exige
autorizar una repregunta **después** de leer la fila, y hoy `require_scope()` corre en el paso 1,
antes de abrir la transacción (`api/routers/query.py:10-36`). El orden normativo se reescribe: la
consulta nueva se sigue autorizando en el paso 1; la repregunta se re-autoriza en un paso nuevo
**después** de resolver la conversación y **antes** del retrieval. La guarda de costo —un alcance
inalcanzable no cuesta ni una búsqueda ni un token— MUST sobrevivir en las dos ramas. Dónde vive la
re-autorización lo fija `design.md` D3: `require_scope()` sigue en el borde y un servicio puro,
`reauthorize_persisted_scope`, corre después de leer la fila.

- **MODIFIED** `router-composition-root-set-tenant-guc-antes-de-retrieval`.
- **MODIFIED** `contrato-completo-post-query-json-schema`.

## MODIFIED Requirements

### Requirement: router-composition-root-set-tenant-guc-antes-de-retrieval

El handler `POST /query` en `api/routers/query.py` MUST instanciar los adaptadores por-request
dentro de la sesión activa y MUST invocar `set_tenant_guc(conn, claims)` ANTES de construir el use
case, invocar el grafo o ejecutar cualquier SQL de negocio. El orden MUST ser:

1. **Autorizar por scope con `require_scope()`** —de las cinco factories vigentes, ninguna otra
   sirve acá: `require()` fail-cierra sin `project_id`, `require_org()`, `require_admin_subject()` y
   `require_admin_subject_many()` son admin-only— y **rechazar un
   `claims.sub` vacío ANTES de abrir la transacción** (guarda de borde de D6, especificada en
   `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion`, capacidad
   `conversation-endpoints`; `require_scope()` la lleva igual que las otras cuatro factories). La
   dependencia MUST devolver **la identidad Y el conjunto autorizado** (`AuthorizedScope`: `claims`,
   `scope`, `collection_ids`). El handler MUST NOT rearmar ese conjunto por su cuenta: derivarlo en
   el handler sería autorizar por alcance ahí, que es exactamente el eje que este cambio separa.
   **Sin `conversation_id`**, el alcance que se autoriza acá es el declarado en el body —General o
   una selección— con la regla de rechazo entero de `query-scope-selection
   §la-seleccion-inicial-se-autoriza-entera-o-se-rechaza-con-403`. Con o sin `conversation_id`, la
   dependencia MUST parsear el alcance del body, y una forma ilegal o irresoluble (discriminador
   desconocido o `"area"`, selección vacía, General con entradas, entrada inválida, área repetida,
   más de 100 entradas) MUST ser 403, nunca 422 ni 500. **Con `conversation_id`**, un alcance de
   forma legal MUST NOT compararse con el persistido ni rechazarse por sus áreas, y lo que la
   dependencia autorice MUST NOT usarse para el retrieval
   (`query-scope-selection §la-seleccion-persistida-manda-en-cada-repregunta`).
2. Abrir sesión y transacción (`async with sm() as session: async with session.begin():`).
3. Obtener la conexión (`conn = await session.connection()`).
4. Llamar `await set_tenant_guc(conn, claims)`, que arma los **dos** GUCs de RLS vigentes:
   `app.current_org_id` y `app.current_user_id`. MUST ser exactamente esos dos. El helper MUST NOT
   armar ningún GUC derivado del eje de colecciones del token: ese tercer GUC se retiró en PR2b
   (unidad 2b.4) por decorativo —ninguna política lo leía— y dos guards vigentes fallan si vuelve
   (`test_set_tenant_guc_sets_current_user_id_as_set_local`,
   `tests/unit/test_require_dependency.py`;
   `test_conversation_handlers_set_guc_before_any_conversation_sql`,
   `tests/unit/test_conversations_endpoint.py:1023`).
5. Instanciar los adaptadores por-request sobre esa conexión: `PgVectorRetrievalAdapter(conn)`, el
   lector de formato de fuente (`PostgresSourceFormatReader(conn)`, ya vigente por
   `tabular-aggregation-guard` D2) y el repositorio de conversación.
6. Si el body trae `conversation_id`, resolverlo bajo RLS con una lectura barata: invisible o
   inexistente ⇒ **404** y **nada escrito**, ANTES de gastar retrieval y generación. Ausente ⇒ no se
   crea nada todavía.
6b. **Si el body trae `conversation_id`** (paso 4c del docstring de `query.py`, `design.md` D3): leer
   el alcance **persistido** de la fila con sus entradas y re-autorizarlo con
   `reauthorize_persisted_scope` contra el `AccessProfile` del mismo request
   (`query-scope-selection §revocacion-entre-turnos-degrada-y-avisa`), ANTES de gastar retrieval y
   generación. Sin ninguna parte disponible ⇒ `ScopeRevokedError` → 403 con `type` propio y **nada
   escrito**; con partes no disponibles ⇒ se continúa con las disponibles y `scope_notice`.
7. Construir `QueryKnowledgeUseCase(...)` con los ports inyectados, **filtrando el retrieval por el
   conjunto `collection_ids` autorizado**: el que devolvió el paso 1 para una consulta nueva, o el
   del paso 6b para una repregunta —**una** variable asignada en las dos ramas—. Conjunto vacío MUST
   significar **0 chunks**, NUNCA "sin filtro".
8. `await uc.execute(...)`.
9. **Escrituras, al final de la transacción y en este orden**: si no había `conversation_id`, crear
   la conversación con el título derivado de la primera pregunta (D8, sin LLM) **y con el alcance que
   autorizó el request** —`scope_kind` y, para una selección, sus filas de
   `conversation_scope_entries` en el orden enviado—, tomado del `AuthorizedScope` del paso 1 y **no
   re-derivado**; insertar el turno en `conversation_messages` con `turn_index` siguiente,
   `question`, `answer` (NULL si no se produjo), `confidence`, `retrieval_agreement`, `sources`,
   `usage` y `source_collection_ids`
   (`conversation-persistence §cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`).
10. `UPDATE conversations SET updated_at = now() WHERE id = :conversation_id` como **último
    statement** de la transacción: un INSERT en la hija **no** dispara el `BEFORE UPDATE` del padre,
    así que sin este *touch* explícito el listado no se ordena por actividad (D9). Ubicarlo al final
    acota la ventana de lock sobre la fila padre.
11. Retornar `QueryResponse(...)` con `answer`, `sources`, `status`, `usage`, **los dos** campos de
    confianza (`confidence` **y** `retrieval_agreement`, valor idéntico), `conversation_id`,
    `message_id` y `scope_notice` (`null` si no hubo degradación).
(Previously: el paso 1 autorizaba siempre el scope declarado en el body —área concreta o General—,
también con `conversation_id`; no existía el paso 6b; el paso 7 filtraba siempre por el conjunto del
paso 1; el paso 9 persistía `scope_kind` y, si era un área, su `area_id`, sin procedencia por turno; y
la respuesta no traía aviso de degradación. Antes de eso, el paso 1 autorizaba con
`require(Action.READ)`, había un paso 6 —hoy retirado— que verificaba con `SELECT 1 FROM projects`
que el `project_id` del body existiera, la secuencia tenía 12 pasos, y el paso 4 nombraba **tres**
GUCs.)

**El eje de autorización de este endpoint deja de ser un identificador de colección escalar.** El
request MUST declarar su alcance —General o una selección— y el endpoint MUST NOT tomar ninguna
decisión de autorización ni de filtrado de retrieval a partir de un identificador de colección
escalar del body. Una conversación nacida en `/query` MUST NOT recibir un identificador de colección
inventado: un área completa abarca N carpetas y elegir una sería la **fila mentirosa** que ADR-040
rechaza.

**Por qué el paso 6 se retira y qué lo reemplaza, sin perder la guarda de costo.** El paso 6 existía
porque el eje venía del **token** (`claims.project_ids`), que puede nombrar una colección borrada, y
el fallo se pagaba tarde: la FK compuesta lo rechazaba con 500 **después** de la generación completa
del LLM. Con `require_scope()` el conjunto se **deriva de la base en cada request**, así que un id
que no es fila no puede entrar; y un **área declarada que no está en el mapa resuelto** se rechaza
con **403 en la dependencia**, o sea **antes** de abrir la transacción y por lo tanto antes del
retrieval y del LLM. En una repregunta la misma propiedad la sostiene el paso 6b, que corre antes del
retrieval. La propiedad "un alcance inalcanzable no cuesta ni una búsqueda ni un token de
generación" MUST seguir verificada en las dos ramas, y sus escenarios están abajo.

**403 y no 404**, preservando la propiedad de no-oráculo que el paso retirado ya argumentaba: una
respuesta distinguible convertiría al endpoint en un oráculo de existencia sobre áreas y colecciones.

**El guardrail de autorización se generaliza, no se debilita.** Todo endpoint protegido MUST usar
exactamente una de `require()`, `require_org()`, `require_admin_subject()`,
`require_admin_subject_many()` o `require_scope()` —
nunca ninguna. Y `require_scope()` deja de tener cero call sites con este endpoint, así que el
guardrail que hasta hoy no se podía escribir sin ser verde por vacuidad MUST escribirse **en el
mismo commit**: una ruta protegida por `require_scope()` que no declara scope MUST estar en una
lista razonada.

**El turno se persiste en la MISMA transacción que lo produce.** Un endpoint separado dejaría dos
round trips y la posibilidad de perder el turno en silencio si el segundo falla. Consecuencias que
MUST cumplirse:

- Si el pipeline RAG falla después de que la conversación quedó resuelta, el turno MUST persistirse
  con `answer = NULL` y quedar visible y reintentable en el detalle (Q4). La respuesta HTTP MUST NOT
  ser un 200 con forma de respuesta exitosa: MUST ser un error en `application/problem+json`.
- Si el turno **no se puede persistir**, la respuesta MUST NOT emitirse como si se hubiera guardado:
  MUST NOT devolver 200 con `conversation_id`/`message_id`.
- El endpoint MUST seguir siendo de **lectura de contenido** —`require_scope()` sin permiso nombrado
  (D3)— aunque escriba. La frontera de la escritura la impone RLS por `owner_user_id`, no el código
  de aplicación; exigir un permiso de escritura dejaría a un sujeto que sólo puede leer sin poder
  consultar, regresión fijada por el escenario de sujeto de sólo lectura de este mismo requirement.

El router MUST obtener `LLMPort`, `EmbeddingPort` y `SearchPort` via `Depends` (singletons
`lru_cache` análogos a `get_auth_port`). `PgVectorRetrievalAdapter`, el lector de formato de fuente y
el repositorio de conversación MUST instanciarse por-request (no singleton) porque llevan la conexión
de la txn activa. El campo `org_id` MUST tomarse de los `claims` JWT (nunca del body) y `owner_user_id`
MUST tomarse de `claims.sub` (nunca del body).

MUST reemplazar el stub `not_implemented_until_b5` completamente; ese stub MUST NOT existir en el
handler definitivo.

(Previamente: la columna se llamaba `owner_sub` y el GUC `app.current_user_sub`. El reset total de
datos de D1 hace el rename gratuito ahora: sin backfill y sin migracion de datos previos. La
conducta que este requirement fija no cambia; cambia el nombre de la columna y del GUC que nombra.)

#### Scenario: POST /query con un sujeto de sólo lectura retorna 200 con answer, sources, confidence y status ok

- **GIVEN** la app FastAPI con `POST /query` cableado al use case real
- **AND** un JWT RS256 válido de un sujeto con acceso de contenido y `org_id="org-test"`
- **AND** un body que declara su alcance (`scope_kind`) y `question`, `top_k=5`
- **AND** `ClaudeAdapter` reemplazado por un fake que retorna `{"answer": "Un acorde es...", "sources": [...], "confidence": 0.78}`
- **WHEN** `POST /query` con el JWT y el body anterior
- **THEN** HTTP 200
- **AND** body JSON contiene `{"answer": "Un acorde es...", "sources": [...], "confidence": 0.78, "retrieval_agreement": 0.78, "status": "ok"}`
- **AND** además `conversation_id` y `message_id`, los dos UUID en formato string
- _Verificación pytest:_ `test_post_query_with_analyst_jwt_returns_200_with_answer_sources_confidence`
  — test EXISTENTE, **cuerpo modificado** (el body declara scope; el nombre se conserva porque la
  propiedad que asevera no cambió)

#### Scenario: POST /query sin token retorna 401 RFC 7807

- **GIVEN** la app FastAPI con `POST /query`
- **AND** ningun header `Authorization`
- **WHEN** `POST /query` con body valido
- **THEN** HTTP 401
- **AND** body JSON contiene `{"type": ..., "status": 401, ...}` (formato RFC 7807 o equivalente del proyecto)
- _Verificación pytest:_ `test_post_query_without_token_returns_401` — test EXISTENTE, sin cambios

#### Scenario: POST /query con un sujeto que sólo puede leer retorna 200

- **GIVEN** un JWT RS256 de un sujeto sin ningún permiso de escritura y con acceso de contenido
- **WHEN** `POST /query` con body valido
- **THEN** HTTP 200 — consultar no exige un permiso de escritura, y D3 lo conserva aunque el
  endpoint escriba su propio turno
- _Verificación pytest:_ `test_post_query_with_read_only_subject_returns_200` — **renombrado** desde
  `test_post_query_with_viewer_role_returns_200`. El spec original pedía explícitamente NO
  renombrarlo; esa instrucción queda superada por el retiro del enum `Role`, y
  `api-endpoints` (tabla de tests de este mismo cambio) declara que este delta lo declara.

#### Scenario: set_tenant_guc se invoca antes del retrieval cosine

- **GIVEN** un spy/mock de `set_tenant_guc` que registra el orden de llamadas
- **AND** un spy de `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** `POST /query` exitoso
- **THEN** `set_tenant_guc` se llama ANTES que `semantic_search`
- _Verificación pytest:_ `test_set_tenant_guc_called_before_semantic_search` — test EXISTENTE, sin cambios

#### Scenario: se arman exactamente los dos GUCs vigentes y el tercero retirado no vuelve

El negativo va con su control positivo en el MISMO escenario a propósito: "ninguna sentencia nombra
el GUC retirado" lo satisface también un helper que no arma NADA, y esa lectura deja las políticas de
conversaciones devolviendo 0 filas con el test verde. La aserción de conteo y de identidad es la que
lo impide.

- **GIVEN** un spy sobre las sentencias ejecutadas en la conexión del request
- **WHEN** `set_tenant_guc(conn, claims)` corre en `POST /query` y en las cuatro rutas de conversación
- **THEN** (control positivo) se ejecutan **exactamente dos** `set_config`, y son `app.current_org_id`
  y `app.current_user_id`, las dos en la forma `set_config(..., true)` (SET LOCAL) y con el valor
  como parámetro ligado
- **AND** (negativo) ninguna de las dos nombra el GUC de colecciones retirado en PR2b
- _Verificación pytest:_ `test_set_tenant_guc_sets_current_user_id_as_set_local`
  (`tests/unit/test_require_dependency.py`) y
  `test_conversation_handlers_set_guc_before_any_conversation_sql`
  (`tests/unit/test_conversations_endpoint.py:1023`) — los dos EXISTENTES y verdes; MUST NOT
  relajarse ni borrarse

#### Scenario: el GUC se setea antes de cualquier SQL de conversación

- **GIVEN** spies de `set_tenant_guc` y de los métodos del repositorio de conversación
- **WHEN** `POST /query` exitoso, con y sin `conversation_id`
- **THEN** `set_tenant_guc` se llamó antes del primer método del repositorio en los dos casos
- _Verificación pytest:_ `test_set_tenant_guc_called_before_any_conversation_sql` — test EXISTENTE, sin cambios

#### Scenario: el turno se persiste en la misma transacción y queda legible

- **GIVEN** un `POST /query` exitoso que devolvió `conversation_id` y `message_id`
- **WHEN** se consulta el detalle de esa conversación
- **THEN** el turno con ese `message_id` está presente, con la pregunta, la respuesta y los dos
  campos de confianza
- _Verificación pytest:_ `test_post_query_persists_turn_readable_through_detail_endpoint` — test
  EXISTENTE, sin cambios

#### Scenario: un conversation_id ajeno se rechaza antes de gastar retrieval

- **GIVEN** una conversación del dueño B y un spy de `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** el dueño A hace `POST /query` con el `conversation_id` de B
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** `semantic_search` no fue invocado
- **AND** no se escribió ninguna fila en `conversations` ni en `conversation_messages`
- _Verificación pytest:_ `test_foreign_conversation_id_rejected_before_retrieval_and_writes_nothing`
  — test EXISTENTE, sin cambios

#### Scenario: un pipeline que falla persiste el turno con answer nulo y no responde 200

- **GIVEN** un `conversation_id` propio y un grafo RAG configurado para fallar después de que la
  conversación quedó resuelta
- **WHEN** `POST /query`
- **THEN** la respuesta es un error en `application/problem+json`, no un 200 con forma de éxito
- **AND** el detalle de la conversación muestra el turno con `answer: null` en el `turn_index`
  siguiente
- _Verificación pytest:_ `test_failed_pipeline_persists_turn_with_null_answer_and_returns_problem_json`
  — test EXISTENTE, sin cambios

#### Scenario: si el turno no se puede persistir, la respuesta no se emite como guardada

- **GIVEN** un repositorio de conversación cuya escritura del turno falla
- **WHEN** `POST /query` con una respuesta ya generada por el grafo
- **THEN** la respuesta NO es 200 con `conversation_id`/`message_id`
- **AND** no queda ninguna fila de conversación ni de turno persistida
- _Verificación pytest:_ `test_turn_persistence_failure_is_not_reported_as_saved` — test EXISTENTE,
  sin cambios

#### Scenario: el touch de updated_at es el último statement de la transacción

- **GIVEN** un registrador de los statements ejecutados en la transacción del request
- **WHEN** `POST /query` exitoso
- **THEN** el último statement de negocio es el `UPDATE conversations SET updated_at = now()` de la
  conversación afectada
- **AND** el listado de conversaciones devuelve esa conversación primero
- _Verificación pytest:_ `test_updated_at_touch_is_the_last_statement_of_the_query_transaction` —
  test EXISTENTE, sin cambios

#### Scenario: un área fantasma en una selección inicial se rechaza antes de invocar retrieval o LLM

Reemplaza a `un project_id fantasma se rechaza antes de invocar retrieval o LLM`. Lo que verifica es
que **un alcance inalcanzable no cuesta ni una búsqueda ni un token de generación**. Hasta este
cambio se probaba también con `conversation_id`; ahora esa rama ignora el body y su guarda de costo
es el escenario siguiente.

- **GIVEN** un JWT válido de un sujeto **sin** grants en el área `A`, y un body sin `conversation_id`
  que declara `[A:toda]` (área existente ajena, y también probado con un `area_id` que no es fila de
  `areas`)
- **AND** un fake `LLMPort` cuyo `generate`/`generate_tool` lanzan `AssertionError` si se invocan
  (mismo mecanismo que `_AggregateFakeLLM`, `test_query_endpoint.py:266-289`) y un spy sobre
  `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** `POST /query` con ese alcance
- **THEN** HTTP 403 en `application/problem+json`, y ni el LLM ni `semantic_search` fueron invocados
  (el test no falla por `AssertionError` y el spy queda en `[]`)
- **AND** no se escribió ninguna fila en `conversations` ni en `conversation_messages`
- _Verificación pytest:_ `test_phantom_area_id_rejected_before_retrieval_and_llm` — test EXISTENTE,
  **cuerpo modificado** (selección en el body; la rama con `conversation_id` se mueve al escenario
  siguiente)

#### Scenario: una repregunta sin ninguna parte disponible no cuesta retrieval ni LLM

Guarda de costo de la rama nueva: sin ella, una re-autorización ubicada después del retrieval pasa
todos los demás escenarios y paga una búsqueda y una generación por cada repregunta rechazada.

- **GIVEN** una conversación propia con `[A:{C}]` cuyo dueño perdió `(A, C)`
- **AND** el mismo fake `LLMPort` que lanza `AssertionError` y el spy sobre `semantic_search`
- **WHEN** `POST /query` con ese `conversation_id`
- **THEN** HTTP 403 con el `type` propio de revocación de alcance
  (`query-scope-selection §revocacion-entre-turnos-degrada-y-avisa`), y ni el LLM ni
  `semantic_search` fueron invocados
- **AND** no se escribió ningún turno
- _Verificación pytest (integración, frontera de costo — cubierta también por mutación; requiere
  Docker y `KB_REQUIRE_INTEGRATION=1`):_ `test_follow_up_with_no_available_part_costs_no_retrieval_or_llm`

#### Scenario: un área concedida con conjunto vacío responde 200 con 0 chunks, no 403

Control negativo del anterior, y la parte que un `if not` rompe. Sin él, una implementación que
403ee todo alcance cuyo conjunto sea falsy pasaría el escenario de arriba y colapsaría **ausente** con
**vacío**, que `general-query-scope` declara distintos y prohíbe colapsar.

- **GIVEN** un sujeto con el área `A` concedida pero cuya sensibilidad no clasifica ninguna colección
  (entrada `()` en el mapa resuelto)
- **WHEN** `POST /query` sin `conversation_id` con `[A:toda]`
- **THEN** HTTP 200, con 0 chunks recuperados y el generador declarando falta de contexto
- **AND** el status NO es 403 ni 500
- _Verificación pytest:_ `test_query_on_a_granted_area_with_an_empty_set_returns_200_with_zero_chunks`
  (`tests/integration/test_query_persists_turn.py:1060`) — test EXISTENTE, **cuerpo modificado**

#### Scenario: un alcance irresoluble es 403, no 422 ni 500

- **GIVEN** un JWT válido
- **WHEN** `POST /query` sin `conversation_id` con `scope_kind` desconocido, luego con
  `scope_kind = 'area'` y un `area_id`, luego con una selección vacía, y luego con
  `scope_kind = 'general'` declarando entradas
- **THEN** las cuatro respuestas son HTTP 403 en `application/problem+json`
- **AND** en ninguna se invocó el retrieval ni el LLM
- _Verificación pytest:_ `test_query_with_an_unresolvable_scope_is_403_not_422_or_500` (`tests/integration/test_query_persists_turn.py:1158`) — test EXISTENTE, **cuerpo modificado**

#### Scenario: la conversación creada persiste el alcance que autorizó el request

Sin este escenario, una implementación que autorice con un alcance y persista otro pasa toda la
suite: las dos mitades son observables por separado y ningún test las compara.

- **GIVEN** un `POST /query` sin `conversation_id` que declara `[A:toda, B:{C}]` con las dos concedidas
- **WHEN** se lee la conversación creada por SQL
- **THEN** su alcance es exactamente el que autorizó la dependencia: dos entradas, en ese orden
- **AND** repetido con `scope_kind = 'general'`, la fila queda General y sin entradas
- **AND** en los dos casos ninguna fila guarda un identificador de colección — el endpoint no inventa
  una carpeta
- _Verificación pytest:_ `test_query_persists_the_scope_that_authorized_the_request` (`tests/integration/test_query_persists_turn.py:1243`) — test EXISTENTE, **cuerpo modificado**

#### Scenario: el guardrail de scope declarado deja de ser verde por vacuidad

Este escenario existe porque hasta este commit el guardrail **no se podía escribir**:
`require_scope()` tenía cero call sites, así que recorrería un conjunto vacío y pasaría sin poder
fallar — la clase de test que este repo ya midió tres veces. `POST /query` es su primer call site,
así que MUST escribirse en el mismo commit.

- **GIVEN** las rutas protegidas por `require_scope()` después de este cambio
- **WHEN** corre el guardrail
- **THEN** recorre un conjunto **no vacío** (al menos `POST /query`)
- **AND** cada una declara su scope en el request o está en una lista razonada de excepciones
- _Verificación pytest:_ `test_require_scope_routes_declare_a_scope_or_are_allowlisted` (`tests/unit/test_require_dependency.py`) — test EXISTENTE

#### Scenario: el guardrail de require() sigue verde sin modificarse

- **GIVEN** el conjunto de endpoints protegidos tras el cambio
- **WHEN** corre el guardrail existente
- **THEN** pasa sin modificaciones: `require()` no se relajó para aceptar un scope ausente
- _Verificación pytest:_ `test_no_protected_endpoint_allows_optional_project_id` — test EXISTENTE,
  MUST NOT relajarse ni borrarse

### Requirement: contrato-completo-post-query-json-schema

> **Segundo requirement de ESTA capacidad, agregado en la pasada de spec de la unidad 3.5.** El delta
> original (`8fa2c41`) cerró `router-composition-root-…` y dio la capacidad por cubierta. No lo
> estaba: `query-answering` describe `/query` en **dos** requirements, y éste es el que fija el
> **schema del request**, nombrando `project_id: str` como campo obligatorio. Es el **cuarto** sitio
> normativo de `/query` y ninguno de los tres bloqueos anteriores lo grepeó — la pregunta correcta no
> es "¿esta capacidad tiene delta?" sino "¿este *requirement* tiene delta?".
>
> **Sus dos tests citados no existen** (`test_query_request_validates_required_fields`,
> `test_query_response_sources_contain_source_url_and_chunk_index`): son citas colgadas
> **preexistentes**, de la clase que este repo mide en ~10%. No las hereda este delta — se reapuntan
> abajo a los tests que sí existen y que la unidad 3.5 falsifica de verdad.

El endpoint `POST /query` MUST aceptar `QueryRequest` con los campos `question: str`, el **alcance
declarado** —`scope_kind` y, para una selección, `entries: [{area_id, sensitivities}]` con
`sensitivities` nulo (área completa) o una lista de `publico_interno | restringido | confidencial`
(`design.md` D2)— y `top_k: int` (con default razonable, MAY ser 10), más `conversation_id: str |
None`. El tope de 100 entradas vive en el dominio, no en el modelo Pydantic: un `max_length` en el
modelo produciría una rama 422 inalcanzable, porque la dependencia parsea antes que la validación del
body. El campo `project_id` MUST NOT formar parte del schema del request: el eje de autorización y
de filtrado es el alcance, y un campo residual de colección escalar sería un segundo eje vivo y no
observado. Ninguna entrada MUST aceptar un identificador de colección.

`scope_kind` MUST admitir exactamente `'general'` y `'selection'`; `'area'` deja de ser legal.
Ausente, resuelve a General. General MUST NOT llevar entradas; una selección MUST llevar al menos una, y cada
entrada MUST cumplir `query-scope-selection §el-alcance-es-general-o-una-seleccion-de-entradas-por-area`.
Una combinación irresoluble MUST resolverse en **403**, no en 422 ni en 500 — la autorización de
scope es la que decide, y un 422 delataría la forma del scope antes de autorizar (regla fijada en
`router-composition-root-set-tenant-guc-antes-de-retrieval`, escenario del scope irresoluble). Con
`conversation_id` presente, un alcance de forma legal en el body MUST ignorarse
(`query-scope-selection §la-seleccion-persistida-manda-en-cada-repregunta`).

MUST retornar `QueryResponse` con al menos `answer: str`, `sources: list[dict]`, `confidence: float |
None`, `retrieval_agreement: float | None`, `status: str`, `conversation_id`, `message_id` y
`scope_notice: {unavailable_folder_count: int, unavailable_area_count: int} | None`
(`query-scope-selection §revocacion-entre-turnos-degrada-y-avisa`).
Los campos de `sources` MUST incluir `source_url: str` y `chunk_index: int` en cada elemento
(D-citas). MUST NOT incluir campos privados como `org_id` en la respuesta (el org_id viene del claim
JWT, no del body ni de la respuesta), y MUST NOT incluir ningún identificador de colección —ni
escalar ni como procedencia de las citas—: un área abarca N carpetas y devolver una sería la fila
mentirosa que ADR-040 rechaza, y los ids de colección no viajan al cliente (D7).

(Previously: el alcance declarado era `scope_kind: str` —exactamente `'area'` y `'general'`— y
`area_id: str | None`, presente si y solo si `scope_kind = 'area'`; la respuesta no traía aviso de
degradación. Antes, el schema exigía `project_id: str` como campo requerido junto a `question` y
`top_k`, sin mencionar el scope ni `conversation_id`; la respuesta se describía sin
`retrieval_agreement`, `conversation_id` ni `message_id`.)

#### Scenario: QueryRequest exige question y el alcance declarado, y ya no acepta project_id como requerido

- **GIVEN** la clase `QueryRequest`
- **WHEN** se construye sin `question`
- **THEN** lanza `ValidationError`
- **AND** construida con `question` y `scope_kind = 'general'` no lanza y los campos son accesibles
- **AND** construida con `question` y una selección vacía, el request no resuelve a un alcance válido
- **AND** la ausencia de `project_id` NO es un error de validación
- _Verificación pytest:_ `test_query_request_requires_question_and_declared_scope` — test EXISTENTE
  (`tests/unit/test_endpoint_schemas.py:80`), **cuerpo modificado** (la selección vacía reemplaza al
  `area` sin `area_id`)

#### Scenario: el campo de la pregunta se llama question, no query_text

- **GIVEN** la clase `QueryRequest`
- **WHEN** se construye con `question` y un alcance declarado
- **THEN** `req.question` es el valor enviado
- **AND** el modelo NO tiene atributo `query_text`
- **AND** el modelo NO tiene atributo `project_id`
- _Verificación pytest:_ `test_query_request_field_is_question_not_query_text` — test EXISTENTE
  (`tests/unit/test_endpoint_schemas.py:114`), **cuerpo modificado**: hoy asevera
  `req.project_id == "proj-1"`. El `AND` de `project_id` ausente es el control que impide que el eje
  viejo sobreviva como campo residual aceptado y silenciosamente ignorado

#### Scenario: top_k conserva su default y sus cotas

- **GIVEN** la clase `QueryRequest`
- **WHEN** se construye con `question` y un alcance declarado, sin `top_k`
- **THEN** `req.top_k == 10`
- **AND** `top_k = 0` y `top_k = 101` lanzan `ValidationError` — la cota existe para que un valor
  inválido se rechace en el borde (422) y no llegue al `LIMIT :k` de Postgres como un 500
- _Verificación pytest:_ `test_query_request_default_top_k` — test EXISTENTE
  (`tests/unit/test_endpoint_schemas.py:136`), **cuerpo modificado** (el constructor declara scope)

#### Scenario: sources en QueryResponse contiene source_url y chunk_index

- **GIVEN** `QueryResponse` con `sources=[{"source_url": "s3://b/f.pdf", "chunk_index": 3, ...}]`
- **WHEN** `r.model_dump()`
- **THEN** cada elemento de `sources` contiene `source_url` y `chunk_index`
- _Verificación pytest:_ `test_query_response_sources_contain_source_url_and_chunk_index`
  (`tests/unit/test_endpoint_schemas.py:153`) — test EXISTENTE. La redacción anterior lo declaraba
  "cita colgada preexistente, **a crear**", y era falso: el test existe y pasa (verificado por
  ejecución). No falta nada; lo que faltaba era resincronizar el spec con la implementación que
  aterrizó después de escribirlo

#### Scenario: QueryResponse trae scope_notice nulo sin degradación

- **GIVEN** un `POST /query` sin `conversation_id` y uno con `conversation_id` sin revocaciones
- **WHEN** se inspecciona el JSON de las dos respuestas
- **THEN** las dos traen la clave `scope_notice` presente y nula
- _Verificación pytest:_ `test_query_response_scope_notice_is_null_without_degradation`

#### Scenario: la respuesta no filtra org_id ni ningún identificador de colección

Control positivo-por-ausencia del párrafo de campos privados. Sin él, la prohibición no tiene ningún
test que la sostenga y es un MUST que sólo existe en prosa.

- **GIVEN** un `POST /query` exitoso con una selección de dos entradas y otro en modo General
- **WHEN** se inspecciona el JSON de las dos respuestas
- **THEN** ninguna contiene `org_id`
- **AND** ninguna contiene `project_id` ni ningún identificador de colección, en ningún nivel de la
  respuesta
- _Verificación pytest:_ `test_query_response_omits_org_id_and_collection_identifiers` (`tests/integration/test_query_persists_turn.py:1291`, y su gemelo de esquema en `tests/unit/test_endpoint_schemas.py:181`) — test EXISTENTE, **cuerpo modificado** (la selección reemplaza al modo Área)
