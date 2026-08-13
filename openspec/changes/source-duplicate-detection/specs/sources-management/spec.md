# Delta for sources-management

Base: `openspec/specs/sources-management/spec.md`. El requirement de abajo se copia COMPLETO
desde esa spec merge (incluida la nota de restauración archivada y sus 7 scenarios originales)
y luego se edita — ninguna cláusula ni scenario original se elimina.

## MODIFIED Requirements

### Requirement: create-source-form-validacion-cliente-espeja-discriminador

`CreateSourceForm` DEBE integrar `SourceTypeSelector` y `SourceConfigFields`, validar del lado
del cliente que estén presentes todos los campos requeridos por el discriminador activo antes
del submit, y mostrar errores inline sin disparar ninguna llamada HTTP cuando no lo están. Para
`google_drive`/`openproject`/`transcript`/`video` esto no cambia. Para `manual`, los campos
requeridos pasan a ser `content_type` más un archivo seleccionado (sin campo de texto
`filename`); con un submit válido DEBE llamar a la mutación de upload (`FormData`) en lugar de
a la mutación JSON de creación — los otros 4 tipos siguen llamando a la mutación JSON sin
cambios.

El formulario DEBE incluir un campo `name: str` (requerido para todos los tipos) y un botón de
submit. Esta validación es defensiva — el backend con 422 RFC 7807 es la autoridad final.

NO DEBE hacer `fetch` directo — DEBE aceptar una prop `onSubmit: (payload: CreateSourceRequest) => void`
o integrar la mutación solo vía la prop o la inyección del hook (para poder mockear en tests).
El componente DEBE ser testeable en aislamiento con las mutaciones mockeadas.

El tipo `CreateSourceRequest` en `types/api.ts` DEBE espejar el schema Pydantic del backend:
`{ name: string; config: SourceConfig }` donde `SourceConfig` es la union discriminada.

(Antes: `manual` validaba `filename`+`content_type` de texto no vacíos y siempre enviaba por la
mutación JSON de creación. Reemplazado porque `manual` ahora es solo por upload — ver
design.md D5/D11.)

> **RESTAURADO / ADAPTADO AL ARCHIVAR.** Los tres párrafos que van desde *"El formulario DEBE
> incluir un campo `name`…"* hasta *"…la union discriminada"* provienen de
> `openspec/changes/bloque-6-frontend/specs/sources-management/spec.md:142-154`; el bloque
> `MODIFIED` de `web-source-upload-and-delete` los omitió por completo. La cláusula que prohíbe
> `fetch` directo (`:149-151`) es la frontera arquitectónica del organismo: sin ella, la spec
> permite silenciosamente un `fetch` desde `CreateSourceForm`. La cláusula de
> `CreateSourceRequest` (`:153-154`) es el contrato de tipos con el backend.
>
> Única adaptación al restaurar, para no contradecir al delta: donde la base decía *"integrar
> `useCreateSource` solo vía la prop o la inyección del hook"* y *"testeable … con
> `useCreateSource` mockeado"*, aquí se dice **"la mutación"** / **"las mutaciones"** en plural,
> porque desde `web-source-upload-and-delete` el camino `manual` usa `useUploadSource` y los
> otros 4 `useCreateSource`. El invariante restaurado —sin `fetch` directo, hook inyectable y
> mockeable— es idéntico.

Cuando el submit recibe una respuesta HTTP 409 de conflicto de nombre duplicado (capability
`source-duplicate-detection`), `CreateSourceForm` MUST transicionar a un estado de decisión:
MUST renderizar la molécula `DuplicateNameDialog` con los datos del conflicto (nombre
existente, `source_type`, disponibilidad de overwrite, nombre sugerido con sufijo) en lugar de
tratarlo como un error genérico de `submitErrorMessageFor`. Confirmar la opción de
sobrescritura (cuando esté disponible) MUST reenviar la mutación de upload indicando la fuente
existente como destino de sobrescritura; confirmar la opción de nueva versión MUST reenviar la
misma mutación con el nombre sufijado sugerido por el servidor.

