# Delta for query-answering

Base: `openspec/specs/query-answering/spec.md`. Fuente: `proposal.md`, `design.md` D3, D4, D5, D7;
decisiones confirmadas en Engram #3141 (1: `/query` JSON también pasa al orquestador de tres
transacciones, lo que modifica el MUST de "la MISMA transacción").

**Por qué cambia el chokepoint.** Hoy una sola transacción retiene una conexión del pool durante
toda la generación (P50 7,7 s), y en un stream una desconexión cancelaría esa transacción y haría
rollback del turno. El turno pasa a escribirse en una transacción corta propia (T2), separada de la
lectura/autorización (T0) y del retrieval (T1). `/query` y `/query/stream` comparten **una sola**
implementación de esa secuencia.

**Sin cambio de forma** en `contrato-completo-post-query-json-schema` ni en
`las-citas-transportan-el-texto-que-vio-el-modelo-y-se-persisten-tal-cual`: ninguno de sus MUST se
contradice (la propuesta lo listaba como modificado; no hace falta bloque). `aggregate-refusal-has-a-distinct-response-shape`
tampoco cambia: su MUST es sobre el resultado de `execute`, que se conserva.

## MODIFIED Requirements

### Requirement: execute-retorna-answer-sources-confidence

`QueryKnowledgeUseCase.execute(question: str, project_id: str, org_id: str, top_k: int)`
MUST producir su resultado consumiendo `QueryKnowledgeUseCase.stream(...)` hasta el estado final
(`§el-use-case-expone-un-stream-de-eventos-del-turno`), con un `RAGState` inicial que MUST contener
al menos `question`, `retrieval_question` (igual a `question` al iniciar), `history`,
`collection_ids`, `org_id` y `top_k`. El metodo MUST retornar un `dict` con las claves
`answer: str`, `sources: list[dict]` y `confidence: float | None`. Cada elemento de `sources` MUST
contener al menos `source_url: str` y `chunk_index: int` (D-citas). Si el grafo retorna
`confidence=None` (no hubo hits), el use case MUST propagarlo como `None` sin convertirlo a `0.0`.
`execute` y `stream` MUST devolver el mismo estado final para los mismos ports.
(Previously: `execute` invocaba el grafo con `await graph.ainvoke(state)` y el estado inicial no
tenía `history` ni `retrieval_question`.)

#### Scenario: execute con contexto suficiente retorna answer, sources y confidence

- **GIVEN** un grafo falso cuyo estado final es
  `{"answer": "resp", "sources": [{"source_url": "s3://b/doc.pdf", "chunk_index": 2}], "confidence": 0.82}`
- **AND** `QueryKnowledgeUseCase` construido con ports mock
- **WHEN** `await uc.execute(question="q", project_id="p1", org_id="org1", top_k=5)`
- **THEN** retorna `{"answer": "resp", "sources": [...], "confidence": 0.82}`
- _Verificacion pytest:_ `test_query_knowledge_use_case_returns_answer_sources_and_confidence` — test EXISTENTE, **cuerpo modificado** (el fake del grafo entrega su estado por el stream, no por `ainvoke`)

#### Scenario: execute propaga confidence None cuando el grafo no tiene hits

- **GIVEN** un grafo falso cuyo estado final es `{"answer": "No hay informacion...", "sources": [], "confidence": None}`
- **WHEN** `await uc.execute(question="q", project_id="p1", org_id="org1", top_k=5)`
- **THEN** el resultado contiene `confidence=None` (no `0.0`)
- _Verificacion pytest:_ `test_query_knowledge_use_case_propagates_none_confidence` — test EXISTENTE, **cuerpo modificado** (mismo motivo)

#### Scenario: execute construye el RAGState inicial con los parametros correctos

- **GIVEN** un grafo falso que captura el estado recibido
- **WHEN** `await uc.execute(question="que es un acorde?", project_id="proj-42", org_id="org-7", top_k=8)` sin historial
- **THEN** el estado pasado al grafo contiene `question` y `retrieval_question` iguales a `"que es un acorde?"`, `history == []`, `org_id == "org-7"` y `top_k == 8`
- _Verificacion pytest:_ `test_execute_builds_rag_state_with_correct_fields` — test EXISTENTE, **cuerpo modificado**

#### Scenario: execute y stream devuelven el mismo estado final

