# Delta for query-answering

> **Origen:** `openspec/changes/conversation-domain-backend/proposal.md` (D2, D3, D6, D9, D10,
> §Approach, §Risks).
> **Requirement tocado:** `router-composition-root-set-tenant-guc-antes-de-retrieval`, hoy en
> `openspec/specs/query-answering/spec.md:213-233`.
> **Por qué es `MODIFIED` y no una nota al pie:** ese requirement fija los **7 pasos exactos** del
> handler con un `MUST` sobre la secuencia, y termina en "7. Retornar `QueryResponse(...)`". La
> persistencia del turno inserta pasos **dentro de esa misma transacción**, así que sin delta el
> requirement vigente queda contradicho por la implementación. El bloque va **completo** —
> requirement entero más sus cuatro escenarios vigentes, copiados y editados— porque al archivar
> este `MODIFIED` REEMPLAZA el bloque en la spec principal y un delta parcial dejaría el corpus
> contradictorio con la firma de haberlo arreglado.
> **Modo testing:** Strict TDD — `cd apps/backend && uv run pytest -v`.

## MODIFIED Requirements

### Requirement: router-composition-root-set-tenant-guc-antes-de-retrieval

El handler `POST /query` en `api/routers/query.py` MUST instanciar los adaptadores por-request
dentro de la sesión activa y MUST invocar `set_tenant_guc(conn, claims)` ANTES de construir el use
case, invocar el grafo o ejecutar cualquier SQL de negocio. El orden MUST ser:

1. Autorizar con `require(Action.READ)` y **rechazar un `claims.sub` vacío ANTES de abrir la
   transacción** (guarda de borde de D6, especificada en
   `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion`, capacidad
   `conversation-endpoints`).
2. Abrir sesión y transacción (`async with sm() as session: async with session.begin():`).
3. Obtener la conexión (`conn = await session.connection()`).
4. Llamar `await set_tenant_guc(conn, claims)` — que ahora setea **tres** GUCs:
   `app.current_org_id`, `app.current_project_ids` y `app.current_user_sub`.
5. Instanciar los adaptadores por-request sobre esa conexión: `PgVectorRetrievalAdapter(conn)`, el
   lector de formato de fuente (`PostgresSourceFormatReader(conn)`, ya vigente por
   `tabular-aggregation-guard` D2) y el repositorio de conversación.
6. Si el body trae `conversation_id`, **resolverlo bajo RLS con una lectura barata**: invisible o
   inexistente ⇒ **404** y **nada escrito**, ANTES de gastar retrieval y generación. Ausente ⇒ no se
   crea nada todavía.
7. Construir `QueryKnowledgeUseCase(...)` con los ports inyectados.
8. `await uc.execute(...)`.
9. **Escrituras, al final de la transacción y en este orden**: si no había `conversation_id`, crear
   la conversación con el título derivado de la primera pregunta (D8, sin LLM); insertar el turno en
   `conversation_messages` con `turn_index` siguiente, `question`, `answer` (NULL si no se produjo),
   `confidence`, `retrieval_agreement`, `sources` y `usage`.
10. `UPDATE conversations SET updated_at = now() WHERE id = :conversation_id` como **último
    statement** de la transacción: un INSERT en la hija **no** dispara el `BEFORE UPDATE` del padre,
    así que sin este *touch* explícito el listado no se ordena por actividad (D9). Ubicarlo al final
    acota la ventana de lock sobre la fila padre, que es la mitigación del riesgo "la transacción
    larga de `/query` pasa de lectura larga a ESCRITURA larga".
11. Retornar `QueryResponse(...)` con `answer`, `sources`, `status`, `usage`, **los dos** campos de
    confianza (`confidence` **y** `retrieval_agreement`, valor idéntico) y ahora `conversation_id` y
    `message_id`.

**El turno se persiste en la MISMA transacción que lo produce.** Un endpoint separado dejaría dos
round trips y la posibilidad de perder el turno en silencio si el segundo falla. Consecuencias que
MUST cumplirse:

- Si el pipeline RAG falla después de que la conversación quedó resuelta, el turno MUST persistirse
  con `answer = NULL` y quedar visible y reintentable en el detalle (Q4 del question round: un turno
  visiblemente fallido es mejor que perderlo en silencio, que es exactamente lo que pasa hoy). La
  respuesta HTTP MUST NOT ser un 200 con forma de respuesta exitosa: MUST ser un error en
  `application/problem+json`.
- Si el turno **no se puede persistir**, la respuesta MUST NOT emitirse como si se hubiera guardado:
  MUST NOT devolver 200 con `conversation_id`/`message_id`.
- El endpoint MUST conservar `Action.READ` aunque escriba (D3). La frontera de la escritura la impone
  RLS por `owner_sub`, no el código de aplicación; promoverlo a `Action.WRITE` dejaría al `viewer`
  sin poder consultar, regresión fijada por el escenario de `viewer` de este mismo requirement.

El router MUST obtener `LLMPort`, `EmbeddingPort` y `SearchPort` via `Depends` (singletons
`lru_cache` análogos a `get_auth_port`). `PgVectorRetrievalAdapter`, el lector de formato de fuente y
el repositorio de conversación MUST instanciarse por-request (no singleton) porque llevan la conexión
de la txn activa. El campo `org_id` MUST tomarse de los `claims` JWT (nunca del body) y `owner_sub`
MUST tomarse de `claims.sub` (nunca del body). El campo `project_id` MUST tomarse del body
(`QueryRequest`).

MUST reemplazar el stub `not_implemented_until_b5` completamente; ese stub MUST NOT existir en el
handler definitivo.

