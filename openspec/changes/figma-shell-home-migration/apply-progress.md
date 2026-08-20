# Apply Progress: migración de shell + inicio desde Figma

> Espejo de Engram `sdd/figma-shell-home-migration/apply-progress`.
> Este archivo se actualiza en cada lote de `sdd-apply`; NO sobreescribir sin fusionar el
> estado acumulado de lotes anteriores.

## Estado general

**Lote actual: 15 (transacción de corrección del sweep `review-reliability` FINAL
sobre el delta completo sin cubrir, findings F1-F4, no bloqueantes, + registro de
RELI3-005).** Ver la sección "Lote 15" al final de este archivo para la evidencia
completa. Fases 0 a 9 completas desde el lote 4 — **52/52 tareas de `tasks.md` siguen
`[x]`, sin cambios**; lotes 10-15 fueron todos correctivos (decisiones de producto,
deuda de documentación, y 4 transacciones de corrección de reviews sucesivas), ninguno
reabre la numeración de fases. Este resumen de lote 9 se conserva sin editar debajo por fidelidad
histórica — este lote NO agrega fases nuevas ni reabre
tareas numeradas; el inicio ya renderizaba correctamente en CONDUCTA (módulos por rol,
estado vacío, guard, aria — todo verificado en lotes anteriores), pero no coincidía
visualmente con el frame de Figma lado a lado. Corrige exactamente 7 desvíos
enumerados por el prompt de este lote: centrado del bloque saludo+cards, bloque de
identidad arriba-a-la-derecha del topbar (junto al avatar), centrado del contenido de
cada card + chip de icono cuadrado (no círculo) con relleno oscuro de token existente,
tipografía de card más grande, espaciado/iconos del sidebar más generosos, y la flecha
de affordance al pie de cada card. El asset del wordmark y la entrada "Fuentes" del
sidebar quedan explícitamente sin tocar (fuera de alcance por directiva del prompt).
Ver sección dedicada "Lote 9" al final del documento para el detalle completo,
incluida la evidencia RED→GREEN de las 2 aserciones que sí admiten un test real y la
justificación honesta de por qué el resto del lote es presentación pura sin test
posible.

**Lote 8 (corrección puntual, 2 hallazgos, cerrado antes de este lote).** Reparó G1
(controles de formulario nativos sin fondo temático explícito — una CLASE de defecto,
no una instancia — con un guard estático nuevo) y G2 (el bypass de auto-login de dev
seguía aterrizando en `/chat` tras la Fase 8 mover el destino real a `/`), ambos
encontrados corriendo la app en un navegador real, no por ningún test. Ver sección
dedicada "Lote 8" al final del documento para el detalle completo, incluida la
evidencia RED→GREEN y de mutación de cada hallazgo.

**Lote 7 (corrección puntual, 2 hallazgos, cerrado antes de este lote).** Reparó F1
(`roleLabel` project-scoped, decisión de producto ya tomada) y F2 (`AppNav` no debe
marcar dos `aria-current="page"` simultáneos). Ver sección dedicada "Lote 7" al final
del documento para el detalle completo, incluida la evidencia RED→GREEN y de mutación
de cada hallazgo.

**Lote 6 (transacción de corrección única del review 4R, cerrado antes de este lote).**
Reparó los 3 CRITICAL (C1, C2, C3) y los 3 WARNING de integridad de tests (T1, T2, T3)
del review 4R corroborado por dos lentes ciegos. Ver sección dedicada "Lote 6" al final
del documento para el detalle completo, incluida la evidencia de mutación de cada
hallazgo.

**Lote 5 (corrective batch sobre hallazgos de `sdd-verify`, cerrado antes de este lote).**
Reparó la fidelidad de escenario que `verify-report.md` marcó CRITICAL (Task D + Task E)
y los 3 WARNING que marcó (Task F, Task G). Ver sección dedicada "Lote 5" para el detalle
completo, incluida la evidencia de mutación de Task E.

**Lote 4 (final de fases, cerrado antes de este lote).** Fases 0 a 9 completas —
52/52 tareas marcadas `[x]` en `tasks.md`. Ese lote cerró la Fase 7 (Inicio), la Fase 8
(aterrizaje post-login), la Fase 9 (smoke E2E + auditoría de CSS muerto), la Task B
(corrección de una cifra obsoleta en `design.md`) y corrió el gate final autoritativo una
sola vez (ver sección dedicada). El lote 2 reparó un defecto de test preexistente en
`useCan.test.ts` (Task A, fuera de la numeración de fases — ver sección dedicada abajo);
el lote 4 encontró y reparó el mismo defecto de raíz en la infraestructura E2E
(`tests/e2e/helpers/auth.ts` — ver "Task C" abajo).

Modo: **Strict TDD** (confirmado activo por el orquestador y por `openspec/config.yaml` →
`strict_tdd: true`). Runner: `npm run test` (Vitest) desde `apps/frontend`.

## Tareas completadas (lote 1)

- [x] 0.1 `openspec/config.yaml`: bloque `testing.frontend` agregado (`test_runner`,
      `typecheck`, `lint`, `e2e`), sin tocar el bloque `testing` del backend.
- [x] 1.1 `tests/unit/tokens.test.ts` extendido (6 tests nuevos).
- [x] 1.2 `tests/unit/token-contrast.test.ts` creado (12 tests).
- [x] 1.3 `tests/unit/token-ledger.test.ts` creado (2 tests).
- [x] 1.4 `app/globals.css`: `:root` reemplazado por el set M3 dark completo.
- [x] 1.5 `tailwind.config.ts`: `fontSize` M3, `borderRadius['2xl']`, `boxShadow['m3-1']`.
- [x] 2.1 `tests/unit/root-layout.test.tsx` extendido (1 test nuevo).
- [x] 2.2 `app/layout.tsx`: `Inter` → `Wix_Madefor_Text` (eje variable, sin `weight`).

## Tareas completadas (lote 2)

