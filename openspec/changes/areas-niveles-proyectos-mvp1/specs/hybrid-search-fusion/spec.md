# Delta: hybrid-search-fusion

> **Cambio:** `areas-niveles-proyectos-mvp1`.
> **Delta obligatorio y verificado.** `openspec/specs/hybrid-search-fusion/spec.md` exige en `:74-77`
> que los filtros lleven `project_id` y que a `lexical_search` se le pase
> `filters={"org_id": ..., "project_id": ...}`, y en `:109` que `filters` **NO contenga claves
> adicionales**. `:317` repite el MUST. El docstring del código lo refuerza:
> `rag/nodes/retriever.py:7` declara *"Filters for lexical search contain EXACTLY {org_id,
> project_id} (no extras)"*, y `:80-83` lo implementa. Ese invariante deja de valer: el filtro
> léxico pasa a llevar el **conjunto de colecciones** autorizadas.
>
> **El supuesto quedó RESUELTO, y este delta lo tenía al revés** (PR3, unidad 3.6). Se escribió
> asumiendo *"un conjunto de colecciones **y** un conjunto de sensibilidades"* y que *"los chunks
> indexados llevan su sensibilidad"*. `sdd-design` D1/D2 decidió que la sensibilidad es una
> propiedad de `collections`, así que **el par colapsa en un solo conjunto** y el documento
> indexado **NO** gana un campo de sensibilidad. Lo normativo sigue siendo la propiedad de cada
> escenario, tal como este párrafo cedía.
>
> **Y hay una guarda que este delta no pedía y que es la mitad crítica.** OpenSearch **no tiene
> RLS**: en la rama semántica un filtro perdido lo sigue conteniendo la policy de Postgres, acá no
> lo contiene nada, porque `mobeats-kb-chunks` es un índice **compartido** por todos los tenants.
> Por eso `lexical_search` MUST **rechazar** una llamada sin filtro de colección en vez de
> ejecutarla — el precedente textual ya vive en ese mismo archivo, en `count()`
> (*"contar sin filtros recorre el índice completo, que es multi-tenant"*).

## MODIFIED Requirements

### Requirement: retriever-embeddea-query-y-lanza-busquedas-en-paralelo

El nodo `retriever` MUST leer `state["question"]` y llamar `await embedding_port.embed(question)`
para obtener el vector de la query. Con ese vector, MUST invocar `RetrievalPort.semantic_search`
y `SearchPort.lexical_search` EN PARALELO mediante `asyncio.gather` — MUST NOT secuenciar
las dos llamadas (RED si se hace `await sem(); await lex()` en lugar de `gather`).

Los filtros de ambas llamadas MUST expresar el **mismo** scope: el `org_id` (de `state["org_id"]`),
el **conjunto de colecciones** autorizadas. Para `semantic_search`, el `org_id` viaja implicito via
el GUC seteado por el router y el conjunto de colecciones MUST pasarse explicitamente como
argumento. Para `lexical_search`, MUST pasarse un `filters` que contenga `org_id` y el conjunto de
colecciones, y **ninguna clave adicional no documentada**.

**Las dos ramas MUST recibir el MISMO conjunto, leído UNA sola vez.** No "conjuntos equivalentes":
el mismo valor, resuelto en un solo lugar del nodo y entregado a las dos ramas. Leerlo dos veces
produce el mismo resultado hoy y deja dos lugares que hay que cambiar juntos mañana — y la rama que
alguien olvida es la léxica, que falla **sin lanzar**. Si divergen, la léxica devuelve material que
la semántica excluyó, con la mitad semántica perfectamente correcta al lado para que parezca
cubierto.

El nodo MUST retornar un dict con `{"semantic_hits": list[RetrievedChunk], "lexical_hits": list[dict]}`
que actualiza `RAGState` parcialmente (patron LangGraph). MUST NOT retornar el estado
completo; solo los campos que modifica.

