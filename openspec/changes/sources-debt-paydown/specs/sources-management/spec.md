# Delta for sources-management

| Field | Value |
|---|---|
| Capability | `sources-management` |
| Base spec | `openspec/changes/web-source-upload-and-delete/specs/sources-management/spec.md` |
| Change | `sources-debt-paydown` |
| Design ref | `design.md` — D5, D6, D7, D8, D11, D12, D13, D14 |

## MODIFIED Requirements

### Requirement: source-config-fields-condicionales-por-tipo

`SourceConfigFields` DEBE ser una molécula de presentación pura que, dado el tipo de source activo, renderice exactamente los campos del discriminador de ese tipo:

- `google_drive` → `folder_id` (requerido)
- `openproject` → `project_identifier` + `api_url` (requeridos)
- `transcript` → `meeting_id` (requerido)
- `video` → `video_url` (requerido)
- `manual` → un input de archivo nativo + un select de `content_type` (opciones derivadas de una prop opcional `formats`, nunca hardcodeadas), que actúa como un OVERRIDE visible sobre el tipo derivado del archivo elegido. El select SIEMPRE DEBE ofrecer una opción vacía seleccionable — con una etiqueta que varía según haya o no formatos disponibles — de modo que un estado sin tipo determinado nunca se represente eligiendo por omisión la primera opción real de la lista.

DEBE aceptar `sourceType` y `onChange: (config) => void` exactamente como antes (de valores string, sin cambios para los 4 tipos no-manual), MÁS dos props nuevas y aditivas: `onFileChange?: (file: File | null) => void` y `selectedFileName?: string`. NO DEBE renderizar campos que pertenezcan a otro tipo. NO DEBE inventar campos ausentes del contrato del backend.

(Antes: la opción vacía del select de `manual` solo existía cuando `formats` estaba vacío; un estado sin selección no tenía ninguna opción coincidente y el navegador pintaba la primera opción real, contradiciendo el estado vacío subyacente. Ver design.md D13.)

#### Scenario: los campos de google_drive/openproject/transcript/video no cambian

- GIVEN `SourceConfigFields` montado con cualquiera de esos 4 tipos
- WHEN se inspecciona el DOM
- THEN renderizan exactamente los mismos campos que antes, sin que `onFileChange` intervenga

#### Scenario: manual muestra un input de archivo y un select de content_type con opción vacía siempre presente

- GIVEN `SourceConfigFields` montado con `sourceType="manual"`
- WHEN se inspecciona el DOM, con o sin `formats` disponibles
- THEN hay un input de archivo, un select de `content_type`, y el select tiene siempre una opción con valor vacío seleccionable

#### Scenario: elegir un archivo llama a onFileChange con la instancia File, nunca a onChange con un string de path

- GIVEN `SourceConfigFields` montado con `sourceType="manual"` y ambos callbacks mockeados
- WHEN el usuario elige un archivo
- THEN `onFileChange` recibe la instancia `File` y `onChange` nunca se llama con un string de path del filesystem

#### Scenario: el componente renderiza sin la prop formats

- GIVEN `SourceConfigFields` montado con `sourceType="manual"` y sin prop `formats`
- WHEN se inspecciona el DOM
- THEN renderiza sin romperse, con la opción vacía visible

#### Scenario: un archivo cuyo tipo no coincide con ningún formato del registro deja la opción vacía seleccionada, y el override sigue disponible

- GIVEN `SourceConfigFields` montado con `sourceType="manual"` y un archivo cuyo tipo MIME y extensión no coinciden con ningún `formats[].content_type`/`extensions`
- WHEN el usuario elige ese archivo
- THEN el select queda en la opción vacía y el usuario puede igualmente elegir cualquier opción del select para continuar

## ADDED Requirements

### Requirement: delete-timeout-bounded-dialog-and-no-auto-retry

`DeleteConfirmDialog` MUST NOT trap the user: while a delete is pending, dismissal MAY be blocked, but that block MUST end once the request's time bound is reached, without requiring any further user action. Any dismissal control (including the header close control) MUST be functionally enabled exactly when it appears enabled, and MUST appear visually disabled whenever it is not. When the delete times out, the dialog MUST show copy distinct from a confirmed server rejection (e.g. a 409/500) and MUST NOT claim the deletion did not happen — the source may already be gone server-side. The UI MUST NOT automatically re-issue the delete after a timeout; the user decides whether to retry.

#### Scenario: a hung delete becomes dismissible once its time bound elapses