- **GIVEN** los mismos ports falsos deterministas
- **WHEN** se ejecuta `execute(...)` y, por separado, se consume `stream(...)` hasta `Completed`
- **THEN** `answer`, `sources`, `confidence` y `usage` son iguales en los dos
- _Verificacion pytest (unit):_ `test_execute_and_stream_yield_the_same_final_state` — **a crear**

### Requirement: router-composition-root-set-tenant-guc-antes-de-retrieval

Los handlers `POST /query` y `POST /query/stream` MUST componer el turno a través de **un único
orquestador de turno** (composition root en `api/`), de modo que el chokepoint tenga una sola
implementación. El orquestador MUST instanciar los adaptadores por-request dentro de la sesión activa
de cada transacción y MUST invocar `set_tenant_guc(conn, claims)` al comienzo de **cada** transacción,
ANTES de construir el use case, invocar el grafo o ejecutar cualquier SQL de negocio. El orden MUST ser:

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
2. Resolver los tunables del turno **una vez** (`§los-tunables-del-turno-se-resuelven-una-vez-por-request-detras-de-un-puerto`).
3. **T0 — leer y autorizar, antes de responder.** Abrir sesión y transacción, obtener la conexión y
   llamar `await set_tenant_guc(conn, claims)`, que arma los **dos** GUCs de RLS vigentes:
   `app.current_org_id` y `app.current_user_id`. MUST ser exactamente esos dos. El helper MUST NOT
   armar ningún GUC derivado del eje de colecciones del token: ese tercer GUC se retiró en PR2b
   (unidad 2b.4) por decorativo —ninguna política lo leía— y dos guards vigentes fallan si vuelve
   (`test_set_tenant_guc_sets_current_user_id_as_set_local`,
   `tests/unit/test_require_dependency.py`;
   `test_conversation_handlers_set_guc_before_any_conversation_sql`,
   `tests/unit/test_conversations_endpoint.py:1023`). Instanciar el repositorio de conversación sobre
   esa conexión. Dentro de T0:
   - Si el body trae `conversation_id`, resolverlo bajo RLS con una lectura barata: invisible o
     inexistente ⇒ **404** y **nada escrito**, ANTES de gastar retrieval y generación. Ausente ⇒ no
     se crea nada todavía.
   - **Si el body trae `conversation_id`** (`design.md` D3 de `consulta-multi-area-coleccion`): leer
     el alcance **persistido** de la fila con sus entradas y re-autorizarlo con
     `reauthorize_persisted_scope` contra el `AccessProfile` del mismo request
     (`query-scope-selection §revocacion-entre-turnos-degrada-y-avisa`), ANTES de gastar retrieval y
     generación. Sin ninguna parte disponible ⇒ `ScopeRevokedError` → 403 con `type` propio y **nada
     escrito**; con partes no disponibles ⇒ se continúa con las disponibles y `scope_notice`.
   - Leer el historial del hilo (`§el-historial-del-hilo-respeta-d8-y-saltea-turnos-fallidos`).
   - COMMIT. Toda excepción de T0 MUST traducirse en status HTTP (también en `/query/stream`, donde
     ocurre antes del 200).
4. **T1 — recuperar.** Abrir otra transacción, armar el GUC de nuevo con los mismos `claims`, e
   instanciar sobre esa conexión `PgVectorRetrievalAdapter(conn)` y el lector de formato de fuente
   (`PostgresSourceFormatReader(conn)`, ya vigente por `tabular-aggregation-guard` D2). Construir
   `QueryKnowledgeUseCase(...)` con los ports inyectados, **filtrando el retrieval por el conjunto
   `collection_ids` autorizado**: el que devolvió el paso 1 para una consulta nueva, o el de la
   re-autorización de T0 para una repregunta —**una** variable asignada en las dos ramas—. Conjunto
   vacío MUST significar **0 chunks**, NUNCA "sin filtro". Ejecutar el pipeline. En el camino del
   generador, T1 MUST cerrarse en cuanto las fuentes están determinadas y **antes** de invocar la
   generación: ninguna conexión del pool MUST quedar retenida mientras el LLM genera. En los caminos
   sin generación incremental, T1 dura hasta el fin del grafo. Un adaptador de T1 usado después del
   cierre MUST fallar cerrado y MUST NOT tomar la conexión de otro request.