El nodo MUST vivir en `rag/nodes/retriever.py` y MUST NOT importar ningun modulo de
`mobeats_kb.infrastructure` (frontera de capas: `rag` > `application` > `ports`; infra
queda fuera). La funcion de fabrica `make_retriever(embedding, retrieval, search)` MUST
retornar una corrutina `async def retriever(state: RAGState) -> dict` que captura los
ports por closure.
(Previously: los filtros eran `{org_id, project_id}` escalares, y el invariante documentado era
que `filters` contenía EXACTAMENTE esas dos claves. La primera redacción de este delta pedía además
un conjunto de sensibilidades; ese eje no existe como parámetro — ver D1.)

#### Scenario: retriever embeddea la query y lanza ambas busquedas en paralelo

- **GIVEN** `EmbeddingPort` mockeado que retorna un vector fake de 1024 floats
- **AND** `RetrievalPort` mockeado que retorna una lista vacia de `RetrievedChunk`
- **AND** `SearchPort` mockeado que retorna una lista vacia de dicts
- **AND** `state` con `question="como configurar autenticacion"`, `org_id="org-a"`, `top_k=5`, y un scope de `[col-1]`
- **WHEN** `await retriever_node(state)`
- **THEN** `embedding_port.embed` fue llamado exactamente una vez con `"como configurar autenticacion"`
- **AND** `retrieval_port.semantic_search` fue llamado exactamente una vez con el vector retornado y ese scope
- **AND** `search_port.lexical_search` fue llamado exactamente una vez con `filters` conteniendo `org_id="org-a"` y el conjunto `[col-1]`
- **AND** el resultado contiene las claves `"semantic_hits"` y `"lexical_hits"`
- _Verificacion pytest:_ `test_retriever_calls_both_searches_in_parallel` — test EXISTENTE, **a modificar**

#### Scenario: retriever pasa el mismo scope a las dos busquedas

- **GIVEN** `state` con `org_id="org-b"`, `top_k=10` y scope `[col-2, col-3, col-4]`
- **AND** mocks para los tres ports
- **WHEN** `await retriever_node(state)`
- **THEN** `retrieval_port.semantic_search` recibe ese mismo conjunto y `top_k=10`
- **AND** `search_port.lexical_search` recibe un `filters` con `org_id="org-b"` y ese mismo conjunto
- **AND** el conjunto que recibió la rama semántica es **igual** al que recibió la léxica, comparados
  entre sí y no cada uno contra un literal del test
- **AND** `filters` NO contiene claves adicionales no documentadas
- _Verificacion pytest:_ `test_retriever_passes_the_same_scope_to_both_searches` (`tests/unit/rag/test_retriever_node.py:193`) — test EXISTENTE.
- _Por qué el scope tiene MÁS DE UN elemento y por qué las ramas se comparan entre sí:_ con un
  conjunto de un elemento, un código que leyera el scope de dos lugares distintos pasaría igual,
  porque los dos lugares coinciden. La comparación cruzada con varios elementos es lo único que ve
  la divergencia. `test_retriever_passes_multitenant_filters_to_both_searches` se conserva
  **además** de este: verifica cada rama contra el valor esperado, que es una propiedad distinta.

#### Scenario: retriever retorna solo los campos que modifica (actualizacion parcial)

- **GIVEN** un `state` completo con campos preexistentes (`intent`, `answer`, etc.)
- **WHEN** `await retriever_node(state)`
- **THEN** el dict retornado contiene SOLO las claves `"semantic_hits"` y `"lexical_hits"`
- **AND** NOT contiene ni sobreescribe `"intent"`, `"answer"`, `"confidence"` ni otros campos previos
- _Verificacion pytest:_ `test_retriever_returns_partial_state_update` — test EXISTENTE, sin cambios

#### Scenario: nodo retriever no importa infrastructure (frontera de capas)

