# Spec: query-answering

> **Capability:** `query-answering`
> **Origen:** `openspec/changes/bloque-5-rag-engine/specs/query-answering/spec.md` — fuente
> original de esta capability; su único bloque de operación era `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-5-rag-engine`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)
>
> **Segundo change que modificó esta capability:**
> `openspec/changes/tabular-aggregation-guard/specs/query-answering/spec.md`, archivado el
> 2026-08-18. Agregó el requirement `aggregate-refusal-has-a-distinct-response-shape` (nuevo,
> distingue `confidence=None` de rechazo vs. `confidence=0.0` de sin-hits) y modificó
> `query-response-expone-confidence` (disclaimer más fuerte: no es suficiencia de contexto ni
> validez aritmética). Ver `sdd/tabular-aggregation-guard/archive-report` (Engram) para
> evidencia completa.
>
> **Tercer change que modificó esta capability:**
> `openspec/changes/query-project-existence-check/specs/query-answering/spec.md`, archivado el
> 2026-08-22 (fix W8 — el `project_id` fantasma que violaba la FK compuesta recién en el `INSERT`,
> después de pagar la generación completa). Modificó `router-composition-root-set-tenant-guc-antes-de-retrieval`:
> agrega un nuevo paso 6 (verificación de existencia de `project_id` contra `projects`, 403 si
> ausente, ANTES de resolver conversación/retrieval/generación) y renumera los pasos posteriores en
> uno. El bloque `MODIFIED` reemplaza el requirement completo (10 pasos → 11 pasos; 4 scenarios
> pre-existentes se conservan + 7 nuevos, 11 total). Ver `sdd/query-project-existence-check/archive-report`
> (Engram) para evidencia completa.

| Campo | Valor |
|-------|-------|
| Capability | `query-answering` |
| Change | `bloque-5-rag-engine` |
| Tarea roadmap | B5.7, B5.8 |
| Trazabilidad proposal | §What Changes §4 "query_analyzer + generator + confidence"; §What Changes §5 "Grafo LangGraph + use cases"; §What Changes §6 "Cableado de endpoints + composition root"; §Riesgos R2 (RLS sin GUC = 0 filas o fuga), R3 (SLA P95 2000ms), R4 (grounding debil), R6 (confidence ausente en QueryResponse) |
| Decisiones resueltas | AD-004 (RRF puro k=60 — ranking ordinal, cross-encoder diferido); AD-005 (confidence = min(1.0, top1_rrf / NORM) con NORM=2/(k+1), faithfulness RAGAS offline); D-retrieval (RetrievalPort nuevo, ChunkRepositoryPort puro escritura); D-grafo (LangGraph en rag/, nodos solo ports, composicion en api/routers/query.py); D-scope (/query + /validate, Doc Gen Worker diferido); D-citas (source_url + chunk_index, sin JOIN a sources); D-llm (ClaudeAdapter default claude-sonnet-4-6); D-tipado (RAGState TypedDict) |
| ADR relacionados | ADR-028 (RRF/AD-004); ADR-029 (confidence/AD-005); ADR-030 (grafo LangGraph); ADR-026 (LLMPort/Claude); ADR-027 (RetrievalPort/pgvector cosine) |
| Archivos afectados | `apps/backend/src/mobeats_kb/application/use_cases/query_knowledge.py` (reemplaza stub); `apps/backend/src/mobeats_kb/api/routers/query.py` (composition root real); `apps/backend/src/mobeats_kb/api/schemas/query.py` (agrega confidence); `apps/backend/tests/unit/use_cases/test_query_knowledge_use_case.py` (nuevo); `apps/backend/tests/integration/test_query_endpoint.py` (nuevo/amplia) |
| Depende de | B5.1 (ClaudeAdapter / LLMPort); B5.3 (RetrievalPort + PgVectorRetrievalAdapter, semantic_search cosine bajo RLS); B5.3+B5.4 (hybrid-search-fusion: nodo retriever + reranker RRF, confidence AD-005); B5.5 (rag-graph: build_graph, RAGState, nodos query_analyzer/generator); B2 (set_tenant_guc, JWT claims con org_id); B3 (endpoint POST /query contrato base, require(Action.READ)) |
| Habilita | B6 (frontend chat consume POST /query con confidence); B7 (observabilidad — spans del use case y el grafo); B5.10 (RAGAS eval usa las respuestas producidas por esta capability) |
| Modo testing | **Strict TDD — pytest** — unit con ports mockeados (AsyncMock); integration con testcontainers (Postgres+pgvector + RLS org A/B, OpenSearch, Claude fake/mock, JWT RS256 real) |