(Previously: un 409 no tenía rama propia y hubiera caído en el mensaje de error genérico de
`submitErrorMessageFor`, `CreateSourceForm.tsx:129-153`.)

#### Scenario: los 4 tipos no-manual validan y envían exactamente como antes

- GIVEN `CreateSourceForm` con `sourceType` en cualquiera de los 4 tipos no-manual y campos válidos
- WHEN el usuario envía el formulario
- THEN se llama a la mutación JSON de creación con la misma forma de payload que antes de este cambio

#### Scenario: submit sin name muestra error de validación sin llamar al hook

- **GIVEN** `CreateSourceForm` montado con `useCreateSource` mockeado
- **AND** el campo `name` vacío y `sourceType="google_drive"` con `folder_id` completo
- **WHEN** el usuario hace click en el botón de submit
- **THEN** aparece un mensaje de error indicando que `name` es requerido
- **AND** la mutación mockeada NO es llamada
- _Verificación vitest:_ `test_create_source_form_shows_name_required_error`

#### Scenario: submit sin campo requerido del tipo activo muestra error sin llamar al hook

- **GIVEN** `CreateSourceForm` con `sourceType="openproject"` y `name` completo
- **AND** `project_identifier` completo pero `api_url` vacío
- **WHEN** el usuario hace click en submit
- **THEN** aparece un mensaje de error indicando que `api_url` es requerido
- **AND** la mutación mockeada NO es llamada
- _Verificación vitest:_ `test_create_source_form_shows_config_field_required_error`

#### Scenario: submit con datos válidos llama al hook con el payload correcto

- **GIVEN** `CreateSourceForm` con `useCreateSource` mockeado como `{ mutate: vi.fn(), isPending: false }`
- **AND** `name="Carpeta Beats"`, `sourceType="google_drive"`, `folder_id="1AbCdEfGh"`
- **WHEN** el usuario hace click en submit
- **THEN** `mutate` es llamado exactamente una vez con:
  ```json
  { "name": "Carpeta Beats", "config": { "type": "google_drive", "folder_id": "1AbCdEfGh" } }
  ```
- _Verificación vitest:_ `test_create_source_form_calls_mutate_with_correct_payload`

#### Scenario: botón de submit muestra estado de carga mientras la mutación está pendiente

- **GIVEN** `CreateSourceForm` con `useCreateSource` mockeado como `{ mutate: vi.fn(), isPending: true }`
- **WHEN** se inspecciona el DOM
- **THEN** el botón de submit está deshabilitado o muestra un indicador de carga (spinner/texto)
- _Verificación vitest:_ `test_create_source_form_disables_submit_while_pending`

#### Scenario: un submit manual sin archivo seleccionado muestra error y no llama a ninguna mutación

- GIVEN `sourceType="manual"`, `content_type` seleccionado, pero ningún archivo elegido
- WHEN el usuario envía el formulario
- THEN un error inline indica que el archivo es requerido y no se llama a ninguna de las dos mutaciones

#### Scenario: un submit manual con content_type y archivo llama a la mutación de upload, no a la JSON

- GIVEN `sourceType="manual"`, un `content_type` seleccionado y un archivo elegido
- WHEN el usuario envía el formulario
- THEN se llama a la mutación de upload con un `FormData` que contiene `name`, `content_type` y el archivo — la mutación JSON de creación nunca se llama

#### Scenario: un 409 de conflicto abre el diálogo de decisión en lugar de un mensaje de error

- GIVEN `CreateSourceForm` con la mutación de upload mockeada para fallar con `ApiError(status=409)` y el payload de conflicto
- WHEN el usuario envía el formulario
- THEN se renderiza `DuplicateNameDialog` con los datos del conflicto, no un mensaje de `submitErrorMessageFor`
- _Verificación vitest:_ `test_create_source_form_opens_duplicate_dialog_on_409`

