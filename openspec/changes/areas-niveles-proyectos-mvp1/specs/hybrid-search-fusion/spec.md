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
- _Verificacion pytest:_ `test_retriever_passes_the_same_scope_to_both_searches` — **a crear**.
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
`retriever` degradaría a semantic-only en silencio — el atributo `rag.lexical_degraded` ni se
emitiría, porque sólo se emite cuando la llamada **lanza**.

Por la misma razón, si el mapping de un índice existente no declara ese campo, la creación
idempotente del índice MUST fallar con la remediación explícita en vez de continuar: aplicar el
mapping es un no-op sobre un índice que ya existe, así que un índice viejo no se corrige solo.

#### Scenario: una consulta léxica sin filtro de colección se rechaza y no se ejecuta

- **GIVEN** un adapter de OpenSearch con el cliente mockeado
- **WHEN** se invoca `lexical_search` sin `filters`
- **THEN** lanza, nombrando el campo de colección que falta
- **AND** el cliente **NO** fue consultado
- _Verificacion pytest:_ `test_opensearch_rejects_missing_collection_filter` — **a crear** (unit, RED primero).
- _Por qué la segunda aserción no es decorativa:_ un `raise` que ocurre **después** de la llamada ya
  leyó el índice compartido completo hacia el proceso. Lo que se exige es que la consulta no salga.

#### Scenario: un filtro que trae org_id pero no la colección también se rechaza

- **GIVEN** el mismo adapter
- **WHEN** se invoca `lexical_search` con `filters={"org_id": ...}` únicamente
- **THEN** lanza y no consulta
- _Verificacion pytest:_ `test_opensearch_rejects_filters_without_the_collection_key` — **a crear**.
- _Por qué es su propio escenario:_ es el caso realmente peligroso. Filtrar sólo por `org_id` **se
  ve** como una consulta filtrada; contiene la fuga en el eje de organización y deja abierto el de
  carpeta, que es el eje que este cambio existe para cerrar.

#### Scenario: la clave presente con valor None se rechaza igual que ausente

- **GIVEN** el mismo adapter
- **WHEN** se invoca `lexical_search` con la clave de colección en `None`
- **THEN** lanza y no consulta
- _Verificacion pytest:_ `test_opensearch_rejects_none_collection_filter` — **a crear**.
- _Criterio:_ el mismo que `_resolve_project_id` aplica a `project_id=""` — un valor falsy no es
  "ausente", es **inválido**, y lo que hay que evitar es arrastrarlo a la consulta.

#### Scenario: el conjunto vacío consulta y no matchea nada

- **GIVEN** el mismo adapter
- **WHEN** se invoca `lexical_search` con la clave de colección en `[]`
- **THEN** la consulta **sí** se ejecuta
- **AND** el body contiene la cláusula de conjunto sobre el campo de colección, con la lista vacía
- **AND** el resultado es `[]`
- _Verificacion pytest:_ `test_opensearch_empty_collection_set_queries_and_matches_nothing` — **a crear**

#### Scenario: un valor de conjunto emite terms y un escalar emite term

- **GIVEN** el mismo adapter
- **WHEN** se invoca `lexical_search` con `org_id` escalar y el campo de colección como lista de ids
- **THEN** el body lleva `terms` para la colección y `term` para `org_id`
- **AND** **no** lleva un `term` sobre el campo de colección
- _Verificacion pytest:_ `test_opensearch_emits_terms_for_a_list_valued_filter` y
  `test_opensearch_keeps_term_for_scalar_filters` — **a crear**

#### Scenario: el mapping del índice declara el campo de colección

- **GIVEN** un índice creado por la operación idempotente de creación
- **WHEN** se lee su mapping
- **THEN** el campo de colección existe y es de tipo `keyword`
- _Verificacion pytest:_ `test_index_creates_mapping_with_bm25_text_and_tenant_metadata` — test
  EXISTENTE, **a modificar**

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
- _Verificacion pytest:_ `test_semantic_search_filters_by_collection_set` — **a crear**, reapuntado desde `test_semantic_search_filters_by_project_id`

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