- **GIVEN** el modulo `mobeats_kb.rag.nodes.retriever`
- **WHEN** se ejecuta `uv run lint-imports`
- **THEN** exit code 0 — ningun import de `mobeats_kb.infrastructure` aparece en `rag/nodes/retriever.py`
- _Verificacion pytest:_ `test_lint_imports_retriever_does_not_import_infrastructure` — test EXISTENTE, sin cambios

---

### Requirement: aislamiento-multitenant-en-retrieval-hibrido

Ambas busquedas (semantica y lexical) MUST filtrar por `org_id` y por el conjunto de colecciones
autorizadas. Ningun chunk de un tenant diferente ni de una colección fuera del scope MUST aparecer
en `semantic_hits` ni en `lexical_hits` del nodo `retriever`. Este requisito protege contra fugas
entre organizaciones **y** contra la fuga de clasificación dentro de una misma organización: la
sensibilidad de un chunk **es** la de su colección, así que excluir la colección excluye la
clasificación.

Para la busqueda semantica (pgvector): el RLS `tenant_isolation_chunks` filtra por `org_id`
via el GUC `app.current_org_id` (seteado por el router antes de invocar el grafo); la colección se
filtra explicitamente en la query SQL. El nodo `retriever` MUST NOT asumir que el filtro de org
esta implicito sin verificar.

Para la busqueda lexical (OpenSearch): el nodo `retriever` MUST pasar el `org_id` y el conjunto de
colecciones a `lexical_search`, y el adapter MUST incorporarlos como cláusulas `bool.filter` del
query DSL, usando `terms` para los valores de conjunto y `term` para los escalares.

**La distinción `terms`/`term` MUST hacerse por TIPO DE VALOR, no por nombre de campo.** Keyed por
nombre, cada campo de conjunto que se agregue después tiene que acordarse de la regla. Y el clause
equivocado no es un error de sintaxis: `term` con un array matchea los documentos cuyo valor **sea
ese array**, o sea ninguno — fail-closed y mudo.
(Previously: el MUST era filtrar por `org_id` y `project_id`, sin eje de conjunto. La primera
redacción de este delta agregaba un conjunto de sensibilidades; ver D1.)

---

### Requirement: la-rama-lexica-rechaza-una-consulta-sin-filtro-de-coleccion

> **ADDED por PR3, unidad 3.2.** Ninguna redacción anterior de este delta lo pedía, y es la mitad
> que se olvida.

`lexical_search` MUST **rechazar** —lanzar, y MUST NOT ejecutar la consulta— cuando el `filters`
recibido está ausente, no contiene la clave del campo de colección, o la contiene con valor `None`.

La razón es una asimetría, no una preferencia: la rama semántica corre bajo RLS, así que un filtro
perdido allá sigue contenido dentro de la organización. **OpenSearch no tiene RLS** y el índice es
compartido por todos los tenants, así que una consulta sin filtro devuelve documentos de otras
organizaciones. Un mecanismo que cubre la mitad es **peor que ninguno**, porque parece cubierto.

**Un conjunto VACÍO MUST aceptarse** y MUST producir 0 resultados. *"No se pudo resolver un
alcance"* y *"el alcance resuelto es vacío"* son hechos distintos y MUST NOT colapsarse: colapsarlos
es exactamente el defecto que se cierra, porque si la cláusula "desaparece" cuando el conjunto es
vacío la búsqueda devuelve el índice entero.

La cláusula de colección MUST estar presente en el body **también** con el conjunto vacío.

El nombre del campo indexado MUST fijarse en **una** constante compartida entre el mapping, el
documento que escribe la ingesta y la consulta. Dos ortografías no lanzan: un `terms` sobre un campo
que el mapping no declara matchea **nada**, así que la rama léxica devolvería 0 hits y el
`retriever` degradaría a semantic-only en silencio — el atributo `rag.lexical_degraded` no se
emitiría, porque el `retriever` sólo lo pone cuando la llamada **lanza**.

