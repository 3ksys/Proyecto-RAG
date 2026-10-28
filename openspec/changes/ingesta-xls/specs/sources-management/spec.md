# Delta for sources-management

Base: `openspec/specs/sources-management/spec.md`. Cambio `ingesta-xls` (carril **Medio**).

**MUST colgado corregido.** `alta-por-area-valida-contra-los-formatos-del-backend` nombra `.xls`
como formato no registrado "por construcción". Con `XLSParser` registrado eso deja de ser verdad.
Se modifica el bloque entero; cambian el párrafo de formatos no registrados (`.xls` sale; `.doc` y
`.mp4` siguen como ejemplos, `.doc` pendiente en I-07) y se agrega un escenario para `.xls`. El
modal no cambia: sigue derivando todo de `GET .../sources/formats`. El espejo de formatos del test
(`BACKEND_FORMATS` en `NewAreaSourceModal.test.tsx`) ya estaba desactualizado —no tiene `.pptx`— y
se corrige agregando `.pptx` y `.xls`.

## MODIFIED Requirements

### Requirement: alta-por-area-valida-contra-los-formatos-del-backend

`NewAreaSourceModal` MUST obtener los formatos aceptados de
`GET /collections/{collection_id}/sources/formats` mediante `useSupportedFormats`, con el
`collection_id` que resuelven "Área + Tipo de carpeta" (el mismo de la ruta de upload). La lista de
formatos, sus extensiones, sus `content_type` y sus topes de tamaño MUST salir de esa respuesta; el
componente MUST NOT hardcodear ninguna extensión, `content_type` ni tope.

- Un archivo es válido si su extensión (sin distinguir mayúsculas) figura en las `extensions` de
  algún formato y su tamaño es menor o igual al `max_bytes` **de ese formato** (no el `max_bytes`
  global, que es mayor o igual).
- El upload MUST enviar el `content_type` del formato que matcheó la extensión.
- La validación MUST recalcularse cuando llegan los formatos o cambia la colección: un archivo
  elegido antes de que los formatos estén disponibles se valida en cuanto llegan.
- El botón "Crear fuente" MUST permanecer deshabilitado mientras los formatos no estén cargados o el
  archivo no sea válido.
- El rechazo por extensión MUST nombrar las extensiones aceptadas. El texto de ayuda de la zona de
  carga MUST listar las extensiones y el tope global, y nombrar el tope propio de cada formato cuyo
  tope difiera del global.
- Si la consulta de formatos falla, el modal MUST mostrar un error que no afirme qué formatos se
  aceptan y MUST mantener el submit deshabilitado. MUST NOT caer en silencio a una lista por defecto.

Los formatos que el backend no registra (por ejemplo `.doc` o `.mp4`) quedan fuera por
construcción: no figuran en la respuesta y por lo tanto no figuran en el texto ni pasan la validación.
`.pptx` está registrado desde `ingesta-pptx`, y `.xls` y `.xlt` desde `ingesta-xls` (con su propio
tope de 12 MiB); entran por la misma vía que el resto, sin cambios en el modal.

#### Scenario: PDF, DOCX y XLSX se aceptan y se suben con su content_type

- **GIVEN** Área y Tipo de carpeta elegidos y los formatos del backend cargados
- **WHEN** el usuario adjunta un `.pdf`, un `.docx` o un `.xlsx` dentro de su tope y envía
- **THEN** la mutación de upload recibe el `content_type` del formato correspondiente
  (`application/pdf`, el de Word, el de Excel), nunca `text/csv`
- _Verificación vitest:_ `test_new_area_source_modal_uploads_pdf_docx_and_xlsx_with_their_own_content_type`

#### Scenario: un .xls se acepta y se sube con application/vnd.ms-excel

- **GIVEN** Área y Tipo de carpeta elegidos y los formatos del backend cargados
- **WHEN** el usuario adjunta un `.xls` de 11 MiB y envía
- **THEN** la mutación de upload recibe `application/vnd.ms-excel`, nunca el `content_type` de
  `.xlsx`
- _Verificación vitest:_ `test_new_area_source_modal_uploads_an_xls_with_the_ms_excel_content_type`

#### Scenario: una extensión no registrada se rechaza nombrando las aceptadas

- **GIVEN** los formatos del backend cargados
- **WHEN** el usuario adjunta un `.doc` o un `.mp4`
- **THEN** aparece un error que lista las extensiones aceptadas y el submit queda deshabilitado
- _Verificación vitest:_ `test_new_area_source_modal_rejects_an_unregistered_extension_listing_the_accepted_ones`

#### Scenario: el tope es el del formato, no el global

- **GIVEN** formatos con tope global 25 MiB y tope propio de `.xlsx` 12 MiB
- **WHEN** el usuario adjunta un `.xlsx` de 12 MiB + 1 byte, y por separado un `.pdf` de 20 MiB
- **THEN** el `.xlsx` se rechaza nombrando 12 MiB y el `.pdf` se acepta
- _Verificación vitest:_ `test_new_area_source_modal_enforces_the_cap_of_the_matched_format`

#### Scenario: el texto de ayuda sale de los formatos

- **GIVEN** los formatos del backend cargados
- **WHEN** se renderiza la zona de carga
- **THEN** lista las extensiones recibidas (`.pptx`, `.xls` y `.xlt` incluidas), el tope global y
  los topes propios que difieren (`.xls: 12 MiB` incluido), y no contiene el texto fijo
  "Solo archivos .csv"
- _Verificación vitest:_ `test_new_area_source_modal_derives_the_dropzone_copy_from_the_formats`

#### Scenario: un archivo elegido antes de los formatos se valida cuando llegan

- **GIVEN** un archivo `.doc` adjuntado antes de elegir Área y Tipo de carpeta
- **WHEN** se eligen Área y Tipo de carpeta y llegan los formatos
- **THEN** aparece el rechazo y el submit queda deshabilitado
- _Verificación vitest:_ `test_new_area_source_modal_revalidates_a_file_chosen_before_the_formats_arrived`

#### Scenario: submit deshabilitado hasta que cargan los formatos

- **GIVEN** Área y Tipo de carpeta elegidos y un `.csv` adjuntado, con la consulta de formatos en curso
- **WHEN** se renderiza el modal
- **THEN** el submit está deshabilitado
- _Verificación vitest:_ `test_new_area_source_modal_keeps_submit_disabled_until_the_formats_load`

#### Scenario: si la consulta de formatos falla, no se adivina

- **GIVEN** Área y Tipo de carpeta elegidos y la consulta de formatos en error
- **WHEN** el usuario adjunta un `.csv`
- **THEN** se muestra un error de formatos no disponibles, el submit queda deshabilitado y no se
  ofrece ninguna lista de extensiones
- _Verificación vitest:_ `test_new_area_source_modal_keeps_submit_disabled_when_the_formats_fail`

#### Scenario: un 413 del servidor nombra el tamaño y no invita a reintentar

- **GIVEN** un archivo que pasa la validación del modal (el tope global del backend acota el cuerpo
  multipart completo, así que un archivo a pocos bytes del tope puede superarlo igual)
- **WHEN** el upload falla con HTTP 413
- **THEN** el error dice que el archivo supera el tamaño máximo que acepta el servidor y NO invita a
  "Intentá de nuevo"; el resto de los errores conserva su texto
- _Verificación vitest:_ `test_new_area_source_modal_shows_a_size_message_without_retry_on_413`
