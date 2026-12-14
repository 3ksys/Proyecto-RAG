# Delta de client-document-inventory

| Campo | Valor |
|---|---|
| Capability | `client-document-inventory` |
| Spec base | `openspec/specs/client-document-inventory/spec.md` |
| Cambio | `cliente-tema-principal` (carril Chico: sin migración, sin capability nueva, sin auth/RLS) |
| Origen | Review de confiabilidad del cambio (RELI-001, RELI-002): el inventario confiaba en vínculos escritos por un extractor anterior |

Subir `EXTRACTOR_VERSION` a `v2` no basta para que el inventario deje de mostrar las sobreatribuciones de
`v1`: el backfill re-extrae el corpus de a poco, y mientras tanto cada fuente conserva sus vínculos de
`v1`. Este delta hace que el inventario solo confíe en vínculos respaldados por una extracción `done` del
extractor vigente, y que una fuente todavía no re-extraída mantenga el catálogo incompleto.

## MODIFIED Requirements

### Requirement: el-inventario-solo-ve-fuentes-vivas-del-alcance-autorizado-del-turno

El nodo `client_inventory` MUST leer, bajo la RLS de la org y en la conexión de T1 con el GUC armado,
**solo** fuentes con `deleted_at IS NULL` cuyo `collection_id` está en `state["collection_ids"]` (el
alcance resuelto del turno, que en una repregunta ya pasó por la re-autorización del alcance
persistido). Todo nombre de cliente que la respuesta muestre MUST provenir de un cliente con al menos
un vínculo a una fuente que cumpla esa condición. Ninguna otra consulta del nodo MUST ampliar ese
conjunto.

Un vínculo de `source_clients` MUST contar solo si la fila de `client_extractions` de su fuente está
en `done`, fue escrita por el `EXTRACTOR_VERSION` vigente y tiene la misma `source_version` que el
vínculo. Una extracción exitosa reemplaza los vínculos y escribe esa fila de forma atómica, así que la
fila respalda exactamente los vínculos que escribió. Los vínculos que dejó un extractor anterior (fuente
que el backfill todavía no re-extrajo) o que quedaron porque la extracción del extractor vigente falló o
se está reintentando (una falla nunca toca los vínculos) MUST NOT listarse. La versión vigente MUST
tomarse de `EXTRACTOR_VERSION` del módulo del caso de uso, su única fuente de verdad; el literal no se
duplica.

(Antes: se listaba todo vínculo de una fuente viva del alcance sin mirar qué extractor lo escribió. Tras
el paso a `v2`, las sobreatribuciones de `v1` —una reunión de estado vinculada a 25 clientes— seguían
listadas hasta que el backfill llegara a la fuente, y una re-extracción `v2` fallida las dejaba
visibles.)

Los seis scenarios previos se conservan literales; sus fuentes se siembran con una extracción `done` del
extractor vigente.

#### Scenario: un cliente que solo existe en una colección no autorizada no se nombra

- **GIVEN** una org con la colección A (documentos de "Ripio") y B (solo "Acme Corp S.A."), y un usuario con acceso solo a A
- **WHEN** pregunta "¿Qué documentos de clientes tenés disponibles?" por `/query` y por `/query/stream`
- **THEN** la respuesta lista Ripio y no contiene "Acme" en ninguna forma
- _Verificación pytest (integración, frontera de seguridad, mutación obligatoria del filtro de alcance):_ `test_inventory_never_names_a_client_outside_the_authorized_scope`

#### Scenario: el alcance seleccionado acota aunque el usuario tenga más permisos

- **GIVEN** un usuario con A y B que selecciona solo A
- **WHEN** pide el inventario
- **THEN** la respuesta no contiene "Acme"
- _Verificación pytest (integración):_ `test_inventory_respects_the_selected_scope`

#### Scenario: una repregunta tras revocar el acceso ya no nombra al cliente

- **GIVEN** una conversación con alcance A+B, y luego se revoca B al usuario
- **WHEN** repregunta por el inventario
- **THEN** la respuesta no contiene "Acme"
- _Verificación pytest (integración):_ `test_inventory_followup_after_revocation_drops_the_client`

#### Scenario: otra org con el mismo cliente nunca aparece

- **GIVEN** la org 2 con documentos de "Ripio" que la org 1 no tiene
- **WHEN** un usuario de la org 1 pide el inventario
- **THEN** ningún documento de la org 2 aparece
- _Verificación pytest (integración, como rol `mobeats_app`):_ `test_inventory_is_isolated_by_org_rls`

#### Scenario: una fuente borrada no se lista

- **GIVEN** una fuente vinculada a Ripio y luego borrada (soft-delete)
- **WHEN** se pide el inventario
- **THEN** esa fuente no aparece, y si era el único documento de Ripio, Ripio tampoco
- _Verificación pytest (integración):_ `test_inventory_excludes_soft_deleted_sources`