5. **T2 — escribir, en una sola transacción y en este orden.** Abrir otra transacción y armar el GUC
   de nuevo. Si no había `conversation_id`, crear la conversación con el título derivado de la
   primera pregunta (D8, sin LLM) **y con el alcance que autorizó el request** —`scope_kind` y, para
   una selección, sus filas de `conversation_scope_entries` en el orden enviado—, tomado del
   `AuthorizedScope` del paso 1 y **no re-derivado**; insertar el turno en `conversation_messages`
   con `turn_index` siguiente, `question`, `answer` (NULL si no se produjo), `confidence`,
   `retrieval_agreement`, `sources`, `usage` y `source_collection_ids`
   (`conversation-persistence §cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`).
6. `UPDATE conversations SET updated_at = now() WHERE id = :conversation_id` como **último
   statement** de T2: un INSERT en la hija **no** dispara el `BEFORE UPDATE` del padre, así que sin
   este *touch* explícito el listado no se ordena por actividad (D9). Ubicarlo al final acota la
   ventana de lock sobre la fila padre. COMMIT.
7. Sólo después del COMMIT de T2: retornar `QueryResponse(...)` (`/query`) o emitir el evento `final`
   con ese mismo cuerpo (`/query/stream`), con `answer`, `sources`, `status`, `usage`, **los dos**
   campos de confianza (`confidence` **y** `retrieval_agreement`, valor idéntico), `conversation_id`,
   `message_id` y `scope_notice` (`null` si no hubo degradación).
(Previously: un solo handler `POST /query` hacía todo dentro de **una** transacción: GUC → resolver
conversación → re-autorizar → retrieval → **generación** → escrituras → touch, con el touch como
último statement de esa única transacción y sin lectura de historial. Antes de eso, el paso 1
autorizaba siempre el scope declarado en el body —área concreta o General—, también con
`conversation_id`; no existía la re-autorización; el filtrado era siempre por el conjunto del paso 1;
se persistía `scope_kind` y, si era un área, su `area_id`, sin procedencia por turno; y la respuesta
no traía aviso de degradación. Antes aún, el paso 1 autorizaba con `require(Action.READ)`, había un
paso que verificaba con `SELECT 1 FROM projects` que el `project_id` del body existiera, la secuencia
tenía 12 pasos, y el GUC nombraba **tres** variables.)

**Cada transacción re-arma el GUC y ninguna conexión hereda tenant.** El GUC es `SET LOCAL`
(`set_config(..., true)`) y muere en cada COMMIT; T0, T1 y T2 MUST armarlo con los mismos `claims`
del mismo JWT verificado. La ventana entre T0 y T2 no introduce una revocación no vista que hoy sí se
vea: la re-autorización corre una sola vez, igual que antes. Un `DELETE` concurrente de la
conversación entre T0 y T2 sigue siendo 410 (`conversation-endpoints
§conversacion-borrada-durante-la-generacion-de-query-responde-410-gone-terminal`).

**El eje de autorización de este endpoint deja de ser un identificador de colección escalar.** El
request MUST declarar su alcance —General o una selección— y el endpoint MUST NOT tomar ninguna
decisión de autorización ni de filtrado de retrieval a partir de un identificador de colección
escalar del body. Una conversación nacida en `/query` MUST NOT recibir un identificador de colección
inventado: un área completa abarca N carpetas y elegir una sería la **fila mentirosa** que ADR-040
rechaza.

**Por qué el paso de existencia de `project_id` se retiró y qué lo reemplaza, sin perder la guarda de
costo.** Ese paso existía porque el eje venía del **token** (`claims.project_ids`), que puede nombrar
una colección borrada, y el fallo se pagaba tarde: la FK compuesta lo rechazaba con 500 **después**
de la generación completa del LLM. Con `require_scope()` el conjunto se **deriva de la base en cada
request**, así que un id que no es fila no puede entrar; y un **área declarada que no está en el mapa
resuelto** se rechaza con **403 en la dependencia**, o sea **antes** de abrir la transacción y por lo
tanto antes del retrieval y del LLM. En una repregunta la misma propiedad la sostiene la
re-autorización de T0, que corre antes del retrieval. La propiedad "un alcance inalcanzable no cuesta
ni una búsqueda ni un token de generación" MUST seguir verificada en las dos ramas y en los dos
endpoints, y sus escenarios están abajo.

**403 y no 404**, preservando la propiedad de no-oráculo que el paso retirado ya argumentaba: una
respuesta distinguible convertiría al endpoint en un oráculo de existencia sobre áreas y colecciones.

**El guardrail de autorización se generaliza, no se debilita.** Todo endpoint protegido MUST usar
exactamente una de `require()`, `require_org()`, `require_admin_subject()`,
`require_admin_subject_many()` o `require_scope()` —
nunca ninguna. Una ruta protegida por `require_scope()` que no declara scope MUST estar en una
lista razonada; `POST /query` y `POST /query/stream` declaran su alcance en el body y MUST NOT estar
en ella.