---

## Nota de testing (Strict TDD)

Esta capability es el punto de composicion del sistema RAG. Los tests DEBEN:

- Existir y fallar (RED) antes de que `QueryKnowledgeUseCase.execute` real y el router
  definitivo existan; la implementacion los hace pasar (GREEN).
- **Unit**: mockear todos los ports con `AsyncMock` (`LLMPort`, `EmbeddingPort`,
  `SearchPort`, `RetrievalPort`); construir `QueryKnowledgeUseCase` con esos mocks;
  verificar que el use case invoca el grafo y mapea el resultado correctamente.
  El nodo `generator` y la formula de `confidence` SON deterministas dado un estado fijo.
- **Integration (testcontainers)**: Postgres+pgvector con datos reales de dos orgs (A y B);
  OpenSearch con indices de ambas orgs; JWT RS256 emitido por fixture; `ClaudeAdapter`
  reemplazado por un fake/stub que retorna respuesta fija; el test hace `POST /query`
  sobre la app FastAPI real (TestClient o `httpx.AsyncClient`) y verifica el contrato
  completo: 200, `answer`, `sources[]`, `confidence`, `status:"ok"`, aislamiento RLS.
- El test de aislamiento RLS DEBE usar el path HTTP real (no llamar directamente al
  adapter) para probar que `set_tenant_guc` se ejecuta antes del retrieval cosine.
- NO llamar a la API de Anthropic real en ninguna suite (unit ni integration).
- `import-linter`: `rag/` MUST NOT importar `infrastructure`; `anthropic` MUST
  estar solo en `infrastructure/adapters/llm/`; verificado con `uv run lint-imports`.

El test de RED canonico es `test_query_knowledge_use_case_returns_answer_sources_and_confidence`:
falla porque `QueryKnowledgeUseCase.execute` aun delega al stub `not_implemented_until_b5`.

Runner:
```
uv run pytest apps/backend/tests/unit/use_cases/test_query_knowledge_use_case.py -v --tb=short
uv run pytest apps/backend/tests/integration/test_query_endpoint.py -v --tb=short
```

---

## Requirements

### Requirement: query-knowledge-use-case-inyecta-retrieval-port

`QueryKnowledgeUseCase` MUST aceptar `RetrievalPort` como dependencia en su constructor,
ademas de `EmbeddingPort`, `SearchPort` y `LLMPort`. El use case MUST construir el grafo
invocando `build_graph(llm=..., embedding=..., search=..., retrieval=...)` con los ports
inyectados. MUST NOT instanciar ningun adaptador concreto (`PgVectorRetrievalAdapter`,
`ClaudeAdapter`, etc.) dentro del use case — los adaptadores MUST provenir del exterior
(composition root). El use case MUST quedar en la capa `application/` y MUST NOT importar
`mobeats_kb.infrastructure` ni `mobeats_kb.rag` directamente salvo por el factory
`build_graph` (que vive en `mobeats_kb.rag` — capa permitida segun el grafo de capas).

#### Scenario: QueryKnowledgeUseCase acepta RetrievalPort en el constructor

- **GIVEN** instancias mock de `LLMPort`, `EmbeddingPort`, `SearchPort` y `RetrievalPort`
- **WHEN** `uc = QueryKnowledgeUseCase(embedding=mock_emb, search=mock_search, llm=mock_llm, retrieval=mock_retrieval)`
- **THEN** no lanza excepcion y el atributo `uc.retrieval` (o equivalente) referencia el mock
- _Verificacion pytest:_ `test_query_knowledge_use_case_accepts_retrieval_port`

#### Scenario: QueryKnowledgeUseCase no instancia adaptadores concretos

