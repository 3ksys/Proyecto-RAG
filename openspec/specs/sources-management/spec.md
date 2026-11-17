# Spec: sources-management

> **Producido al archivar.** Esta spec es el resultado del merge de los deltas de cuatro cambios,
> aplicados en este orden (los primeros tres no son negociables — invertir los dos últimos de esa
> tríada regresaría el mandato de la opción vacía siempre presente y el scenario de MIME no
> reconocido a un texto más débil; el cuarto es `ADDED` puro y no depende del orden):
>
> ```
> bloque-6-frontend  →  web-source-upload-and-delete  →  sources-debt-paydown
>   →  sources-table-column-normalization-and-sorting
> ```
>
> | Cambio | `ADDED` | `MODIFIED` | `REMOVED` |
> |---|---|---|---|
> | `bloque-6-frontend` | 8 | — | — |
> | `web-source-upload-and-delete` | 4 | 2 | — |
> | `sources-debt-paydown` | 5 | 1 | — |
> | `sources-table-column-normalization-and-sorting` | 7 | — | — |
> | **Total (declarado por la cadena)** | **24 requirements** | | |
>
> **Nota de conteo real vs. declarado por la cadena (detectada al mergear este delta, no
> introducida por él):** la tabla de arriba solo suma el `ADDED`/`MODIFIED` de los tres cambios en
> cadena y del delta que este merge agrega; el archivo tenía, ya antes de este merge, **19**
> requirements — dos más de los 17 que la cadena documentada explica
> (`duplicate-name-dialog-molecule-pura-controlada` y
> `precheck-cliente-no-autoritativo-via-cache-de-usesources`, sección "Requirements" de este mismo
> archivo), sin fila propia en el mapa de procedencia ni en la tabla de arriba. El conteo **real**
> tras este merge es **26 requirements** (19 + los 7 `ADDED` por
> `sources-table-column-normalization-and-sorting`), no 24. Se registra acá en vez de
> reconciliarse: reconstruir la procedencia de esos dos requirements pertenece a un cambio propio,
> no a este merge, que solo tiene autoridad sobre el delta de
> `sources-table-column-normalization-and-sorting`.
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
>
> **Modificado por `areas-niveles-proyectos-mvp1`** (carril Grande, archivado el 2026-09-07). **Renombro 1**: `rbac-viewer-no-ve-el-form` -> `alta-de-fuente-gateada-por-permiso-nombrado`. **Modifico 2**: `alta-de-fuente-gateada-por-permiso-nombrado`, `delete-affordance-gated-by-delete-tier`. **Agrego 1**: `alta-por-conector-retenida-sin-punto-de-entrada`.
> **Caida declarada, no silenciosa**: `alta-de-fuente-gateada-por-permiso-nombrado` pasa de 4 a 3 escenarios. El que cae es el E2E feliz *"analyst autenticado puede completar el formulario y ver el estado queued"*, cuyo verificador citado (`test_analyst_creates_source_and_sees_queued_status`) **no existe en el repositorio** — era una cita colgada, no un contrato vivo. La propiedad de creacion sigue cubierta por unit (`useCreateSource.test.ts`, `CreateSourceForm.test.tsx`). Se deja registrado para que la proxima lectura no lo cuente como perdida silenciosa.
> Delta de origen: `openspec/changes/archive/2026-09-07-areas-niveles-proyectos-mvp1/specs/sources-management/spec.md`. Evidencia completa,
> alcance del review y trabajo abierto en `sdd/areas-niveles-proyectos-mvp1/archive-report` (Engram).
> **Modificado por `fuentes-carga-acotada`** (carril Chico, solo frontend, archivado el 2026-10-08). **Modificó 2**: `union-de-fuentes-por-coleccion-con-fallo-parcial-visible`, `orden-y-filtro-son-cliente-sobre-el-dataset-completo` (aplicados a esta spec antes del archivado, en `a1f3106c`, porque el chequeo de citas fallaba por el test renombrado; el archivado no los reaplica: verify confirmó que el canónico es idéntico al delta salvo el `---` final). **Agregó 1**: `pedidos-de-fuentes-por-coleccion-con-concurrencia-acotada` (con sus MUSTs de FIFO y cancelación). Al archivar se quitó la marca "a crear" de 4 verificadores que ya existen en `apps/frontend`.
> Delta de origen: `openspec/changes/archive/2026-10-08-fuentes-carga-acotada/specs/sources-management/spec.md`. Evidencia, review y trabajo abierto (verificación manual post-deploy en SigNoz y en pantalla) en `sdd/fuentes-carga-acotada/archive-report` (Engram).
> **Modificado por `alta-de-fuente-formatos-del-backend`** (carril Chico, solo frontend, UAT-54777, archivado el 2026-10-22). **Modificó 1**: `alta-por-conector-retenida-sin-punto-de-entrada` (la única línea que cambia es el THEN del escenario del botón "+ Nueva fuente": "dropzone de `.csv`" pasa a "zona de carga de archivo"; era el único texto normativo que nombraba el alta CSV-only). **Agregó 1**: `alta-por-area-valida-contra-los-formatos-del-backend` (8 escenarios: formatos, `content_type` y tope por formato desde `GET /collections/{collection_id}/sources/formats`, sin lista por defecto, 413 sin invitar a reintentar).
> Delta de origen: `openspec/changes/archive/2026-10-22-alta-de-fuente-formatos-del-backend/specs/sources-management/spec.md`. Evidencia, review (espejo `reviews/ledger.md`, sin receipt nativo) y trabajo abierto en `sdd/alta-de-fuente-formatos-del-backend/archive-report` (Engram).
> **Modificado por `ingesta-pptx`** (carril Medio, archivado el 2026-10-27). **Modificó 1**: `alta-por-area-valida-contra-los-formatos-del-backend` (reemplazo del bloque entero: `.pptx` deja de figurar entre los formatos no registrados porque `PPTXParser` quedó registrado; entra `.mp4` como ejemplo y cambia el `WHEN` del escenario de extensión no registrada). 0 ADDED, 0 REMOVED, 0 RENAMED.
> Delta de origen: `openspec/changes/archive/2026-10-27-ingesta-pptx/specs/sources-management/spec.md`. Evidencia, review (espejo `openspec/changes/archive/2026-10-27-ingesta-pptx/reviews/ledger.md`, sin receipt nativo) y trabajo abierto en `sdd/ingesta-pptx/archive-report` (Engram).
> **Modificado por `ingesta-xls`** (carril Medio, archivado el 2026-10-28). **Modificó 1**: `alta-por-area-valida-contra-los-formatos-del-backend` (reemplazo del bloque entero: `.xls` deja de figurar entre los formatos no registrados porque `XLSParser` quedó registrado con `.xls` y `.xlt` y tope propio de 12 MiB; se agrega el escenario del upload de un `.xls` con `application/vnd.ms-excel`, y el escenario del texto de ayuda nombra `.pptx`, `.xls`, `.xlt` y `.xls: 12 MiB`). 0 ADDED, 0 REMOVED, 0 RENAMED.
> Delta de origen: `openspec/changes/archive/2026-10-28-ingesta-xls/specs/sources-management/spec.md`. Evidencia, review (espejo `openspec/changes/archive/2026-10-28-ingesta-xls/reviews/ledger.md`, sin receipt nativo) y trabajo abierto en `sdd/ingesta-xls/archive-report` (Engram).
>
> **Modificado por `reintentar-fuentes-fallidas`** (carril Medio, archivado el 2026-11-17). **Modificó 3**: `failed-source-shows-reason-and-correlation-id` (lista de reintentables y copia que apunta a «Reintentar»), `tabla-de-fuentes-una-columna-un-hecho` (`Acciones` también con solo el reintento), `fila-fallida-de-la-tabla-expone-motivo-y-codigo`. **Agregó 3**: `fila-fallida-reintentable-ofrece-reintentar`, `reintento-desde-el-panel-refresca-por-invalidacion`, `boton-actualizar-fuentes-en-la-barra`.
> Delta de origen: `openspec/changes/archive/2026-11-17-reintentar-fuentes-fallidas/specs/sources-management/spec.md`. Evidencia en `sdd/reintentar-fuentes-fallidas/archive-report` (Engram).
> Bloques copiados enteros del delta; ajuste de archivado: las marcas "a crear" se reemplazaron por la ubicación del test, que existe.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad |
|---|---|---|
| `bloque-6-frontend` | base | §F3 "Gestión de sources"; AD-B6-1, AD-B6-4, AD-B6-5 |
| `web-source-upload-and-delete` | 2.º | `design.md` — D10, D11, D13, CF-4, y el delta de `api-endpoints` |
| `sources-debt-paydown` | 3.º | `design.md` — D5, D6, D7, D8, D11, D12, D13, D14 |
| `sources-table-column-normalization-and-sorting` | 4.º | Carril MEDIO; `ADDED` puro — el corpus vivo no tenía ninguna afirmación normativa sobre columnas de esta tabla (verificado por grep al proponer el delta) |

### Mapa requirement → origen

| # | Requirement | Origen final | Resolución |
|---|---|---|---|
| 1 | `source-type-selector-renderiza-cinco-tipos` | `openspec/changes/bloque-6-frontend/specs/sources-management/spec.md:40` | intacto |
| 2 | `source-config-fields-condicionales-por-tipo` | `.../bloque-6-frontend/…:79` → `MODIFIED` por `.../web-source-upload-and-delete/…:12` → `MODIFIED` por `.../sources-debt-paydown/…:12` | 3.ª versión = autoridad final (copia completa de la 2.ª + mandato de opción vacía); 4 scenarios por tipo restaurados desde la base |
| 3 | `create-source-form-validacion-cliente-espeja-discriminador` | `.../bloque-6-frontend/…:140` → `MODIFIED` por `.../web-source-upload-and-delete/…:52` | delta = autoridad sobre lo que cambió; 2 cláusulas normativas y 4 scenarios restaurados desde la base |
| 4 | `use-create-source-mutation-http` | `.../bloque-6-frontend/specs/sources-management/spec.md:194` | intacto |
| 5 | `tipos-api-ts-espejan-contrato-backend-congelado` | `.../bloque-6-frontend/specs/sources-management/spec.md:236` | intacto |
| 6 | `queued-status-renderizado-sin-polling` | `.../bloque-6-frontend/specs/sources-management/spec.md:278` | intacto |
| 7 | `alta-de-fuente-gateada-por-permiso-nombrado` | `.../bloque-6-frontend/specs/sources-management/spec.md:307` | intacto |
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
| 18 | `tabla-de-fuentes-una-columna-un-hecho` | `.../sources-table-column-normalization-and-sorting/specs/sources-management/spec.md:68` | `ADDED` |
| 19 | `orden-de-columna-solo-donde-ordenar-significa-algo` | `.../sources-table-column-normalization-and-sorting/specs/sources-management/spec.md:136` | `ADDED` |
| 20 | `comparador-de-orden-locale-estable-y-nulls-last` | `.../sources-table-column-normalization-and-sorting/specs/sources-management/spec.md:206` | `ADDED` |
| 21 | `filtro-por-columna-conjuntos-cerrados-con-dropdown` | `.../sources-table-column-normalization-and-sorting/specs/sources-management/spec.md:274` | `ADDED` |
| 22 | `un-solo-control-por-campo-filtrado` | `.../sources-table-column-normalization-and-sorting/specs/sources-management/spec.md:319` | `ADDED` |
| 23 | `orden-de-operaciones-filtrar-ordenar-paginar` | `.../sources-table-column-normalization-and-sorting/specs/sources-management/spec.md:346` | `ADDED` |
| 24 | `orden-y-filtro-son-cliente-sobre-el-dataset-completo` | `.../sources-table-column-normalization-and-sorting/specs/sources-management/spec.md:380` | `ADDED` |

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

### Metadatos heredados de `sources-table-column-normalization-and-sorting`

| Field | Value |
|---|---|
| Capability | `sources-management` |
| Base spec | `openspec/changes/sources-debt-paydown/specs/sources-management/spec.md` |
| Change | `sources-table-column-normalization-and-sorting` |
| Carril | MEDIO (capability de UI nueva — ordenamiento y filtrado por columna —, sin migración, sin endpoint nuevo, sin auth/RLS) |
| Alcance | Cliente puro sobre el dataset completo en memoria; el backend no cambia (`list_sources` sigue sin paginación, ordering ni filtros) |
| Frontera registrada, no construida | Si el volumen de fuentes por proyecto creciera a miles, la paginación y el ordenamiento/filtrado deben mudarse al servidor en el mismo movimiento |

---

## Nota de testing — heredada de `bloque-6-frontend`

Esta capability es puramente de UI: formulario de alta de fuente contra el endpoint `POST /collections/{collection_id}/sources`. Los tests DEBEN:

- Existir y fallar (RED) antes de que `CreateSourceForm`, `SourceTypeSelector`, `SourceConfigFields` y `useCreateSource` existan; la implementación los hace pasar (GREEN). Esto aplica a cada componente y hook por separado.
- **Unit (Vitest + RTL)**: los componentes DEBEN recibir todo por props y emitir eventos — NUNCA hacer `fetch` directo ni leer el token crudo. Mockear `useCreateSource` con `vi.mock` en los tests de componentes. Para `useCreateSource`, mockear `lib/api/client.ts` y verificar que se llama con el body correcto y el header `Authorization: Bearer`. Para `useCan`, mockear el `authStore` de Zustand.
- **Validación client-side**: testear que cada tipo activa los campos correctos y que los campos requeridos por el discriminador producen error antes del submit (sin necesidad de llamada HTTP). El backend con 422 RFC 7807 es la autoridad — la validación cliente es defensiva, no exhaustiva.
- **RBAC**: el gate del alta es la **forma del sujeto** (`useIsAdminSubject`), no un permiso
  nombrado. Testear, mockeando el `authStore`, que el form **no** se renderiza para un sujeto
  Área+Nivel **con** `gestionar_fuentes_propias` concedido, y que **sí** se renderiza para el sujeto
  Admin sin esa clave. Tampoco alcanza con deshabilitar: el requirement
  `alta-de-fuente-gateada-por-permiso-nombrado` exige que el form **no esté en el DOM**. No depender
  de un Keycloak real en tests unit. (Previously: *"testear con `useCan("gestionar_fuentes_propias")`
  mockeado a `false`"*; antes, `useCan('WRITE')`. Cambió en el archivado de
  `admin-acceso-completo-y-shell`.)
