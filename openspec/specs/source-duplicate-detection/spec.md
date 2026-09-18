# Spec: source-duplicate-detection

## Purpose

Define cómo el sistema detecta que el `name` de una fuente entrante ya existe dentro de un
proyecto, qué acciones de resolución ofrece según el `source_type`, y las invariantes de
seguridad/concurrencia que esa detección MUST respetar. No hay comportamiento previo que
modificar: el PRD no especifica ninguna regla de colisión de nombres
(`docs/requirements/prd-knowledge-platform-v1.0.0.md`, §4).

## Requirements

### Requirement: coincidencia-de-duplicado-por-nombre-normalizado

El sistema MUST considerar una fuente entrante como duplicada de otra fuente activa cuando,
tras aplicar trim de espacios y comparación case-insensitive a ambos nombres, coinciden dentro
del mismo `project_id`. Una fuente con `deleted_at IS NOT NULL` MUST NOT contar como
coincidencia. La consulta de búsqueda MUST seleccionar únicamente columnas no sensibles
(`id`, `name`, `source_type`, `status`) y MUST NOT seleccionar jamás la columna `config`
(puede contener `api_key` para `openproject`, PRD §11.3; ver el docstring de `_LIST_SOURCES_SQL` en `api/routers/sources.py`).

#### Scenario: nombres con distinta capitalización y espacios colisionan

- GIVEN una fuente activa llamada "Informe.pdf" en `proj-1`
- WHEN se intenta crear " informe.PDF " en `proj-1`
- THEN el sistema detecta duplicado
- _Verificación pytest:_ `test_duplicate_lookup_trims_and_lowercases_before_matching`

#### Scenario: una fuente soft-deleteada no cuenta como duplicado

- GIVEN una fuente "Informe.pdf" con `deleted_at` no nulo en `proj-1`
- WHEN se intenta crear "Informe.pdf" en `proj-1`
- THEN el sistema NO detecta duplicado
- _Verificación pytest:_ `test_soft_deleted_source_does_not_count_as_duplicate`

#### Scenario: la búsqueda de duplicados nunca selecciona config

- GIVEN un proyecto con una fuente `openproject` cuyo `config` contiene `api_key`
- WHEN corre la búsqueda de duplicado para cualquier nombre
- THEN las columnas seleccionadas por la query son únicamente `id`, `name`, `source_type`, `status`
- _Verificación pytest:_ `test_duplicate_lookup_query_never_selects_config_column`

### Requirement: politica-de-resolucion-por-tipo

La detección MUST correr para los 5 `source_type` (`manual`, `google_drive`, `openproject`,
`transcript`, `video`). La sobrescritura MUST ofrecerse únicamente cuando la fuente entrante y
la fuente en conflicto son AMBAS `manual` Y la solicitud entrante llega por el endpoint
multipart de upload. En cualquier otra combinación —incluyendo un `manual` enviado por el
camino JSON, un cruce de `source_type`, o cualquiera de los 4 tipos no-manual— la única
resolución ofrecida MUST ser el sufijo de versión.

| Tipo entrante | Tipo en conflicto | Camino | Overwrite ofrecido |
|---|---|---|---|
| manual | manual | multipart upload | Sí |
| manual | manual | JSON | No (solo sufijo) |
| manual | no-manual | cualquiera | No (solo sufijo) |
| no-manual | cualquiera | JSON | No (solo sufijo) |

#### Scenario: colisión manual vía multipart ofrece sobrescritura y sufijo

- GIVEN una fuente `manual` "Informe.pdf" existente
- WHEN se sube un nuevo archivo "Informe.pdf" vía `POST .../sources/upload`
- THEN la respuesta de conflicto ofrece tanto sobrescribir como sufijo
- _Verificación pytest:_ `test_manual_multipart_conflict_offers_overwrite_and_suffix`

#### Scenario: colisión manual vía JSON no ofrece sobrescritura