- **GIVEN** el codigo fuente de `query_knowledge.py`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 (el modulo NO importa `mobeats_kb.infrastructure`)
- _Verificacion pytest:_ `test_lint_imports_query_knowledge_no_infrastructure_import`

---

### Requirement: execute-retorna-answer-sources-confidence

`QueryKnowledgeUseCase.execute(question: str, project_id: str, org_id: str, top_k: int)`
MUST invocar el grafo compilado con `await graph.ainvoke(state)` donde el `RAGState`
inicial MUST contener al menos `question`, `project_id`, `org_id` y `top_k`. El metodo
MUST retornar un `dict` con las claves `answer: str`, `sources: list[dict]` y
`confidence: float | None`. Cada elemento de `sources` MUST contener al menos
`source_url: str` y `chunk_index: int` (D-citas). Si el grafo retorna `confidence=None`
(no hubo hits), el use case MUST propagarlo como `None` sin convertirlo a `0.0`.

#### Scenario: execute con contexto suficiente retorna answer, sources y confidence

- **GIVEN** un grafo mock que resuelve `ainvoke` con
  `{"answer": "resp", "sources": [{"source_url": "s3://b/doc.pdf", "chunk_index": 2}], "confidence": 0.82}`
- **AND** `QueryKnowledgeUseCase` construido con ports mock
- **WHEN** `await uc.execute(question="q", project_id="p1", org_id="org1", top_k=5)`
- **THEN** retorna `{"answer": "resp", "sources": [...], "confidence": 0.82}`
- _Verificacion pytest:_ `test_query_knowledge_use_case_returns_answer_sources_and_confidence`

#### Scenario: execute propaga confidence None cuando el grafo no tiene hits

- **GIVEN** un grafo mock que resuelve con `{"answer": "No hay informacion...", "sources": [], "confidence": None}`
- **WHEN** `await uc.execute(question="q", project_id="p1", org_id="org1", top_k=5)`
- **THEN** el resultado contiene `confidence=None` (no `0.0`)
- _Verificacion pytest:_ `test_query_knowledge_use_case_propagates_none_confidence`

#### Scenario: execute construye el RAGState inicial con los parametros correctos

- **GIVEN** un grafo mock que captura el estado recibido en `ainvoke`
- **WHEN** `await uc.execute(question="que es un acorde?", project_id="proj-42", org_id="org-7", top_k=8)`
- **THEN** el estado pasado al grafo contiene
  `{"question": "que es un acorde?", "project_id": "proj-42", "org_id": "org-7", "top_k": 8}`
- _Verificacion pytest:_ `test_execute_builds_rag_state_with_correct_fields`

---

### Requirement: query-response-expone-confidence

`QueryResponse` en `api/schemas/query.py` MUST agregar el campo `confidence: float | None`
(valor por defecto `None` para no romper clientes existentes que omiten el campo).
El campo MUST ser aditivo: los tests de B3 que construyen `QueryResponse` sin `confidence`
MUST seguir pasando sin modificacion. La documentacion del schema (docstring o
`Field(description=...)`) MUST estar, no solo SHOULD estar, y MUST afirmar que el valor
deriva de los scores RRF de fusion de retrieval y mide el acuerdo de retrieval entre el
chunk top-1 semantico y lexical — MUST NOT ser documentado ni presentado como una medida
de correccion de la respuesta, suficiencia de contexto, o validez aritmetica de cualquier
computo que el LLM haya hecho sobre los chunks recuperados. Ninguna superficie de la API
MUST llamar a este valor "confianza de la respuesta" (`tabular-aggregation-guard`).

(Previamente: la documentacion del campo solo SHOULD haber revelado que deriva de scores
RRF y no es faithfulness del LLM; el disclaimer mas fuerte — no suficiencia de contexto, no
validez aritmetica — no estaba enunciado.)

#### Scenario: QueryResponse acepta confidence como campo opcional con default None

- **GIVEN** la clase `QueryResponse`
- **WHEN** `r = QueryResponse(answer="a", sources=[], status="ok")`  (sin pasar confidence)
- **THEN** `r.confidence is None` sin lanzar excepcion
- _Verificacion pytest:_ `test_query_response_confidence_defaults_to_none`

#### Scenario: QueryResponse serializa confidence correctamente cuando se provee