- **E2E (Playwright)**: el sujeto Admin llega a `/sources` y ve el control de alta
  (`admin_ve_control_alta_source`, `tests/e2e/analyst-flow.spec.ts`); un sujeto que no es el Admin
  que entra a `/sources` ve el acceso denegado, sin tabla ni control de alta
  (`viewer_en_sources_ve_acceso_denegado_sin_alta`, `tests/e2e/viewer-flow.spec.ts`). Tests contra
  un backend de test con mock OIDC. (Previously: *"flujo de analyst completo (login → /sources →
  seleccionar tipo → completar campos → submit → ver estado "queued"); flujo de viewer (login →
  /sources → form ausente/deshabilitado)"*: desde `admin-acceso-completo-y-shell` sólo el Admin
  llega a `/sources`, así que ese flujo de analyst ya no es posible.)
- MUST NOT llamar a Keycloak real ni al backend real en los tests unit.

Runner:
```
npx vitest run apps/frontend/tests/unit/components/CreateSourceForm.test.tsx
npx vitest run apps/frontend/tests/unit/lib/api/useCreateSource.test.ts
npx playwright test apps/frontend/tests/e2e/analyst-flow.spec.ts apps/frontend/tests/e2e/viewer-flow.spec.ts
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

#### Scenario: un nombre presente en el caché igual se somete al servidor

- GIVEN el caché de `useSources` con el nombre "Informe" ya presente
- WHEN el usuario escribe "informe" y hace submit
- THEN la mutación se invoca igual, y el diálogo solo se abre con el 409 del servidor
- _Verificación vitest:_ `test_create_source_form_cache_hit_still_submits_to_the_server`
  — reescrito desde `test_create_source_form_client_precheck_opens_dialog_without_network_call`,
  que aseveraba lo OPUESTO

> **Por qué se invirtió este scenario (RESIL-004).** La versión anterior exigía que un acierto de
> caché abriera el diálogo SIN llamar al servidor, y eso **se embarcó y se rompió en dev**. El
> precheck del cliente no puede conocer `overwrite_available` ni calcular un `suggested_name` —solo
> la búsqueda acotada del servidor puede (design.md D5)—, así que el diálogo que abría renderizaba
> **cero acciones**: el usuario veía únicamente "Cancelar", sin poder sobrescribir ni versionar, en
> el camino feliz de la propia feature. Un acierto de caché es una PISTA (el caché tolera hasta 5
> minutos de desactualización), nunca una autoridad. El servidor decide.

---

### Requirement: use-create-source-mutation-http

`useCreateSource` MUST ser un hook de TanStack Query (useMutation) definido en `lib/api/useCreateSource.ts`.
MUST disparar `POST /collections/{collection_id}/sources` con body `{ name, config }` donde `config`
incluye el campo `type` discriminador. MUST adjuntar el header `Authorization: Bearer {token}`
vía `lib/api/client.ts` — MUST NOT leer el token directamente desde el store o sessionStorage
dentro del hook. MUST retornar `CreateSourceResponse` (`{ source_id, job_id, status: "queued" }`)
en caso de 201. MUST relanzar un `ApiError` parseado desde el body RFC 7807 en caso de 422 u
otro error HTTP (el componente maneja el error vía `onError` de useMutation).

El `collection_id` MUST ser un parámetro del hook o de `mutate` — MUST NOT derivarse de ningún
lugar que no sea el contexto de proyecto activo pasado explícitamente.

MUST NOT importar `lib/auth/` directamente — el token llega a través de `lib/api/client.ts`
(frontera arquitectónica §0 del design).

#### Scenario: useCreateSource llama a POST /collections/{collection_id}/sources con el body correcto

- **GIVEN** `lib/api/client.ts` mockeado para retornar `{ source_id: "s-1", job_id: "j-1", status: "queued" }` con status 201
- **AND** `useCreateSource` renderizado en un wrapper con `QueryClientProvider`
- **WHEN** se llama `mutate({ collection_id: "proj-1", name: "Mi fuente", config: { type: "manual", filename: "doc.pdf", content_type: "application/pdf" } })`
- **THEN** `client.ts` es llamado con `POST /collections/proj-1/sources` y body `{ name: "Mi fuente", config: { type: "manual", filename: "doc.pdf", content_type: "application/pdf" } }`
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
- `GoogleDriveConfig`: `{ type: "google_drive"; folder_id: string; file_id?: string; drive_id?: string; relative_path?: string }`
- `OpenProjectConfig`: `{ type: "openproject"; project_identifier: string; api_url: string }`
- `TranscriptConfig`: `{ type: "transcript"; meeting_id: string }`
- `VideoConfig`: `{ type: "video"; video_url: string }`
- `ManualConfig`: `{ type: "manual"; filename: string; content_type: string }`
- `SourceConfig`: discriminated union de los 5 tipos anteriores discriminada por `type`
- `CreateSourceRequest`: `{ name: string; config: SourceConfig }`
- `CreateSourceResponse`: `{ source_id: string; job_id: string; status: string }`
- `SyncStatus`: union literal del conjunto **cerrado** de estados de sincronización que el backend
  publica; MUST NOT ser `string`, porque un `string` no obliga a la UI a contemplar los siete
  casos (`api-endpoints` norma cinco textualmente; el conjunto cerrado publicado tiene siete)

MUST NOT inventar campos que no existan en el backend (ej. `api_key`, `project_url`, `text`).
MUST NOT omitir campos requeridos. Si el backend cambia el schema, `types/api.ts` MUST ser
actualizado en el mismo PR.

(Previously: `GoogleDriveConfig` era `{ type: "google_drive"; folder_id: string }` y no existía
`SyncStatus`. **Este requirement obliga a que el cambio de schema del backend y el de `types/api.ts`
viajen en el mismo PR**, así que el delta de `source-config-schema` lo arrastra por contrato — no es
una mejora opcional.)

#### Scenario: tipos son compatibles con el contrato del backend (typecheck)

- **GIVEN** los tipos definidos en `types/api.ts`
- **WHEN** se ejecuta `npx tsc --noEmit`
- **THEN** exit code 0 — el compilador no reporta errores de tipo en los tipos de la API
- _Verificación:_ `npm run typecheck` (`tsc --noEmit`) desde `apps/frontend`
  — **corregido en la tarea 5.2**: la cita anterior nombraba `test_api_types_typecheck_clean`,
  un test de vitest que no existe y que **no podría** hacer este trabajo. El instrumento de un
  escenario de compilación es el compilador, no el runner de tests.

#### Scenario: CreateSourceRequest con tipo openproject tiene project_identifier y api_url

- **GIVEN** el tipo `CreateSourceRequest` con `config` de tipo `OpenProjectConfig`
- **WHEN** se construye `{ name: "n", config: { type: "openproject", project_identifier: "p", api_url: "https://op.example.com" } }`
- **THEN** TypeScript acepta la construcción sin error (inferencia de tipo en tiempo de compilación)
- _Verificación:_ `npm run typecheck` sobre la fixture `openProjectConfig` de
  `apps/frontend/types/api.test-types.ts` — **corregido en la tarea 5.2**: la cita anterior
  nombraba `test_openproject_config_type_accepts_correct_fields`, que no existe. La cobertura
  equivalente sí: la fixture se compila con `tsc`, y su forma en runtime la afirma el `it(...)`
  `"OpenProjectConfig has project_identifier and api_url"` de `types/api.test.ts`. Se cita por
  **nombre de símbolo** y no por línea, a propósito.

#### Scenario: SourceConfig con campo api_key no compila (campo no existe en el backend)

- **GIVEN** el tipo `SourceConfig`
- **WHEN** se intenta asignar `{ type: "openproject", project_identifier: "p", api_url: "u", api_key: "secret" }` a `SourceConfig`
- **THEN** TypeScript rechaza la asignación con error de compilación (excess property check)
- _Verificación:_ `npm run typecheck` sobre la fixture negativa `_badOpenProject` de
  `apps/frontend/types/api.test-types.ts`, cuyo `@ts-expect-error excess legacy api_key field
  must be rejected` **falla la compilación si el campo de más deja de ser rechazado**
  — **corregido en la tarea 5.2**: la cita anterior nombraba
  `test_source_config_rejects_unknown_fields`, que no existe.

#### Scenario: un estado de sync fuera del conjunto cerrado no compila

- **GIVEN** el tipo `SyncStatus`
- **WHEN** se intenta asignarle un literal que no pertenece al conjunto publicado por el backend
- **THEN** TypeScript rechaza la asignación
- _Verificación vitest:_ `test_sync_status_type_rejects_a_value_outside_the_closed_set`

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

- **GIVEN** `client.ts` mockeado — `POST /collections/{id}/sources` retorna 201 con status "queued"
- **WHEN** el usuario hace submit y la mutación completa
- **THEN** `client.ts` fue llamado exactamente una vez (el POST inicial)
- **AND** NO se realizó ninguna llamada a una URL que contenga `/jobs/`
- _Verificación vitest:_ `test_create_source_form_does_not_poll_jobs_endpoint`

---

### Requirement: alta-de-fuente-gateada-por-permiso-nombrado

El control de alta de fuente —el botón "+ Nueva fuente" de `/sources` y el formulario de alta por
conector— MUST estar **ausente del DOM** para todo sujeto que **no sea el Admin**, y **presente**
para el sujeto Admin. MUST NOT bastar con deshabilitarlo ni ocultarlo por CSS: el requerimiento
exige que la acción *"no esté disponible en la UI"* (§3, gating transversal). El botón de submit
MUST NOT ser accesible aunque se altere el DOM manualmente — defensa adicional: el backend retorna
403 a todo sujeto que no sea el Admin.

**El Admin es el único que puede subir documentos a mano.** La visibilidad MUST determinarse por la
**forma del sujeto** ya resuelta por el backend (`useIsAdminSubject`), y **MUST NOT** depender de
`gestionar_fuentes_propias` ni de ningún otro permiso de plataforma: el Admin nunca los ejerce
(`access_resolution.py:295-296`), así que un gate por esa clave deja el alta **inalcanzable para
todos**. Qué pasa con la clave en el catálogo lo decide `design`; los dos mecanismos cumplen este
requirement.
(Previously: la visibilidad se determinaba con `useCan("gestionar_fuentes_propias")`
—`app/(app)/sources/page.tsx:110` y `components/organisms/CreateSourceForm.tsx:272`—, y el
*"supuesto explícito"* fijaba que el permiso que gatea el alta era esa clave. Antes, `useCan('WRITE')`.)

#### Scenario: un sujeto que no es Admin no tiene el control de alta en el DOM

- **GIVEN** un sujeto Área+Nivel con `gestionar_fuentes_propias` concedido
- **WHEN** se renderiza el formulario de alta por conector (`CreateSourceForm`)
- **THEN** el form y el botón de submit NO están presentes en el DOM
- **AND** no están meramente deshabilitados ni ocultos por CSS
- _Verificación vitest:_ `test_source_form_absent_without_permission` — **EXISTENTE, cambia de
  conducta**: MUST declarar un sujeto Miembro **con** la clave concedida y afirmar la ausencia; con
  la clave en `false` el test no distingue el gate nuevo del viejo
  (Previously: GIVEN *"un usuario cuyo permiso de gestionar fuentes propias está en `false`"*.)

#### Scenario: el Admin tiene el control de alta

- **GIVEN** el sujeto Admin, que no tiene `gestionar_fuentes_propias`
- **WHEN** se renderiza la página de sources, y por separado el formulario de alta por conector
- **THEN** el botón "+ Nueva fuente" está presente en la página, y el form con su submit está
  presente en el componente
- _Verificación vitest:_ `test_sources_page_shows_nueva_fuente_to_the_admin_subject`
  (`sources-page.test.tsx`; es el caso que hoy deja el botón fuera del DOM)
- _Y verificación vitest:_ `test_source_form_present_with_permission` (`CreateSourceForm.test.tsx`) —
  **EXISTENTE, cambia de conducta**: MUST renderizar como sujeto Admin **sin** la clave
- _Y verificación vitest:_ `test_sources_page_nueva_fuente_button_opens_the_new_area_source_modal` —
  **EXISTENTE**; MUST renderizar como sujeto Admin

#### Scenario: E2E — un Miembro no llega al alta

- **GIVEN** un usuario autenticado contra el mock OIDC que no es el sujeto Admin
- **WHEN** navega a `/sources`
- **THEN** ve el mensaje de acceso denegado
- **AND** NO existe un botón o formulario para crear una nueva fuente
- _Verificación playwright:_ `viewer_en_sources_ve_acceso_denegado_sin_alta` —
  **reemplaza** a `viewer_accede_sources_page_pero_no_ve_form` (`tests/e2e/viewer-flow.spec.ts:69`),
  cuyo nombre y cuerpo afirman que el viewer *accede* a la página; ver `frontend-e2e
  §rbac-viewer-no-ve-control-alta-source`
  (Previously: el scenario estaba **SUSPENDIDO** porque el gate vivía en un componente sin punto de
  entrada. Con la página gateada por sujeto, la cadena completa vuelve a ser verificable.)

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
- **THEN** ninguno de los dos importa `stores/authStore`, `stores/collectionStore` ni `lib/auth/`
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

El componente que RENDERIZA las filas de fuentes MUST aceptar un prop opcional
`onRequestDelete?: (sourceId) => void`; el control de borrado MUST renderizarse solo cuando ese
prop se provee, y en su ausencia el componente queda exactamente como antes (sin control de
borrado).

`SourcesPanel` MUST poseer el flujo de borrado: la consulta del permiso, el estado open/close de
`DeleteConfirmDialog` y la mutación `useDeleteSource`. El control de borrado MUST ser visible solo
cuando el permiso de borrado está concedido y MUST permanecer **ausente** —no meramente
deshabilitado— para todo usuario que no lo tenga.
(Previously: el gate era `useCan("DELETE", projectId)` y el texto nombraba `org_admin`/
`project_manager` como los únicos con DELETE, y `analyst`/`qa` como poseedores de `Action.WRITE`
pero no de `Action.DELETE`.)

> **Nota conservada del archivo original, sigue vigente:** este requirement nombraba `SourceList`,
> que era el componente de fila cuando se escribió. Hoy la página renderiza `SourceTableRow` dentro
> de `SourcesTable`, con el MISMO contrato de prop. `SourceList` sigue existiendo y cumpliendo el
> contrato, pero ya no tiene call site de producción. Se conserva porque este requirement y
> `source-list-keyed-by-source-id` lo nombran normativamente; retirarlo de verdad exige su propio
> delta de spec, no un barrido de código muerto.

> **Decision registrada (2026-09-08)**: **ningun** permiso del requerimiento autoriza borrar una
> fuente ajena, y el producto CONFIRMO que el borrado lo hace el Admin. El borrado MUST quedar
> restringido al **sujeto Admin** (`require_admin_subject()`) y un sujeto Area+Nivel NO puede
> recibirlo. La eleccion sigue siendo deliberadamente restrictiva: abrirla despues es barato,
> cerrarla despues es una fuga.
>
> Esto reemplaza al *"supuesto explicito, y el mas fragil de este delta"* anterior, cuyo *"hasta
> que exista requirement"* esta vencido. Su puntero a `Hueco abierto` **en el delta de
> `rbac-authorization`** apuntaba a una seccion que no existe en
> `openspec/specs/rbac-authorization/spec.md`: ese texto vive en el delta archivado,
> `openspec/changes/archive/areas-niveles-proyectos-mvp1/specs/rbac-authorization/spec.md`.
> Ver tambien `api-endpoints SSdelete-source-action-delete-tier`.

#### Scenario: el gate de borrado pregunta por el SUJETO Admin, no por un permiso nombrado

Este escenario existe porque la "Decision registrada" de arriba --el borrado queda restringido al
sujeto Admin y un sujeto Area+Nivel NO puede recibirlo-- no tenia ningun escenario que lo aseverara,
y su test si existia y no lo citaba ningun requirement.

- **GIVEN** `SourcesPanel` renderizando su lista de fuentes
- **WHEN** se resuelve la afordancia de borrado
- **THEN** se consulta el sujeto Admin (`useIsAdminSubject`) y se lo invoca **sin argumentos**
- **AND** NO se consulta ningún `permission_key`: ninguno de los 11 del requerimiento autoriza
  borrar una fuente ajena, así que pedir uno devolvería `false` para siempre y escondería el control
  sin que ningún test se pusiera rojo
- _Verificación vitest:_ `test_the_delete_gate_asks_for_the_admin_subject_not_a_permission`
  (`apps/frontend/tests/unit/SourcesPanel.test.tsx:359`) — test EXISTENTE. Asevera `toHaveBeenCalledWith()` sin argumentos, que es la forma que
  discrimina: un `mockReturnValue` ignora los argumentos y seguiría verde si el gate cambiara de
  sujeto

#### Scenario: sin el permiso de borrado no hay afordancia de borrado

- **GIVEN** la consulta del permiso de borrado mockeada a `false`
- **WHEN** `SourcesPanel` renderiza su lista de fuentes
- **THEN** no hay botón de borrado ni disparador de diálogo en el DOM
- _Verificación vitest:_ **contradicción con el brief** — el nombre citado (`analyst, qa, and viewer see no delete affordance`) no existe en el código, ni como string ni con esa forma. El commit `d5a4af5` ya había migrado `SourcesPanel.test.tsx` a permiso nombrado ANTES de este delta, dejando `test_no_delete_controls_in_success_state`, que comparte exactamente esta propiedad (permiso de borrado mockeado a `false` ⇒ sin botón de borrado). Puente en vez de renombre: este archivo usa la convención `test_snake_case`, no oraciones en inglés natural, así que forzar el nombre pedido rompería la convención local sin motivo

#### Scenario: con el permiso, la afordancia aparece y el borrado se confirma

- **GIVEN** la consulta del permiso de borrado mockeada a `true`
- **WHEN** el usuario hace click en borrar en una fila y confirma en `DeleteConfirmDialog`
- **THEN** `useDeleteSource` se llama con el id de esa fila
- _Verificación vitest:_ **contradicción con el brief** — mismo caso que el escenario anterior: el nombre citado no existe. Comparte propiedad con `test_delete_controls_visible_and_confirm_calls_useDeleteSource_with_row_id` (`SourcesPanel.test.tsx`), ya migrado a permiso nombrado por `d5a4af5`

#### Scenario: un error de borrado mantiene el diálogo abierto con copy específico

- **GIVEN** `useDeleteSource` mockeado para fallar
- **WHEN** el usuario confirma un borrado
- **THEN** el diálogo sigue abierto y muestra el mensaje de error, aseverado como **cadena** y no sólo por presencia (la presencia sola pasaría también con el copy genérico)
- _Verificación vitest:_ `test_delete_error_keeps_dialog_open_with_distinct_409_copy` (`apps/frontend/tests/unit/SourcesPanel.test.tsx:257`) y `test_delete_error_without_http_status_still_shows_generic_message` (`apps/frontend/tests/unit/SourcesPanel.test.tsx:294`) — tests EXISTENTES
- _Alcance, acotado a propósito:_ el THEN decía antes "...y la query de la lista de fuentes **no se invalida**". Ninguno de los dos tests asevera eso: `useDeleteSource` está mockeado, así que la invalidación —y su ausencia— viven dentro del hook. **La NO-invalidación tampoco está cubierta a este nivel.** Prometerla era la misma clase de defecto que el escenario de éxito de abajo

#### Scenario: un borrado exitoso cierra el diálogo

- **GIVEN** `useDeleteSource` mockeado para tener éxito
- **WHEN** el usuario confirma un borrado
- **THEN** `DeleteConfirmDialog` deja de estar en el DOM
- _Verificación vitest:_ `test_delete_success_closes_dialog` (`apps/frontend/tests/unit/SourcesPanel.test.tsx:445`) — test EXISTENTE
- _Alcance, acotado a propósito:_ el THEN decía antes "la query de la lista **se invalida** y la fila desaparece", y el test no verifica ninguna de las dos cosas: `useDeleteSource` está **mockeado**, así que la invalidación de query vive dentro del hook y no se ejercita a este nivel, y la fila no se re-renderiza porque los datos de la lista también son un mock. **La invalidación de query NO está cubierta en este nivel** y se declara acá en vez de inventarle cobertura. Su escenario negativo tiene el mismo agujero, y por eso se acotó igual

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

A source row in status `failed` MUST show a failure reason drawn from a closed, predefined set of
user-facing messages, plus a correlation identifier the user can reference when asking for help —
in **every** surface that lists sources, the `/sources` table included (see
`fila-fallida-de-la-tabla-expone-motivo-y-codigo`). The row MUST NOT display an exception string, an
HTTP-like status code, a file path, or any other server-internal detail. A failure that does not
match any known reason MUST degrade to a generic message rather than showing nothing or raw data.
The correlation identifier is the source `id` (first 8 characters shown, full value available).

The closed set, produced by the failure-code classifier in `application/services/` (formerly
`_failure_code()` in `api/routers/sources.py`; see `ingestion-pipeline
§reintento-de-fuente-fallida-con-lista-cerrada-de-codigos`) and consumed by `FAILURE_REASON_COPY` in
`apps/frontend/components/molecules/SourceList.tsx`, MUST be:
`parse_failed`, `persistence_failed`, `storage_failed`, `timeout_failed`, `orphaned`,
`drive_fetch_failed`, `drive_too_large`, `no_text_extracted`, `enqueue_failed`,
`invalid_job_payload`, `embedding_throttled`, plus the fallback `unknown`. Both halves of each pair
MUST change together; a code on only one side is not complete. The `SourceSummary` schema
description (OpenAPI) and the `SourceSummary` comment in `apps/frontend/types/api.ts` MUST list the
same set.

The **retryable** codes are `embedding_throttled`, `orphaned`, `persistence_failed`,
`enqueue_failed`, `storage_failed` and `timeout_failed` (backend-owned allowlist; the frontend
mirrors it, see `fila-fallida-reintentable-ofrece-reintentar`).

Rules per class that the copy MUST honour:

1. `persistence_failed` — failure **after a successful parse** other than embedding saturation. Its
   copy MAY assert the file was read, MUST point to «Reintentar» and MUST NOT instruct «Sobrescribir»
   nor a re-upload (a Drive source has nothing to re-upload).
2. `storage_failed` — any `StorageError` while retrieving the raw object. Its copy MUST NOT claim the
   file was read and MUST NOT instruct a re-upload. The worker MUST distinguish it **by exception
   type**, in an `except StorageError` branch above the generic one. Its copy MUST point to
   «Reintentar» and MAY keep the team plus correlation identifier as the path if it happens again.
3. `embedding_throttled` — the embeddings provider stayed saturated after the automatic retries
   (`ingestion-pipeline` §saturacion-de-embeddings-reintenta-el-job-con-espera-creciente). Its copy,
   in voseo, MUST say the provider was saturated and that it was retried automatically, MUST NOT
   claim the file was read or saved, MUST NOT instruct «Sobrescribir» nor any action a Drive source
   cannot perform, and MUST point to «Reintentar» as the path to reprocess it.
4. `timeout_failed` — its copy MUST keep naming the size as the likely cause and the advice to split
   the file, MUST NOT claim the file was read nor instruct «Sobrescribir», and MAY offer «Reintentar»
   as a first attempt.
5. `orphaned` and `enqueue_failed` — their copy MUST point to «Reintentar», MUST NOT blame the file
   and MUST NOT instruct a re-upload nor «Sobrescribir».
6. Every retryable code's copy MUST name «Reintentar», in voseo and short. **No non-retryable code's
   copy MUST mention «Reintentar»**: the row offers no such action, and the copy of those codes does
   not change in this cycle.

(Previously: la regla 3 exigía nombrar el identificador de correlación como el camino para
reprocesar la fuente —el equipo la re-encolaba con el comando de operación—; `persistence_failed`
mandaba a volver a subir con «Sobrescribir»; `orphaned` y `enqueue_failed` mandaban a subirla de
nuevo; `storage_failed` mandaba al equipo; no había reglas 4 a 6 ni lista de reintentables; el
clasificador vivía en `api/routers/sources.py`.)

#### Scenario: a classified failure shows its mapped reason and a correlation id

- GIVEN a source in status `failed` with a recognized failure class
- WHEN the row is rendered
- THEN it shows the corresponding closed-set message and a correlation identifier
- _Verificación vitest:_ `test_failure_reason_parse_failed`, `test_correlation_id_renders_first_8_chars_with_full_id_in_title` (`apps/frontend/tests/unit/SourceList.test.tsx`)

#### Scenario: an unclassified failure degrades to generic copy, never raw internals

- GIVEN a source in status `failed` with a failure class outside the known set
- WHEN the row is rendered
- THEN it shows the generic fallback message and a correlation identifier, and no raw exception text, status code, or internal path appears anywhere in the DOM
- _Verificación vitest:_ `test_failure_reason_unknown_degrades_to_generic`, `test_failure_reason_for_a_genuinely_unrecognized_future_code_degrades_to_generic`, `test_failure_reason_null_degrades_to_generic_never_raw`

#### Scenario: the classifier emits exactly the closed set

- GIVEN each producer prefix or literal, and an arbitrary raw text
- WHEN the classifier runs with status `failed` and that raw text
- THEN it returns the matching code, `"unknown"` for the arbitrary text, and `None` for a non-failed status
- _Verificación pytest:_ `test_failure_code_classifies_the_closed_set` (existente, `tests/unit/test_list_sources_endpoint.py`; **cambia**: importa el clasificador desde `application/services/`)

#### Scenario: a chunk-persistence failure shows its actionable copy

- GIVEN a source `failed` whose raw diagnostic came from a `persist_chunks` failure
- WHEN the backend classifies it and the row is rendered
- THEN the classifier returns `"persistence_failed"` and the row shows its mapped copy, which names «Reintentar», does not contain «Sobrescribir» and is not the generic one
- _Verificación pytest:_ `test_failure_code_classifies_persist_chunks_failure_as_dedicated_sentinel`, `test_post_parse_failure_still_classifies_as_persistence_failed`
- _Verificación vitest:_ `test_failure_reason_persistence_failed_is_actionable_not_generic` — **EXISTENTE, cambia de conducta**: hoy asevera `/sobrescribir/`; MUST aseverar `/reintentar/` y la ausencia de `/sobrescribir/`

#### Scenario: a storage-retrieval failure never claims the file was read

- GIVEN a source `failed` whose ingestion raised a `StorageError` from `get_object`
- WHEN the backend classifies it and the row is rendered
- THEN the classifier returns `"storage_failed"`, and the copy neither claims the file was read nor instructs «Sobrescribir»
- _Verificación pytest:_ `test_failing_get_object_never_classifies_as_persistence_failed`, `test_failing_get_object_writes_storage_prefix_and_never_parses`, `test_failure_code_classifies_storage_retrieval_failure_as_its_own_sentinel`
- _Verificación vitest:_ `test_failure_reason_storage_failed_does_not_claim_the_file_was_read`

#### Scenario: an embedding-saturation failure has its own code and a Drive-safe copy

- GIVEN a source `failed` whose diagnostic starts with `embedding_throttled: `
- WHEN the backend classifies it and the row is rendered
- THEN the classifier returns `"embedding_throttled"`, never `"persistence_failed"` nor `"unknown"`
- AND the copy mentions the automatic retry and «Reintentar», does not contain «Sobrescribir», "Leímos" nor "subilo", and is not the generic message
- _Verificación pytest:_ `test_failure_code_classifies_embedding_throttling_as_its_own_sentinel` (`tests/unit/test_list_sources_endpoint.py`)
- _Verificación vitest:_ `test_failure_reason_embedding_throttled_never_sends_to_overwrite_or_claims_the_file_was_read` (`SourceList.test.tsx`) — **EXISTENTE, cambia de conducta**: hoy asevera `/equipo/` y la ausencia de `/botón/`; MUST aseverar `/reintentar/` y dejar de exigir `/equipo/`

#### Scenario: a timeout keeps the size advice and may offer a retry

- GIVEN a source `failed` with code `timeout_failed`
- WHEN the row is rendered
- THEN the copy names the size and splitting the file, names «Reintentar», and contains neither «Sobrescribir» nor "Leímos el archivo"
- _Verificación vitest:_ `test_failure_reason_timeout_failed_offers_retry_but_still_names_size_and_splitting` (`SourceList.test.tsx`; reemplaza al test que citaba `test_failure_reason_timeout_failed_blames_size_and_never_promises_a_plain_retry`, cuyo nombre deja de ser cierto)

#### Scenario: every retryable code points to «Reintentar» and no other code does

- GIVEN each code of the closed set
- WHEN its copy is rendered
- THEN the copy of each of the six retryable codes matches `/reintentar/i`, and the copy of every non-retryable code (and the generic fallback) does not
- _Verificación vitest:_ `test_failure_reason_mentions_retry_exactly_for_the_retryable_codes` (`SourceList.test.tsx`, `it.each` sobre el conjunto cerrado)

#### Scenario: the published schema names every code

- GIVEN the closed set above
- WHEN `SourceSummary.model_json_schema()["description"]` is read
- THEN every code of the set appears in it
- _Verificación pytest:_ `test_source_summary_schema_description_names_every_failure_code` (`tests/unit/test_list_sources_endpoint.py`)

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

### Requirement: tabla-de-fuentes-una-columna-un-hecho (agregado por `sources-table-column-normalization-and-sorting`)

La tabla de `/sources` MUST renderizar exactamente estas columnas, en este orden:

`Documento | Formato | Colección | Fragmentos | Tipo | Estado | Sincronización | Acciones`

Siete columnas base; la octava (`Acciones`) MUST renderizarse **sólo** cuando el rol habilita el
borrado (per `delete-affordance-gated-by-delete-tier`) **o** el reintento (per
`fila-fallida-reintentable-ofrece-reintentar`); hoy los dos son del sujeto Admin.

Cada columna MUST llevar **un solo hecho**:

| Header | Contenido | Campo |
|---|---|---|
| `Documento` | el nombre de la fuente | `SourceSummary.name` |
| `Formato` | el label del formato de archivo, o "Sin formato" | `SourceSummary.format_label` |
| `Colección` | el nombre de la colección **de esa fila** | etiqueta de cliente: `collection_name` de la colección cuya respuesta trajo la fila |
| `Fragmentos` | la cantidad de chunks, "—" cuando es 0 | `SourceSummary.chunk_count` |
| `Tipo` | el chip de tipo de fuente | `SourceSummary.type` |
| `Estado` | el chip de estado de ingesta | `SourceSummary.status` |
| `Sincronización` | el **indicador de solo lectura** del estado de sincronización | estado de sync del backend |
| `Acciones` | los controles de la fila: reintentar (solo fila fallida reintentable) y borrar | — |

La columna `Acciones` MUST alojar los dos controles en una sola línea, sin que la fila crezca.

Esto **reemplaza deliberadamente** el mapeo anterior, en el que la celda `Sincronización` empacaba
DOS chips (tipo + estado de ingesta) y el header `Estado` etiquetaba el Switch. Ese mapeo era fiel al
frame de Figma (`932:22366`) y era la fuente de un defecto de nombres: el dropdown "Estado" de la
toolbar filtraba `.status`, que se mostraba bajo el header `Sincronización`. Después de este cambio
`Estado` nombra el estado de ingesta y `Sincronización` nombra el estado de sincronización, así que
**el nombre y el dato coinciden**.

La desviación respecto de Figma MUST quedar documentada en los docstrings de `SourcesTable.tsx` y
`SourceTableRow.tsx` como **deliberada y ahora mayor** (el frame tiene 5 columnas; esta tabla tiene
7 u 8), nunca como una brecha de fidelidad pendiente de cerrar.

La celda `Sincronización` MUST mostrar el estado de sincronización de esa fuente, servido por el
backend, y MUST NOT ser accionable: no MUST exponer control alguno que modifique estado (ni Switch
operable, ni botón, ni menú). **La unidad de sincronización del producto es la carpeta vinculada, no
el documento**, así que un control por fila implicaría un opt-out por documento que ningún
requerimiento pide. Cualquier control de "sincronizar ahora" pertenece al nivel de carpeta, en la
pantalla del Área, y está **fuera de alcance de este ciclo**. El reintento de ingesta **no** es un
control de sincronización: vive en `Acciones`, no en `Sincronización`.

El valor mostrado MUST leerse del servidor (invalidación de query o polling) y MUST NOT derivarse de
un callback de mutación: el sync es diferido y la fila puede no estar montada cuando resuelve. El
refresco MUST NOT depender de navegar a la misma ruta — un `<Link>` a la URL actual no produce
cambio de estado.

(Previously: `Acciones` contenía solo el control de borrado y se renderizaba solo cuando el rol
habilitaba el borrado. Antes: el Switch de `Sincronización` MUST seguía renderizándose siempre `disabled` y
`aria-checked="false"` porque no existía ningún endpoint de sync/resync en `sources.py`, así que no
había valor que el control pudiera leer ni escribir.)

#### Scenario: la fila renderiza siete celdas sin Acciones y ocho con Acciones

- **GIVEN** un `SourceSummary` cualquiera
- **WHEN** se renderiza `SourceTableRow` sin `onRequestDelete` ni `onRequestRetry`
- **THEN** la fila tiene exactamente 7 celdas
- **AND** con `onRequestDelete` presente tiene exactamente 8
- _Verificación vitest:_ `test_source_table_row_renders_as_a_table_row_with_seven_cells`,
  `test_sources_table_renders_eight_cells_per_row_when_onRequestDelete_is_supplied`

#### Scenario: con solo el reintento habilitado también hay columna Acciones

- **GIVEN** una fila `failed` reintentable
- **WHEN** se renderiza `SourceTableRow` con `onRequestRetry` y sin `onRequestDelete`
- **THEN** la fila tiene exactamente 8 celdas y la octava contiene el botón de reintento y ningún control de borrado
- _Verificación vitest:_ `test_source_table_row_renders_eight_cells_when_only_onRequestRetry_is_supplied` (`apps/frontend/tests/unit/components/SourceTableRow.test.tsx`)

#### Scenario: cada celda de la fila está en su posición normada

- **GIVEN** una fuente con `name`, `format_label`, `chunk_count`, `type` y `status` distinguibles
- **WHEN** se leen las celdas por posición
- **THEN** son, en orden: nombre, formato, colección, fragmentos, chip de tipo, chip de estado,
  indicador de sincronización, y (si aplica) los controles de la fila
- _Verificación vitest:_ `test_source_table_row_places_every_fact_in_its_own_positional_cell`

#### Scenario: el header renombrado ya no miente sobre el dato que etiqueta

- **GIVEN** la tabla renderizada
- **WHEN** se leen los headers en orden de documento
- **THEN** son `Documento`, `Formato`, `Colección`, `Fragmentos`, `Tipo`, `Estado`, `Sincronización`
  (más `Acciones` cuando el rol lo habilita)
- **AND** la celda bajo `Estado` contiene el chip de estado de ingesta
- **AND** la celda bajo `Sincronización` contiene el indicador de sincronización
- _Verificación vitest:_ `test_sources_table_renders_the_seven_headers_in_document_order_with_tipo_and_estado_split`
- _Verificación vitest:_ `test_source_table_row_estado_cell_holds_the_status_chip_and_sincronizacion_cell_holds_the_sync_indicator`
  (renombrado por la tarea 3.10 al dejar de haber Switch; antes citaba el mismo test terminado en `_holds_the_switch`)

#### Scenario: la celda de sincronización muestra el estado y no es accionable

- **GIVEN** una fuente cuyo estado de sync es "suspendida por movimiento"
- **WHEN** se renderiza la fila
- **THEN** la celda `Sincronización` comunica ese estado
- **AND** no contiene ningún control interactivo (ni `switch`, ni `button`, ni `checkbox`)
- _Verificación vitest:_ `test_sincronizacion_cell_shows_the_state_and_exposes_no_interactive_control`

#### Scenario: los siete estados de sync son visualmente distinguibles

- **GIVEN** siete filas, una por cada estado normado del conjunto cerrado
- **WHEN** se leen sus celdas de `Sincronización`
- **THEN** cada una expone un texto accesible distinto
- _Verificación vitest:_ `test_sincronizacion_cell_renders_a_distinct_accessible_label_per_state`
- **NOTA de reconciliación (cinco → siete):** el spec original de `sources-management` normaba
  **cinco** estados textualmente. El conjunto cerrado que el backend publica y que la UI implementa
  tiene **siete**; los dos agregados son `removed_in_drive` y `not_synced`. Este delta unifica en
  siete en todas sus menciones (`:29`, este escenario y el bloque de tipos del final), y hay un test
  que prueba que las siete etiquetas son distintas entre sí.

#### Scenario: el estado se refresca sin navegar ni depender de la fila montada

- **GIVEN** la tabla montada y un cambio de estado de sync en el servidor
- **WHEN** se invalida la query de fuentes
- **THEN** la celda refleja el estado nuevo
- **AND** ningún `onSuccess` de mutación participa del refresco
- _Verificación vitest:_ `test_sync_state_refreshes_by_query_invalidation_not_by_mutation_callback`

(Previously: la celda `Colección` era *"el nombre de la ÚNICA colección de la respuesta"*, un solo
prop del caller pintado igual en todas las filas, y la lista de columnas de este requirement todavía
decía `Proyecto` aunque el header ya se llamaba `Colección`.)

#### Scenario: con varias colecciones, cada fila nombra la suya

- **GIVEN** la selección con dos colecciones, `"Tienda Nube"` y `"Otro Proyecto"`, con una fuente cada una
- **WHEN** se renderiza la tabla
- **THEN** la celda `Colección` de cada fila muestra el nombre de la colección de esa fila, no el de
  la otra
- _Verificación vitest:_ `test_sources_table_renders_each_rows_own_collection_name`
  (`SourcesTable.test.tsx`)

---

### Requirement: orden-de-columna-solo-donde-ordenar-significa-algo (agregado por `sources-table-column-normalization-and-sorting`)

Las columnas ordenables MUST ser exactamente **`Documento`, `Formato`, `Colección`, `Fragmentos`,
`Tipo` y `Estado`**. `Sincronización` y `Acciones` MUST NOT exponer ningún control de orden, y el
motivo MUST quedar escrito en un comentario en cada una:

- `Sincronización` — ya tiene dato de backing, pero ordenar por él no es una necesidad declarada por
  ningún requerimiento, y agregarlo sería inventar comportamiento. Se mantiene sin control de orden
  **por decisión de alcance, no por falta de campo**.
- `Acciones` — no es dato.

`Colección` MUST ordenar por el **nombre visible** de la colección de cada fila, con el mismo
comparador (`es`, `numeric`) y el mismo desempate por `name` ascendente que el resto de las columnas
(`§comparador-de-orden-locale-estable-y-nulls-last`). No tiene nulos: toda fila lleva la colección
cuya respuesta la trajo. `Colección` MUST NOT tener filtro de columna: el selector de colecciones de
la toolbar ya filtra ese campo, y dos controles sobre un campo son dos fuentes de verdad
(`§un-solo-control-por-campo-filtrado`).

(Previously: `Colección` MUST NOT exponía control de orden porque el endpoint es por colección en el
path y **todas las filas llevaban el mismo valor**. Con
`§seleccion-multiple-de-colecciones-en-fuentes` esa premisa cae: la tabla une las respuestas de
varias colecciones y la columna tiene valores distintos.)

(Previously: el motivo normado para `Sincronización` era *"es un Switch sin campo de backing;
ordenar filas por un control sin estado es ordenar por nada"* — afirmación que este ciclo vuelve
falsa al darle backing.)

El control de orden MUST ser un `<button>` real **dentro** del `<th>`, nunca un `onClick` sobre el
`<th>`: un `th` no es focusable ni activable por teclado, así que un handler ahí deja la columna
inalcanzable sin mouse. El `<th>` MUST llevar `aria-sort` con `ascending` / `descending` cuando es la
columna activa y `none` cuando no lo es.

Un click sobre una columna inactiva MUST ordenarla ascendente; sobre la columna activa ascendente
MUST invertirla a descendente; sobre la columna activa descendente MUST volver al estado **sin
orden**, y MUST resetear la dirección a `asc` junto con eso para que un click posterior en otra
columna no herede un `desc` rancio. El ciclo es de **tres** estados (asc → desc → sin orden).

El tercer estado no es una pulsación de más: **sin orden es el ORDEN DE FETCH**, y
`GET /collections/{collection_id}/sources` devuelve `ORDER BY s.created_at DESC` (`_LIST_SOURCES_SQL`),
o sea la fuente más nueva primero. Con varias colecciones elegidas, el orden de fetch es la
concatenación de las respuestas **en el orden en que `GET /collections` lista las colecciones**, cada
una con su propio `created_at DESC`: la más nueva de cada colección encabeza su tramo, no la más
nueva de todas — que es la vista que quiere alguien que acaba de subir un
documento. `SourceSummary` NO lleva `created_at`, así que el cliente no puede reconstruir ese orden
ordenando por ninguna columna: la única vuelta es dejar de ordenar. Un ciclo de dos estados vuelve
inalcanzable, salvo recargando, el orden con el que la página abre.

La objeción de legibilidad contra un tercer estado no sobrevive a lo que el estado significa:
asumía que "sin orden" era un estado POR COLUMNA, y entonces un `aria-sort="none"` sería ambiguo
con "ordenable pero inactiva". No es por columna, es de la tabla: cuando está activo NINGUNA
columna está ordenada, así que todos los encabezados leyendo "inactiva" es exactamente la verdad.

#### Scenario: cada columna ordenable ordena en las dos direcciones

- **GIVEN** filas con valores distinguibles en la columna
- **WHEN** se activa su control de orden una vez y luego otra
- **THEN** el primer click ordena ascendente y el segundo descendente
- _Verificación vitest:_ `test_sources_table_section_sorts_each_sortable_column_in_both_directions`
  (vive en `SourcesTableSection.test.tsx`, no en `SourcesTable.test.tsx`: `SourcesTable` reporta el
  cambio de orden hacia arriba pero no ordena nada, así que el test que prueba que ordenar de verdad
  reordena filas tiene que montar el componente que aplica el pipeline)

#### Scenario: el tercer click devuelve al orden de fetch

- **GIVEN** una columna ordenable ya activa en descendente
- **WHEN** se activa su control de orden una vez más
- **THEN** la tabla queda sin orden (`sortKey` nulo) y vuelve a renderizar el orden en que el
  endpoint devolvió las filas, y la dirección queda reseteada en `asc`
- _Verificación vitest:_ `test_toggling_the_active_descending_column_returns_to_the_unsorted_fetch_order`
  (que fija también el reset de la dirección) y
  `test_the_cycle_closes_so_a_fourth_press_sorts_ascending_again`

#### Scenario: las columnas no ordenables no exponen control de orden

- **GIVEN** la tabla renderizada con filas
- **WHEN** se buscan controles de orden en `Sincronización` y `Acciones`
- **THEN** no hay ninguno
- _Verificación vitest:_ `test_sources_table_exposes_no_sort_control_on_sync_or_actions`
  (renombrado por `selector-multiple-de-colecciones`: el nombre anterior incluía `project` y el test
  afirmaba también la ausencia de control en `Colección`, que ahora es ordenable)

#### Scenario: Colección ordena por el nombre de la colección de cada fila

- **GIVEN** filas de tres colecciones cuyos nombres ordenan distinto que su orden de fetch
- **WHEN** se activa el control de orden de `Colección` una vez y luego otra
- **THEN** el primer click agrupa las filas por nombre de colección ascendente y el segundo
  descendente, y dentro de una misma colección las filas siguen por `name` ascendente
- _Verificación vitest:_ `test_sources_table_section_sorts_by_collection_in_both_directions`
  (`SourcesTableSection.test.tsx`) y `test_sources_table_collection_column_is_sortable`
  (`SourcesTable.test.tsx`)

#### Scenario: aria-sort refleja la columna activa y su dirección

- **GIVEN** la tabla ordenada por `Formato` descendente
- **WHEN** se leen los `aria-sort` de todos los `<th>`
- **THEN** el de `Formato` es `descending` y el de cada otra columna ordenable es `none`
- _Verificación vitest:_ `test_sources_table_aria_sort_reflects_the_active_column_and_direction`

---

### Requirement: comparador-de-orden-locale-estable-y-nulls-last (agregado por `sources-table-column-normalization-and-sorting`)

El comparador MUST usar `Intl.Collator`/`localeCompare` con locale **`es`**, nunca `<` sobre strings.
Este dataset contiene "Especificação", "Requisição" y castellano acentuado; una comparación por code
point ordena los acentuados después de la `z` (`"Á"` es U+00C1, `"Z"` es U+005A), lo que produce un
orden visiblemente equivocado en la única columna que el usuario lee primero.

El orden MUST ser **estable**: la clave secundaria MUST ser `name` **ascendente siempre**, en las dos
direcciones y para toda columna. Con muchas filas compartiendo formato o estado los empates son la
norma, no un caso borde, y sin desempate determinístico las filas se sacuden entre renders.

`format_label` es nullable a propósito (una fuente de connector no tiene `content_type` y renderiza
"Sin formato"). Las filas con `format_label == null` MUST ordenarse **últimas en las dos
direcciones** — nulls-last, elegido explícitamente y verificado en ambas, no heredado del
comportamiento accidental del comparador.

Las columnas `Tipo` y `Estado` MUST ordenarse por su **label visible**, no por el valor crudo del
enum: el usuario ve "Transcripción pendiente", no `pending_transcription`, y los dos órdenes no
coinciden (`completed, failed, pending_transcription, processing, queued` vs `Completado, En cola,
Fallido, Procesando, Transcripción pendiente`).

Ese ejemplo justifica la mitad de `Estado`, no la de `Tipo`, y la diferencia importa para poder
verificar el MUST. Para el conjunto CERRADO de 5 valores de `SourceType`, el orden por enum y el
orden por label son **idénticos** (`google_drive`/Google Drive < `manual`/Manual <
`openproject`/OpenProject < `transcript`/Transcript < `video`/Video — `g < m < o < t < v` en los
dos), así que NINGÚN fixture tomado de datos reales puede distinguir una implementación que ordena
por label de una que ordena por el enum crudo. Por eso los resolvers de label MUST seguir siendo
**inyectados** (`SourceLabelResolvers`): esa costura es el único lugar donde la mitad de `Tipo` de
este requirement es demostrable, inyectando un mapeo cuyo orden de labels invierta el del enum.
Un test que use los labels reales para `Tipo` es caracterización, no verificación, y su nombre no
debe afirmar lo contrario.

#### Scenario: un valor acentuado que una comparación naive ubicaría mal

- **GIVEN** filas nombradas `"Zapato"` y `"Ábaco"`
- **WHEN** se ordena `Documento` ascendente
- **THEN** `"Ábaco"` va primero
- **AND** `"Zapato" < "Ábaco"` es `true` por code point, así que el orden correcto sólo puede venir
  del collator
- _Verificación vitest:_ `test_sort_sources_orders_accented_names_by_es_locale_not_code_point`

#### Scenario: `Tipo` ordena por el label que devuelve el resolver, no por el enum

- **GIVEN** un resolver de labels inyectado que mapea `google_drive` a `"Zeta"` y `video` a `"Alfa"`
- **WHEN** se ordena `Tipo` ascendente
- **THEN** la fila `video` va primero y la `google_drive` segunda
- **AND** por enum crudo el orden sería el inverso (`google_drive < video`), así que sólo la
  implementación basada en el label pasa
- _Verificación vitest:_ `test_sort_sources_orders_type_by_its_visible_label` (el caso con datos
  reales vive aparte, como `test_sort_sources_orders_type_in_the_expected_order_for_the_real_taxonomy`,
  y es caracterización: no puede fallar si la implementación vuelve al enum crudo)

#### Scenario: nulls-last en las dos direcciones

- **GIVEN** filas con `format_label` `"CSV Document"`, `null` y `"PDF Document"`
- **WHEN** se ordena `Formato` ascendente y luego descendente
- **THEN** la fila con `null` es la última en ambos casos
- _Verificación vitest:_ `test_sort_sources_puts_null_format_last_in_both_directions`

#### Scenario: el desempate es determinístico con tres filas empatadas

- **GIVEN** tres filas con el mismo `format_label` y nombres `"Gamma"`, `"Alfa"`, `"Beta"`
- **WHEN** se ordena `Formato` en cualquier dirección
- **THEN** las tres quedan en orden `Alfa`, `Beta`, `Gamma`
- _Verificación vitest:_ `test_sort_sources_breaks_ties_by_name_ascending_in_both_directions`

---

### Requirement: filtro-por-columna-conjuntos-cerrados-con-dropdown (agregado por `sources-table-column-normalization-and-sorting`)

Los filtros de columna MUST repartirse por la forma del dominio, no uniformemente:

- `Documento` — texto libre. Es la única columna genuinamente abierta.
- `Formato`, `Tipo`, `Estado` — **dropdown**, nunca caja de texto. Son conjuntos cerrados; una caja
  de texto invita a escribir "PDF" y no matchear nada porque el label es "PDF Document".
- `Fragmentos` — **sin filtro**, sólo orden. Un rango numérico son dos inputs más para una necesidad
  que nadie declaró; el orden ya responde "cuáles son las más grandes".
- `Colección` — **sin filtro**. Valor único en todas las filas.
- `Sincronización`, `Acciones` — **sin filtro**.

Las opciones de cada dropdown MUST derivarse del conjunto de filas **SIN filtrar**, no del filtrado
actual: derivarlas del filtrado hace que las opciones desaparezcan mientras el usuario angosta, lo
que se lee como pérdida de datos. Derivar MUST NOT usar `GET /collections/{id}/sources/formats` — las
filas ya cargadas llevan todo label presente, y derivar del dato **no puede** ofrecer una opción que
devuelva cero filas, mientras que el endpoint sí puede.

El dropdown de `Formato` MUST ofrecer su propia opción **"Sin formato"** para las filas con
`format_label == null`, porque son un valor real y filtrable, no una ausencia de valor.

#### Scenario: las opciones se derivan del conjunto sin filtrar

- **GIVEN** filas con formatos `"PDF Document"` y `"CSV Document"`
- **WHEN** el filtro de `Formato` ya está puesto en `"PDF Document"`
- **THEN** el dropdown sigue ofreciendo `"CSV Document"`
- _Verificación vitest:_
  `test_sources_table_section_derives_filter_options_from_the_unfiltered_rows`

#### Scenario: Fragmentos y Proyecto no exponen filtro

- **GIVEN** la tabla renderizada
- **WHEN** se buscan controles de filtro en `Fragmentos` y `Colección`
- **THEN** no hay ninguno
- _Verificación vitest:_ `test_sources_table_exposes_no_filter_control_on_fragmentos_or_proyecto`

#### Scenario: Sin formato es una opción propia del dropdown de Formato

- **GIVEN** filas con `format_label` `"PDF Document"` y `null`
- **WHEN** se elige la opción "Sin formato"
- **THEN** queda visible únicamente la fila con `format_label == null`
- _Verificación vitest:_ `test_sources_table_section_filters_to_the_rows_with_no_format_label`

---

### Requirement: un-solo-control-por-campo-filtrado (agregado por `sources-table-column-normalization-and-sorting`)

El dropdown "Estado" de la toolbar MUST **mudarse** a la columna `Estado`. Dos controles filtrando el
mismo campo son dos fuentes de verdad para un solo estado — exactamente la forma que ya produjo bugs
en esta página.

La caja de búsqueda de la toolbar MUST quedarse, pero MUST convertirse en una búsqueda **global**
sobre las columnas de texto: `name`, el label de formato, el label de tipo y el label de estado. Hoy
busca sólo `name`, lo que la volvería un duplicado exacto del filtro de columna `Documento`. Su label
y su placeholder MUST decir que busca en todas las columnas, no "por nombre".

#### Scenario: la toolbar ya no tiene dropdown de Estado

- **GIVEN** `SourcesFilterBar` renderizado
- **WHEN** se busca un control de filtro de estado en la toolbar
- **THEN** no hay ninguno
- _Verificación vitest:_ `test_filter_bar_renders_no_status_dropdown_the_estado_column_owns_it`

#### Scenario: la búsqueda global matchea una columna que NO es el nombre

- **GIVEN** una fuente llamada `"Reporte Anual"` con `format_label` `"PDF Document"`
- **WHEN** se escribe `"pdf"` en la búsqueda global
- **THEN** la fila queda visible
- _Verificación vitest:_ `test_sources_page_global_search_matches_a_non_name_column`

---

### Requirement: orden-de-operaciones-filtrar-ordenar-paginar (agregado por `sources-table-column-normalization-and-sorting`)

El orden MUST ser **filtrar → ordenar → paginar**, exactamente. Paginar antes de ordenar ordena sólo
la página visible mientras el header promete que el conjunto entero está ordenado — una interfaz que
miente sin fallar.

Todo cambio de filtro **y** todo cambio de orden MUST resetear la página a 1. La página ya lo hacía
para los filtros existentes; el reset MUST cubrir cada control nuevo, o el usuario aterriza en una
página vacía.

El estado de vista (clave de orden, dirección, y los filtros de columna) MUST viajar como **un solo
objeto con un solo setter**, no como un prop por campo: `SourcesTableSection` ya recibe siete props y
crecer a diez o doce los vuelve imposibles de mantener alineados. Los props de paginación
(`page` / `pageSize` / `onPageChange` / `onPageSizeChange`) quedan como están.

#### Scenario: la segunda página cambia según el orden, probando que se paginó al final

- **GIVEN** cuatro filas y `pageSize = 2`
- **WHEN** se ordena `Documento` ascendente y se pide la página 2
- **AND** luego se ordena descendente y se pide la página 2
- **THEN** las filas de la página 2 son distintas en los dos casos
- _Verificación vitest:_
  `test_sources_table_section_sorts_the_whole_set_before_paginating_not_the_visible_page`

#### Scenario: la página se resetea a 1 al cambiar un filtro y al cambiar el orden

- **GIVEN** la página en 2
- **WHEN** cambia cualquier filtro de columna, la búsqueda global, o el orden
- **THEN** la página vuelve a 1
- _Verificación vitest:_ `test_sources_page_resets_to_page_one_on_a_filter_change`,
  `test_sources_page_resets_to_page_one_on_a_sort_change`

---

### Requirement: orden-y-filtro-son-cliente-sobre-el-dataset-completo (agregado por `sources-table-column-normalization-and-sorting`)

El ordenamiento y el filtrado de esta tabla MUST ser puros y del lado del cliente sobre el dataset
**completo en memoria**, y el backend MUST NOT cambiar por este requirement. Cada colección
elegida se pide con una request propia (`GET /collections/{collection_id}/sources`, clave
`['sources', collection_id]`) que trae **todas** sus fuentes, y `list_sources` no acepta paginación,
ordering ni filtros. El dataset completo es la **unión** de esas respuestas.

(Previously: *"`useSources(projectId)` trae todas las fuentes del proyecto en una request"* — una sola
colección, una sola request.)

Esa es la precondición que hace correcto el diseño: un header de orden no puede mentir sobre filas
que no ve porque las ve todas. Si la cantidad de fuentes por proyecto creciera a miles, la paginación
MUST mudarse al servidor y el ordenamiento y el filtrado MUST mudarse con ella en el mismo cambio.
Esa frontera queda **registrada, no construida**.

**Excepción transitoria declarada (2026-10-08, `fuentes-carga-acotada`):** mientras alguna
colección sigue pendiente, la tabla muestra la unión de lo que ya llegó **sin anunciarlo**
(`§union-de-fuentes-por-coleccion-con-fallo-parcial-visible`); durante ese lapso el total de la
paginación y el orden son los del subconjunto que llegó. Es decisión del usuario, que prefirió
quitar el aviso de carga.

#### Scenario: las funciones de orden y filtro son puras y totales

- **GIVEN** una lista vacía, una lista con un `format_label` nulo, y una clave de orden nula
- **WHEN** se llama a las funciones de orden y filtro
- **THEN** ninguna tira, ninguna devuelve `undefined`, y ninguna muta el array de entrada
- _Verificación vitest:_ `test_sort_sources_is_total_and_does_not_mutate_its_input`,
  `test_filter_sources_is_total_on_an_empty_list_and_a_null_format_label`

#### Scenario: con una respuesta todavía en vuelo, la tabla muestra lo que llegó sin anunciarlo

- **GIVEN** dos colecciones elegidas, una ya respondida y otra todavía cargando
- **WHEN** se renderiza la tabla
- **THEN** las filas que llegaron se muestran y no hay ningún indicador de carga
- _Verificación vitest:_ `test_sources_panel_shows_arrived_rows_without_any_loading_notice`
  (`SourcesPanel.test.tsx`)

---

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

---

### Requirement: ruta-relativa-mostrada-sin-su-primer-segmento

La ruta relativa de una fuente proveniente de Drive MUST llegar a la UI **sin su primer segmento**
(§7.1 `:638-655`). Ese primer segmento ES la carpeta de sensibilidad, y mostrarlo filtra la
clasificación del documento a quien no tiene por qué verla.

**El recorte MUST ocurrir en el serializador de respuesta del backend, NO en el cliente** (D19).
Recortar en la UI dejaría el segmento clasificado viajando dentro del JSON, o sea que no recortaría
nada donde importa: cualquiera con la respuesta en la mano lee la sensibilidad. Tampoco vive en la
query, porque la misma fila de `drive_file_state` la consumen otros lectores que necesitan el valor
completo. El valor **almacenado** MUST seguir completo (ver `drive-sync`).

> **Corregido en la tarea 5.2.** La versión previa de este requirement decía *"el recorte MUST vivir
> en la capa de presentación"* y citaba tres verificadores de vitest que nunca se escribieron, porque
> D19 movió el recorte al backend antes de que existieran. Un MUST que la implementación contradice
> y tres citas colgadas son el mismo defecto visto dos veces; se cierran juntos.

Una ruta de un solo segmento (archivo en la raíz de la carpeta vinculada) MUST llegar vacía, nunca
con ese único segmento.

#### Scenario: la ruta mostrada no revela la carpeta de sensibilidad

- **GIVEN** una fuente cuya ruta almacenada es `Confidencial/Contratos/acuerdo.docx`
- **WHEN** el backend serializa la fuente
- **THEN** la ruta publicada es `Contratos/acuerdo.docx`
- **AND** no contiene `Confidencial`
- _Verificación pytest:_ `test_relative_path_response_strips_the_sensitivity_first_segment`

#### Scenario: ninguna de las tres sensibilidades aparece como primer segmento

- **GIVEN** rutas almacenadas que empiezan con `Público interno`, `Restringido` y `Confidencial`
- **WHEN** el backend las serializa
- **THEN** ninguna ruta publicada empieza con alguno de esos tres literales
- _Verificación pytest:_ `test_relative_path_response_never_starts_with_a_sensitivity_label`

#### Scenario: una ruta de un solo segmento no filtra nada

- **GIVEN** una fuente cuya ruta almacenada es `Restringido/informe.pdf`
- **WHEN** el backend serializa la fuente
- **THEN** la ruta publicada es `informe.pdf`
- _Verificación pytest:_ `test_relative_path_response_handles_a_file_at_the_linked_folder_root`

#### Scenario: una ruta que es SOLO el segmento clasificado no publica nada

- **GIVEN** una fuente cuya ruta almacenada es `Confidencial`, sin separador
- **WHEN** el backend serializa la fuente
- **THEN** la ruta publicada es vacía, nunca ese único segmento
- _Verificación pytest:_ `test_relative_path_response_shows_nothing_for_a_single_segment_path`

---

### Requirement: la-pantalla-de-gestion-de-fuentes-es-solo-del-admin

La ruta `/sources` MUST mostrar su contenido **únicamente al sujeto Admin**. Es la capa de ruta de
la decisión del usuario; las otras dos son la entrada de menú
(`frontend-app-shell §user-menu-navigation-surface`) y los endpoints
(`api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`). **Ocultar la
entrada no es autorizar**, y un Miembro llega igual por URL directa o por un marcador guardado.

Un sujeto que no es Admin y entra a `/sources` MUST ver, dentro del shell, un **mensaje de acceso
denegado** —el mismo tratamiento que ya dan las rutas de Roles y permisos a quien no tiene el
permiso—, y **MUST NOT** ver la tabla, el selector de colección ni el botón "Nueva fuente". La ruta
**MUST NOT** redirigir fuera del shell ni romperse.

La página **MUST NOT** emitir ninguna petición a la superficie de fuentes (listado, `/formats`,
subida) **mientras el sujeto no esté resuelto como Admin**: ni para un Miembro, ni durante la ventana
en que la identidad todavía no resolvió. Un 403 del servidor es la defensa, no el camino normal.

El criterio de "es Admin" MUST ser la forma del sujeto ya resuelta por el backend
(`useIsAdminSubject`, `lib/auth/useCan.ts:139`), y **MUST NOT** derivarse de un permiso nombrado.

**Precedencia sobre los scenarios existentes:** todo scenario vigente que renderiza la página
`/sources` —en esta capability y en `chat-query §las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`
(su control positivo `/sources` sigue pidiendo un proyecto)— se entiende ejecutado por el **sujeto
Admin**, y sus verificadores MUST renderizar con claims de sujeto Admin. Con claims de Miembro, esos
tests medirían el mensaje de acceso denegado en vez de su propio contrato.

**Qué pierde el usuario, dicho acá porque es deliberado:** un Miembro de área pierde ver sus
fuentes y subirlas. Sigue consultando en el chat según su alcance.

#### Scenario: un Miembro que entra por URL ve acceso denegado y la página no pide nada

- **GIVEN** un sujeto Área+Nivel con los 5 permisos de plataforma concedidos y colecciones en su alcance
- **WHEN** navega directo a `/sources`
- **THEN** ve el mensaje de acceso denegado, sin tabla, sin selector y sin "Nueva fuente"
- **AND** no se emite ninguna petición al listado de fuentes ni a `/formats`
- _Verificación vitest:_ `test_sources_page_denies_a_member_without_requesting_the_sources_surface`
  (con los 5 permisos: un gate por `gestionar_fuentes_propias` pasaría sin ellos)

#### Scenario: mientras la identidad no resolvió, la página no pide fuentes

- **GIVEN** la página montada con la identidad todavía sin resolver
- **WHEN** se renderiza
- **THEN** no se emite ninguna petición a la superficie de fuentes
- _Verificación vitest:_ `test_sources_page_requests_nothing_before_the_subject_resolves`

#### Scenario: el Admin ve todas las colecciones de su conjunto, vinculadas o no

- **GIVEN** el sujeto Admin con un conjunto resuelto que incluye una colección con carpeta de Drive
  vinculada y otra sin
- **WHEN** abre `/sources`
- **THEN** el selector ofrece las dos
- _Verificación vitest:_ `test_sources_selector_offers_collections_without_a_linked_drive_folder` —
  **EXISTENTE** (`sources-page.test.tsx`); MUST renderizar con claims de sujeto Admin. La UI ya
  cumple esta conducta; lo que el cambio agrega es que el Admin **tenga** todas las colecciones
  (`level-access-grants §el-completado-inserta-todo-grant-del-admin-faltante-de-forma-idempotente`)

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

### Requirement: la-copy-de-estados-vacios-de-fuentes-dice-coleccion

Los textos de estado vacío de la pantalla de fuentes MUST decir **colección**, no **proyecto**. Son
dos, los dos en `SourcesPanel`:

| Estado | Hoy | Debe decir |
|---|---|---|
| sin colección seleccionada | "Seleccioná un proyecto para ver sus fuentes." | colección |
| colección sin fuentes | "No hay fuentes ingresadas aún para este proyecto." | colección |
| varias colecciones sin fuentes | — | "No hay fuentes ingresadas aún en las colecciones elegidas." |

Es la misma deriva de nomenclatura del renombre ADR-040 que el delta de `chat-query` corrige en el
selector: el componente, el hook, el store, el endpoint y el modelo de respuesta ya dicen colección,
y sólo la copy visible quedó atrás.

**La conducta MUST NOT cambiar.** `/sources` sigue pidiendo al menos una colección antes de llamar a
la API. "Sin colección seleccionada" es, desde `§seleccion-multiple-de-colecciones-en-fuentes`, la
**selección de fuentes vacía** (el usuario destildó todas, o el conjunto resuelto no tiene ninguna),
no la ausencia de `activeCollectionId`, que `/sources` ya no lee
—el endpoint está anidado bajo `/collections/{collection_id}/sources` y exige membresía, así que ahí
la colección seleccionada sí decide qué se pide—, y `/sources` **MUST** seguir ofreciendo el conjunto
resuelto **completo**, sin el filtro por carpeta vinculada que norma la bitácora: una colección sin
carpeta de Drive es una colección legítima a la que se le van a cargar fuentes.

El control positivo de alcance que ya vive en `chat-query`
—`§las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`, scenario *"`/sources` sigue
pidiendo un proyecto"*— MUST seguir verde con la copy nueva: su propiedad es que el prompt **existe**,
no cuál es su cadena.

#### Scenario: sin colección seleccionada, fuentes pide elegir una colección

- **GIVEN** la pantalla de fuentes con la selección de fuentes vacía
- **WHEN** se renderiza
- **THEN** el prompt nombra colección y no contiene "proyecto"
- **AND** no se emite ninguna petición de fuentes
- _Verificación vitest:_ `test_sources_page_prompt_says_collection_and_still_skips_the_request` — **EXISTENTE**
  (reemplaza la aserción literal que `sources-page.test.tsx` tenía sobre la cadena vieja exacta, que
  quedaría roja. La segunda mitad es el control anti-vacuidad: sin ella, borrar el prompt entero
  haría pasar el test)

#### Scenario: una colección sin fuentes lo dice nombrando colección

- **GIVEN** una colección activa cuyo listado devuelve cero fuentes
- **WHEN** se renderiza el panel
- **THEN** el mensaje nombra colección y no contiene "proyecto"
- _Verificación vitest:_ `test_sources_panel_empty_message_says_collection` — **EXISTENTE**
  (hoy `SourcesPanel.test.tsx:192` afirma `/no hay fuentes ingresadas/i`, que matchea con la copy
  vieja y con la nueva: ese test **no puede fallar** por este cambio, así que hace falta uno que sí)

(Previously: *"`/sources` sigue pidiendo una colección antes de llamar a la API"*, con "sin colección"
leído como `activeCollectionId` nulo, y el scenario partía de *"la pantalla de fuentes sin colección
activa"*.)

---

### Requirement: seleccion-multiple-de-colecciones-en-fuentes

La toolbar de `/sources` MUST ofrecer un selector de colecciones con checks
(`CollectionMultiSelector`, `frontend-design-system §selector-multiple-de-colecciones-accesible`) que
permita elegir **todas**, **una** o **algunas** de las colecciones del conjunto resuelto
(`GET /collections`), vinculadas o no a una carpeta de Drive.

- **Por defecto, al entrar sin nada recordado, la selección MUST ser "Todas".**
- La selección MUST recordarse durante la sesión del navegador en `sessionStorage` (nunca
  `localStorage`, la misma regla XSS que `collectionStore`), bajo una clave **propia**,
  `mobeats_kb.sources_collection_selection`.
- "Todas" MUST guardarse como el valor simbólico `"all"`, **no** como la lista de ids: una colección
  que se agregue al conjunto resuelto después MUST aparecer sola bajo "Todas". **Sólo** activar la
  fila "Todas" MUST producir `"all"`. Una lista que hoy cubre todo el conjunto —tildada una por una,
  o recordada mientras el conjunto se achicó— MUST seguir siendo lista y MUST NOT convertirse sola en
  `"all"`: eso extendería en silencio la selección a colecciones futuras que el usuario no eligió.
  El selector la muestra como lista (`frontend-design-system §selector-multiple-de-colecciones-accesible`).
- Una selección recordada como lista MUST resolverse contra el conjunto resuelto actual: un id que ya
  no está en él se descarta, nunca se pide.
- La selección de fuentes **MUST NOT** leer ni escribir `activeCollectionId` del `collectionStore`:
  ese valor es del chat. Elegir colecciones en `/sources` MUST NOT cambiar la colección del chat.
- Destildar la última colección **está permitido**: la selección vacía muestra el prompt de
  `SourcesPanel` ("Seleccioná una colección para ver sus fuentes.") y **no** emite ninguna petición
  de fuentes (`§la-copy-de-estados-vacios-de-fuentes-dice-coleccion`).
- Todo cambio de selección MUST resetear la página a 1, igual que un cambio de filtro.
- Si `GET /collections` falla, la pantalla MUST decirlo; MUST NOT mostrar el prompt de "Seleccioná"
  como si el usuario no hubiera elegido nada.

#### Scenario: al entrar, la selección es Todas

- **GIVEN** el sujeto Admin con dos colecciones en su conjunto resuelto, una vinculada y otra no, y
  nada recordado en la sesión
- **WHEN** abre `/sources`
- **THEN** el selector dice "Todas las colecciones" y se piden las fuentes de las dos
- **AND** la tabla muestra las filas de las dos
- _Verificación vitest:_ `test_sources_page_defaults_to_all_collections_of_the_resolved_set`
  (`sources-page.test.tsx`), `test_sources_selection_defaults_to_all` (`sourcesSelectionStore.test.ts`)

#### Scenario: la selección se recuerda en la sesión

- **GIVEN** el usuario eligió sólo una colección
- **WHEN** la página se vuelve a montar en la misma sesión
- **THEN** sigue elegida sólo esa colección
- _Verificación vitest:_ `test_sources_page_remembers_the_selection_for_the_session`,
  `test_sources_selection_persists_in_session_storage_under_its_own_key`

#### Scenario: "Todas" incluye una colección nueva

- **GIVEN** la selección guardada como `"all"`
- **WHEN** el conjunto resuelto pasa a tener una colección más
- **THEN** la colección nueva queda elegida sin que el usuario haga nada
- _Verificación vitest:_ `test_resolve_all_includes_every_collection_of_the_resolved_set_even_a_new_one`
  (`sourcesSelection.test.ts`)

#### Scenario: una lista que cubre todo el conjunto no se vuelve "Todas" sola

- **GIVEN** tres colecciones y el usuario las tilda una por una
- **WHEN** tilda la última que faltaba
- **THEN** la selección se guarda como la lista de las tres, no como `"all"`
- **AND** una colección que se agregue después al conjunto **no** queda elegida
- _Verificación vitest:_ `test_checking_every_collection_one_by_one_stores_the_list_not_all`
  (`sourcesSelection.test.ts`), `test_multi_selector_ticking_every_collection_keeps_a_list_not_all`
  (`CollectionMultiSelector.test.tsx`)

#### Scenario: una colección que salió del conjunto no se pide

- **GIVEN** una selección recordada como lista con un id que ya no está en el conjunto resuelto
- **WHEN** se resuelve la selección
- **THEN** ese id no se pide
- _Verificación vitest:_ `test_resolve_a_list_keeps_only_ids_still_in_the_resolved_set`

#### Scenario: elegir colecciones en fuentes no cambia la colección del chat

- **GIVEN** `activeCollectionId` con un valor
- **WHEN** el usuario cambia la selección en `/sources`
- **THEN** `activeCollectionId` y su clave de `sessionStorage` quedan como estaban
- _Verificación vitest:_ `test_sources_page_selection_never_changes_the_chat_active_collection`,
  `test_sources_selection_never_writes_the_chat_active_collection`

#### Scenario: sin poder cargar las colecciones, la pantalla lo dice

- **GIVEN** `GET /collections` falla
- **WHEN** se renderiza `/sources`
- **THEN** aparece un aviso de que no se pudieron cargar las colecciones, y no el prompt de elegir una
- _Verificación vitest:_ `test_sources_page_reports_when_the_collections_cannot_be_loaded`

---

### Requirement: union-de-fuentes-por-coleccion-con-fallo-parcial-visible

Cada colección elegida MUST pedirse con **una query propia** sobre la **misma clave** que
`useSources`, `['sources', collection_id]`, para que las invalidaciones existentes (borrado, alta,
timeout) sigan refrescando la colección que tocan. Cada fila MUST etiquetarse en el cliente con el
`collection_id` y el nombre de la colección cuya respuesta la trajo; el orden de la unión MUST ser el
de las colecciones en el conjunto resuelto, y dentro de cada una el de su respuesta. Filtrar →
ordenar → paginar sigue siendo de cliente sobre la unión (`§orden-de-operaciones-filtrar-ordenar-paginar`).

- **Carga**: mientras **ninguna** colección respondió, el panel MUST NOT renderizar nada: ni esqueleto,
  ni spinner, ni el texto de estado vacío (decir "no hay fuentes" antes de que llegue una respuesta
  sería falso).
  Si **algunas** respondieron, MUST mostrar sus filas y **nada más** sobre las pendientes: ni un
  indicador de estado (`role="status"`), ni un texto "Cargando las fuentes de …", ni el texto de
  estado vacío. Se muestran porque esperar a la más lenta castiga todas las demás; no se anuncia la
  carga por decisión del usuario (2026-10-08), que acepta que mientras haya pendientes el total de
  la paginación y el orden sean los de lo que ya llegó.
  El texto de estado vacío MUST aparecer solo cuando **ninguna** colección sigue pendiente.
- **Fallo parcial**: si falla la petición de una colección, la tabla MUST mostrar lo que llegó y un
  aviso (`role="alert"`) que **nombra** cada colección que falló, con un control "Reintentar" que la
  vuelve a pedir. Una colección fallida **MUST NOT** omitirse en silencio: una tabla con una colección
  de menos es indistinguible de una colección sin fuentes.
- **Fallo total**: si fallan todas, el panel MUST mostrar el estado de error, nombrando las colecciones
  y con "Reintentar".

(Previously: *"Si **algunas** respondieron, MUST mostrar sus filas **y** un indicador de estado
(`role="status"`) que nombra las colecciones que faltan."*)

#### Scenario: la unión etiqueta cada fila con su colección

- **GIVEN** dos colecciones con una fuente cada una
- **WHEN** se unen sus respuestas
- **THEN** cada fila lleva el `collection_id` y el nombre de su colección, en el orden del conjunto
- _Verificación vitest:_ `test_union_labels_every_row_with_its_collection_id_and_name`
  (`collectionSources.test.ts`)

#### Scenario: una query por colección, sobre la clave compartida

- **GIVEN** dos colecciones elegidas
- **WHEN** se monta el hook de la unión
- **THEN** hay exactamente una query `['sources', id]` por colección, y invalidar una la vuelve a pedir
- _Verificación vitest:_ `test_use_sources_of_collections_uses_one_sources_query_per_collection_on_the_shared_key`
  (`useSources.test.ts`)

#### Scenario: mientras ninguna colección respondió, el panel no renderiza nada

- **GIVEN** el conjunto resuelto todavía cargando, o colecciones elegidas sin ninguna respuesta aún
- **WHEN** se renderiza el panel
- **THEN** el panel está vacío: sin esqueleto, sin spinner, sin "no hay fuentes" y sin "Seleccioná"
- _Verificación vitest:_ `test_renders_nothing_while_the_collections_set_is_loading`,
  `test_renders_nothing_while_no_collection_has_answered`,
  `test_sources_panel_renders_nothing_while_no_collection_has_answered` (`SourcesPanel.test.tsx`)

#### Scenario: una colección que falla se nombra y se reintenta

- **GIVEN** dos colecciones elegidas, una responde y la otra falla
- **WHEN** se renderiza el panel
- **THEN** la tabla muestra las filas de la que respondió
- **AND** un aviso nombra la que falló, y "Reintentar" la vuelve a pedir **solo a ella**: las
  colecciones que respondieron MUST NOT volver a pedirse
- _Verificación vitest:_ `test_sources_panel_names_the_failed_collection_and_retries_it`
  (`SourcesPanel.test.tsx`), `test_union_keeps_arrived_rows_and_names_the_failed_collection`,
  `test_use_sources_of_collections_reports_a_failed_collection_without_dropping_the_others`,
  `test_sources_panel_retry_re_requests_only_the_failed_collection_through_the_real_hook`
  (`SourcesPanel.retry-integration.test.tsx`: panel + hook reales, solo `apiClient` mockeado)

#### Scenario: si fallan todas, el error las nombra

- **GIVEN** dos colecciones elegidas y las dos fallan
- **WHEN** se renderiza el panel
- **THEN** aparece el estado de error con los dos nombres y "Reintentar"
- _Verificación vitest:_ `test_sources_panel_all_failed_names_every_collection`

#### Scenario: con respuestas en vuelo, las que llegaron se muestran sin anunciar la carga

- **GIVEN** dos colecciones elegidas, una respondida y otra cargando
- **WHEN** se renderiza el panel
- **THEN** se ven las filas que llegaron
- **AND** no hay ningún `role="status"`, ningún texto "Cargando" y ningún `sources-partial-loading`
- _Verificación vitest:_ `test_sources_panel_shows_arrived_rows_without_any_loading_notice`
  (`SourcesPanel.test.tsx`), `test_union_reports_pending_collections_apart_from_failed_ones`

#### Scenario: con una colección pendiente, nunca se dice "no hay fuentes"

- **GIVEN** dos colecciones elegidas, una respondida **sin** fuentes y otra cargando
- **WHEN** se renderiza el panel
- **THEN** no aparece el estado vacío (`sources-empty`, "No hay fuentes…") ni ningún texto "Cargando"
- _Verificación vitest:_ `test_sources_panel_never_shows_the_empty_state_while_a_collection_is_pending`
  (`SourcesPanel.test.tsx`)

#### Scenario: el fallo parcial se sigue nombrando aunque otra colección esté pendiente

- **GIVEN** tres colecciones elegidas: una respondida, una fallida y una cargando
- **WHEN** se renderiza el panel
- **THEN** el `role="alert"` nombra solo la fallida, con "Reintentar"
- **AND** no hay ningún texto "Cargando" que nombre la pendiente
- _Verificación vitest:_ `test_sources_panel_names_the_failed_collection_while_another_is_still_pending`
  (`SourcesPanel.test.tsx`)

#### Scenario: varias colecciones sin fuentes lo dicen en plural

- **GIVEN** dos colecciones elegidas que responden sin fuentes
- **WHEN** se renderiza el panel
- **THEN** el mensaje dice "No hay fuentes ingresadas aún en las colecciones elegidas."
- _Verificación vitest:_ `test_sources_panel_empty_message_for_several_collections`

---

### Requirement: borrado-con-la-coleccion-de-la-fila

El `DELETE /collections/{collection_id}/sources/{source_id}` MUST llevar el `collection_id` **de la
fila** que se pidió borrar, nunca uno de la página: con varias colecciones en la tabla, "la colección
de la página" no existe, y usar una equivocada borra en otra colección o responde 404. El id de la
colección MUST congelarse junto con el nombre en el snapshot que se toma al abrir la confirmación
(`delete-affordance-gated-by-delete-tier`), para que siga siendo el correcto si la fila sale de la
lista con el diálogo abierto. La invalidación posterior MUST ser la de esa colección, que
`useDeleteSource` ya hace sobre `['sources', collection_id]`.

`source_id` identifica la fila sin ambigüedad en toda la unión: `sources.id` es `uuid PRIMARY KEY`
de una sola tabla, no un id por colección.

#### Scenario: borrar una fila de la segunda colección usa esa colección

- **GIVEN** la tabla con filas de dos colecciones
- **WHEN** se confirma el borrado de una fila de la segunda
- **THEN** la mutación recibe el `collection_id` de la segunda y el `source_id` de esa fila
- _Verificación vitest:_ `test_sources_panel_deletes_with_the_rows_own_collection`
  (`SourcesPanel.test.tsx`)

### Requirement: pedidos-de-fuentes-por-coleccion-con-concurrencia-acotada

Los `GET /collections/{collection_id}/sources` que emite el frontend MUST tener **como máximo 4
en vuelo a la vez** por pestaña del navegador, en total y no por pantalla: el tope lo impone un
semáforo de módulo que envuelve el fetch dentro del `queryFn` compartido (`sourcesQueryOptions` en
`lib/api/useSources.ts`), así que lo respetan `useSources`, `useSourcesOfCollections`, un remontaje
y cualquier otro consumidor de esa clave. El tope se nombra con una constante
(`SOURCES_FETCH_CONCURRENCY = 4`), elegida por debajo del `pool_size` 5 del backend para **reducir**
la ráfaga contra el pool. No garantiza que no se abran conexiones de overflow: el backend tiene 2
engines, una request mostró ~3 spans `connect`, y el tope es por pestaña y se comparte el pool con
los demás usuarios. El efecto real se mide después del deploy (tarea 4.1).

- Las claves `['sources', collection_id]`, el `retry` y la semántica de la unión MUST NOT cambiar.
- Un fetch que falla MUST liberar su lugar (`finally`): un error no puede achicar el tope.
- Un fetch encolado MUST arrancar en cuanto se libera un lugar, en orden de llegada (FIFO).
- El `queryFn` MUST pasarle al semáforo el `signal` de TanStack. Un fetch cuyo `signal` se aborta
  mientras está **encolado** (`cancelQueries`, el refetch de una invalidación, o la query que pierde
  su último observador) MUST salir de la cola y rechazar con el motivo del aborto, **sin** ocupar un
  lugar ni emitir la request: una query nueva no espera detrás de las abandonadas. Una request ya en
  vuelo no se aborta (`apiClient` no acepta `signal`: maneja su propio `AbortController`) y conserva
  su lugar hasta resolverse.
- El semáforo envuelve solo la request hoja (`apiClient`): ningún fetch encolado espera a otro
  fetch de la misma familia para completarse, así que no hay interbloqueo por anidamiento.

#### Scenario: con diez colecciones, nunca hay más de cuatro pedidos en vuelo

- **GIVEN** diez colecciones elegidas y un `apiClient` cuyas respuestas se resuelven a mano
- **WHEN** se monta `useSourcesOfCollections` y se van resolviendo las respuestas de a una
- **THEN** en ningún momento hay más de 4 llamadas sin resolver
- **AND** las diez terminan en `success` y la unión trae las filas de las diez
- _Verificación vitest:_ `test_sources_fetches_never_exceed_four_in_flight_and_all_resolve`
  (`useSources.test.ts`)

#### Scenario: un pedido que falla libera su lugar

- **GIVEN** seis colecciones elegidas y las primeras cuatro respuestas **rechazadas**
- **WHEN** se rechazan esas cuatro
- **THEN** las dos colecciones encoladas se piden, y terminan en `success`
- **AND** las cuatro rechazadas quedan en `error`
- _Verificación vitest:_ `test_a_failed_sources_fetch_releases_its_slot` (`useSources.test.ts`)

#### Scenario: los pedidos encolados salen en orden de llegada

- **GIVEN** diez colecciones elegidas, cuatro en vuelo y seis encoladas
- **WHEN** se van liberando los lugares de a uno
- **THEN** el orden de las llamadas a `apiClient` es el orden en que se encolaron
- _Verificación vitest:_ `test_queued_sources_fetches_start_in_arrival_order` (`useSources.test.ts`)

#### Scenario: un pedido cancelado mientras espera no sale nunca

- **GIVEN** catorce colecciones elegidas, cuatro en vuelo y diez encoladas
- **WHEN** se cancelan seis de las encoladas y después se van resolviendo las que salen
- **THEN** ninguna de las seis canceladas llama a `apiClient`
- **AND** las cuatro encoladas no canceladas salen igual, en orden de llegada, y nunca hay más de 4
  en vuelo
- _Verificación vitest:_ `test_a_sources_fetch_cancelled_while_queued_never_sends_its_request`
  (`useSources.test.ts`)
- _Verificación vitest (ventana del traspaso del lugar: el `signal` se aborta después de que el
  semáforo le cedió el lugar y antes de emitir la request):_
  `test_a_sources_fetch_aborted_during_the_slot_hand_over_never_sends_its_request`
  (`useSources.test.ts`; agregado al archivar, verify S1). **Acoplamiento declarado:** ese test
  engancha la ventana espiando `AbortSignal.prototype.removeEventListener`, así que depende de que
  `grant` desenganche el listener de `abort` sincrónicamente antes de `resolve()` y de que
  `cancelQueries` aborte sincrónicamente. Si se refactoriza `grant`, el test se reescribe **en el
  mismo commit**; sus dos aserciones centinela hacen que falle en rojo, no que pase en vacío.

#### Scenario: una query nueva no espera detrás de las abandonadas

- **GIVEN** diez colecciones elegidas, cuatro en vuelo y seis encoladas
- **WHEN** el usuario pasa a una sola colección distinta (las diez pierden sus observadores) y se
  libera un lugar
- **THEN** el siguiente pedido que sale es el de la colección nueva, no uno de los abandonados
- _Verificación vitest:_ `test_a_fresh_sources_fetch_does_not_wait_behind_abandoned_ones`
  (`useSources.test.ts`)

---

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

---

### Requirement: fila-fallida-de-la-tabla-expone-motivo-y-codigo

En la tabla de `/sources` (`SourceTableRow`), el chip de estado de una fila `failed` MUST ser un
disparador enfocable por teclado que abre un panel con el motivo del conjunto cerrado y el
identificador de correlación. El panel MUST abrirse con clic y con Enter/Espacio desde el foco (no
solo con hover), MUST cerrarse con Escape devolviendo el foco al disparador, y el disparador MUST
tener un nombre accesible que diga que muestra el motivo del fallo. El motivo MUST salir de la misma
función que usa `SourceRow` (`failureReasonFor`, exportada desde `SourceList.tsx`), sin duplicar el
mapa. MUST NOT agregarse columna: el disparador pertenece a la celda `Estado`. La acción de
reintento NO vive en este panel sino en la celda `Acciones`
(§tabla-de-fuentes-una-columna-un-hecho, §fila-fallida-reintentable-ofrece-reintentar); el panel solo
la nombra a través de la copia del motivo. El panel MUST ser flotante (popover renderizado
en un portal fuera de la tabla), de modo que los contenedores con `overflow` de la tabla no lo
recorten y la fila no crezca al abrirlo; MUST cerrarse también con un clic fuera de él, y si la fila
se desmonta con el panel abierto (filtro, orden, paginación o un refresco que la saca de la vista
tras un reintento), el panel MUST desaparecer con ella.
Una fila que no es `failed` MUST seguir mostrando el chip como hoy, no interactivo. El cambio MUST
pasar los guards transversales (token-ledger, text-field, contraste, no-light-mode).
(Previously: decía *"§tabla-de-fuentes-una-columna-un-hecho no cambia"*, que este cambio vuelve falso
al ampliar `Acciones`; no nombraba el reintento ni el desmontaje por refresco.)

#### Scenario: el chip de una fila fallida abre motivo y código con teclado

- **GIVEN** una fila `failed` con `failure_code = "embedding_throttled"`
- **WHEN** se enfoca el chip con Tab y se presiona Enter
- **THEN** se ve la copia de `embedding_throttled` y `Código:` con los 8 primeros caracteres del `id`, el `id` completo está disponible, y el panel está fuera de la fila (portal)
- _Verificación vitest:_ `test_failed_row_status_chip_opens_reason_and_correlation_id_from_keyboard` (`apps/frontend/tests/unit/components/SourceTableRow.test.tsx`)

#### Scenario: el chip abre con clic y cierra con Escape

- **GIVEN** la misma fila
- **WHEN** se hace clic en el chip y luego se presiona Escape
- **THEN** el panel se abre, se cierra y el foco vuelve al chip
- _Verificación vitest:_ `test_failed_row_reason_panel_opens_on_click_and_closes_on_escape_returning_focus`

#### Scenario: el panel se cierra con un clic fuera y desaparece si la fila se desmonta

- **GIVEN** la misma fila con el panel abierto
- **WHEN** se hace clic fuera del panel, o la fila se desmonta con el panel abierto
- **THEN** el panel se cierra; tras el desmontaje no queda contenido flotante en el documento y nada reacciona a clics ni a Escape
- _Verificación vitest:_ `test_failed_row_reason_panel_closes_on_a_second_click_and_on_an_outside_click`, `test_failed_row_reason_popover_disappears_when_the_row_unmounts_while_open`

#### Scenario: el disparador tiene nombre accesible y el panel no filtra internos

- **GIVEN** una fila `failed` con código desconocido
- **WHEN** se abre el panel
- **THEN** el disparador tiene nombre accesible, el panel muestra la copia genérica y el DOM no contiene texto crudo de excepción
- _Verificación vitest:_ `test_failed_row_reason_trigger_has_accessible_name_and_never_shows_raw_text`

#### Scenario: una fila no fallida no tiene disparador

- **GIVEN** una fila `completed`
- **WHEN** se renderiza
- **THEN** el chip no es un botón ni abre panel, y la fila sigue teniendo las mismas celdas
- _Verificación vitest:_ `test_non_failed_row_status_chip_is_not_interactive`

#### Scenario: la tabla y la lista legada usan la misma copia

- **GIVEN** cada código del conjunto cerrado
- **WHEN** se renderiza el panel de la tabla
- **THEN** su texto es igual a `failureReasonFor(code)`
- _Verificación vitest:_ `test_table_reason_panel_uses_the_shared_failure_reason_copy` (`it.each` sobre el conjunto)

---

### Requirement: fila-fallida-reintentable-ofrece-reintentar

`SourceTableRow` MUST aceptar dos props opcionales, `onRequestRetry?: (sourceId) => void` e
`isRetrying?: boolean`, y MUST seguir sin hooks de datos (presentación pura). En la celda `Acciones`
MUST renderizar un botón de ícono de reintento **solo** cuando se cumplen las tres condiciones:
`onRequestRetry` se provee, `status === "failed"` y `failure_code` pertenece a la lista de
reintentables del frontend. Esa lista MUST ser exactamente la del backend
(`embedding_throttled`, `orphaned`, `persistence_failed`, `enqueue_failed`, `storage_failed`,
`timeout_failed`) y MUST vivir en un solo lugar del frontend.

El botón MUST tener el nombre accesible `Reintentar {nombre del documento}` — nunca `Reintentar` a
secas, que ya nombra el botón de recarga de colecciones del panel —, MUST llamar a `onRequestRetry`
con el `id` de la fila, y mientras `isRetrying` sea verdadero MUST estar deshabilitado y mostrar un
indicador de progreso. MUST pasar los guards transversales (token-ledger, contraste, no-light-mode).

#### Scenario: una fila fallida reintentable ofrece el botón con el nombre del documento

- **GIVEN** una fila `failed` con `failure_code = "orphaned"` y nombre `Manual de ventas`
- **WHEN** se renderiza con `onRequestRetry` y se hace clic en el botón `Reintentar Manual de ventas`
- **THEN** `onRequestRetry` se llama una vez con el `id` de esa fila
- _Verificación vitest:_ `test_retryable_failed_row_shows_a_retry_button_named_after_the_document_and_passes_its_id` (`apps/frontend/tests/unit/components/SourceTableRow.test.tsx`)

#### Scenario: sin botón para filas no fallidas, códigos no reintentables o sin el prop

- **GIVEN** filas `completed`, `queued` y `processing`; filas `failed` con cada código no reintentable y con `failure_code` nulo; y una fila `failed` reintentable renderizada sin `onRequestRetry`
- **WHEN** se renderizan
- **THEN** ninguna tiene un botón cuyo nombre empiece con `Reintentar`
- _Verificación vitest:_ `test_no_retry_button_for_non_failed_rows_non_retryable_codes_or_without_onRequestRetry` (`apps/frontend/tests/unit/components/SourceTableRow.test.tsx`; `it.each`)

#### Scenario: el botón se deshabilita mientras la fila se reintenta

- **GIVEN** una fila `failed` reintentable con `isRetrying` verdadero
- **WHEN** se hace clic en su botón de reintento
- **THEN** el botón está deshabilitado, muestra el indicador de progreso y `onRequestRetry` no se llama
- _Verificación vitest:_ `test_retry_button_is_disabled_with_a_spinner_while_the_row_is_retrying` (`apps/frontend/tests/unit/components/SourceTableRow.test.tsx`)

#### Scenario: la lista del frontend espeja la del backend

- **GIVEN** la lista de reintentables del frontend
- **WHEN** se compara con el literal de los seis códigos del backend
- **THEN** son el mismo conjunto
- _Verificación vitest:_ `test_frontend_retryable_failure_codes_mirror_the_backend_allowlist` (`SourceList.test.tsx`; su par del backend es `test_retryable_failure_codes_are_exactly_the_closed_allowlist`)

---

### Requirement: reintento-desde-el-panel-refresca-por-invalidacion

`SourcesPanel` MUST poseer el flujo de reintento, junto al de borrado: el gate (sujeto Admin,
`useIsAdminSubject()` sin argumentos, el mismo que el borrado) y la mutación `useRetrySource`. MUST
entregar `onRequestRetry` y el pendiente por fila a la lista que renderiza (incluido `renderList`).

`useRetrySource` MUST llamar a `POST /collections/{collection_id}/sources/{source_id}/retry` vía
`lib/api/client.ts`, con `mutationKey` `["retry-source"]`, y MUST invalidar
`["sources", collection_id]` en un `onSettled` **a nivel hook** — también ante 409, porque el estado
real es desconocido. MUST NOT depender de callbacks por llamada (`mutate(vars, { onSuccess })`): se
pierden al desmontar y con el siguiente `mutate`. El pendiente de **cada fila** MUST derivarse del
estado de mutaciones con esa `mutationKey` filtrado por `source_id`, de modo que dos filas reintentadas
a la vez muestren cada una su propio pendiente.

Un reintento fallido MUST mostrarse en una alerta del panel (`role="alert"`) que nombra el documento,
con copia distinta por causa: 409 — la fuente cambió de estado o su fallo no admite reintento; 503 —
no se pudo poner en la cola, probá de nuevo en un rato; cualquier otro — genérico. La alerta MUST
corresponder al último reintento pedido y MUST NOT contener un botón llamado `Reintentar`.

**Sin polling.** El reintento MUST NOT iniciar polling de `/jobs/{job_id}`; el estado de la fila MUST
ser el que devuelve el servidor tras la invalidación (`queued` se muestra «En cola»), nunca uno
optimista. **Lo que el usuario pierde, aceptado:** el motivo del fallo anterior se reemplaza (no hay
historial), y con el filtro Estado = Fallido la fila reintentada sale de la vista tras el refresco;
los filtros MUST NOT cambiarse solos para retenerla.

#### Scenario: el hook llama a la ruta e invalida las fuentes de esa colección

- **GIVEN** un cliente mockeado que responde 202
- **WHEN** se llama a `mutate({ collection_id, source_id })`
- **THEN** el cliente recibe `POST` a `/collections/{collection_id}/sources/{source_id}/retry` y se invalida `["sources", collection_id]`
- _Verificación vitest:_ `test_use_retry_source_posts_to_the_retry_route_and_invalidates_that_collections_sources` (`apps/frontend/tests/unit/lib/api/useRetrySource.test.ts`)

#### Scenario: un 409 también invalida, y la invalidación sobrevive a un segundo mutate

- **GIVEN** un cliente que responde 409 a la primera llamada y 202 a una segunda lanzada antes de que resuelva la primera
- **WHEN** las dos mutaciones terminan
- **THEN** `["sources", collection_id]` se invalidó por cada una
- _Verificación vitest:_ `test_use_retry_source_invalidates_on_409_and_for_every_overlapping_mutate` (`apps/frontend/tests/unit/lib/api/useRetrySource.test.ts`; con un `QueryClient` real, no un `vi.fn()` del hook)

#### Scenario: el pendiente es por fila

- **GIVEN** dos filas fallidas reintentables y un reintento en vuelo solo sobre la primera
- **WHEN** se renderiza el panel
- **THEN** el botón de la primera está deshabilitado con indicador de progreso y el de la segunda está habilitado
- _Verificación vitest:_ `test_retry_pending_state_is_per_row_and_derived_from_mutation_state` (`apps/frontend/tests/unit/SourcesPanel.test.tsx`)

#### Scenario: un error de reintento aparece en una alerta con copia por causa

- **GIVEN** `useRetrySource` respondiendo 409, y por separado 503, y por separado un error sin status
- **WHEN** el usuario pide reintentar una fila
- **THEN** el panel muestra una alerta que nombra el documento con la copia de 409, de 503 o la genérica, aseveradas como cadenas distintas
- _Verificación vitest:_ `test_retry_error_shows_a_panel_alert_with_distinct_409_503_and_generic_copy` (`SourcesPanel.test.tsx`)

#### Scenario: el botón de fila no choca con el de recarga de colecciones

- **GIVEN** una falla parcial de carga de colecciones y una fila fallida reintentable
- **WHEN** se busca el botón de nombre exacto `Reintentar`
- **THEN** se encuentra uno solo, el de recarga de colecciones, y el de la fila se encuentra por `Reintentar {nombre}`
- _Verificación vitest:_ `test_row_retry_button_name_does_not_collide_with_the_collection_reload_retry` (`SourcesPanel.test.tsx`)

#### Scenario: tras reintentar, la fila muestra el estado del servidor sin polling

- **GIVEN** un `QueryClient` real y un cliente que devuelve la fila `failed`, responde 202 al reintento y luego devuelve la fila `queued`
- **WHEN** el usuario reintenta la fila
- **THEN** la fila muestra «En cola» y el cliente nunca recibió una URL que contenga `/jobs/`
- _Verificación vitest:_ `test_a_retried_row_shows_the_server_status_after_invalidation_without_polling` (`SourcesPanel.test.tsx`)

#### Scenario: con el filtro Fallido, la fila reintentada sale de la vista

- **GIVEN** la página con el filtro Estado = Fallido y una fila reintentable
- **WHEN** el reintento termina y la invalidación trae la fila `queued`
- **THEN** la fila ya no está en la tabla y el filtro sigue en Fallido
- _Verificación vitest:_ `test_with_the_failed_filter_a_retried_row_leaves_the_view_after_refetch` (`apps/frontend/tests/unit/app/sources-page.test.tsx`)

---

### Requirement: boton-actualizar-fuentes-en-la-barra

`SourcesFilterBar` MUST aceptar `onRefresh` e `isRefreshing` y seguir siendo presentación pura. MUST
renderizar un botón de nombre accesible `Actualizar fuentes` **inmediatamente después** del selector
`Colecciones`, en el grupo izquierdo; «Nueva fuente» MUST quedar en el grupo derecho. Mientras
`isRefreshing` sea verdadero el botón MUST estar deshabilitado y mostrar un indicador de progreso.

La página `/sources` MUST cablearlo invalidando **solo** las consultas con prefijo `["sources"]` —
nunca las de colecciones ni las de formatos (`["supported-formats", …]`) — y MUST derivar
`isRefreshing` de las consultas de fuentes en vuelo. El refresco MUST conservar filtros, orden,
página y selección de colecciones, y MUST NOT navegar. MUST pasar los guards transversales
(token-ledger, text-field, contraste, no-light-mode, no-viewport-height-in-app-shell-pages).

#### Scenario: el botón está junto al selector de colecciones y llama a onRefresh

- **GIVEN** `SourcesFilterBar` con `onRefresh` mockeado
- **WHEN** se lee el orden del grupo izquierdo y se hace clic en `Actualizar fuentes`
- **THEN** el botón es el control siguiente al selector `Colecciones`, «Nueva fuente» no está en ese grupo, y `onRefresh` se llama una vez
- _Verificación vitest:_ `test_refresh_button_sits_right_after_the_collections_select_and_calls_onRefresh` (`apps/frontend/tests/unit/components/SourcesFilterBar.test.tsx`)

#### Scenario: el botón se deshabilita mientras refresca

- **GIVEN** `SourcesFilterBar` con `isRefreshing` verdadero
- **WHEN** se hace clic en `Actualizar fuentes`
- **THEN** el botón está deshabilitado, muestra el indicador de progreso y `onRefresh` no se llama
- _Verificación vitest:_ `test_refresh_button_is_disabled_with_a_spinner_while_refreshing` (`apps/frontend/tests/unit/components/SourcesFilterBar.test.tsx`)

#### Scenario: la página invalida solo las fuentes

- **GIVEN** la página con un `QueryClient` real y consultas de fuentes, colecciones y formatos en caché
- **WHEN** se hace clic en `Actualizar fuentes`
- **THEN** solo las consultas con prefijo `["sources"]` quedan invalidadas
- _Verificación vitest:_ `test_refresh_invalidates_only_the_sources_queries` (`apps/frontend/tests/unit/app/sources-page.test.tsx`)

#### Scenario: el refresco conserva filtros, página y selección

- **GIVEN** la página con un filtro de Estado, la página 2 y dos colecciones seleccionadas
- **WHEN** se hace clic en `Actualizar fuentes` y la recarga termina
- **THEN** el filtro, la página y la selección son los mismos
- _Verificación vitest:_ `test_refresh_preserves_filters_page_and_selection` (`apps/frontend/tests/unit/app/sources-page.test.tsx`)