#### Scenario: el nodo recibe exactamente las colecciones del turno

- **GIVEN** un reader falso que registra sus argumentos y un state con `collection_ids = ("c1","c2")`
- **WHEN** corre el nodo
- **THEN** el reader recibió exactamente `("c1","c2")`
- _Verificación pytest (unit):_ `test_client_inventory_node_reads_exactly_the_turn_collections`

#### Scenario: un vínculo escrito por un extractor anterior no se lista

- **GIVEN** una reunión de estado vinculada por `v1` a Ripio y a Acme, y un BRD de Ripio con extracción `done` del extractor vigente, en el mismo alcance
- **WHEN** se pide el inventario
- **THEN** solo se lista el BRD bajo Ripio, Acme no aparece, y el catálogo es incompleto
- _Verificación pytest (integración, mutación: quitar la condición de `extractor_version` del listado):_ `test_inventory_does_not_list_links_written_by_an_older_extractor`

#### Scenario: una re-extracción vigente fallida oculta los vínculos que no pudo reemplazar

- **GIVEN** una fuente con vínculos de `v1` cuya re-extracción con el extractor vigente terminó `failed`
- **WHEN** se pide el inventario
- **THEN** la fuente no se lista, y no hay aclaración porque la falla es terminal
- _Verificación pytest (integración):_ `test_a_failed_current_extraction_hides_the_links_it_could_not_replace`

#### Scenario: tras una reingesta siguen listados los vínculos del extractor vigente de la versión anterior

- **GIVEN** una fuente vinculada en su versión 1 por una extracción `done` del extractor vigente, reingerida a la versión 2 cuya extracción todavía no corrió
- **WHEN** se pide el inventario
- **THEN** la fuente sigue listada con sus vínculos de la versión 1 y el catálogo es incompleto (`reingestion §la-reingesta-recalcula-la-atribucion-de-clientes`)
- _Verificación pytest (integración):_ `test_inventory_keeps_previous_links_and_notes_during_reextraction`

### Requirement: aclaracion-de-catalogo-incompleto-acotada-al-alcance

El catálogo es **incompleto** para el turno si existe al menos una fuente viva con `status =
'completed'` **dentro de `state["collection_ids"]`** sin estado de extracción `done` o `failed` para su
versión vigente **escrito por el `EXTRACTOR_VERSION` vigente**. En ese caso la respuesta —incluidas las vacías— MUST terminar con la línea
"_El catálogo de clientes todavía se está completando: puede haber documentos que aún no aparezcan._".
El cálculo MUST NOT considerar fuentes fuera del alcance. Tras una reingesta la aclaración vuelve a
aparecer hasta que la extracción de la versión nueva termina.

(Antes: una fila `done` o `failed` de cualquier extractor era terminal, así que tras el paso a `v2` una
fuente todavía en `v1` contaba como completa y la aclaración no aparecía.)

Los tres scenarios previos se conservan literales; sus extracciones son del extractor vigente.

> Supuesto de spec: la aclaración acompaña también a las respuestas vacías. Deriva de la decisión 4
> ("responder con lo disponible y una aclaración"); `design.md` no lo dice explícitamente.

#### Scenario: una fuente pendiente en el alcance agrega la aclaración

- **GIVEN** una fuente `completed` en A sin estado de extracción
- **WHEN** un usuario con A pide el inventario
- **THEN** la respuesta termina con la aclaración
- _Verificación pytest (integración):_ `test_inventory_adds_the_partial_note_for_a_pending_source_in_scope`

#### Scenario: una fuente pendiente solo en una colección no autorizada no dispara la aclaración

- **GIVEN** todas las fuentes de A con extracción `done` y una fuente pendiente solo en B
- **WHEN** un usuario con acceso solo a A pide el inventario
- **THEN** la respuesta no contiene la aclaración
- _Verificación pytest (integración, frontera de seguridad):_ `test_partial_note_ignores_pending_sources_outside_the_scope`

#### Scenario: una extracción failed no cuenta como pendiente

- **GIVEN** todas las fuentes del alcance con extracción `done` salvo una `failed`
- **WHEN** se pide el inventario
- **THEN** no hay aclaración
- _Verificación pytest (unit):_ `test_failed_extraction_does_not_mark_the_catalog_incomplete`

#### Scenario: una fuente extraída por un extractor anterior mantiene el catálogo incompleto

- **GIVEN** las fuentes del alcance con extracción `done` del extractor vigente salvo una con `done` o `failed` de `v1`
- **WHEN** se pide el inventario
- **THEN** la respuesta termina con la aclaración, hasta que el backfill re-extraiga esa fuente
- _Verificación pytest (integración, `parametrize`, mutación: quitar la condición de `extractor_version` del chequeo):_ `test_a_source_extracted_by_an_older_extractor_keeps_the_catalog_incomplete`