**El turno se persiste en UNA transacción de escritura (T2), y la respuesta no lo anuncia antes de
su COMMIT.** Un endpoint separado dejaría dos round trips y la posibilidad de perder el turno en
silencio si el segundo falla; partir la escritura en dos transacciones tendría el mismo defecto.
Consecuencias que MUST cumplirse:

- Si el pipeline RAG falla después de que la conversación quedó resuelta, el turno MUST persistirse
  con `answer = NULL` y quedar visible y reintentable en el detalle (Q4). La respuesta HTTP MUST NOT
  ser un 200 con forma de respuesta exitosa: MUST ser un error en `application/problem+json` (en
  `/query/stream`, el evento `error` con ese cuerpo, `query-streaming
  §los-errores-antes-del-200-son-status-http-y-despues-del-200-viajan-en-banda`).
- Si el turno **no se puede persistir**, la respuesta MUST NOT emitirse como si se hubiera guardado:
  MUST NOT devolver 200 con `conversation_id`/`message_id` ni emitir `final`.
- El endpoint MUST seguir siendo de **lectura de contenido** —`require_scope()` sin permiso nombrado
  (D3)— aunque escriba. La frontera de la escritura la impone RLS por `owner_user_id`, no el código
  de aplicación; exigir un permiso de escritura dejaría a un sujeto que sólo puede leer sin poder
  consultar, regresión fijada por el escenario de sujeto de sólo lectura de este mismo requirement.
- La generación y T2 MUST correr desacopladas de la respuesta HTTP: que el cliente se desconecte
  MUST NOT impedir que T2 commitee (`query-streaming §una-desconexion-del-cliente-no-pierde-el-turno`).
  Esto vale también para `/query`, porque comparte el orquestador.

El router MUST obtener `LLMPort`, `EmbeddingPort` y `SearchPort` via `Depends` (singletons
`lru_cache` análogos a `get_auth_port`). `PgVectorRetrievalAdapter`, el lector de formato de fuente y
el repositorio de conversación MUST instanciarse por-request y por-transacción (no singleton) porque
llevan la conexión de la transacción activa. El campo `org_id` MUST tomarse de los `claims` JWT (nunca
del body) y `owner_user_id` MUST tomarse de `claims.sub` (nunca del body).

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
  — test EXISTENTE, sin cambios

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
- _Verificación pytest:_ `test_post_query_with_read_only_subject_returns_200` — test EXISTENTE, sin cambios

#### Scenario: set_tenant_guc se invoca antes del retrieval cosine