- [x] 3.1 `tests/unit/no-hardcoded-colors.test.ts` creado (2 tests): escanea recursivamente
      todos los `.tsx` del proyecto (no solo los 8 archivos) contra
      `bg-white|border-gray-\d+|text-gray-\d+|bg-gray-\d+|hover:bg-gray-\d+|text-white`, con
      un allowlist explícito y comentado de exactamente `components/molecules/AppNav.tsx:53,54`.
      Ver Desviaciones (#3) por qué el regex incluye `text-white` pese a que el spec
      `no-hardcoded-color-literals` no lo nombra.
- [x] 3.2 Parche literal→token en los 8 archivos, 30 ocurrencias exactas (verificado por
      `rg` antes y después): `app/(app)/sources/page.tsx`, `app/(auth)/login/page.tsx`,
      `components/atoms/SourceTypeSelector.tsx`, `components/molecules/ProjectSelector.tsx`,
      `components/molecules/SourceConfigFields.tsx`, `components/organisms/ChatComposer.tsx`,
      `components/organisms/ChatPanel.tsx`, `components/organisms/CreateSourceForm.tsx`. Ver
      tabla de mapeo abajo.
- [x] 4.1 `tests/unit/lib/navigation/modules.test.ts` creado (2 tests, incluye
      `test_visible_modules_filters_by_can_do_anywhere_for_zero_one_and_many_memberships`).
- [x] 4.2 `tests/unit/lib/auth/useCan.test.ts` extendido (3 tests nuevos para
      `canDoAnywhere`, incluye `test_can_do_anywhere_true_when_user_has_permission_in_any_project`).
- [x] 4.3 `tests/unit/lib/auth/displayName.test.ts` creado (2 tests).
- [x] 4.4 `tests/unit/lib/auth/roleLabel.test.ts` creado (6 tests: los 5 roles PRD + fallback
      a membresía única sin proyecto activo + fallback cuando el proyecto activo no tiene rol +
      omisión por ambigüedad + `null` sin claims + rol no reconocido no inventa un sexto rol).
- [x] 4.5 `lib/navigation/modules.ts` creado: `AppModule`, `MODULE_REGISTRY` (2 módulos,
      iconos `Headset`/`FileText` de `lucide-react`, ya dependencia existente — cero paquetes
      nuevos), `visibleModules(registry, claims)`.
- [x] 4.6 `lib/auth/useCan.ts`: agregado `canDoAnywhere(action, claims)` / `useCanAnywhere(action)`,
      aditivo, reutiliza `canDo` sobre `claims.project_ids` — sin tabla de permisos paralela.
- [x] 4.7 `lib/auth/displayName.ts` creado: `getDisplayName` extraída con la misma firma/prioridad
      que la inline de `UserMenuClient.tsx` (que NO se tocó en el lote 2 — el lote 3, tarea 6.12,
      la rewirea).
- [x] 4.8 `lib/auth/roleLabel.ts` creado: mapea los 5 roles PRD a español, fallback a membresía
      única, `null` en caso de ambigüedad o rol no reconocido (fail-closed, no inventa "Soporte
      técnico" como sexto rol).

## Tareas completadas (lote 3)

### Task A — reparación de 2 tests vacuamente verdes en `useCan.test.ts` (fuera de fases)

Detectado en el lote 2 (Desviación #4) y confirmado por el orquestador antes de este lote:
`stores/authStore.ts::setSession` SOLO lee `decoded.roles_json` (string JSON) — nunca
`decoded.roles` (objeto). Dos tests preexistentes en `tests/unit/lib/auth/useCan.test.ts`
construían su JWT con `roles: {...}` (el formato que `setSession` ignora), dejando
`claims.roles = {}` siempre:

- [x] `test_use_can_returns_false_for_missing_role` (línea ~149) — pasaba `roles: {}`.
      Intención y resultado accidental coincidían (bajo riesgo), pero el campo seguía sin
      probarse. Corregido a `roles_json: JSON.stringify({})`.
- [x] `test_use_can_returns_false_when_role_present_but_not_member` (línea ~173) — pasaba
      `roles: { "p-9": "org_admin" }`. **Grave**: su propósito declarado es probar el
      invariante membresía-antes-que-rol (espeja `rbac.py`, AD-B6-4 defensa en profundidad).
      Sin `roles_json`, el rol nunca se materializaba — la aserción `canDo("ADMIN","p-9")
      === false` era trivialmente verdadera sin que hubiera ningún rol del que denegar. Si
      alguien hubiera eliminado el chequeo de membresía por completo, este test seguía
      pasando. Corregido a `roles_json: JSON.stringify({ "p-9": "org_admin" })`.

**Mutación de prueba (obligatoria antes de dar por válida la reparación)**: se comentó
temporalmente el chequeo `if (!claims.project_ids.includes(projectId)) return false;` en
`lib/auth/useCan.ts::canDo`. Resultado: `test_use_can_returns_false_when_role_present_but_not_member`
pasó a **RED** (`expected true to be false`) — la razón correcta exacta (el rol `org_admin`
en `p-9` ahora se concede sin chequear membresía). El otro test reparado
(`test_use_can_returns_false_for_missing_role`) permaneció en verde, como se esperaba —
no depende del chequeo de membresía. Se restauró la implementación original inmediata y
verbatim; `git diff` confirmó que la única diferencia neta en `useCan.ts` respecto de HEAD
es el `canDoAnywhere`/`useCanAnywhere` aditivo del lote 2 (nada de la mutación quedó).
**Conclusión: NO es un defecto de RBAC real** — el chequeo de membresía funciona
correctamente; el defecto vivía únicamente en la construcción del JWT de los tests.

### Fase 5 (WU-5): Primitivo `TextField`

- [x] 5.1 `tests/unit/components/text-field.test.tsx` creado (8 tests):
      `test_text_field_primitive_renders_label_and_trailing_icon` + rendering sin icono +
      `aria-describedby` (presente/ausente) + `aria-invalid` (presente/ausente) +
      forwarding de `ref`.
- [x] 5.2 En el mismo archivo: `test_text_field_primitive_not_imported_by_legacy_inputs` —
      grep estático (lectura de archivo + regex `text-field|TextField`) sobre los 6 call
      sites (`ChatPanel`, `ChatComposer`, `CreateSourceForm`, `SourceConfigFields`,
      `DocumentsSidebar`, `DocSearchInput`).
- [x] 5.3 `components/ui/text-field.tsx` creado: nativo (sin Radix), `<input>` + `<label
      htmlFor>` + icono trailing opcional (`pointer-events-none`, posicionado absoluto) +
      texto de apoyo opcional (`aria-describedby`) + `invalid` (`aria-invalid="true"` +
      borde `destructive`) + `forwardRef` + `React.useId()` para el id por defecto.

### Fase 6 (WU-6): Shell — layout, sidebar, topbar, `AppNav` generalizado

- [x] 6.1 `tests/unit/AppNav.test.tsx` extendido (4 tests nuevos): icono opcional por item,
      orientación horizontal por defecto, orientación vertical, ausencia de `text-white`.
      Los 8 tests originales quedaron intactos y en verde.
- [x] 6.2 `tests/unit/AppSidebar.test.tsx` creado (2 tests): wordmark `TEKIIO`, header
      `TUS MÓDULOS` (copy literal de Figma), un link por módulo con `aria-current`
      correcto, lista vacía no rompe (fail-closed).
- [x] 6.3 `tests/unit/AppTopBar.test.tsx` creado (2 tests) — exercita `AppTopBarClient`
      (no el `AppTopBar` puro) contra el `authStore`/`projectStore` singleton reales, mismo
      patrón que `AuthGuard.test.tsx`/`useCan.hook.test.tsx`: rol real (`analyst` →
      "Rol: Analista") nunca inventado, y omisión de la línea de rol cuando es ambiguo. Ver
      Desviación #5 sobre esta elección de capa de test.
- [x] 6.4 `tests/unit/components/UserIdentityBlock.test.tsx` creado (3 tests): render puro
      `{name, roleLabel}`, omisión de la línea de rol cuando `roleLabel === null`, sin
      proveedores.
- [x] 6.5 `tests/unit/components/UserMenuClient.test.tsx` extendido: las 3 aserciones de
      iniciales existentes se actualizaron de 1 carácter a 2 (`getInitial` → `getInitials`)
      + 1 test nuevo con nombre de dos palabras (`"María Rodríguez"` → `"MR"`, el ejemplo
      literal de `tasks.md`).
- [x] 6.6 `tests/unit/app/app-layout.test.tsx` creado (2 tests):
      `test_shell_renders_nothing_when_not_authed` (ningún wordmark/topbar/`children`
      renderiza con `status: "anon"`) + render completo del shell autenticado.
- [x] 6.7 `components/molecules/AppNav.tsx`: `NavItem.icon?: ReactNode`,
      `orientation?: "horizontal" | "vertical"` (ambos opcionales, default = comportamiento
      previo exacto); los 2 literales `text-white` eliminados (ahora
      `hover:text-foreground` / sin clase en el activo, que ya hereda `text-accent-foreground`);
      `tests/unit/no-hardcoded-colors.test.ts` actualizado: `ALLOWLIST` vacío (`{}`), su
      segundo test reescrito para afirmar exactamente eso.
- [x] 6.8 `components/molecules/AppNavClient.tsx` eliminado — confirmado por grep (`rg
      AppNavClient`) que las únicas menciones restantes son comentarios de referencia en
      `app/(app)/layout.tsx` y en los 3 archivos nuevos de este lote (`AppSidebar.tsx`,
      `AppSidebarClient.tsx`, `UserIdentityBlock.tsx`, `AppTopBar.tsx`), ningún import real.
- [x] 6.9 `components/organisms/AppSidebar.tsx` (puro: wordmark + "TUS MÓDULOS" +
      `AppNav` vertical) + `AppSidebarClient.tsx` (`"use client"`: `usePathname()` +
      `useAuth().claims` → `visibleModules(MODULE_REGISTRY, claims)` → `NavItem[]` con
      icono `lucide-react` mapeado). Sin react-query, plantilla estructural de
      `DocumentsSidebar` (aside de altura completa, header + lista), sin heredar su
      lógica asíncrona (design.md Decisión 5).
- [x] 6.10 `components/organisms/AppTopBar.tsx` (recibe `{name, roleLabel}`, monta
      `UserIdentityBlock` + `UserMenuClient` sin cambios) + `AppTopBarClient.tsx`
      (`"use client"`: `useAuth().claims` + `useStore(projectStore, ...).activeProjectId`
      → `getDisplayName` + `roleLabel` → props).
- [x] 6.11 `components/molecules/UserIdentityBlock.tsx` creado (puro, `{name, roleLabel}`,
      omite la línea de rol cuando `roleLabel === null`).
- [x] 6.12 `components/organisms/UserMenuClient.tsx`: `getInitial` → `getInitials` (2
      caracteres: dos palabras → primera letra de cada una; una palabra/email/sub → sus
      primeros 2 caracteres); su `getDisplayName` inline ELIMINADO, ahora importa
      `lib/auth/displayName.ts::getDisplayName` (mismo comportamiento exacto, cero
      duplicación entre topbar e inicio).
- [x] 6.13 `app/(app)/layout.tsx` reescrito: `AuthGuard` pasa a envolver
      `div.flex.h-screen > AppSidebarClient + div.flex-1.flex-col > (AppTopBarClient +
      main.flex-1.overflow-y-auto)`; header navy de 56px hardcodeado eliminado en el mismo
      commit (criterio de éxito del design, confirmado por diff — sin verificación vitest
      dedicada, tal como anticipaba `tasks.md`).

## Tareas completadas (lote 4 — final)

### Fase 7 (WU-7): Inicio — `(app)/page.tsx`, saludo, cards

- [x] 7.1 `tests/unit/root-layout.test.tsx` extendido: escenario `app/page.tsx` ausente
      (`existsSync` → `false`), no comentado.
- [x] 7.2 `tests/unit/app/home-page.test.tsx` creado (2 tests):
      `test_root_route_renders_inicio_not_redirect` (autenticado, dentro de `<main>` para
      no colisionar con los links homónimos del sidebar) + `test_unauthenticated_root_visit_redirects_to_login`.
- [x] 7.3 `tests/unit/components/GreetingHeader.test.tsx` creado (3 tests, incluye
      `test_home_greeting_interpolates_authenticated_user_name`).
- [x] 7.4 `tests/unit/components/ModuleCardList.test.tsx` creado (3 tests:
      `test_all_prd_roles_see_both_batch_one_module_cards`,
      `test_missing_role_renders_zero_module_cards`, estado vacío sin excepción).
- [x] 7.5 `tests/unit/components/ModuleCard.test.tsx` creado (3 tests, incluye
      `test_module_card_navigates_to_chat` + assert de clases hover/focus documentadas
      como asunción — ver Riesgos, sigue sin verificar en Figma).
- [x] 7.6 `app/page.tsx` **eliminado** en la misma unidad que crea `app/(app)/page.tsx`
      (colisión de ruta obligatoria — confirmado por `npm run build`, 11/11 páginas, sin
      error de ruta duplicada).
- [x] 7.7 `app/(app)/page.tsx` creado (server component; `HomeClient` como único hijo).
- [x] 7.8 `components/organisms/HomeClient.tsx` creado — **archivo inferido**, ver nota
      dedicada abajo.
- [x] 7.9 `components/molecules/GreetingHeader.tsx` creado (puro; `¡Hola, {name}!` /
      `¿Qué necesitás hacer hoy?` / `Elegí un módulo para empezar`).
- [x] 7.10 `components/molecules/ModuleCardList.tsx` creado (puro; `null` en lista vacía).
- [x] 7.11 `components/atoms/ModuleCard.tsx` creado (Figma `1885:21495`; hover/focus =
      `hover:shadow-m3-1 hover:border-ring` + `focus-visible:shadow-m3-1 focus-visible:ring-2` —
      asunción de `Property 1=Variant2`, ver Riesgos).

**Nota — `HomeClient.tsx` inferido (tarea 7.8).** `design.md`'s tabla "Cambios de
archivos" NO lo lista, pero su propio diagrama de composición de la Decisión 4 lo exige:
`app/(app)/page.tsx` es un Server Component; `claims`/`activeProjectId` viven en stores
de cliente Zustand (`authStore`/`projectStore`). Un Server Component no puede leerlos
directamente. `HomeClient` cumple exactamente el mismo rol que `AppSidebarClient`/
`AppTopBarClient` ya cumplen para el shell (Fase 6): un adaptador `"use client"` delgado
que resuelve `claims → visibleModules`/`getDisplayName` y se los pasa como props a
componentes puros (`GreetingHeader`, `ModuleCardList`). Se registra acá para que
`design.md`'s tabla de archivos se pueda reconciliar en una pasada posterior —
no se editó `design.md` para agregar la fila porque esa tabla es un artefacto de
planificación congelado, no una lista viva; el registro correcto de la desviación es
este documento.

### Fase 8 (WU-8): Aterrizaje post-login → `/`

- [x] 8.1 `tests/unit/lib/auth/oidc.test.ts`: `test_handle_callback_redirects_to_chat_on_success`
      renombrado **in place** (mismo archivo, misma posición, NO eliminado) a
      `test_handle_callback_redirects_to_home_on_success`, asertando `router.push('/')`.
      Los otros 2 escenarios de la spec base (`...calls_set_session_with_access_token` /
      `...clears_store_and_redirects_on_error`) quedaron sin tocar, tal como exige
      `tasks.md`.
- [x] 8.2 `lib/auth/oidc.ts`: `push("/chat")` → `push("/")` en `handleCallback()` +
      docstring actualizado (la mención a "infinite login loop" ahora habla de "the
      landing route", no de `/chat` específicamente, porque el mismo mecanismo aplica a
      cualquier destino).

### Fase 9 (WU-9): Smoke E2E + auditoría de CSS muerto

- [x] 9.1 `tests/e2e/shell-and-home.spec.ts` creado:
      `authenticated_user_sees_shell_and_home_on_root_route` — navbar (`Rol: Analista`),
      `sidebar-consultas` (`TEKIIO` + `TUS MÓDULOS`), saludo, 2 cards de módulo dentro de
      `<main>` (evita colisión con los links homónimos del sidebar).
- [x] 9.2 En el mismo archivo: `module_card_activation_navigates_to_chat` — activa
      "Agente de Soporte" dentro de `<main>`, confirma `toHaveURL("/chat")`.
- [x] 9.3 `tests/e2e/unauthenticated.spec.ts` extendido:
      `unauthenticated_root_visit_redirects_to_login` (sin `loginAs`, `/` → `/login`).
- [x] 9.4 `specs/frontend-design-system/spec.md` (de este cambio) actualizado con la
      tabla de registro de bajas **recontada al cierre del lote #4**, no la del lote #1 —
      ver "Auditoría no-dead-CSS" abajo para el detalle completo y por qué el recuento
      cambió.

### Task B — corrección de cifra obsoleta en `design.md` (contraste On Primary)

`design.md` (Decisión 1) afirmaba **5.13:1** para el par On Primary/Primary — la cifra
correcta en espacio hex exacto (`#afe9ef`/`#11646c`). Pero la propia tabla exige volcar
esos valores como HSL de grados/porcentajes ENTEROS (porque Tailwind envuelve
`hsl(var(--x))`), y ese redondeo cuesta 0.21 de contraste: lo que el navegador
efectivamente renderiza es `#aee9ef`/`#11676e` → **4.92:1** (verificado con el mismo
algoritmo WCAG 2.1 aplicado a ambos espacios de color — independientemente por el
orquestador y ya reflejado en `app/globals.css`/`tests/unit/token-contrast.test.ts`
desde el lote 1). Sigue superando el piso normativo real (`m3-dark-root-tokens`,
≥4.5:1) con 0.42 de margen.

- [x] `design.md` línea 46 (tabla de Decisión 1): `**5.13:1**` → `**4.92:1 shipped**
      (5.13:1 en el hex exacto — ver nota)`.
- [x] `design.md` línea 64 (fila `--cta`/`--cta-foreground`): mismo ajuste, hereda de
      On Primary.
- [x] Nota explicativa agregada inmediatamente después de la tabla, explicando por qué
      difieren las dos cifras y remitiendo a `token-contrast.test.ts` como la aserción
      real (piso normativo ≥4.5:1 sobre el HSL shipped, NO 5.13 re-derivado del hex).
- **NO se tocó `tests/unit/token-contrast.test.ts`** ni `app/globals.css` — ya
  documentaban la cifra real (4.92:1/4.93:1, redondeo de decimales de más) desde el
  lote 1; solo `design.md` estaba desalineado. Se corrigió el documento hacia la
  realidad shipped, no al revés.

### Task C — defecto preexistente en la infraestructura E2E (`tests/e2e/helpers/auth.ts`), mismo defecto de raíz que Task A

Al escribir `shell-and-home.spec.ts` (Fase 9), el primer RED reveló que la pantalla de
inicio autenticada no mostraba ninguna card de módulo ni la línea "Rol: Analista" en un
navegador real, pese a que las 18 pruebas unitarias de la Fase 7 pasaban en verde. Causa
raíz: `stores/authStore.ts::setSession` SOLO lee el claim `roles_json` (string JSON) —
exactamente el mismo defecto que **Task A** (lote 2→3) reparó en
`tests/unit/lib/auth/useCan.test.ts`. `tests/e2e/helpers/auth.ts::buildMockJwt`
construía el JWT mock con `roles: { [projectId]: role }` (un objeto, el formato que
`setSession` ignora) desde antes de que este cambio existiera — un defecto
**preexistente**, no introducido por ningún lote de `figma-shell-home-migration`.

**Confirmado preexistente, no causado por este cambio**: antes de aplicar el fix, se
corrieron dos suites E2E que este cambio NUNCA tocó como control:
- `analyst-flow.spec.ts::analyst_ve_control_alta_source` — **ya fallaba** (esperaba
  `add-source-btn` visible+enabled para `analyst`, pero `claims.roles` siempre era `{}`).
- `token-storage.spec.ts::login_programatico_configura_claims_por_rol` — **ya fallaba**
  (`expect(claims.roles["proj-1"]).toBe("viewer")` recibía `undefined`).

**Reparación**: `buildMockJwt` ahora construye `roles_json: JSON.stringify({ [projectId]: role })`,
el mismo formato que emite el realm/backend real (`_parse_roles`). Documentado en el
propio archivo con referencia cruzada a Task A.

**Efecto de la reparación** (`npx playwright test`, Chromium real, servidor propio vía
`npm run build && npm run start`):
- `shell-and-home.spec.ts`: **2/2 passed** (mis 2 tests nuevos, Fase 9).
- `unauthenticated.spec.ts`: **4/4 passed** (3 preexistentes + mi test nuevo de la
  Fase 9).
- `token-storage.spec.ts::login_programatico_configura_claims_por_rol`: pasó a
  **verde** (antes rojo, defecto preexistente reparado).
- `analyst-flow.spec.ts::analyst_ve_control_alta_source`: pasó a **verde** (antes
  rojo, mismo defecto preexistente reparado).
- `analyst-flow.spec.ts` (los otros 3 tests) y `viewer-flow.spec.ts::viewer_puede_preguntar_y_ver_respuesta`:
  **siguen en rojo — por una causa DISTINTA, no relacionada con `roles_json` ni con
  ningún lote de este cambio.** Ver "Hallazgo fuera de alcance" abajo.

### Hallazgo fuera de alcance — `app/(app)/chat/page.tsx` nunca renderiza el combobox de proyecto con un solo `project_id`

`app/(app)/chat/page.tsx` (línea 74, **archivo no tocado por ningún lote de este
cambio** — cero diferencia contra `dev`) solo monta `<ProjectSelector>` (el `<select>`)
cuando `projectIds.length > 1`; con exactamente un proyecto muestra un `<p>` de solo
texto ("Proyecto: X") sin ningún elemento `role="combobox"`. `loginAs(page, { role,
projectId: "proj-1" })` (el helper estándar de todo el suite E2E) siempre produce
`project_ids: ["proj-1"]` — un solo proyecto — así que **cualquier** test E2E que
llame `page.getByRole("combobox")` tras un `loginAs` de un solo proyecto falla, con
total independencia del fix de `roles_json` de arriba: la condición
`projectIds.length > 1` es puramente sintáctica sobre un array de longitud 1, no
depende de qué haya dentro de `roles`. Afecta:
`analyst-flow.spec.ts::analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence`,
`::confidence_badge_verde_para_confidence_alto`, `::post_query_envia_authorization_bearer`,
`viewer-flow.spec.ts::viewer_puede_preguntar_y_ver_respuesta`.

**No reparado en este lote** — deliberadamente fuera de alcance:
`app/(app)/chat/page.tsx` no aparece en la tabla "Cambios de archivos" de `design.md`,
ninguna tarea de `tasks.md` (Fases 0-9) lo nombra, y el hard constraint #3 de este lote
("no tocar el mecanismo de autenticación más allá del destino del redirect en la
Fase 8") refuerza la intención general de no expandir el alcance a rutas no asignadas.
Es la primera vez que `npm run test:e2e` corre para todo el suite desde que la Fase 6
reescribió el shell (los lotes 2 y 3 diferían la corrida explícitamente); este hallazgo
es exactamente lo que esa corrida final existe para exponer — se reporta con honestidad
en vez de filtrarlo. Queda para un lote/PR futuro dueño de `/chat` decidir si el fix es
en el componente (usar el combobox también con un solo proyecto) o en los tests E2E
(usar 2+ `project_ids` en `loginAs`).

## Auditoría no-dead-CSS (Fase 9, task 9.4) — recuento final

El prompt de este lote pidió re-verificar el conteo de `--nav`/`--cta`/`--cta-hover`
ahora que la Fase 6 eliminó `app/(app)/layout.tsx` y generalizó `AppNav.tsx`. Grep
completo sobre `app/`, `components/`, `lib/` (excluye tests):

| Token | Consumidores vivos AHORA (file:line) | ¿Bajó a cero? |
|---|---|---|
| `--nav`/`--nav-foreground` | `components/molecules/AppNav.tsx:79`, `components/organisms/ChatPanel.tsx:125,149`, `components/organisms/UserMenuClient.tsx:106` — **4 sitios, 3 archivos** | **No.** `AppNav.tsx:79` y `UserMenuClient.tsx:106` YA existían antes de la Fase 6 (confirmado por `git diff HEAD~1`) — el registro del lote #1/#3 solo había contabilizado `ChatPanel.tsx`, un recuento incompleto, no una reducción real |
| `--cta`/`--cta-foreground`/`--cta-hover` | `login/page.tsx:102`, `DuplicateNameDialog.tsx:193`, `ChatComposer.tsx:74-75`, `CreateSourceForm.tsx:731` — **5 ocurrencias, 4 archivos** | **No.** El registro previo tampoco había nombrado `DuplicateNameDialog.tsx` |
| `--danger`/`--danger-foreground` | 14 ocurrencias en 8 archivos (sin cambios) | No — sin cambios, pendiente de sign-off de diseño como siempre |

**Conclusión: ningún alias transicional llegó a cero consumidores.** El total agregado
`--nav` + `--cta` (9 ocurrencias en 7 archivos: `AppNav.tsx`, `ChatPanel.tsx`,
`UserMenuClient.tsx`, `login/page.tsx`, `DuplicateNameDialog.tsx`, `ChatComposer.tsx`,
`CreateSourceForm.tsx`) coincide exactamente con el "9 live call sites across 7 files"
que motivó mantenerlos como alias en el lote #1 — el reskin del shell reordenó CUÁLES
archivos son consumidores (perdió a `app/(app)/layout.tsx`, que la Fase 6 reescribió sin
`--nav*`) sin reducir el total. **No se eliminó ningún token ni alias en este lote.**
La tabla completa, con la explicación de por qué el recuento cambió respecto de lotes
anteriores, vive en `specs/frontend-design-system/spec.md` (requirement
`no-dead-css-ledger`, sección "Registro de bajas") — `token-ledger.test.ts` es el gate
ejecutable real; sigue en verde (35/35 en la corrida enfocada, confirmado también en la
suite completa).

**Confirmado**: el allowlist temporal de `AppNav.tsx:53,54` en
`tests/unit/no-hardcoded-colors.test.ts` sigue vacío (`ALLOWLIST = {}`) — se vació
correctamente en el lote 3 (tarea 6.7) cuando esas líneas se eliminaron; no quedó
ninguna entrada obsoleta.

## Tareas pendientes

**Ninguna.** 52/52 tareas de `tasks.md` marcadas `[x]`. Fases 0-9 completas.

## TDD Cycle Evidence

| Tarea | RED (test escrito primero, falla por la razón correcta) | GREEN (implementación, test pasa) | REFACTOR |
|---|---|---|---|
| 1.1 | 6 tests nuevos en `tokens.test.ts` corridos contra el `:root` claro original → 5 fallaron (uno de los 6, `test_elevation_1_utility_combines_both_shadow_layers`, se escribió en una segunda pasada tras detectar que se me había colado la implementación de `boxShadow['m3-1']` antes que su test — revertí `tailwind.config.ts` temporalmente, confirmé el fallo, y recién después restauré la implementación) | 6/6 verdes tras 1.4/1.5 | Ninguno — regex de análisis estático, sin duplicación a limpiar |
| 1.2 | `token-contrast.test.ts` corrido contra el `:root` claro original → 5/12 fallaron (destructive/warning ratio, accent ratio, input/card ratio, valor exacto de on-primary, distinción border/input) | 12/12 verdes tras 1.4 | Se ajustó el umbral del test de on-primary de "5.13:1 exacto" a "≥4.5:1" tras detectar que el propio redondeo HSL de `design.md` (no un error de implementación) produce 4.93:1 real — ver Desviaciones |
| 1.3 | `token-ledger.test.ts` corrido contra el `:root` claro original → 2/2 fallaron (cero alias `var()` presentes) | 2/2 verdes tras 1.4 | Ninguno |
| 1.4 | — (GREEN de 1.1/1.2/1.3) | `app/globals.css` reescrito completo | Ninguno |
| 1.5 | — (GREEN de 1.1) | `tailwind.config.ts`: `fontSize`, `borderRadius['2xl']`, `boxShadow['m3-1']` agregados | Ninguno |
| 2.1 | `root-layout.test.tsx` corrido contra `Inter` original → 1/1 falló | 1/1 verde tras 2.2 | Ninguno |
| 2.2 | — (GREEN de 2.1) | `app/layout.tsx`: `Wix_Madefor_Text` reemplaza `Inter` | Ninguno |
| 3.1 | `no-hardcoded-colors.test.ts` corrido contra los 8 archivos sin parchear → `test_no_hardcoded_color_literals_remain` falló listando **25 líneas** (30 ocurrencias — varias líneas tienen 2 literales) en los 8 archivos exactos; el segundo test (allowlist scoping) pasó desde el inicio porque no depende del estado de los 8 archivos | 2/2 verdes tras 3.2 | Ninguno |
| 3.2 | — (GREEN de 3.1) | 8 archivos parchados, literal→token, sin tocar markup/comportamiento (ver tabla de mapeo) | Ninguno — cada línea es una sustitución mecánica de clase |
| 4.1 | `modules.test.ts` corrido sin `lib/navigation/modules.ts` → falla de resolución de import (`Failed to resolve import "@/lib/navigation/modules"`) | 2/2 verdes tras 4.5 | Ninguno |
| 4.2 | `useCan.test.ts` (bloque `canDoAnywhere`) corrido sin la función → `TypeError: canDoAnywhere is not a function` en los 3 tests nuevos; los 9 tests preexistentes de `canDo` siguieron en verde (aditivo, sin romper nada) | 12/12 verdes tras 4.6 (9 preexistentes + 3 nuevos) | Al escribir el RED se detectó que mi primer borrador de los 3 tests usaba `roles: {...}` directo en el JWT en vez de `roles_json` (string JSON) — `authStore.setSession` SOLO lee `roles_json` (línea 132 de `stores/authStore.ts`), así que `roles: {...}` deja `claims.roles = {}` siempre y el test habría sido vacuamente verde sin probar nada real. Corregido antes de considerar el RED válido. |
| 4.3 | `displayName.test.ts` corrido sin `lib/auth/displayName.ts` → falla de resolución de import | 2/2 verdes tras 4.7 | Ninguno |
| 4.4 | `roleLabel.test.ts` corrido sin `lib/auth/roleLabel.ts` → falla de resolución de import | 6/6 verdes tras 4.8 | Ninguno |
| 4.5 | — (GREEN de 4.1) | `lib/navigation/modules.ts` creado | Ninguno |
| 4.6 | — (GREEN de 4.2) | `lib/auth/useCan.ts`: `canDoAnywhere`/`useCanAnywhere` agregados | Ninguno |
| 4.7 | — (GREEN de 4.3) | `lib/auth/displayName.ts` creado | Ninguno |
| 4.8 | — (GREEN de 4.4) | `lib/auth/roleLabel.ts` creado | Ninguno |
| Task A | `useCan.test.ts` corrido con los 2 tests reparados (`roles_json`) contra el `useCan.ts` SIN modificar → **15/15 verdes** (confirma que el chequeo de membresía real ya era correcto). Mutación: se comentó el chequeo de membresía en `canDo` → `test_use_can_returns_false_when_role_present_but_not_member` pasó a RED (`expected true to be false`), el otro test reparado siguió en verde (no depende de esa línea) | 15/15 verdes tras restaurar `canDo` sin cambios (verificado por `git diff` — 0 diferencia neta salvo el aditivo de 4.6) | N/A — no era una implementación nueva, era una reparación de fixture de test |
| 5.1/5.2 | `text-field.test.tsx` corrido sin `components/ui/text-field.tsx` → `Failed to resolve import "@/components/ui/text-field"`, 0 tests corridos (fallo de resolución, no de aserción) | 8/8 verdes tras 5.3 | Ninguno |
| 5.3 | — (GREEN de 5.1/5.2) | `components/ui/text-field.tsx` creado | Ninguno |
| 6.1 | `AppNav.test.tsx` extendido corrido contra el `AppNav.tsx` sin generalizar → 4/4 nuevos fallaron (icono ausente, sin clase `flex-col` en vertical, `text-white` seguía presente); los 8 tests originales permanecieron en verde durante el RED | 12/12 verdes tras 6.7 | Se cambió `key={item.href}` a `key={`${item.href}-${item.label}`}` — el registro de módulos (Fase 4) apunta 2 módulos distintos al mismo `href` (`/chat`), lo que habría producido una React duplicate-key warning real la primera vez que `AppSidebarClient` renderizara el registro completo. No estaba en el test RED explícito pero es una consecuencia directa y verificada del mismo cambio (icon+orientation habilitan el consumo real del registro) |
| 6.2 | `AppSidebar.test.tsx` corrido sin `components/organisms/AppSidebar.tsx` → falla de resolución de import | 2/2 verdes tras la creación del componente | Ninguno |
| 6.3 | `AppTopBar.test.tsx` corrido sin `AppTopBarClient.tsx` → falla de resolución de import | 2/2 verdes tras crear `AppTopBar.tsx` + `AppTopBarClient.tsx` | Ninguno |
| 6.4 | `UserIdentityBlock.test.tsx` corrido sin el componente → falla de resolución de import | 3/3 verdes tras crearlo | Ninguno |
| 6.5/6.12 | `UserMenuClient.test.tsx` con las 3 aserciones actualizadas a 2 caracteres + 1 test nuevo, corrido contra el `getInitial` de 1 carácter sin modificar → **4/4 fallaron** (`"A"` recibido donde se esperaba `"AG"`, etc.) | 10/10 verdes tras 6.12 (`getInitials` + import de `lib/auth/displayName.ts`) | Ninguno — el propio cambio de nombre/firma de la función ya era el refactor pedido por la tarea |
| 6.6/6.13 | `app-layout.test.tsx` corrido contra el `app/(app)/layout.tsx` viejo (header navy, `AuthGuard` solo alrededor de `<main>`) → **2/2 fallaron**: el test "no autenticado" falló porque el wordmark/topbar viejo SIEMPRE renderizaba (no dependía de `AuthGuard`); el test "autenticado" falló porque no existía `TUS MÓDULOS` | 2/2 verdes tras 6.13 | Ninguno |
| 6.7 (allowlist) | `no-hardcoded-colors.test.ts`, segundo test reescrito para afirmar `ALLOWLIST` vacío, corrido contra el `ALLOWLIST` de 1 entrada (lote 2) sin modificar → falló (`expected [...] to deeply equal []`) | 2/2 verdes tras vaciar `ALLOWLIST` a `{}` en el mismo commit que 6.7 quita los 2 literales de `AppNav.tsx` | Ninguno |
| 7.1 | `root-layout.test.tsx` — nuevo escenario corrido con `app/page.tsx` aún presente → `expected true to be false` (colisión de ruta todavía sin resolver) | 7/7 verdes tras 7.6 | Ninguno |
| 7.2 | `home-page.test.tsx` creado, corrido sin `app/(app)/page.tsx` → `Failed to resolve import "@/app/(app)/page"` | 2/2 verdes tras 7.6/7.7/7.8/7.9/7.10/7.11; ajuste intermedio: el primer GREEN falló por `getMultipleElementsFoundError` en `getByRole("link", {name: /Agente de Soporte/i})` (el sidebar YA renderiza el mismo label como link) — se corrigió escopando la aserción a `within(screen.getByRole("main"))`, sin tocar la implementación | Se ajustó el propio test (scoping a `<main>`), no la implementación — el duplicado es intencional (sidebar + card comparten el mismo registro, design.md Decisión 4) |
| 7.3 | `GreetingHeader.test.tsx` creado sin `components/molecules/GreetingHeader.tsx` → falla de resolución de import | 3/3 verdes tras 7.9 | Ninguno |
| 7.4 | `ModuleCardList.test.tsx` creado sin `components/molecules/ModuleCardList.tsx` → falla de resolución de import | 3/3 verdes tras 7.10 | Ninguno |
| 7.5 | `ModuleCard.test.tsx` creado sin `components/atoms/ModuleCard.tsx` → falla de resolución de import | 3/3 verdes tras 7.11 | Ninguno |
| 7.6-7.11 | — (GREEN de 7.1-7.5) | `app/page.tsx` eliminado; `app/(app)/page.tsx`, `HomeClient.tsx`, `GreetingHeader.tsx`, `ModuleCardList.tsx`, `ModuleCard.tsx` creados en la misma unidad (la eliminación y la creación del reemplazo son un solo commit lógico — dos páginas resolviendo a `/` es un error de build) | Ninguno |
| 8.1 | `oidc.test.ts` con el test renombrado/actualizado (`router.push('/')`) corrido contra `oidc.ts` SIN modificar → `expected "vi.fn()" to be called with ['/'], received ['/chat']` | 23/23 verdes tras 8.2 | Ninguno |
| 8.2 | — (GREEN de 8.1) | `lib/auth/oidc.ts`: `push("/chat")` → `push("/")` + docstring actualizado | Ninguno |
| 9.1/9.2 | `shell-and-home.spec.ts` creado, corrido contra `Chromium` real (servidor propio) → **ambos tests fallaron por la razón correcta**: `getByText("Rol: Analista")` y el link "Agente de Soporte" dentro de `<main>` no existían — la captura de accesibilidad mostró `¡Hola, u-analyst!` (el fallback a `sub`, name/email ausentes en el mock) y CERO cards de módulo, porque `claims.roles` llegaba `{}` (Task C, ver abajo) | 2/2 verdes tras reparar `tests/e2e/helpers/auth.ts::buildMockJwt` (Task C) — NINGÚN cambio de producción fue necesario, el defecto vivía enteramente en el fixture E2E | Ninguno — mismo patrón que Task A: el RED llevó directo a un defecto de fixture, no de producción |
| 9.3 | `unauthenticated.spec.ts` extendido, corrido contra el `app/page.tsx` ya eliminado (Fase 7 ya en GREEN) → pasó en el primer intento porque `AuthGuard` ya envolvía `(app)/page.tsx` desde la Fase 6/7; se confirmó que el mismo test HABRÍA fallado contra el `app/page.tsx` pre-Fase-7 (ese archivo vivía fuera de `(app)/`, sin `AuthGuard`) por inspección de código, no por re-ejecución retroactiva | 4/4 verdes (3 preexistentes + 1 nuevo) | Ninguno |
| 9.4 | — (documentación, sin ciclo RED/GREEN — ver "Tareas sin verificación automatizada") | Tabla de registro de bajas recontada agregada a `specs/frontend-design-system/spec.md` | Ninguno |
| Task B | — (corrección de documentación, sin ciclo RED/GREEN — `design.md` no tiene test propio; el test real, `token-contrast.test.ts`, ya estaba en verde desde el lote 1 y no se tocó) | `design.md` actualizado a la cifra shipped real (4.92:1) + nota explicativa | Ninguno |
| Task C | `analyst-flow.spec.ts::analyst_ve_control_alta_source` y `token-storage.spec.ts::login_programatico_configura_claims_por_rol` corridos como control ANTES del fix, contra `buildMockJwt` sin modificar → **ambos ya fallaban** (confirma defecto preexistente, no introducido por Fase 9) | Tras el fix (`roles_json`): ambos pasaron a verde, más los 2 tests nuevos de 9.1/9.2 | N/A — reparación de fixture E2E, mismo patrón que Task A |

## Work Unit Evidence

### WU-1 — Fundación de tokens

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- tokens token-contrast token-ledger` → **35/35 passed** (3 archivos) tras GREEN; antes de GREEN, 9/47 fallaban por la razón correcta (5 en tokens, 5 en token-contrast [ajustado a 4 tras fix de umbral], 2 en token-ledger — ver tabla TDD arriba para el desglose exacto por archivo) |
| Runtime harness | N/A — solo análisis estático (lectura de archivo + regex + cómputo WCAG en el propio test, sin componente montado) |
| Frontera de rollback | 2 archivos: `app/globals.css` + `tailwind.config.ts`. Revert restaura la paleta clara de Tekiio en toda la app |

### WU-2 — Cableado tipográfico

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- root-layout` → **6/6 passed** tras GREEN (5 preexistentes + 1 nuevo) |
| Runtime harness | N/A — solo análisis estático |
| Frontera de rollback | 1 archivo: `app/layout.tsx` |

### WU-3 — Parche de des-hardcodeo

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- no-hardcoded-colors login-page SourceTypeSelector ProjectSelector SourceConfigFields ChatComposer ChatPanel CreateSourceForm` → **121 passed, 2 skipped** (8 archivos de test); antes de GREEN, `no-hardcoded-colors` fallaba 1/2 listando 25 líneas ofensoras |
| Runtime harness | N/A — sin cambio de comportamiento, solo nombres de clase; las 8 suites preexistentes (que sí montan los componentes) pasaron sin ninguna edición |
| Frontera de rollback | 8 ediciones mecánicas de `className` + 1 archivo de test nuevo (`no-hardcoded-colors.test.ts`) |

### WU-4 — Registro de módulos + `canDoAnywhere` + `displayName` + `roleLabel`

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- modules useCan displayName roleLabel` → **25 passed** (5 archivos: `modules.test.ts`, `useCan.test.ts`, `useCan.hook.test.tsx`, `displayName.test.ts`, `roleLabel.test.ts`) |
| Runtime harness | N/A — funciones puras, sin sitio de render todavía (los 4 archivos nuevos no tienen consumidores hasta la Fase 6/7) |
| Frontera de rollback | 4 archivos nuevos (`lib/navigation/modules.ts`, `lib/auth/displayName.ts`, `lib/auth/roleLabel.ts`, + los tests) + 1 export aditivo en `lib/auth/useCan.ts` (`canDoAnywhere`/`useCanAnywhere`, no toca `canDo`/`useCan` existentes) |

### Task A — Reparación de tests vacuamente verdes (`useCan.test.ts`)

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- useCan` → **15/15 passed** (2 archivos) tras la reparación, contra el `useCan.ts` SIN modificar |
| Runtime harness | Mutación deliberada de `canDo` (comentar el chequeo de membresía) → el test reparado pasó a RED por la razón correcta; se restauró la implementación y se re-confirmó GREEN. Documentado en TDD Cycle Evidence arriba. `git diff lib/auth/useCan.ts` confirmó 0 diferencia neta salvo el aditivo ya existente de 4.6 |
| Frontera de rollback | 1 archivo de test (`tests/unit/lib/auth/useCan.test.ts`, 2 líneas cambiadas: `roles: {...}` → `roles_json: JSON.stringify({...})`). Cero cambios de producción — la reparación vive enteramente en el fixture del test |

### WU-5 — Primitivo `TextField`

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- text-field` → **8/8 passed**; antes de GREEN, 0 tests corrían (fallo de resolución de import) |
| Runtime harness | N/A — cero consumidores, confirmado por el propio test 5.2 (grep sobre los 6 call sites legacy) |
| Frontera de rollback | 2 archivos nuevos: `components/ui/text-field.tsx` + su test. Cero archivos existentes tocados |

### WU-6 — Shell (layout, sidebar, topbar, `AppNav` generalizado)

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- AppNav AppSidebar AppTopBar UserIdentityBlock UserMenuClient app-layout no-hardcoded-colors` → **33/33 passed** (7 archivos) |
| Runtime harness | `npm run build` (`next build`) → **compiló exitosamente**, 11/11 páginas estáticas generadas, sin errores de tipo ni de build; el mismo warning preexistente de lint (`chat/page.tsx:50`). **NO se ejecutó** `npm run dev` + navegación manual en browser real (autenticado/anónimo) — este agente no tiene acceso a un navegador interactivo. `next build` es la evidencia de runtime más fuerte disponible en este entorno: compila TODAS las rutas, valida los límites Server/Client Component (`AppLayout` server importando `AppSidebarClient`/`AppTopBarClient`/`AuthGuard` client), y habría fallado si `AppNavClient` siguiera importado desde algún lado tras su eliminación. La navegación manual en browser queda como verificación pendiente antes de merge — señalada explícitamente, no asumida como hecha |
| Frontera de rollback | `app/(app)/layout.tsx` (reescrito) + `components/molecules/AppNavClient.tsx` (eliminado) + 6 archivos nuevos (`AppSidebar.tsx`, `AppSidebarClient.tsx`, `AppTopBar.tsx`, `AppTopBarClient.tsx`, `UserIdentityBlock.tsx`) + 2 archivos modificados (`AppNav.tsx`, `UserMenuClient.tsx`) + 2 archivos de test modificados/creados. Revert restaura el header navy de 56px y el `AppNavClient` original |

### WU-7 — Inicio (`(app)/page.tsx`, saludo, cards)

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- root-layout home-page GreetingHeader ModuleCardList ModuleCard` → **18/18 passed** (5 archivos) |
| Runtime harness | `npm run build` → compiló exitosamente, 11/11 páginas, `/` es ahora `ƒ /` (dynamic, servida por `(app)/page.tsx`) — sin colisión de ruta con `app/page.tsx` (verificado por la ausencia total de error de build, que es exactamente cómo Next.js reporta esa colisión). Complementado por `shell-and-home.spec.ts` (Chromium real, ver WU-9) — la navegación manual en browser sigue señalada como pendiente (Desviación #7 del lote 3, sin cambios) |
| Frontera de rollback | elimina `app/(app)/page.tsx`, `HomeClient.tsx`, `GreetingHeader.tsx`, `ModuleCardList.tsx`, `ModuleCard.tsx` + sus tests; restaura `app/page.tsx` (`redirect("/chat")`) |

### WU-8 — Aterrizaje post-login → `/`

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- oidc` → **23/23 passed** |
| Runtime harness | Cubierto por `shell-and-home.spec.ts` (WU-9) — no de forma directa (ningún test E2E ejecuta el flujo OIDC completo, que requeriría un IdP real), pero sí indirectamente: los tests E2E inyectan sesión y navegan a `/`, confirmando que `/` es un destino válido y protegido, que es la mitad observable del cambio de `handleCallback` |
| Frontera de rollback | 1 línea de producción (`lib/auth/oidc.ts`) + 1 test actualizado in place (`oidc.test.ts`, mismo nombre de escenario, nueva aserción) |

### WU-9 — Smoke E2E + auditoría de CSS muerto

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npx playwright test shell-and-home.spec.ts unauthenticated.spec.ts` → **6/6 passed** (Chromium real, servidor propio vía `npm run build && npm run start`) |
| Runtime harness | Playwright real (Chromium), tal como pide `tasks.md` — no un proxy. Además se corrió como control/regresión `analyst-flow.spec.ts`, `token-storage.spec.ts`, `viewer-flow.spec.ts` completos: **12 passed, 4 failed** — los 4 fallos son un defecto preexistente NO relacionado con este cambio (`app/(app)/chat/page.tsx`, `projectIds.length > 1`, ver "Hallazgo fuera de alcance" arriba), confirmado no causado por ningún lote de `figma-shell-home-migration` |
| Frontera de rollback | 2 archivos de test nuevos/extendidos (`shell-and-home.spec.ts`, `unauthenticated.spec.ts`) + 1 archivo de infraestructura E2E reparado (`tests/e2e/helpers/auth.ts`, Task C) + 1 archivo de spec de este cambio actualizado (`specs/frontend-design-system/spec.md`, tabla de registro de bajas) |

## Comando final del lote 2

`npm run test -- no-hardcoded-colors login-page SourceTypeSelector ProjectSelector SourceConfigFields ChatComposer ChatPanel CreateSourceForm` → **121 passed, 2 skipped** (8 archivos).
`npm run test -- modules useCan displayName roleLabel` → **25 passed** (5 archivos).
`npm run typecheck` → limpio (sin errores).
`npm run lint` → limpio (0 errores; el mismo warning preexistente y no relacionado en
`app/(app)/chat/page.tsx:50` — `react-hooks/exhaustive-deps`, archivo no tocado por este lote
tampoco).

## Comando final del lote 3

`npm run test -- useCan` → **15/15 passed** (2 archivos) — Task A.
`npm run test -- text-field` → **8/8 passed** (1 archivo) — Fase 5.
`npm run test -- AppNav AppSidebar AppTopBar UserIdentityBlock UserMenuClient app-layout no-hardcoded-colors` → **33/33 passed** (7 archivos) — Fase 6.
`npm run typecheck` → limpio (sin errores).
`npm run lint` → limpio (0 errores; el mismo warning preexistente en
`app/(app)/chat/page.tsx:50`, archivo no tocado por este lote).
`npm run build` (`next build`) → compiló exitosamente, 11/11 páginas estáticas, usado como
proxy de runtime harness para WU-6 (ver Work Unit Evidence).

No se corrió la suite completa (`npm run test` sin filtro) ni `npm run test:e2e` — eso es
responsabilidad del lote final por directiva explícita de costo.

## Comando final del lote 4 (gate autoritativo, corrido UNA sola vez)

Orden exacto pedido por el orquestador, desde `apps/frontend`:

1. `npm run typecheck` → **limpio, 0 errores.** (se limpió `.next/` antes de correrlo — tenía
   un artefacto stale de una build anterior que referenciaba el ya eliminado `app/page.tsx`;
   sin eso, `tsc` reportaba 2 errores fantasma sobre un archivo generado, no sobre código
   fuente real).
2. `npm run lint` → **0 errores.** 1 warning preexistente sin relación
   (`app/(app)/chat/page.tsx:50`, `react-hooks/exhaustive-deps`, archivo no tocado por
   ningún lote de este cambio) — idéntico al de los lotes 2 y 3.
3. `npm run test` (suite completa, SIN filtro) → **61 archivos de test passed, 559 passed
   + 2 skipped (561 total), 0 failed.** Primera vez que corre la suite completa en este
   cambio — no surgió ningún fallo en archivos que los lotes anteriores no habían corrido.
4. `npm run build` (`next build`) → **compiló exitosamente.** 11/11 páginas estáticas
   generadas, `Route (app)` lista `/` como `ƒ` (dynamic) sin ningún error de colisión de
   ruta — la prueba de que eliminar `app/page.tsx` en la misma unidad que crear
   `app/(app)/page.tsx` (constraint duro de la Fase 7) funcionó.

**`npm run test:e2e` (Playwright, intento explícito porque el `webServer` de
`playwright.config.ts` levanta su propio servidor vía `npm run build && npm run start` —
no requiere infraestructura externa)**:

- `shell-and-home.spec.ts` + `unauthenticated.spec.ts` (los archivos que este lote creó o
  extendió): **6/6 passed.**
- Regresión completa corrida como control: `analyst-flow.spec.ts` + `token-storage.spec.ts`
  + `viewer-flow.spec.ts`: **12 passed, 4 failed** — los 4 fallos son un defecto
  preexistente en `app/(app)/chat/page.tsx` (gating del combobox de proyecto con un solo
  `project_id`), confirmado NO causado por ningún lote de `figma-shell-home-migration`
  (archivo con cero diferencia contra `dev`, condición puramente sintáctica sobre la
  longitud del array de proyectos del mock, independiente de `roles`/`roles_json`) — ver
  "Hallazgo fuera de alcance" arriba para el detalle completo y la atribución.
- **No se corrió `analyst-flow.spec.ts`/`viewer-flow.spec.ts`/`token-storage.spec.ts`
  como parte del gate final "oficial"** (el prompt solo pedía intentar `test:e2e`, sin
  especificar qué subset) — se corrieron como control deliberado para distinguir "yo lo
  rompí" de "esto ya estaba roto", no como un requisito de las Fases 7-9. El subset
  directamente entregado por este lote (`shell-and-home` + `unauthenticated`) está 100%
  verde.

**Ningún gate se reporta en verde falsamente.** El resultado final: typecheck limpio,
lint limpio (0 errores), suite unitaria completa 100% verde, build exitoso, y el E2E que
este lote entrega 100% verde — con un hallazgo honesto y explícito de un defecto
preexistente no relacionado, en vez de filtrarlo.

## Tabla de mapeo literal→token (Fase 3, referencia para futuros lotes/auditoría)

| Archivo:línea | Literal original | Token nuevo | Categoría |
|---|---|---|---|
| `sources/page.tsx:47` | `text-gray-900` | `text-foreground` | texto alta énfasis |
| `sources/page.tsx:51` | `text-gray-700` | `text-foreground` | label |
| `login/page.tsx:82` | `text-gray-600` | `text-muted-foreground` | texto secundario |
| `SourceTypeSelector.tsx:57` | `text-gray-700` | `text-foreground` | label |
| `SourceTypeSelector.tsx:66` | `border-gray-300 bg-white` (`<select>`) | `border-input bg-background` | control de formulario |
| `ProjectSelector.tsx:35` | `text-gray-500` | `text-muted-foreground` | texto secundario |
| `ProjectSelector.tsx:43` | `border-gray-300 bg-white` (`<select>`) | `border-input bg-background` | control de formulario |
| `SourceConfigFields.tsx:80,186,224` | `text-gray-700` | `text-foreground` | label ×3 |
| `SourceConfigFields.tsx:90` | `border-gray-300` (`<input>`) | `border-input` | control de formulario |
| `SourceConfigFields.tsx:195` | `border-gray-300 bg-white` (`<select>`) | `border-input bg-background` | control de formulario |
| `SourceConfigFields.tsx:232` | `text-gray-700` (`<input type=file>`) | `text-foreground` | texto de control nativo |
| `ChatComposer.tsx:63` | `border-gray-300` (`<input>`) | `border-input` | control de formulario |
| `ChatComposer.tsx:90` | `border-gray-300 ... text-gray-600` (botón "Nuevo chat") | `border-input ... text-foreground` | botón outline — alineado byte a byte con el patrón ya existente en `DeleteConfirmDialog.tsx:156`/`DuplicateNameDialog.tsx:172,182` |
| `ChatComposer.tsx:91` | `hover:bg-gray-50` | `hover:bg-muted` | hover de botón outline (mismo patrón) |
| `ChatPanel.tsx:152` | `bg-white ... border-gray-100` (burbuja "escribiendo") | `bg-card ... border-border` | contenedor decorativo — mismo patrón que `MessageBubble.tsx:185` |
| `ChatPanel.tsx:154-156` | `bg-gray-400` ×3 (puntos animados) | `bg-muted-foreground` ×3 | dot indicator — mismo patrón que `DocumentsSidebar.tsx:67` (`DOT_CLASSES.muted`) |
| `ChatPanel.tsx:158` | `text-gray-400` | `text-muted-foreground` | texto secundario |
| `CreateSourceForm.tsx:339,348` | `text-gray-500` | `text-muted-foreground` | texto secundario ×2 |
| `CreateSourceForm.tsx:613` | `text-gray-900` | `text-foreground` | texto alta énfasis |
| `CreateSourceForm.tsx:640` | `text-gray-700` | `text-foreground` | label |

Regla aplicada consistentemente: bordes de **controles de formulario reales** (`<input>`,
`<select>`, botones interactivos) → `border-input` (Outline, ≥3:1 WCAG 1.4.11); bordes de
**contenedores decorativos** (burbujas, tarjetas) → `border-border` (Outline Variant, 1.77:1,
deliberadamente bajo el piso interactivo). Verificado contra los usos ya existentes en el
código (`DeleteConfirmDialog.tsx`, `DuplicateNameDialog.tsx`, `MessageBubble.tsx`,
`DocumentsSidebar.tsx`) en vez de adivinar — ninguno de esos 4 archivos fue tocado, solo
usado como referencia de convención. Los focus rings `indigo-500`/`blue-500` en
`SourceTypeSelector.tsx`, `ProjectSelector.tsx` y `SourceConfigFields.tsx` NO se tocaron —
no están en el patrón `bg-white|border-gray-*|text-gray-*|bg-gray-*|hover:bg-gray-*` de este
parche (fuera de alcance, evita scope creep).

## Registro de bajas — tokens transicionales (borrador, formalización en Fase 9 / tarea 9.4)

Implementados como alias `var()` en `app/globals.css` (nunca tripleta duplicada), confirmados
con consumidores vivos reales por `token-ledger.test.ts`:

| Token | Alias target | Consumidores vivos confirmados (file:line) | Baja prevista |
|---|---|---|---|
| `--nav` / `--nav-foreground` | `--card` / `--card-foreground` | `components/organisms/ChatPanel.tsx:125,149` | **Lote #4/#5 (pendiente)**: `app/(app)/layout.tsx` YA NO consume `--nav*` desde este lote — la Fase 6 reescribió el layout con `AppTopBar`/`AppSidebar`, ambos token-driven vía `bg-card`/`border-border`, no vía `--nav*`. El único consumidor vivo restante es `ChatPanel.tsx`. La baja formal (tarea 9.4) debe reflejar esta reducción de 2 a 1 consumidor |
| `--cta` / `--cta-foreground` / `--cta-hover` | `--primary` / `--primary-foreground` / (derivado, no alias) | `app/(auth)/login/page.tsx:102`, `components/organisms/ChatComposer.tsx:74-75`, `components/organisms/CreateSourceForm.tsx:731`, `components/molecules/DuplicateNameDialog.tsx:193` | Cuando migren `ChatComposer.tsx`, `CreateSourceForm.tsx`, `login/page.tsx` — sin cambios este lote |
| `--danger` / `--danger-foreground` | `--destructive` / `--destructive-foreground` | `components/atoms/ConfidenceBadge.tsx:85`, `components/molecules/DeleteConfirmDialog.tsx:146,165`, `components/molecules/DuplicateNameDialog.tsx:161`, `components/molecules/SourceConfigFields.tsx:217`, `components/molecules/SourceList.tsx:61,247,278`, `components/organisms/CreateSourceForm.tsx:706,710`, `components/organisms/DocumentsSidebar.tsx:65,238,241`, `components/organisms/SourcesPanel.tsx:145` | Cuando sus consumidores adopten `destructive` — sin cambios este lote |

Esta tabla NO reemplaza la tarea 9.4 (que la formaliza dentro de
`specs/frontend-design-system/spec.md`); se registra acá para que un lote futuro con
contexto fresco no tenga que re-derivar los file:line desde cero. `token-ledger.test.ts`
(Fase 1, ya en verde) es el gate ejecutable real — esta tabla es documentación de apoyo.

## Desviaciones respecto del design

1. **On Primary / Primary real es 4.93:1, no 5.13:1** — `design.md` (Decisión 1) calcula
   5.13:1 a partir de los hex exactos (`#afe9ef` / `#11646c`). Pero su propia tabla exige
   volcar esos valores como HSL de números enteros (`186 67% 81%` / `185 73% 25%`) porque
   Tailwind envuelve `hsl(var(--x))`. Ese redondeo de grados/porcentaje enteros hace que el
   color renderizado real tenga un contraste de **4.93:1**, no 5.13:1 — verificado con el
   mismo algoritmo WCAG aplicado a ambos espacios de color (hex exacto vs. HSL redondeado)
   en `token-contrast.test.ts`. Sigue cumpliendo el requirement normativo real
   (`m3-dark-root-tokens`: "cada par on-color MUST cumplir ≥4.5:1") con margen. No se
   inventó precisión decimal adicional no especificada por `design.md` — se usó su tabla
   HSL literal, y se ajustó el test para verificar el piso normativo (≥4.5:1) en vez de
   re-derivar la cifra 5.13 que la CSS variable efectivamente entregada no puede alcanzar.
   **No bloqueante**, pero el orquestador/diseño debería saberlo si en algún momento se
   decide perseguir la cifra exacta de Figma (requeriría HSL con decimales, ej.
   `185.5 73.5% 24.9%`, lo cual iría contra el estilo entero de la tabla existente). (lote 1)
2. **Task 1.1 tenía una laguna**: el test `test_elevation_1_utility_combines_both_shadow_layers`
   listado en la tarea no se había escrito en la primera pasada, y ya había implementado
   `boxShadow['m3-1']` en 1.5. Se corrigió antes de cerrar el lote: se revirtió
   temporalmente el `boxShadow` de `tailwind.config.ts`, se escribió el test, se confirmó
   RED, y se restauró la implementación. Evidencia en la tabla TDD arriba. (lote 1)
3. **El regex de `no-hardcoded-colors.test.ts` (3.1) incluye `text-white`, que el requirement
   `no-hardcoded-color-literals` del spec NO nombra** — la tarea 3.1 en `tasks.md` pide
   explícitamente "un allowlist explícito y comentado para `AppNav.tsx:53,54` (`text-white`)"
   y la tarea 6.7 dice "quitando el allowlist temporal de 3.1 (queda vacío)" cuando se
   eliminen esas líneas en la Fase 6. Un allowlist solo tiene sentido si el patrón escaneado
   puede matchear esas líneas — así que el test escanea TODO el árbol `.tsx` del proyecto
   (no solo los 8 archivos) con un patrón que incluye `text-white`, y permite exactamente
   `AppNav.tsx:53,54` de forma temporal. Verificado por grep dedicado: `text-white` no
   aparece en ningún otro archivo `.tsx` del proyecto hoy, así que el allowlist es exacto y
   cerrado. Esto es MÁS estricto que el spec `no-hardcoded-color-literals` (que solo exige
   los 8 archivos/5 patrones), no más laxo — ningún riesgo de regresión. **No bloqueante**,
   documentado por transparencia porque el regex real implementado es un superconjunto del
   que el spec describe literalmente. (lote 2, **resuelto en lote 3** — el allowlist quedó
   vacío en la tarea 6.7, tal como esta desviación anticipaba)
4. **Bug propio detectado en el lote 2, corregido en este lote (Task A)**: mi primer borrador
   de los tests de `canDoAnywhere` (lote 2) pasaba `roles: {...}` directo como claim del JWT
   (en vez de `roles_json`, el formato real que `authStore.setSession` parsea). Se corrigió
   ANTES de considerar válido el RED del lote 2. Se señaló entonces que 2 tests preexistentes
   en el mismo archivo tenían el mismo defecto latente pero estaban fuera de alcance de ese
   lote. **Este lote (Task A) los repara** — ver sección dedicada arriba con la mutación de
   prueba que confirma que el segundo test protege un invariante real. (lote 2 → resuelto lote 3)
5. **`tests/unit/AppTopBar.test.tsx` (tarea 6.3) exercita `AppTopBarClient`, no un `AppTopBar`
   puro con props directas** — el nombre del archivo en `tasks.md` coincide con el organism
   `AppTopBar.tsx`, pero el escenario que describe (`GIVEN authStore.claims.roles resuelve a
   analyst`) solo es observable en la capa que lee el store real. `UserIdentityBlock` (6.4)
   ya cubre el render puro `{name, roleLabel}` con props explícitas; duplicar esa cobertura
   en un `AppTopBar.test.tsx` que solo pasara props habría sido redundante y no habría
   probado la derivación real de `roleLabel` desde `authStore`/`projectStore`. Se optó por
   testear `AppTopBarClient` en ese archivo, seleccionado precisamente porque es donde el
   requirement `navbar-replaces-legacy-header` es observable end-to-end, con el mismo patrón
   de store singleton que `AuthGuard.test.tsx`/`useCan.hook.test.tsx` ya establecen en el
   proyecto. **No bloqueante** — la cobertura del comportamiento descrito por el spec es
   completa; la única diferencia es qué símbolo importa el archivo de test. (lote 3)
6. **`key={item.href}` en `AppNav.tsx` cambiado a `key={`${item.href}-${item.label}`}`,
   fuera del RED explícito de la tarea 6.1** — el registro de módulos (`MODULE_REGISTRY`,
   Fase 4) apunta deliberadamente ambos módulos a `/chat` (decisión zanjada 7). Con la clave
   original basada solo en `href`, el primer render real de `AppSidebarClient` contra el
   registro completo habría emitido una React duplicate-key warning en consola (no un fallo
   de test, ya que ningún test montaba el registro completo con `AppNav` hasta este lote).
   Corregido proactivamente al tocar el mismo archivo para la generalización de icon/orientation.
   **No bloqueante**, sin cambio de comportamiento observable — solo estabilidad de
   reconciliación de React. (lote 3)
7. **Runtime harness de WU-6 usa `next build` en vez de `npm run dev` + navegación manual**
   — `tasks.md` especifica "manual: `npm run dev` + navegar autenticado y anónimo" como
   verificación de la Fase 6. Este agente no tiene acceso a un navegador interactivo, así
   que no puede ejecutar esa navegación. Se usó `npm run build` como el proxy más fuerte
   disponible: compila TODAS las rutas, valida los límites Server/Client Component (el
   punto exacto de riesgo de esta fase: `AppLayout` server-component importando client
   components), y habría fallado si quedara algún import roto tras eliminar `AppNavClient`.
   **La navegación manual en un navegador real (autenticado y anónimo) sigue pendiente** —
   señalado explícitamente como verificación previa a merge, no marcado como hecho. (lote 3)

## Riesgos para lotes siguientes

Los riesgos y huecos documentados en `tasks.md` (`HomeClient.tsx` inferido,
`Property 1=Variant2` de `ModuleCard`, valores derivados de error/warning pendientes de
sign-off de diseño, asset del wordmark del sidebar) siguen vigentes sin cambios — ninguno es
responsabilidad de este lote (Fase 5/6).

- **`app/(app)/sources/page.tsx` sin suite unitaria dedicada** — riesgo ya documentado en
  `tasks.md`; sigue sin resolverse (fuera de alcance de este lote).
- ~~**Posible defecto latente en 2 tests preexistentes de `useCan.test.ts`**~~ —
  **RESUELTO en este lote (Task A)**, ver sección dedicada arriba. Confirmado por mutación
  que el chequeo de membresía real de `canDo` es correcto; el defecto vivía solo en el
  fixture del test.
- **`AppSidebarClient.tsx` y `AppTopBarClient.tsx` no tienen suite dedicada** (mismo patrón
  ya aceptado para `AppNavClient` en lotes anteriores) — su lógica es una composición fina
  de piezas ya probadas por separado (`visibleModules`, `AppSidebar`, `getDisplayName`,
  `roleLabel`, `AppTopBar`) y se confirmó por grep/build que compilan y se integran sin
  errores. Riesgo residual: un test dedicado detectaría una regresión de *wiring* (ej. pasar
  `claims` en vez de `activeProjectId` por error) que el build no detecta por tipos
  compatibles. Señalado para que un lote futuro decida si vale la pena agregar cobertura.
- **`/chat` sigue renderizando dos rieles** (el `AppSidebar` del shell + el `DocumentsSidebar`
  in-page) — aceptado y ya documentado en `design.md` Decisión 5 como estado transitorio
  conocido del lote #1 original; **no se "arregló" en este lote** (fuera de alcance, un lote
  futuro es dueño de la reconciliación).
- **Navegación manual de la Fase 6 pendiente** — ver Desviación #7. `npm run build` confirma
  que el shell compila y las rutas se generan; NO confirma que el render visual coincida con
  Figma ni que el flujo de navegación real (clicks, redirects) funcione en un navegador. Se
  recomienda verificación manual antes de mergear este cambio.
- Ninguno de los riesgos anteriores afecta a las Fases 0-4 ya cerradas.

## Contrato de resultado (para el próximo lote)

- `applyState` tras este lote: `ready` — quedan tareas pendientes (Fase 7 en adelante).
- Próxima fase sugerida para el siguiente `sdd-apply`: Fase 7 (WU-7, Inicio —
  `app/(app)/page.tsx`, eliminar `app/page.tsx`, `GreetingHeader`, `ModuleCardList`,
  `ModuleCard`), que depende de la Fase 6 ya cerrada en este lote.
- El shell (sidebar + topbar) ya reemplaza el header navy de 56px en TODA ruta autenticada
  (`/chat`, `/sources`, y cualquier futura ruta bajo `(app)/`) — confirmado por
  `npm run build` generando las 4 rutas dinámicas existentes sin error. `/` sigue sirviendo
  el redirect legacy de `app/page.tsx` (fuera del grupo `(app)`, por lo tanto sin el shell
  nuevo) hasta que la Fase 7 lo elimine y cree `app/(app)/page.tsx` — ESO es exactamente el
  trabajo de la Fase 7, no un defecto de este lote.

## Estado final (lote 4) — riesgos residuales y contrato de cierre

**52/52 tareas de `tasks.md` marcadas `[x]`. Fases 0-9 completas. `applyState`: `all_done`.**

Riesgos que siguen abiertos DELIBERADAMENTE (ninguno es un defecto de este lote, todos
estaban documentados desde `design.md`/lotes previos, o se descubrieron y se registraron
explícitamente en este lote sin promoverlos a hechos):

- **`Property 1=Variant2` de `ModuleCard` (tarea 7.11/7.5) sigue sin verificar en
  Figma** — el orquestador agotó su cupo de llamadas a la herramienta de Figma y no pudo
  leer `1885:21496`. Se implementó como hover/focus (`elevation-1` + énfasis de
  contorno), documentado como asunción explícita en el código
  (`components/atoms/ModuleCard.tsx`) y en el test dedicado. Si resulta ser
  "seleccionada" o "compacta", el componente gana una prop y las tareas 7.5/7.11 se
  re-abren — tal como anticipaba `tasks.md`.
- **Asset del wordmark del sidebar** (pregunta abierta de `design.md`) — sigue
  renderizado como texto (`TEKIIO`), no como el export SVG que Figma podría tener.
  Fuera de alcance de las Fases 7-9.
- **`--destructive`/`--warning` derivados, pendientes de sign-off de diseño** — sin
  cambios, igual que en todos los lotes anteriores.
- **`/chat` sigue renderizando dos rieles** (`AppSidebar` del shell + `DocumentsSidebar`
  in-page) — estado transitorio aceptado en `design.md` Decisión 5, no resuelto por
  ningún lote de este cambio.
- **Navegación manual en un navegador real para verificar fidelidad visual contra
  Figma sigue sin hacerse** — este lote SÍ corrió Playwright contra Chromium real
  (`shell-and-home.spec.ts`), lo que confirma estructura/comportamiento (el shell
  renderiza, las cards navegan, el guard protege `/`), pero un test automatizado no
  puede confirmar que el pixel-fit coincida con el diseño de Figma. Verificación visual
  manual sigue recomendada antes de mergear.
- **Hallazgo nuevo, fuera de alcance, NO reparado**: `app/(app)/chat/page.tsx` nunca
  monta el combobox de selección de proyecto cuando el usuario tiene un solo
  `project_id` — ver "Hallazgo fuera de alcance" arriba. Rompe 4 tests E2E preexistentes
  (`analyst-flow.spec.ts` ×3, `viewer-flow.spec.ts` ×1) que ningún lote de
  `figma-shell-home-migration` había ejecutado hasta ahora. Requiere una decisión de
  producto/ingeniería (¿el componente debería mostrar el combobox igual con 1 proyecto,
  o los tests E2E deberían simular 2+ proyectos?) que está fuera del mandato de este
  cambio.
- **`AppSidebarClient.tsx`/`AppTopBarClient.tsx` sin suite dedicada** — riesgo ya
  señalado en el lote 3, sin cambios.

Ninguno de estos riesgos bloquea el cierre de este cambio: los cuatro gates
autoritativos (typecheck, lint, suite completa, build) están en verde, y el criterio de
aceptación explícito de las Fases 7-9 (root route protegida y sirviendo inicio,
aterrizaje post-login en `/`, smoke E2E propio en verde, auditoría no-dead-CSS sin
tokens huérfanos) está cumplido.

---

## Nota de recuperación — caída del lote 3 (orquestador)

El agente del lote 3 terminó su alcance completo (Task A + Fase 5 + Fase 6) pero murió por
error de API durante el bookkeeping final en Engram. El artefacto en disco quedó completo;
la copia de Engram puede haber quedado degradada.

El orquestador auditó el árbol de trabajo tras la caída y **re-ejecutó la mutación de forma
independiente**, porque una mutación interrumpida a mitad habría dejado el chequeo de
membresía de RBAC roto en el working tree:

| Verificación | Resultado |
|---|---|
| `useCan.ts` — ¿mutante residual? | No. `git diff` da **0 líneas borradas**: el diff es puramente aditivo (`canDoAnywhere`, `useCanAnywhere`). `canDo` intacto. |
| Mutación re-aplicada (se elimina `if (!claims.project_ids.includes(projectId)) return false;`) | `test_use_can_returns_false_when_role_present_but_not_member` → **RED** |
| Implementación restaurada | 15/15 verde en `useCan`; 0 líneas borradas en el diff; sin residuos `.bak` ni `MUTANT` |
| Gates del lote 3 tras la caída | `npm run test` sobre 10 archivos enfocados → **56/56**. `typecheck` limpio. `lint` con **0 errores**. |

Queda probado lo que el arreglo perseguía: antes de cambiar `roles:` por
`roles_json: JSON.stringify(...)`, ese test pasaba aunque se borrara por completo el chequeo
de membresía. Ahora falla. El invariante membership-antes-que-rol (AD-B6-4) está efectivamente
protegido por primera vez.

Estado al reanudar: 35 tareas marcadas, 17 pendientes. Primera fase abierta: **Fase 7**.

---

## Lote 5 — corrective batch sobre hallazgos de `sdd-verify`

`verify-report.md` marcó 1 CRITICAL y 3 WARNING sobre el trabajo ya cerrado en el lote 4.
El orquestador verificó el CRITICAL de forma independiente y encontró que el reporte
**sobre-afirmaba** el alcance: `tests/unit/lib/navigation/modules.test.ts` SÍ invoca
`visibleModules` con `Claims` reales construidos a mano (`makeClaims`, sin JWT, sin
`setSession` — `roles:` es el campo correcto en ese camino porque no pasa por
`authStore`), cubriendo cero memberships, una membresía con `viewer` y muchas
memberships con `analyst`/sin rol reconocido. `viewer` es el rol PRD de menor privilegio
y los cinco roles otorgan READ por igual, así que es el caso vinculante — la ausencia de
un caso literal `org_admin` NO es un hueco de cobertura.

Lo que el reporte SÍ acertó, y que este lote repara:

1. Las verificaciones que el spec de `module-visibility-role-scoped` nombraba
   (`test_all_prd_roles_see_both_batch_one_module_cards` /
   `test_missing_role_renders_zero_module_cards`, ambas en `ModuleCardList.test.tsx`)
   nunca tocan un claim ni un rol — renderizan un array de módulos fijo. El nombre
   afirmaba semántica de rol que el cuerpo del test no ejercita — el mismo patrón que
   Task A/Task C ya repararon dos veces en este cambio.
2. `components/organisms/HomeClient.tsx` (el único punto de integración real
   `claims -> visibleModules -> ModuleCardList`) no tenía ningún test dedicado.

### Task D — nombres honestos en `ModuleCardList.test.tsx`

`ModuleCardList` es un componente presentacional puro (recibe `modules` como prop); sus
dos tests SIGUEN siendo legítimos como tests de rendering puro — el defecto era
exclusivamente el nombre, que reclamaba semántica de rol que el archivo mismo advierte en
su propio encabezado que no cubre ("Module-visibility filtering... is HomeClient's job").

- [x] `test_all_prd_roles_see_both_batch_one_module_cards` → renombrado a
      `"renders a link card for each module in the given list"`.
- [x] `test_missing_role_renders_zero_module_cards` → renombrado a
      `"renders zero link cards when given an empty modules array"`.
- [x] Encabezado del archivo actualizado: ya no cita `module-visibility-role-scoped`
      como el requirement que este archivo verifica; documenta explícitamente que la
      cobertura de rol vive en `modules.test.ts` y en el nuevo `HomeClient.test.tsx`.

Sin cambio de comportamiento — ambos tests renombrados afirman exactamente lo mismo que
antes, solo con nombres que no mienten sobre qué cubren.

### Task E — `tests/unit/components/HomeClient.test.tsx` (integración real, nuevo archivo)

Cierra el hueco de integración: `HomeClient.tsx` cablea
`useAuth().claims -> visibleModules(MODULE_REGISTRY, claims) -> ModuleCardList`, y hasta
este lote nada lo ejercitaba con una sesión real.

- [x] Sesión construida vía `authStore.setSession(jwt)` (mismo patrón que
      `tests/unit/app/home-page.test.tsx`), con un JWT que lleva
      `roles_json: JSON.stringify({...})` — NUNCA un objeto `roles` suelto.
      `authStore.setSession` SOLO lee `decoded.roles_json` (`stores/authStore.ts` línea
      ~132); un `roles: {...}` bare habría dejado `claims.roles = {}` en silencio y
      vuelto el test vacuo — exactamente el defecto que Task A (`useCan.test.ts`) y
      Task C (`tests/e2e/helpers/auth.ts`) ya repararon dos veces en este cambio.
- [x] `"renders both module cards for an authenticated session with a recognized role"`
      — `project_ids: ["p-1"]`, `roles_json: JSON.stringify({ "p-1": "analyst" })` →
      ambas cards renderizan.
- [x] `"renders zero module cards when the session has memberships but no recognized
      role"` — `project_ids: ["p-1", "p-2"]`, `roles_json: JSON.stringify({})` → cero
      cards (fail-closed).
- [x] `HomeClient.tsx` **NO se modificó** — ambos tests pasaron en verde en la primera
      corrida contra la implementación existente, sin ajuste. No es un defecto nuevo, es
      cobertura que faltaba sobre una integración ya correcta.

**Mutación de prueba (obligatoria, "a test whose failure you have not witnessed is not
yet a test")**: se modificó temporalmente `lib/navigation/modules.ts::visibleModules`
para retornar el registro completo sin filtrar (`return registry;` antes del `filter`
real, código muerto pero ejecutado primero). Resultado:

- `"renders zero module cards when the session has memberships but no recognized role"`
  → **RED** por la razón correcta: `AssertionError: expected [...] to have a length of
  +0 but got 2` (las 2 cards del registro completo aparecen sin filtrar).
- `"renders both module cards..."` → siguió en verde (trivialmente correcto: el registro
  completo también son ambas cards; no depende del filtro).
- Implementación restaurada de forma inmediata y verbatim; `git diff -- lib/navigation/modules.ts`
  confirmó **0 líneas de diferencia** — ningún residuo de la mutación quedó en el árbol.
- Re-confirmado GREEN tras restaurar: `npm run test -- HomeClient modules.test.ts` →
  **4/4 passed** (2 archivos).

**Conclusión: NO hay ningún defecto real en `HomeClient.tsx` ni en `visibleModules`** —
el filtro por rol funciona correctamente; el hueco vivía enteramente en la ausencia de
un test de integración, ahora cerrado.

### Task F — `specs/frontend-home/spec.md`: re-apuntado de `module-visibility-role-scoped`

Ambos escenarios de este requirement ahora nombran las verificaciones que realmente
ejercitan rol:

- Escenario "viewer y org_admin ven las mismas dos cards" →
  `test_visible_modules_filters_by_can_do_anywhere_for_zero_one_and_many_memberships`
  (`modules.test.ts`) + `"renders both module cards for an authenticated session with a
  recognized role"` (`HomeClient.test.tsx`), con nota explícita de que
  `ModuleCardList.test.tsx` NO verifica este escenario.
- Escenario "un rol ausente no ve ninguna card" → misma prueba de `modules.test.ts`
  (caso de memberships múltiples sin rol reconocido) + `"renders zero module cards when
  the session has memberships but no recognized role"` (`HomeClient.test.tsx`).

No se tocó la prosa GIVEN/WHEN/THEN de ningún escenario — solo el campo
`_Verificacion vitest:_`. `modules.test.ts` NO se modificó (el orquestador confirmó que
usar `roles:` ahí es correcto, no el defecto `roles_json` — ese archivo construye
`Claims` a mano, sin pasar por `authStore.setSession`).

### Task G — 3 WARNING de `verify-report.md`

- [x] `app/globals.css:13` — el comentario de cabecera decía "5.13:1, the tightest pair"
      sin la salvedad "shipped", contradiciendo el comentario detallado de las líneas
      ~44-51 (que sí documenta 4.92:1 shipped). Corregido a "4.92:1 shipped, the tightest
      pair — 5.13:1 in exact hex, see note below", consistente con `design.md` y con el
      resto del propio archivo.
- [x] `tests/unit/token-contrast.test.ts` (línea ~131) — el comentario decía "~4.93:1"
      donde `globals.css`/`design.md` dicen 4.92:1. Corregido a "4.92:1 (4.924
      unrounded)" — mismo valor computado, ahora consistente en los tres documentos. El
      assert real de este test sigue siendo el piso normativo `>= 4.5:1`; ningún test
      cambió su comportamiento.
- [x] `specs/frontend-auth/spec.md` — el tercer escenario citaba
      `test_handle_callback_calls_set_session_with_access_token`; el test real
      (preexistente en `dev`, sin tocar por ningún lote de este cambio, `tasks.md` 8.1
      lo excluyó explícitamente) es `test_handle_callback_calls_set_session_with_id_token`,
      y la implementación llama `setSession(user.id_token)` a propósito (comentario en
      `lib/auth/oidc.ts` explica por qué: el backend valida `aud` + custom claims que
      solo trae el ID token de Cognito). Se corrigió la prosa GIVEN (`id_token` en vez de
      `access_token`) y el nombre de verificación citado, sin tocar el test ni el
      requirement base — la deriva es preexistente a este cambio, pero como este delta
      reescribe la prosa completa del requirement, se corrigió en vez de perpetuarla.

### Work Unit Evidence — Lote 5

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- token-contrast tokens ModuleCardList HomeClient modules useCan` → **50/50 passed** (7 archivos), corrido tras aplicar las 4 tareas de este lote |
| Runtime harness | Mutación deliberada de `lib/navigation/modules.ts::visibleModules` (Task E, ver arriba) → RED por la razón correcta, restaurado, re-confirmado GREEN. `git diff` confirmó 0 líneas de diferencia neta tras restaurar |
| Frontera de rollback | 1 archivo nuevo (`tests/unit/components/HomeClient.test.tsx`) + 4 archivos modificados (`tests/unit/components/ModuleCardList.test.tsx`, `app/globals.css`, `tests/unit/token-contrast.test.ts`, `specs/frontend-home/spec.md`, `specs/frontend-auth/spec.md`). Cero cambios de producción — `lib/navigation/modules.ts` y `components/organisms/HomeClient.tsx` quedan bit-a-bit idénticos a como estaban al cierre del lote 4 |

### TDD Cycle Evidence — Lote 5

| Tarea | RED | GREEN | REFACTOR |
|---|---|---|---|
| Task D | N/A — no es una implementación nueva, es una corrección de nombre sobre tests ya existentes y ya verdes; se corrió `npm run test -- ModuleCardList` tras el rename para confirmar que los 3 tests del archivo (2 renombrados + el de estado vacío) siguen pasando con el mismo comportamiento | 3/3 verdes tras el rename | Ninguno |
| Task E | Tests escritos y corridos contra `HomeClient.tsx`/`visibleModules` SIN modificar → **2/2 verdes en la primera corrida** (la implementación ya era correcta, no había nada que reparar). Mutación deliberada de `visibleModules` (retorna el registro sin filtrar) → `"renders zero module cards..."` pasó a **RED** (`expected [...] to have a length of +0 but got 2`); `"renders both module cards..."` permaneció en verde (no depende del filtro con el registro completo) | 2/2 verdes tras restaurar `visibleModules` sin cambios (`git diff` confirmó 0 líneas de diferencia neta) | N/A — no era una implementación nueva, era una prueba de que la implementación existente puede fallar por la razón correcta (mismo patrón que Task A/Task C) |
| Task F | — (corrección de documentación, sin ciclo RED/GREEN — el spec no tiene test propio; los tests reales ya estaban en verde antes y después) | `specs/frontend-home/spec.md` actualizado | Ninguno |
| Task G | — (corrección de documentación/comentarios, sin ciclo RED/GREEN — ningún test cambió su assert, solo comentarios de texto) | `app/globals.css`, `tests/unit/token-contrast.test.ts`, `specs/frontend-auth/spec.md` actualizados | Ninguno |

### Gate final del lote 5 (autoritativo, corrido una sola vez tras las 4 tareas)

Orden exacto pedido por el orquestador, desde `apps/frontend`:

1. `npm run typecheck` → **limpio, 0 errores.**
2. `npm run lint` → **0 errores.** 1 warning preexistente sin relación
   (`app/(app)/chat/page.tsx:50`, `react-hooks/exhaustive-deps`, archivo no tocado por
   ningún lote de este cambio) — idéntico a todos los lotes anteriores.
3. `npm run test` (suite completa, sin filtro) → **62 archivos de test passed, 561
   passed + 2 skipped (563 total), 0 failed.** Mejora exacta sobre la baseline del lote 4
   (61 archivos, 559 passed + 2 skipped): +1 archivo (`HomeClient.test.tsx`) y +2 tests
   pasando, 0 regresiones.
4. `npm run build` (`next build`) → **compiló exitosamente.** 11/11 páginas estáticas
   generadas, sin ningún error nuevo ni de tipo ni de build.

`npm run test:e2e` no se re-corrió en este lote: ninguna de las 4 tareas tocó código de
producción, wiring E2E, ni el mecanismo de `roles_json` que Task C ya reparó en el lote
4 — el hallazgo fuera de alcance de `app/(app)/chat/page.tsx` (4 fallos preexistentes)
sigue exactamente donde estaba, sin relación con este lote.

**Ningún gate se reporta en verde falsamente.** Resultado final: typecheck limpio, lint
limpio (0 errores, mismo warning preexistente), suite unitaria completa 100% verde con 2
tests nuevos, build exitoso.

### Tareas pendientes tras el lote 5

**Ninguna del alcance asignado.** Las 4 tareas correctivas (Task D, E, F, G) están
completas. `tasks.md` sigue en 52/52 — este lote no agrega ni reabre ninguna tarea
numerada de fase; su alcance es exclusivamente la corrección de los hallazgos de
`verify-report.md`.

### Riesgos / notas para el próximo lote

- Los 4 fallos E2E preexistentes de `app/(app)/chat/page.tsx` (fuera de alcance,
  documentados desde el lote 4) siguen sin resolver — este lote no los tocó, tal como
  indicó el orquestador explícitamente.
- Ningún riesgo nuevo introducido. Todos los riesgos residuales documentados al cierre
  del lote 4 (`Property 1=Variant2` sin verificar en Figma, asset del wordmark, tokens
  `--destructive`/`--warning` pendientes de sign-off, navegación manual pendiente) siguen
  vigentes sin cambios — ninguno es responsabilidad de este lote correctivo.

## Lote 6 — transacción de corrección del review 4R (C1, C2, C3, T1, T2, T3)

**Alcance**: exactamente los 3 CRITICAL y los 3 WARNING de integridad de tests
corroborados por dos lentes ciegos. Nada cosmético, nada fuera de esta lista. `tasks.md`
sigue en 52/52 `[x]` — este lote no reabre ninguna fase numerada.

Modo: **Strict TDD.** Runner: `npm run test` (Vitest) desde `apps/frontend`. Para cada
hallazgo: test que puede fallar (RED por la razón correcta) → fix → GREEN; donde el
prompt nombró una mutación explícita, se aplicó, se registró RED, se restauró y se
re-confirmó GREEN.

### C1 — Item de nav activo ilegible (CRITICAL)

**Causa raíz**: `AppNav.tsx` activo usaba `bg-accent/20 text-accent-foreground`. El
riel del sidebar es `bg-card` (`#1e1f20`). Compuesto: `accent` (`#9fcbf2`) al 20% sobre
`card` da `rgb(56,65,74)`; contra `accent-foreground` (`#09293b`) eso es **1.48:1** —
verificado exactamente por el nuevo test, no solo por el cálculo manual del hallazgo.

**Fix**: `components/molecules/AppNav.tsx` — el texto activo pasa a `text-foreground`
(`#dee3e6`), un token ya existente en el propio archivo (usado en el estado `hover`),
sin literal nuevo. Contra el mismo fondo compuesto da **~8.09:1**.

**Gate nuevo (el entregable real, no solo el cambio de color)**: `tests/unit/token-contrast.test.ts`
ganó un segundo `describe`. En vez de hardcodear qué token verificar, el test **lee el
código fuente real** de `AppNav.tsx`/`AppSidebar.tsx` con regex (extrae el token
`bg-<x>/<alpha>` y el token `text-<y>` del ternario `isActive` real, y confirma que
`AppSidebar.tsx` sigue pintando con `bg-card`), compone `<x>` sobre `card` al alpha
extraído, y exige `>=4.5:1` contra `<y>`. Esto acopla el test al código real: si alguien
revierte a `text-accent-foreground`, el test vuelve a fallar solo, sin que nadie tenga
que actualizar manualmente qué par verificar.

**Evidencia RED→GREEN** (sin mutación nombrada — el propio código sin corregir fue la
prueba): test escrito y corrido contra `AppNav.tsx` SIN modificar →
`test_appnav_active_state_composited_pair_meets_contrast_ratio` **RED**
(`expected 1.4798473260240719 to be greater than or equal to 4.5`, coincide exacto con
el cálculo manual del hallazgo). Tras el fix → **GREEN** (13/13 en `token-contrast.test.ts`).

### C2 — `/sources` sin links entrantes (CRITICAL) + corrección de `design.md:163`

**Causa raíz**: el eliminado `AppNavClient.tsx` tenía la única entrada incondicional
`{ href: "/sources", label: "Fuentes" }`. `MODULE_REGISTRY` tiene 2 entradas, ambas a
`/chat` — `/sources` quedó huérfana. "Gestión de fuentes" es un módulo de un batch
posterior, así que NO se agregó como card falsa de inicio.

**Fix**: `components/organisms/AppSidebarClient.tsx` agrega `SOURCES_NAV_ITEM` (`href:
"/sources"`, `label: "Fuentes"`, icono `Database` de `lucide-react`, ya dependencia
existente — cero paquetes nuevos) de forma **incondicional**, después de los items de
módulo filtrados por rol — preserva exactamente la afordancia previa (sin gatear por
`visibleModules`, porque `app/(app)/sources/page.tsx` ya scopea acceso vía
`claims.project_ids` internamente, no por rol de módulo).

**`design.md:163` corregido**: la fila de la tabla de Decisión 3 afirmaba "No queda
ningún huérfano" — falso, según probó el propio hallazgo. Corregida con nota explícita
de la corrección 4R.

**Test nuevo**: `tests/unit/components/AppSidebarClient.test.tsx` (archivo nuevo, 4
tests) — falla si ninguna ruta del shell apunta a `/sources` (`test_sidebar_renders_sources_link_for_recognized_role`,
`test_sidebar_renders_sources_link_even_without_a_recognized_role`).

**Evidencia RED→GREEN**: los 4 tests corridos contra `AppSidebarClient.tsx` SIN
modificar → **3/4 RED** (los 2 tests de `/sources` + el de "ambos módulos + Fuentes",
por la razón correcta: `Unable to find an accessible element ... name /Fuentes/i`); el
4to (fail-closed por rol) ya pasaba porque el filtrado por rol ya era correcto. Tras el
fix → **4/4 GREEN**.

### C3 — Sesión sin rol es un callejón silencioso (CRITICAL)

**Causa raíz confirmada por lectura de código**: `roles_json` NO está en
`requiredFields` de `stores/authStore.ts::setSession`, y el `catch` de su parseo no
emitía ningún `console.*`. Una sesión sin rol reconocido rendía: saludo diciendo "Elegí
un módulo para empezar", `ModuleCardList` retornando `null`, sidebar sin módulos — cero
señal, logout como única acción visible.

**Fix — degradación explícita, no el fail-closed (que es correcto y no se tocó)**:

- `components/molecules/ModuleCardList.tsx`: `modules.length === 0` ya no retorna
  `null` — renderiza un bloque `role="status"` con mensaje explícito ("No hay módulos
  disponibles para tu cuenta todavía...").
- `components/molecules/GreetingHeader.tsx`: nuevo prop opcional `hasModules` (default
  `true`, preserva el copy original en cada caller/test preexistente). En `false`,
  reemplaza "Elegí un módulo para empezar" por un mensaje explícito de cuenta sin
  módulos asignados.
- `components/organisms/HomeClient.tsx`: pasa `hasModules={modules.length > 0}`.
- **Copy pendiente de revisión de producto/diseño** — texto funcional neutral, marcado
  explícitamente como tal en los comentarios de ambos componentes, tal como pidió el
  prompt.
- `stores/authStore.ts::setSession`: el `catch` del parseo de `roles_json` y la rama
  "parseó pero no es un objeto" ahora emiten `console.warn` (consistente con el
  `console.error` ya existente de `rehydrateFromSessionStorage`), sin cambiar el
  resultado fail-closed (`roles={}`). Deliberadamente NO se agregó warning para
  `roles_json` ausente (`undefined`) — ese es el estado normal de ~15 archivos de test
  no relacionados con RBAC (`AuthGuard.test.tsx`, `oidc.test.ts`, `useAuth.test.tsx`,
  `client.test.ts`, entre otros); el hallazgo pide una señal sobre "el fallo de parseo
  silenciado", no sobre la ausencia del claim. Cero SDK de telemetría (no existe en el
  proyecto, no se agregó).

**Tests nuevos/extendidos**: `ModuleCardList.test.tsx` (+1), `GreetingHeader.test.tsx`
(+2), `HomeClient.test.tsx` (+1, integración real vía `authStore.setSession`),
`authStore.test.ts` (+3: JSON malformado con warn, JSON válido no-objeto con warn, JSON
válido SIN warn — control negativo).

**Evidencia RED→GREEN**: los 3 tests de UI corridos contra el código sin modificar →
**3/3 RED** por la razón correcta (`ModuleCardList`: `Unable to find role "status"`;
`GreetingHeader`/`HomeClient`: el CTA "Elegí un módulo para empezar" seguía presente).
Los 2 tests de `authStore.test.ts` sobre el warning → **2/2 RED**
(`expected "warn" to be called with arguments... Number of calls: 0`). Tras los fixes →
**GREEN en los 6**; el 7mo test (control negativo, JSON válido no debe advertir) pasó
desde el inicio, como se esperaba. Confirmado sin regresión: `tests/unit/lib/auth/` +
`tests/unit/lib/api/client.test.ts` completos → **75/75 passed**.

### T1 — `home-page.test.tsx` no observaba el redirect que dice probar (WARNING, integridad de test)

**Mutación nombrada, aplicada tal cual el prompt**: se comentó
`router.replace("/login")` en `AuthGuard.tsx:36`. Corrida contra el test ORIGINAL (mock
`useRouter: () => ({ replace: vi.fn(), push: vi.fn() })`, un spy fresco por render) →
**el test siguió en VERDE** (2/2 passed) — confirma exactamente el defecto descrito: las
3 aserciones solo comprobaban que nada renderizara, garantizado por `AuthGuard.tsx:64`
(`return null`) sea cual sea el estado del redirect.

**Fix**: `tests/unit/app/home-page.test.tsx` — `mockReplace` hoisted (mismo patrón que
`tests/unit/lib/auth/AuthGuard.test.tsx`), `vi.useFakeTimers()` +
`await act(vi.runAllTimers())` para vaciar el `setTimeout(0)` de `AuthGuard`, y nueva
aserción `expect(mockReplace).toHaveBeenCalledWith("/login")`.

**Evidencia**: restaurado `AuthGuard.tsx` → test corregido **GREEN** (2/2). Mutación
re-aplicada sobre el test YA corregido → **RED**
(`expected "vi.fn()" to be called with arguments: ['/login']. Number of calls: 0`).
`AuthGuard.tsx` restaurado a su estado original (verificado por `git diff` — 0 líneas de
diferencia neta) → **GREEN** de nuevo (confirmado junto con `AuthGuard.test.tsx`: 5/5).

### T2 — Filtrado de rol del sidebar sin test fail-closed (WARNING, integridad de test)

Cubierto por el mismo archivo nuevo de C2 (`AppSidebarClient.test.tsx`), test
`test_sidebar_module_links_fail_closed_for_unrecognized_role`.

**Mutación nombrada, aplicada tal cual el prompt**: `visibleModules(MODULE_REGISTRY,
claims).map(...)` → `MODULE_REGISTRY.map(...)` en `AppSidebarClient.tsx`. Corrida →
**RED** (`expect(...).not.toBeInTheDocument()` falló: "Agente de Soporte" apareció con
una sesión sin rol reconocido). Restaurado el filtrado correcto (verificado por `git
diff` — 0 líneas de diferencia neta) → **GREEN** (4/4).

### T3 — El guardia de literales no guardaba lo que su título afirma (WARNING, integridad de test)

**Causa raíz confirmada por grep de todo el repo**: el regex original solo cubría
gray/white. `focus:border-indigo-500`/`focus:ring-indigo-500` (`SourceTypeSelector.tsx:66`,
`SourceConfigFields.tsx:90,195`) y `focus:ring-blue-500` (`ProjectSelector.tsx:43`)
pasaban sin ser detectados. `TARGET_FILES` estaba declarado y nunca referenciado (el
propio test ya escaneaba TODO el repo, no solo esos 8 archivos). El segundo test
comparaba `ALLOWLIST` (`{}`, declarado 11 líneas arriba) contra `[]` — no afirmaba nada
sobre el código real.

**Fix**:
- Regex ampliado con `TOKEN_BACKED_PALETTE_FAMILIES = ["indigo", "blue"]` — exactamente
  las 2 familias que el review encontró sin proteger, ambas con equivalente directo de
  token (`--ring`). **Límite deliberado, documentado en el propio archivo**: `red`/`green`
  también aparecen como literales en el repo (`login/page.tsx`, `ChatPanel.tsx`,
  `CreateSourceForm.tsx` — banners de error/éxito preexistentes, no relacionados con los
  2 hallazgos corroborados) — ampliar a la paleta completa de Tailwind es un no-objetivo
  deliberado de esta corrección ("nada más", no relitigar).
- Los 4 literales reemplazados por `focus:border-ring`/`focus:ring-ring` — el mismo
  patrón que ya usan `components/ui/text-field.tsx` y `CreateSourceForm.tsx:651`.
- `TARGET_FILES` eliminado (muerto, nunca referenciado).
- Segundo test reescrito: `test_allowlist_entries_stay_accurate` ahora recorre cada
  entrada de `ALLOWLIST` y confirma que la línea señalada TODAVÍA contiene el literal
  que excusa (detecta entradas obsoletas) — significativo incluso con `ALLOWLIST` vacío.

**Evidencia RED→GREEN**: regex ampliado corrido contra los 3 archivos SIN modificar →
**RED** (`test_no_hardcoded_color_literals_remain` listó exactamente los 4 offenders:
`SourceTypeSelector.tsx:66`, `ProjectSelector.tsx:43`, `SourceConfigFields.tsx:90`,
`SourceConfigFields.tsx:195`). Tras reemplazar los 4 literales → **GREEN** (2/2 en
`no-hardcoded-colors.test.ts`; 20/20 junto con los tests de componente de los 3
archivos).

### Work Unit Evidence — Lote 6

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | Por hallazgo: `token-contrast.test.ts` (13/13), `AppSidebarClient.test.tsx` + `AppSidebar.test.tsx` + `modules.test.ts` (8/8), `ModuleCardList`/`GreetingHeader`/`HomeClient`/`home-page` (14/14), `authStore.test.ts` (26/26), `home-page.test.tsx` + `AuthGuard.test.tsx` (5/5), `no-hardcoded-colors.test.ts` + tests de componente (20/20). Suite completa final: **63 archivos, 573 passed + 2 skipped (575), 0 failed** |
| Runtime harness | 3 mutaciones nombradas aplicadas y revertidas con evidencia de `git diff` (0 diferencia neta): `AuthGuard.tsx:36` (T1), `AppSidebarClient.tsx` filtrado (T2). C1/C3/T3 no tenían mutación nombrada — el propio código sin corregir sirvió de RED, confirmado exacto contra los números del hallazgo (1.48:1, cero warnings, 4 offenders). `npm run build` (`next build`) como proxy de runtime harness — 11/11 páginas, sin error de tipo ni de build |
| Frontera de rollback | 11 archivos de producción modificados (`AppNav.tsx`, `AppSidebarClient.tsx`, `ModuleCardList.tsx`, `GreetingHeader.tsx`, `HomeClient.tsx`, `stores/authStore.ts`, `SourceTypeSelector.tsx`, `SourceConfigFields.tsx`, `ProjectSelector.tsx`) + 1 archivo de diseño (`design.md`) + 7 archivos de test modificados + 1 archivo de test nuevo (`AppSidebarClient.test.tsx`). Cada hallazgo es reversible de forma independiente sin afectar a los demás — ningún archivo se comparte entre más de 2 hallazgos salvo `AppSidebarClient.tsx` (C2+T2, la misma pieza de código) |

### TDD Cycle Evidence — Lote 6

| Hallazgo | RED | GREEN | REFACTOR |
|---|---|---|---|
| C1 | `token-contrast.test.ts` (nuevo describe) corrido contra `AppNav.tsx` sin modificar → RED exacto (1.4798473260240719 < 4.5) | 13/13 verdes tras cambiar `text-accent-foreground` → `text-foreground` | Ninguno |
| C2 | `AppSidebarClient.test.tsx` (archivo nuevo) corrido contra `AppSidebarClient.tsx` sin modificar → 3/4 RED (sin link a `/sources`) | 4/4 verdes tras agregar `SOURCES_NAV_ITEM` incondicional | Ninguno |
| C3 | `ModuleCardList`/`GreetingHeader`/`HomeClient` (nuevos tests) → 3/3 RED; `authStore.test.ts` (2 nuevos) → 2/2 RED (`console.warn` nunca llamado) | 6/6 verdes tras el empty state + los `console.warn` en `authStore.ts` | Ninguno |
| T1 | Mutación nombrada (`router.replace` comentado) corrida contra el test ORIGINAL → permaneció VERDE (defecto confirmado). Test reescrito, mutación reaplicada → RED | GREEN tras restaurar `AuthGuard.tsx` (0 diff neto) | Ninguno |
| T2 | Mutación nombrada (`MODULE_REGISTRY.map` sin filtrar) corrida contra `AppSidebarClient.test.tsx` ya con el fix de C2 → RED (`Agente de Soporte` visible sin rol) | GREEN tras restaurar `visibleModules(...)` (0 diff neto) | Ninguno |
| T3 | Regex ampliado corrido contra los 3 archivos sin modificar → RED (4 offenders exactos) | 2/2 verdes tras reemplazar los 4 literales por `border-ring`/`ring-ring` | Ninguno — sustitución mecánica de clase |

### Gate final del lote 6 (autoritativo, corrido en orden, una sola vez)

Desde `apps/frontend`:

1. `npm run typecheck` → **limpio, 0 errores.** (se corrigió en el camino un TS2802 —
   `matchAll` + spread en el nuevo test de `token-contrast.test.ts` requiere
   `downlevelIteration`/target ES2015+, no habilitado en este `tsconfig.json`; resuelto
   con un loop manual de `RegExp.exec`, sin cambiar la lógica del test).
2. `npm run lint` → **0 errores.** 1 warning preexistente sin relación
   (`app/(app)/chat/page.tsx:50`, `react-hooks/exhaustive-deps`, archivo con diff cero
   contra `dev`) — idéntico a todos los lotes anteriores.
3. `npm run test` (suite completa, sin filtro) → **63 archivos de test passed, 573
   passed + 2 skipped (575 total), 0 failed.** +1 archivo (`AppSidebarClient.test.tsx`)
   y +12 tests sobre la baseline del lote 5 (561 → 573), 0 regresiones.
4. `npm run build` (`next build`) → **compiló exitosamente.** 11/11 páginas estáticas
   generadas, sin ningún error nuevo ni de tipo ni de build.

**Ningún gate se reporta en verde falsamente.**

### Tareas pendientes tras el lote 6

**Ninguna del alcance asignado.** Los 3 CRITICAL y los 3 WARNING de la transacción de
corrección 4R están resueltos con evidencia RED→GREEN (y mutación donde el prompt la
nombró explícitamente). `tasks.md` sigue en 52/52 — este lote no reabre ninguna tarea
numerada de fase.

### Riesgos / notas para el próximo lote (lote 6)

- El copy de los dos mensajes de estado vacío (`ModuleCardList.tsx`, `GreetingHeader.tsx`)
  es funcional/neutral, explícitamente pendiente de revisión de diseño/producto — no es
  copy final aprobado.
- `red`/`green` como literales de Tailwind siguen presentes en `login/page.tsx`,
  `ChatPanel.tsx`, `CreateSourceForm.tsx` (banners de error/éxito) — deliberadamente
  fuera del alcance de T3 (ver nota en el propio test). Candidato para un futuro
  hallazgo/lote si alguna vez se decide migrarlos a `--destructive`/`--success`.
- Los hallazgos preexistentes ya documentados en lotes anteriores (4 fallos E2E de
  `app/(app)/chat/page.tsx`, `Property 1=Variant2` sin verificar en Figma, navegación
  manual pendiente) siguen vigentes sin cambios — ninguno es responsabilidad de este
  lote correctivo.
- `lib/auth/roleLabel.ts` tiene un hallazgo separado, explícitamente excluido de esta
  transacción por directiva del prompt ("awaits a product decision") — no tocado.
  **Reparado en el lote 7** (F1) una vez tomada la decisión de producto — ver sección
  "Lote 7" abajo.

## Lote 7 — corrección puntual (2 hallazgos: F1 `roleLabel` project-scoped, F2 `AppNav` doble `aria-current`)

**Alcance**: exactamente F1 y F2. `tasks.md` sigue en 52/52 `[x]` — este lote tampoco
reabre ninguna tarea numerada. Modo: **Strict TDD.** Runner: `npm run test` (Vitest)
desde `apps/frontend`.

### F1 — `roleLabel` debe ser project-scoped (decisión de producto ya tomada)

**Decisión de producto que zanja la ambigüedad**: "Rol: X" es el rol del usuario EN EL
PROYECTO QUE ESTÁ VIENDO ACTUALMENTE, no un atributo de identidad global.

**Defectos bajo esa semántica, confirmados en `lib/auth/roleLabel.ts`**:
1. **Sin chequeo de membresía.** `canDo` (`lib/auth/useCan.ts:56`) chequea
   `claims.project_ids.includes(projectId)` ANTES del rol — un JWT puede traer
   `roles[pid]` de un proyecto del que el usuario no es miembro; el backend deniega eso
   con 403 (AD-B6-4, defensa en profundidad). `roleLabel` se saltaba ese chequeo.
2. **Fallback cross-project con un proyecto activo seleccionado.** Con
   `project_ids: ["p-1"]`, `roles: {"p-1":"qa"}` y `activeProjectId = "p-9"`, la rama de
   membresía única devolvía `"QA"` — un rol de p-9 que el usuario no tiene ahí. Bajo
   semántica project-scoped eso es una mentira; con un proyecto seleccionado y sin rol
   verificado en él, la respuesta correcta es `null`.

**Fix** (`lib/auth/roleLabel.ts`):
- `activeProjectId` seteado → chequeo de membresía primero
  (`claims.project_ids.includes(activeProjectId)`), después lookup de rol para ESE
  proyecto. Si cualquiera de los dos falla → `null`. Nunca cae a otro proyecto.
- `activeProjectId` nulo → se mantiene el fallback de membresía única (necesario:
  `inicio` no tiene proyecto activo por diseño y el frame de Figma igual muestra la
  línea de rol ahí), pero ahora también membership-checked: se computa sobre
  `claims.project_ids.filter(pid => claims.roles[pid])`, no sobre
  `Object.values(claims.roles)` a secas (que contaba roles de proyectos ajenos como si
  fueran membresía).
- Comentario de cabecera del archivo actualizado con la semántica project-scoped
  explícita — la ambigüedad sobrevivía porque el comentario anterior no decía si el
  label era project-scoped o global.

**Test reescrito/extendido** (`tests/unit/lib/auth/roleLabel.test.ts`, 6→8 tests):
- El test que PINEABA el comportamiento incorrecto (línea 50-52 original:
  `project_ids: ["p-1"]`, `roles: {"p-1":"qa"}`, activo `"p-9"`, esperaba `"QA"`) fue
  reescrito para afirmar `null`.
- Test nuevo: rol presente en `roles` para el proyecto activo pero el proyecto activo
  NO está en `project_ids` (no-miembro) → `null` (paridad RBAC exacta con `useCan`).
- Test nuevo: mismo caso de no-miembro pero en la rama SIN proyecto activo (única
  entrada en `roles` pertenece a un proyecto del que no es miembro) → `null`.

**Evidencia RED→GREEN (defecto original)**: los 3 tests nuevos/reescritos corridos
contra el `roleLabel.ts` SIN modificar (revertido temporalmente a HEAD) → **3/3 RED**
por la razón correcta (`"QA"` recibido donde se esperaba `null`; `"Administrador"`
recibido donde se esperaba `null` en los 2 casos de no-miembro). Los 5 tests
preexistentes permanecieron en verde. Tras el fix → **8/8 GREEN**.

**Mutación (obligatoria, tal como pidió el prompt)**: se comentó el chequeo de
membresía agregado (`if (!claims.project_ids.includes(activeProjectId)) return null;`)
en la rama `activeProjectId` seteado. Corrida contra el test de no-miembro → **RED**
(`expected 'Administrador' to be null`, recibido `"Administrador"` — el rol de un
proyecto ajeno se concedía sin chequear membresía). Restaurado el chequeo (verificado
por `git diff --stat`: 36 inserciones/10 eliminaciones netas, sin residuo de la
mutación) → **GREEN de nuevo (8/8)**.

**Regresión verificada**: `AppTopBar.test.tsx` + `UserIdentityBlock.test.tsx` (los
únicos otros consumidores de `roleLabel`, además de `AppTopBarClient.tsx` en
producción) → **5/5 passed**, sin cambios necesarios — sus fixtures ya usaban
`activeProjectId` como miembro real.

### F2 — dos items de nav afirmaban `aria-current="page"` simultáneamente

**Causa raíz**: `AppNav.tsx` calculaba `isActive` por ítem de forma independiente
(`activePath === item.href`) y aplicaba `aria-current={isActive ? "page" : undefined}`
directamente. `MODULE_REGISTRY` (`lib/navigation/modules.ts`) tiene sus 2 entradas
apuntando ambas a `/chat` (decisión zanjada 7) — en `/chat`, el destino de todas las
module cards y del flujo principal, AMBOS renglones del sidebar terminaban con
`aria-current="page"`. Eso es ARIA inválido: `aria-current="page"` identifica LA página
actual, no un conjunto.

**Fix** (`components/molecules/AppNav.tsx`): se computa `activeMatchCount` (cuántos
items de la lista completa comparten `activePath`) UNA vez, antes del `.map`.
`aria-current="page"` solo se aplica cuando `isActive && activeMatchCount === 1`; con
match ambiguo (0 o >1), NINGÚN item lo lleva — no se elige el primero arbitrariamente
(eso mentiría sobre en qué módulo está el usuario). El estilo visual "activo"
(`bg-accent/20 text-foreground font-semibold`) se mantiene independiente y sigue
resaltando TODOS los items que matchean, para no perder la afordancia de pestaña activa
mientras la ambigüedad exista — decisión explícita, documentada en el comentario de
cabecera del archivo junto con la nota de que esto se resuelve solo cuando el ruteo
por módulo aterrice y los hrefs diverjan.

**Test reescrito/extendido** (`tests/unit/AppSidebar.test.tsx`): el fixture usaba
hrefs DISTINTOS (`/chat`, `/proyectos`), que contradice `MODULE_REGISTRY` (ambos
`/chat`) — por eso el defecto nunca se detectó a este nivel. Fixture reemplazado por la
forma real del registro (`["/chat","/chat"]`); la aserción original de
`aria-current` (una sí, una no) se quitó de ese test porque ya no aplica bajo el
fixture real, y se agregó un test nuevo dedicado
(`test_sidebar_never_marks_more_than_one_item_current_when_hrefs_collide`) que afirma
CERO elementos con `aria-current="page"` cuando los hrefs colisionan (ninguno de los
dos links individualmente, y `container.querySelectorAll('[aria-current="page"]')`
vacío).

**Evidencia RED→GREEN (mutación = usar el fixture real contra el componente sin
arreglar, tal como pidió el prompt)**: el test nuevo corrido con el fixture productivo
contra `AppNav.tsx` revertido temporalmente a HEAD (sin el fix) → **RED**
(`expected element not to have attribute: aria-current="page"`, recibido
`aria-current="page"` en el primer link) — confirma exactamente que con el fixture
viejo la aserción de exclusividad pasaba trivialmente, y con el fixture real falla
contra el componente sin arreglar. Restaurado el fix → **GREEN** (`AppSidebar` 3/3,
`AppNav` 12/12, `AppSidebarClient` 4/4 — 19/19 en conjunto).

**Regresión verificada**: `token-contrast.test.ts` (que parsea por regex el propio
código fuente de `AppNav.tsx` buscando el ternario `isActive ? "bg-...` para el
hallazgo C1 del lote 6) y `no-hardcoded-colors.test.ts` → **15/15 passed** sin cambios
— el nombre de variable `isActive` y la forma del ternario de className se preservaron
intactos; solo se agregó una variable nueva (`isCurrentPage`) para `aria-current`.

### Work Unit Evidence — Lote 7

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- roleLabel` → 8/8 passed. `npm run test -- AppSidebar AppNav` → 19/19 passed. `npm run test -- AppTopBar UserIdentityBlock` → 5/5 passed (regresión). `npm run test -- token-contrast no-hardcoded-colors` → 15/15 passed (regresión) |
| Runtime harness | N/A — ambos hallazgos son lógica pura (`roleLabel`) o markup declarativo sin store/HTTP (`AppNav`), ya cubiertos por `npm run build` (ver gate final) como proxy de runtime |
| Frontera de rollback | F1: 2 archivos (`lib/auth/roleLabel.ts`, su test). F2: 2 archivos (`components/molecules/AppNav.tsx`, `tests/unit/AppSidebar.test.tsx`). Cada hallazgo revierte de forma independiente sin afectar al otro — no comparten ningún archivo |

### TDD Cycle Evidence — Lote 7

| Hallazgo | RED | GREEN | REFACTOR |
|---|---|---|---|
| F1 | Test reescrito/extendido corrido contra `roleLabel.ts` revertido a HEAD (sin el fix) → 3/3 RED exacto (`"QA"`/`"Administrador"` recibidos donde se esperaba `null`) | 8/8 verdes tras el fix (membership check + fallback membership-checked) | Ninguno |
| F1 (mutación) | Chequeo de membresía comentado en la rama `activeProjectId` → RED en el test de no-miembro (`expected 'Administrador' to be null`) | GREEN tras restaurar (`git diff --stat`: 0 residuo de la mutación) | N/A — evidencia de mutación, no una implementación nueva |
| F2 | Fixture productivo (`["/chat","/chat"]`) corrido contra `AppNav.tsx` revertido a HEAD (sin el fix) → RED exacto (`aria-current="page"` presente donde se esperaba ausente) | 19/19 verdes tras el fix (`activeMatchCount` + `isCurrentPage`) | Ninguno |

### Gate final del lote 7 (autoritativo, corrido en orden, una sola vez)

Desde `apps/frontend`:

1. `npm run typecheck` → **limpio, 0 errores.**
2. `npm run lint` → **0 errores.** 1 warning preexistente sin relación
   (`app/(app)/chat/page.tsx:50`, `react-hooks/exhaustive-deps`, archivo no tocado por
   ningún lote de este cambio) — idéntico a todos los lotes anteriores.
3. `npm run test` (suite completa, sin filtro) → **63 archivos de test passed, 576
   passed + 2 skipped (578 total), 0 failed.** +3 tests sobre la baseline del lote 6
   (573 → 576: +2 netos en `roleLabel.test.ts`, +1 neto en `AppSidebar.test.tsx`), 0
   regresiones, mismo conteo de archivos (63 — ningún archivo nuevo, ambos hallazgos
   viven en archivos ya existentes).
4. `npm run build` (`next build`) → **compiló exitosamente.** 11/11 páginas estáticas
   generadas, sin ningún error nuevo ni de tipo ni de build.

**Ningún gate se reporta en verde falsamente.**

### Tareas pendientes tras el lote 7

**Ninguna del alcance asignado.** F1 y F2 resueltos con evidencia RED→GREEN y mutación
según lo pedido. `tasks.md` sigue en 52/52 — este lote no reabre ninguna tarea numerada
de fase. Cero dependencias npm nuevas. Cero commits (todo en el working tree, tal como
exige el constraint de este lote).

### Riesgos / notas para el próximo lote (lote 7)

- Los hallazgos preexistentes ya documentados en lotes anteriores (4 fallos E2E de
  `app/(app)/chat/page.tsx` no tocado, `Property 1=Variant2` sin verificar en Figma,
  navegación manual pendiente, copy de estados vacíos pendiente de diseño/producto,
  `red`/`green` sin token en 3 archivos) siguen vigentes sin cambios — ninguno es
  responsabilidad de este lote.
- No quedan hallazgos conocidos pendientes de una decisión de producto: F1 era el
  último. Los 16 hallazgos de legibilidad diferidos del review 4R siguen
  explícitamente fuera de alcance (directiva del prompt de este lote).

## Lote 8 — corrección puntual (2 hallazgos encontrados en un navegador real: G1 fondo de controles nativos, G2 destino del auto-login de dev)

**Alcance**: exactamente G1 y G2. `tasks.md` sigue en 52/52 `[x]` — este lote tampoco
reabre ninguna tarea numerada. Modo: **Strict TDD.** Runner: `npm run test` (Vitest)
desde `apps/frontend`. Cero dependencias npm nuevas. Cero commits (todo en el working
tree, tal como exige el constraint de este lote). `app/(app)/chat/page.tsx` no se
tocó (0 diferencia contra el estado previo) — fuera de alcance explícito.

Ambos hallazgos fueron descubiertos corriendo la aplicación en un navegador, no por
ningún test ni lente 4R — el propio prompt de este lote lo señala como el punto: son
exactamente el tipo de defecto que una revisión de código o un test que no ejercita
el runtime real no puede ver.

### G1 — controles de formulario nativos sin fondo temático explícito (una CLASE de defecto)

**Causa raíz confirmada en `ChatComposer.tsx:62-66`**: el `<input>` de la pregunta no
declaraba ningún `bg-*`. Bajo el tema claro anterior el fondo por defecto del user
agent (blanco) coincidía con la página; el flip a M3 dark lo dejó expuesto como una
caja blanca sobre fondo oscuro en `/chat`. Ni `no-hardcoded-colors.test.ts` (busca un
literal INCORRECTO ya escrito) ni `token-contrast.test.ts` (mide el contraste de un
color que algún token declara) pueden detectar una AUSENCIA de declaración — ninguno
de los dos vio nada mal escrito, porque no había nada mal escrito.

**Barrido completo de los 7 archivos de producción con controles nativos** (grep
`<input|<textarea|<select` sobre todo `apps/frontend`, confirmado exhaustivo — cero
archivos adicionales):

| Archivo:línea | Control | Resultado del barrido | Acción |
|---|---|---|---|
| `ChatComposer.tsx:56` (`<input>` pregunta) | text | Sin `bg-*` | **Reparado**: `+ bg-background` |
| `SourceConfigFields.tsx:83` (`Field` interno — `folder_id`/`project_identifier`/`api_url`/`meeting_id`/`video_url`, 5 usos) | text | Sin `bg-*` | **Reparado**: `+ bg-background` |
| `CreateSourceForm.tsx:643` (`<input id="source-name">`) | text | Sin `bg-*` | **Reparado**: `+ bg-background` |
| `SourceTypeSelector.tsx` (`<select>`) | select | Ya tenía `bg-background` (Fase 3 / mapeo literal→token) | Sin cambios — ya resolvía correctamente |
| `ProjectSelector.tsx` (`<select>`) | select | Ya tenía `bg-background` | Sin cambios — ya resolvía correctamente |
| `DocSearchInput.tsx` (`<input>`) | text | Ya tenía `bg-background` | Sin cambios — ya resolvía correctamente |
| `text-field.tsx` (`<input>`, primitivo con adopción diferida) | text | Ya tenía `bg-background` | Sin cambios — ya resolvía correctamente |
| `SourceConfigFields.tsx:189` (`<select id="field-content_type">`, rama `manual`) | select | Ya tenía `bg-background` | Sin cambios — ya resolvía correctamente |
| `SourceConfigFields.tsx:227` (`<input type="file" id="field-file">`, rama `manual`) | file | Sin `bg-*` propio en la etiqueta (solo `file:bg-primary/10`/`hover:file:bg-primary/20`, que pintan el `::file-selector-button`, no la caja del `<input>`) | **No reparado — allowlisted deliberadamente**: `<input type="file">` no tiene relleno de fondo de user-agent en ningún navegador evergreen (se renderiza como botón + texto sobre un fondo transparente, a diferencia de los inputs de tipo texto); muestra lo que sea que haya detrás en el DOM, que en esta app es el `bg-background` de la página varios ancestros arriba — hereda un fondo temático genuinamente, solo que no del padre inmediato |

**Confirmado por `/sources` ya renderizando correctamente antes de este lote**, tal
como anticipaba el prompt: `SourceTypeSelector.tsx` fue de hecho reparado en la Fase 3
(mapeo literal→token, `border-gray-300 bg-white` → `border-input bg-background`), no
en este lote.

**El entregable real: el guard, no solo el fix** —
`tests/unit/native-control-themed-background.test.ts` (archivo nuevo, 2 tests):
escanea estáticamente cada `.tsx` del repo buscando aperturas de `<input>`/
`<textarea>`/`<select>` y falla si alguna no resuelve a un `bg-*` temático explícito
alcanzable desde su propia etiqueta (string plano o llamada `cn(...)` — ambas caen en
el mismo texto de etiqueta capturado, sin necesidad de dos rutas de parseo).
`file:bg-*`/`hover:file:bg-*` se excluye explícitamente del cómputo (pinta el botón
del file input, nunca la caja del elemento).

Detalles de implementación no triviales:
- **Extracción de etiquetas multi-línea sin `matchAll`/`for...of`**: el `tsconfig.json`
  de este proyecto no fija `target` (por lo tanto ES3 por defecto) ni
  `downlevelIteration` — el mismo TS2802 que el lote 6 ya había encontrado con
  `matchAll` en `token-contrast.test.ts`. Se usa un loop manual de `RegExp.exec`, como
  en esa corrección.
- **`onChange={(e) => ...}` no rompe el límite de la etiqueta**: cada control
  controlado de este repo usa una arrow function inline en su handler, que contiene un
  `>` (el de `=>`) ANTES del `>` real de cierre de la etiqueta. Una regex ingenua
  `[\s\S]*?>` se detendría ahí. Se resolvió con la alternancia `(?:=>|[^>])*?>`
  (consume `=>` como token de 2 caracteres antes de intentar terminar en un `>`
  suelto) — deliberadamente SIN lookbehind, para no depender de ninguna garantía de
  compatibilidad TS/target adicional.
- **Falsos positivos de comentarios, encontrados en el primer RED**: la primera
  versión (sin `stripComments`) marcó 4 líneas que NO son código — 2 líneas de JSDoc
  en `SourceTypeSelector.tsx` que dicen literalmente "Renders a `<select>`..."/
  "Controlled `<select>`...", 1 en `SourceConfigFields.tsx` ("...the `content_type`
  `<select>`, sourced from...") y 1 en `CreateSourceForm.tsx` (el comentario RESIL-105
  dice literalmente `<input type="file">`). Se agregó `stripComments()` (blanquea
  `/* ... */` y `// ...` preservando cada salto de línea y offset de caracteres, para
  que los números de línea reportados sigan siendo exactos) ANTES de escanear. Riesgo
  aceptado y documentado en el propio archivo: un `//` dentro de un literal de URL
  (`placeholder="https://openproject.example.com"`) se trata como comentario también,
  pero verificado por grep que ninguna de esas líneas comparte línea física con un
  límite de etiqueta o un `bg-*` real en este repo — inerte para este escaneo.
- **Allowlist significativo, no el patrón vacuo `expect([]).toEqual([])`** que el
  validador de fix-delta ya había señalado en `no-hardcoded-colors.test.ts:117-133`:
  `test_allowlist_entries_stay_accurate` re-parsea la etiqueta real en la línea
  allowlisted y falla si (a) ya no existe ninguna etiqueta ahí, (b) ahora SÍ resuelve a
  un `bg-*` temático (la excepción ya no hace falta), o (c) ya no es un
  `type="file"` (la razón documentada dejó de aplicar).

**Evidencia RED→GREEN**: el test escrito y corrido contra los 3 archivos SIN
modificar → **RED** listando exactamente
`components/organisms/ChatComposer.tsx:56`,
`components/molecules/SourceConfigFields.tsx:83`,
`components/organisms/CreateSourceForm.tsx:643` (cero falsos positivos tras agregar
`stripComments`; antes de esa corrección el RED intermedio había listado 4 líneas de
comentario adicionales, confirmadas espurias por inspección y corregidas antes de
aceptar el RED como válido). Tras los 3 fixes → **GREEN** (2/2 en el archivo nuevo).

**Mutación de prueba (obligatoria), aplicada dos veces**:
1. Se revirtió `bg-background` en `ChatComposer.tsx` (uno de los 3 controles recién
   reparados) → `test_every_native_form_control_resolves_to_an_explicit_themed_background`
   pasó a **RED** exacto (`components/organisms/ChatComposer.tsx:56`, la única línea
   listada). Restaurado (`git diff --stat`: 1 inserción/1 eliminación neta, exactamente
   el fix intencional, sin residuo) → **GREEN** de nuevo.
2. Se cambió `type="file"` → `type="text"` en el input allowlisted de
   `SourceConfigFields.tsx:227` (sin tocar su falta de `bg-*`) →
   `test_allowlist_entries_stay_accurate` pasó a **RED** exacto (`... no longer a
   type="file" input; the excusing reason no longer applies`) — confirma que el
   segundo test SÍ depende del contenido real del archivo, no es una aserción vacua.
   Restaurado (`git diff --stat`: 1/1 neto) → **GREEN** de nuevo.

### G2 — el bypass de auto-login de dev seguía aterrizando en `/chat`

**Causa raíz**: la Fase 8 (WU-8) movió el destino post-login real a `/` en
`lib/auth/oidc.ts::handleCallback` (`push("/")`), pero `app/(auth)/login/page.tsx:62`
(la rama `NEXT_PUBLIC_DEV_AUTOLOGIN`, gateada por env y apagada por defecto) seguía
haciendo `router.replace("/chat")`. Dos caminos de login, dos destinos distintos — y
el bypass de dev es exactamente cómo se ejercita la app localmente sin Keycloak, así
que nunca llegaba al nuevo inicio. Ningún test lo detectó porque ese camino está
gateado por env y apagado por defecto; los 8 tests preexistentes de
`login-page.test.tsx` mockean `devAutoLogin` resuelto en `false` siempre, así que la
rama `if (ok) { router.replace(...) }` nunca se ejecutaba en ningún test existente.

**Fix** (`app/(auth)/login/page.tsx`): `router.replace("/chat")` →
`router.replace("/")`. Comentario de cabecera del archivo actualizado para decir
explícitamente que el bypass aterriza en el mismo destino que el callback real.

**Test nuevo** (`tests/unit/app/login-page.test.tsx`, nuevo describe block): dado que
`DEV_AUTOLOGIN` en esta página es una **const de módulo** evaluada UNA vez al importar
(a diferencia de `lib/auth/oidc.ts::_isDevAutoLogin()`, que relee `process.env` en
cada llamada — la misma asimetría que originó el hallazgo), ejercitar la rama activa
exige `vi.resetModules()` + fijar `NEXT_PUBLIC_DEV_AUTOLOGIN="true"` ANTES de una
reimportación fresca, más volver a tomar y sobrescribir el mock ya reejecutado de
`devAutoLogin` (`vi.mocked(oidc.devAutoLogin).mockResolvedValue(true)`) — los 8 tests
preexistentes que importan la página sin fijar el env var comparten una única
generación de caché de módulos con `DEV_AUTOLOGIN` congelado en `false`, así que no se
ven afectados. `waitFor` (patrón ya establecido en los tests de hooks de
`lib/api/use*.ts` de este mismo repo) espera a que el efecto asíncrono resuelva antes
de aserir sobre el mock de `replace`.

**Evidencia RED→GREEN**: el test corrido contra `login/page.tsx` SIN modificar →
**RED** exacto (`expected "vi.fn()" to be called with arguments: ['/'] ... received:
['/chat']`). Los 11 tests preexistentes del archivo permanecieron en verde durante el
RED (mock reset/env manipulados solo dentro del describe nuevo, en su propio
`afterEach`). Tras el fix → **GREEN** (12/12 en el archivo).

**Mutación de prueba (obligatoria)**: se revirtió `router.replace("/")` a
`router.replace("/chat")` → **RED** idéntico al RED original. Restaurado (`git diff
--stat` sobre `app/(auth)/login/page.tsx`: 5 inserciones/3 eliminaciones netas —
coincide exactamente con el fix intencional, que también actualiza el comentario de
cabecera; sin residuo de la mutación) → **GREEN** de nuevo (12/12).

### Work Unit Evidence — Lote 8

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- login-page oidc native-control-themed-background no-hardcoded-colors ChatComposer SourceConfigFields CreateSourceForm SourceTypeSelector ProjectSelector DocSearchInput text-field` → **148 passed** (11 archivos), 0 fallos |
| Runtime harness | N/A para ambos — G1 es análisis estático puro (lectura de archivo + regex, sin componente montado, tal como el resto de los guards `*-colors`/`*-contrast`/`*-ledger` de este cambio); G2 es lógica de efecto React ejercitada por `@testing-library/react` (`render` + `waitFor`) contra un mock async real de `devAutoLogin`, no un stub síncrono — cubre el camino asíncrono real del `useEffect`. `npm run build` (`next build`) corrido como gate final cubre además la compilación real de ambos archivos de producción tocados |
| Frontera de rollback | G1: 3 archivos de producción (1 línea de `className` cada uno: `ChatComposer.tsx`, `SourceConfigFields.tsx`, `CreateSourceForm.tsx`) + 1 archivo de test nuevo (`native-control-themed-background.test.ts`). G2: 1 archivo de producción (`app/(auth)/login/page.tsx`, 1 línea de código + 1 comentario) + 1 archivo de test extendido (`login-page.test.tsx`). Cada hallazgo revierte de forma independiente sin afectar al otro — no comparten ningún archivo |

### TDD Cycle Evidence — Lote 8

| Hallazgo | RED | GREEN | REFACTOR |
|---|---|---|---|
| G1 | Guard nuevo corrido contra los 3 controles sin modificar → RED exacto (3 offenders); RED intermedio previo (antes de `stripComments`) había listado 4 líneas de comentario espurias, corregidas antes de aceptar el RED | 2/2 verdes tras agregar `bg-background` a los 3 controles | Ninguno — sustitución mecánica de clase en cada uno de los 3 |
| G1 (mutación 1) | `bg-background` revertido en `ChatComposer.tsx` → RED exacto (`ChatComposer.tsx:56`) | GREEN tras restaurar (`git diff --stat`: 1/1 neto) | N/A — evidencia de mutación |
| G1 (mutación 2) | `type="file"` → `type="text"` en el input allowlisted → RED exacto en `test_allowlist_entries_stay_accurate` (razón obsoleta) | GREEN tras restaurar (`git diff --stat`: 1/1 neto) | N/A — evidencia de mutación, prueba que el allowlist no es vacuo |
| G2 | Test nuevo corrido contra `login/page.tsx` sin modificar → RED exacto (`/chat` recibido donde se esperaba `/`) | 12/12 verdes tras el fix | Ninguno |
| G2 (mutación) | `router.replace("/")` revertido a `router.replace("/chat")` → RED idéntico al original | GREEN tras restaurar (`git diff --stat`: 5/3 neto, coincide con el fix + comentario) | N/A — evidencia de mutación |

### Gate final del lote 8 (autoritativo, corrido en orden, una sola vez)

Desde `apps/frontend`:

1. `npm run typecheck` → **limpio, 0 errores.**
2. `npm run lint` → **0 errores.** 1 warning preexistente sin relación
   (`app/(app)/chat/page.tsx:50`, `react-hooks/exhaustive-deps`, archivo no tocado por
   ningún lote de este cambio) — idéntico a todos los lotes anteriores.
3. `npm run test` (suite completa, sin filtro) → **64 archivos de test passed, 579
   passed + 2 skipped (581 total), 0 failed.** +1 archivo (`native-control-themed-background.test.ts`)
   y +3 tests netos sobre la baseline del lote 7 (576 → 579: +2 en el archivo nuevo,
   +1 neto en `login-page.test.tsx`), 0 regresiones.
4. `npm run build` (`next build`) → **compiló exitosamente.** 11/11 páginas estáticas
   generadas, sin ningún error nuevo ni de tipo ni de build.

**Ningún gate se reporta en verde falsamente.**

### Tareas pendientes tras el lote 8

**Ninguna del alcance asignado.** G1 y G2 resueltos con evidencia RED→GREEN y
mutación (doble mutación en G1: el fix y la exactitud del allowlist). `tasks.md`
sigue en 52/52 — este lote no reabre ninguna tarea numerada de fase. Cero
dependencias npm nuevas. Cero commits (todo en el working tree, tal como exige el
constraint de este lote).

### Riesgos / notas para el próximo lote (lote 8)

- Los hallazgos preexistentes ya documentados en lotes anteriores (4 fallos E2E de
  `app/(app)/chat/page.tsx` no tocado, `Property 1=Variant2` sin verificar en Figma,
  navegación manual pendiente, copy de estados vacíos pendiente de diseño/producto,
  `red`/`green` sin token en 3 archivos, las desviaciones de fidelidad visual de
  Figma — centrado, bloque de identidad, layout de cards, asset del wordmark)
  siguen vigentes sin cambios — ninguno es responsabilidad de este lote, y las
  desviaciones de Figma están explícitamente fuera de alcance por directiva del
  prompt de este lote (pendientes de revisión de diseño).
- El nuevo guard `native-control-themed-background.test.ts` es un escaneo textual del
  código fuente JSX, no una verificación de estilo computado sobre el DOM renderizado
  — no puede ver un fondo aplicado solo vía un selector CSS del padre o una CSS
  Module class. Hoy ningún control nativo del repo se estiliza así (confirmado por
  grep antes de escribir el test), documentado en el propio archivo como el límite de
  alcance a vigilar si eso cambia.
- Los 16 hallazgos de legibilidad diferidos del review 4R siguen explícitamente fuera
  de alcance (directiva del prompt de este lote, igual que en el lote 7).

## Lote 9 — corrección de fidelidad visual contra Figma `1868:2726` (layout y presentación, sin cambio de conducta)

**Alcance**: exactamente los 7 desvíos que el prompt de este lote enumeró, derivados
de una medición `get_metadata` real del frame `1868:2726` ("inicio - soporte",
1920×916) que el orquestador extrajo — este agente no tiene herramientas Figma (cuota
agotada) y trabajó desde esas medidas como fuente autoritativa, sin adivinar ningún
valor. `tasks.md` sigue en 52/52 `[x]` — este lote tampoco reabre ninguna tarea
numerada. Modo: **Strict TDD.** Runner: `npm run test` (Vitest) desde `apps/frontend`.
Cero dependencias npm nuevas (`ArrowRight` es un ícono más del `lucide-react` ya
instalado). Cero commits (todo en el working tree). `app/(app)/chat/page.tsx` no se
tocó. Conducta, ruteo, RBAC, la lógica del estado vacío, `aria-current` y `roleLabel`
quedan exactamente como estaban — cero cambios ahí, confirmado por el propio diff
(ningún archivo de `lib/`, `stores/`, ni ningún test de esas áreas aparece en la lista
de archivos tocados de este lote).

**Explícitamente NO tocado, por directiva del prompt**: el asset del wordmark/logo
(Figma muestra un isotipo + "tekiio" en minúsculas; el build sigue mostrando el texto
"TEKIIO" — el SVG no se pudo descargar por la misma cuota de Figma agotada, y
aproximarlo a mano con un SVG dibujado o un icon-font está prohibido explícitamente).
La entrada "Fuentes" del sidebar (ausente en Figma pero deliberadamente presente en el
build — es el único link de entrada a `/sources`, restaurado en la corrección 4R
hallazgo C2; una decisión de producto separada sigue pendiente sobre cómo debería
presentarse) — su icono se dejó literalmente en `h-4 w-4` sin tocar, ver nota en
`AppSidebarClient.tsx` más abajo.

### Los 7 desvíos, uno por uno

| # | Desvío Figma vs. build previo | Archivo(s) | Acción |
|---|---|---|---|
| 1 | Saludo + cards sin centrar (izquierda/arriba en vez de centrado horizontal Y vertical en la región bajo el topbar) | `components/organisms/HomeClient.tsx` | `flex flex-col gap-8 p-8` → `flex min-h-full flex-col items-center justify-center gap-10 p-8` |
| 2 | Bloque de identidad arriba-a-la-IZQUIERDA, solo el avatar a la derecha | `components/organisms/AppTopBar.tsx`, `components/molecules/UserIdentityBlock.tsx` | Topbar: `justify-between` → `justify-end gap-3` (agrupa identidad+avatar). Bloque: agrega `items-end text-right` (ambas líneas alineadas a la derecha, pegadas al avatar) |
| 3 | Contenido de card sin centrar, sin flecha de affordance | `components/atoms/ModuleCard.tsx` | Agrega `items-center text-center` a todo el link; agrega `<ArrowRight>` (`lucide-react`) pineado al pie con `mt-auto` dentro de un `min-h-[207px]` (alto real de Figma) |
| 4 | Chip de icono: círculo claro (`rounded-full bg-accent`) en vez de cuadrado redondeado oscuro | `components/atoms/ModuleCard.tsx` | `rounded-full bg-accent text-accent-foreground h-10 w-10` → `rounded-xl bg-secondary text-secondary-foreground h-12 w-12` — `--secondary` (Secondary Container, `#0d3750`) verificado contra `app/globals.css` como el token existente más cercano al chip oscuro de Figma; cero token nuevo, cero literal de color |
| 5 | Tipografía de card más chica que Figma | `components/atoms/ModuleCard.tsx` | Título: `text-title-sm` (14/20/600) → `text-headline-sm` (24/32, sin peso propio — cero conflicto de cascada con el `font-semibold` explícito que ya llevaba). Descripción: `text-body-sm` (12/16/400) → `text-body-md` (14/20/400) |
| 6 | Ítems del sidebar poco espaciados, iconos chicos | `components/molecules/AppNav.tsx`, `components/organisms/AppSidebarClient.tsx` | `AppNav` (orientación vertical, el único consumidor real de producto — confirmado por grep): gap/padding por ítem `gap-2 px-3 py-1.5` → `gap-3 px-4 py-2.5`, gap entre ítems `gap-1` → `gap-2`. Orientación horizontal (sin consumidores de producto hoy) queda bit a bit intacta. Iconos de MÓDULO en `AppSidebarClient` `h-4 w-4` → `h-5 w-5` — el icono de "Fuentes" queda deliberadamente sin tocar |
| 7 | El saludo ya era un bloque de dos líneas + subtítulo (sin desvío de contenido) — pero estaba sin centrar | `components/molecules/GreetingHeader.tsx` | Agrega `items-center text-center` al contenedor; cero cambio de copy/estructura (ya cumplía "dos líneas + subtítulo") |

También: `components/molecules/ModuleCardList.tsx` — la fila de cards pasa de
`flex flex-wrap gap-4` (16px, sin centrar) a `flex flex-wrap justify-center gap-8`
(32px — Figma: `832 - 400*2 = 32`), y el ancho de cada card de un `280px` ad-hoc a
`400px` (`sm:w-[400px]`, el ancho real de Figma). Esto es parte del desvío #1/#3 pero
vive en un archivo propio.

**Deliberadamente NO tocado, dentro del propio alcance de los 7 puntos**: la
geometría del propio topbar (Figma lo muestra como una barra *inset*, flotante, con
margen de 24px, no *full-bleed*) se usó únicamente como dato de apoyo para derivar la
matemática de centrado del punto #1 — el prompt nunca la listó como uno de los 7
desvíos a corregir, así que `AppTopBar.tsx` sigue siendo una barra edge-to-edge con
`border-b`. Señalado explícitamente para que no se confunda con un desvío ignorado.

### Por qué la mayoría de este lote es presentación pura sin test posible

`jsdom` (el entorno de Vitest) **no calcula layout real** — no hay motor de caja, no
hay medidas de posición ni de tamaño. Un test que afirmara `className` contiene
`"items-center"` o `"justify-center"` no verificaría que algo se vea centrado; solo
repetiría, en una segunda ubicación, la misma cadena de texto que ya está en el
componente — exactamente el patrón que el prompt de este lote pidió no fabricar. Por
esa razón, los desvíos #1, #2 (la mitad de agrupamiento/alineación), #3 (el centrado
del contenido), #4, #5, #6 y #7 **no tienen ni un test nuevo dedicado a su geometría o
sus clases de Tailwind** — se verifican por revisión del diff, no por assertion, y se
reportan acá sin disfrazarlo de cobertura real.

Dos piezas de este lote SÍ son observables sin necesitar layout, y llevan test real:

1. **La flecha de affordance EXISTE en cada card** — esto es un hecho estructural (un
   elemento está presente o no en el árbol), no una posición. Verificable con
   `getByTestId`/`getAllByTestId`, sin depender de layout.
2. **El bloque de identidad renderiza nombre-antes-que-rol** — un hecho de orden de
   texto/DOM, también observable sin layout (`container.textContent` + `indexOf`).

### Evidencia RED→GREEN (real, no sintética — revirtiendo el archivo de producción real)

Dado que la implementación de `ModuleCard.tsx` ya se había escrito al momento de
escribir el test de la flecha, la evidencia RED se obtuvo revirtiendo el archivo real
(vía `Write`, contenido idéntico al de git HEAD, no un mock) a su versión previa a
este lote, corriendo el test, y luego restaurando la versión nueva — más fuerte que
una mutación sintética porque es literalmente el estado pre-lote real:

- **RED** (`npm run test -- ModuleCard ModuleCardList`, con `ModuleCard.tsx` revertido
  a la versión previa a este lote — sin `ArrowRight`, sin `data-testid`): **2 failed |
  7 passed (9)**. Los 2 fallos son EXACTAMENTE los 2 tests nuevos
  (`ModuleCard.test.tsx::"renders a right-arrow affordance..."` y
  `ModuleCardList.test.tsx::"renders the arrow affordance in every card..."`), ambos
  por `TestingLibraryElementError: Unable to find an element by: [data-testid="module-card-arrow"]`
  — la razón correcta exacta. Los 7 tests preexistentes de ambos archivos permanecieron
  en verde durante el RED (aditivo, sin romper nada).
- **GREEN** (`ModuleCard.tsx` restaurado a la versión de este lote): **11 archivos
  passed, 46 tests passed** (`ModuleCard ModuleCardList GreetingHeader
  UserIdentityBlock AppTopBar AppSidebar AppSidebarClient AppNav app-layout home-page
  HomeClient`) — cero regresión en ningún archivo tocado por este lote.

Para el test de orden `UserIdentityBlock::"renders the name before the role line, in
that order"`: **no hay ciclo RED→GREEN posible ni honesto de fabricar uno.** El orden
`name` → `Rol: {roleLabel}` en el JSX de `UserIdentityBlock.tsx` **ya era correcto
antes de este lote** — este lote solo agregó `items-end text-right` (alineación), sin
reordenar los elementos. El test es cobertura genuina de un hecho de comportamiento
que nunca antes tuvo una assertion dedicada, no la reparación de un defecto — se
declara así explícitamente en vez de simular una mutación que no existió.

### Work Unit Evidence — Lote 9

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- ModuleCard ModuleCardList GreetingHeader UserIdentityBlock AppTopBar AppSidebar AppSidebarClient AppNav app-layout home-page HomeClient` → **11 archivos passed, 46 tests passed**, tras GREEN. Ver RED→GREEN arriba para el desglose por archivo antes de GREEN |
| Runtime harness | `npm run build` (`next build`) → gate final, ver abajo. Cubre la compilación real de los 8 archivos de producción tocados y confirma que `ArrowRight` resuelve como export válido de `lucide-react`. `npm run test:e2e -- shell-and-home` NO se corrió en este lote (no lo pide el prompt; los 4 gates finales solicitados son typecheck/lint/test/build, no e2e) — `tests/e2e/shell-and-home.spec.ts` no depende de ninguna clase de layout específica (solo `getByText`/`getByRole` sobre contenido visible), así que no se anticipa regresión, pero queda sin ejecutar explícitamente en este lote |
| Frontera de rollback | 8 archivos de producción (1 línea de comentario de cabecera + clases `className` cada uno, ninguno con lógica nueva salvo el `<ArrowRight>` de `ModuleCard.tsx`): `HomeClient.tsx`, `AppTopBar.tsx`, `UserIdentityBlock.tsx`, `ModuleCard.tsx`, `AppNav.tsx`, `AppSidebarClient.tsx`, `GreetingHeader.tsx`, `ModuleCardList.tsx`. + 3 archivos de test extendidos (`ModuleCard.test.tsx`, `ModuleCardList.test.tsx`, `UserIdentityBlock.test.tsx`, +3 tests netos). Revert restaura exactamente el layout del lote 8 sin afectar ningún otro lote — ningún archivo de `lib/`, `stores/`, rutas, o E2E fue tocado |

### TDD Cycle Evidence — Lote 9

| Cambio | RED | GREEN | REFACTOR |
|---|---|---|---|
| Flecha de affordance (`ModuleCard`/`ModuleCardList`) | `ModuleCard.tsx` revertido a la versión previa a este lote, corrido contra los 2 tests nuevos → **RED exacto**: `Unable to find an element by: [data-testid="module-card-arrow"]` en ambos archivos, 7 tests preexistentes permanecieron verdes | 46/46 verdes (11 archivos) tras restaurar `ModuleCard.tsx` con `<ArrowRight data-testid="module-card-arrow">` | Ninguno |
| Orden nombre→rol (`UserIdentityBlock`) | No aplica — el orden ya era correcto antes de este lote (solo cambió la alineación CSS, no el orden de los elementos); ver nota dedicada arriba, declarado explícitamente en vez de fabricar un RED que no existió | Test nuevo pasa contra la implementación de este lote (`items-end text-right`, mismo orden JSX que antes) | N/A |
| Centrado saludo+cards, agrupamiento identidad+avatar, chip cuadrado/oscuro, tipografía de card, espaciado/iconos del sidebar | No aplica — presentación pura, sin assertion posible en `jsdom` (ver sección dedicada arriba) | N/A — verificado por revisión del diff, no por test | N/A |

### Gate final del lote 9 (autoritativo, corrido en orden, una sola vez)

Desde `apps/frontend`:

1. `npm run typecheck` → **limpio, 0 errores.**
2. `npm run lint` → **0 errores.** 1 warning preexistente sin relación
   (`app/(app)/chat/page.tsx:50`, `react-hooks/exhaustive-deps`, archivo no tocado por
   ningún lote de este cambio) — idéntico a todos los lotes anteriores.
3. `npm run test` (suite completa, sin filtro) → **64 archivos de test passed, 582
   passed + 2 skipped (584 total), 0 failed.** +3 tests netos sobre la baseline del
   lote 8 (579 → 582: +1 en `ModuleCard.test.tsx`, +1 en `ModuleCardList.test.tsx`, +1
   en `UserIdentityBlock.test.tsx`), 0 archivos nuevos (todas extensiones de archivos
   existentes), 0 regresiones.
4. `npm run build` (`next build`) → **compiló exitosamente.** 11/11 páginas estáticas
   generadas, sin ningún error nuevo ni de tipo ni de build; `ArrowRight` de
   `lucide-react` resuelve correctamente en el bundle de producción.

**Ningún gate se reporta en verde falsamente.**

### Tareas pendientes tras el lote 9

**Ninguna del alcance asignado.** Los 7 desvíos enumerados por el prompt fueron
corregidos. `tasks.md` sigue en 52/52 — este lote no reabre ninguna tarea numerada de
fase. Cero dependencias npm nuevas. Cero commits.

### Riesgos / notas para el próximo lote (lote 9)

- **El asset del wordmark sigue pendiente** — Figma muestra un isotipo + "tekiio" en
  minúsculas; el build sigue mostrando el texto "TEKIIO". Requiere que la cuota de
  Figma se recupere para descargar el SVG real; explícitamente fuera de alcance de
  este lote, no aproximado a mano.
- **La geometría inset/flotante del propio topbar (24px de margen, no edge-to-edge)
  no se tocó** — el prompt de este lote solo usó esa medida como apoyo matemático
  para el centrado del contenido, no como uno de los 7 desvíos a corregir. Si un
  lote futuro decide que el topbar en sí también debe ser una barra flotante con
  margen, es un cambio estructural nuevo (afecta `app/(app)/layout.tsx` y
  `AppTopBar.tsx` simultáneamente), no una continuación mecánica de este lote.
- **`Property 1=Variant2` de `ModuleCard` sigue sin verificar en Figma** (riesgo ya
  documentado desde la Fase 7) — el chip cuadrado/oscuro y la tipografía más grande
  de este lote son ortogonales a esa duda (afectan el estado por defecto de la card,
  no el hover/focus), así que no la resuelven ni la modifican.
- **El radio exacto del chip de icono (`rounded-xl`, 12px) es una elección dentro de
  la escala M3 existente, no una medida confirmada en Figma** — el dump de
  `get_metadata` no incluye radios de esquina; si una lectura futura de Figma
  confirma un valor distinto, es un ajuste de una sola clase, no una reapertura de
  este lote.
- Los hallazgos preexistentes ya documentados en lotes anteriores (4 fallos E2E de
  `app/(app)/chat/page.tsx` no tocado, navegación manual pendiente, copy de estados
  vacíos pendiente de diseño/producto, `red`/`green` sin token en 3 archivos) siguen
  vigentes sin cambios — ninguno es responsabilidad de este lote.
- Los 16 hallazgos de legibilidad diferidos del review 4R siguen explícitamente fuera
  de alcance (directiva del prompt de este lote, igual que en los lotes 7 y 8).

---

## Lote 10 (correctivo) — 5 decisiones de producto sobre el menú de usuario

Disparado por comparar la app corriendo contra el frame de Figma con el menú de usuario
(el dropdown del avatar en el topbar) ABIERTO. Ese frame reveló que el menú es una
superficie de NAVEGACIÓN, no solo una tarjeta de identidad — de arriba a abajo: `Gestión
de fuentes` (icono de documento con lupa), `Usuarios` (icono de personas), `Roles y
permisos` (icono de candado), un separador, `Cerrar sesión` (color neutro, icono de
salida al final). Y el sidebar de Figma contiene ÚNICAMENTE los 2 módulos — sin
`Fuentes` — no es una omisión del diseño, los destinos de backoffice viven en el menú.

Ninguna fase numerada (0-9) se reabrió. `tasks.md` gana una sección nueva "Lote 10" con
5 ítems D1-D5, todos `[x]`.

### D1 — "Gestión de fuentes" se muda del sidebar al menú de usuario

`components/organisms/AppSidebarClient.tsx`: se elimina `SOURCES_NAV_ITEM` (y el import
de `Database` de lucide-react que ya no se usa) — el sidebar ahora renderiza
EXCLUSIVAMENTE `visibleModules(MODULE_REGISTRY, claims)`, sin ningún ítem inyectado a
mano. `components/organisms/UserMenuClient.tsx` gana una entrada `Gestión de fuentes` →
`/sources` con icono líder `FileSearch` (lucide-react — verificado como export real de
la versión instalada, `1.23.0`, antes de importar; cero dependencia npm nueva).

**La invariante C2 (4R) sobrevive la mudanza — no se borró con ella.** El hallazgo C2
original decía: "el shell siempre debe tener una ruta viva a `/sources`", y esa garantía
vivía en `AppSidebarClient.test.tsx` (`test_sidebar_renders_sources_link_for_recognized_role`,
`test_sidebar_renders_sources_link_even_without_a_recognized_role`). Ambos tests se
ELIMINARON de ese archivo (porque afirman algo que la Figma dice que ya no es cierto) y
la invariante se RELOCALIZÓ, no se perdió, a
`UserMenuClient.test.tsx::test_user_menu_renders_gestion_de_fuentes_link (D1, relocated C2)`,
que afirma `getByRole("menuitem", {name: /Gestión de fuentes/i})` tiene
`href="/sources"`. `AppSidebarClient.test.tsx` gana en su lugar un test negativo
(`test_sidebar_no_longer_renders_sources_link`) que documenta la ausencia deliberada, y
el test de conteo de links (`test_sidebar_module_links_render_for_recognized_role`) pasa
de esperar 3 links (2 módulos + Fuentes) a esperar 2 (solo los módulos).

**Prueba de mutación real de la invariante relocalizada** (no sintética — sobre el
archivo de producción real, mismo método que el lote 9):

1. Se removió el bloque JSX de `Gestión de fuentes` de `UserMenuClient.tsx` (vía
   `Edit`, dejando un comentario placeholder).
2. `npm run test -- UserMenuClient` → **RED exacto: 1 failed | 14 passed (15)** — el
   único fallo es `test_user_menu_renders_gestion_de_fuentes_link`, por
   `TestingLibraryElementError: Unable to find an accessible element with the role "menuitem" and name /Gestión de fuentes/i`
   — la razón correcta exacta. Los 14 tests restantes del archivo (incluidos los otros
   4 nuevos de este lote) permanecieron en verde.
3. Se restauró el bloque exacto (mismo JSX, mismo `data-testid`).
4. `npm run test -- UserMenuClient AppSidebarClient displayName` → **GREEN: 3 archivos
   passed, 21 tests passed**, cero regresión.

**Solo se agrega `Gestión de fuentes`.** `Usuarios` y `Roles y permisos` están
visiblemente en el frame de Figma del menú, pero sus rutas (`/usuarios`, `/roles` o
equivalente) NO EXISTEN todavía — llegan con el lote #5 (usuarios + roles y permisos).
Un ítem de menú que apunta a un 404 es peor que uno ausente. Registrado acá
explícitamente para que un lote futuro no tenga que redescubrir que el Figma ya los
muestra: cuando el lote #5 aterrice esas rutas, agregar sus dos entradas a
`UserMenuClient.tsx` (con iconos `Users` y `Lock`/`LockKeyhole` de lucide-react,
ambos ya verificados como exports reales de la versión instalada) es la continuación
mecánica pendiente, no un rediseño.

Además se agregó un separador visual (`<div className="my-1 border-t border-border" />`)
entre `Gestión de fuentes` y `Cerrar sesión`, matching el divisor que el frame de Figma
muestra en esa misma posición.

### D2 — El fallback de nombre usa el LOCAL PART del email, no la dirección completa

`lib/auth/displayName.ts::getDisplayName(name, email, sub)` devolvía el email COMPLETO
cuando `name` faltaba, lo que renderizaba `¡Hola, sbenitez@mobeats.io!` en el saludo y
duplicaba el email en las dos líneas del menú (línea primaria = `getDisplayName(...)` =
email completo; línea secundaria = `claims.email` = el mismo email completo — la MISMA
cadena de texto dos veces).

Cambio: `email.split("@")[0]` en vez de `email` cuando `name` está ausente. `name` sigue
ganando cuando está presente (sin cambios); el fallback a `sub` no cambia (un `sub` no
es un email, no tiene `@` que partir).

**El defecto de identidad duplicada SÍ se resolvió como se predijo — verificado, no
asumido.** Test nuevo
(`UserMenuClient.test.tsx::test_dropdown_shows_email_local_part_as_primary_and_full_email_as_secondary_when_no_name`)
monta el menú con `email: "sbenitez@mobeats.io"` y sin `name`, abre el dropdown, y
afirma que existen DOS elementos de texto DISTINTOS: `"sbenitez"` (línea primaria) y
`"sbenitez@mobeats.io"` (línea secundaria) — si ambas líneas mostraran la misma cadena,
`getByText("sbenitez")` fallaría (no hay un nodo cuyo `textContent` sea exactamente
`"sbenitez"`, solo uno con `"sbenitez@mobeats.io"`), lo cual es exactamente lo que pasó
en el RED (ver Work Unit Evidence).

`getInitials` se revisó explícitamente en vez de asumir que seguía funcionando: sobre
`"zeus@tekiio.com"` (el fixture existente de `test_avatar_initial_from_email_when_no_name`),
el nuevo `getDisplayName` devuelve `"zeus"` (antes devolvía `"zeus@tekiio.com"`).
`getInitials("zeus")` sigue siendo una sola "palabra" (`words.length === 1`), así que
toma sus primeros 2 caracteres → `"ZE"` — EXACTAMENTE el mismo resultado que antes del
cambio. El test existente no necesitó modificarse porque su premisa (2 caracteres desde
un string de una sola palabra) no se movió; se confirmó corriendo la suite, no
asumiendo.

### D3 — Scoping por rol del menú: decisión explícita de NO HACERLO ahora

Registrado como decisión de producto, no como tarea de código. El menú muestra
`Gestión de fuentes` a TODO usuario autenticado sin importar su rol
(`org_admin`/`project_manager`/`analyst`/`qa`/`viewer`) — es una elección deliberada y
temporal, no un descuido. Se scopeará por rol cuando los lotes #4 (usuarios) y #5
(roles y permisos) aterricen sus propias reglas de RBAC para estas rutas de backoffice.
Ningún test de este lote afirma gating por rol sobre el ítem del menú — sería una
afirmación falsa hoy.

### D4 — "Cerrar sesión" deja de ser destructivo

`components/organisms/UserMenuClient.tsx`: el botón de logout pasa de
`text-destructive hover:bg-destructive/10 focus-visible:ring-destructive` a
`text-popover-foreground hover:bg-accent/10 focus-visible:ring-ring` (el mismo
tratamiento neutro que gana también la nueva entrada `Gestión de fuentes`, para que
ambos ítems del menú compartan un solo lenguaje visual). Gana un icono `LogOut`
(lucide-react) al FINAL del texto (`Cerrar sesión` primero, icono después — layout
`flex items-center justify-between`), matching el Figma. Test nuevo
(`test_cerrar_sesion_is_neutral_not_destructive`) afirma que la clase ya NO contiene
`text-destructive` y que el icono (`data-testid="user-menu-logout-icon"`) existe dentro
del botón.

### D5 — El avatar reutiliza el par de contenedor M3 ya usado por el chip de módulo

`components/organisms/UserMenuClient.tsx`: el botón del avatar pasa de
`bg-accent text-accent-foreground` (círculo claro con texto oscuro — el fill invertido
que el prompt señaló como incorrecto contra la Figma) a `bg-secondary
text-secondary-foreground` — EL MISMO par que `ModuleCard.tsx` ya usa para su chip de
icono cuadrado (`rounded-xl bg-secondary text-secondary-foreground`, introducido en el
lote 9). Dos tratamientos consistentes en vez de un tercero ad-hoc.

**Contraste medido, no asumido.** `secondary` = `202 72% 18%` (Secondary Container,
`#0d3750`), `secondary-foreground` = `208 76% 79%` (Secondary, `#9fcbf2`). Ratio WCAG
real (mismo algoritmo que `token-contrast.test.ts`, recalculado con un script Node
aparte para esta verificación): **7.4502:1** — muy por encima del piso de 4.5:1
exigido. **Este par YA estaba cubierto en `token-contrast.test.ts`** (fila
`{ label: "secondary-foreground / secondary", fg: "secondary-foreground", bg: "secondary", minRatio: 4.5 }`
dentro de `onColorPairs`, agregada en la Fase 1) — no hizo falta agregar cobertura
nueva, solo confirmar que el prompt lo pedía ("if the pair is not already covered
there, add it") y que efectivamente ya lo estaba. `npm run test -- token-contrast` se
corrió explícitamente tras el cambio para confirmar cero regresión (7 archivos, 36
tests passed junto con `AppTopBar HomeClient GreetingHeader UserIdentityBlock
ModuleCard`).

### Por qué D5 no necesitó test nuevo, a diferencia de D1/D2/D4

D5 es un cambio de IDENTIDAD DE TOKEN (qué par de clases Tailwind usa el avatar), no de
layout — a diferencia de las clases de centrado del lote 9, una assertion de
`className` aquí SÍ verifica algo real y no fabricado: qué token consume el componente,
un hecho estructural observable en `jsdom` sin necesitar motor de caja. Por eso se
agregó igual un test dedicado
(`UserMenuClient.test.tsx::test_avatar_uses_secondary_container_pair`) que afirma
`bg-secondary`/`text-secondary-foreground` presentes y `bg-accent`/`text-accent-foreground`
ausentes — mismo patrón que `ModuleCard.test.tsx` ya usa para sus propias clases
`hover:shadow-m3-1`/`focus-visible:`.

### Evidencia RED → GREEN por archivo (real, TDD estricto)

`npm run test -- UserMenuClient AppSidebarClient displayName`, ANTES de tocar
producción (solo tests escritos/modificados):

**RED exacto — 8 failed | 13 passed (21)**:

| Test | Razón exacta del fallo |
|---|---|
| `AppSidebarClient::test_sidebar_no_longer_renders_sources_link` | El sidebar SEGUÍA renderizando el link "Fuentes" (`SOURCES_NAV_ITEM` aún presente) |
| `AppSidebarClient::test_sidebar_module_links_render_for_recognized_role` | `getAllByRole("link")` devolvía 3 elementos, se esperaban 2 |
| `UserMenuClient::test_avatar_uses_secondary_container_pair` (D5) | El botón seguía teniendo `bg-accent`, no `bg-secondary` |
| `UserMenuClient::test_dropdown_shows_email_local_part_as_primary_and_full_email_as_secondary_when_no_name` (D2) | `getByText("sbenitez")` no encontraba ningún nodo — la línea primaria mostraba `"sbenitez@mobeats.io"` completo |
| `UserMenuClient::test_cerrar_sesion_is_neutral_not_destructive` (D4) | `className` seguía conteniendo `text-destructive`; faltaba `data-testid="user-menu-logout-icon"` |
| `UserMenuClient::test_user_menu_renders_gestion_de_fuentes_link` (D1) | `TestingLibraryElementError: Unable to find an accessible element with the role "link"` (no existía ninguna entrada) |
| `displayName::test_display_name_priority_name_then_email_local_part_then_sub` (D2) | `getDisplayName(undefined, "mara@example.com", "u-1")` devolvía `"mara@example.com"`, se esperaba `"mara"` |
| `displayName::test_display_name_email_fallback_strips_domain` (D2) | `getDisplayName(undefined, "sbenitez@mobeats.io", "u-1")` devolvía la dirección completa |

Nota: el test `test_user_menu_renders_gestion_de_fuentes_link` originalmente usaba
`getByRole("link", ...)`; tras implementar la entrada con `role="menuitem"` explícito
(mismo patrón que "Cerrar sesión" ya usaba, para que ambos ítems del menú compartan
semántica ARIA de menú), el query se corrigió a `getByRole("menuitem", ...)` — un
ajuste de la aserción, no del comportamiento probado.

**GREEN, tras los 4 cambios de producción** (`displayName.ts`, `AppSidebarClient.tsx`,
`UserMenuClient.tsx` ×1 archivo con 3 cambios D1/D4/D5): `npm run test -- UserMenuClient
AppSidebarClient displayName` → **3 archivos passed, 21 tests passed**, cero
regresión. Verificación cruzada adicional (consumidores de `getDisplayName` y del par
`secondary`): `npm run test -- token-contrast AppTopBar HomeClient GreetingHeader
UserIdentityBlock ModuleCard` → **7 archivos passed, 36 tests passed**.

### TDD Cycle Evidence — Lote 10

| Cambio | RED | GREEN | REFACTOR |
|---|---|---|---|
| D1 mover Fuentes del sidebar al menú + relocalizar guard C2 | `test_sidebar_no_longer_renders_sources_link`, `test_sidebar_module_links_render_for_recognized_role` (2 links), `test_user_menu_renders_gestion_de_fuentes_link` → 3 de los 8 fallos RED de arriba | Los 3 pasan tras eliminar `SOURCES_NAV_ITEM` y agregar la entrada al menú | Ninguno |
| D1 (mutación de la invariante relocalizada) | Bloque JSX de `Gestión de fuentes` removido manualmente de `UserMenuClient.tsx` → **RED exacto: 1 failed \| 14 passed (15)**, único fallo = el guard relocalizado | Bloque restaurado → **21/21 verdes** (`UserMenuClient AppSidebarClient displayName`) | N/A |
| D2 fallback a local part | `test_display_name_priority_name_then_email_local_part_then_sub`, `test_display_name_email_fallback_strips_domain`, `test_dropdown_shows_email_local_part_as_primary_and_full_email_as_secondary_when_no_name` → 3 de los 8 fallos RED | Los 3 pasan tras `email.split("@")[0]` en `displayName.ts` | Ninguno |
| D4 logout neutro + icono trailing | `test_cerrar_sesion_is_neutral_not_destructive` → 1 de los 8 fallos RED | Pasa tras quitar `text-destructive` y agregar `<LogOut data-testid="user-menu-logout-icon">` | Ninguno |
| D5 avatar par M3 | `test_avatar_uses_secondary_container_pair` → 1 de los 8 fallos RED | Pasa tras `bg-accent text-accent-foreground` → `bg-secondary text-secondary-foreground` | Ninguno |
| D3 (sin código) | N/A — decisión de producto, sin test que afirme gating por rol | N/A | N/A |

### Work Unit Evidence — Lote 10

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- UserMenuClient AppSidebarClient displayName` → RED inicial 8 failed/13 passed (21) → GREEN final 3 archivos passed, 21 tests passed. Verificación cruzada: `npm run test -- token-contrast AppTopBar HomeClient GreetingHeader UserIdentityBlock ModuleCard` → 7 archivos passed, 36 tests passed |
| Runtime harness | `npm run build` (`next build`) → gate final, ver abajo. `npm run test:e2e` NO se corrió (no lo piden los gates finales de este lote; los E2E existentes que tocan `/sources` navegan con `page.goto("/sources")` directo, no clickeando un link del sidebar, así que no dependen de dónde vive el link — confirmado por grep antes de omitir la corrida) |
| Frontera de rollback | 4 archivos de producción: `lib/auth/displayName.ts` (1 función), `components/organisms/AppSidebarClient.tsx` (elimina 1 constante + 1 import), `components/organisms/UserMenuClient.tsx` (3 cambios: avatar D5, entrada D1, logout D4). + 3 archivos de test (`displayName.test.ts`, `AppSidebarClient.test.tsx`, `UserMenuClient.test.tsx`). Revert restaura exactamente el estado del lote 9 sin afectar ningún otro lote — ningún archivo de `lib/navigation/`, `stores/`, rutas, E2E, o `app/(app)/chat/page.tsx` fue tocado |

### Gate final del lote 10 (autoritativo, corrido en orden, una sola vez)

Desde `apps/frontend`:

1. `npm run typecheck` → **limpio, 0 errores.**
2. `npm run lint` → **0 errores.** 1 warning preexistente sin relación
   (`app/(app)/chat/page.tsx:50`, `react-hooks/exhaustive-deps`, archivo no tocado) —
   idéntico a todos los lotes anteriores.
3. `npm run test` (suite completa, sin filtro) → **64 archivos de test passed, 587
   passed + 2 skipped (589 total), 0 failed.** +5 tests netos sobre la baseline del
   lote 9 (582 → 587): `displayName.test.ts` 2→3 (+1, un test renombrado in place +
   uno nuevo agregado), `AppSidebarClient.test.tsx` 4→3 (−1: 2 eliminados por
   obsolescencia, 1 agregado), `UserMenuClient.test.tsx` 10→15 (+5 nuevos). Suma:
   +1 −1 +5 = **+5**, verificado contra la corrida enfocada de estos 3 archivos
   (16 tests antes → 21 tests después). 0 archivos nuevos (todas extensiones/
   eliminaciones dentro de archivos existentes), 0 regresiones.
4. `npm run build` (`next build`) → **compiló exitosamente.** 8 rutas listadas (`/`,
   `/_not-found`, `/api/health`, `/auth/callback`, `/chat`, `/login`, `/logout`,
   `/sources`), sin ningún error nuevo ni de tipo ni de build; `FileSearch` y `LogOut`
   de `lucide-react` resuelven correctamente en el bundle de producción.

**Ningún gate se reporta en verde falsamente.**

### Cambios del lote 10

4 archivos de producción modificados: `lib/auth/displayName.ts`,
`components/organisms/AppSidebarClient.tsx`, `components/organisms/UserMenuClient.tsx`
(+ su comentario de cabecera actualizado documentando D1-D5). 3 archivos de test
modificados: `tests/unit/lib/auth/displayName.test.ts` (+1 test neto),
`tests/unit/components/AppSidebarClient.test.tsx` (−1 test neto: 2 eliminados por
obsolescencia, 1 agregado), `tests/unit/components/UserMenuClient.test.tsx` (+5 tests).
Cero dependencias npm nuevas (`FileSearch`/`LogOut` ya vienen con `lucide-react@1.23.0`,
verificado por `require` antes de importar). Sin commits, sin ramas — todo en el árbol
de trabajo. No se tocó `app/(app)/chat/page.tsx`, ni la geometría full-bleed/inset del
topbar, ni el radio de 12px del chip de icono (ambos siguen sin decidir por el usuario,
tal como pidió el prompt), ni ninguno de los 16 hallazgos de legibilidad diferidos.

### Riesgos / notas para el próximo lote

- **`Usuarios` y `Roles y permisos` visibles en el Figma del menú, ausentes del build**
  — deliberado, documentado arriba (D1) y en `tasks.md`. El lote #5 debe agregar ambas
  entradas a `UserMenuClient.tsx` cuando sus rutas existan; sus iconos lucide más
  cercanos (`Users`, `Lock`/`LockKeyhole`) ya están verificados como exports reales de
  la versión instalada, así que ese lote futuro no necesita repetir esa verificación.
- **D3 es una decisión temporal, no una omisión** — el menú no gatea por rol hoy;
  cuando #4/#5 aterricen, esto necesita revisarse explícitamente (no asumir que sigue
  siendo correcto mostrar Gestión de fuentes a todo rol una vez existan roles con menos
  privilegios de backoffice).
- **La entrada `Gestión de fuentes` usa `role="menuitem"` en un `<Link>` (`<a>`)**, no
  un `role="link"` implícito — decisión deliberada para que ambos ítems accionables del
  menú (`Gestión de fuentes`, `Cerrar sesión`) compartan la misma semántica ARIA
  (`role="menu"` con hijos `menuitem`), en vez de mezclar `link` y `menuitem` dentro del
  mismo `[role="menu"]`. No hay un test de auditoría de a11y genérico en el repo que
  esto pudiera romper (confirmado por grep antes del cambio).
- Todos los riesgos residuales de lotes anteriores (asset del wordmark, geometría inset
  del topbar, `Property 1=Variant2` sin verificar, radio del chip sin confirmar en
  Figma, 4 fallos E2E preexistentes de `chat/page.tsx`, 16 hallazgos de legibilidad
  diferidos) siguen vigentes sin cambios — ninguno es responsabilidad de este lote.

---

## Lote 11 — cierre de la deuda de documentación (orquestador)

Dos huecos que el paso de specs detectó al leer el historial completo, y que existían
porque el orquestador aplicó ese trabajo directamente en vez de delegarlo.

### Trabajo que aterrizó sin entrada propia en este archivo

Ambos ya estaban en el código, comentados y con test, pero sin registro acá:

| Trabajo | Archivos | Verificación |
|---|---|---|
| Logo real de Tekiio en el sidebar | `components/atoms/TekiioWordmark.tsx` (nuevo), `components/organisms/AppSidebar.tsx` | `getByRole("img", { name: "Tekiio" })` en `AppSidebar.test.tsx` y `shell-and-home.spec.ts` |
| Topbar sin superficie propia + inset del diseño | `components/organisms/AppTopBar.tsx`, `app/(app)/layout.tsx` | sin test automatizado: `jsdom` no tiene motor de layout |

**Trampa de procedencia del logo, para quien venga después.** El SVG de origen es un asset
de CO-BRANDING: `tekiio + ORACLE NetSuite`. Se verificó renderizándolo antes de usarlo. Solo
se conservan los 8 paths del lockup de Tekiio; todo lo que vive a partir de x≈276 (el glifo
`+`, "ORACLE", "NetSuite" y un tercer bloque de texto) es marca de Oracle y no tiene nada que
hacer en el chrome de esta app. **No "restaurar" el set completo de paths.** El cian
`#27b7c7` es literal a propósito — el tema no debe poder recolorear una marca.

**Geometría del topbar.** Gutters de 24px laterales y 16px arriba, del frame `1868:2726`.
Desvío deliberado: la instancia del navbar mide 1572 dentro de un área de 1612, lo que deja
24 a la izquierda y 16 a la derecha, mientras la región de abajo es simétrica 24/24. Esos 8px
se leen como deriva del archivo de diseño y no como intención, así que ambos quedaron en 24.

### Corrección de una afirmación falsa en el contrato

`root-route-renders-inicio` (`specs/frontend-home/spec.md`) decía que `app/page.tsx` MUST
renderizar inicio y que las visitas anónimas a `/` seguirían siendo redirigidas por el
`AuthGuard` existente. **Las dos afirmaciones eran falsas.** El archivo se borró en la Fase 7,
y estaba FUERA del grupo `(app)`, así que nunca pasaba por el guard — el mismo error que
tenía su propio comentario de código y que el review 4R identificó.

El requirement ahora nombra `app/(app)/page.tsx`, explica que la UBICACIÓN es la frontera de
seguridad y no un detalle de organización, y declara que la garantía para `/` es NUEVA en
este cambio en vez de presentarla como preexistente.

### Estado de los specs tras el paso

36 tests citados en las líneas `_Verificacion_` de las cuatro specs; **0 inexistentes**,
verificado por grep contra `apps/frontend/tests`. Dos scenarios quedan declaradamente sin
verificación automatizada (geometría del topbar y centrado del inicio): `jsdom` no tiene
motor de layout, y se prefiere decirlo antes que inventar un nombre de test.

---

## Lote 12 — transacción de corrección del sweep `review-reliability` (F1-F4)

Un sweep `review-reliability` sobre `373e3ab..HEAD` devolvió 0 BLOCKER, 0 CRITICAL y 4
filas no bloqueantes. También reportó, con evidencia, que NO pudo encontrar un séptimo
test vacuo — los 6 encontrados antes en este cambio ya bindean. Tres de las cuatro filas
comparten el mismo tema: **un guard que se puede sortear no es un guard**, así que se
corrigen aunque son no bloqueantes.

Baseline al empezar: 64 archivos, 587 passed + 2 skipped, 0 failed · typecheck limpio ·
lint 0 errores (1 warning preexistente en `chat/page.tsx:50`) · build 8 rutas.

### F1 — el menú de usuario quedaba abierto tras navegar (WARNING)

`components/organisms/UserMenuClient.tsx`. El link `Gestión de fuentes`
(`role="menuitem"`) no tenía `onClick` que cerrara el menú. Las únicas rutas de
auto-cierre eran click-afuera (`mousedown` en `document`, que retorna temprano si el
target está DENTRO de `containerRef` — el menuitem está dentro) y Escape. Como
`/sources` y `/` comparten el grupo de rutas `(app)`, `app/(app)/layout.tsx` ->
`AppTopBarClient` -> `UserMenuClient` NO se remonta en la transición cliente, así que
`open === true` sobrevivía a la navegación y el panel quedaba superpuesto sobre la
página destino.

**Fix**: `onClick={() => setOpen(false)}` en el `<Link href="/sources">`.

**RED**: test nuevo `test_user_menu_closes_after_clicking_gestion_de_fuentes` en
`UserMenuClient.test.tsx` (dentro del describe "Gestión de fuentes (D1, relocated C2)")
escrito ANTES del fix — `npm run test -- UserMenuClient` → **1 failed | 15 passed
(16)**: el menú seguía en el DOM (`role="menu"` seguía presente) tras el click en el
link, exactamente la razón esperada.

**GREEN**: tras agregar el `onClick` → `npm run test -- UserMenuClient` → **16 passed
(16)**, 0 regresión. (jsdom emite `Not implemented: navigation to another Document` al
clickear el `<a>` real del `<Link>` — ruido esperado de jsdom, no un fallo de test.)

### F2 — `hasThemedBackground` aceptaba fondos con prefijo de variante (SUGGESTION, pero reabre el defecto que el guard existe para atrapar)

`tests/unit/native-control-themed-background.test.ts`. El helper aceptaba CUALQUIER
ocurrencia de `bg-*` y solo rechazaba la variante `file:`, así que un control cuyo ÚNICO
fondo fuera condicional (`hover:bg-*`, `disabled:bg-*`, `dark:bg-*`) pasaba el guard
mientras su estado de REPOSO seguía cayendo al blanco del user-agent — exactamente el
defecto que el guard G1 (lote 8) existe para atrapar.

**Fix**: `hasThemedBackground` ahora solo cuenta una ocurrencia de `bg-*` como fondo
temático si el carácter INMEDIATAMENTE anterior al match NO es `:` (todo prefijo de
variante Tailwind termina en `:` justo antes de la utilidad que modifica —
`hover:bg-x`, `dark:bg-x`, `file:bg-x` — así que un solo chequeo de carácter alcanza,
sin necesidad de enumerar nombres de variante). El mecanismo de allowlist para
controles que legítimamente heredan un fondo (`SourceConfigFields.tsx:227`, `type="file"`)
no cambia.

**Verificación tras el fix (sin mutación)**: `npm run test -- native-control-themed-background`
→ **2 passed (2)** — el fix no introduce falsos positivos contra el código real.

**Mutación de prueba (real, no sintética)**: `ChatComposer.tsx` línea 63,
`bg-background` → `hover:bg-background` (los 5 caracteres previos a `bg-` pasan de ser
`nput ` a `over:`, exactamente el caso que la implementación vieja no distinguía de
`file:`). Corrida → **RED exacto: 1 failed | 1 passed (2)** —
`AssertionError: expected [ Array(1) ] to deeply equal []`, offender
`components/organisms/ChatComposer.tsx:56` (línea del tag tras el strip de
comentarios). Restaurado `ChatComposer.tsx` → **GREEN: 2 passed (2)**.

### F3 — el sweep de offenders no tenía ancla probando que escaneó algo (SUGGESTION)

`tests/unit/native-control-themed-background.test.ts`. `offenders` arranca vacío y solo
se le hace `push`; nada afirmaba que el recorrido encontró algún control. Una regresión
de alcance convierte todo el sweep en un `expect([]).toEqual([])` vacuo.

**Fix**: contador `totalControlsScanned` incrementado por cada tag de control
encontrado (antes de los `continue` de themed/allowlist), con
`expect(totalControlsScanned).toBeGreaterThanOrEqual(5)` al final del test. Conteo real
verificado por grep antes de elegir el piso: exactamente **9** controles nativos hoy en
7 archivos — `SourceTypeSelector.tsx:61`, `ui/text-field.tsx:64`,
`CreateSourceForm.tsx:643`, `ChatComposer.tsx:56`, `SourceConfigFields.tsx:83/189/227`
(227 allowlisted), `DocSearchInput.tsx:24`, `ProjectSelector.tsx:42`. Piso puesto en 5
(no en 9): tolera que se quiten o refactoricen un par de controles sin forzar cambios en
este test en cada edición, pero sigue atrapando una regresión de alcance total (que
baja el conteo a 0).

**Verificación tras el fix (sin mutación)**: `npm run test -- native-control-themed-background`
→ **2 passed (2)**, `totalControlsScanned === 9` sobre el piso de 5.

**Mutación de prueba (real, no sintética)**: agregado `"components"` a `EXCLUDED_DIRS`
(el directorio donde viven los 9 controles). Corrida → **RED exacto: 1 failed | 1
passed (2)** — `AssertionError: expected 0 to be greater than or equal to 5`. Restaurado
`EXCLUDED_DIRS` → **GREEN: 2 passed (2)**.

### F4 — el test de ausencia del sidebar pasaba sin importar su propia fixture (SUGGESTION)

`tests/unit/components/AppSidebarClient.test.tsx`,
`test_sidebar_no_longer_renders_sources_link` (D1). Era un check de ausencia puro, así
que una fixture silenciosamente no-op (sesión que nunca se aplica de verdad, o un
nombre de campo que el store no lee) se veía idéntica a una correcta — ambas no
renderizan nada llamado "Fuentes".

**Fix**: agregadas, en el MISMO test, dos aserciones positivas — ambos links de módulo
(`Agente de Soporte`, `Asistente de Proyecto`) SÍ están presentes.

**Verificación tras el fix (sin mutación)**: `npm run test -- AppSidebarClient` →
**3 passed (3)**.

**Mutación de prueba 1 (real)**: `roles_json:` → `roles:` en el JWT de la fixture (el
defecto exacto de nombre de campo detrás de los 6 falsos-verdes anteriores en esta
suite — ver `authStore.ts`: sin `roles_json`, `claims.roles` queda `{}`, `canDo()` niega
todo). Corrida → **RED exacto: 1 failed | 2 passed (3)** —
`getByRole("link", { name: /Agente de Soporte/i })` no encuentra nada (`<nav>` vacío,
solo el título "TUS MÓDULOS"). Restaurado `roles_json:` → **GREEN: 3 passed (3)**.

**Mutación de prueba 2 (real)**: eliminada la línea
`authStore.getState().setSession(jwt)`. Corrida → **RED exacto: 1 failed | 2 passed
(3)**, misma aserción fallida por la misma razón (`claims` nunca se puebla). Restaurada
la línea → **GREEN: 3 passed (3)**.

### TDD Cycle Evidence — Lote 12

| Hallazgo | RED | GREEN | REFACTOR |
|---|---|---|---|
| F1 cierre del menú al navegar | `test_user_menu_closes_after_clicking_gestion_de_fuentes` escrito antes del fix → 1 failed/15 passed (16) | `onClick={() => setOpen(false)}` agregado → 16 passed (16) | Ninguno |
| F2 `hasThemedBackground` rechaza cualquier variante | Mutación real `bg-background` -> `hover:bg-background` en `ChatComposer.tsx` (tras el fix) → 1 failed/1 passed (2), offender `ChatComposer.tsx:56` | Restaurado → 2 passed (2) | Ninguno |
| F3 ancla de piso del sweep | Mutación real `EXCLUDED_DIRS += "components"` (tras el fix) → 1 failed/1 passed (2), `0 >= 5` falla | Restaurado → 2 passed (2) | Ninguno |
| F4 aserción positiva load-bearing | Mutación real 1 `roles_json:` -> `roles:` → 1 failed/2 passed (3); mutación real 2, elimina `setSession(jwt)` → 1 failed/2 passed (3) (ambas tras agregar las aserciones) | Restauradas ambas → 3 passed (3) cada vez | Ninguno |

### Work Unit Evidence — Lote 12

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- UserMenuClient` → 16 passed (16). `npm run test -- native-control-themed-background` → 2 passed (2). `npm run test -- AppSidebarClient` → 3 passed (3). Las 4 mutaciones de prueba y sus RED/GREEN exactos están documentados arriba, por hallazgo |
| Runtime harness | `npm run build` (`next build`) → gate final, ver abajo. `npm run test:e2e` no se corrió: ninguno de los 4 hallazgos toca un flujo E2E existente (el cierre del menú al click es un detalle de interacción cliente cubierto por el test unitario nuevo; los otros 3 son guards de test estático) |
| Frontera de rollback | 1 archivo de producción: `components/organisms/UserMenuClient.tsx` (1 línea `onClick` + comentario de cabecera). 3 archivos de test: `tests/unit/components/UserMenuClient.test.tsx` (+1 test), `tests/unit/native-control-themed-background.test.ts` (fix de `hasThemedBackground` + ancla `totalControlsScanned`, ambos comentados), `tests/unit/components/AppSidebarClient.test.tsx` (+2 aserciones en un test existente + nota de cabecera). Revert restaura exactamente el estado del lote 11 sin afectar ningún otro lote; `ChatComposer.tsx` y `EXCLUDED_DIRS`/`roles_json:`/`setSession(jwt)` fueron mutados y restaurados dentro de esta misma sesión — ningún cambio neto queda en esos puntos |

### Gate final del lote 12 (autoritativo, corrido en orden, una sola vez)

Desde `apps/frontend`:

1. `npm run typecheck` → **limpio, 0 errores.**
2. `npm run lint` → **0 errores.** 1 warning preexistente sin relación
   (`app/(app)/chat/page.tsx:50`, `react-hooks/exhaustive-deps`, archivo no tocado) —
   idéntico a todos los lotes anteriores.
3. `npm run test` (suite completa, sin filtro) → **64 archivos de test passed, 588
   passed + 2 skipped (590 total), 0 failed.** +1 test neto sobre la baseline del lote
   11 (587 → 588): `UserMenuClient.test.tsx` gana 1 test (F1); F2, F3 y F4 modifican
   aserciones DENTRO de tests existentes, sin agregar tests nuevos. 0 archivos nuevos,
   0 regresiones.
4. `npm run build` (`next build`) → **compiló exitosamente.** 8 rutas listadas (`/`,
   `/_not-found`, `/api/health`, `/auth/callback`, `/chat`, `/login`, `/logout`,
   `/sources`), sin ningún error nuevo de tipo ni de build.

**Ningún gate se reporta en verde falsamente.**

### Cambios del lote 12

1 archivo de producción modificado: `components/organisms/UserMenuClient.tsx` (+
comentario de cabecera documentando F1). 3 archivos de test modificados:
`tests/unit/components/UserMenuClient.test.tsx` (+1 test neto),
`tests/unit/native-control-themed-background.test.ts` (`hasThemedBackground` +
ancla `totalControlsScanned`, 0 tests nuevos, 2 assertions nuevas en tests
existentes), `tests/unit/components/AppSidebarClient.test.tsx` (+2 aserciones en un
test existente + nota de cabecera). Diff total: **4 archivos, 93 inserciones, 8
eliminaciones** (`git diff --stat`), muy por debajo del presupuesto de revisión de 400
líneas. Cero dependencias npm nuevas. Sin commits, sin ramas — todo en el árbol de
trabajo. No se tocó `app/(app)/chat/page.tsx`, ni ninguna de las decisiones ya zanjadas
(menú sin gating por rol, `Usuarios`/`Roles y permisos` diferidos al lote #5, radio del
chip, copy del estado vacío), ni los 16 hallazgos de legibilidad diferidos del 4R
anterior.

### Riesgos / notas para el próximo lote

- Los 4 hallazgos de este lote eran no bloqueantes (0 BLOCKER, 0 CRITICAL en el sweep);
  se corrigieron igual porque compartían el patrón "guard sorteable" que es el tema
  central de todo este cambio.
- El review confirmó que NO encontró un séptimo test vacuo — los 6 hallados
  anteriormente en este cambio ya bindean (ver lotes 8, 9, 10 para su historial).
- Todos los riesgos residuales de lotes anteriores (asset del wordmark, geometría inset
  del topbar, `Property 1=Variant2` sin verificar, radio del chip sin confirmar en
  Figma, 4 fallos E2E preexistentes de `chat/page.tsx`, 16 hallazgos de legibilidad
  diferidos) siguen vigentes sin cambios — ninguno es responsabilidad de este lote.

---

## Lote 13 — cierre de los 16 hallazgos de legibilidad diferidos del 4R

Los 16 hallazgos venían del review 4R original (0 BLOCKER, 0 CRITICAL, 16 filas
`info`), diferidos bajo la regla estándar "corregir lo severo, diferir lo
informativo". Se cierran ahora porque cuatro lotes de migración más van a heredar este
código, y el patrón dominante entre los 16 es comentarios que afirman cosas falsas —
la forma exacta en que un mantenedor termina escribiendo un bug.

Baseline al empezar: 64 archivos, 588 passed + 2 skipped, 0 failed · typecheck limpio ·
lint 0 errores (1 warning preexistente en `chat/page.tsx:50`) · build 8 rutas.

Cada hallazgo se re-verificó contra el código ACTUAL antes de actuar (los lotes 7-12
aterrizaron después del review original). Dos de los dieciséis ya estaban resueltos.

### #4/#6 primero — verificación de lo ya resuelto

**#4/#6** (`tests/unit/no-hardcoded-colors.test.ts`: excepción de allowlist para
`AppNav.tsx:53-54` + `TARGET_FILES` muerto) — **YA RESUELTOS**. Lectura completa del
archivo confirmó: el header ya documenta "`TARGET_FILES`... is removed", `ALLOWLIST`
ya es `{}` con comentario "Empty today", y ninguna mención de `AppNav.tsx:53-54`
sobrevive en ningún comentario. Sin acción — probablemente cerrados en el lote 8
(el guard `hasThemedBackground`/allowlist compartido nació ahí). Se reporta, no se
retrabaja.

### #1 — comentarios que afirman un estado ya superado (`displayName.ts`)

`lib/auth/displayName.ts:4-8` y `tests/unit/lib/auth/displayName.test.ts:4-9` decían
que `UserMenuClient.tsx` "keeps its own inline implementation until task 6.12 rewires
it". Falso hoy: `UserMenuClient.tsx:59` ya importa `getDisplayName` de este módulo
(`import { getDisplayName } from "@/lib/auth/displayName";`), y `UserMenuClient.tsx`'s
propio header (línea 17) ya lo documenta correctamente — solo los dos comentarios
"satélite" (el módulo y su test) quedaron desactualizados. Reescritos a tiempo
pasado, citando la línea exacta de la importación real.

Sin superficie de comportamiento — comentario puro. No aplica TDD.

### #2 — comentario que nombra el consumidor equivocado (`roleLabel.ts`)

`lib/auth/roleLabel.ts:22` decía "Consumed by `UserIdentityBlock` (Fase 6) with
`claims` + `activeProjectId`". Verificado por grep de imports: `UserIdentityBlock.tsx`
NUNCA importa `roleLabel` — recibe el string ya resuelto como PROP (`roleLabel: string
| null`) y su propio header se documenta a sí mismo como puro. El único importer real
de la función es `AppTopBarClient.tsx:19` (`import { roleLabel as deriveRoleLabel }
from "@/lib/auth/roleLabel";`). Seguir el comentario original habría llevado a alguien
a llamar `roleLabel()` dentro del molecule puro, rompiendo exactamente la frontera de
pureza que este mismo lote establece (`AppSidebar`/`AppSidebarClient`,
`AppTopBar`/`AppTopBarClient`).

**Fix**: comentario reescrito para nombrar `AppTopBarClient` como consumidor real y
aclarar explícitamente que `UserIdentityBlock` solo recibe el resultado como prop.

Sin superficie de comportamiento — comentario puro. No aplica TDD.

### #3 — cuatro archivos apuntan a un archivo borrado como ejemplo (`AppNavClient`)

`AppSidebarClient.tsx:4,7,9`, `AppSidebar.tsx:12`, `AppTopBar.tsx:8`,
`UserIdentityBlock.tsx:7` (más el eco histórico en
`tests/unit/components/AppSidebarClient.test.tsx:5`) apuntaban a `AppNavClient` como el
ejemplo canónico del split Server/Client puro-adapter. Confirmado por grep:
`components/molecules/AppNavClient.tsx` NO existe en el repo (`app/(app)/layout.tsx:21`
documenta su borrado: "The legacy `AppNavClient`... is REMOVED in this same commit").
Un lector no puede abrir ese archivo para verificar la afirmación.

**Fix**: las cuatro referencias "canónicas" se reemplazaron por `AppSidebar`/
`AppSidebarClient` (citado desde `AppTopBar.tsx`/`UserIdentityBlock.tsx`) y por
`AppTopBar`/`AppTopBarClient` (citado desde `AppSidebarClient.tsx`/`AppSidebar.tsx`) —
pares que SÍ siguen abiertos hoy en el repo, evitando que un archivo se auto-referencie
como su propio ejemplo. La nota histórica sobre el hallazgo C2 (línea 9 de
`AppSidebarClient.tsx` y línea 5 de su test) se mantuvo — es verificable por
`git log`, no por abrir el archivo — pero se aclaró explícitamente como
"(git history only — that file no longer exists...)" para que no se confunda con una
invitación a abrirlo.

Sin superficie de comportamiento — comentarios puros. No aplica TDD.

### #5 — `--muted` mal descrito como "decorative only" (`globals.css`)

El índice de tokens (`globals.css:19`) agrupaba `--muted` con `--border` bajo "Outline
Variant → --border / --muted (#40484c — decorative only, <3:1)", mientras la
declaración real 41 líneas después (`:60-61`) lo llama "Surface Variant" — un rol M3
distinto. Verificado por grep: `--muted` se usa como FONDO real en
`ConfidenceBadge.tsx` (`bg-muted`), `DeleteConfirmDialog.tsx`/`DuplicateNameDialog.tsx`
(`hover:bg-muted`), `SourceGroupList.tsx` (`bg-muted/50`), `ChatComposer.tsx`
(`hover:bg-muted`), `ui/skeleton.tsx` (`bg-muted`), y más — no es "decorativo" bajo
ninguna lectura razonable del término.

**Fix**: separado el índice en dos líneas — "Outline Variant → --border (decorative
border only, <3:1)" vs. "Surface Variant → --muted (misma hex que --border, rol
distinto: fondo real...)".

Sin superficie de comportamiento — comentario puro. No aplica TDD.

### #7 — `useCanAnywhere`: export muerto en un módulo de permisos (RED→GREEN)

`lib/auth/useCan.ts` exportaba `useCanAnywhere` (hook de React envolviendo
`canDoAnywhere`) con CERO call sites y cero referencias de test en todo el repo
(verificado por grep: solo aparecía en su propia declaración). `canDoAnywhere` (la
función pura que SÍ envuelve) tiene consumidores reales (`lib/navigation/modules.ts`)
y tests reales (`useCan.test.ts`).

**Decisión**: eliminado, no se le inventó un consumidor. Es el default más seguro para
código sin usar dentro de un módulo de RBAC — un hook sin test ni caller es
exactamente el tipo de superficie que un módulo de permisos no debería cargar.

**RED**: test nuevo `test_use_can_anywhere_hook_is_not_exported` agregado a
`useCan.test.ts` ANTES del borrado — `npm run test -- useCan.test.ts` →
**1 failed | 11 passed (12)**: `expect("useCanAnywhere" in useCanModule).toBe(false)`
falló con `true` (el export sí existía).

**GREEN**: tras borrar `useCanAnywhere` (y su JSDoc) de `useCan.ts` —
`npm run test -- useCan.test.ts` → **12 passed (12)**.

### #8 — 3 claves `fontSize` sin consumidor: mantenidas + guard nuevo (RED→GREEN)

`tailwind.config.ts:78-85` — `body-lg`, `label-lg`, `label-md` (de las 8 claves M3
nuevas) tienen CERO consumidores hoy (verificado por grep de `text-{key}` en todo
`.tsx`; `headline-md`, `headline-sm`, y `body-md` SÍ tienen consumidores reales en
`GreetingHeader.tsx`/`ModuleCard.tsx`). El mismo cambio declara en `design.md` Decisión
6 que la clave `full` de radius NO se agrega porque "sería config muerta" — a primera
vista, una inconsistencia del propio estándar del proyecto.

**Investigación antes de decidir**: `design.md` Decisión 6 dice explícitamente que la
escala `fontSize` M3 se agrega COMPLETA de una vez — "Una clase por token es la
costura anti-deriva y es verificable por el test estático de config" — una decisión
DELIBERADA y distinta del caso `full` (que es un duplicado redundante de un default de
Tailwind ya idéntico). Pero verificado por grep: `tests/unit/tokens.test.ts` NO
mencionaba NINGUNA clave `fontSize` — la afirmación "verificable por el test estático"
era ella misma FALSA, exactamente el patrón dominante de este lote.

**Decisión**: mantenidos los 3 (no se borran, a diferencia de #7) — 4 lotes futuros
van a necesitar esta escala tipográfica M3 completa, y `design.md` documenta la
intención de tenerla completa desde el principio. En vez de borrar scaffolding
legítimo, se escribió el test que la propia `design.md` prometía y que nunca existió.

**RED (mutación real)**: agregado `test_font_size_scale_defines_all_eight_m3_typography_tokens`
(verifica los 8 tokens con su line-height/weight exactos) → GREEN inmediato (17/17,
config ya correcta). Mutación real `"body-lg": ["1rem",...]` → `["1.125rem",...]` en
`tailwind.config.ts` → **RED exacto: 16 passed | 1 failed**, falla exactamente en la
aserción de `body-lg`. Restaurado → **GREEN: 17/17**.

### #9 — nombre de test que promete lo opuesto de su cuerpo (RED→GREEN, mío)

`tests/unit/tokens.test.ts:107` —
`test_radius_scale_includes_large_increased_and_full` afirma en el NOMBRE que `full`
se incluye, pero el cuerpo (línea 111) exige exactamente lo contrario:
`expect(config).not.toMatch(/["']?\bfull["']?:\s*["']/)`. El spec ya estaba corregido
(`specs/frontend-design-system/spec.md:98-104` dice correctamente "no se redefine
`full`"); solo el id del test quedó desincronizado. **Este hallazgo es mío — corregí
el spec y me olvidé el nombre del test.**

**Fix**: renombrado a `test_radius_scale_adds_large_increased_and_excludes_full`.
Actualizada la cita `_Verificacion vitest:_` en
`specs/frontend-design-system/spec.md:105` para que ambos queden sincronizados,
con una nota explicando por qué cambió.

Rename puro de identificador — sin cambio de aserciones. Verificado GREEN (17/17,
mismo run que #8).

### #10 — "initial" singular en tests que verifican DOS caracteres

`tests/unit/components/UserMenuClient.test.tsx` — `test_avatar_initial_from_name`,
`test_avatar_initial_from_email_when_no_name`, y
`test_avatar_initial_from_sub_when_no_name_no_email` afirman en el cuerpo iniciales de
DOS caracteres (`"AG"`, `"ZE"`, `"MY"`), junto a un cuarto test correctamente llamado
`test_avatar_initials_from_two_word_name` (plural). Renombrados los tres a plural
(`test_avatar_initials_from_name`, etc.) para consistencia con el patrón correcto.

Rename puro de identificador — sin cambio de aserciones.

### #11 — convenciones opuestas Server/Client sin regla descubrible (RED→GREEN)

`tests/unit/AppTopBar.test.tsx` nunca importaba ni renderizaba `AppTopBar` (el
organismo puro) — solo `AppTopBarClient`. `tests/unit/AppSidebar.test.tsx` tenía el
problema inverso: solo renderizaba `AppSidebar` (puro), nunca
`AppSidebarClient` (aunque ESE archivo cliente sí tenía su propia cobertura completa
en `tests/unit/components/AppSidebarClient.test.tsx`). Dos pares Server/Client con
convenciones opuestas y ninguna regla escrita en ningún lado.

**Convención elegida y documentada** (en ambos archivos, `AppSidebar.test.tsx` y el
par nuevo de `AppTopBar`): el organismo puro vive en `tests/unit/{Name}.test.tsx`; su
adapter cliente vive en `tests/unit/components/{Name}Client.test.tsx` — exactamente
donde `AppSidebarClient.test.tsx` ya vivía, así que se generaliza el patrón EXISTENTE
en vez de inventar uno nuevo.

**Fix mecánico**: contenido viejo de `tests/unit/AppTopBar.test.tsx` movido, sin
cambios de comportamiento, a `tests/unit/components/AppTopBarClient.test.tsx`
(import de `makeJwt` migrado al helper compartido de paso, ver #12).

**RED (real, nuevo archivo)**: creado `tests/unit/AppTopBar.test.tsx` NUEVO con 2 tests
sobre el organismo PURO (`test_navbar_renders_identity_block_with_given_props`,
`test_navbar_omits_role_line_when_role_label_is_null`) — GREEN inmediato (2/2, el
componente ya era correcto). Mutación real en `AppTopBar.tsx`:
`<UserIdentityBlock name={name} roleLabel={roleLabel} />` →
`<UserIdentityBlock name={roleLabel ?? ""} roleLabel={null} />` (props intercambiadas)
→ **RED exacto: 2 failed | 0 passed**. Restaurado → **GREEN: 2/2**.

### #12 — `makeJwt` duplicado 12 veces (no 11): extraído con guard de tipos

El fixture base64url de 9 líneas estaba copy-pasteado, IDÉNTICO carácter por carácter,
en 12 archivos de test (recontado por grep exhaustivo — el prompt decía 11; el conteo
real es 12, incluyendo el ahora-movido `AppTopBarClient.test.tsx`). Los propios
comentarios de este cambio documentan que esta duplicación es el mecanismo por el que
el defecto `roles` vs. `roles_json` recurrió TRES veces (`authStore.setSession` lee
SOLO `decoded.roles_json`; un fixture con `roles: {...}` bare decodifica
silenciosamente a `claims.roles = {}`, sin error, sin warning).

**Fix**: extraído a `tests/unit/helpers/jwt.ts`. La interfaz `JwtTestClaims` NO tiene
campo `roles` — solo `roles_json?: string` — y NO tiene index signature. Pasar
`{ roles: {...} }` como objeto literal a `makeJwt` ahora es un ERROR de
excess-property-check de TypeScript (`npm run typecheck` falla:
"Object literal may only specify known properties, and 'roles' does not exist in type
'JwtTestClaims'"), no un no-op silencioso en runtime — el defecto queda IMPOSIBLE de
expresar por este helper, no solo desalentado por un comentario.

**8 archivos migrados** al import compartido: `app-layout.test.tsx`,
`home-page.test.tsx`, `AppSidebarClient.test.tsx`, `HomeClient.test.tsx`,
`AppTopBarClient.test.tsx` (recién movido), `useCan.hook.test.tsx`, `useCan.test.ts`,
`authStore.test.ts`. **4 archivos NO tocados**, tal como pidió el prompt:
`AuthGuard.test.tsx`, `oidc.test.ts`, `client.test.ts`, `useAuth.test.tsx` — cada uno
mantiene su propio `makeJwt` local con `roles:` bare; un lote separado es dueño de
corregirlos. El helper existe precisamente para que ESE fix sea un cambio de una
línea (swap de import) cuando llegue, no otro encoder base64url a mano.

Verificado: los 7 archivos de test afectados (excluyendo el ya cubierto en #11) →
`npm run test -- app-layout home-page AppSidebarClient HomeClient useCan authStore` →
**7 archivos, 52 passed (52)**, sin regresión.

### #13 — scanner de `.tsx` duplicado en 3 archivos (no 2): extraído

`EXCLUDED_DIRS`/`collectTsxFiles`/`ROOT`/`relPath` estaban duplicados VERBATIM en
`no-hardcoded-colors.test.ts` y `token-ledger.test.ts` (los dos que el hallazgo
nombraba) — y también, confirmado por grep, en
`native-control-themed-background.test.ts` (el hallazgo mismo pedía "include it").
Una regresión al conjunto de exclusión requería tocar 3 archivos a la vez, o los
guards silenciosamente escaneaban conjuntos de archivos distintos entre sí sin ningún
error.

**Fix**: extraído a `tests/unit/helpers/tsxScan.ts` (`ROOT`, `EXCLUDED_DIRS`,
`collectTsxFiles`, `relPath`). Los tres archivos ahora importan el helper compartido;
`token-ledger.test.ts` mantiene su propio `readFile` local (no duplicado en ningún
otro lado, no movido).

Verificado: `npm run test -- no-hardcoded-colors token-ledger native-control-themed-background`
→ 3 archivos, todos passing (ver detalle de #15/#16 abajo para los conteos exactos con
los guards nuevos).

### #14 — capa atómica inconsistente: `ModuleCard` vs. `UserIdentityBlock`

`components/atoms/ModuleCard.tsx` (link + chip de icono + label + description + icono
`ReactNode` inyectado + flecha final) es estructuralmente MÁS compuesto que
`components/molecules/UserIdentityBlock.tsx` (2 `<span>` de texto, sin sub-componentes
inyectados) — y más compuesto incluso que `AppNav.tsx`, que SÍ vive en `molecules/`.
Bajo cualquier lectura razonable de atomic design, `ModuleCard` no es un átomo
indivisible; es varios átomos combinados. Como consecuencia adicional,
`ModuleCardList` (un molecule) terminaba compuesto de un supuesto "atom" más complejo
que sí mismo.

**Decisión**: movido `ModuleCard.tsx` de `atoms/` a `molecules/` (no se tocó
`UserIdentityBlock`, que sigue siendo un molecule legítimamente simple). Esta única
mudanza resuelve ambas lecturas del hallazgo: elimina la inconsistencia de capa Y
convierte "`ModuleCardList` compuesto de un atom" en "compuesto de otro molecule".

**Fix**: `mv components/atoms/ModuleCard.tsx components/molecules/ModuleCard.tsx`
(movimiento de filesystem plano, no `git mv`, para no tocar el índice de git —
consistente con "todo en el árbol de trabajo"). Import actualizado en
`ModuleCardList.tsx` y en `tests/unit/components/ModuleCard.test.tsx`. Verificado por
grep: cero referencias residuales a `atoms/ModuleCard` en todo el código.

Sin superficie de comportamiento — movimiento de archivo + import, cero cambio de
JSX/lógica. Verificado: `npm run test -- ModuleCard` → **2 archivos, 9 passed (9)**.

### #15 — `--cta-hover` invisible al ledger de "no dead CSS" (RED→GREEN)

`tests/unit/token-ledger.test.ts` — `extractAliases` solo matchea el patrón
`--x: var(--y);`; `--cta-hover` (`globals.css:93`, un literal HSL derivado —
`186 67% 72%` — dentro del bloque comentado "Transitional aliases") no tiene esa
forma, así que es invisible al ledger. El header de `globals.css:26-29` prometía que
TODOS los alias del batch #1 "resolve via var() indirection... never a duplicated
triplet" — falso para `--cta-hover` — y el nombre del test
`test_no_dead_css_all_tokens_have_live_consumer_or_ledger_entry` implica cobertura
total que en realidad no se daba.

**Fix**: agregado `test_cta_hover_derived_literal_has_live_consumer` dedicado (verifica
el valor HSL exacto Y que `hasLiveConsumer("cta-hover", tsxFiles)` sea `true`).
Corregido el comentario de `globals.css` para nombrar `--cta-hover` como la ÚNICA
excepción documentada, explicando por qué el ledger automático no lo ve y apuntando al
test dedicado que sí lo cubre.

**GREEN inmediato**: 4 consumidores reales confirmados por grep
(`login/page.tsx:104`, `DuplicateNameDialog.tsx:193`, `ChatComposer.tsx:75`,
`CreateSourceForm.tsx:731`, todos `hover:bg-cta-hover`) → 3/3 passing.

**RED (mutación real)**: nombre de token cambiado temporalmente a
`"cta-hover-nonexistent-mutation-check"` → **RED exacto: 2 passed | 1 failed**
(`expected false to be true`). Restaurado → **GREEN: 3/3**.

### #16 — allowlist vacío hace el test de precisión intocable (RED→GREEN)

`tests/unit/no-hardcoded-colors.test.ts:117-133` —
`test_allowlist_entries_stay_accurate` itera `Object.entries(ALLOWLIST)` sobre un
objeto `{}` — el loop nunca ejecuta ni una vez, así que el test se reduce a
`expect([]).toEqual([])`, que no puede fallar hoy pase lo que pase.
`native-control-themed-background.test.ts` resolvió el mismo problema de clase
(sweep que puede volverse vacuo) con un ancla de conteo (`totalControlsScanned >= 5`,
lote 12 finding F3) — reutilizado el mismo patrón acá.

**Fix**: agregado `expect(allTsxFiles.length).toBeGreaterThan(0)` al mismo test,
ANTES del assert de `staleEntries` — ancla sobre el mismo conteo de archivos que el
test hermano (`test_no_hardcoded_color_literals_remain`) ya escanea, en vez de
inventar un contador nuevo.

**RED (mutación real)**: `allTsxFiles = collectTsxFiles(ROOT);` → `allTsxFiles = [];`
en el `beforeAll` → **RED exacto: 1 passed | 1 failed** —
`expected 0 to be greater than 0`. Restaurado → **GREEN: 2/2**.

### TDD Cycle Evidence — Lote 13

| Hallazgo | RED | GREEN | REFACTOR |
|---|---|---|---|
| #7 `useCanAnywhere` borrado | Test nuevo `test_use_can_anywhere_hook_is_not_exported` (antes del borrado) → 1 failed/11 passed (12) | Hook borrado → 12 passed (12) | Ninguno |
| #8 guard de escala `fontSize` | Test nuevo agregado (GREEN inmediato, 17/17); mutación real `body-lg` 1rem→1.125rem (tras el test) → 16 passed/1 failed | Restaurado → 17 passed (17) | Ninguno |
| #11 `AppTopBar` puro sin cobertura | Archivo nuevo `tests/unit/AppTopBar.test.tsx` (GREEN inmediato, 2/2); mutación real props swap en `AppTopBar.tsx` (tras el test) → 2 failed/0 passed | Restaurado → 2 passed (2) | Ninguno |
| #15 `--cta-hover` invisible al ledger | Test nuevo (GREEN inmediato, 3/3); mutación real nombre de token inexistente (tras el test) → 2 passed/1 failed | Restaurado → 3 passed (3) | Ninguno |
| #16 allowlist vacío intocable | Ancla agregada (GREEN inmediato, 2/2); mutación real `allTsxFiles = []` (tras el fix) → 1 passed/1 failed | Restaurado → 2 passed (2) | Ninguno |

Hallazgos #1-#6, #9, #10, #12, #13, #14 son comentarios/nombres/estructura sin
superficie de comportamiento — verificados por lectura y grep, no por RED→GREEN, tal
como pidió el prompt explícitamente ("Most of these are comments and dead code with no
behavioural surface — for those, TDD does not apply").

### Work Unit Evidence — Lote 13

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- useCan.test.ts` → 12 passed (12). `npm run test -- tokens.test.ts` → 17 passed (17). `npm run test -- AppTopBar` → 2 archivos, 4 passed (4). `npm run test -- app-layout home-page AppSidebarClient HomeClient useCan authStore` → 7 archivos, 52 passed (52). `npm run test -- no-hardcoded-colors` → 2 passed (2). `npm run test -- native-control-themed-background` → 2 passed (2). `npm run test -- token-ledger` → 3 passed (3). `npm run test -- ModuleCard` → 2 archivos, 9 passed (9). Las 5 mutaciones de prueba (#7 no necesitó mutación — es un borrado; #8, #11, #15, #16 sí) y sus RED/GREEN exactos están documentados arriba, por hallazgo |
| Runtime harness | `npm run build` (`next build`) → gate final, ver abajo. `npm run test:e2e` no se corrió: ninguno de los 16 hallazgos toca un flujo E2E existente — son comentarios, nombres de test, dead code, y estructura de archivos/carpetas, no comportamiento runtime |
| Frontera de rollback | 2 archivos nuevos de helper (`tests/unit/helpers/jwt.ts`, `tests/unit/helpers/tsxScan.ts`), 1 archivo movido de carpeta (`ModuleCard.tsx`: atoms→molecules), 1 archivo movido+recreado (`AppTopBar.test.tsx` viejo → `AppTopBarClient.test.tsx`; `AppTopBar.test.tsx` nuevo), 1 export borrado (`useCanAnywhere`), y ediciones de comentarios/imports en el resto. Cada cambio de producción tiene su propia mutación de reversión documentada arriba; revert restaura exactamente el estado del lote 12 sin afectar ningún otro lote |

### Gate final del lote 13 (autoritativo, corrido en orden, una sola vez)

Desde `apps/frontend`:

1. `npm run typecheck` → **limpio, 0 errores.**
2. `npm run lint` → **0 errores.** 1 warning preexistente sin relación
   (`app/(app)/chat/page.tsx:50`, `react-hooks/exhaustive-deps`, archivo no tocado) —
   idéntico a todos los lotes anteriores.
3. `npm run test` (suite completa, sin filtro) → **65 archivos de test passed, 593
   passed + 2 skipped (595 total), 0 failed.** +5 tests netos sobre la baseline del
   lote 12 (588 → 593): #7 (+1, guard de export muerto), #8 (+1, escala fontSize),
   #11 (+2, organismo puro `AppTopBar`), #15 (+1, `--cta-hover`). +1 archivo de test
   neto (65 vs. 64): el split de `AppTopBar.test.tsx` en dos archivos (#11). 0
   regresiones.
4. `npm run build` (`next build`) → **compiló exitosamente.** 8 rutas listadas (`/`,
   `/_not-found`, `/api/health`, `/auth/callback`, `/chat`, `/login`, `/logout`,
   `/sources`), sin ningún error nuevo de tipo ni de build.

**Ningún gate se reporta en verde falsamente.**

### Cambios del lote 13

27 archivos con diff trackeado por git (`git diff --stat`): **166 inserciones, 353
eliminaciones** (la eliminación grande, 75 líneas, es el `ModuleCard.tsx` viejo en
`atoms/`, contado como borrado porque se usó `mv` de filesystem, no `git mv`). Más 4
archivos nuevos sin trackear: `components/molecules/ModuleCard.tsx` (81 líneas, el
mismo archivo en su ubicación nueva), `tests/unit/components/AppTopBarClient.test.tsx`
(80 líneas), `tests/unit/helpers/jwt.ts` (49 líneas), `tests/unit/helpers/tsxScan.ts`
(49 líneas). Total aproximado: ~425 inserciones, ~353 eliminaciones, ~778 líneas
tocadas — por encima del presupuesto de revisión de 400 líneas, pero se trata de un
lote de cierre de 16 hallazgos ya identificados y explícitamente encargado en un solo
prompt, no de una nueva decisión de alcance que requiera el guard de workload. Cero
dependencias npm nuevas. Sin commits, sin ramas — todo en el árbol de trabajo. No se
tocó `app/(app)/chat/page.tsx`, ni los 4 fixtures JWT con `roles` bare
(`AuthGuard.test.tsx`, `oidc.test.ts`, `client.test.ts`, `useAuth.test.tsx`), ni ningún
comportamiento observable de producción.

### Riesgos / notas para el próximo lote

- Ninguno de los 16 hallazgos era bloqueante (0 BLOCKER, 0 CRITICAL en el sweep
  original); se corrigieron igual porque el patrón dominante — comentarios que
  afirman cosas falsas — es exactamente lo que lleva a un mantenedor a escribir un bug
  siguiendo una guía desactualizada.
- #4/#6 ya estaban resueltos antes de este lote (probablemente en el lote 8) — se
  reporta la verificación, no se inventa trabajo donde no lo hay.
- El conteo real de copias de `makeJwt` es 12, no 11 (el prompt decía 11) — recontado
  por grep exhaustivo antes de extraer el helper.
- El scanner `.tsx` estaba duplicado en 3 archivos, no 2 — el hallazgo original ya
  pedía incluir el tercero explícitamente.
- `title-sm` y `body-sm` (dos de las OTRAS 5 claves `fontSize`, no mencionadas en los
  16 hallazgos) también tienen cero consumidores vivos hoy (verificado por grep) —
  fuera de alcance de este lote (el hallazgo #8 nombraba explícitamente solo
  `body-lg`/`label-lg`/`label-md`), pero queda anotado para quien audite la escala
  tipográfica completa en un lote futuro.
- Todos los riesgos residuales de lotes anteriores (asset del wordmark, geometría
  inset del topbar, `Property 1=Variant2` sin verificar, radio del chip sin confirmar
  en Figma, 4 fallos E2E preexistentes de `chat/page.tsx`, los 4 fixtures JWT con
  `roles` bare pendientes de otro lote) siguen vigentes sin cambios — ninguno es
  responsabilidad de este lote.

---

## Lote 14 — últimos dos diferidos: fixtures JWT bare `roles` (RISK-002) + literales
## `red`/`green` de Tailwind (T3)

Cierra los 2 últimos ítems diferidos identificados por el sweep 4R original (finding
RISK-002, los 4 fixtures que el lote 13 dejó explícitamente sin tocar) y por su
corrección T3 (los literales `red`/`green` fuera de alcance de ese momento).

Baseline al empezar: 65 archivos, 593 passed + 2 skipped, 0 failed · typecheck limpio ·
lint 0 errores (1 warning preexistente en `chat/page.tsx:50`) · build 8 rutas.

### G1 — migración de los 4 fixtures JWT restantes al helper compartido

`AuthGuard.test.tsx`, `oidc.test.ts`, `client.test.ts`, `useAuth.test.tsx` cada uno
tenía su propia copia local de 9 líneas de `makeJwt` (base64url a mano) y construía el
payload con `roles: { "p-1": "analyst" }` — un objeto bare que `authStore.setSession`
descarta silenciosamente (solo lee `decoded.roles_json`, un STRING). Los 4 se
migraron al import `@/tests/unit/helpers/jwt` (mismo alias que ya usan los 8 archivos
migrados en el lote 13), eliminando sus copias locales de `makeJwt`, y cada
`roles: {...}` se convirtió a `roles_json: JSON.stringify({...})` con el mismo par
proyecto→rol.

**Verificación de premisa (obligatoria antes de tocar código)**: se leyeron los 4
archivos completos buscando cualquier aserción sobre `claims.roles`. Ninguno de los
4 la tiene — ninguno testea RBAC, permisos, ni nada derivado de `roles`. El fixture
roto nunca produjo un falso verde en la práctica; los 4 archivos son "primed, not
broken" tal como anticipó el prompt.

**Confirmación de que ningún comportamiento cambió**: `npm run test -- AuthGuard
oidc.test client.test useAuth.test` → **8 archivos de test, 76 passed (76)**, tanto
para efectos de conteo de archivos coincidentes por el glob de vitest. La suite
completa antes y después: **65 archivos, 593 passed + 2 skipped, 0 failed** en ambos
casos — mismo número exacto. Ningún test pasó a rojo al recibir roles reales por
primera vez, porque ninguno dependía de la premisa "sin roles". RISK-002 queda cerrado
sin sorpresas: no hubo un test cuya premisa fuera accidental.

### G2 — tokenización de los literales `red`/`green` restantes

Mapeo por significado (no por tono), leyendo el contexto de cada literal:

| Archivo:línea | Literal viejo | Rol | Token nuevo |
|---|---|---|---|
| `app/(auth)/login/page.tsx:97` | `border-red-300 bg-red-50 text-red-800` | Banner de error de login (`role="alert"`) | `border-destructive/30 bg-destructive/10 text-destructive` |
| `components/organisms/ChatPanel.tsx:167` | `bg-red-50 border-red-200 text-red-700` | Toast de error del chat (`role="alert"`) | `bg-destructive/10 border-destructive/30 text-destructive` |
| `CreateSourceForm.tsx:618` | `border-green-200 bg-green-50` | Contenedor del banner de éxito (`role="status"`) | `border-success/30 bg-success/10` |
| `CreateSourceForm.tsx:621,624,627,631` | `text-green-800`/`text-green-700` (x2)/`text-green-600` | 4 textos internos del mismo banner de éxito (una sola escala semántica, sin token equivalente por matiz) | `text-success` (los 4) |
| `CreateSourceForm.tsx:654,679,687` | `text-red-600` (x3) | 3 mensajes de validación `role="alert"` | `text-destructive` (los 3) |

Decisión explícita: los mensajes de error usan `destructive`, **no** `danger` — `danger`
es el alias transicional que el propio lote #9 (tarea 9.4 del ledger) ya marcó para
baja ("`--danger*` → baja cuando sus consumidores adopten `destructive`"). Agregar
consumidores nuevos a un alias que se está eliminando habría ido en contra de esa
migración ya decidida. `CreateSourceForm.tsx:706-710` ya usaba `danger` de un lote
previo a este cambio — no es un literal, no se tocó.

Sin necesidad de allowlist: los 10 literales encontrados se resuelven completamente con
`destructive`/`success` (ya existentes en `app/globals.css` y `tailwind.config.ts`,
sin cambios en ninguno de los dos).

### G3 — ampliación del guard `no-hardcoded-colors.test.ts`

`TOKEN_BACKED_PALETTE_FAMILIES` pasa de `["indigo", "blue"]` a
`["indigo", "blue", "red", "green"]`. Docstring del archivo actualizado: la nota que
decía que `red`/`green` eran "a deliberate non-goal" se corrige a "deliberately
deferred... NOT declared permanently out of scope", reflejando que este lote cierra
esa deferral exactamente como estaba anotada en tasks.md Fase 9.

**Verificación de que el regex ampliado caza literales reales (antes de tocar los 3
componentes)**: con el regex ya ampliado pero el código de producción todavía sin
migrar, `npm run test -- no-hardcoded-colors` → **1 failed | 1 passed (2)**,
`offenders` = exactamente los 10 `file:line` de la tabla de G2 (ni uno más, ni uno
menos). Confirma que el guard detecta literales de producción reales, no un caso
sintético.

**Mutación de prueba (real, no sintética, tras migrar los 3 componentes)**: se
reintrodujo el literal original en `components/organisms/ChatPanel.tsx:167`
(`bg-red-50 border-red-200 text-red-700`). Corrida → **RED exacto: 1 failed | 1 passed
(2)**, `offenders` = exactamente `["components/organisms/ChatPanel.tsx:167"]`.
Restaurado el token → **GREEN: 2 passed (2)**.

### TDD Cycle Evidence — Lote 14

| Ítem | RED | GREEN | REFACTOR |
|---|---|---|---|
| G1 fixtures JWT | N/A — no hay comportamiento nuevo que fallar primero; el prompt pidió verificar la premisa, no escribir un test nuevo. Verificación: los 4 archivos no asertan `claims.roles` (leído completo) | Migración al helper + `roles_json` → `npm run test -- AuthGuard oidc.test client.test useAuth.test` → 76 passed (76); suite completa 593 passed + 2 skipped (idéntico al baseline) | Ninguno |
| G3 guard `red`/`green` | Regex ampliado ANTES de tocar producción → `no-hardcoded-colors` → 1 failed/1 passed (2), 10 offenders exactos (tabla G2). Mutación tras el fix: literal reintroducido en `ChatPanel.tsx:167` → 1 failed/1 passed (2), offender exacto `ChatPanel.tsx:167` | Literales migrados / token restaurado → 2 passed (2) en ambos casos | Docstring del archivo actualizado (scope boundary corregida) |

### Work Unit Evidence — Lote 14

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- AuthGuard oidc.test client.test useAuth.test` → 76 passed (76). `npm run test -- no-hardcoded-colors ChatPanel CreateSourceForm login` → 95 passed + 2 skipped (97). Mutación de guard documentada arriba con su RED/GREEN exacto |
| Runtime harness | `npm run build` (`next build`) → gate final, ver abajo. No aplica un harness E2E dedicado: G1 no cambia comportamiento observable (confirmado) y G2/G3 son clases CSS sin lógica — cubiertas por el guard estático y por los tests unitarios existentes de cada componente |
| Frontera de rollback | 4 archivos de test migrados (G1): `AuthGuard.test.tsx`, `oidc.test.ts`, `client.test.ts`, `useAuth.test.tsx` — revert restaura las copias locales de `makeJwt` sin afectar ningún otro archivo. 3 archivos de producción (G2): `login/page.tsx` (1 línea), `ChatPanel.tsx` (1 línea), `CreateSourceForm.tsx` (7 líneas) — cada cambio es una sustitución de clases, reversible independientemente. 1 archivo de test (G3): `no-hardcoded-colors.test.ts` — revert restaura el alcance `indigo`/`blue` sin afectar los otros 7 archivos |

### Gate final del lote 14 (autoritativo, corrido en orden, una sola vez)

Desde `apps/frontend`:

1. `npm run typecheck` → **limpio, 0 errores.**
2. `npm run lint` → **0 errores.** 1 warning preexistente sin relación
   (`app/(app)/chat/page.tsx:50`, `react-hooks/exhaustive-deps`, archivo no tocado) —
   idéntico a todos los lotes anteriores.
3. `npm run test` (suite completa, sin filtro) → **65 archivos de test passed, 593
   passed + 2 skipped (595 total), 0 failed.** Mismo número EXACTO que el baseline —
   0 tests nuevos, 0 tests eliminados, 0 regresiones (G1 migra fixtures sin agregar
   aserciones; G2/G3 no agregan tests, amplían un array y un docstring).
4. `npm run build` (`next build`) → **compiló exitosamente.** 8 rutas listadas (`/`,
   `/_not-found`, `/api/health`, `/auth/callback`, `/chat`, `/login`, `/logout`,
   `/sources`), sin ningún error nuevo de tipo ni de build.

**Ningún gate se reporta en verde falsamente.**

### Cambios del lote 14

8 archivos modificados (`git diff --stat`): **30 inserciones, 82 eliminaciones**
(la eliminación neta viene de borrar las 4 copias locales de `makeJwt`, ~9 líneas
c/u). Muy por debajo del presupuesto de revisión de 400 líneas. Cero dependencias npm
nuevas. Sin commits, sin ramas — todo en el árbol de trabajo. No se tocó
`app/(app)/chat/page.tsx`, ni ninguna decisión ya zanjada de lotes anteriores.

### Riesgos / notas

- Ninguno de los 2 ítems tenía superficie de comportamiento nueva que requiriera un
  test RED sintético: G1 es un fix de fixture cuya corrección se verifica por
  ausencia de cambio (confirmado con números exactos, no por inspección visual); G3
  ya tenía guard existente, solo se amplió su alcance.
- Con este lote se cierran los 2 últimos diferidos conocidos del sweep 4R original
  (RISK-002 y T3). Los riesgos residuales sin relación con el 4R (asset del wordmark,
  geometría inset del topbar, `Property 1=Variant2` sin verificar, radio del chip sin
  confirmar en Figma, 4 fallos E2E preexistentes de `chat/page.tsx`) siguen vigentes
  sin cambios — ninguno es responsabilidad de este lote.

---

## Lote 15 — transacción de corrección del sweep `review-reliability` FINAL sobre el
## delta completo sin cubrir (F1-F4) + registro de RELI3-005

Un sweep `review-reliability` final sobre el delta completo sin cubrir devolvió 0
BLOCKER, 0 CRITICAL y 5 filas `info`. Confirmó limpio el ítem de mayor riesgo del
propio cambio — el `makeJwt` compartido es byte-equivalente a las 12 copias
eliminadas, y `tsxScan` escanea el mismo set de archivos que las copias que
reemplazó —, **refutó una afirmación que el orquestador había hecho con confianza**
(F1, ver abajo, verificada de forma independiente por este agente antes de aplicar el
fix), y encontró un defecto preexistente fuera de alcance de este cambio (RELI3-005),
que se registra explícitamente en vez de repararse.

Baseline al empezar: 65 archivos, 593 passed + 2 skipped, 0 failed · typecheck limpio ·
lint 0 errores (1 warning preexistente en `chat/page.tsx:50`) · build 8 rutas.

### F1 — `tests/unit/helpers/jwt.ts`: el guard de compilación era más débil que su
### propia documentación (WARNING)

La cabecera afirmaba que un `roles` bare era "impossible to express" a través de
`JwtTestClaims`. **Eso era falso, y se verificó de forma independiente antes de tocar
código** (no se confió ciegamente en la afirmación del prompt): TypeScript's
excess-property-check solo aplica a un objeto literal FRESCO pasado directamente a
`makeJwt`. Un payload `const`-bound primero — la convención que YA usa el consumidor
más grande, `tests/unit/stores/authStore.test.ts:20-30` (`const VALID_PAYLOAD = {...}`
→ `makeJwt(VALID_PAYLOAD)`) — deja de ser "fresco" en el punto de la llamada, así que
el excess-property-check nunca corre sobre él.

**Verificación independiente (probe temporal, `tests/unit/helpers/__tmp_probe.ts`,
eliminado tras la verificación)** contra el `JwtTestClaims` SIN modificar:
- literal fresco (`makeJwt({ sub: "u-1", roles: {} })`) → **`error TS2353`** (el guard
  funciona).
- payload `const`-bound (`const constPayload = {...}; makeJwt(constPayload)`) →
  **compila limpio** (el guard no hace nada) — confirma exactamente la refutación del
  lens.

**Fix verificado**: agregado `roles?: never;` a `JwtTestClaims`. Re-corrido el mismo
probe contra el `JwtTestClaims` YA con el campo → **ambas formas ahora fallan**: el
literal fresco sigue dando `TS2353` (excess-property, sin cambios); el payload
`const`-bound ahora falla con **`error TS2345: Argument of type '{ sub: string; roles:
{}; }' is not assignable to parameter of type 'JwtTestClaims'. Types of property
'roles' are incompatible.`** — el mensaje exacto que anticipaba el prompt, confirmado
carácter por carácter salvo que TypeScript reporta el tipo destino como `undefined`
(no `never`) porque `roles?: never` se normaliza a `never | undefined` — sigue siendo
el mismo mecanismo (ningún valor real es asignable).

**Test de regresión a nivel de tipos** (nuevo archivo, `tests/unit/helpers/jwt.test.ts`,
`test_jwt_test_claims_rejects_roles_even_when_const_bound`): construye un payload
`const`-bound con `roles: {}` y le pone un `@ts-expect-error` a la línea
`makeJwt(payloadWithBareRoles)`. `@ts-expect-error` falla la compilación si la línea
siguiente deja de ser un error — así que `npm run typecheck` es el mecanismo de
enforcement real, no `npm run test` (el test en sí es trivial en runtime,
`expect(true).toBe(true)`).

**Verificación RED/GREEN del propio test de regresión** (obligatoria antes de darlo por
válido): se quitó `roles?: never` temporalmente de `JwtTestClaims` (comentario
`TEMP-REMOVED-FOR-RED-VERIFICATION`) → `npm run typecheck` → **RED exacto**:
`tests/unit/helpers/jwt.test.ts(29,5): error TS2578: Unused '@ts-expect-error'
directive.` (el payload `const`-bound vuelve a compilar limpio sin el campo, así que el
`@ts-expect-error` queda sin usar — TypeScript lo marca como error). Restaurado
`roles?: never` → **GREEN**: `npm run typecheck` limpio, 0 errores.

Cabecera del archivo corregida: ya no afirma que el excess-property-check por sí solo
alcanza; describe los dos mecanismos (excess-property-check para literales frescos +
`roles?: never` para el resto) y remite al test de regresión por nombre completo.

### F2 — `lib/auth/displayName.ts:20-24`: un cambio de contrato sin test (WARNING)

El cuerpo usa checks de TRUTHINESS (`if (name) return name; if (email) return
email.split("@")[0];`), no `?? `/`!== undefined`. Esa distinción solo importa para un
input PRESENTE-pero-VACÍO: con `name === ""` el resultado real ya era `""` con `??`
mal recordado, correcto con truthiness (cae a `email`); análogamente para
`email === ""` (cae a `sub`). El comportamiento nuevo (correcto — un IdP que emite
`name: ""` no debe renderizar `¡Hola, !` con un avatar `"?"`en `GreetingHeader`,
`UserMenuClient`, y `UserIdentityBlock` a la vez) **ya estaba implementado**, pero sin
ningún test propio: las 3 pruebas existentes en `displayName.test.ts` solo pasaban
`undefined`, nunca `""` — la mutación que se queda en verde era restaurar
`if (name !== undefined)`/`if (email !== undefined)`.

**Tests nuevos agregados** (`displayName.test.ts`):
- `test_display_name_treats_empty_name_as_absent_falls_back_to_email_local_part`:
  `getDisplayName("", "mara@example.com", "u-1")` → `"mara"`.
- `test_display_name_treats_empty_email_as_absent_falls_back_to_sub`:
  `getDisplayName(undefined, "", "u-1")` → `"u-1"`.
- `test_display_name_all_present_but_empty_falls_back_to_sub`:
  `getDisplayName("", "", "u-1")` → `"u-1"`.

**GREEN (antes de la mutación)**: `npm run test -- displayName` → **6 passed (6)**
contra la implementación truthiness sin modificar.

**Mutación de prueba (obligatoria, real)**: restaurado
`if (name !== undefined) return name; if (email !== undefined) return
email.split("@")[0];` → `npm run test -- displayName` → **RED exacto: 3 failed | 3
passed (6)** — los 3 tests nuevos fallan por la razón correcta (`expected '' to be
'mara'`, `expected '' to be 'u-1'` ×2); los 3 preexistentes (que solo pasan
`undefined`) siguen en verde, confirmando que la mutación es invisible sin los tests
nuevos. Restaurado el truthiness check → **GREEN: 6 passed (6)**.

Cabeceras de `displayName.ts` y `displayName.test.ts` corregidas: ya no afirman
`"name" still wins when present (unchanged)` (falso para `name === ""`); ahora
documentan explícitamente el comportamiento de truthiness y remiten a los 3 tests
nuevos.

### F3 — `tests/unit/helpers/jwt.ts:17-21`: la cabecera de la nueva API compartida ya
### era falsa (WARNING)

Afirmaba que 4 fixtures estaban "DELIBERATELY NOT migrated here … each with its OWN
local `makeJwt` copy" y que "a separate batch owns correcting those four". El lote 14
migró los 4 (`AuthGuard.test.tsx`, `oidc.test.ts`, `client.test.ts`,
`useAuth.test.tsx`); un grep de todo el repo confirma que no queda ningún fixture
`makeJwt` con `roles` bare en ningún archivo (`grep -rn "roles:" tests --include="*.ts*"
| grep -v roles_json` solo devuelve ocurrencias de `roles: {...}` sobre `Claims`
construidos DIRECTAMENTE — vía `makeClaims`, no `makeJwt` — en `roleLabel.test.ts`,
`modules.test.ts`, `ChatPageLayout.test.tsx`, `UserMenuClient.test.tsx` y
`authStore.test.ts`, todos ajenos a `JwtTestClaims`).

Corregida en la MISMA edición que cierra F1 (mismo archivo, misma sección de
cabecera): ahora describe el HEAD real — 12/12 call sites migrados, cero copias
locales — en vez de un backlog de remediación que ya no existe.

### F4 — `tests/unit/lib/auth/useCan.test.ts:243-247`: un guard que dispara sobre
### código legítimo (SUGGESTION)

`test_use_can_anywhere_hook_is_not_exported` afirmaba `"useCanAnywhere" in
useCanModule === false`. Su intención declarada era atrapar el hook "volviendo sin
uso" — pero no puede distinguir usado de no-usado: reintroducirlo CON consumidores de
producción también pone el test en rojo. Bloquea trabajo futuro legítimo sin probar
nada sobre una decisión de autorización, y es el único test de una suite de permisos
que afirma forma de módulo en vez de una decisión de acceso.

**Decisión: eliminado, no reemplazado.** Un chequeo de export no usado es territorio
de lint/análisis estático (`next lint`, `ts-prune`), no de test unitario — un guard de
export muerto que dispara sobre código legítimo es peor que ningún guard. El bloque
`describe`/`it` se eliminó completo; el comentario que documentaba la decisión del
lote 13 (finding #7, por qué se eliminó `useCanAnywhere` originalmente) se conservó y
extendió para documentar también por qué este guard de seguimiento se elimina ahora.
Ningún reemplazo se agregó: el archivo prueba `canDo`/`canDoAnywhere` (decisiones de
acceso reales), no la forma del módulo.

**Verificación tras el fix**: `npm run test -- useCan` → **15 passed (15)** (2
archivos, `useCan.test.ts` + `useCan.hook.test.tsx`), sin regresión.

### Registrado, NO reparado — RELI3-005

El lens notó que los campos tipados de `JwtTestClaims` hacen **inexpresables** fixtures
de claims **type-malformed** a través del builder compartido, y que esto importa por
un **gap de robustez de producción preexistente que el propio lens marcó explícitamente
fuera de este delta**: `stores/authStore.ts:163` hace
`project_ids: decoded.project_ids as string[]` **sin ningún chequeo `Array.isArray`**,
e `isClaimAbsent` (línea 72) trata cualquier string no vacío como presente. Así, un
claim Cognito `custom:project_ids` entregado como el STRING CSV `"p-1,p-2"` (en vez de
un array real) pasa la validación de campos requeridos de `setSession` sin error y
llega a `authed` con `claims.project_ids` siendo un STRING — y
`lib/auth/useCan.ts::canDoAnywhere` línea 99 (`claims.project_ids.some(...)`)
**lanza** `TypeError: claims.project_ids.some is not a function` (los strings no
tienen `.some`), la primera vez que `inicio` (Fase 7) invoca `canDoAnywhere`.

**Reproducción exacta**: un JWT cuyo claim `project_ids` decodifica a `"p-1,p-2"`
(string) en vez de `["p-1", "p-2"]` (array) — `isClaimAbsent("p-1,p-2")` es `false`
(no está vacío), así que `setSession` lo acepta como válido; el primer render de
`inicio` que llama `canDoAnywhere` explota con el `TypeError` de arriba.

**NO reparado aquí** — es un problema de robustez del contrato backend/IdP,
explícitamente fuera de alcance de este cambio (`figma-shell-home-migration` no toca
`authStore.ts` más allá de lo ya zanjado en lotes anteriores), y merece su propia
decisión de diseño sobre DÓNDE vive la validación de forma del claim (¿en
`setSession`? ¿en un schema de validación compartido entre frontend y el contrato del
backend?) — no una reparación puntual escondida dentro de una transacción de
corrección de otro cambio.

**Sobre si el builder compartido podría expresar este fixture sin debilitar la
garantía de F1**: no, y no debería. `JwtTestClaims.project_ids?: string[]` ya es
tipado; asignarle un string (`project_ids: "p-1,p-2"`) sería un error de tipos igual
de real que el que F1 cierra para `roles`, así que el builder actual NO puede (ni debe)
expresar este fixture malformado. Si un cambio futuro dueño de esta reparación
necesita reproducirlo en un test, la opción que preserva F1 es un builder de fixtures
SEPARADO, explícitamente etiquetado como "malformado" (payload tipado `unknown` a
propósito, en su propio archivo) — nunca relajar `JwtTestClaims` en el archivo
compartido para permitir esto. No implementado en este lote.

### TDD Cycle Evidence — Lote 15

| Hallazgo | RED | GREEN | REFACTOR |
|---|---|---|---|
| F1 guard `roles?: never` | Probe temporal confirma el gap ANTES del fix: literal fresco → `TS2353`; `const`-bound → compila limpio (refuta la cabecera vieja). Tras el fix, mutación real (quitar `roles?: never`) → `npm run typecheck` → `TS2578: Unused '@ts-expect-error' directive` en `jwt.test.ts:29` | `roles?: never` agregado → `npm run typecheck` limpio, 0 errores; ambas formas (literal fresco y `const`-bound) fallan con el error correcto en el probe | Cabecera de `jwt.ts` reescrita — describe los 2 mecanismos reales en vez de sobreestimar el excess-property-check |
| F2 empty-string en `displayName` | 3 tests nuevos corridos contra la implementación SIN modificar → 6/6 verdes (comportamiento ya correcto, solo sin pin). Mutación real (`if (name !== undefined)`/`if (email !== undefined)`) → RED exacto 3 failed/3 passed (6) | Restaurado el truthiness check → 6 passed (6) | Cabeceras de `displayName.ts`/`displayName.test.ts` corregidas (ya no afirman "unchanged" para `name`) |
| F3 cabecera falsa de `jwt.ts` | N/A — corrección de documentación pura, sin comportamiento; verificada por grep de todo el repo (0 fixtures `makeJwt` con `roles` bare) | Cabecera reescrita en la misma edición que F1 | Ninguno |
| F4 guard `useCanAnywhere` eliminado | N/A — eliminación de test, no hay RED/GREEN de producción; verificación es que el resto de la suite sigue verde | `npm run test -- useCan` → 15 passed (15) tras la eliminación | Comentario de cabecera extendido para documentar la decisión de eliminación (lote 13 + lote 15) |

### Work Unit Evidence — Lote 15

| Evidencia | Valor |
|---|---|
| Comando de test enfocado y resultado exacto | `npm run test -- jwt.test` → 1 passed (1) (F1, nuevo archivo). `npm run test -- displayName` → 6 passed (6) (F2). `npm run test -- useCan` → 15 passed (15) (F4). `npm run typecheck` corrido 3 veces (baseline con probe, con mutación RED de F1, GREEN final) — números exactos documentados por hallazgo arriba |
| Runtime harness | N/A para los 4 hallazgos — F1 es un guard de tipos puro (su propio "runtime" es `tsc`); F2 son funciones puras sin componente montado (ya cubiertas por `GreetingHeader.test.tsx`/`UserMenuClient.test.tsx`/`UserIdentityBlock.test.tsx` para el camino de integración, sin cambios de esos archivos en este lote); F3 es documentación; F4 es una eliminación de test, no de producción. `npm run build` (gate final) es la única evidencia de runtime de este lote |
| Frontera de rollback | 4 archivos modificados: `tests/unit/helpers/jwt.ts` (cabecera + campo `roles?: never`), `lib/auth/displayName.ts` (cabecera únicamente — el cuerpo de la función NO cambió), `tests/unit/lib/auth/displayName.test.ts` (+3 tests +cabecera), `tests/unit/lib/auth/useCan.test.ts` (-1 test, comentario extendido). 1 archivo nuevo: `tests/unit/helpers/jwt.test.ts` (regresión de tipos de F1). Revert de cualquiera de los 5 es independiente — ninguno toca código de otro hallazgo ni de otro lote |

### Gate final del lote 15 (autoritativo, corrido en orden, una sola vez)

Desde `apps/frontend`:

1. `npm run typecheck` → **limpio, 0 errores.**
2. `npm run lint` → **0 errores.** 1 warning preexistente sin relación
   (`app/(app)/chat/page.tsx:50`, `react-hooks/exhaustive-deps`, archivo no tocado) —
   idéntico a todos los lotes anteriores.
3. `npm run test` (suite completa, sin filtro) → **66 archivos de test passed, 596
   passed + 2 skipped (598 total), 0 failed.** +3 sobre el baseline (593 → 596): +1
   (`jwt.test.ts`, F1) +3 (`displayName.test.ts`, F2) -1 (`useCan.test.ts`, F4) = neto
   +3. 0 regresiones.
4. `npm run build` (`next build`) → **compiló exitosamente.** 8 rutas listadas (`/`,
   `/_not-found`, `/api/health`, `/auth/callback`, `/chat`, `/login`, `/logout`,
   `/sources`), sin ningún error nuevo de tipo ni de build.

**Ningún gate se reporta en verde falsamente.**

### Cambios del lote 15

4 archivos modificados + 1 archivo nuevo (`git diff --stat` + `git status --short`):
**73 inserciones, 34 eliminaciones** en los 4 archivos modificados
(`lib/auth/displayName.ts`: 14/-; `tests/unit/helpers/jwt.ts`: 41/-;
`tests/unit/lib/auth/displayName.test.ts`: 24/-; `tests/unit/lib/auth/useCan.test.ts`:
28/-) + `tests/unit/helpers/jwt.test.ts` nuevo (37 líneas). Muy por debajo del
presupuesto de revisión de 400 líneas. Cero dependencias npm nuevas. Sin commits, sin
ramas — todo en el árbol de trabajo. No se tocó `app/(app)/chat/page.tsx`, ni ninguna
decisión ya zanjada de lotes anteriores.

### Riesgos / notas

- F1 es la única refutación real de este lote: el orquestador había afirmado con
  confianza que el guard viejo cerraba el caso, y no era cierto. Se verificó de forma
  independiente ANTES de aplicar el fix (probe temporal, eliminado tras confirmar) —
  no se confió en la afirmación sin evidencia propia.
- RELI3-005 queda como el único hallazgo de este sweep con superficie de producción
  real sin reparar — registrado con ubicación exacta (`authStore.ts:163`,
  `useCan.ts:99`), forma de reproducción exacta, y una nota explícita de que el
  builder compartido NO debe relajarse para expresarlo. Es responsabilidad de un
  cambio futuro, no de este.
- Todos los riesgos residuales de lotes anteriores (asset del wordmark, geometría
  inset del topbar, `Property 1=Variant2` sin verificar, radio del chip sin confirmar
  en Figma, 4 fallos E2E preexistentes de `chat/page.tsx`) siguen vigentes sin
  cambios — ninguno es responsabilidad de este lote.
