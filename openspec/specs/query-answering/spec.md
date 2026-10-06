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
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Modifico 2**: `router-composition-root-set-tenant-guc-antes-de-retrieval`, `contrato-completo-post-query-json-schema`.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/query-answering/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
>
> **Modificado por `fragmentos-en-panel-de-fuentes`** (carril Medio, archivado el 2026-10-06). **Agrego 1**: `las-citas-transportan-el-texto-que-vio-el-modelo-y-se-persisten-tal-cual` (al final del archivo). Sin MODIFIED a propósito: `execute-retorna-answer-sources-confidence` y `contrato-completo-post-query-json-schema` exigen **al menos** `source_url` y `chunk_index` por cita, y `text` no los contradice.
> Delta de origen: `openspec/changes/archive/2026-10-06-fragmentos-en-panel-de-fuentes/specs/query-answering/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-06-fragmentos-en-panel-de-fuentes/reviews/ledger.md`, no es un receipt) y deudas declaradas en `sdd/fragmentos-en-panel-de-fuentes/archive-report` (Engram).
> Se quitó la marca "a crear" de los verificadores fusionados: los tests existen.

> Esta tabla registra el estado al cierre de su ciclo (`bloque-5-rag-engine`). El contrato vigente vive en los requirements de abajo; donde difieran, manda el requirement. En particular, la celda *Depende de* nombra `require(Action.READ)`: ese eje se retiró y hoy el endpoint autoriza con `require_scope()` (`api/routers/query.py:245`), como ya dice el texto normativo más abajo.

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
- **WHEN** el reranker resuelve sin hits
- **THEN** `confidence == 0.0` (float, no None) y `reranked_chunks == []`
- _Verificacion pytest:_ `test_reranker_confidence_zero_when_no_hits`
  — reapuntado desde `test_confidence_is_zero_float_when_no_hits`, que citaba la capa equivocada

> **Nota de capa.** El `0.0` es una propiedad del RERANKER, y ahi esta verificada
> (`tests/unit/rag/test_reranker.py`). El use case tiene una propiedad DISTINTA y tambien
> verificada: cuando el grafo devuelve `confidence=None`, lo propaga como `None` y **no** lo
> convierte en `0.0` (`test_query_knowledge_use_case_propagates_none_confidence`). Las dos son
> ciertas; el scenario citaba la del use case para exigir la del reranker.
> El `WHEN` anterior invocaba `uc.execute(..., project_id=...)`, un kwarg que ADR-040 renombro a
> `collection_ids`.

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

---

### Requirement: las-citas-transportan-el-texto-que-vio-el-modelo-y-se-persisten-tal-cual

Cada elemento de `sources` de `QueryResponse` MUST llevar, además de `source_url` y `chunk_index`,
`text: str`: el texto exacto del fragmento que el modelo recibió para generar esa respuesta
(`rag-graph §generator-grounding-estricto-cita-fuentes`). El turno MUST persistir `sources` tal cual
en `conversation_messages.sources` (jsonb existente: sin DDL), y la lectura del turno (detalle de la
conversación, copia compartida) MUST devolverlo idéntico.

MUST NOT agregarse a `sources` ningún identificador interno (`chunk_id`, `source_id`,
`collection_id`) ni metadata de ruta o sensibilidad: `sources` viaja al cliente tal cual
(`conversation-persistence §cada-turno-persiste-la-procedencia-por-carpeta-de-sus-citas`; documento de
requerimientos §7.1).

**Sin backfill.** Los turnos persistidos antes de este cambio MUST quedar sin `text` y leerse sin
modificación: reconstruir el texto por `(source_url, chunk_index)` es ambiguo entre colecciones y la
reingesta cambia el texto, así que mostraría algo que el modelo no vio.

**El acceso no cambia.** El texto vive dentro de `sources` y por lo tanto hereda, sin regla nueva, el
gate retroactivo vigente: un turno oculto para el lector anula `sources` entero en SQL
(`conversation-persistence` D8;
`conversation-sharing-area-level §una-conversacion-compartida-se-revoca-retroactivamente-en-cada-lectura`).
Este requirement no redefine ese gate.

#### Scenario: /query devuelve el texto de cada fragmento citado

- **GIVEN** un grafo que resuelve con `sources=[{"source_url": "a.pdf", "chunk_index": 2, "text": "Do, Mi, Sol"}]`
- **WHEN** se hace `POST /query`
- **THEN** el JSON de la respuesta trae `sources[0].text == "Do, Mi, Sol"` junto a `source_url` y `chunk_index`
- _Verificación pytest:_ `test_post_query_returns_fragment_text_in_sources`

#### Scenario: el turno persistido devuelve el texto tal cual al releer la conversación

- **GIVEN** un `POST /query` cuya respuesta cita un fragmento con texto multilínea y acentuado
- **WHEN** el mismo usuario lee el detalle de la conversación
- **THEN** el turno trae `sources` idéntico al de la respuesta original, `text` incluido
- _Verificación pytest (integración):_ `test_turn_sources_persist_fragment_text_verbatim`

#### Scenario: ni la respuesta ni el turno exponen ids internos en las citas

- **GIVEN** una respuesta cuyas citas provienen de chunks con `chunk_id` y `collection_id` conocidos
- **WHEN** se inspeccionan `QueryResponse.sources` y el `sources` del turno leído
- **THEN** cada cita tiene exactamente las claves `source_url`, `chunk_index` y `text`, y ningún valor es uno de esos ids
- _Verificación pytest (integración):_ `test_persisted_sources_carry_no_internal_ids`

#### Scenario: un turno anterior al cambio se lee sin texto y sin error

- **GIVEN** un turno persistido con `sources=[{"source_url": "a.pdf", "chunk_index": 1}]`
- **WHEN** se lee el detalle de la conversación
- **THEN** el turno trae ese `sources` sin modificar (sin clave `text`) y la lectura responde 200
- _Verificación pytest (integración):_ `test_a_legacy_turn_without_fragment_text_reads_back_unchanged`

#### Scenario: un turno oculto por el gate vigente no expone el texto

- **GIVEN** un turno cuyas citas vienen de una carpeta que el lector ya no puede leer (propio o compartido)
- **WHEN** el lector abre la conversación
- **THEN** el turno es un marcador oculto con `sources` nulo, así que ningún `text` sale de la base
- _Verificación pytest:_ `test_list_turns_sql_nulls_every_content_column_of_a_hidden_turn_in_sql`
  (`tests/unit/test_conversation_repository_port.py:879`) y
  `test_an_own_turn_citing_a_revoked_folder_is_hidden_on_read`,
  `test_shared_conversation_hides_turns_after_recipient_level_change` — tests EXISTENTES, sin cambios
  (la columna `sources` ya se anula entera)