- **GIVEN** un spy/mock de `set_tenant_guc` que registra el orden de llamadas
- **AND** un spy de `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** `POST /query` exitoso
- **THEN** `set_tenant_guc` se llama ANTES que `semantic_search`, en la misma transacción que la búsqueda
- _Verificación pytest:_ `test_set_tenant_guc_called_before_semantic_search` — test EXISTENTE, **cuerpo modificado** (la aserción de orden se toma dentro de T1)

#### Scenario: cada una de las tres transacciones arma el GUC antes de su primer SQL

Sin este escenario, una implementación que arme el GUC sólo en T0 pasa todos los demás: T1 y T2
devolverían 0 filas o fallarían el `WITH CHECK`, o —peor— heredarían el GUC de otro request si el
GUC no fuera LOCAL.

- **GIVEN** un registrador de statements por transacción
- **WHEN** `POST /query` exitoso con `conversation_id`
- **THEN** hay tres transacciones y cada una ejecuta exactamente los dos `set_config(..., true)` como sus primeros statements
- _Verificación pytest (integración):_ `test_each_turn_transaction_arms_the_tenant_guc_first` — **a crear**

#### Scenario: se arman exactamente los dos GUCs vigentes y el tercero retirado no vuelve

El negativo va con su control positivo en el MISMO escenario a propósito: "ninguna sentencia nombra
el GUC retirado" lo satisface también un helper que no arma NADA, y esa lectura deja las políticas de
conversaciones devolviendo 0 filas con el test verde. La aserción de conteo y de identidad es la que
lo impide.

- **GIVEN** un spy sobre las sentencias ejecutadas en la conexión del request
- **WHEN** `set_tenant_guc(conn, claims)` corre en `POST /query` y en las rutas de conversación
- **THEN** (control positivo) se ejecutan **exactamente dos** `set_config` por invocación, y son
  `app.current_org_id` y `app.current_user_id`, las dos en la forma `set_config(..., true)` (SET
  LOCAL) y con el valor como parámetro ligado
- **AND** (negativo) ninguna de las dos nombra el GUC de colecciones retirado en PR2b
- _Verificación pytest:_ `test_set_tenant_guc_sets_current_user_id_as_set_local`
  (`tests/unit/test_require_dependency.py`) y
  `test_conversation_handlers_set_guc_before_any_conversation_sql`
  (`tests/unit/test_conversations_endpoint.py:1023`) — los dos EXISTENTES y verdes; MUST NOT
  relajarse ni borrarse

#### Scenario: el GUC se setea antes de cualquier SQL de conversación

- **GIVEN** spies de `set_tenant_guc` y de los métodos del repositorio de conversación
- **WHEN** `POST /query` exitoso, con y sin `conversation_id`
- **THEN** en cada transacción, `set_tenant_guc` se llamó antes del primer método del repositorio
- _Verificación pytest:_ `test_set_tenant_guc_called_before_any_conversation_sql` — test EXISTENTE, **cuerpo modificado** (la aserción es por transacción)

#### Scenario: ninguna conexión del pool queda retenida mientras el LLM genera

- **GIVEN** un LLM falso con compuerta que bloquea la generación y el engine real de testcontainers
- **WHEN** `POST /query` y luego `POST /query/stream` quedan bloqueados en la compuerta
- **THEN** mientras están bloqueados, `engine.pool.checkedout() == 0`
- _Verificación pytest (integración, mutación obligatoria del cierre de T1):_ `test_no_pooled_connection_is_held_during_generation` — **a crear**

#### Scenario: el turno se persiste en la transacción de escritura y queda legible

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

#### Scenario: /query pasado el techo del turno responde 503 y persiste el turno fallido

El techo `turn_max_duration_s` (`§los-tunables-del-turno-se-resuelven-una-vez-por-request-detras-de-un-puerto`)
acota el turno en los **dos** transportes: `/query` lo hereda del orquestador compartido, y se
conserva a propósito (un proveedor colgado retendría un worker). Pasado el techo, el turno es una
falla del LLM: se persiste fallido y `/query` responde 503 en `application/problem+json`.

- **GIVEN** `turn_max_duration_s` reducido por debajo de su mínimo y un LLM que nunca termina
- **WHEN** `POST /query` sobre una conversación propia
- **THEN** la respuesta es 503 `application/problem+json` antes de que venza el timeout del test
- **AND** el detalle muestra el turno nuevo con `answer: null`
- _Verificación pytest (integración):_ `test_json_query_past_the_turn_ceiling_is_503_and_persists_a_failed_turn`

#### Scenario: si el turno no se puede persistir, la respuesta no se emite como guardada

- **GIVEN** un repositorio de conversación cuya escritura del turno falla
- **WHEN** `POST /query` con una respuesta ya generada por el grafo
- **THEN** la respuesta NO es 200 con `conversation_id`/`message_id`
- **AND** no queda ninguna fila de conversación ni de turno persistida
- _Verificación pytest:_ `test_turn_persistence_failure_is_not_reported_as_saved` — test EXISTENTE,
  sin cambios

#### Scenario: el touch de updated_at es el último statement de la transacción de escritura

- **GIVEN** un registrador de los statements ejecutados en T2
- **WHEN** `POST /query` exitoso
- **THEN** el último statement de negocio de T2 es el `UPDATE conversations SET updated_at = now()` de
  la conversación afectada
- **AND** el listado de conversaciones devuelve esa conversación primero
- _Verificación pytest:_ `test_updated_at_touch_is_the_last_statement_of_the_query_transaction` —
  test EXISTENTE, **cuerpo modificado** (el registrador acota a T2; el nombre se conserva)

#### Scenario: un área fantasma en una selección inicial se rechaza antes de invocar retrieval o LLM

Lo que verifica es que **un alcance inalcanzable no cuesta ni una búsqueda ni un token de
generación**. Con `conversation_id` la guarda de costo es el escenario siguiente.

- **GIVEN** un JWT válido de un sujeto **sin** grants en el área `A`, y un body sin `conversation_id`
  que declara `[A:toda]` (área existente ajena, y también probado con un `area_id` que no es fila de
  `areas`)
- **AND** un fake `LLMPort` cuyo `generate`/`generate_tool`/`stream_with_usage` lanzan
  `AssertionError` si se invocan y un spy sobre `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** `POST /query` con ese alcance, y luego `POST /query/stream` con el mismo