- **GIVEN** `r = QueryResponse(answer="a", sources=[], status="ok", confidence=0.75)`
- **WHEN** `r.model_dump()` (Pydantic v2) o `r.dict()`
- **THEN** el dict contiene `{"confidence": 0.75, ...}`
- _Verificacion pytest:_ `test_query_response_serializes_confidence`

#### Scenario: QueryResponse serializa confidence como null cuando es None

- **GIVEN** `r = QueryResponse(answer="a", sources=[], status="ok", confidence=None)`
- **WHEN** `r.model_dump()`
- **THEN** el dict contiene `{"confidence": null, ...}` (o `None` en Python)
- _Verificacion pytest:_ `test_query_response_serializes_none_confidence_as_null`

#### Scenario: la semantica documentada del schema revela acuerdo de retrieval, no confianza de la respuesta (new)

- **GIVEN** la definicion del campo `QueryResponse.confidence`
- **WHEN** se inspecciona su docstring o `Field(description=...)`
- **THEN** declara que el valor mide el acuerdo de fusion de retrieval
- **AND** no afirma que el valor mide correccion de la respuesta, suficiencia de contexto, ni
  validez aritmetica
- _Verificacion pytest:_ `tests/unit/test_query_schema.py`

---

### Requirement: aggregate-refusal-has-a-distinct-response-shape (agregado por `tabular-aggregation-guard`)

Cuando el grafo RAG resuelve por el path de rechazo de agregacion sobre fuente tabular,
`QueryKnowledgeUseCase.execute` MUST retornar `answer` conteniendo el rechazo explicito
(declara la limitacion y apunta a una reformulacion respondible), `sources: []`, y
`confidence: None`. Este es un disparador distinto del caso existente de 0-hits
(`respuesta-sin-contexto-suficiente-declara-falta-de-info`, donde `confidence` es `0.0`):
aqui el retrieval PUEDE haber retornado muchos hits relevantes — la falla es que una
respuesta agregada necesita todas las filas y solo se recupero una muestra, no que no se
encontro contexto relevante. Los dos casos MUST permanecer distinguibles por `confidence`
(`None` para rechazo vs. `0.0` para sin-hits).

#### Scenario: execute retorna la forma de rechazo cuando el grafo resuelve por el path de rechazo

- **GIVEN** un grafo mock que resuelve `ainvoke` con
  `{"answer": "Esta pregunta requeriría sumar todas las filas...", "sources": [], "confidence": None}`
- **AND** `QueryKnowledgeUseCase` construido con ports mock
- **WHEN** `await uc.execute(question="total de débitos", project_id="p1", org_id="org1", top_k=5)`
- **THEN** el resultado contiene `sources == []` y `confidence is None`
- **AND** `answer` contiene el texto de rechazo producido por el grafo
- _Verificacion pytest:_ `tests/unit/use_cases/test_query_knowledge_use_case.py`

#### Scenario: confidence=None de rechazo es distinguible de confidence=0.0 de sin-hits

- **GIVEN** dos grafos mock: uno resolviendo con `confidence=None` (rechazo) y uno resolviendo
  con `confidence=0.0` (sin hits)
- **WHEN** `execute` es llamado contra cada uno
- **THEN** los dos resultados son distinguibles por `confidence` (`None` vs. `0.0`) aunque
  ambos tengan `sources == []`
- _Verificacion pytest:_ `tests/unit/use_cases/test_query_knowledge_use_case.py`

---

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
   `app.current_org_id`, `app.current_project_ids` y `app.current_user_id`.
5. Instanciar los adaptadores por-request sobre esa conexión: `PgVectorRetrievalAdapter(conn)`, el
   lector de formato de fuente (`PostgresSourceFormatReader(conn)`, ya vigente por
   `tabular-aggregation-guard` D2) y el repositorio de conversación.