Por la misma razón, si el mapping de un índice existente no declara ese campo, la creación
idempotente del índice MUST fallar con la remediación explícita en vez de continuar: aplicar el
mapping es un no-op sobre un índice que ya existe, así que un índice viejo no se corrige solo.

**Y el camino de escritura NO alcanza.** *(ADDED por la corrección del CRITICAL de R4: la redacción
anterior de este párrafo cerraba sólo la mitad de escritura y daba el problema por resuelto.)* La
creación idempotente del índice sólo corre en la ingesta, y la ingesta sólo corre cuando alguien
sube un documento. Un despliegue que actualiza y después únicamente responde consultas **nunca
ejecuta ese guard**, así que puede servir respuestas degradadas indefinidamente. Por eso
`lexical_search` MUST desambiguar **su propio resultado vacío**: cuando devuelve 0 hits y el
conjunto de colecciones pedido **no** era vacío, MUST verificar que el mapping declara el campo y
MUST lanzar —nombrando la remediación— si no lo declara.

Esa verificación MUST NOT ser la creación idempotente del índice. La creación **crea**, y en un
camino de lectura eso deja que una consulta de usuario haga nacer el índice compartido y contamine
la caché que el camino de escritura consulta para decidir si todavía tiene que crear algo. La
verificación MUST limitarse a **leer** el mapping.

Un conjunto de colecciones **vacío** MUST quedar excluido de esa verificación: su cero ya está
explicado por construcción, y lanzar ahí convertiría un resultado legítimo de autorización
fail-closed en un error de infraestructura.

**`rag.lexical_hits_count = 0` MUST NOT seguir colapsando causas distintas.** Hoy vale para tres
hechos que exigen acciones opuestas —el índice no puede responder, BM25 no encontró nada, y el
sujeto no tiene ninguna carpeta habilitada—, así que el span `rag.retriever` MUST emitir
`rag.lexical_degraded_reason` (la familia del fallo, para distinguir "no se arregla reintentando"
de "esperá y reintentá") y `rag.collection_scope_size`. La degradación por índice viejo MUST además
loguearse en nivel **ERROR**: OTel viene apagado por default en dev y en el chart, así que los
atributos del span son un no-op ahí y el log es la única señal que llega a un operador.

El procedimiento de remediación MUST existir como artefacto operativo —
`docs/setup/opensearch-index-mapping-drift-runbook.md`. Un paso operativo obligatorio sin artefacto
es un paso que no está.

#### Scenario: una consulta léxica sin filtro de colección se rechaza y no se ejecuta

- **GIVEN** un adapter de OpenSearch con el cliente mockeado
- **WHEN** se invoca `lexical_search` sin `filters`
- **THEN** lanza, nombrando el campo de colección que falta
- **AND** el cliente **NO** fue consultado
- _Verificacion pytest:_ `test_opensearch_rejects_missing_collection_filter` (`tests/unit/adapters/test_opensearch_collection_filter.py:80`) — test EXISTENTE (unit).
- _Por qué la segunda aserción no es decorativa:_ un `raise` que ocurre **después** de la llamada ya
  leyó el índice compartido completo hacia el proceso. Lo que se exige es que la consulta no salga.

#### Scenario: un filtro que trae org_id pero no la colección también se rechaza

- **GIVEN** el mismo adapter
- **WHEN** se invoca `lexical_search` con `filters={"org_id": ...}` únicamente
- **THEN** lanza y no consulta
- _Verificacion pytest:_ `test_opensearch_rejects_filters_without_the_collection_key` (`tests/unit/adapters/test_opensearch_collection_filter.py:96`) — test EXISTENTE.
- _Por qué es su propio escenario:_ es el caso realmente peligroso. Filtrar sólo por `org_id` **se
  ve** como una consulta filtrada; contiene la fuga en el eje de organización y deja abierto el de
  carpeta, que es el eje que este cambio existe para cerrar.

#### Scenario: la clave presente con valor None se rechaza igual que ausente