(Previamente: la secuencia eran 7 pasos que terminaban en "Retornar `QueryResponse(...)`", sin
guarda de `sub` vacío, sin resolución de `conversation_id`, sin escritura de turno, sin *touch* del
padre, y sin nombrar el lector de formato de fuente que `tabular-aggregation-guard` ya había
cableado entre los pasos 4 y 5.)

#### Scenario: POST /query con JWT analyst retorna 200 con answer, sources, confidence y status ok

- **GIVEN** la app FastAPI con `POST /query` cableado al use case real
- **AND** un JWT RS256 válido con rol `analyst` y `org_id="org-test"`
- **AND** `QueryRequest(project_id="proj-1", question="que es un acorde?", top_k=5)`
- **AND** `ClaudeAdapter` reemplazado por un fake que retorna `{"answer": "Un acorde es...", "sources": [...], "confidence": 0.78}`
- **WHEN** `POST /query` con el JWT y el body anterior
- **THEN** HTTP 200
- **AND** body JSON contiene `{"answer": "Un acorde es...", "sources": [...], "confidence": 0.78, "retrieval_agreement": 0.78, "status": "ok"}`
- **AND** además `conversation_id` y `message_id`, los dos UUID en formato string
- _Verificación pytest:_ `test_post_query_with_analyst_jwt_returns_200_with_answer_sources_confidence`

#### Scenario: POST /query sin token retorna 401 RFC 7807

- **GIVEN** la app FastAPI con `POST /query`
- **AND** ningun header `Authorization`
- **WHEN** `POST /query` con body valido
- **THEN** HTTP 401
- **AND** body JSON contiene `{"type": ..., "status": 401, ...}` (formato RFC 7807 o equivalente del proyecto)
- _Verificación pytest (existente, sin renombrar):_ `test_post_query_without_token_returns_401`

#### Scenario: POST /query con rol viewer retorna 200 (READ permitido)

- **GIVEN** un JWT RS256 con rol `viewer` y `org_id="org-test"`
- **WHEN** `POST /query` con body valido
- **THEN** HTTP 200 (viewer tiene permiso READ segun RBAC de B2, y D3 conserva `Action.READ` aunque
  el endpoint ahora escriba su propio turno)
- _Verificación pytest (existente, sin renombrar):_ `test_post_query_with_viewer_role_returns_200`

#### Scenario: set_tenant_guc se invoca antes del retrieval cosine

- **GIVEN** un spy/mock de `set_tenant_guc` que registra el orden de llamadas
- **AND** un spy de `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** `POST /query` exitoso
- **THEN** `set_tenant_guc` se llama ANTES que `semantic_search`
- _Verificación pytest (existente, sin renombrar):_ `test_set_tenant_guc_called_before_semantic_search`

#### Scenario: el GUC se setea antes de cualquier SQL de conversación (new)

- **GIVEN** spies de `set_tenant_guc` y de los métodos del repositorio de conversación
- **WHEN** `POST /query` exitoso, con y sin `conversation_id`
- **THEN** `set_tenant_guc` se llamó antes del primer método del repositorio en los dos casos
- _Verificación pytest:_ `test_set_tenant_guc_called_before_any_conversation_sql`

#### Scenario: el turno se persiste en la misma transacción y queda legible (new)

- **GIVEN** un `POST /query` exitoso que devolvió `conversation_id` y `message_id`
- **WHEN** se consulta `GET /projects/{project_id}/conversations/{conversation_id}`
- **THEN** el turno con ese `message_id` está presente, con la pregunta, la respuesta y los dos
  campos de confianza
- _Verificación pytest:_ `test_post_query_persists_turn_readable_through_detail_endpoint`

#### Scenario: un conversation_id ajeno se rechaza antes de gastar retrieval (new)

- **GIVEN** una conversación del dueño B y un spy de `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** el dueño A hace `POST /query` con el `conversation_id` de B
- **THEN** HTTP 404 en formato `application/problem+json`
- **AND** `semantic_search` no fue invocado
- **AND** no se escribió ninguna fila en `conversations` ni en `conversation_messages`
- _Verificación pytest:_ `test_foreign_conversation_id_rejected_before_retrieval_and_writes_nothing`

#### Scenario: un pipeline que falla persiste el turno con answer nulo y no responde 200 (new)

- **GIVEN** un `conversation_id` propio y un grafo RAG configurado para fallar después de que la
  conversación quedó resuelta
- **WHEN** `POST /query`
- **THEN** la respuesta es un error en `application/problem+json`, no un 200 con forma de éxito
- **AND** el detalle de la conversación muestra el turno con `answer: null` en el `turn_index`
  siguiente
- _Verificación pytest:_ `test_failed_pipeline_persists_turn_with_null_answer_and_returns_problem_json`

#### Scenario: si el turno no se puede persistir, la respuesta no se emite como guardada (new)

- **GIVEN** un repositorio de conversación cuya escritura del turno falla
- **WHEN** `POST /query` con una respuesta ya generada por el grafo
- **THEN** la respuesta NO es 200 con `conversation_id`/`message_id`
- **AND** no queda ninguna fila de conversación ni de turno persistida
- _Verificación pytest:_ `test_turn_persistence_failure_is_not_reported_as_saved`

#### Scenario: el touch de updated_at es el último statement de la transacción (new)

- **GIVEN** un registrador de los statements ejecutados en la transacción del request
- **WHEN** `POST /query` exitoso
- **THEN** el último statement de negocio es el `UPDATE conversations SET updated_at = now()` de la
  conversación afectada
- **AND** el listado de conversaciones devuelve esa conversación primero
- _Verificación pytest:_ `test_updated_at_touch_is_the_last_statement_of_the_query_transaction`
