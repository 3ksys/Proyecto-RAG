# Delta for source-duplicate-detection

## MODIFIED Requirements

### Requirement: coincidencia-de-duplicado-por-nombre-normalizado

El sistema MUST considerar una fuente entrante como duplicada de otra fuente activa cuando, tras
trim y comparación case-insensitive, coinciden dentro de la misma **colección** (`collection_id`).
Una fuente con `deleted_at IS NOT NULL` MUST NOT contar. La consulta MUST seleccionar únicamente
columnas no sensibles (`id`, `name`, `source_type`, `status`) y MUST NOT seleccionar `config`.
(Previously: "dentro del mismo `project_id`".)

#### Scenario: nombres con distinta capitalización y espacios colisionan

- GIVEN una fuente activa llamada "Informe.pdf" en `col-1`
- WHEN se intenta crear " informe.PDF " en `col-1`
- THEN el sistema detecta duplicado
- _Verificación pytest:_ `test_duplicate_lookup_trims_and_lowercases_before_matching`

#### Scenario: una fuente soft-deleteada no cuenta como duplicado

- GIVEN una fuente "Informe.pdf" con `deleted_at` no nulo en `col-1`
- WHEN se intenta crear "Informe.pdf" en `col-1`
- THEN el sistema NO detecta duplicado
- _Verificación pytest:_ `test_soft_deleted_source_does_not_count_as_duplicate`

#### Scenario: la búsqueda de duplicados nunca selecciona config

- GIVEN una colección con una fuente `openproject` cuyo `config` contiene `api_key`
- WHEN corre la búsqueda de duplicado para cualquier nombre
- THEN las columnas seleccionadas son únicamente `id`, `name`, `source_type`, `status`
- _Verificación pytest:_ `test_duplicate_lookup_query_never_selects_config_column`

---

### Requirement: politica-de-resolucion-por-tipo

(Sin cambio de comportamiento — la tabla de resolución por tipo no menciona rutas ni identificadores
de colección salvo en un GIVEN/WHEN de escenario.)

#### Scenario: colisión manual vía JSON no ofrece sobrescritura

- GIVEN una fuente `manual` "Informe.pdf" existente
- WHEN se envía `POST /collections/{id}/sources` con `config.type="manual"` y `name="Informe.pdf"`
- THEN la respuesta de conflicto ofrece solo sufijo
- _Verificación pytest:_ `test_json_manual_conflict_offers_suffix_only`
(Previously: `POST /projects/{id}/sources`. Los otros dos escenarios de este requirement —multipart
manual y colisión no-manual— no citan la ruta y no cambian.)