- GIVEN a delete confirmation in flight that never receives a response
- WHEN the request's time bound elapses
- THEN the dialog becomes dismissible without further user action

#### Scenario: the close control never looks enabled while inert

- GIVEN a delete pending in the dialog
- WHEN the dialog is inspected
- THEN the close control is visibly disabled, and once the delete settles it is both visibly and functionally enabled

#### Scenario: a delete timeout renders honest, non-committal copy distinct from a server rejection

- GIVEN a delete that times out
- WHEN the dialog renders its error state
- THEN the copy states the outcome is unknown and never asserts the delete did not happen, and its text differs from the copy shown for a confirmed 409/500

#### Scenario: a timed-out delete is never retried automatically

- GIVEN a delete that has timed out
- WHEN no further user action occurs
- THEN no second delete request is issued automatically

### Requirement: upload-timeout-surfaces-distinct-non-committal-copy

When a source upload times out, `CreateSourceForm` MUST render copy that is distinguishable from a confirmed server rejection (4xx/5xx) and that does not assert the file was not uploaded — the file, source row, and ingestion job may already exist server-side.

#### Scenario: an upload timeout renders honest, non-committal copy

- GIVEN an upload whose request times out before any server response
- WHEN the form renders its error state
- THEN the copy states the outcome is unknown and never claims the upload did not happen

#### Scenario: an upload timeout is visibly distinct from a rejected upload

- GIVEN one upload that times out and one that is rejected with a 413/415/422
- WHEN each error is rendered
- THEN the two messages are textually distinct

### Requirement: failed-source-shows-reason-and-correlation-id

A source row in status `failed` MUST show a failure reason drawn from a closed, predefined set of user-facing messages, plus a correlation identifier the user can reference when asking for help. The row MUST NOT display an exception string, an HTTP-like status code, a file path, or any other server-internal detail. A failure that does not match any known reason MUST degrade to a generic message rather than showing nothing or raw data.

#### Scenario: a classified failure shows its mapped reason and a correlation id

- GIVEN a source in status `failed` with a recognized failure class
- WHEN the row is rendered
- THEN it shows the corresponding closed-set message and a correlation identifier

#### Scenario: an unclassified failure degrades to generic copy, never raw internals

- GIVEN a source in status `failed` with a failure class outside the known set
- WHEN the row is rendered
- THEN it shows the generic fallback message and a correlation identifier, and no raw exception text, status code, or internal path appears anywhere in the DOM

### Requirement: create-source-form-populates-derived-fields-from-file

Selecting a file for a `manual` source MUST populate what can be derived from it. The `content_type` override MUST reflect the type derived from the file whenever one can be determined. The `name` field MUST be filled from the file's original name — diacritics preserved, extension stripped — but only when `name` is currently empty; a non-empty `name` MUST NEVER be overwritten by a later file selection.

#### Scenario: selecting a file with a recognizable type populates the content type

- GIVEN an empty `manual` form
- WHEN the user selects a file whose type is recognized by the registry
- THEN the content-type control reflects that derived type

#### Scenario: selecting a file with an empty name field fills the name from the filename

- GIVEN a `manual` form with an empty `name` field
- WHEN the user selects a file named with diacritics and an extension
- THEN `name` is filled with the file's display name, diacritics intact and extension removed

#### Scenario: a typed name is never overwritten by a later file selection

- GIVEN a `manual` form where the user has typed a `name`
- WHEN the user selects a different file
- THEN the typed `name` is unchanged

### Requirement: create-source-form-clean-state-across-submits

`CreateSourceForm` MUST be immediately usable for a second submit after a successful one, and MUST NOT retain feedback from a prior attempt across a source-type change. No control MUST ever display a value the component's state does not hold. Neither a success banner nor an error banner from a previous submit MUST remain visible after the user starts a new attempt (a new file selection, a type change, or a subsequent successful submit).

#### Scenario: a second manual upload right after a successful one succeeds without a stale required-field error

- GIVEN a successful manual upload just completed
- WHEN the user selects a second file and submits immediately
- THEN the submit succeeds without any control showing an unrequested "required" error for a field the new file already resolved

#### Scenario: switching source type clears a previous error banner

- GIVEN a failed submit showing an error banner
- WHEN the user switches to a different source type and back
- THEN no error banner from the previous attempt remains visible

#### Scenario: switching source type clears a previous success banner

- GIVEN a successful submit showing a success banner with the created source's identifier
- WHEN the user switches to a different source type
- THEN no success banner carrying the previous identifier remains visible