- GIVEN una fuente `manual` "Informe.pdf" existente
- WHEN se envía `POST /collections/{id}/sources` con `config.type="manual"` y `name="Informe.pdf"`
- THEN la respuesta de conflicto ofrece solo sufijo
- _Verificación pytest:_ `test_json_manual_conflict_offers_suffix_only`

#### Scenario: colisión en un tipo no-manual solo ofrece sufijo

- GIVEN una fuente `google_drive` "Reporte" existente
- WHEN se crea otra fuente `google_drive` "Reporte"
- THEN la respuesta de conflicto ofrece solo sufijo
- _Verificación pytest:_ `test_non_manual_conflict_offers_suffix_only`

#### Scenario: cruce de source_type no ofrece sobrescritura

- GIVEN una fuente `google_drive` "Reporte" existente
- WHEN se sube un archivo `manual` "Reporte" vía multipart
- THEN la respuesta de conflicto ofrece solo sufijo
- _Verificación pytest:_ `test_cross_source_type_conflict_offers_suffix_only`

### Requirement: sobrescritura-reutiliza-source-id-sin-mutacion-directa

Confirmar sobrescritura MUST reutilizar el `source_id` de la fuente en conflicto: MUST NOT
insertarse ninguna fila nueva en `sources`. Para `manual` MUST subirse el archivo nuevo y
luego MUST encolarse `ingest_source` con ese `source_id` existente. El router MUST NOT mutar
`sources` ni `chunks` por su cuenta antes de que corra el job — el soft-delete de chunks
viejos y el bump de `version` MUST ocurrir únicamente dentro de `IngestDocumentUseCase`,
después de las vallas Fence A/B (`ingest_document.py:172-173`, `:318-319`), para heredar la
protección existente contra la carrera de borrado.

#### Scenario: overwrite no inserta una fila nueva

- GIVEN una fuente existente con `source_id = S`
- WHEN se confirma sobrescritura
- THEN la tabla `sources` sigue teniendo exactamente una fila con `id = S`
- _Verificación pytest:_ `test_overwrite_does_not_insert_new_source_row`

#### Scenario: overwrite encola con el source_id existente

- GIVEN una sobrescritura confirmada para `source_id = S`
- WHEN se encola el job de ingesta
- THEN el payload encolado trae `source_id = S`
- _Verificación pytest:_ `test_overwrite_enqueues_with_existing_source_id`

#### Scenario: overwrite que corre contra un borrado ya commiteado aborta por las vallas

- GIVEN un `DELETE` ya commiteado sobre `source_id = S`
- WHEN el job de una sobrescritura confirmada para `S` corre Fence A o Fence B
- THEN el job aborta sin escribir chunks ni bumpear `version`
- _Verificación pytest:_ `test_overwrite_racing_committed_delete_aborts_via_fences`

### Requirement: overwrite-mismo-tipo-y-tier-write

La sobrescritura MUST rechazarse (degradando a solo-sufijo) cuando el `source_type` entrante
difiere del `source_type` almacenado de la fuente en conflicto. La sobrescritura MUST
autorizarse con `require("gestionar_fuentes_propias")` —el mismo gate que crear/subir, porque el
overwrite corre dentro de `upload_source` (`api/routers/sources.py:686`, rama `is_overwrite` en
`:874`/`:907`)— y MUST NOT exigir el sujeto Admin, que es el gate de `delete_source`
(`api/routers/sources.py:1184`). Es una decisión deliberada y documentada: sobrescribir vuelve el
contenido anterior inalcanzable por todo camino normal de servicio para un Miembro, mitigado
porque los chunks viejos quedan solo soft-deleteados (nunca `DELETE FROM chunks`) y el objeto S3
original se conserva (versionado de bucket).
(Previously: decía *"autorizarse con `Action.WRITE` — el mismo tier que crear/subir, no
`Action.DELETE`"*, y hablaba de un *"tier"* y del nivel `analyst`. El **contraste que el
requirement quiere expresar sigue existiendo**; sólo cambió de eje: hoy es **permiso nombrado vs.
sujeto Admin**, no un orden entre acciones. El **nombre** de este requirement
—`overwrite-mismo-tipo-y-tier-write`— quedó viejo por lo mismo, pero NO se renombra en este lote,
que es sólo markdown: la clave está citada desde el docstring de `test_cross_source_type_conflict_offers_suffix_only`
(`tests/integration/test_upload_source_endpoint.py`),
y renombrar acá fabricaría una referencia colgada.)

