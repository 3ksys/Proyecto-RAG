# Delta for sources-management

| Field | Value |
|---|---|
| Capability | `sources-management` |
| Base spec | `openspec/changes/bloque-6-frontend/specs/sources-management/spec.md` |
| Change | `web-source-upload-and-delete` |
| Design ref | `design.md` — D10, D11, D13, CF-4, and the `api-endpoints` delta (formats/upload/delete endpoints) |

## MODIFIED Requirements

### Requirement: source-config-fields-condicionales-por-tipo

`SourceConfigFields` DEBE ser una molécula de presentación pura que, dado el tipo de source activo, renderice exactamente los campos del discriminador de ese tipo:

- `google_drive` → `folder_id` (requerido)
- `openproject` → `project_identifier` + `api_url` (requeridos)
- `transcript` → `meeting_id` (requerido)
- `video` → `video_url` (requerido)
- `manual` → un select de `content_type` (opciones derivadas de una prop opcional `formats`, nunca hardcodeadas) + un input de archivo nativo

DEBE aceptar `sourceType` y `onChange: (config) => void` exactamente como antes (de valores string, sin cambios para los 4 tipos no-manual), MÁS dos props nuevas y aditivas: `onFileChange?: (file: File | null) => void` y `selectedFileName?: string`. NO DEBE renderizar campos que pertenezcan a otro tipo. NO DEBE inventar campos ausentes del contrato del backend.

(Antes: `manual` renderizaba dos inputs de texto libre, `filename` y `content_type`. Reemplazado porque el texto libre no puede transportar los bytes del archivo — ver design.md D11/SEV-004.)

#### Scenario: los campos de google_drive/openproject/transcript/video no cambian

- GIVEN `SourceConfigFields` montado con cualquiera de esos 4 tipos
- WHEN se inspecciona el DOM
- THEN renderizan exactamente los mismos campos que antes, sin que `onFileChange` intervenga

#### Scenario: manual muestra un select de content_type y un input de archivo, no campos de texto libre

- GIVEN `SourceConfigFields` montado con `sourceType="manual"`
- WHEN se inspecciona el DOM
- THEN hay un select de `content_type` y un input de archivo, y no hay inputs de texto `filename`/`content_type`

#### Scenario: elegir un archivo llama a onFileChange con la instancia File, nunca a onChange con un string de path

- GIVEN `SourceConfigFields` montado con `sourceType="manual"` y ambos callbacks mockeados
- WHEN el usuario elige un archivo
- THEN `onFileChange` recibe la instancia `File` y `onChange` nunca se llama con un string de path del filesystem

#### Scenario: el componente renderiza sin la prop formats

- GIVEN `SourceConfigFields` montado con `sourceType="manual"` y sin prop `formats`
- WHEN se inspecciona el DOM
- THEN renderiza sin romperse (un select vacío o deshabilitado es aceptable)

---

### Requirement: create-source-form-validacion-cliente-espeja-discriminador

`CreateSourceForm` DEBE integrar `SourceTypeSelector` y `SourceConfigFields`, validar del lado del cliente que estén presentes todos los campos requeridos por el discriminador activo antes del submit, y mostrar errores inline sin disparar ninguna llamada HTTP cuando no lo están. Para `google_drive`/`openproject`/`transcript`/`video` esto no cambia. Para `manual`, los campos requeridos pasan a ser `content_type` más un archivo seleccionado (sin campo de texto `filename`); con un submit válido DEBE llamar a la mutación de upload (`FormData`) en lugar de a la mutación JSON de creación — los otros 4 tipos siguen llamando a la mutación JSON sin cambios.

(Antes: `manual` validaba `filename`+`content_type` de texto no vacíos y siempre enviaba por la mutación JSON de creación. Reemplazado porque `manual` ahora es solo por upload — ver design.md D5/D11.)

#### Scenario: los 4 tipos no-manual validan y envían exactamente como antes

- GIVEN `CreateSourceForm` con `sourceType` en cualquiera de los 4 tipos no-manual y campos válidos
- WHEN el usuario envía el formulario
- THEN se llama a la mutación JSON de creación con la misma forma de payload que antes de este cambio

#### Scenario: un submit manual sin archivo seleccionado muestra error y no llama a ninguna mutación