#### Scenario: confirmar sobrescritura reenvía la mutación apuntando a la fuente existente

- GIVEN `DuplicateNameDialog` abierto con overwrite disponible
- WHEN el usuario confirma sobrescribir
- THEN la mutación de upload se reenvía indicando el `source_id` existente como destino de sobrescritura
- _Verificación vitest:_ `test_create_source_form_confirm_overwrite_resubmits_targeting_existing_source`

#### Scenario: confirmar nueva versión reenvía con el nombre sugerido por el servidor

- GIVEN `DuplicateNameDialog` abierto con el nombre sugerido "Informe (2)"
- WHEN el usuario confirma guardar como nueva versión
- THEN la mutación se reenvía con `name = "Informe (2)"`
- _Verificación vitest:_ `test_create_source_form_confirm_suffix_resubmits_with_suggested_name`

---

## ADDED Requirements

### Requirement: duplicate-name-dialog-molecule-pura-controlada

`DuplicateNameDialog` MUST ser una molécula pura totalmente controlada (mismo patrón que
`DeleteConfirmDialog`): recibe todo por props (`open`, `existingName`, `existingSourceType`,
`overwriteAvailable`, `suggestedName`, `onConfirmOverwrite`, `onConfirmSuffix`, `onOpenChange`,
`isPending`, `hasError`) y emite eventos — MUST NOT hacer `fetch` ni poseer estado de mutación
propio. `CreateSourceForm` MUST ser el dueño exclusivo del estado de conflicto y de las dos
mutaciones posibles.

#### Scenario: el diálogo no ofrece sobrescribir cuando el backend no la ofreció

- GIVEN `DuplicateNameDialog` montado con `overwriteAvailable={false}`
- WHEN se inspecciona el DOM
- THEN no existe ningún control de "sobrescribir", solo el de "guardar como nueva versión"
- _Verificación vitest:_ `test_duplicate_dialog_hides_overwrite_when_unavailable`

#### Scenario: el diálogo no hace llamadas HTTP propias

- GIVEN el código fuente de `DuplicateNameDialog.tsx`
- WHEN se analiza con linter de imports
- THEN no importa `lib/api/client` ni realiza `fetch`
- _Verificación vitest:_ `test_duplicate_dialog_does_not_import_api_client_directly`

### Requirement: precheck-cliente-no-autoritativo-via-cache-de-usesources

`CreateSourceForm` SHOULD consultar la lista de nombres cacheada por `useSources`
(`["sources", projectId]`) para abrir `DuplicateNameDialog` instantáneamente, con la misma
comparación trim/case-insensitive de la capability `source-duplicate-detection`, antes de que
la solicitud llegue al servidor. Este pre-chequeo MUST NOT tratarse como autoritativo: el
servidor sigue siendo la única fuente de verdad, y un 409 real del servidor MUST abrir el mismo
diálogo incluso si el pre-chequeo local no detectó nada (caché con `staleTime` de 5 min).

#### Scenario: un nombre marcado libre localmente igual puede ser rechazado por el servidor

- GIVEN el caché de `useSources` sin el nombre "Informe" (creado por otro usuario después de la última carga)
- WHEN el usuario envía "Informe" y el servidor responde 409
- THEN `DuplicateNameDialog` se abre igualmente con los datos del 409 del servidor
- _Verificación vitest:_ `test_create_source_form_server_409_overrides_stale_client_cache`

#### Scenario: un nombre presente en el caché abre el diálogo antes de cualquier llamada de red

- GIVEN el caché de `useSources` con el nombre "Informe" ya presente
- WHEN el usuario escribe "informe" y hace submit
- THEN `DuplicateNameDialog` se abre sin que se haya invocado la mutación de creación/upload
- _Verificación vitest:_ `test_create_source_form_client_precheck_opens_dialog_without_network_call`