#### Scenario: un Miembro con `gestionar_fuentes_propias` puede confirmar overwrite sin ser Admin

- GIVEN un sujeto Área+Nivel que tiene `gestionar_fuentes_propias` y **no** es el sujeto Admin
- WHEN confirma sobrescritura sobre una fuente `manual` propia
- THEN la solicitud se acepta (no 403)
- _Verificación pytest:_ `test_a_member_with_gestionar_fuentes_propias_overwrites_but_cannot_delete`
  (`tests/integration/test_upload_source_endpoint.py`). Declara el sujeto vía `kb_access` con
  **un solo** permiso de plataforma y afirma el CONTRASTE: 201 en el overwrite y 403 en
  `DELETE /collections/{id}/sources/{id}`. El contraste es lo que hace distinguibles los dos gates —
  una asercion de 201 sola queda verde si el borrado se abre a ese mismo permiso, y una de 403
  sola queda verde si el overwrite se endurece al sujeto Admin.
  (Previously: citaba `test_analyst_write_tier_can_confirm_overwrite`, que **no discriminaba**:
  su fixture `upload_client` recibía los 5 permisos de plataforma por traducción de rol, así que
  no podía distinguir `gestionar_fuentes_propias` de ningún otro permiso ni el gate de permiso
  nombrado del gate de sujeto Admin. Ese rehecho es este lote.)
  (Previously: el escenario decía *"un caller con rol `analyst` (`Action.WRITE`, sin `Action.DELETE`)"*.)

### Requirement: sufijo-incremental-recolisionado

Cuando se elige (u ofrece como única opción) el sufijo, el sistema MUST anexar `" (2)"` al
nombre trimeado; si ese candidato TAMBIÉN colisiona (misma regla de coincidencia), MUST
probar `" (3)"`, `" (4)"`, … incrementando hasta encontrar un nombre libre. El nombre ganador
MUST luego pasar por el camino de creación ordinario sin más chequeos especiales.

#### Scenario: el primer sufijo libre es (2)

- GIVEN "Informe.pdf" existente y ningún " (N)" tomado
- WHEN se elige sufijo para un nuevo "Informe.pdf"
- THEN la fuente se crea con `name = "Informe.pdf (2)"`
- _Verificación pytest:_ `test_suffix_picks_first_free_candidate`

#### Scenario: el sufijo (2) también colisiona y avanza a (3)

- GIVEN "Informe.pdf" y "Informe.pdf (2)" ambos existentes
- WHEN se elige sufijo para un nuevo "Informe.pdf"
- THEN la fuente se crea con `name = "Informe.pdf (3)"`
- _Verificación pytest:_ `test_suffix_recollision_advances_to_next_candidate`

### Requirement: raw-s3-anterior-se-conserva-siempre

Una sobrescritura MUST NOT purgar ni eliminar el objeto raw anterior en S3. Este cambio
MUST NOT agregar ningún código de limpieza para ese objeto. Cuando el filename no cambia, la
clave (`{org_id}/{source_id}/{filename}`, `upload_policy.py:148`) es idéntica y `put_object`
crea una nueva versión S3, reteniendo la anterior por versionado de bucket; cuando el filename
SÍ cambia, el objeto de la clave vieja MUST permanecer intacto, cumpliendo la regla de oro del
PRD §4.3 (`docs/requirements/prd-knowledge-platform-v1.0.0.md:161`): los originales se
conservan y la reingesta es siempre posible sin pérdida de datos.

#### Scenario: overwrite sin cambio de nombre no emite ninguna llamada de borrado

