# Delta: rag-graph

> **Change:** `bm25-filtro-palabras-de-pedido` (ticket Tekiio #55910, continuación de
> `bm25-terminos-de-busqueda`).
> **Causa medida:** el prompt ya pide al LLM que deje afuera "documentación", y el LLM de dev lo
> desobedece de forma no determinística. Tres corridas por pregunta, dentro del pod de dev:
> "documentación de ripio" → `ripio`, `ripio`, `documentación ripio`; "¿Qué documentación tenemos
> del proyecto Ripio?" → `documentación proyecto Ripio` las tres veces; "que info tenes de ripio" →
> `ripio` las tres veces. Con "documentación" en `lexical_query`, los chunks de plantilla que la
> repiten vuelven a ganarle en BM25 a la palabra rara del tema ("ripio").
> **Decisión:** la guarda determinística filtra además una lista fija y corta de palabras de pedido
> y stopwords (`_REQUEST_WORDS`). Revierte en parte la decisión de `bm25-terminos-de-busqueda` de no
> usar una lista fija: el LLM sigue eligiendo los términos y la lista solo puede quitar, nunca
> agregar. El prompt no cambia; el filtro lo complementa.

## MODIFIED Requirements

### Requirement: query-analyzer-extrae-terminos-de-busqueda-validados

El tool `analyze_query` MUST declarar la propiedad opcional
`"search_terms": {"type": "string", "maxLength": 200}`, en el esquema de una primera pregunta y en el
de una repregunta, y el nodo MUST mantener el mismo límite en una constante propia. El
`_SYSTEM_PROMPT` MUST pedir que `search_terms` contenga las palabras de la pregunta que identifican
**QUÉ** se busca (nombres, entidades, productos, temas), sin las palabras que solo expresan el pedido
(por ejemplo "documentación", "info", "información", "tenemos", "hay", "qué tenés de") ni stopwords;
copiadas tal como aparecen en la pregunta, sin sinónimos ni traducciones; y que, si una palabra de
pedido es en realidad el tema ("documentación técnica de la API"), se conserven las que lo
identifican. En una repregunta, las palabras MUST tomarse de la `standalone_question`. MUST NOT
agregarse una segunda llamada al LLM.

La guarda del nodo es **determinística** y es la frontera de corrección de este cambio:

1. `search_terms` MUST usarse solo si es un `str` no blanco de a lo sumo 200 caracteres. Ausente, no
   `str`, blanco o más largo: MUST ignorarse entero y MUST NOT escribirse `lexical_query`.
2. Se tokeniza con `\w+` (después de normalizar a NFC) y se conservan, **en el orden del LLM**, solo
   los tokens que aparecen entre los tokens del **texto que se recupera**: la reescritura cuando se
   aplicó (`retrieval_question` escrita por el nodo), si no la `question` original.
3. La comparación MUST ignorar mayúsculas **y** acentos (casefold + NFKD sin marcas combinantes, de
   los dos lados), pero el token MUST conservarse como lo escribió el LLM.
4. De los tokens que pasaron el paso 2, MUST quitarse los que, con esa misma clave de comparación,
   pertenecen a la lista fija de palabras de pedido y stopwords del nodo (`_REQUEST_WORDS`). La lista
   MUST contener solo palabras de pedido o de relleno, nunca palabras de tema:
   - qué se pide: documentación, documento, documentos, doc, docs, info, información, dato, datos;
   - el caso medido: proyecto, proyectos;
   - posesión y existencia: tenemos, tenés, tienes, tiene, tienen, hay, existe, existen;
   - el verbo del pedido: busco, buscar, necesito, quiero, saber, dame, mostrame, decime;
   - stopwords: qué, cuál, cuáles, sobre, acerca, de, del, la, las, el, los, un, una, y, o, en, con,
     para, por, a, al.

   El chequeo de pertenencia del paso 2 va **antes**: un token ausente del texto cuenta como
   descartado aunque también sea una palabra de pedido.
5. Los repetidos (según esa misma clave de comparación) MUST colapsar al primero.
6. Si sobrevive al menos un token, el nodo MUST escribir `lexical_query = " ".join(sobrevivientes)`;
   si no sobrevive ninguno, MUST NOT escribir `lexical_query`.

La guarda **solo puede quitar** palabras de la consulta léxica, nunca agregar una que no esté en el
texto recuperado. `lexical_query` es SOLO interna al grafo: MUST NOT viajar en ninguna respuesta,
evento ni fila persistida (el use case arma su resultado campo por campo).

**Lo que el usuario puede perder, aceptado:** si el LLM descarta una palabra de contenido real, el
recall de BM25 baja para esa consulta. Y si una palabra de la lista es genuinamente el tema
("documentación técnica de la API"), ahora se quita **siempre** de BM25: lo sostienen las otras
palabras del tema ("técnica API"). La rama semántica no cambia (sigue embebiendo el texto recuperado
completo) y, cuando la guarda no deja nada, BM25 vuelve a buscar ese mismo texto.

#### Scenario: en una primera pregunta los términos pasan a lexical_query

- **GIVEN** `question = "documentación de ripio"` y un `generate_tool` que devuelve `search_terms = "ripio"`
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "ripio"`
- _Verificacion pytest:_ `test_search_terms_become_the_lexical_query_on_a_first_turn`

#### Scenario: orden del LLM y sin repetidos

- **GIVEN** `question = "¿Qué info tenés del contrato de Ripio con Acme?"` y `search_terms = "Ripio Acme ripio contrato RIPIO"`
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "Ripio Acme contrato"`
- _Verificacion pytest:_ `test_search_terms_keep_the_llm_order_and_drop_repeats`