- **THEN** HTTP 403 en `application/problem+json` en los dos, y ni el LLM ni `semantic_search` fueron invocados
- **AND** no se escribió ninguna fila en `conversations` ni en `conversation_messages`
- _Verificación pytest:_ `test_phantom_area_id_rejected_before_retrieval_and_llm` — test EXISTENTE,
  **cuerpo modificado** (se parametriza por endpoint)

#### Scenario: una repregunta sin ninguna parte disponible no cuesta retrieval ni LLM

Guarda de costo de la rama de repregunta: sin ella, una re-autorización ubicada después del retrieval
pasa todos los demás escenarios y paga una búsqueda y una generación por cada repregunta rechazada.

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
  (`tests/integration/test_query_persists_turn.py:1060`) — test EXISTENTE, sin cambios

#### Scenario: un alcance irresoluble es 403, no 422 ni 500

- **GIVEN** un JWT válido
- **WHEN** `POST /query` sin `conversation_id` con `scope_kind` desconocido, luego con
  `scope_kind = 'area'` y un `area_id`, luego con una selección vacía, y luego con
  `scope_kind = 'general'` declarando entradas
- **THEN** las cuatro respuestas son HTTP 403 en `application/problem+json`
- **AND** en ninguna se invocó el retrieval ni el LLM
- _Verificación pytest:_ `test_query_with_an_unresolvable_scope_is_403_not_422_or_500` (`tests/integration/test_query_persists_turn.py:1158`) — test EXISTENTE, sin cambios

#### Scenario: la conversación creada persiste el alcance que autorizó el request

Sin este escenario, una implementación que autorice con un alcance y persista otro pasa toda la
suite: las dos mitades son observables por separado y ningún test las compara.

- **GIVEN** un `POST /query` sin `conversation_id` que declara `[A:toda, B:{C}]` con las dos concedidas
- **WHEN** se lee la conversación creada por SQL
- **THEN** su alcance es exactamente el que autorizó la dependencia: dos entradas, en ese orden
- **AND** repetido con `scope_kind = 'general'`, la fila queda General y sin entradas
- **AND** en los dos casos ninguna fila guarda un identificador de colección — el endpoint no inventa
  una carpeta
- _Verificación pytest:_ `test_query_persists_the_scope_that_authorized_the_request` (`tests/integration/test_query_persists_turn.py:1243`) — test EXISTENTE, sin cambios

#### Scenario: el guardrail de scope declarado deja de ser verde por vacuidad

- **GIVEN** las rutas protegidas por `require_scope()` después de este cambio
- **WHEN** corre el guardrail
- **THEN** recorre un conjunto **no vacío** (al menos `POST /query` y `POST /query/stream`)
- **AND** cada una declara su scope en el request o está en una lista razonada de excepciones
- _Verificación pytest:_ `test_require_scope_routes_declare_a_scope_or_are_allowlisted` (`tests/unit/test_require_dependency.py`) — test EXISTENTE, **inventario ampliado**

#### Scenario: el guardrail de require() sigue verde sin modificarse

- **GIVEN** el conjunto de endpoints protegidos tras el cambio
- **WHEN** corre el guardrail existente
- **THEN** pasa sin modificaciones: `require()` no se relajó para aceptar un scope ausente
- _Verificación pytest:_ `test_no_protected_endpoint_allows_optional_project_id` — test EXISTENTE,
  MUST NOT relajarse ni borrarse

## ADDED Requirements

### Requirement: el-use-case-expone-un-stream-de-eventos-del-turno

`QueryKnowledgeUseCase.stream(...)` MUST ser un iterador asíncrono que produce, en orden:
`Sources(sources)` a lo sumo una vez y sólo en el camino del generador, cero o más `Delta(text)`, y
exactamente un `Completed(state)` final con el mismo estado que devolvería `execute`. Los caminos
`aggregate_decline` y validator MUST producir sólo `Completed`. Una excepción del pipeline MUST
propagarse con su clase (no envuelta en un evento). El use case MUST seguir sin importar
`mobeats_kb.infrastructure`.

#### Scenario: el camino del generador produce Sources, Deltas y Completed

- **GIVEN** un LLM falso que emite dos deltas
- **WHEN** se consume `uc.stream(...)`
- **THEN** los tipos son `Sources, Delta, Delta, Completed` y la concatenación de deltas es el `answer` del estado final
- _Verificación pytest (unit):_ `test_use_case_stream_yields_sources_then_deltas_then_completed` — **a crear**

