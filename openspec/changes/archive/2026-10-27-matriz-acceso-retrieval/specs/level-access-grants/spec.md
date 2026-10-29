# Delta for level-access-grants

Base: `openspec/specs/level-access-grants/spec.md`. Carril **Chico** (solo tests: sin migración, sin
capability nueva, sin cambio de comportamiento de producción).

**Por qué.** Cada eslabón de la cadena de acceso tenía su test aislado —el resolver puro, la puerta de
scope, la cláusula de pgvector y el filtro de OpenSearch contra un doble—, pero ninguno partía de filas
de `level_area_access` y terminaba en los chunks que devuelve un almacén real. Este requirement fija esa
propiedad de punta a punta. No cambia ningún contrato existente: lo hace verificable.

## ADDED Requirements

### Requirement: la-matriz-de-accesos-se-cumple-en-el-retrieval-de-punta-a-punta

Para todo sujeto (Área+Nivel o Admin) y todo scope de consulta, el retrieval MUST devolver
**exactamente** los chunks de las carpetas `(área, sensibilidad)` que las filas de `level_area_access`
del sujeto conceden dentro de ese scope: ningún chunk de una carpeta no concedida, y ninguno concedido
omitido. La propiedad MUST cumplirse por separado en la rama semántica (pgvector), en la rama léxica
(OpenSearch) y en la salida fusionada, porque la fusión es una unión y no revela una rama vacía.

El perfil MUST resolverse por el camino de producción (`PostgresIdentityAdapter._access_profile` bajo
RLS) y el scope por `RbacService.authorize_scope`. Una selección con alguna entrada no concedida en su
totalidad MUST rechazarse entera con 403, nunca intersecarse en silencio.

#### Scenario: la matriz Área × Nivel × sensibilidad contra almacenes reales

- **GIVEN** 3 áreas × 3 sensibilidades = 9 carpetas clasificadas, un chunk por carpeta, todos con el
  mismo vector y los mismos términos léxicos, indexados en pgvector y en OpenSearch reales
- **AND** sujetos con grants no monótonos sembrados como filas reales (`R` sin `P`, `C` sin `R`, un
  Nivel sin ninguna fila, y un Admin con filas en dos de las tres áreas)
- **WHEN** cada sujeto consulta en modo General, por área completa, por carpeta y por selecciones de
  varias entradas
- **THEN** el conjunto de chunks de cada rama es exactamente el del oráculo literal del test, o la
  consulta se rechaza con 403 cuando el oráculo lo indica
- **AND** sin filtro de permisos las dos ramas devuelven los 9 chunks (la escena no es vacua)
- _Verificación pytest:_ `test_general_scope_retrieves_exactly_the_granted_folders`,
  `test_whole_area_selection_retrieves_exactly_the_granted_folders_or_403`,
  `test_single_folder_selection_retrieves_the_folder_iff_granted`,
  `test_multi_entry_selection_is_authorized_whole_or_rejected_whole`,
  `test_scene_without_a_permission_filter_both_branches_return_all_nine`

#### Scenario: revocar una fila saca la carpeta de las dos ramas en la consulta siguiente

- **GIVEN** un Nivel con acceso `(Tecnología, C)` que recupera ese chunk en las dos ramas
- **WHEN** se borra esa fila de `level_area_access`
- **THEN** la resolución siguiente ya no incluye la carpeta en ninguna rama
- **AND** seleccionar esa área o esa carpeta responde 403
- _Verificación pytest:_ `test_revoking_a_grant_row_removes_the_folder_from_both_branches`

#### Scenario: `POST /query` con los dos almacenes reales cita solo lo concedido

- **GIVEN** un Nivel con `(Tecnología, P)`, `(Tecnología, R)` y `(Marketing, P)`
- **WHEN** consulta por HTTP en modo General, con pgvector y OpenSearch reales y solo el LLM y el
  embedding como dobles
- **THEN** las `sources` de la respuesta son exactamente esas tres carpetas
- **AND** una selección del área en la que no tiene ningún acceso responde 403
- _Verificación pytest:_ `test_post_query_with_real_stores_cites_exactly_the_granted_folders`,
  `test_post_query_selection_of_an_ungranted_area_is_403`