#### Scenario: una palabra que no está en la pregunta se descarta

- **GIVEN** `question = "documentación de ripio"` y `search_terms = "ripio wallet"`
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "ripio"`
- _Verificacion pytest (mutación: saltear el chequeo de pertenencia):_ `test_search_terms_drop_a_word_absent_from_the_question`

#### Scenario: la comparación ignora mayúsculas y acentos pero conserva la grafía del LLM

- **GIVEN** `question = "documentacion tecnica de la api"` y `search_terms = "Técnica API"`
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "Técnica API"` (el ejemplo usa una palabra que no es de pedido: "Documentación" ahora se filtra)
- _Verificacion pytest (mutación: comparar sin quitar acentos):_ `test_search_terms_match_ignoring_case_and_accents_but_keep_the_llm_spelling`

#### Scenario: las palabras de pedido no llegan a lexical_query

- **GIVEN** `question = "¿Qué documentación tenemos del proyecto Ripio?"` y `search_terms = "documentación proyecto Ripio"` (la respuesta medida del LLM de dev, tres de tres)
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "Ripio"`
- _Verificacion pytest (mutación: saltear el chequeo de la lista):_ `test_request_words_are_filtered_out_of_the_lexical_query`

#### Scenario: el filtro de palabras de pedido ignora mayúsculas y acentos

- **GIVEN** `question = "DOCUMENTACION DE RIPIO"` y `search_terms = "DOCUMENTACION RIPIO"`
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "RIPIO"`
- _Verificacion pytest (mutación: comparar con la lista sin la clave de comparación):_ `test_request_words_are_filtered_ignoring_case_and_accents`

#### Scenario: si solo hay palabras de pedido no se escribe lexical_query

- **GIVEN** `question = "¿Qué documentación tenemos del proyecto Ripio?"` y `search_terms = "documentación tenemos proyecto"`
- **WHEN** corre el nodo
- **THEN** el resultado es exactamente `{"intent": "query", "filters": {}}`: BM25 vuelve a buscar el texto recuperado completo
- _Verificacion pytest (mutación: saltear el chequeo de la lista):_ `test_only_request_words_write_no_lexical_query`

#### Scenario: si no sobrevive ningún término no se escribe lexical_query

- **GIVEN** `question = "documentación de ripio"` y `search_terms = "wallet cripto"`
- **WHEN** corre el nodo
- **THEN** el resultado es exactamente `{"intent": "query", "filters": {}}`
- _Verificacion pytest (mutación: escribir `""` cuando no sobrevive nada):_ `test_search_terms_with_no_surviving_word_write_no_lexical_query`

#### Scenario: un valor inválido se ignora entero

- **GIVEN** `search_terms` vacío, blanco, de 201 caracteres, un `int` o una lista
- **WHEN** corre el nodo
- **THEN** el resultado es exactamente `{"intent": "query", "filters": {}}`; y con exactamente 200 caracteres se acepta
- _Verificacion pytest (mutación: `>` → `>=` en el límite):_ `test_invalid_search_terms_write_no_lexical_query`, `test_search_terms_at_exactly_the_limit_are_accepted`

#### Scenario: sin search_terms no se escribe lexical_query

- **GIVEN** un `generate_tool` que no devuelve `search_terms`
- **WHEN** corre el nodo
- **THEN** `"lexical_query" not in result`
- _Verificacion pytest:_ `test_absent_search_terms_write_no_lexical_query`

#### Scenario: en una repregunta los términos se validan contra la reescritura

- **GIVEN** `question = "¿y el anexo B?"`, `standalone_question = "anexo del contrato de Ripio"` y `search_terms = "B Ripio anexo"`
- **WHEN** corre el nodo
- **THEN** `result["lexical_query"] == "Ripio anexo"`: "B" (solo en la pregunta tipeada) se descarta y "Ripio" (solo en la reescritura) se conserva
- **AND** con una reescritura en blanco (no aplicada) los términos se validan contra la pregunta: `search_terms = "Ripio anexo B"` da `"anexo B"`
- _Verificacion pytest (mutación: validar contra `question`):_ `test_follow_up_search_terms_are_checked_against_the_rewrite`, `test_follow_up_search_terms_use_the_question_when_no_rewrite_applies`

#### Scenario: los dos tools declaran search_terms opcional y acotado, y el prompt lo pide

- **GIVEN** el tool de primera pregunta y el de repregunta
- **WHEN** se inspeccionan sus esquemas y los dos system prompts
- **THEN** los dos declaran `search_terms` como `{"type": "string", "maxLength": 200}` con `required == ["intent"]`, y los prompts contienen la instrucción (y, solo el de repregunta, la de tomar los términos de `standalone_question`)
- _Verificacion pytest:_ `test_both_analyze_query_tools_carry_an_optional_bounded_search_terms`, `test_query_analyzer_prompt_asks_for_search_terms_without_request_words`

#### Scenario: en una repregunta los términos llegan a BM25 a través del grafo

- **GIVEN** `followup=True`, una reescritura y `search_terms = "segundo paso alta Ripio"` ("Ripio" no está en la reescritura)
- **WHEN** `await graph.ainvoke(state)`
- **THEN** `embed` recibe la reescritura completa y `lexical_search` recibe `"segundo paso alta"`
- _Verificacion pytest:_ `test_search_terms_reach_lexical_search_on_a_follow_up` (`tests/unit/rag/test_build_graph.py`)
