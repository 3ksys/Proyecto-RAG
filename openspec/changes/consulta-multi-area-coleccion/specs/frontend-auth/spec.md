# Delta for frontend-auth

Base: `openspec/specs/frontend-auth/spec.md`. Cambio: `consulta-multi-area-coleccion` (carril
Grande). El espejo `QueryRequest`/`QueryResponse` de `types/api.ts` declaraba
`scope_kind: 'area' | 'general'` y `area_id?: string`: pasa a General | selección de entradas por
área (`query-scope-selection`), y `QueryResponse` gana `scope_notice`, con los nombres de
`design.md` D2 y D10. De paso se corrige una deriva preexistente: el spec tipaba
`AreaAccess.sensitivities` como `Array<'P' | 'R' | 'C'>`, y el código y `/me` usan `string[]` con los
literales del DDL.

- **MODIFIED** `tipos-ts-espejan-contrato-backend-frozen`.

## MODIFIED Requirements

### Requirement: tipos-ts-espejan-contrato-backend-frozen

> **Reescrito en la pasada de PR6 (bloque de escritura de Áreas/Roles).** El `MODIFIED` anterior de
> este requirement (este mismo cambio) era **parcial**: reemplazaba el requirement entero de
> `openspec/specs/frontend-auth/spec.md:701-800` conservando solo la prosa del enum retirado y
> perdiendo el bloque de tipos (`QueryRequest`/`QueryResponse`/`QuerySource`/`SourceConfigType`/
> `CreateSourceRequest`/`CreateSourceResponse`/`ProblemDetail`), el MUST del test de drift, los tres
> scenarios de tipo y la nota del hueco de verificación conocido. Este bloque los conserva **todos**
> y además reconcilia `QueryRequest`/`QueryResponse` contra el `MODIFIED Requirements: post-query` de
> `api-endpoints` de este mismo cambio (payload por scope en vez de `project_id`; `conversation_id`,
> `message_id` y `retrieval_agreement` en la respuesta) — sin esta reconciliación el mirror describiría
> un contrato que este mismo cambio ya reemplazó en el backend.

`types/api.ts` MUST definir las interfaces TypeScript que espejan exactamente los schemas Pydantic
frozen del backend y el contrato ya resuelto de identidad. MUST NOT usar `any` en estos tipos. Los
tipos obligatorios son:

```typescript
// Espeja authStore.claims, poblado desde GET /me (jwt-decodificado-a-claims). NO es el payload del
// JWT: sub/jti/exp salen del token; org_id, is_admin, level y los permisos nombrados salen de /me.
interface Claims {
  sub: string;
  org_id: string;
  jti: string;
  exp: number;
  is_admin: boolean;
  level: { number: 1 | 2 | 3; alias: string | null } | null;
  platform_permissions: PlatformPermissionKey[];
  admin_permissions: AdminPermissionKey[];
}

type PlatformPermissionKey =
  | 'crear_proyectos'
  | 'compartir_conversaciones'
  | 'gestionar_fuentes_propias'
  | 'marcar_no_relevante'
  | 'ver_consumo';

type AdminPermissionKey =
  | 'crear_editar_eliminar_areas'
  | 'crear_editar_subareas'
  | 'vincular_carpetas_drive'
  | 'configurar_roles_y_permisos'
  | 'crear_editar_desactivar_usuarios'
  | 'asignar_area_subarea_nivel';

// Espeja el conjunto de accesos por (área, sensibilidad) que viaja en GET /me
// (la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad, level-access-grants). Ausencia de
// fila para un área ⇒ esa área no aparece en el arreglo (fail-closed, no un booleano en false).
// `sensitivities` lleva los literales del DDL (`publico_interno`, `restringido`, `confidencial`) y se
// tipa `string[]` a propósito: el catálogo de sensibilidades es del backend (CHECK del DDL y enum de
// dominio), como ya documenta `types/api.ts`.
interface AreaAccess { area_id: string; area_name: string; sensitivities: string[]; is_own_area: boolean; }

// Espeja QueryRequest / QueryResponse (api/schemas/query.py), reconciliado contra
// api-endpoints §post-query y query-scope-selection (design.md D2, D10): el payload declara General
// o una selección de entradas por área —nunca ids de colección (D7)—, y la respuesta agrega
// conversation_id, message_id, los dos campos de confianza y scope_notice.
interface ScopeEntryIn {
  area_id: string;
  sensitivities: string[] | null; // null = toda el área (dinámica); si no, no vacío, valores de AreaAccess.sensitivities
}
type QueryRequest =
  | { question: string; scope_kind: 'general'; entries?: never; top_k?: number; conversation_id: null }
  | { question: string; scope_kind: 'selection'; entries: [ScopeEntryIn, ...ScopeEntryIn[]]; top_k?: number; conversation_id: null }
  | { question: string; scope_kind?: never; entries?: never; top_k?: number; conversation_id: string }; // repregunta: sin alcance
interface ScopeNotice { unavailable_folder_count: number; unavailable_area_count: number; }
interface QueryResponse {
  answer: string | null;
  sources: QuerySource[];
  status: string;
  confidence: number | null;
  retrieval_agreement: number | null;
  conversation_id: string;
  message_id: string;
  scope_notice: ScopeNotice | null;
}
interface QuerySource { source_url: string; chunk_index: number; [key: string]: unknown; }

// Espeja CreateSourceRequest / CreateSourceResponse (api/schemas/sources.py + source_config.py)
type SourceConfigType = 'google_drive' | 'openproject' | 'transcript' | 'video' | 'manual';
// (un tipo discriminado por SourceConfigType con los campos exactos de cada modelo)
interface CreateSourceRequest { name: string; config: SourceConfig; }
interface CreateSourceResponse { source_id: string; job_id: string; status: string; }

// Espeja ProblemDetail RFC 7807 (para ApiError)
interface ProblemDetail { type: string; status: number; detail: string; title?: string; }
```