#### Scenario: un rechazo por agregación produce sólo Completed

- **GIVEN** un grafo que resuelve por `aggregate_decline`
- **WHEN** se consume `uc.stream(...)`
- **THEN** el único evento es `Completed` con `sources == []` y `confidence is None`
- _Verificación pytest (unit):_ `test_use_case_stream_aggregate_decline_yields_only_completed` — **a crear**

### Requirement: el-historial-del-hilo-respeta-d8-y-saltea-turnos-fallidos

En una repregunta, el orquestador MUST leer en T0 los últimos `history_turns` turnos **visibles**
para el lector (default 3), ordenados por `turn_index` ascendente, aplicando en la **misma** consulta
SQL: pertenencia a la conversación, `answer IS NOT NULL` y el predicado único de visibilidad de D8
contra `readable = authorized.profile.collection_ids` (el conjunto legible del perfil, **no** el
conjunto de retrieval de la conversación) —
`conversation-endpoints §la-lectura-de-una-conversacion-re-evalua-el-acceso-actual-del-lector`. El
filtro MUST aplicarse **antes** del límite: son los últimos N **visibles**, no los últimos N filtrados.
Un turno oculto para el lector o fallido MUST NOT llegar a la reescritura ni al prompt del generador.

Cada respuesta del historial MUST truncarse a `history_answer_max_chars` caracteres (default 2000) y
MUST llevar los marcadores de cita `[source: …]` eliminados antes de entrar a cualquier prompt. Un
turno cuya respuesta queda **vacía o sólo con espacios** después de eso MUST omitirse: entraría como un
mensaje `assistant` vacío, que Anthropic y Bedrock rechazan, y como el turno sigue en el hilo, cada
repregunta posterior fallaría igual. Cada turno del historial MUST llevar su procedencia persistida
(`source_collection_ids`), que el generador suma a la del turno nuevo
(`conversation-persistence §cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`); un turno
omitido no llegó al prompt y su procedencia MUST NOT sumarse. Ningún prompt MUST llevar esa
procedencia.
`history_turns = 0` MUST significar sin historial, sin reescritura y topología paralela. Una consulta
nueva (sin `conversation_id`) MUST NOT leer historial.

#### Scenario: un turno oculto por D8 nunca llega al prompt de reescritura ni al del generador

- **GIVEN** una conversación propia con tres turnos; el del medio cita `Marketing/C` y el lector perdió `(Marketing, C)`; su respuesta contiene el literal `SECRETO-MKT`
- **AND** un LLM falso que captura todo `system` y `messages` que recibe
- **WHEN** el dueño hace una repregunta
- **THEN** `SECRETO-MKT` no aparece en ninguna llamada al LLM (analyzer ni generador), y los dos turnos visibles sí
- _Verificación pytest (integración, frontera de seguridad, mutación obligatoria del predicado D8 en `list_history`):_ `test_a_d8_hidden_turn_never_reaches_the_rewrite_or_generator_prompt` — **a crear**

#### Scenario: los últimos N son los últimos visibles, no los últimos filtrados

- **GIVEN** cinco turnos con `turn_index` 0..4, donde 3 y 4 están ocultos, y `history_turns = 2`
- **WHEN** se lee el historial
- **THEN** vienen los turnos 1 y 2, en ese orden
- _Verificación pytest (integración):_ `test_history_limit_applies_after_the_visibility_filter` — **a crear**

#### Scenario: un turno fallido y una procedencia NULL no entran al historial

- **GIVEN** un turno con `answer = NULL` y otro con `source_collection_ids IS NULL`
- **WHEN** se lee el historial
- **THEN** ninguno de los dos está
- _Verificación pytest (integración, mutación obligatoria de `answer IS NOT NULL`):_ `test_history_skips_failed_and_null_provenance_turns` — **a crear**

#### Scenario: el historial de otra conversación nunca se lee

- **GIVEN** dos conversaciones propias y una del dueño B
- **WHEN** se lee el historial de la conversación propia C1
- **THEN** sólo vienen turnos de C1; los de C2 y los de B no aparecen
- _Verificación pytest (integración, como rol `mobeats_app`):_ `test_history_is_scoped_to_the_conversation_and_owner` — **a crear**

#### Scenario: respuestas truncadas y sin marcadores de cita