- **GIVEN** el mismo adapter
- **WHEN** se invoca `lexical_search` con la clave de colección en `None`
- **THEN** lanza y no consulta
- _Verificacion pytest:_ `test_opensearch_rejects_none_collection_filter` (`tests/unit/adapters/test_opensearch_collection_filter.py:113`) — test EXISTENTE.
- _Criterio:_ el mismo que `_resolve_project_id` aplica a `project_id=""` — un valor falsy no es
  "ausente", es **inválido**, y lo que hay que evitar es arrastrarlo a la consulta.

#### Scenario: el conjunto vacío consulta y no matchea nada

- **GIVEN** el mismo adapter
- **WHEN** se invoca `lexical_search` con la clave de colección en `[]`
- **THEN** la consulta **sí** se ejecuta
- **AND** el body contiene la cláusula de conjunto sobre el campo de colección, con la lista vacía
- **AND** el resultado es `[]`
- _Verificacion pytest:_ `test_opensearch_empty_collection_set_queries_and_matches_nothing` (`tests/unit/adapters/test_opensearch_collection_filter.py:138`) — test EXISTENTE

#### Scenario: un valor de conjunto emite terms y un escalar emite term

- **GIVEN** el mismo adapter
- **WHEN** se invoca `lexical_search` con `org_id` escalar y el campo de colección como lista de ids
- **THEN** el body lleva `terms` para la colección y `term` para `org_id`
- **AND** **no** lleva un `term` sobre el campo de colección
- _Verificacion pytest:_ `test_opensearch_emits_terms_for_a_list_valued_filter` (`tests/unit/adapters/test_opensearch_collection_filter.py:170`) y
  `test_opensearch_keeps_term_for_scalar_filters` (`tests/unit/adapters/test_opensearch_collection_filter.py:194`) — tests EXISTENTES

#### Scenario: el mapping del índice declara el campo de colección

- **GIVEN** un índice creado por la operación idempotente de creación
- **WHEN** se lee su mapping
- **THEN** el campo de colección existe y es de tipo `keyword`
- _Verificacion pytest:_ `test_index_creates_mapping_with_bm25_text_and_tenant_metadata` — test
  EXISTENTE, **a modificar**

#### Scenario: un terms sobre un campo no mapeado devuelve cero hits SIN excepción

- **GIVEN** un cluster real con un índice creado con el mapping anterior al rename
- **AND** un documento indexado en él
- **WHEN** se ejecuta la consulta con la cláusula de conjunto sobre el campo de colección
- **THEN** la respuesta es exitosa y trae **cero** hits
- **AND** un control con la cláusula sobre el campo VIEJO **sí** encuentra el documento
- _Verificacion pytest:_ `test_a_terms_clause_on_an_unmapped_field_matches_nothing_without_raising`
  (`tests/integration/test_opensearch_adapter.py:407`) — test EXISTENTE (integration).
- _Por qué el control no es decorativo:_ sin él el escenario pasa sobre un índice vacío y no prueba
  nada. Y este escenario asevera el **defecto**, no el arreglo: todo lo demás descansa en que
  OpenSearch conteste 200-con-cero en vez de un error, así que se mide en vez de suponerse. Si
  alguna versión futura empezara a fallar ahí, el `except` que ya existía bastaría y este
  requirement sobraría.

#### Scenario: una consulta léxica contra un índice viejo lanza en vez de contestar vacío

- **GIVEN** el mismo índice, sin haber llamado nunca a la creación idempotente
- **WHEN** se invoca `lexical_search` con un conjunto de colecciones NO vacío
- **THEN** lanza, y el mensaje nombra la remediación
- _Verificacion pytest:_
  `test_lexical_search_on_a_pre_rename_index_raises_instead_of_answering_empty`
  (`tests/integration/test_opensearch_adapter.py:484`) — test EXISTENTE (integration), y
  `test_zero_hits_on_an_unmapped_collection_field_raises_instead_of_looking_empty`
  (`tests/unit/adapters/test_opensearch_stale_index_detection.py:122`) — test EXISTENTE (unit).