6. **Verificar que `project_id` (del body) existe como fila real en `projects`**, sobre la MISMA
   conexión ya armada con el GUC del paso 4: `SELECT 1 FROM projects WHERE id = :project_id AND
   org_id = :org_id` (mismo shape de consulta que ya usa `GET /projects`,
   `api/routers/projects.py:43-44`). Ausente ⇒ **403**, nada escrito, ANTES de resolver la
   conversación (paso 7) y ANTES de gastar retrieval y generación — el mismo principio que ya
   protege el paso de resolución de conversación, aplicado ahora a la existencia del proyecto en sí.
   Esta verificación corre para las DOS ramas del paso 7 (con y sin `conversation_id`), porque el
   `project_id` del body se usa en ambas; en la práctica, solo la rama SIN `conversation_id` puede
   disparar el 403 (ver nota de alcance verificado en el encabezado de este delta).
7. Si el body trae `conversation_id`, resolverlo bajo RLS con una lectura barata: invisible o
   inexistente ⇒ **404** y **nada escrito**, ANTES de gastar retrieval y generación. Ausente ⇒ no se
   crea nada todavía.
8. Construir `QueryKnowledgeUseCase(...)` con los ports inyectados.
9. `await uc.execute(...)`.
10. **Escrituras, al final de la transacción y en este orden**: si no había `conversation_id`, crear
    la conversación con el título derivado de la primera pregunta (D8, sin LLM); insertar el turno en
    `conversation_messages` con `turn_index` siguiente, `question`, `answer` (NULL si no se produjo),
    `confidence`, `retrieval_agreement`, `sources` y `usage`.
11. `UPDATE conversations SET updated_at = now() WHERE id = :conversation_id` como **último
    statement** de la transacción: un INSERT en la hija **no** dispara el `BEFORE UPDATE` del padre,
    así que sin este *touch* explícito el listado no se ordena por actividad (D9). Ubicarlo al final
    acota la ventana de lock sobre la fila padre, que es la mitigación del riesgo "la transacción
    larga de `/query` pasa de lectura larga a ESCRITURA larga".
12. Retornar `QueryResponse(...)` con `answer`, `sources`, `status`, `usage`, **los dos** campos de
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
  RLS por `owner_user_id`, no el código de aplicación; promoverlo a `Action.WRITE` dejaría al `viewer`
  sin poder consultar, regresión fijada por el escenario de `viewer` de este mismo requirement.

El router MUST obtener `LLMPort`, `EmbeddingPort` y `SearchPort` via `Depends` (singletons
`lru_cache` análogos a `get_auth_port`). `PgVectorRetrievalAdapter`, el lector de formato de fuente y
el repositorio de conversación MUST instanciarse por-request (no singleton) porque llevan la conexión
de la txn activa. El campo `org_id` MUST tomarse de los `claims` JWT (nunca del body) y `owner_user_id`
MUST tomarse de `claims.sub` (nunca del body). El campo `project_id` MUST tomarse del body
(`QueryRequest`), y el paso 6 MUST usar ese mismo `org_id` de `claims` (nunca del body) en su
verificación de existencia.

MUST reemplazar el stub `not_implemented_until_b5` completamente; ese stub MUST NOT existir en el
handler definitivo.

(Previamente: la verificación de existencia del paso 6 no existía. Un `project_id` presente en
`claims.project_ids` pero ausente de `projects` llegaba sin control hasta el `INSERT` en
`conversations` [antiguo paso 9, hoy paso 10], donde la foreign key compuesta `(project_id, org_id)`
lo rechazaba con un 500 emitido DESPUÉS de pagar la generación completa del LLM. La numeración de los
pasos posteriores al 5 avanzó en uno para dar lugar a esta verificación.)


(Previamente: la columna se llamaba `owner_sub` y el GUC `app.current_user_sub`. El reset total de
datos de D1 hace el rename gratuito ahora: sin backfill y sin migracion de datos previos. La
conducta que este requirement fija no cambia; cambia el nombre de la columna y del GUC que nombra.)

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

#### Scenario: un project_id fantasma se rechaza antes de invocar retrieval o LLM (new)

- **GIVEN** un JWT válido con un `project_id` en `claims.project_ids` que NO existe como fila en
  `projects` (token vigente para un proyecto borrado o mal aprovisionado)
- **AND** un fake `LLMPort` cuyo `generate`/`generate_tool` lanzan `AssertionError` si se invocan
  (mismo mecanismo que `_AggregateFakeLLM`, `test_query_endpoint.py:266-289`) y un spy sobre
  `PgVectorRetrievalAdapter.semantic_search`