- **GIVEN** un turno previo con una respuesta de 5000 caracteres que contiene `[source: a.pdf]`
- **WHEN** se arma el historial con el default
- **THEN** la respuesta entra al prompt con a lo sumo 2000 caracteres y sin el literal `[source: `
- _Verificación pytest (unit):_ `test_history_answers_are_truncated_and_stripped_of_citation_markers` — **a crear**

#### Scenario: una respuesta vacía tras quitar las citas no entra al historial

- **GIVEN** tres turnos previos: uno cuya respuesta es sólo `[source: a.pdf] [source: b.pdf]`, otro sólo espacios, y un tercero `Tres pasos [source: c.pdf]` con procedencia `{Y}`
- **WHEN** se arma el historial
- **THEN** contiene sólo el tercero, con respuesta `Tres pasos` y procedencia `{Y}`
- _Verificación pytest (unit):_ `test_history_skips_a_turn_whose_answer_is_empty_after_stripping_citations`

#### Scenario: cada turno del historial lleva su procedencia y ningún prompt la contiene

- **GIVEN** turnos previos con procedencias `{X}`, `{X, Y}` y `'{}'`
- **WHEN** se arma el historial y se renderiza para el analyzer y para el generador
- **THEN** cada turno lleva su procedencia, y ni el bloque del analyzer ni los mensajes del generador contienen un id de colección
- _Verificación pytest (unit):_ `test_history_carries_the_provenance_of_each_turn`, `test_no_prompt_builder_carries_the_history_provenance`

#### Scenario: history_turns en cero desactiva hilo y reescritura

- **GIVEN** `history_turns = 0` y una repregunta
- **WHEN** corre el turno
- **THEN** no se ejecuta la lectura de historial, el analyzer no recibe historial y el grafo usa la topología paralela
- _Verificación pytest (integración):_ `test_zero_history_turns_disables_history_and_rewrite` — **a crear**

### Requirement: los-tunables-del-turno-se-resuelven-una-vez-por-request-detras-de-un-puerto

`history_turns` (0..10, default 3), `history_answer_max_chars` (200..8000, default 2000),
`streaming_enabled` (default `true`), `heartbeat_interval_s` (5..20, default 15) y
`turn_max_duration_s` (30..120, default 120; el máximo es el default por decisión del usuario, porque dimensiona el presupuesto de apagado) MUST obtenerse de un único puerto asíncrono indexado
por organización (`QueryTuningPort.for_org(org_id)`), resolverse **una vez por request** en el
handler y pasarse como valor. `turn_max_duration_s` es el techo del turno en los **dos** transportes
(`/query` y `/query/stream`): el nombre es neutro porque el techo no es del streaming
(`TURN_MAX_DURATION_S` / `turnMaxDurationS` en el chart). El tope de su rango dimensiona el
presupuesto de apagado del pod (`query-streaming §una-desconexion-del-cliente-no-pierde-el-turno`):
subirlo obliga a redimensionar ese presupuesto. Ningún nodo del grafo ni adaptador MUST leer settings por su cuenta. Un
valor fuera de rango MUST rechazarse al construir la configuración, no recortarse en silencio.
La implementación inicial MAY leer variables de entorno.

#### Scenario: un valor fuera de rango falla al construir

- **GIVEN** `history_turns = 11`, `heartbeat_interval_s = 30` o `turn_max_duration_s = 121`
- **WHEN** se construye la configuración del turno
- **THEN** lanza un error de validación
- _Verificación pytest (unit):_ `test_query_tuning_rejects_out_of_range_values` — **a crear**; en el arranque, `test_settings_cap_the_turn_ceiling_at_120_seconds` (121 rechaza, 120 acepta)

#### Scenario: el techo del turno tiene un nombre neutro de transporte

- **GIVEN** `QueryTuning`, `Settings`, el ConfigMap y los perfiles del chart
- **WHEN** se enumeran sus claves
- **THEN** el techo se llama `turn_max_duration_s` / `TURN_MAX_DURATION_S` / `turnMaxDurationS` (120 en los dos perfiles), y ninguno conserva el nombre `stream_max_duration_s`
- _Verificación pytest (unit):_ `test_the_turn_ceiling_has_a_transport_neutral_name`

#### Scenario: el puerto se consulta una vez por request

- **GIVEN** un `QueryTuningPort` espiado
- **WHEN** corre una repregunta por `/query/stream`
- **THEN** `for_org` se llamó exactamente una vez, con el `org_id` de los claims
- _Verificación pytest (integración):_ `test_query_tuning_is_resolved_once_per_request_from_claims_org` — **a crear**