- GIVEN `sourceType="manual"`, `content_type` seleccionado, pero ningún archivo elegido
- WHEN el usuario envía el formulario
- THEN un error inline indica que el archivo es requerido y no se llama a ninguna de las dos mutaciones

#### Scenario: un submit manual con content_type y archivo llama a la mutación de upload, no a la JSON

- GIVEN `sourceType="manual"`, un `content_type` seleccionado y un archivo elegido
- WHEN el usuario envía el formulario
- THEN se llama a la mutación de upload con un `FormData` que contiene `name`, `content_type` y el archivo — la mutación JSON de creación nunca se llama

## ADDED Requirements

### Requirement: use-upload-source-mutation-multipart

`useUploadSource` MUST be a TanStack Query mutation that builds a `FormData` (`name`, `content_type`, `file`) and posts it to the upload endpoint via `lib/api/client.ts`, without the caller setting a `Content-Type` header. It MUST return `{source_id, job_id, status}` on success and relay an `ApiError` (413/415/422/403/401) on failure.

#### Scenario: successful upload returns the created identifiers

- GIVEN a mocked client returning 201 with `{source_id, job_id, status:"queued"}`
- WHEN `useUploadSource`'s mutate is called with a name, content_type, and file
- THEN the client is called with the corresponding `FormData` and the mutation resolves to those identifiers

#### Scenario: an oversize-body error propagates as an ApiError

- GIVEN the client mock returns a 413 problem+json body
- WHEN the mutation is called
- THEN `onError` receives an `ApiError` with `status === 413`

---

### Requirement: use-supported-formats-query

`useSupportedFormats` MUST be a TanStack Query hook that GETs the formats endpoint and exposes `{formats, max_bytes}`. `SourceConfigFields`' manual `content_type` options MUST come only from this hook's result — no MIME type MUST be hardcoded in frontend source.

#### Scenario: format options come from the hook, not from a hardcoded list

- GIVEN `useSupportedFormats` mocked to return two formats
- WHEN `SourceConfigFields` renders the manual branch
- THEN exactly those two options appear in the select, and no other MIME type appears

---

### Requirement: delete-affordance-gated-by-delete-tier

`SourceList` MUST accept an optional `onRequestDelete?: (sourceId) => void` prop; a delete control MUST render only when this prop is supplied, otherwise the component stays exactly as before (no delete control). `SourcesPanel` MUST own the delete flow: a `useCan("DELETE", projectId)` check, `DeleteConfirmDialog` open/close state, and the `useDeleteSource` mutation. The delete control MUST be visible only when `useCan("DELETE", …)` is true (`org_admin`/`project_manager`) and MUST stay absent — not merely disabled — for every other role, including `analyst`/`qa` who hold `Action.WRITE` but not `Action.DELETE`.

#### Scenario: analyst, qa, and viewer see no delete affordance

- GIVEN `useCan("DELETE", …)` mocked to `false`
- WHEN `SourcesPanel` renders its source list
- THEN no delete button or dialog trigger is present in the DOM

#### Scenario: project_manager or org_admin sees the delete affordance and can confirm it

- GIVEN `useCan("DELETE", …)` mocked to `true`
- WHEN the user clicks delete on a row and confirms in `DeleteConfirmDialog`
- THEN `useDeleteSource` is called with that row's source id

#### Scenario: a delete error keeps the dialog open and does not invalidate the list

- GIVEN `useDeleteSource` mocked to fail
- WHEN the user confirms a delete
- THEN the dialog stays open and the sources list query is not invalidated

#### Scenario: a delete success invalidates the list and the row disappears

- GIVEN `useDeleteSource` mocked to succeed
- WHEN the user confirms a delete
- THEN the sources list query is invalidated and the deleted row is gone from a subsequent render

---

### Requirement: source-list-keyed-by-source-id

`SourceList` MUST key and reference each row by the source's `id` field (added to the list response by the `api-endpoints` delta) instead of a `name`+`type` composite key.

#### Scenario: rows are keyed and referenced by id

- GIVEN a list of sources including two with the same `name` and `type` but different ids
- WHEN `SourceList` renders and the user requests deletion of one row
- THEN `onRequestDelete` is called with that row's actual `id`, not a derived composite key