- **WHEN** `POST /query` con ese `project_id`, probado con y sin `conversation_id`
- **THEN** HTTP 403 en `application/problem+json`, y ni el LLM ni `semantic_search` fueron invocados
  en ningún caso (el test no falla por `AssertionError` y el spy queda en `[]`)
- _Verificación pytest:_ `test_phantom_project_id_rejected_before_retrieval_and_llm`
### Requirement: aislamiento-rls-org-a-no-ve-chunks-de-org-b

El retrieval cosine de `PgVectorRetrievalAdapter` bajo RLS MUST garantizar que una query
autenticada como `org-A` NO retorne chunks cuyo `org_id` sea `org-B`. La garantia MUST
verificarse por el path HTTP real (`POST /query` con JWT de `org-A`) y no solo llamando
directamente al adapter. El test MUST usar testcontainers (Postgres+pgvector real con la
misma policy RLS del schema de produccion).

#### Scenario: org-A no puede ver chunks de org-B a traves del path HTTP real

- **GIVEN** un Postgres testcontainer con la policy RLS `tenant_isolation_chunks` activa
- **AND** chunks de `org-B` insertados en la tabla `chunks` con `project_id="proj-B"`
- **AND** chunks de `org-A` insertados con `project_id="proj-A"`
- **AND** JWT RS256 con `org_id="org-A"` y `project_id="proj-A"` en el body
- **AND** `ClaudeAdapter` fake configurado para responder con los chunks recibidos
- **WHEN** `POST /query` con el JWT de `org-A` preguntando por contenido que SOLO existe en chunks de `org-B`
- **THEN** HTTP 200
- **AND** `sources` en la respuesta NO contiene ningun `source_url` ni `chunk_index` de los chunks de `org-B`
- **AND** `answer` declara falta de informacion (el generador recibio 0 chunks de contexto relevante)
- _Verificacion pytest:_ `test_rls_org_a_cannot_see_org_b_chunks_via_http_path`

#### Scenario: org-A ve sus propios chunks correctamente bajo RLS

- **GIVEN** el mismo Postgres testcontainer con RLS activo
- **AND** JWT RS256 con `org_id="org-A"` y chunks de `org-A` con `project_id="proj-A"`
- **WHEN** `POST /query` preguntando por contenido presente en los chunks de `org-A`
- **THEN** HTTP 200
- **AND** `sources` contiene al menos un entry con `source_url` de un chunk de `org-A`
- **AND** `confidence > 0`
- _Verificacion pytest:_ `test_rls_org_a_sees_own_chunks_correctly`

---

### Requirement: respuesta-sin-contexto-suficiente-declara-falta-de-info

Cuando el retrieval no encuentra chunks relevantes para la pregunta (0 hits o todos con
score RRF muy bajo), el nodo `generator` MUST recibir una lista de chunks vacia o
insuficiente y MUST retornar una respuesta que declare explicitamente la falta de
informacion (PRD §5.3 grounding estricto). El use case MUST retornar `confidence=0.0`
(no `None`) cuando hay 0 hits en el reranker (AD-005: `confidence=0.0` si no hay hits).
El campo `sources` MUST ser lista vacia `[]`.

MUST NOT inventar informacion ni responder con contenido no fundamentado en los chunks.

#### Scenario: pregunta sin contexto suficiente retorna answer declarando falta de info y confidence 0

- **GIVEN** un proyecto sin chunks indexados (o con chunks irrelevantes para la pregunta)
- **AND** JWT valido de `org-test`
- **WHEN** `POST /query` con `{"project_id": "proj-empty", "question": "explica la teoria de cuerdas", "top_k": 5}`
- **THEN** HTTP 200
- **AND** `confidence == 0.0`
- **AND** `sources == []`
- **AND** `answer` contiene texto que indica que no hay informacion suficiente en la base de conocimiento (no inventa respuesta)
- _Verificacion pytest:_ `test_query_without_context_returns_no_info_declaration_and_zero_confidence`

#### Scenario: confidence es 0.0 (no None) cuando no hay hits en el reranker