- _Por qué la variante unit importa aparte:_ su cliente mockeado **no lanza** — devuelve la
  respuesta vacía tal cual. Un test que hiciera lanzar al cliente estaría ejercitando el camino que
  ya funcionaba.

#### Scenario: cero hits con el mapping sano sigue siendo un resultado vacío normal

- **GIVEN** un índice cuyo mapping declara el campo de colección
- **WHEN** una consulta léxica no matchea ningún documento
- **THEN** devuelve `[]` sin lanzar
- _Verificacion pytest:_ `test_zero_hits_with_a_healthy_mapping_returns_empty_without_raising` (`tests/unit/adapters/test_opensearch_stale_index_detection.py:147`) y
  `test_lexical_search_on_a_current_index_still_answers_empty_quietly` (`tests/integration/test_opensearch_adapter.py:530`) — tests EXISTENTES.
- _Por qué es su propio escenario:_ es el control que impide que el arreglo se coma el caso común.
  Sin él, convertir todo resultado vacío en error pasaría los otros escenarios.

#### Scenario: la verificación no corre cuando el resultado trae hits ni cuando el scope es vacío

- **GIVEN** el adapter con el cliente mockeado
- **WHEN** la consulta devuelve al menos un hit, o el conjunto de colecciones pedido es vacío
- **THEN** el mapping **NO** se consulta
- **AND** la creación del índice **NO** se invoca en ningún caso del camino de lectura
- _Verificacion pytest:_ `test_a_result_with_hits_never_costs_a_mapping_round_trip` (`tests/unit/adapters/test_opensearch_stale_index_detection.py:166`),
  `test_an_empty_collection_scope_is_not_ambiguous_so_it_is_not_checked` (`tests/unit/adapters/test_opensearch_stale_index_detection.py:182`) y
  `test_the_read_path_never_creates_the_index` (`tests/unit/adapters/test_opensearch_stale_index_detection.py:201`) — tests EXISTENTES.
- _Criterio:_ un hit **prueba** el mapping (no puede volver si la cláusula no matcheó), así que el
  cero es el único resultado ambiguo y el único que amerita un viaje extra.

#### Scenario: la traza distingue "el índice no puede responder" de "BM25 no encontró nada"

- **GIVEN** el nodo `retriever` con el exportador de spans de test
- **WHEN** la rama léxica falla por índice viejo
- **THEN** el span lleva `rag.lexical_degraded = true` y `rag.lexical_degraded_reason` con la
  familia del fallo
- **AND** cuando la rama léxica simplemente no encuentra nada, el span **no** lleva ninguno de esos
  dos atributos y `rag.lexical_hits_count` es 0 igual
- _Verificacion pytest:_ `test_retriever_names_the_cause_when_the_lexical_branch_degrades` (`tests/unit/observability/test_rag_node_spans.py:191`) y
  `test_retriever_reports_no_degradation_when_bm25_simply_found_nothing` (`tests/unit/observability/test_rag_node_spans.py:229`) — tests EXISTENTES.
- _Por qué son un par:_ lo que se verifica es la DIFERENCIA. Cualquiera de los dos por separado
  pasa con un atributo puesto siempre o nunca.

#### Scenario: la traza publica el tamaño del scope de colecciones

- **GIVEN** el mismo nodo y un sujeto sin ninguna carpeta habilitada
- **WHEN** corre el retriever
- **THEN** el span lleva `rag.collection_scope_size = 0`
- _Verificacion pytest:_ `test_retriever_publishes_the_collection_scope_size` (`tests/unit/observability/test_rag_node_spans.py:261`) — test EXISTENTE.
- _Criterio:_ es la tercera causa de un conteo léxico en 0, y es la única que no es ni un fallo ni
  una ausencia de match — es un resultado de autorización.

#### Scenario: org A no ve chunks de org B en la busqueda semantica (integration RLS)

