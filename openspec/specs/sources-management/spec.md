# Spec: sources-management

> **Producido al archivar.** Esta spec es el resultado del merge de los deltas de tres cambios,
> aplicados en este orden (no negociable — invertir los dos últimos regresaría el mandato de la
> opción vacía siempre presente y el scenario de MIME no reconocido a un texto más débil):
>
> ```
> bloque-6-frontend  →  web-source-upload-and-delete  →  sources-debt-paydown
> ```
>
> | Cambio | `ADDED` | `MODIFIED` | `REMOVED` |
> |---|---|---|---|
> | `bloque-6-frontend` | 8 | — | — |
> | `web-source-upload-and-delete` | 4 | 2 | — |
> | `sources-debt-paydown` | 5 | 1 | — |
> | **Total** | **17 requirements** | | |
>
> **AVISO DE DELTA DESTRUCTIVO** (regla `openspec/config.yaml:66` — "Advertir antes de mergear
> deltas destructivos"): de los 3 bloques `MODIFIED` de esta capability, **dos** son reescrituras
> condensadas en lugar de la copia-completa-y-luego-editar que la convención exige. Aplicados
> literalmente habrían borrado 6 scenarios con sus tests nombrados y 2 cláusulas normativas — una de
> ellas la frontera arquitectónica que prohíbe `fetch` directo desde el organismo. Por decisión
> explícita del usuario al archivar, ese contenido fue **restaurado** — ver
> [RESTAURADO AL ARCHIVAR](#restaurado-al-archivar). Esta spec es, deliberadamente, **más completa
> que la suma literal de los deltas**.
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez mergeado — todo requirement que sobrevive es
> simplemente un requirement. Los encabezados `## ADDED Requirements` / `## MODIFIED Requirements`
> de los deltas se colapsan por lo tanto en un único **`## Requirements`**; qué requirement llegó por
> un bloque `MODIFIED` queda registrado en el mapa de procedencia y en
> [RESTAURADO AL ARCHIVAR](#restaurado-al-archivar), no en el encabezado.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad |
|---|---|---|
| `bloque-6-frontend` | base | §F3 "Gestión de sources"; AD-B6-1, AD-B6-4, AD-B6-5 |
| `web-source-upload-and-delete` | 2.º | `design.md` — D10, D11, D13, CF-4, y el delta de `api-endpoints` |
| `sources-debt-paydown` | 3.º | `design.md` — D5, D6, D7, D8, D11, D12, D13, D14 |

### Mapa requirement → origen

| # | Requirement | Origen final | Resolución |
|---|---|---|---|
| 1 | `source-type-selector-renderiza-cinco-tipos` | `openspec/changes/bloque-6-frontend/specs/sources-management/spec.md:40` | intacto |
| 2 | `source-config-fields-condicionales-por-tipo` | `.../bloque-6-frontend/…:79` → `MODIFIED` por `.../web-source-upload-and-delete/…:12` → `MODIFIED` por `.../sources-debt-paydown/…:12` | 3.ª versión = autoridad final (copia completa de la 2.ª + mandato de opción vacía); 4 scenarios por tipo restaurados desde la base |
| 3 | `create-source-form-validacion-cliente-espeja-discriminador` | `.../bloque-6-frontend/…:140` → `MODIFIED` por `.../web-source-upload-and-delete/…:52` | delta = autoridad sobre lo que cambió; 2 cláusulas normativas y 4 scenarios restaurados desde la base |
| 4 | `use-create-source-mutation-http` | `.../bloque-6-frontend/specs/sources-management/spec.md:194` | intacto |
| 5 | `tipos-api-ts-espejan-contrato-backend-congelado` | `.../bloque-6-frontend/specs/sources-management/spec.md:236` | intacto |
| 6 | `queued-status-renderizado-sin-polling` | `.../bloque-6-frontend/specs/sources-management/spec.md:278` | intacto |
| 7 | `rbac-viewer-no-ve-el-form` | `.../bloque-6-frontend/specs/sources-management/spec.md:307` | intacto |
| 8 | `frontera-arquitectonica-componentes-puros` | `.../bloque-6-frontend/specs/sources-management/spec.md:355` | intacto |
| 9 | `use-upload-source-mutation-multipart` | `.../web-source-upload-and-delete/specs/sources-management/spec.md:78` | `ADDED` |
| 10 | `use-supported-formats-query` | `.../web-source-upload-and-delete/specs/sources-management/spec.md:96` | `ADDED` |
| 11 | `delete-affordance-gated-by-delete-tier` | `.../web-source-upload-and-delete/specs/sources-management/spec.md:108` | `ADDED` |
| 12 | `source-list-keyed-by-source-id` | `.../web-source-upload-and-delete/specs/sources-management/spec.md:138` | `ADDED` |
| 13 | `delete-timeout-bounded-dialog-and-no-auto-retry` | `.../sources-debt-paydown/specs/sources-management/spec.md:58` | `ADDED` |
| 14 | `upload-timeout-surfaces-distinct-non-committal-copy` | `.../sources-debt-paydown/specs/sources-management/spec.md:86` | `ADDED` |
| 15 | `failed-source-shows-reason-and-correlation-id` | `.../sources-debt-paydown/specs/sources-management/spec.md:102` | `ADDED` |
| 16 | `create-source-form-populates-derived-fields-from-file` | `.../sources-debt-paydown/specs/sources-management/spec.md:118` | `ADDED` |
| 17 | `create-source-form-clean-state-across-submits` | `.../sources-debt-paydown/specs/sources-management/spec.md:140` | `ADDED` |

### Metadatos heredados de `bloque-6-frontend`

| Campo | Valor |
|-------|-------|
| Capability | `sources-management` |
| Change | `bloque-6-frontend` |
| Tarea roadmap | B6.4 |
| Trazabilidad proposal | §F3 "Gestión de sources": selector de tipo + campos condicionales por config discriminada → POST /projects/{id}/sources → 201 queued; §Decisiones AD-B6-4 (RBAC doble defensa: viewer no ve el form); §Decisiones AD-B6-5 (tipos TS espejando schemas Pydantic frozen) |
| Decisiones resueltas | AD-B6-1 (stack: Next.js 14 App Router + TailwindCSS + shadcn/ui + Zustand + TanStack Query + Vitest+RTL + Playwright + next-intl; TypeScript strict); AD-B6-4 (RBAC doble defensa: useCan('WRITE') oculta el form para viewer; el backend sigue siendo la autoridad con 403); AD-B6-5 (tipos TS en types/api.ts espejando los schemas Pydantic frozen: CreateSourceRequest, CreateSourceResponse, SourceConfig union discriminada); frontera arquitectónica §0 del design: componentes puros de presentación — solo lib/api/ hace HTTP, solo lib/auth/ maneja el token |
| ADR relacionados | AD-B6-1 (stack); AD-B6-4 (RBAC UI doble defensa); AD-B6-5 (type-safety contrato frozen) |
| Archivos afectados | `apps/frontend/app/(app)/sources/page.tsx` (page client component); `apps/frontend/components/atoms/SourceTypeSelector.tsx`; `apps/frontend/components/molecules/SourceConfigFields.tsx`; `apps/frontend/components/organisms/CreateSourceForm.tsx`; `apps/frontend/lib/api/useCreateSource.ts` (hook `useCreateSource`); `apps/frontend/types/api.ts` (agrega CreateSourceRequest, CreateSourceResponse, SourceConfig union); `apps/frontend/tests/unit/components/CreateSourceForm.test.tsx`; `apps/frontend/tests/unit/lib/api/useCreateSource.test.ts` |
| Depende de | B6.1 (scaffold: Next.js + Vitest + shadcn/ui + TypeScript strict configurados); B6.2 (auth: useCan disponible, token adjuntado por lib/api/client.ts); B3 (contrato POST /projects/{project_id}/sources congelado: CreateSourceRequest/Response, SourceConfig discriminada, 422 RFC 7807) |
| Habilita | B6.6 (E2E Playwright: el test de viewer sin botón de alta depende de esta capability) |
| Modo testing | **Strict TDD — Vitest + React Testing Library** — unit con mocks de TanStack Query y del authStore; componentes testeados en aislamiento (render + interacción); hooks testeados con QueryClientProvider mock; E2E con Playwright para el flujo completo por rol |

### Metadatos heredados de `web-source-upload-and-delete`

| Field | Value |
|---|---|
| Capability | `sources-management` |
| Base spec | `openspec/changes/bloque-6-frontend/specs/sources-management/spec.md` |
| Change | `web-source-upload-and-delete` |
| Design ref | `design.md` — D10, D11, D13, CF-4, and the `api-endpoints` delta (formats/upload/delete endpoints) |

### Metadatos heredados de `sources-debt-paydown`

| Field | Value |
|---|---|
| Capability | `sources-management` |
| Base spec | `openspec/changes/web-source-upload-and-delete/specs/sources-management/spec.md` |
| Change | `sources-debt-paydown` |
| Design ref | `design.md` — D5, D6, D7, D8, D11, D12, D13, D14 |

---

## Nota de testing — heredada de `bloque-6-frontend`

Esta capability es puramente de UI: formulario de alta de fuente contra el endpoint `POST /projects/{project_id}/sources`. Los tests DEBEN:

- Existir y fallar (RED) antes de que `CreateSourceForm`, `SourceTypeSelector`, `SourceConfigFields` y `useCreateSource` existan; la implementación los hace pasar (GREEN). Esto aplica a cada componente y hook por separado.
- **Unit (Vitest + RTL)**: los componentes DEBEN recibir todo por props y emitir eventos — NUNCA hacer `fetch` directo ni leer el token crudo. Mockear `useCreateSource` con `vi.mock` en los tests de componentes. Para `useCreateSource`, mockear `lib/api/client.ts` y verificar que se llama con el body correcto y el header `Authorization: Bearer`. Para `useCan`, mockear el `authStore` de Zustand.
- **Validación client-side**: testear que cada tipo activa los campos correctos y que los campos requeridos por el discriminador producen error antes del submit (sin necesidad de llamada HTTP). El backend con 422 RFC 7807 es la autoridad — la validación cliente es defensiva, no exhaustiva.
- **RBAC**: testear con `useCan('WRITE')` mockeado a `false` (viewer) que el form no se renderiza o está deshabilitado. No depender de un Keycloak real en tests unit.
- **E2E (Playwright)**: flujo de analyst completo (login → /sources → seleccionar tipo → completar campos → submit → ver estado "queued"); flujo de viewer (login → /sources → form ausente/deshabilitado). Tests contra un backend de test con mock OIDC.
- MUST NOT llamar a Keycloak real ni al backend real en los tests unit.

Runner:
```
npx vitest run apps/frontend/tests/unit/components/CreateSourceForm.test.tsx
npx vitest run apps/frontend/tests/unit/lib/api/useCreateSource.test.ts
npx playwright test apps/frontend/tests/e2e/sources.spec.ts
```

---

## Requirements

### Requirement: source-type-selector-renderiza-cinco-tipos

`SourceTypeSelector` MUST ser un componente átomo puro de presentación (props in, eventos out).
MUST renderizar exactamente 5 opciones de tipo de fuente correspondientes a los valores del
discriminador del backend: `google_drive`, `openproject`, `transcript`, `video` y `manual`.
MUST emitir el tipo seleccionado mediante una prop `onTypeChange: (type: SourceType) => void`
cuando el usuario cambia la selección. MUST mostrar labels legibles por humanos para cada tipo
(ej. "Google Drive", "OpenProject", "Transcript", "Video", "Manual"). MUST NOT hacer `fetch`
ni leer ningún store global. MUST aceptar una prop `value: SourceType` para el tipo actualmente
seleccionado (componente controlado). MUST NOT aceptar un tipo desconocido fuera de los 5 valores
válidos (TypeScript lo enforce en compilación).

El tipo `SourceType` en `types/api.ts` MUST ser una union literal que espeje exactamente los
5 valores del discriminador del backend: `"google_drive" | "openproject" | "transcript" | "video" | "manual"`.

#### Scenario: SourceTypeSelector renderiza las 5 opciones correctas

- **GIVEN** `SourceTypeSelector` montado con `value="google_drive"` y `onTypeChange={vi.fn()}`
- **WHEN** se inspecciona el DOM renderizado
- **THEN** existen exactamente 5 opciones/items seleccionables
- **AND** los labels contienen "Google Drive", "OpenProject", "Transcript", "Video" y "Manual" (o variantes legibles equivalentes)
- _Verificación vitest:_ `test_source_type_selector_renders_five_options`

#### Scenario: SourceTypeSelector emite el tipo seleccionado al cambiar

- **GIVEN** `SourceTypeSelector` montado con `value="google_drive"` y `onTypeChange` mockeado
- **WHEN** el usuario selecciona "openproject"
- **THEN** `onTypeChange` se llama con el argumento `"openproject"`
- _Verificación vitest:_ `test_source_type_selector_emits_selected_type`

#### Scenario: SourceTypeSelector no acepta tipo desconocido en tiempo de compilación

- **GIVEN** el tipo `SourceType` definido en `types/api.ts`
- **WHEN** se ejecuta `npx tsc --noEmit`
- **THEN** exit code 0 — no hay errores de tipo (el compilador rechaza valores fuera de la union)
- _Verificación vitest:_ `test_typecheck_rejects_unknown_source_type` (tsc como subprocess)

---

### Requirement: source-config-fields-condicionales-por-tipo

`SourceConfigFields` DEBE ser una molécula de presentación pura que, dado el tipo de source activo, renderice exactamente los campos del discriminador de ese tipo:

- `google_drive` → `folder_id` (requerido)
- `openproject` → `project_identifier` + `api_url` (requeridos)
- `transcript` → `meeting_id` (requerido)
- `video` → `video_url` (requerido)
- `manual` → un input de archivo nativo + un select de `content_type` (opciones derivadas de una prop opcional `formats`, nunca hardcodeadas), que actúa como un OVERRIDE visible sobre el tipo derivado del archivo elegido. El select SIEMPRE DEBE ofrecer una opción vacía seleccionable — con una etiqueta que varía según haya o no formatos disponibles — de modo que un estado sin tipo determinado nunca se represente eligiendo por omisión la primera opción real de la lista.

DEBE aceptar `sourceType` y `onChange: (config) => void` exactamente como antes (de valores string, sin cambios para los 4 tipos no-manual), MÁS dos props nuevas y aditivas: `onFileChange?: (file: File | null) => void` y `selectedFileName?: string`. NO DEBE renderizar campos que pertenezcan a otro tipo. NO DEBE inventar campos ausentes del contrato del backend.

Los nombres de campo DEBEN coincidir exactamente con los de la union discriminada del backend (`source_config.py`). NO DEBE inventar campos adicionales (ej. `api_key`, `project_url`, `text`) que no existen en el schema congelado.

(Antes: la opción vacía del select de `manual` solo existía cuando `formats` estaba vacío; un estado sin selección no tenía ninguna opción coincidente y el navegador pintaba la primera opción real, contradiciendo el estado vacío subyacente. Ver design.md D13.)

(Antes de eso: `manual` renderizaba dos inputs de texto libre, `filename` y `content_type`. Reemplazado porque el texto libre no puede transportar los bytes del archivo — ver design.md D11/SEV-004.)

> **REESCRITO AL ARCHIVAR — el scenario que sigue.** En los dos deltas de agosto su THEN decía
> *"renderizan exactamente los mismos campos que antes, sin que `onFileChange` intervenga"*
> (`openspec/changes/web-source-upload-and-delete/specs/sources-management/spec.md:30` y
> `openspec/changes/sources-debt-paydown/specs/sources-management/spec.md:30`). Ese *"los mismos
> campos que antes"* apuntaba al texto base que el propio delta sobrescribe: una referencia que
> quedaba irresoluble al mergear. Se reescribe para enunciar el invariante real, y los 4 scenarios
> por tipo restaurados debajo cargan explícitamente las listas de campos.

#### Scenario: en los 4 tipos no-manual onFileChange no interviene

- GIVEN `SourceConfigFields` montado con cualquiera de esos 4 tipos y `onFileChange` mockeado
- WHEN se inspecciona el DOM y el usuario completa los campos del tipo activo
- THEN se renderizan exactamente los campos que este requirement lista para ese tipo — verificados uno por uno en los 4 scenarios por tipo de abajo — no se renderiza ningún input de archivo, y `onFileChange` nunca es llamado

> **↓ RESTAURADO AL ARCHIVAR** — los 4 scenarios por tipo que siguen se re-adjuntan verbatim desde
> `openspec/changes/bloque-6-frontend/specs/sources-management/spec.md:98-104`, `:106-112`,
> `:114-120` y `:122-128`. Los deltas de agosto los colapsaron en el scenario auto-referencial de
> arriba; ninguna decisión de agosto cambió los campos de estos 4 tipos, y sus tests vitest
> nombrados son el mapeo a caso de prueba que exige `openspec/config.yaml:47`.

#### Scenario: tipo google_drive muestra solo folder_id

- **GIVEN** `SourceConfigFields` montado con `sourceType="google_drive"`
- **WHEN** se inspecciona el DOM renderizado
- **THEN** existe exactamente un input/field con nombre o label correspondiente a `folder_id`
- **AND** NO existe ningún field con nombre `project_identifier`, `api_url`, `meeting_id`, `video_url`, `filename` ni `content_type`
- _Verificación vitest:_ `test_google_drive_fields_shows_only_folder_id`

#### Scenario: tipo openproject muestra project_identifier y api_url

- **GIVEN** `SourceConfigFields` montado con `sourceType="openproject"`
- **WHEN** se inspecciona el DOM renderizado
- **THEN** existen exactamente dos fields: `project_identifier` y `api_url`
- **AND** NO existe ningún field con nombre `folder_id`, `meeting_id`, `video_url`, `filename` ni `content_type`
- _Verificación vitest:_ `test_openproject_fields_shows_project_identifier_and_api_url`

#### Scenario: tipo transcript muestra solo meeting_id

- **GIVEN** `SourceConfigFields` montado con `sourceType="transcript"`
- **WHEN** se inspecciona el DOM renderizado
- **THEN** existe exactamente un field con nombre o label correspondiente a `meeting_id`
- **AND** NO existe field `folder_id`, `project_identifier`, `api_url`, `video_url`, `filename` ni `content_type`
- _Verificación vitest:_ `test_transcript_fields_shows_only_meeting_id`

#### Scenario: tipo video muestra solo video_url

- **GIVEN** `SourceConfigFields` montado con `sourceType="video"`
- **WHEN** se inspecciona el DOM renderizado
- **THEN** existe exactamente un field con nombre o label correspondiente a `video_url`
- **AND** NO existe field `folder_id`, `project_identifier`, `api_url`, `meeting_id`, `filename` ni `content_type`
- _Verificación vitest:_ `test_video_fields_shows_only_video_url`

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

---

### Requirement: create-source-form-validacion-cliente-espeja-discriminador

`CreateSourceForm` DEBE integrar `SourceTypeSelector` y `SourceConfigFields`, validar del lado del cliente que estén presentes todos los campos requeridos por el discriminador activo antes del submit, y mostrar errores inline sin disparar ninguna llamada HTTP cuando no lo están. Para `google_drive`/`openproject`/`transcript`/`video` esto no cambia. Para `manual`, los campos requeridos pasan a ser `content_type` más un archivo seleccionado (sin campo de texto `filename`); con un submit válido DEBE llamar a la mutación de upload (`FormData`) en lugar de a la mutación JSON de creación — los otros 4 tipos siguen llamando a la mutación JSON sin cambios.

El formulario DEBE incluir un campo `name: str` (requerido para todos los tipos) y un botón de submit. Esta validación es defensiva — el backend con 422 RFC 7807 es la autoridad final.

NO DEBE hacer `fetch` directo — DEBE aceptar una prop `onSubmit: (payload: CreateSourceRequest) => void`
o integrar la mutación solo vía la prop o la inyección del hook (para poder mockear en tests).
El componente DEBE ser testeable en aislamiento con las mutaciones mockeadas.

El tipo `CreateSourceRequest` en `types/api.ts` DEBE espejar el schema Pydantic del backend:
`{ name: string; config: SourceConfig }` donde `SourceConfig` es la union discriminada.

(Antes: `manual` validaba `filename`+`content_type` de texto no vacíos y siempre enviaba por la mutación JSON de creación. Reemplazado porque `manual` ahora es solo por upload — ver design.md D5/D11.)

> **RESTAURADO / ADAPTADO AL ARCHIVAR.** Los tres párrafos que van desde *"El formulario DEBE
> incluir un campo `name`…"* hasta *"…la union discriminada"* provienen de
> `openspec/changes/bloque-6-frontend/specs/sources-management/spec.md:142-154`; el bloque
> `MODIFIED` de `web-source-upload-and-delete` los omitió por completo. La cláusula que prohíbe
> `fetch` directo (`:149-151`) es la frontera arquitectónica del organismo: sin ella, la spec
> permite silenciosamente un `fetch` desde `CreateSourceForm`. La cláusula de `CreateSourceRequest`
> (`:153-154`) es el contrato de tipos con el backend.
>
> Única adaptación al restaurar, para no contradecir al delta: donde la base decía *"integrar
> `useCreateSource` solo vía la prop o la inyección del hook"* y *"testeable … con `useCreateSource`
> mockeado"*, aquí se dice **"la mutación"** / **"las mutaciones"** en plural, porque desde
> `web-source-upload-and-delete` el camino `manual` usa `useUploadSource` y los otros 4
> `useCreateSource`. El invariante restaurado —sin `fetch` directo, hook inyectable y mockeable— es
> idéntico. Ver [RESTAURADO AL ARCHIVAR](#restaurado-al-archivar) y la observación 2.

#### Scenario: los 4 tipos no-manual validan y envían exactamente como antes

- GIVEN `CreateSourceForm` con `sourceType` en cualquiera de los 4 tipos no-manual y campos válidos
- WHEN el usuario envía el formulario
- THEN se llama a la mutación JSON de creación con la misma forma de payload que antes de este cambio

> **↓ RESTAURADO AL ARCHIVAR** — los 4 scenarios que siguen se re-adjuntan verbatim desde
> `openspec/changes/bloque-6-frontend/specs/sources-management/spec.md:156-163`, `:165-172`,
> `:174-183` y `:185-190`. El bloque `MODIFIED` de `web-source-upload-and-delete` reemplazó los 4
> por 3 nuevos y ningún cambio posterior los repara (`sources-debt-paydown` no vuelve a modificar
> este requirement). Los 4 siguen siendo válidos —cubren el camino no-manual y el estado de carga—
> y son exactamente lo que resuelve el *"como antes"* del scenario de arriba.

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

### Requirement: duplicate-name-dialog-molecule-pura-controlada

`DuplicateNameDialog` MUST ser una molécula pura totalmente controlada (mismo patrón que
`DeleteConfirmDialog`): recibe todo por props (`open`, `attemptedName`, `existingSourceType`,
`canOverwrite`, `suggestedName`, `onOverwrite`, `onSaveAsNewVersion`, `onOpenChange`,
`isPending`, `hasError`) y emite eventos — MUST NOT hacer `fetch` ni poseer estado de mutación
propio. `CreateSourceForm` MUST ser el dueño exclusivo del estado de conflicto y de las dos
mutaciones posibles.

#### Scenario: el diálogo no ofrece sobrescribir cuando el backend no la ofreció

- GIVEN `DuplicateNameDialog` montado con `canOverwrite={false}`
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

---

### Requirement: use-create-source-mutation-http

`useCreateSource` MUST ser un hook de TanStack Query (useMutation) definido en `lib/api/useCreateSource.ts`.
MUST disparar `POST /projects/{project_id}/sources` con body `{ name, config }` donde `config`
incluye el campo `type` discriminador. MUST adjuntar el header `Authorization: Bearer {token}`
vía `lib/api/client.ts` — MUST NOT leer el token directamente desde el store o sessionStorage
dentro del hook. MUST retornar `CreateSourceResponse` (`{ source_id, job_id, status: "queued" }`)
en caso de 201. MUST relanzar un `ApiError` parseado desde el body RFC 7807 en caso de 422 u
otro error HTTP (el componente maneja el error vía `onError` de useMutation).

El `project_id` MUST ser un parámetro del hook o de `mutate` — MUST NOT derivarse de ningún
lugar que no sea el contexto de proyecto activo pasado explícitamente.

MUST NOT importar `lib/auth/` directamente — el token llega a través de `lib/api/client.ts`
(frontera arquitectónica §0 del design).

#### Scenario: useCreateSource llama a POST /projects/{project_id}/sources con el body correcto

- **GIVEN** `lib/api/client.ts` mockeado para retornar `{ source_id: "s-1", job_id: "j-1", status: "queued" }` con status 201
- **AND** `useCreateSource` renderizado en un wrapper con `QueryClientProvider`
- **WHEN** se llama `mutate({ project_id: "proj-1", name: "Mi fuente", config: { type: "manual", filename: "doc.pdf", content_type: "application/pdf" } })`
- **THEN** `client.ts` es llamado con `POST /projects/proj-1/sources` y body `{ name: "Mi fuente", config: { type: "manual", filename: "doc.pdf", content_type: "application/pdf" } }`
- **AND** el resultado de la mutación es `{ source_id: "s-1", job_id: "j-1", status: "queued" }`
- _Verificación vitest:_ `test_use_create_source_posts_to_correct_endpoint_with_body`

#### Scenario: useCreateSource propaga ApiError cuando el backend responde 422

- **GIVEN** `client.ts` mockeado para retornar un body RFC 7807 con status 422:
  `{ type: "about:blank", title: "Unprocessable Entity", status: 422, detail: "field required" }`
- **WHEN** se llama `mutate(...)` y la mutación falla
- **THEN** el callback `onError` recibe un `ApiError` con `status === 422` y `detail` correspondiente
- _Verificación vitest:_ `test_use_create_source_propagates_api_error_on_422`

#### Scenario: useCreateSource no importa lib/auth directamente

- **GIVEN** el código fuente de `lib/api/useCreateSource.ts`
- **WHEN** se analiza con un linter de imports (o grep en CI)
- **THEN** el archivo NO contiene ningún import de `lib/auth/` ni acceso a `sessionStorage`
- _Verificación vitest:_ `test_use_create_source_does_not_import_lib_auth` (análisis estático en CI)

---

### Requirement: tipos-api-ts-espejan-contrato-backend-congelado

`types/api.ts` MUST definir los tipos TypeScript que espejan exactamente los schemas Pydantic
congelados del backend para la capability de sources. Específicamente:

- `SourceType`: union literal `"google_drive" | "openproject" | "transcript" | "video" | "manual"`
- `GoogleDriveConfig`: `{ type: "google_drive"; folder_id: string }`
- `OpenProjectConfig`: `{ type: "openproject"; project_identifier: string; api_url: string }`
- `TranscriptConfig`: `{ type: "transcript"; meeting_id: string }`
- `VideoConfig`: `{ type: "video"; video_url: string }`
- `ManualConfig`: `{ type: "manual"; filename: string; content_type: string }`
- `SourceConfig`: discriminated union de los 5 tipos anteriores discriminada por `type`
- `CreateSourceRequest`: `{ name: string; config: SourceConfig }`
- `CreateSourceResponse`: `{ source_id: string; job_id: string; status: string }`

MUST NOT inventar campos que no existan en el backend (ej. `api_key`, `project_url`, `text`).
MUST NOT omitir campos requeridos. Si el backend cambia el schema, `types/api.ts` MUST ser
actualizado en el mismo PR.

#### Scenario: tipos son compatibles con el contrato del backend (typecheck)

- **GIVEN** los tipos definidos en `types/api.ts`
- **WHEN** se ejecuta `npx tsc --noEmit`
- **THEN** exit code 0 — el compilador no reporta errores de tipo en los tipos de la API
- _Verificación vitest:_ `test_api_types_typecheck_clean` (tsc como subprocess)

#### Scenario: CreateSourceRequest con tipo openproject tiene project_identifier y api_url

- **GIVEN** el tipo `CreateSourceRequest` con `config` de tipo `OpenProjectConfig`
- **WHEN** se construye `{ name: "n", config: { type: "openproject", project_identifier: "p", api_url: "https://op.example.com" } }`
- **THEN** TypeScript acepta la construcción sin error (inferencia de tipo en tiempo de compilación)
- _Verificación vitest:_ `test_openproject_config_type_accepts_correct_fields` (test de tipos con `expectTypeOf`)

#### Scenario: SourceConfig con campo api_key no compila (campo no existe en el backend)

- **GIVEN** el tipo `SourceConfig`
- **WHEN** se intenta asignar `{ type: "openproject", project_identifier: "p", api_url: "u", api_key: "secret" }` a `SourceConfig`
- **THEN** TypeScript rechaza la asignación con error de compilación (excess property check)
- _Verificación vitest:_ `test_source_config_rejects_unknown_fields` (test de tipos negativo con `@ts-expect-error`)

---

### Requirement: queued-status-renderizado-sin-polling

Cuando la mutación `useCreateSource` completa exitosamente con 201, `CreateSourceForm` (o la
página `sources/page.tsx`) MUST mostrar el estado inicial devuelto por el backend:
`source_id`, `job_id` y `status: "queued"`. MUST renderizar un indicador visual claro de que
la ingesta está en cola (ej. badge "En cola", texto con `status`). MUST NOT iniciar polling de
`/jobs/{job_id}` — el polling está fuera del MVP (el endpoint `/jobs` está incompleto en el backend).
MUST NOT mostrar un estado falso de "completado" — el estado mostrado MUST ser el `status` real
retornado por el backend.

#### Scenario: tras submit exitoso se muestra source_id y status queued

- **GIVEN** `CreateSourceForm` con `useCreateSource` mockeado como exitoso retornando
  `{ source_id: "src-abc-123", job_id: "job-xyz-789", status: "queued" }`
- **WHEN** el usuario completa el form y hace submit
- **THEN** el componente muestra el `source_id` "src-abc-123" en el DOM
- **AND** muestra el `status` "queued" (o su label i18n equivalente, ej. "En cola")
- _Verificación vitest:_ `test_create_source_form_shows_queued_status_after_success`

#### Scenario: tras submit exitoso NO se inicia ninguna llamada de polling a /jobs

- **GIVEN** `client.ts` mockeado — `POST /projects/{id}/sources` retorna 201 con status "queued"
- **WHEN** el usuario hace submit y la mutación completa
- **THEN** `client.ts` fue llamado exactamente una vez (el POST inicial)
- **AND** NO se realizó ninguna llamada a una URL que contenga `/jobs/`
- _Verificación vitest:_ `test_create_source_form_does_not_poll_jobs_endpoint`

---

### Requirement: rbac-viewer-no-ve-el-form

El formulario de alta de fuente MUST estar completamente oculto o deshabilitado cuando el rol
del usuario en el proyecto activo es `viewer`. MUST usar `useCan('WRITE')` para determinar la
visibilidad. Cuando `useCan('WRITE')` retorna `false`, el form (o la página completa de sources)
MUST NOT renderizarse — se puede mostrar un mensaje informativo en su lugar. El botón de submit
MUST NOT ser accesible para un viewer incluso si altera el DOM manualmente (defensa adicional: el
backend retorna 403 si se intenta el POST sin permisos WRITE).

MUST NOT hardcodear la lógica de rol en el componente — MUST delegar a `useCan` para que el
mapeo rol→permisos esté en un único lugar (`lib/auth/useCan.ts`) y sea consistente con el backend.

Los roles con permiso WRITE son: `org_admin`, `project_manager`, `analyst`, `qa`.
El rol `viewer` MUST NOT tener permiso WRITE.

#### Scenario: usuario viewer no ve el formulario de alta de fuente

- **GIVEN** `useCan` mockeado para retornar `false` cuando se llama con `'WRITE'`
- **WHEN** se renderiza `CreateSourceForm` (o `sources/page.tsx`)
- **THEN** el form y el botón de submit NO están presentes en el DOM
- _Verificación vitest:_ `test_viewer_cannot_see_create_source_form`

#### Scenario: usuario analyst ve el formulario de alta de fuente

- **GIVEN** `useCan` mockeado para retornar `true` cuando se llama con `'WRITE'`
- **WHEN** se renderiza `CreateSourceForm`
- **THEN** el form y el botón de submit SÍ están presentes en el DOM
- _Verificación vitest:_ `test_analyst_can_see_create_source_form`

#### Scenario: E2E — viewer autenticado no ve el botón de alta de fuente

- **GIVEN** un usuario con rol `viewer` en el proyecto activo, autenticado contra el mock OIDC
- **WHEN** navega a `/sources`
- **THEN** la página carga sin errores
- **AND** NO existe un botón o formulario para crear una nueva fuente
- _Verificación playwright:_ `test_viewer_cannot_see_create_source_button`

#### Scenario: E2E — analyst autenticado puede completar el formulario y ver el estado queued

- **GIVEN** un usuario con rol `analyst` en el proyecto activo, autenticado contra el mock OIDC
- **AND** el backend de test configurado para retornar 201 con `{ source_id: "s-1", job_id: "j-1", status: "queued" }`
- **WHEN** navega a `/sources`, selecciona tipo "Google Drive", completa `name` y `folder_id`, y hace submit
- **THEN** la página muestra el `source_id` "s-1" y el estado "queued" (o "En cola")
- **AND** NO aparece ningún indicador de polling activo
- _Verificación playwright:_ `test_analyst_creates_source_and_sees_queued_status`

---

### Requirement: frontera-arquitectonica-componentes-puros

Todos los componentes de esta capability (`SourceTypeSelector`, `SourceConfigFields`,
`CreateSourceForm`) MUST respetar la frontera arquitectónica definida en el design §0:
los componentes son presentación pura — MUST NOT hacer `fetch` directo, MUST NOT importar
`lib/api/client.ts` directamente, MUST NOT leer `authStore` ni `sessionStorage`.

La única comunicación HTTP MUST fluir a través de `lib/api/useCreateSource.ts` (`useCreateSource`).
El único acceso al token MUST fluir a través de `lib/api/client.ts`, que lo toma del
`authStore` internamente.

Esta frontera es verificable en CI via import linting (análogo al `lint-imports` del backend).

#### Scenario: CreateSourceForm no importa lib/api/client.ts directamente

- **GIVEN** el código fuente de `components/organisms/CreateSourceForm.tsx`
- **WHEN** se analiza con un linter de imports (o regex en CI)
- **THEN** el archivo NO contiene ningún import de `lib/api/client` ni llamadas a `fetch` directas
- _Verificación vitest:_ `test_create_source_form_does_not_import_api_client_directly`

#### Scenario: SourceTypeSelector y SourceConfigFields no acceden a stores globales

- **GIVEN** los archivos fuente de `SourceTypeSelector.tsx` y `SourceConfigFields.tsx`
- **WHEN** se analizan con linter de imports
- **THEN** ninguno de los dos importa `stores/authStore`, `stores/projectStore` ni `lib/auth/`
- _Verificación vitest:_ `test_atom_components_do_not_import_global_stores`

---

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

El componente que RENDERIZA las filas de fuentes MUST aceptar un prop opcional `onRequestDelete?: (sourceId) => void`; el control de borrado MUST renderizarse solo cuando ese prop se provee, y en su ausencia el componente queda exactamente como antes (sin control de borrado).

> **Referencia actualizada al migrar `/sources` a la tabla de Figma.** Este requirement nombraba `SourceList`, que era el componente de fila cuando se escribio. Hoy la pagina renderiza `SourceTableRow` dentro de `SourcesTable`, y `SourceTableRow` lleva el MISMO contrato de prop. `SourceList` sigue existiendo y sigue cumpliendo el contrato, pero ya no tiene call site de produccion: su unico consumidor era la rama default de `SourcesPanel`, que la tabla ahora sustituye via `renderList`. Se conserva en el arbol y NO se borro porque este requirement y `source-list-keyed-by-source-id` lo nombran normativamente — borrarlo dejaria dos MUST colgados, que es el defecto que este proyecto ya pago cinco veces. Retirarlo de verdad es una decision de producto que exige su propio delta de spec, no un barrido de codigo muerto. `SourcesPanel` MUST own the delete flow: a `useCan("DELETE", projectId)` check, `DeleteConfirmDialog` open/close state, and the `useDeleteSource` mutation. The delete control MUST be visible only when `useCan("DELETE", …)` is true (`org_admin`/`project_manager`) and MUST stay absent — not merely disabled — for every other role, including `analyst`/`qa` who hold `Action.WRITE` but not `Action.DELETE`.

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

El componente que renderiza las filas MUST indexar y referenciar cada fila por el campo `id` de la fuente (agregado a la respuesta del listado por el delta de `api-endpoints`) en vez de una clave compuesta `name`+`type`. Aplica hoy a `SourceTableRow`; ver la nota de referencia actualizada en `delete-affordance-gated-by-delete-tier` para por que `SourceList` se conserva.

#### Scenario: rows are keyed and referenced by id

- GIVEN a list of sources including two with the same `name` and `type` but different ids
- WHEN el componente de fila renderiza y el usuario pide borrar una fila
- THEN `onRequestDelete` is called with that row's actual `id`, not a derived composite key

---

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

---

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

---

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

---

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

---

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

---

## RESTAURADO AL ARCHIVAR

Dos de los tres bloques `MODIFIED` de esta capability son reescrituras condensadas en lugar de la
copia-completa-y-luego-editar que la convención exige. Se tomó el texto del cambio más reciente
como **autoridad sobre lo que cambió** y se re-adjuntó lo que los deltas simplemente omitieron.
Nada de lo restaurado contradice los cambios de agosto.

### R1 — `source-config-fields-condicionales-por-tipo`

Cadena: base `bloque-6-frontend` (`:79-136`) → `MODIFIED` por `web-source-upload-and-delete`
(`:12-48`) → `MODIFIED` por `sources-debt-paydown` (`:12-54`).

La versión de `sources-debt-paydown` **sí es una copia completa** de la de
`web-source-upload-and-delete` y es la **autoridad final** para la prosa y sus 5 scenarios. Su
mandato del select de `content_type` —incluida la **opción vacía siempre presente**
(`openspec/changes/sources-debt-paydown/specs/sources-management/spec.md:20`)— se preserva
**verbatim**. Pero toda la cadena heredó una pérdida introducida en el eslabón anterior:

| # | Restaurado | Origen (`file:line`) | Por qué |
|---|---|---|---|
| 1 | Scenario *"tipo google_drive muestra solo folder_id"* + `_Verificación vitest:_ test_google_drive_fields_shows_only_folder_id` | `openspec/changes/bloque-6-frontend/specs/sources-management/spec.md:98-104` | Colapsado por `web-source-upload-and-delete` en un único scenario auto-referencial. Ninguna decisión de agosto cambió los campos de este tipo. |
| 2 | Scenario *"tipo openproject muestra project_identifier y api_url"* + `_Verificación vitest:_ test_openproject_fields_shows_project_identifier_and_api_url` | `.../bloque-6-frontend/specs/sources-management/spec.md:106-112` | Ídem. |
| 3 | Scenario *"tipo transcript muestra solo meeting_id"* + `_Verificación vitest:_ test_transcript_fields_shows_only_meeting_id` | `.../bloque-6-frontend/specs/sources-management/spec.md:114-120` | Ídem. |
| 4 | Scenario *"tipo video muestra solo video_url"* + `_Verificación vitest:_ test_video_fields_shows_only_video_url` | `.../bloque-6-frontend/specs/sources-management/spec.md:122-128` | Ídem. |
| 5 | Cláusula normativa: *"Los nombres de campo DEBEN coincidir exactamente con los de la union discriminada del backend (`source_config.py`). NO DEBE inventar campos adicionales (ej. `api_key`, `project_url`, `text`)…"* | `.../bloque-6-frontend/specs/sources-management/spec.md:94-96` | Los dos deltas la condensaron a *"NO DEBE inventar campos ausentes del contrato del backend"*, perdiendo tanto el archivo autoritativo (`source_config.py`) como los tres campos-trampa nombrados que ya habían sido descartados una vez. |

**Reescrito, no restaurado:** el scenario colapsado. En ambos deltas su THEN decía *"renderizan
exactamente los mismos campos que antes, sin que `onFileChange` intervenga"*
(`.../web-source-upload-and-delete/specs/sources-management/spec.md:30` y
`.../sources-debt-paydown/specs/sources-management/spec.md:30`). *"Los mismos campos que antes"*
apunta al texto base que el propio delta sobrescribe: no es un problema de estilo, es una
**referencia irresoluble**. Se reescribió como *"en los 4 tipos no-manual onFileChange no
interviene"*, enunciando el invariante real (ningún input de archivo, `onFileChange` nunca
llamado) y delegando las listas de campos a los 4 scenarios restaurados.

**Deliberadamente NO restaurado:** el 5.º scenario de la base, *"tipo manual muestra filename y
content_type"* + `_Verificación vitest:_ test_manual_fields_shows_filename_and_content_type`
(`.../bloque-6-frontend/specs/sources-management/spec.md:130-136`). Es un **reemplazo legítimo**:
`web-source-upload-and-delete` eliminó a propósito los inputs de texto libre `filename` /
`content_type` porque el texto libre no puede transportar los bytes del archivo (design.md
D11/SEV-004), y `sources-debt-paydown` fijó además el mandato de la opción vacía. Restaurarlo
reintroduciría un criterio de aceptación que la UI ya no debe cumplir.

### R2 — `create-source-form-validacion-cliente-espeja-discriminador`

Cadena: base `bloque-6-frontend` (`:140-190`) → `MODIFIED` por `web-source-upload-and-delete`
(`:52-74`). `sources-debt-paydown` **no** vuelve a modificar este requirement, así que nada
downstream repara la pérdida.

| # | Restaurado | Origen (`file:line`) | Por qué |
|---|---|---|---|
| 1 | Cláusula normativa: prohibición de `fetch` directo + prop `onSubmit` / inyección del hook para poder mockear en tests | `openspec/changes/bloque-6-frontend/specs/sources-management/spec.md:149-151` | **La más importante.** Sin ella la spec permite silenciosamente un `fetch` directo desde el organismo, y con eso se cae la testeabilidad en aislamiento. Adaptada al plural ("la mutación"/"las mutaciones") porque desde agosto hay dos: `useCreateSource` y `useUploadSource`. |
| 2 | Cláusula normativa: `CreateSourceRequest` en `types/api.ts` DEBE espejar el schema Pydantic — `{ name: string; config: SourceConfig }` | `.../bloque-6-frontend/specs/sources-management/spec.md:153-154` | Es la frontera de contrato de tipos con el backend. |
| 3 | Campo `name: str` requerido para todos los tipos + botón de submit + "la validación cliente es defensiva, el 422 RFC 7807 es la autoridad final" | `.../bloque-6-frontend/specs/sources-management/spec.md:142-147` | El delta habla de *"todos los campos requeridos por el discriminador activo"* pero nunca menciona `name`, que es requerido **fuera** del discriminador. |
| 4 | Scenario *"submit sin name muestra error de validación sin llamar al hook"* + `_Verificación vitest:_ test_create_source_form_shows_name_required_error` | `.../bloque-6-frontend/specs/sources-management/spec.md:156-163` | Omitido sin reemplazo. |
| 5 | Scenario *"submit sin campo requerido del tipo activo muestra error sin llamar al hook"* + `_Verificación vitest:_ test_create_source_form_shows_config_field_required_error` | `.../bloque-6-frontend/specs/sources-management/spec.md:165-172` | Omitido sin reemplazo (ver nota de alcance abajo). |
| 6 | Scenario *"submit con datos válidos llama al hook con el payload correcto"* + `_Verificación vitest:_ test_create_source_form_calls_mutate_with_correct_payload` | `.../bloque-6-frontend/specs/sources-management/spec.md:174-183` | Omitido sin reemplazo (ver nota de alcance abajo). |
| 7 | Scenario *"botón de submit muestra estado de carga mientras la mutación está pendiente"* + `_Verificación vitest:_ test_create_source_form_disables_submit_while_pending` | `.../bloque-6-frontend/specs/sources-management/spec.md:185-190` | Omitido sin reemplazo. |

> **Nota de alcance — se restauraron 4 scenarios, no 2.** El recuento de partida identificaba 2
> scenarios caídos (`:156` y `:185`). La verificación contra los archivos muestra que el delta
> reemplazó **los 4** scenarios de la base por 3 nuevos: los otros dos (`:165`, `:174`) también
> desaparecieron. Se restauraron los 4 porque el primer scenario del delta —*"los 4 tipos no-manual
> validan y envían exactamente como antes … con la misma forma de payload que antes de este
> cambio"* (`.../web-source-upload-and-delete/specs/sources-management/spec.md:58-62`)— es
> auto-referencial igual que el de R1: sin `:165` y `:174` presentes, "como antes" y "la misma forma
> de payload" no resuelven contra nada. Restaurados, el propio requirement contiene lo que esa
> frase significa (incluido el payload literal `{ "name": …, "config": { "type": "google_drive",
> "folder_id": … } }`). Los 3 scenarios del delta se conservan verbatim.

### R3 — `api-client-adjunta-bearer-y-maneja-errores-http`

El tercer bloque `MODIFIED` de `sources-debt-paydown` pertenece a la capability `frontend-auth`,
no a esta. Su restauración está documentada en `openspec/specs/frontend-auth/spec.md`.

---

## Observaciones registradas al archivar

> **1. Coherencia de los tres requirements que gobiernan `CreateSourceForm`.**
>
> Tras el merge, tres requirements legislan sobre el mismo organismo:
> `create-source-form-validacion-cliente-espeja-discriminador` (#3),
> `create-source-form-populates-derived-fields-from-file` (#16) y
> `create-source-form-clean-state-across-submits` (#17). Se revisaron uno contra otro y **no se
> contradicen**; se leen así:
> - #3 fija **qué es obligatorio** para enviar (`name` siempre; `content_type` + archivo en
>   `manual`; los campos del discriminador en los otros 4) y **por qué mutación** sale cada tipo.
> - #16 fija **qué se auto-completa** al elegir archivo — el `content_type` derivado y el `name`
>   **solo si está vacío**. No debilita el requisito de #3: `content_type` y archivo siguen siendo
>   obligatorios; #16 solo evita que el usuario los tipee. El `name` auto-completado **conserva
>   diacríticos** (es texto de UI) — distinto del nombre **saneado** que el backend usa en la clave
>   de storage y en la cita (`openspec/specs/api-endpoints/spec.md`, requirement
>   `uploaded-filename-sanitization`). Los dos nombres coexisten a propósito.
> - #17 fija **qué se limpia** entre intentos. Su cláusula *"no control MUST ever display a value
>   the component's state does not hold"* es la contracara exacta del mandato de la opción vacía
>   siempre presente de #2, y su scenario del segundo upload sin error de "required" obsoleto es la
>   contracara de #16.
>
> El único punto de lectura fina: #17 exige que el form quede *"immediately usable for a second
> submit"*, mientras #3 (restaurado) exige el estado de carga con `isPending`. No hay conflicto —
> uno habla del intento en vuelo, el otro del intento siguiente.

> **2. La enumeración de hooks de la frontera arquitectónica quedó desactualizada (registrado, no corregido).**
>
> `frontera-arquitectonica-componentes-puros` (#8, verbatim de `bloque-6-frontend`) dice: *"La única
> comunicación HTTP MUST fluir a través de `lib/api/useCreateSource.ts` (`useCreateSource`)"*. Fue
> escrito cuando `useCreateSource` era el único hook. Los cambios de agosto agregan
> `useUploadSource` (#9), `useSupportedFormats` (#10) y `useDeleteSource` (#11), y ningún delta
> declaró `MODIFIED` sobre #8.
>
> El **invariante** de #8 sigue vigente y es el que importa: sin `fetch` directo, sin importar
> `lib/api/client.ts` desde un componente, sin leer `authStore`/`sessionStorage`. Lo que está
> desactualizado es la **enumeración** del hook único. Por eso la cláusula restaurada en #3 se
> adaptó al plural. **No se reescribe #8 al archivar** — ningún cambio decidió eso; se registra para
> que un cambio futuro amplíe la enumeración (o la reemplace por "los hooks de `lib/api/`").
> Igualmente, el scenario de #8 `test_create_source_form_does_not_import_api_client_directly` sigue
> siendo el test correcto de la frontera.

> **3. `ManualConfig` con `filename` sigue en los tipos TS — divergencia retenida a sabiendas.**
>
> `tipos-api-ts-espejan-contrato-backend-congelado` (#5) define
> `ManualConfig: { type: "manual"; filename: string; content_type: string }` y
> `use-create-source-mutation-http` (#4) lo ejercita en su scenario. La UI, en cambio, ya no tiene
> un campo de texto `filename` (#2). Esa divergencia es **la misma que
> `openspec/specs/api-endpoints/spec.md` declara explícitamente retenida**: un source `manual`
> creado por JSON *"still predictably ends `failed` (knowingly retained, not addressed by this
> change)"*. Mientras ese camino JSON siga existiendo, `ManualConfig` sigue siendo el espejo fiel
> del schema Pydantic congelado, que es lo que #5 pide. **No se reconcilia al archivar.**

> **4. Estilo de verificación de tests entre cadenas.**
>
> Los 8 requirements de `bloque-6-frontend` mapean cada scenario a un test nombrado con líneas
> `_Verificación vitest:_` / `_Verificación playwright:_` (regla `openspec/config.yaml:47`). Los 9
> requirements de agosto usan Given/When/Then sin nombrar el test: el mapeo a caso de prueba queda
> al nivel del scenario. Se preserva tal como fue redactado — **no se inventan nombres de test al
> archivar**.
>
> Recuento verificado: la base `bloque-6-frontend` tiene **26** líneas `_Verificación…_`; los dos
> deltas de agosto tienen **0**. Este merge contiene **25**: las 17 de los 6 requirements intactos,
> más **8 re-adjuntadas** (4 en R1, 4 en R2). La única que **no** se trasladó es
> `test_manual_fields_shows_filename_and_content_type`, deliberadamente y por escrito — su scenario
> fue un reemplazo legítimo, no una omisión (ver R1 en
> [RESTAURADO AL ARCHIVAR](#restaurado-al-archivar)). Ninguna otra se perdió y ninguna se inventó.

---

## Nota de reconciliación design-vs-backend-contract — heredada de `bloque-6-frontend`

> 1. **Campos de OpenProjectConfig**: el design §5 menciona `project_identifier + api_url`.
>    El archivo `source_config.py` confirma exactamente esos dos campos. No hay conflicto.
>    Los campos `project_url` y `api_key` que aparecían en specs previas de B3 fueron
>    descartados — el design ganó. Los tipos TS DEBEN espejarlo.
>
> 2. **ManualConfig**: el design §5 y `source_config.py` coinciden en `filename + content_type`.
>    El campo `text` (string de contenido) que aparecía en la spec original de B3 fue
>    descartado — el design ganó. Los campos de UI DEBEN ser `filename` y `content_type`,
>    no un textarea de texto libre.
>
> 3. **CreateSourceResponse.status**: el backend (`sources.py`) define `status: str = "queued"`.
>    La UI DEBE mostrar este valor literal sin transformarlo a un estado "completado" o "en progreso".
>    El polling de `/jobs/{job_id}` está explícitamente fuera del MVP.
>
> 4. **Discriminador en el payload**: el campo `type` forma parte de `config` (no es un campo
>    separado `source_type` en el body raíz). El payload correcto es
>    `{ name: "...", config: { type: "google_drive", folder_id: "..." } }`, no
>    `{ name: "...", source_type: "google_drive", config: { folder_id: "..." } }`.
>    Los tipos TS y el form DEBEN reflejar esta estructura.
>
> 5. **project_id en la URL**: `POST /projects/{project_id}/sources` — el `project_id` va en
>    la URL, no en el body de `CreateSourceRequest`. El hook `useCreateSource` DEBE tomar el
>    `project_id` como parámetro separado para construir la URL, mientras que el body es
>    solo `{ name, config }`.

> **Vigencia del punto 2 tras el merge (anotado al archivar, sin alterar la nota heredada):** la
> segunda mitad del punto 2 —*"Los campos de UI DEBEN ser `filename` y `content_type`, no un
> textarea de texto libre"*— fue **superada** por el bloque `MODIFIED` de
> `web-source-upload-and-delete` sobre el requirement #2: la UI de `manual` ya no expone `filename`
> como campo, sino un input de archivo nativo más un select de `content_type`. La primera mitad
> —que `source_config.py` define `filename + content_type` y que `text` fue descartado— **sigue
> vigente** y es la que sostiene el requirement #5. Los puntos 1, 3, 4 y 5 se mantienen íntegros.
