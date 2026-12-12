# Delta: client-document-inventory (capability nueva)

> **Change:** `inventario-documentos-por-cliente` (OpenProject Tekiio #55909).
> Carril **Grande**. Trazabilidad PRD: §5.2 (`query_analyzer` clasifica intención y extrae filtros),
> §3 (RBAC). Diseño: D1–D4, D13–D15 y "Contrato de respuesta".
> Decisiones de producto normativas (no se reabren): 1 (una pregunta por la documentación de un
> cliente nombrado es inventario), 3 (nombre con enlace, agrupado por cliente, tope 10 + "y N más"),
> 4 (durante el backfill se responde con lo disponible más una aclaración).

## Purpose

Responder de forma **determinística** "¿qué documentos de clientes hay?" —en general o de un cliente
nombrado— con un listado agrupado por cliente, calculado por SQL sobre las fuentes que el turno está
autorizado a ver, en lugar de una búsqueda semántica top-k.

## ADDED Requirements

### Requirement: el-inventario-solo-ve-fuentes-vivas-del-alcance-autorizado-del-turno

El nodo `client_inventory` MUST leer, bajo la RLS de la org y en la conexión de T1 con el GUC armado,
**solo** fuentes con `deleted_at IS NULL` cuyo `collection_id` está en `state["collection_ids"]` (el
alcance resuelto del turno, que en una repregunta ya pasó por la re-autorización del alcance
persistido). Todo nombre de cliente que la respuesta muestre MUST provenir de un cliente con al menos
un vínculo a una fuente que cumpla esa condición. Ninguna otra consulta del nodo MUST ampliar ese
conjunto.

#### Scenario: un cliente que solo existe en una colección no autorizada no se nombra

- **GIVEN** una org con la colección A (documentos de "Ripio") y B (solo "Acme Corp S.A."), y un usuario con acceso solo a A
- **WHEN** pregunta "¿Qué documentos de clientes tenés disponibles?" por `/query` y por `/query/stream`
- **THEN** la respuesta lista Ripio y no contiene "Acme" en ninguna forma
- _Verificación pytest (integración, frontera de seguridad, mutación obligatoria del filtro de alcance):_ `test_inventory_never_names_a_client_outside_the_authorized_scope` — **a crear**

#### Scenario: el alcance seleccionado acota aunque el usuario tenga más permisos

- **GIVEN** un usuario con A y B que selecciona solo A
- **WHEN** pide el inventario
- **THEN** la respuesta no contiene "Acme"
- _Verificación pytest (integración):_ `test_inventory_respects_the_selected_scope` — **a crear**

#### Scenario: una repregunta tras revocar el acceso ya no nombra al cliente

- **GIVEN** una conversación con alcance A+B, y luego se revoca B al usuario
- **WHEN** repregunta por el inventario
- **THEN** la respuesta no contiene "Acme"
- _Verificación pytest (integración):_ `test_inventory_followup_after_revocation_drops_the_client` — **a crear**

#### Scenario: otra org con el mismo cliente nunca aparece

- **GIVEN** la org 2 con documentos de "Ripio" que la org 1 no tiene
- **WHEN** un usuario de la org 1 pide el inventario
- **THEN** ningún documento de la org 2 aparece
- _Verificación pytest (integración, como rol `mobeats_app`):_ `test_inventory_is_isolated_by_org_rls` — **a crear**

#### Scenario: una fuente borrada no se lista

- **GIVEN** una fuente vinculada a Ripio y luego borrada (soft-delete)
- **WHEN** se pide el inventario
- **THEN** esa fuente no aparece, y si era el único documento de Ripio, Ripio tampoco
- _Verificación pytest (integración):_ `test_inventory_excludes_soft_deleted_sources` — **a crear**

#### Scenario: el nodo recibe exactamente las colecciones del turno

- **GIVEN** un reader falso que registra sus argumentos y un state con `collection_ids = ("c1","c2")`
- **WHEN** corre el nodo
- **THEN** el reader recibió exactamente `("c1","c2")`
- _Verificación pytest (unit):_ `test_client_inventory_node_reads_exactly_the_turn_collections` — **a crear**

### Requirement: formato-deterministico-del-inventario

La respuesta MUST ser markdown determinístico en `answer`, en voseo:

```
Estos son los documentos de clientes en las áreas a las que tenés acceso:

**<canónico>** (<total de documentos del cliente>)
- [<nombre del documento>](#kb-source/<source_id>)
- … (a lo sumo 10)
- y <N> más
```

- Clientes ordenados por nombre canónico normalizado, luego canónico, luego id; documentos por
  `casefold(nombre)`, luego `source_id`.
- A lo sumo **10** documentos por cliente; si hay más, una última línea "y N más" con el resto.
- Un documento vinculado a varios clientes aparece bajo cada uno.
- Cada documento listado MUST llevar el token `#kb-source/<source_id>` (`source-download`).
- Nombres de cliente y de documento MUST escaparse para markdown (`` \ * _ [ ] ( ) < > # | ! `` y backtick).
- Mismas entradas MUST producir la misma salida byte a byte en corridas repetidas.

#### Scenario: tope de 10 por cliente y "y N más"

- **GIVEN** 12 documentos de López Hermanos en el alcance
- **WHEN** se renderiza
- **THEN** el encabezado es `**López Hermanos** (12)`, hay 10 ítems con enlace y la línea `- y 2 más`
- _Verificación pytest (unit):_ `test_render_inventory_caps_ten_per_client_and_counts_the_rest` — **a crear**

#### Scenario: orden total y salida idéntica en corridas repetidas

- **GIVEN** el mismo conjunto de filas entregado en dos órdenes distintos
- **WHEN** se renderiza cada uno
- **THEN** las dos salidas son idénticas byte a byte
- _Verificación pytest (unit):_ `test_render_inventory_is_order_independent_and_stable` — **a crear**

#### Scenario: un nombre con caracteres de markdown no rompe el enlace

- **GIVEN** un documento llamado `Plan [v2] (final)_*draft*.pdf`
- **WHEN** se renderiza
- **THEN** el texto del enlace lleva esos caracteres escapados y el `href` es exactamente `#kb-source/<id>`
- _Verificación pytest (unit):_ `test_render_inventory_escapes_markdown_in_names` — **a crear**

#### Scenario: el documento del reporte aparece y ningún placeholder

- **GIVEN** el catálogo de dev tras el backfill y el alcance del reporte original
- **WHEN** se pregunta "¿Qué documentos de clientes tenés disponibles?"
- **THEN** la respuesta lista `Tekiio - Lopez Hermanos - BRD - Limite de crédito` bajo López Hermanos y ningún ítem con `[`, `<`, `{` o `xxx` en su canónico
- _Verificación:_ aceptación manual en dev, registrada en el verify del cambio

### Requirement: respuestas-vacias-explicitas-sin-eco

Sin ningún documento de cliente en el alcance, la respuesta MUST ser exactamente "No hay documentos de
clientes en las áreas a las que tenés acceso." Con un filtro de cliente que no coincide con nada
alcanzable, MUST ser exactamente "No encontré documentos de ese cliente en las áreas a las que tenés
acceso." La respuesta MUST NOT repetir la mención del usuario ni ningún texto del catálogo que no
corresponda a un cliente listado.

#### Scenario: sin documentos de clientes en el alcance

- **GIVEN** un alcance sin vínculos de cliente y sin extracciones pendientes
- **WHEN** se pide el inventario sin filtro
- **THEN** `answer` es exactamente "No hay documentos de clientes en las áreas a las que tenés acceso."
- _Verificación pytest (unit):_ `test_render_inventory_empty_without_filter` — **a crear**

#### Scenario: filtro sin coincidencias no repite la mención

- **GIVEN** `client_mention = "Zeta Industrial"` sin coincidencia alcanzable
- **WHEN** se renderiza
- **THEN** `answer` es exactamente "No encontré documentos de ese cliente en las áreas a las que tenés acceso." y no contiene "Zeta"
- _Verificación pytest (unit):_ `test_render_inventory_empty_with_filter_never_echoes_the_mention` — **a crear**

### Requirement: normalizacion-determinista-de-nombres-de-cliente

`normalize_client_name` MUST ser una función pura de dominio que aplica, en orden: NFKC → casefold →
quitar diacríticos → `&`→`y` → todo carácter no alfanumérico a espacio → `hnos`→`hermanos`,
`cia`→`compania` → quitar sufijos societarios finales (`s a`, `sa`, `s a u`, `srl`, `s r l`, `sas`,
`ltda`, `inc`, `llc`, `corp`, `ltd`) → colapsar espacios. La sustitución de `&` MUST ocurrir antes de
convertir los no alfanuméricos en espacios: aplicada después sería código muerto, porque `&` ya
sería un espacio y "Pérez & Cia" perdería la conjunción (el resultado observable es `perez y compania`).
Una mención **coincide** con un alias si, ya normalizados, uno es subsecuencia contigua de tokens
del otro (en cualquiera de los dos sentidos).

#### Scenario: variantes de un mismo nombre normalizan igual

- **GIVEN** "López Hnos. S.A.", "LOPEZ HERMANOS SA" y "lopez  hermanos"
- **WHEN** se normalizan
- **THEN** las tres dan `lopez hermanos`
- _Verificación pytest (unit, `parametrize`):_ `test_normalize_client_name_collapses_variants` — **a crear**

#### Scenario: la coincidencia es por tokens enteros y bidireccional

- **GIVEN** el alias `lopez hermanos`
- **WHEN** se compara con las menciones "lopez", "lopez hermanos sur" y "lope"
- **THEN** coinciden las dos primeras y "lope" no
- _Verificación pytest (unit, mutación obligatoria: subcadena de caracteres en vez de tokens):_ `test_client_match_is_token_contiguous_and_bidirectional` — **a crear**

### Requirement: el-filtro-por-cliente-no-es-un-oraculo

Con `client_mention` presente, el inventario MUST listar solo los clientes cuya mención registrada
coincide con la mención del usuario, y la coincidencia MUST evaluarse **solo** contra la procedencia
por fuente: las menciones guardadas en `source_clients.mention` de los vínculos cuya fuente está
viva y dentro del alcance autorizado. La coincidencia MUST NOT consultar `client_aliases`, porque esa
tabla es de toda la organización y un alias puede existir solo por un documento que el usuario no
puede leer. Varias coincidencias MUST listarse todas. La respuesta a la mención de
un cliente que existe solo fuera del alcance MUST ser **idéntica byte a byte** a la de una mención de
un cliente inexistente (incluida la aclaración de catálogo incompleto, si corresponde).

#### Scenario: mencionar un cliente no autorizado equivale a uno inexistente

- **GIVEN** el usuario con acceso solo a A (Ripio), y "Acme Corp S.A." solo en B
- **WHEN** pregunta "Listame los documentos de Acme" y, por separado, "Listame los documentos de Zeta Inexistente"
- **THEN** los dos `answer` son idénticos byte a byte, y lo mismo vale para `sources`, `confidence` y `source_collection_ids`
- _Verificación pytest (integración, frontera de seguridad):_ `test_unauthorized_client_mention_is_byte_identical_to_unknown_client` — **a crear**

#### Scenario: un alias acuñado solo por un documento fuera del alcance no coincide

- **GIVEN** un cliente con un documento dentro del alcance y un alias que solo registró un documento fuera del alcance (o ya borrado)
- **WHEN** se menciona ese alias, y por separado un cliente inexistente
- **THEN** el resultado es idéntico al de la mención del cliente inexistente; en cambio, si un documento dentro del alcance registró ese alias, la mención sí coincide y solo lista los documentos del alcance
- _Verificación pytest (integración, frontera de seguridad):_ `test_mention_never_matches_an_alias_that_only_an_out_of_scope_document_coined` y `test_mention_matches_an_alias_recorded_by_an_in_scope_document` — **creados**

> Residual declarado: `clients.canonical_name` (la primera mención que creó al cliente) se muestra
> para un cliente alcanzable y puede provenir de un documento fuera del alcance.

#### Scenario: una mención parcial lista todas las coincidencias

- **GIVEN** los clientes "López Hermanos" y "López Agro" en el alcance
- **WHEN** `client_mention = "lopez"`
- **THEN** se listan los dos grupos
- _Verificación pytest (unit):_ `test_partial_mention_lists_every_matching_client` — **a crear**

### Requirement: aclaracion-de-catalogo-incompleto-acotada-al-alcance

El catálogo es **incompleto** para el turno si existe al menos una fuente viva con `status =
'completed'` **dentro de `state["collection_ids"]`** sin estado de extracción `done` o `failed` para su
versión vigente. En ese caso la respuesta —incluidas las vacías— MUST terminar con la línea
"_El catálogo de clientes todavía se está completando: puede haber documentos que aún no aparezcan._".
El cálculo MUST NOT considerar fuentes fuera del alcance. Tras una reingesta la aclaración vuelve a
aparecer hasta que la extracción de la versión nueva termina.

> Supuesto de spec: la aclaración acompaña también a las respuestas vacías. Deriva de la decisión 4
> ("responder con lo disponible y una aclaración"); `design.md` no lo dice explícitamente.

#### Scenario: una fuente pendiente en el alcance agrega la aclaración

- **GIVEN** una fuente `completed` en A sin estado de extracción
- **WHEN** un usuario con A pide el inventario
- **THEN** la respuesta termina con la aclaración
- _Verificación pytest (integración):_ `test_inventory_adds_the_partial_note_for_a_pending_source_in_scope` — **a crear**

#### Scenario: una fuente pendiente solo en una colección no autorizada no dispara la aclaración

- **GIVEN** todas las fuentes de A con extracción `done` y una fuente pendiente solo en B
- **WHEN** un usuario con acceso solo a A pide el inventario
- **THEN** la respuesta no contiene la aclaración
- _Verificación pytest (integración, frontera de seguridad):_ `test_partial_note_ignores_pending_sources_outside_the_scope` — **a crear**

#### Scenario: una extracción failed no cuenta como pendiente

- **GIVEN** todas las fuentes del alcance con extracción `done` salvo una `failed`
- **WHEN** se pide el inventario
- **THEN** no hay aclaración
- _Verificación pytest (unit):_ `test_failed_extraction_does_not_mark_the_catalog_incomplete` — **a crear**

### Requirement: forma-de-la-respuesta-del-inventario

El camino `client_inventory` MUST producir `sources = []`, `confidence = None` y MUST NOT escribir
`usage` (la respuesta lleva `usage: null`). No llama a ningún LLM de generación. `source_collection_ids`
MUST ser el conjunto ordenado y sin repetidos de las colecciones de **todas** las fuentes contadas
—incluidas las resumidas en "y N más"—, o `()` si no hay ninguna; así el turno persistido queda oculto
para quien vea la conversación compartida sin acceso a esas colecciones. La respuesta fluye sin
cambios de contrato por `/query`, el evento `final` de `/query/stream`, la persistencia y el historial.

#### Scenario: forma del resultado y procedencia completa

- **GIVEN** Ripio con 12 documentos repartidos en las colecciones A y B, de los cuales los 10 listados son de A
- **WHEN** corre el nodo
- **THEN** `sources == []`, `confidence is None`, `"usage" not in result` y `source_collection_ids == (A, B)` ordenadas
- _Verificación pytest (unit):_ `test_client_inventory_result_shape_and_provenance_include_the_overflow` — **a crear**

### Requirement: kill-switch-del-intent-de-inventario

`QueryTuning.inventory_enabled` (env `INVENTORY_INTENT_ENABLED`, default `true`, expuesto en el
ConfigMap del chart) MUST gobernar el camino: apagado, una pregunta clasificada `inventory` MUST
responderse por el generador como hoy (`rag-graph §build-graph-compila-un-grafo-invocable`).
`ValidateTestCaseUseCase` MUST construir el grafo con `inventory_enabled = False`.

#### Scenario: con el switch apagado el inventario responde por el generador

- **GIVEN** `inventory_enabled = False` y un analyzer que clasifica `inventory`
- **WHEN** corre el grafo
- **THEN** el generador se ejecutó, el reader de inventario no se llamó y `answer` es el del generador
- _Verificación pytest (unit):_ `test_inventory_kill_switch_routes_to_the_generator` — **a crear**

### Requirement: el-ruteo-al-inventario-se-acepta-con-un-set-etiquetado

MUST existir un set etiquetado (≥ 15 positivos y ≥ 15 negativos) y una herramienta de operador
(`ops/evaluate_intents`) que lo corre contra el `fast_llm` real. Positivos mínimos: "¿Qué documentos de
clientes tenés disponibles?", "¿Qué documentación tenemos del proyecto Ripio?", "Listame los
documentos de López Hermanos", "¿Qué clientes tienen documentación?", "¿Hay documentos de Ripio?".
Negativos mínimos (MUST seguir `query`): "¿Cómo se configuró el límite de crédito para López
Hermanos?", "¿Cuál es el proceso de onboarding de un nuevo cliente?", "¿Tenemos algo armado sobre
conciliación bancaria?", "¿Qué dice el BRD de Ripio sobre aprobaciones?", "Resumime la documentación de
Ripio". **Criterio de aceptación:** 0 negativos clasificados `inventory` en 3 de 3 corridas; los dos
positivos del reporte (los dos primeros) en 3 de 3; el resto de positivos ≥ 0,8.

#### Scenario: el set etiquetado tiene la forma exigida

- **GIVEN** el archivo del set etiquetado
- **WHEN** se carga
- **THEN** tiene al menos 15 positivos y 15 negativos, e incluye literalmente las diez preguntas mínimas con su etiqueta
- _Verificación pytest (unit):_ `test_inventory_question_set_has_the_required_shape` — **a crear**

#### Scenario: la corrida de aceptación cumple el criterio

- **GIVEN** el set etiquetado y el `fast_llm` de dev
- **WHEN** se corre la herramienta 3 veces
- **THEN** ningún negativo sale `inventory`, los dos positivos del reporte salen `inventory` las 3 veces y el resto ≥ 0,8
- _Verificación:_ corrida de operador registrada en el verify del cambio (no es un pytest: depende del modelo real)
