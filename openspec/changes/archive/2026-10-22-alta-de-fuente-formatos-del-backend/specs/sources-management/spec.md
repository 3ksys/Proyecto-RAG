# Delta for sources-management

Base: `openspec/specs/sources-management/spec.md`. Carril **Chico** (sin migración, sin capability
nueva, sin auth/RLS): spec delta + tasks inline, sin `proposal` ni `design`.

**Problema (UAT-54777, OpenProject 54777).** El alta de fuente por Área (`NewAreaSourceModal`) solo
acepta `.csv`: hardcodea la extensión, `content_type = "text/csv"` y un tope de 5 MB, y nunca consulta
`GET /collections/{collection_id}/sources/formats`. El backend ya registra PDF, DOCX, TXT, Markdown,
JSON, XLSX y CSV (`api/schemas/formats.py`, `_FORMAT_META`), con tope global de 25 MiB y topes propios
de 12 MiB (XLSX), 6 MiB (JSON) y 6 MiB (CSV).

**Decisión.** El modal consume `useSupportedFormats` con la colección que resuelven Área + Tipo de
carpeta, valida extensión y tope **por formato**, envía el `content_type` del formato que matcheó y
deriva todo el texto de la respuesta. Si la consulta falla, no hay lista por defecto: el submit queda
deshabilitado. Sin cambios de backend. `.doc`, `.xls` y `.pptx` siguen sin soporte (pendientes I-07 e
I-01 de `docs/planning/pendientes.md`).

**MUST colgado corregido.** El único texto normativo que nombraba el comportamiento viejo es el
escenario "el botón "+ Nueva fuente" abre el modal V2" de `alta-por-conector-retenida-sin-punto-de-entrada`
("dropzone de `.csv`"). Se modifica el bloque entero; la única línea que cambia es esa.

## MODIFIED Requirements

### Requirement: alta-por-conector-retenida-sin-punto-de-entrada

**Decisión de producto (2026-09-07)**: el botón "+ Nueva fuente" de `/sources` MUST abrir
`NewAreaSourceModal` (alta por Área + Tipo de carpeta, el flujo V2). El flujo de alta por
conector (`CreateSourceModal`/`CreateSourceForm`, con `SourceConfigFields` y
`SourceTypeSelector` seleccionando entre los 5 valores de `SourceType`) MUST permanecer en el
código — no se borra ningún archivo, tipo ni componente — pero durante este ciclo MUST NOT tener
ningún punto de entrada montado en ninguna pantalla de producción. La razón es que la integración
con Google Drive y la vinculación de carpetas para automatizar la ingesta de fuentes se resuelven
en un módulo aparte, todavía no diseñado; el flujo por conector vuelve a ser alcanzable cuando ese
módulo aterrice y decida cómo se dispara.

Los siguientes nueve requirements de esta misma capability siguen siendo **verdaderos sobre el
componente que describen** — nada de su contrato cambió — pero ninguno de ellos hoy tiene un
call site de producción que los ejercite fuera de sus propios tests:

- `source-type-selector-renderiza-cinco-tipos`
- `source-config-fields-condicionales-por-tipo`
- `create-source-form-validacion-cliente-espeja-discriminador`
- `duplicate-name-dialog-molecule-pura-controlada`
- `precheck-cliente-no-autoritativo-via-cache-de-usesources`
- `use-create-source-mutation-http`
- `alta-de-fuente-gateada-por-permiso-nombrado` (RENAMED de `rbac-viewer-no-ve-el-form` en este
  mismo delta — ver nota debajo)
- `create-source-form-populates-derived-fields-from-file`
- `create-source-form-clean-state-across-submits`

MUST NOT borrarse ninguno de los nueve, ni sus tests, mientras este requirement esté vigente:
retirarlos exigiría su propio delta que declare la capability (o la parte de ella) como REMOVED,
no un barrido de código muerto oportunista.

> **`alta-de-fuente-gateada-por-permiso-nombrado` se cumple por accidente mientras este
> requirement esté vigente.** Ese requirement exige que el formulario de alta por conector esté
> ausente del DOM para quien no tenga el permiso nombrado — y hoy está ausente del DOM para
> **cualquier** usuario, tenga o no el permiso, porque ninguna pantalla lo monta. El gate por
> permiso sigue implementado y sus tests unitarios (que renderizan el componente directamente,
> no la página) lo siguen verificando de forma aislada, pero la propiedad end-to-end que ese
> requirement describe ("sin el permiso, el usuario no ve el botón/form en la pantalla real") no
> tiene hoy ningún escenario de página que la ejercite, porque no hay botón en ninguna pantalla
> real que abra ese formulario. Esto deja de ser cierto en cuanto el módulo futuro monte un punto
> de entrada.

#### Scenario: el botón "+ Nueva fuente" abre el modal V2, no el flujo por conector

- **GIVEN** la página `/sources` renderizada para el sujeto Admin, el único que tiene el control de alta
  (`alta-de-fuente-gateada-por-permiso-nombrado`)
- **WHEN** el usuario hace click en "Nueva fuente"
- **THEN** se abre `NewAreaSourceModal` (selects de Área y Tipo de carpeta, zona de carga de archivo)
- **AND** NO se abre `CreateSourceModal` ni se renderiza `SourceTypeSelector`
- _Verificación vitest:_ `test_sources_page_nueva_fuente_button_opens_the_new_area_source_modal`

#### Scenario: el flujo por conector sigue existiendo y sigue siendo importable

- **GIVEN** el código fuente de `apps/frontend/components/organisms/`
- **WHEN** se listan los archivos
- **THEN** `CreateSourceModal.tsx`, `CreateSourceForm.tsx`, `SourceConfigFields.tsx` y
  `SourceTypeSelector.tsx` siguen presentes, y ninguno fue borrado
- **AND** ninguna página de `app/(app)/**` los importa
- _Verificación:_ grep manual de `import.*CreateSourceModal` sobre `app/(app)/`, cero resultados
  de producción (solo el propio archivo del componente y sus tests)

## ADDED Requirements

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

Los formatos que el backend no registra (`.doc`, `.xls`, `.pptx`) quedan fuera por construcción:
no figuran en la respuesta y por lo tanto no figuran en el texto ni pasan la validación.

#### Scenario: PDF, DOCX y XLSX se aceptan y se suben con su content_type

- **GIVEN** Área y Tipo de carpeta elegidos y los formatos del backend cargados
- **WHEN** el usuario adjunta un `.pdf`, un `.docx` o un `.xlsx` dentro de su tope y envía
- **THEN** la mutación de upload recibe el `content_type` del formato correspondiente
  (`application/pdf`, el de Word, el de Excel), nunca `text/csv`
- _Verificación vitest:_ `test_new_area_source_modal_uploads_pdf_docx_and_xlsx_with_their_own_content_type`

#### Scenario: una extensión no registrada se rechaza nombrando las aceptadas

- **GIVEN** los formatos del backend cargados
- **WHEN** el usuario adjunta un `.doc` o un `.pptx`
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
- **THEN** lista las extensiones recibidas, el tope global y los topes propios que difieren, y no
  contiene el texto fijo "Solo archivos .csv"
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
