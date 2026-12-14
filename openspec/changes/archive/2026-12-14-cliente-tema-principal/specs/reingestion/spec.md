# Delta de reingestion

| Campo | Valor |
|---|---|
| Capability | `reingestion` |
| Spec base | `openspec/specs/reingestion/spec.md` |
| Cambio | `cliente-tema-principal` (carril Chico: sin migración, sin capability nueva, sin auth/RLS) |
| Origen | Consecuencia de `client-document-inventory` en este mismo cambio: el inventario solo lista vínculos respaldados por una extracción `done` del extractor vigente |

## MODIFIED Requirements

### Requirement: la-reingesta-recalcula-la-atribucion-de-clientes

Una reingesta exitosa MUST encolar la extracción de clientes de la fuente por el mismo camino que una
ingesta (`ingestion-pipeline §el-exito-de-la-ingesta-encola-la-extraccion-de-clientes-best-effort`).
Hasta que la extracción de la versión nueva escriba, los vínculos de la versión anterior MUST seguir
vigentes para el inventario si los escribió una extracción `done` del `EXTRACTOR_VERSION` vigente
(`client-document-inventory §el-inventario-solo-ve-fuentes-vivas-del-alcance-autorizado-del-turno`),
y el turno MUST mostrar la aclaración de catálogo incompleto si esa fuente está en su alcance (`client-document-inventory §aclaracion-de-catalogo-incompleto-acotada-al-alcance`).
Una extracción en vuelo de la versión anterior MUST NOT escribir
(`client-catalog-extraction §la-escritura-respeta-la-valla-de-version-y-borrado`).
Si la extracción de la versión nueva queda `retryable` o `failed`, su fila deja de respaldar esos
vínculos y MUST NOT listarse.
`no-delete-fisico-en-reingesta` sigue rigiendo solo sobre `chunks`: el reemplazo de vínculos
fuente↔cliente no es un borrado de chunks.

(Antes: los vínculos de la versión anterior seguían vigentes cualquiera fuera el extractor que los
escribió y aunque la extracción de la versión nueva estuviera reintentando o hubiera fallado.)

Los dos scenarios previos se conservan literales; el vínculo de la versión 1 lo escribe el extractor
vigente.

#### Scenario: tras una sobrescritura los vínculos se reemplazan con la versión nueva

- **GIVEN** una fuente vinculada a C1 en la versión 1, que se sobrescribe con un documento de C2
- **WHEN** corren la reingesta y su extracción
- **THEN** la fuente queda vinculada solo a C2 con `source_version = 2`
- _Verificación pytest (integración):_ `test_reingestion_replaces_client_links_with_the_new_version`

#### Scenario: mientras la extracción nueva no terminó, el inventario conserva los vínculos viejos y avisa

- **GIVEN** una fuente reingerida a la versión 2 cuya extracción todavía no corrió
- **WHEN** un usuario con acceso pide el inventario
- **THEN** la fuente sigue listada con sus vínculos de la versión 1 y la respuesta termina con la aclaración de catálogo incompleto
- _Verificación pytest (integración):_ `test_inventory_keeps_previous_links_and_notes_during_reextraction`