- GIVEN una sobrescritura que conserva el mismo filename
- WHEN se sube el nuevo contenido
- THEN no se emite ninguna llamada de borrado sobre el bucket raw
- _Verificación pytest:_ `test_overwrite_same_filename_issues_no_delete_call`

#### Scenario: overwrite con cambio de nombre conserva el objeto anterior

- GIVEN una sobrescritura que cambia el filename
- WHEN se escribe el nuevo objeto canónico
- THEN el objeto de la clave anterior sigue existiendo en el bucket después de la operación
- _Verificación pytest:_ `test_overwrite_filename_change_retains_previous_raw_object`

### Requirement: limitacion-aceptada-carrera-toctou

El chequeo de duplicado MUST implementarse únicamente a nivel aplicación en esta iteración;
este cambio MUST NOT agregar ninguna constraint única en la base de datos. Como consecuencia
aceptada y documentada, dos creaciones concurrentes con el mismo nombre PUEDEN pasar ambas —
esto NO es un defecto a resolver en este cambio.

#### Scenario: una carrera concurrente puede producir dos fuentes con el mismo nombre

- GIVEN dos solicitudes de creación concurrentes con el mismo nombre, ambas pasando el
  pre-chequeo antes de que la otra cometa
- WHEN ambas transacciones cometen
- THEN ambas fuentes se crean y coexisten dos fuentes activas con el mismo nombre
  (comportamiento documentado, no una regresión a reportar)
- _Verificación pytest:_ `test_concurrent_same_name_creates_can_both_succeed`

### Requirement: el-sync-resuelve-colisiones-sin-confirmacion-humana

Una fuente creada por el motor de `drive-sync` MUST identificarse por su **identidad de archivo de
Drive** (`file_id`), no por su nombre. Si ya existe una fuente con ese `file_id` en la collection, el
motor MUST tratarla como la misma fuente (ver `reingestion`) y MUST NOT disparar el flujo de
duplicado por nombre.

Si el nombre colisiona con una fuente **distinta** (otro `file_id`, o una fuente manual), el motor
MUST aplicar el **sufijo de versión** —la misma resolución que la política vigente ya manda para los
tipos no-manual— **sin el viaje de confirmación** que usa el camino HTTP: el sync es asíncrono y no
tiene interlocutor que pueda confirmar. Una colisión MUST NOT abortar la corrida completa ni dejar el
archivo sin ingerir.

El motor MUST NOT ofrecer ni ejecutar sobrescritura en ningún caso: sobrescribir una fuente manual
con contenido de Drive destruiría contenido que el usuario subió a mano.

#### Scenario: un archivo ya conocido no dispara el flujo de duplicado por nombre

- **GIVEN** una fuente de Drive con `file_id = F` ya ingerida
- **WHEN** el sync procesa un cambio del mismo archivo `F`
- **THEN** actualiza esa fuente y no evalúa colisión por nombre
- _Verificación pytest:_ `test_sync_matches_by_file_id_and_skips_name_duplicate_detection` — **a crear**

#### Scenario: una colisión de nombre se resuelve con sufijo, sin confirmación

- **GIVEN** una fuente manual llamada `Informe.pdf` en la collection
- **WHEN** el sync ingiere un archivo de Drive distinto también llamado `Informe.pdf`
- **THEN** crea la fuente con el nombre sufijado y la ingiere
- **AND** la corrida termina sin error y sin esperar confirmación
- _Verificación pytest:_ `test_sync_name_collision_resolves_by_suffix_without_confirmation` — **a crear**

#### Scenario: el sync nunca sobrescribe una fuente manual

- **GIVEN** una fuente manual con chunks activos y un archivo de Drive homónimo
- **WHEN** corre el sync
- **THEN** la fuente manual conserva sus chunks y su copia cruda
- **AND** no se invocó ningún camino de sobrescritura
- _Verificación pytest:_ `test_sync_never_overwrites_a_manual_source` — **a crear**