- **GIVEN** Postgres+pgvector con testcontainer
- **AND** dos organizaciones: `org-a` y `org-b`, cada una con una colección y 3 chunks embeddeados
- **AND** `set_tenant_guc(conn, org_id="org-a")` ejecutado antes de la query
- **WHEN** se invoca `semantic_search` con el scope de `org-a`
- **THEN** todos los `RetrievedChunk` retornados tienen `chunk_id` perteneciente a `org-a`
- **AND** ningun chunk de `org-b` aparece en el resultado
- _Verificacion pytest:_ `test_rls_isolates_org_a_from_org_b` — test EXISTENTE, **a modificar**.
  (Corregido en PR3 unidad 3.6: este escenario citaba
  `test_semantic_search_rls_org_a_cannot_see_org_b_chunks`, que **no existe en el codigo** — el
  test real vive en `test_pgvector_retrieval.py:468` con el otro nombre. Era un MUST colgado
  preexistente, y lo encontro el grep de cada nombre de test citado contra el codigo, no una
  revision.)

#### Scenario: el filtro de colección excluye chunks de otra colección del mismo org

- **GIVEN** `org-a` con dos colecciones: `col-1` (2 chunks) y `col-2` (2 chunks)
- **AND** GUC seteado para `org-a`
- **WHEN** se invoca `semantic_search` con el scope `[col-1]`
- **THEN** solo se retornan chunks de `col-1`
- **AND** los chunks de `col-2` no aparecen
- _Verificacion pytest:_ `test_semantic_search_filters_by_collection_set` (`tests/integration/test_pgvector_retrieval.py:589`) — test EXISTENTE, reapuntado desde `test_semantic_search_filters_by_project_id`

#### Scenario: la rama léxica aplica el mismo eje de carpeta que la semántica

> **REESCRITO (PR3, unidad 3.6).** La redacción anterior pedía *"chunks indexados de `col-1` en
> sensibilidades `P`, `R` y `C`"* y un scope `{colecciones: [col-1], sensibilidades: [P]}`. Es
> **inconstruible**: `col-1` tiene exactamente UNA sensibilidad, y el documento indexado no lleva
> un campo de sensibilidad (D1). El test `test_lexical_search_applies_sensitivity_filter` **no se
> crea**; se retira nombrado, no en silencio. Lo que sí se exige —y es la misma protección— es que
> la rama léxica reciba y aplique el mismo **conjunto de colecciones**, más el rechazo del
> requirement de arriba.

- **GIVEN** OpenSearch con chunks indexados de las 3 colecciones de un área (una `P`, una `R`, una `C`)
- **AND** un scope que contiene **solo** la colección `P`
- **WHEN** se ejecuta `lexical_search` con los filtros que el nodo construye
- **THEN** ningun hit devuelto pertenece a las colecciones `R` ni `C`
- _Verificacion pytest:_ cubierto por `test_opensearch_emits_terms_for_a_list_valued_filter` (la
  forma del clause) más `test_retriever_passes_the_same_scope_to_both_searches` (que la rama léxica
  recibe el mismo conjunto que la semántica). Un test de integración que siembre las 3 colecciones
  en OpenSearch queda **pendiente con destino**: no agrega una propiedad que estos dos no cubran ya,
  y sin él la rama léxica no es un bypass.

#### Scenario: chunks con embedding NULL quedan excluidos de la busqueda semantica

- **GIVEN** Postgres+pgvector con testcontainer
- **AND** `org-a` con 2 chunks embeddeados y 1 chunk con `embedding = NULL` (pre-B4)
- **AND** GUC seteado para `org-a`
- **WHEN** se invoca `semantic_search` con el scope que cubre esos chunks
- **THEN** retorna a lo sumo 2 chunks (los embeddeados)
- **AND** el chunk con `embedding = NULL` NOT aparece en el resultado
- _Verificacion pytest:_ `test_semantic_search_excludes_null_embedding_chunks` — test EXISTENTE, **a modificar**