General y entradas MUST ser excluyentes en el tipo, una repregunta MUST NOT llevar alcance, y ningún
tipo de request o respuesta MUST admitir un identificador de colección.

MUST NOT existir un tipo, unión de literales ni constante que enumere los valores del enum `Role`
retirado (`org_admin`, `project_manager`, `analyst`, `qa`, `viewer`, `none`). El mapa
`claims.roles: Record<string, string>` MUST retirarse del contrato de identidad, **y con él el campo
que tipaba el conjunto de colecciones del sujeto**: los dos se retiraron juntos con `role_grants` en
la unidad 2b.4, y dejar uno tipado mientras el otro se va deja un campo que ninguna respuesta puebla
y que el próximo lector va a tomar por vigente. `AreaAccess` no es ese campo: tipa accesos por
`(área, sensibilidad)`, no un identificador de colección — `jwt-decodificado-a-claims` retira el
segundo, no el primero, y `level-access-grants` exige tipar el primero.
(Previously: `QueryRequest` era una interfaz con `scope_kind: 'area' | 'general'` y `area_id?:
string`, obligatorio cuando `scope_kind === 'area'`; `QueryResponse` no tenía `scope_notice`; y
`AreaAccess.sensitivities` se declaraba `Array<'P' | 'R' | 'C'>`, que nunca coincidió con el código
—`types/api.ts` lo tipa `string[]` y `/me` emite los literales del DDL—.
Antes: la nota de reconciliación declaraba que los valores posibles de `Claims.roles` eran los
literales de `Role`; el bloque de tipos listaba `Claims` con seis campos, dos de ellos el mapa de
roles y el conjunto de colecciones; `QueryRequest` transportaba `project_id`; `QueryResponse` no
tenía `conversation_id`/`message_id`/`retrieval_agreement`.)

> Las notas de reconciliación 2, 3 y 4 del archivo original quedan **obsoletas** con este delta:
> las tres razonan sobre la tabla de tiers. Se retiran junto con el requirement que las sostenía.

MUST existir un test de tipo (compile-time via `tsc --noEmit`) o un test de runtime que construya un
objeto de cada tipo y verifique que TypeScript lo acepta sin errores. El test de drift (AD-B6-5)
MUST fallar si alguien cambia los campos del contrato sin actualizar `types/api.ts`.

#### Scenario: el contrato de identidad no menciona el enum retirado