- **GIVEN** un grafo donde el reranker produce lista vacia
- **AND** la formula AD-005: `confidence = 0.0` cuando no hay hits
- **WHEN** `await uc.execute(question="q", project_id="p", org_id="o", top_k=5)`
- **THEN** `result["confidence"] == 0.0` (float, no None)
- **AND** `result["sources"] == []`
- _Verificacion pytest:_ `test_confidence_is_zero_float_when_no_hits`

---

### Requirement: stub-not-implemented-reemplazado

El stub `not_implemented_until_b5` que B3 dejo en `api/routers/query.py` MUST ser
eliminado completamente del handler `POST /query`. Una vez aplicada esta capability,
`POST /query` MUST invocar el use case real. MUST NOT existir ninguna rama de codigo en
el handler que retorne `{"status": "not_implemented_until_b5"}`.

#### Scenario: POST /query no retorna not_implemented_until_b5

- **GIVEN** la app con el router definitivo de B5.8
- **AND** un JWT valido
- **WHEN** `POST /query` con body valido
- **THEN** HTTP 200 con answer real (o 4xx por validacion)
- **AND** el body NO contiene `"not_implemented_until_b5"` en ninguna clave
- _Verificacion pytest:_ `test_post_query_does_not_return_not_implemented_stub`

---

### Requirement: contrato-completo-post-query-json-schema

El endpoint `POST /query` MUST aceptar `QueryRequest` con los campos
`project_id: str`, `question: str` y `top_k: int` (con default razonable, MAY ser 10).
MUST retornar `QueryResponse` con al menos `answer: str`, `sources: list[dict]`,
`confidence: float | None` y `status: str`. Los campos de `sources` MUST incluir
`source_url: str` y `chunk_index: int` en cada elemento (D-citas). MUST NOT incluir
campos privados como `org_id` en la respuesta (el org_id viene del claim JWT, no del body
ni de la respuesta).

#### Scenario: QueryRequest valida los campos requeridos

- **GIVEN** la clase `QueryRequest`
- **WHEN** se construye con `QueryRequest(project_id="p", question="q", top_k=5)`
- **THEN** no lanza excepcion y los campos son accesibles
- _Verificacion pytest:_ `test_query_request_validates_required_fields`

#### Scenario: sources en QueryResponse contiene source_url y chunk_index

- **GIVEN** `QueryResponse` con `sources=[{"source_url": "s3://b/f.pdf", "chunk_index": 3, ...}]`
- **WHEN** `r.model_dump()`
- **THEN** cada elemento de `sources` contiene `source_url` y `chunk_index`
- _Verificacion pytest:_ `test_query_response_sources_contain_source_url_and_chunk_index`

---

> **Nota de reconciliacion design-vs-proposal:**
>
> 1. **confidence=0.0 vs confidence=None cuando no hay hits**: el design (AD-005) especifica
>    `confidence = 0.0` cuando no hay hits. El proposal menciona `confidence: float | None`
>    en el schema sin aclarar el caso de 0 hits. Esta spec toma AD-005 del design como
>    autoritativo: el use case retorna `confidence=0.0` (no `None`) ante 0 hits; `None`
>    se reserva para cuando el calculo no se puede completar por otro motivo (error en
>    el reranker). El campo del schema sigue siendo `float | None` para cubrirlos ambos.
>
> 2. **Rol de QueryKnowledgeUseCase**: el design (§7) es explicito en que el use case
>    recibe `RetrievalPort` en el constructor (hoy no lo hace). El proposal (§5) lo
>    menciona tambien. Ambos coinciden — no hay conflicto; es una adicion pura.
>
> 3. **`get_llm_adapter` y demas Depends**: el design (§7) los nombra como singletons
>    `lru_cache` analogos a `get_auth_port`. El proposal no entra en ese detalle. Esta
>    spec adopta el patron del design sin restringir el nombre exacto de la funcion
>    (el apply elige el nombre concreto siguiendo la convencion del proyecto).
>
> 4. **`top_k` default**: el design no fija un valor default para `top_k` en el schema.
>    El proposal tampoco. Esta spec indica MAY ser 10, consistent con la mayoria de
>    implementaciones RAG. El apply puede elegir otro valor siempre que sea documentado.
