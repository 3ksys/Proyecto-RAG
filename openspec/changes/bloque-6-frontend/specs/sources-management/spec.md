# Spec: sources-management (delta — bloque-6-frontend)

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

---

## Nota de testing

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

## ADDED Requirements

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

`SourceConfigFields` MUST ser un componente molécula puro de presentación que, dado el tipo
de fuente activo, renderice EXACTAMENTE los campos correspondientes al discriminador del backend:

- `google_drive` → un campo `folder_id: str` (requerido)
- `openproject` → dos campos: `project_identifier: str` (requerido) + `api_url: str` (requerido)
- `transcript` → un campo `meeting_id: str` (requerido)
- `video` → un campo `video_url: str` (requerido)
- `manual` → dos campos: `filename: str` (requerido) + `content_type: str` (requerido)

MUST aceptar props `sourceType: SourceType` y `onChange: (config: Partial<SourceConfigMap[T]>) => void`.
MUST NOT renderizar campos de un tipo diferente al activo (ej. si el tipo es `transcript`, MUST NOT
mostrar `folder_id` ni `video_url`). MUST NOT hacer `fetch` ni acceder a stores globales.

Los nombres de campo MUST coincidir exactamente con los de la union discriminada del backend
(`source_config.py`). MUST NOT inventar campos adicionales (ej. `api_key`, `project_url`, `text`)
que no existen en el schema congelado.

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

#### Scenario: tipo manual muestra filename y content_type

- **GIVEN** `SourceConfigFields` montado con `sourceType="manual"`
- **WHEN** se inspecciona el DOM renderizado
- **THEN** existen exactamente dos fields: `filename` y `content_type`
- **AND** NO existe field `folder_id`, `project_identifier`, `api_url`, `meeting_id` ni `video_url`
- _Verificación vitest:_ `test_manual_fields_shows_filename_and_content_type`

---

### Requirement: create-source-form-validacion-cliente-espeja-discriminador

`CreateSourceForm` MUST ser un componente organismo que integre `SourceTypeSelector` y
`SourceConfigFields`, un campo `name: str` (requerido para todos los tipos), y un botón de submit.
MUST realizar validación client-side antes del submit: todos los campos requeridos por el
discriminador activo MUST estar presentes y no vacíos. Si alguno falta, MUST mostrar mensajes
de error inline sin disparar la mutación HTTP. Esta validación es defensiva — el backend con
422 RFC 7807 es la autoridad final.

MUST NOT hacer `fetch` directo — MUST aceptar una prop `onSubmit: (payload: CreateSourceRequest) => void`
o integrar `useCreateSource` solo vía la prop o la inyección del hook (para poder mockear en tests).
El componente MUST ser testeable en aislamiento con `useCreateSource` mockeado.

El tipo `CreateSourceRequest` en `types/api.ts` MUST espejar el schema Pydantic del backend:
`{ name: string; config: SourceConfig }` donde `SourceConfig` es la union discriminada.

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

> **Nota de reconciliación design-vs-backend-contract:**
>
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