- **GIVEN** los tipos TS del contrato de identidad
- **WHEN** se buscan los literales del enum retirado
- **THEN** no aparece ninguno
- **AND** no existe el campo `roles` ni `project_ids` en `Claims`
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` en `apps/frontend`
  (`apps/frontend/package.json:10`, gate de CI en `.gitlab/ci/lint.yml:53`) más
  `test_frontend_has_no_local_permission_table` — test EXISTENTE, sin cambios

#### Scenario: Claims acepta todos los campos del backend y rechaza campos extra sin indice

> **Restaurado del requirement base** (`openspec/specs/frontend-auth/spec.md:752`). El encabezado de
> este bloque declara conservar "los tres scenarios de tipo" y este faltaba, asi que el `MODIFIED` lo
> habria borrado. El literal del **WHEN** se actualiza al `Claims` de arriba -sin `roles` ni
> `project_ids`, con `is_admin`, `level`, `platform_permissions` y `admin_permissions`- porque
> copiarlo verbatim contradiria al primer scenario de este mismo requirement, que exige que esos dos
> campos NO existan. La propiedad verificada es la misma: la forma de `Claims` es exacta.

- **GIVEN** `types/api.ts` con la interfaz `Claims`
- **WHEN** `const c: Claims = { sub: 'u', org_id: 'o', jti: 'j', exp: 1, is_admin: false, level: { number: 1, alias: null }, platform_permissions: [], admin_permissions: [] }`
- **THEN** TypeScript compila sin error (`tsc --noEmit` exit 0)
- **AND** agregarle a ese literal un campo que `Claims` no declara MUST NOT compilar - `Claims` no
  tiene firma de indice
- _Verificacion (typecheck, NO vitest):_ **el verificador de este scenario ES `npm run typecheck`**
  (`tsc --noEmit`, `apps/frontend/package.json:10`), con gate de CI en `.gitlab/ci/lint.yml:53`. No
  existe ni debe citarse un test de vitest: la forma de una interfaz TypeScript se borra en
  compilacion, asi que un test de runtime no puede verificarla. La forma se ejercita de verdad
  porque `apps/frontend/stores/authStore.ts:343` construye un literal `const claims: Claims = { ... }`:
  si a `Claims` le falta o le sobra un campo requerido, ese literal deja de compilar. (El base cita
  `:301` para ese literal; hoy esta en `:343`.)

#### Scenario: QueryResponse acepta los dos campos de confianza junto a los ids de conversación

Reemplaza al escenario `QueryResponse acepta confidence null y float`: la propiedad —`confidence`
admite `null` y `float`— se conserva íntegra; lo que se agrega es que el mismo objeto también deba
llevar `retrieval_agreement`, `conversation_id`, `message_id` y `scope_notice`, que es lo que el
`post-query` reescrito de `api-endpoints` exige emitir siempre.

- **GIVEN** `types/api.ts` con `QueryResponse`
- **WHEN** `const r: QueryResponse = { answer: 'resp', sources: [], status: 'ok', confidence: null, retrieval_agreement: null, conversation_id: 'c-1', message_id: 'm-1', scope_notice: null }`
- **AND** `const r2: QueryResponse = { ..., confidence: 0.82, retrieval_agreement: 0.82, scope_notice: { unavailable_folder_count: 1, unavailable_area_count: 0 } }`
- **THEN** ambos compilan sin error (`tsc --noEmit` exit 0)
- **AND** un literal que omite `conversation_id`, `message_id` o `scope_notice` MUST NOT compilar
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` / `.gitlab/ci/lint.yml:53`.
  `QueryResponse` se consume tipado en `apps/frontend/lib/api/useQueryKnowledge.ts:74` y
  `apps/frontend/components/organisms/ChatPanel.tsx:164` — test EXISTENTE
  `test_query_response_type_requires_conversation_and_message_ids`, **a crear** (compile-time)

#### Scenario: QueryRequest vuelve irrepresentable General con entradas

- **GIVEN** `types/api.ts` con `QueryRequest`
- **WHEN** se escribe un literal con `scope_kind: 'general'` y `entries`, otro con
  `scope_kind: 'selection'` y `entries: []`, y otro de repregunta (`conversation_id: 'c-1'`) con
  `scope_kind`
- **THEN** los tres `@ts-expect-error` se cumplen, y
  `{ scope_kind: 'selection', entries: [{ area_id: 'a-1', sensitivities: null }, { area_id: 'a-2', sensitivities: ['confidencial'] }], ... }`
  compila
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` / `.gitlab/ci/lint.yml:53`
  (`types/api.test-types.ts`)

#### Scenario: SourceConfig es un union discriminado por type con los 5 tipos del backend

- **GIVEN** `types/api.ts` con `SourceConfig`
- **WHEN** se construyen objetos para los 5 tipos: `google_drive`, `openproject`, `transcript`, `video`, `manual`
- **THEN** TypeScript acepta cada uno con sus campos propios y rechaza campos invalidos
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` / `.gitlab/ci/lint.yml:53`.
  `SourceConfig` se consume tipado en
  `apps/frontend/components/molecules/SourceConfigFields.tsx:37` — test EXISTENTE, sin cambios

#### Scenario: el conjunto de accesos por área y sensibilidad y los permisos nombrados están tipados

- **GIVEN** la respuesta de identidad y `Claims`
- **WHEN** se inspecciona su tipo
- **THEN** expone `AreaAccess[]`, `platform_permissions: PlatformPermissionKey[]` y
  `admin_permissions: AdminPermissionKey[]`, sin `any`
- **AND** un literal de `AreaAccess` que omite `sensitivities` MUST NOT compilar
- _Verificación (typecheck, NO vitest):_ `npm run typecheck` en `apps/frontend` — test EXISTENTE
  `test_frontend_has_no_local_permission_table`, más `test_area_access_type_requires_sensitivities`,
  **a crear** (compile-time)

> **Hueco de verificación conocido, heredado sin cambios de la versión anterior de este requirement
> y NO cerrado por esta reescritura.** `tsc --noEmit` valida que el frontend sea coherente
> **consigo mismo**, no contra los schemas Pydantic del backend ni contra el `MODIFIED Requirements:
> post-query` de `api-endpoints`. Nada automatizado compara las dos definiciones hoy, así que un
> cambio de contrato en el backend —incluido el que este propio cambio introduce en `post-query`—
> puede embarcar con el typecheck verde si el mirror de arriba no se actualiza a mano. Se registra
> como hueco de verificación conocido; cerrarlo (por ejemplo generando los tipos desde los schemas
> Pydantic, o un test de contrato compartido) es un cambio propio, no una reconciliación, y por eso
> no se resuelve acá.
