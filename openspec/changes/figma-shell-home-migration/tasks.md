# Tasks: migración de shell + inicio desde Figma (lote #2 de 5)

> Espejo de Engram `sdd/figma-shell-home-migration/tasks`. Fuentes: `design.md` +
> `specs/{frontend-design-system,frontend-app-shell,frontend-home,frontend-auth,frontend-e2e}/spec.md`.

## Estrategia de entrega

**Cambio único** (`single change`). Diseño de tokens, reemplazo del shell y aterrizaje de `inicio`
son una sola intención de review — mutuamente dependientes e imposibles de probar por separado
(el shell no compila sin los tokens; `inicio` no monta sin el shell). Este proyecto **no** usa un
umbral de líneas para escalar el tier de review ni para forzar partición en PRs encadenados —
la Unidad de Trabajo (WU) es el commit, no el PR.

```text
Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: N/A — este proyecto no usa umbral de cantidad de líneas
```

**Cero dependencias npm nuevas** (Decisión 2 del design): ninguna tarea de este lote debe ejecutar
`npm install`/`npm add`. Si una tarea pareciera necesitarlo, es una señal de alcance mal leído.

### Corrección de configuración previa (bloqueante para `sdd-apply`)

`openspec/config.yaml` declara `testing.test_runner: "uv run pytest"` — es el runner del
**backend**. Este cambio es 100% frontend: `apps/frontend` usa `npm run test` (Vitest),
`npm run typecheck`, `npm run lint`, `npm run test:e2e` (Playwright).

- [x] 0.1 Modificar `openspec/config.yaml`: agregar bloque `testing.frontend` con
      `test_runner: "npm run test"`, `typecheck: "npm run typecheck"`, `lint: "npm run lint"`,
      `e2e: "npm run test:e2e"`, ejecutados desde `apps/frontend`. No tocar el bloque
      `testing` del backend existente.
      _No verificable por test automatizado — verificación manual: `sdd-apply` debe citar estos
      comandos, nunca `uv run pytest`._

## Mapa de cobertura requirement → tarea → archivo

| Dominio | Requirement | Tarea(s) | Archivo(s) principal(es) |
|---|---|---|---|
| frontend-design-system | `m3-dark-root-tokens` | 1.4, 1.5 | `app/globals.css`, `tailwind.config.ts` |
| frontend-design-system | `m3-error-warning-scheme-defined` | 1.2, 1.4 | `app/globals.css` |
| frontend-design-system | `radius-typography-and-elevation-foundation` | 1.1, 1.5, 2.1, 2.2 | `tailwind.config.ts`, `app/layout.tsx` |
| frontend-design-system | `transitional-token-aliasing` | 1.1, 1.4 | `app/globals.css` |
| frontend-design-system | `no-hardcoded-color-literals` | 3.1, 3.2, 3.3 | 8 archivos (ver 3.2) |
| frontend-design-system | `no-dead-css-ledger` | 1.3, 9.4 | `tests/unit/token-ledger.test.ts`, `specs/frontend-design-system/spec.md` |
| frontend-design-system | `textfield-primitive-lands-adoption-deferred` | 5.1, 5.2, 5.3 | `components/ui/text-field.tsx` |
| frontend-app-shell | `navbar-replaces-legacy-header` | 6.3, 6.7, 6.8 | `app/(app)/layout.tsx`, `components/organisms/AppTopBar*.tsx`, `components/molecules/UserIdentityBlock.tsx` |
| frontend-app-shell | `sidebar-consultas-shell` | 6.2, 6.6 | `components/organisms/AppSidebar*.tsx` |
| frontend-home | `root-route-renders-inicio` | 7.1, 7.2, 7.3, 7.4 | `app/page.tsx` (eliminar), `app/(app)/page.tsx` (crear) |
| frontend-home | `home-greeting-and-module-grid` | 7.5, 7.8 | `components/molecules/GreetingHeader.tsx` |
| frontend-home | `module-visibility-role-scoped` | 4.1, 4.2, 4.5, 4.6, 7.6, 7.9 | `lib/navigation/modules.ts`, `lib/auth/useCan.ts`, `components/molecules/ModuleCardList.tsx` |
| frontend-home | `module-card-navigates-to-chat` | 7.7, 7.10 | `components/atoms/ModuleCard.tsx` |
| frontend-auth (delta) | `auth-callback-intercambia-code-por-token` (MODIFIED) | 8.1, 8.2 | `lib/auth/oidc.ts` |
| frontend-e2e (delta) | `shell-and-home-smoke` | 9.1, 9.2 | `tests/e2e/shell-and-home.spec.ts` |
| frontend-e2e (delta) | `unauthenticated-root-redirects-to-login` | 9.3 | `tests/e2e/unauthenticated.spec.ts` |

**Nota de reconciliación** — la prosa de `root-route-renders-inicio` referencia `app/page.tsx` como
el archivo que renderiza `inicio`. `design.md` corrige esto (sección "Correcciones verificadas"):
`/` está hoy **sin proteger** porque `app/page.tsx` vive fuera de `(app)/`; mover el contenido a
`app/(app)/page.tsx` y **eliminar** `app/page.tsx` es la única forma de que `/` quede detrás de
`AuthGuard` sin colisión de rutas. Las tareas 7.1–7.4 implementan la corrección del design, que
satisface la intención conductual del requirement (raíz renderiza `inicio`, nunca el redirect).

## Resumen de unidades de trabajo (commits dentro del cambio único)

| WU | Objetivo | Comando de test enfocado | Runtime harness | Frontera de rollback | Depende de |
|---|---|---|---|---|---|
| 0 | Config de testing correcta | N/A — cambio de config | N/A | 1 archivo | — |
| 1 | Fundación de tokens | `npm run test -- tokens token-contrast token-ledger` | N/A — solo estático | `globals.css` + `tailwind.config.ts` | — |
| 2 | Cableado tipográfico | `npm run test -- root-layout` | N/A — solo estático | `app/layout.tsx` | 1 |
| 3 | Parche de des-hardcodeo | `npm run test -- no-hardcoded-colors ChatPanel ChatComposer CreateSourceForm SourceConfigFields SourceTypeSelector ProjectSelector login-page` | N/A — sin cambio de comportamiento | 8 ediciones mecánicas de className | 1 |
| 4 | Registro de módulos + `canDoAnywhere` + `displayName` + `roleLabel` | `npm run test -- modules useCan displayName roleLabel` | N/A — funciones puras, sin sitio de render | 4 archivos nuevos + 1 export aditivo | — |
| 5 | Primitivo `TextField` | `npm run test -- text-field` | N/A — cero consumidores | 1 archivo nuevo | 1 |
| 6 | Shell (layout, sidebar, topbar, `AppNav` generalizado, elimina `AppNavClient`) | `npm run test -- AppNav AppSidebar AppTopBar UserIdentityBlock UserMenuClient app-layout no-hardcoded-colors` | manual: `npm run dev` + navegar autenticado y anónimo | chrome de toda ruta autenticada; revert restaura el header de 56px | 1, 4 |
| 7 | Inicio (`(app)/page.tsx`, elimina `app/page.tsx`, saludo, cards) | `npm run test -- root-layout home-page GreetingHeader ModuleCardList ModuleCard` | manual: `npm run dev` + `/` autenticado y anónimo | elimina archivos nuevos, restaura `app/page.tsx` | 6 |
| 8 | Aterrizaje post-login → `/` | `npm run test -- oidc` | N/A — cubierto por E2E en WU-9 | 1 línea + 1 test | 7 |
| 9 | Smoke E2E + auditoría de CSS muerto | `npm run test:e2e -- shell-and-home unauthenticated` | Playwright real (Chromium) | solo tests + tabla de registro de bajas | 6, 7, 8 |

---

## Fase 0: Configuración de testing

- [x] 0.1 (ver arriba)

## Fase 1 (WU-1): Fundación de tokens — `globals.css` + `tailwind.config.ts`

RED (extender/crear tests, deben fallar contra el `:root` claro actual):

- [x] 1.1 Extender `tests/unit/tokens.test.ts`: `test_root_tokens_use_correct_on_primary_value`,
      escenario "no light literal remains", `test_transitional_tokens_alias_to_m3_successors`,
      `test_error_warning_tokens_have_defined_dark_values`,
      `test_radius_scale_includes_large_increased_and_full`,
      `test_elevation_1_utility_combines_both_shadow_layers`.
- [x] 1.2 Crear `tests/unit/token-contrast.test.ts`: parsea HSL de `globals.css`, computa ratio
      WCAG; `test_error_warning_tokens_meet_contrast_ratio` + assert genérico ≥4.5:1 en todo par
      on-color y ≥3:1 en `--input`.
- [x] 1.3 Crear `tests/unit/token-ledger.test.ts`: `test_no_dead_css_all_tokens_have_live_consumer_or_ledger_entry`
      (nombre propuesto — el spec no fija uno literal) — lee cada alias `--x: var(--y)` y exige
      ≥1 consumidor `.tsx` vivo de su familia de clase Tailwind.

GREEN:

- [x] 1.4 Modificar `app/globals.css`: reemplazar el `:root` completo por el set M3 dark de la
      tabla de Decisión 1 (`--background`…`--cta-hover`), aliases vía `var()` (nunca tripleta
      duplicada), sin scope `.dark`.
- [x] 1.5 Modificar `tailwind.config.ts`: agregar claves `fontSize` M3 (`headline-md/sm`,
      `title-sm`, `body-lg/md/sm`, `label-lg/md`), `borderRadius['2xl']` (20px, sin `full`),
      `boxShadow['m3-1']`.

Verificar: `npm run test -- tokens token-contrast token-ledger`; `npm run typecheck`; `npm run lint`.

## Fase 2 (WU-2): Cableado tipográfico — `app/layout.tsx`

RED:

- [x] 2.1 Extender `tests/unit/root-layout.test.tsx`: `test_layout_applies_wix_madefor_text_to_body`.

GREEN:

- [x] 2.2 Modificar `app/layout.tsx`: `Inter` → `Wix_Madefor_Text` en `--font-sans` (eje
      variable, sin array `weight`); `Familjen_Grotesk` sin cambios.

Verificar: `npm run test -- root-layout`; `npm run typecheck`; `npm run lint`.

## Fase 3 (WU-3): Parche de des-hardcodeo (8 archivos, 30 ocurrencias)

RED:

- [x] 3.1 Crear `tests/unit/no-hardcoded-colors.test.ts`: `test_no_hardcoded_color_literals_remain`
      sobre los 8 archivos de 3.2, con un allowlist explícito y comentado para
      `components/molecules/AppNav.tsx:53,54` (`text-white` — fuera del alcance de este parche,
      se elimina en Fase 6).

GREEN:

- [x] 3.2 Reemplazar literal→clase de token, sin cambio de markup/comportamiento, en:
      `app/(app)/sources/page.tsx`, `app/(auth)/login/page.tsx`,
      `components/atoms/SourceTypeSelector.tsx`, `components/molecules/ProjectSelector.tsx`,
      `components/molecules/SourceConfigFields.tsx`, `components/organisms/ChatComposer.tsx`,
      `components/organisms/ChatPanel.tsx`, `components/organisms/CreateSourceForm.tsx`.

Verificar (regresión, sin editar los tests): `npm run test -- no-hardcoded-colors login-page
SourceTypeSelector ProjectSelector SourceConfigFields ChatComposer ChatPanel CreateSourceForm`.
_`app/(app)/sources/page.tsx` no tiene suite unitaria dedicada — su regresión la cubre
`SourcesPanel.test.tsx` + el smoke E2E de Fase 9._

## Fase 4 (WU-4): Registro de módulos + `canDoAnywhere` + `displayName` + `roleLabel`

RED:

- [x] 4.1 Crear `tests/unit/lib/navigation/modules.test.ts`:
      `test_visible_modules_filters_by_can_do_anywhere_for_zero_one_and_many_memberships`.
- [x] 4.2 Extender `tests/unit/lib/auth/useCan.test.ts`:
      `test_can_do_anywhere_true_when_user_has_permission_in_any_project` (reutiliza `canDo`,
      no duplica la tabla `ROLE_PERMISSIONS`).
- [x] 4.3 Crear `tests/unit/lib/auth/displayName.test.ts`:
      `test_display_name_priority_name_then_email_then_sub`.
- [x] 4.4 Crear `tests/unit/lib/auth/roleLabel.test.ts`:
      `test_role_label_maps_all_five_prd_roles_to_spanish_display` (org_admin, project_manager,
      analyst, qa, viewer) + caso de fallback a membresía única + caso de omisión.

GREEN:

- [x] 4.5 Crear `lib/navigation/modules.ts`: `AppModule`, `MODULE_REGISTRY` (2 módulos,
      `requires: "READ"`, ambos `href: "/chat"`), `visibleModules(registry, claims)`.
- [x] 4.6 Modificar `lib/auth/useCan.ts`: agregar `canDoAnywhere(action, claims)` /
      `useCanAnywhere(action)` (aditivo, llama al `canDo` existente sobre `claims.project_ids`).
- [x] 4.7 Crear `lib/auth/displayName.ts`: extraer `getDisplayName` (hoy en `UserMenuClient.tsx`).
- [x] 4.8 Crear `lib/auth/roleLabel.ts`: mapeo de los 5 roles a etiquetas en español.

Verificar: `npm run test -- modules useCan displayName roleLabel`; `npm run typecheck`;
`npm run lint`.

## Fase 5 (WU-5): Primitivo `TextField` (adopción diferida)

RED:

- [x] 5.1 Crear `tests/unit/components/text-field.test.tsx`:
      `test_text_field_primitive_renders_label_and_trailing_icon` + casos de
      `aria-describedby`, `aria-invalid`, forwarding de `ref`.
- [x] 5.2 En el mismo archivo: `test_text_field_primitive_not_imported_by_legacy_inputs` — grep
      estático sobre `ChatPanel`, `ChatComposer`, `CreateSourceForm`, `SourceConfigFields`,
      `DocumentsSidebar`, `DocSearchInput` para confirmar cero imports de `TextField`.

GREEN:

- [x] 5.3 Crear `components/ui/text-field.tsx` (nativo, sin Radix: `<input>` + label +
      `aria-describedby` + icono trailing opcional + texto de apoyo opcional).

Verificar: `npm run test -- text-field`; `npm run typecheck`; `npm run lint`.

## Fase 6 (WU-6): Shell — layout, sidebar, topbar, `AppNav` generalizado

RED:

- [x] 6.1 Extender `tests/unit/AppNav.test.tsx`: casos nuevos para `icon` e
      `orientation="vertical"`, sin tocar los 8 tests existentes (deben seguir en verde con los
      defaults actuales).
- [x] 6.2 Crear `tests/unit/AppSidebar.test.tsx`: `test_sidebar_consultas_renders_inicio_variant`
      (wordmark, `TUS MÓDULOS`, un link por módulo visible, `aria-current`).
- [x] 6.3 Crear `tests/unit/AppTopBar.test.tsx`: `test_navbar_renders_existing_role_literal`
      (`authStore.claims.roles` → `analyst` ⇒ `Rol: analyst`/etiqueta, nunca un rol inventado).
- [x] 6.4 Crear `tests/unit/components/UserIdentityBlock.test.tsx`: render puro `{name,
      roleLabel}`.
- [x] 6.5 Extender `tests/unit/components/UserMenuClient.test.tsx`: `getInitial` → `getInitials`
      (2 caracteres, ej. avatar `MR`).
- [x] 6.6 Crear `tests/unit/app/app-layout.test.tsx`: `test_shell_renders_nothing_when_not_authed`
      (frontera de amenaza ruta/guard — `AuthGuard` envuelve todo el shell, ningún chrome
      derivado de claims renderiza si `status !== "authed"`).

GREEN:

- [x] 6.7 Modificar `components/molecules/AppNav.tsx`: `NavItem.icon?: ReactNode`,
      `orientation?: "horizontal" | "vertical"` (ambos opcionales); eliminar los 2 literales
      `text-white` (líneas 53-54); actualizar `tests/unit/no-hardcoded-colors.test.ts` quitando
      el allowlist temporal de 3.1 (queda vacío).
- [x] 6.8 Eliminar `components/molecules/AppNavClient.tsx` (superado por el registro de
      módulos; no tiene suite dedicada — confirmar por grep que no queda ningún import).
- [x] 6.9 Crear `components/organisms/AppSidebar.tsx` + `AppSidebarClient.tsx`
      (`tipo=inicio`, `w-[309px]`, plantilla estructural de `DocumentsSidebar`, sin
      react-query).
- [x] 6.10 Crear `components/organisms/AppTopBar.tsx` + `AppTopBarClient.tsx` (`h-[54px]`,
      monta `UserIdentityBlock` + `UserMenuClient` reutilizado sin cambios).
- [x] 6.11 Crear `components/molecules/UserIdentityBlock.tsx` (puro).
- [x] 6.12 Modificar `components/organisms/UserMenuClient.tsx`: `getInitials`; consumir
      `lib/auth/displayName.ts` en vez de su propia implementación inline.
- [x] 6.13 Reescribir `app/(app)/layout.tsx`: `AuthGuard` pasa a envolver
      `div.flex.h-screen > AppSidebarClient + div.flex-1.flex-col > (AppTopBarClient + main)`;
      eliminar el header navy de 56px hardcodeado en el mismo commit.
      _Scenario "header legacy se elimina junto con el nuevo navbar" no tiene verificación
      vitest en el spec — se confirma por revisión del diff de este commit, no por test
      automatizado._

Verificar: `npm run test -- AppNav AppSidebar AppTopBar UserIdentityBlock UserMenuClient
app-layout no-hardcoded-colors`; `npm run typecheck`; `npm run lint`.

## Fase 7 (WU-7): Inicio — `(app)/page.tsx`, saludo, cards

RED:

- [x] 7.1 Extender `tests/unit/root-layout.test.tsx`: escenario "app/page.tsx ausente".
- [x] 7.2 Crear `tests/unit/app/home-page.test.tsx`: `test_root_route_renders_inicio_not_redirect`,
      `test_unauthenticated_root_visit_redirects_to_login`.
- [x] 7.3 Crear `tests/unit/components/GreetingHeader.test.tsx`:
      `test_home_greeting_interpolates_authenticated_user_name`.
- [x] 7.4 Crear `tests/unit/components/ModuleCardList.test.tsx`:
      `test_all_prd_roles_see_both_batch_one_module_cards`,
      `test_missing_role_renders_zero_module_cards`, estado vacío.
- [x] 7.5 Crear `tests/unit/components/ModuleCard.test.tsx`: `test_module_card_navigates_to_chat`
      + hover/focus (`Property 1=Variant2`, ver Riesgos).

GREEN:

- [x] 7.6 Eliminar `app/page.tsx` (colisión de ruta obligatoria con `(app)/page.tsx`).
- [x] 7.7 Crear `app/(app)/page.tsx` (server; sirve `/`, hereda shell + `AuthGuard`).
- [x] 7.8 Crear `components/organisms/HomeClient.tsx` — **archivo inferido, no listado
      literalmente en la tabla "Cambios de archivos" del design**; necesario porque
      `(app)/page.tsx` es server y `claims`/`activeProjectId` viven en stores de cliente
      (`authStore`/`projectStore`), simétrico a `AppSidebarClient`/`AppTopBarClient`. Compone
      `claims → visibleModules → GreetingHeader + ModuleCardList`. Ver Riesgos.
- [x] 7.9 Crear `components/molecules/GreetingHeader.tsx` (puro).
- [x] 7.10 Crear `components/molecules/ModuleCardList.tsx` (puro).
- [x] 7.11 Crear `components/atoms/ModuleCard.tsx` (Figma `1885:21495`; hover/focus = elevación
      `m3-1` + énfasis de contorno).

Verificar: `npm run test -- root-layout home-page GreetingHeader ModuleCardList ModuleCard`;
`npm run typecheck`; `npm run lint`.

## Fase 8 (WU-8): Aterrizaje post-login → `/`

RED:

- [x] 8.1 Actualizar `tests/unit/lib/auth/oidc.test.ts`: renombrar/actualizar el test existente
      de redirect a `/chat` → `test_handle_callback_redirects_to_home_on_success`, asertando
      `router.push('/')`. **No eliminar** — actualizar in place (la spec base ya cubre
      `test_handle_callback_calls_set_session_with_access_token` y
      `test_handle_callback_clears_store_and_redirects_on_error`, que quedan sin cambios).

GREEN:

- [x] 8.2 Modificar `lib/auth/oidc.ts`: `router.push("/chat")` → `router.push("/")` en
      `handleCallback()`.

Verificar: `npm run test -- oidc`; `npm run typecheck`; `npm run lint`.

## Fase 9 (WU-9): Smoke E2E + auditoría de CSS muerto

- [x] 9.1 Crear `tests/e2e/shell-and-home.spec.ts`:
      `authenticated_user_sees_shell_and_home_on_root_route` (usa
      `tests/e2e/helpers/auth.ts::loginAs('analyst', 'proj-1')`; verifica navbar +
      `sidebar-consultas` + saludo + 2 cards).
- [x] 9.2 En el mismo archivo: `module_card_activation_navigates_to_chat` (activar "Agente de
      Soporte" ⇒ navega a `/chat`).
- [x] 9.3 Extender `tests/e2e/unauthenticated.spec.ts`: `unauthenticated_root_visit_redirects_to_login`.
- [x] 9.4 Actualizar `specs/frontend-design-system/spec.md` con la tabla de registro de bajas del
      lote #1 (`| token | alias target | live consumers (file:line) | delete-when |`):
      `--nav*` → baja en el lote #2 (`ChatPanel.tsx:125,149`); `--cta*` → baja cuando migren
      `ChatComposer.tsx:74`, `CreateSourceForm.tsx:731`, `login/page.tsx:102`; `--danger*` →
      baja cuando sus consumidores adopten `destructive`.
      _No verificable por test automatizado — la invariante subyacente (`≥1 consumidor vivo`) la
      exige `tests/unit/token-ledger.test.ts` (Fase 1); esta tarea es documentación consistente
      con ese test, verificada por revisión, no por assertion._

Verificar (comando final, una sola vez): `npm run test`; `npm run typecheck`; `npm run lint`;
`npm run test:e2e`.

---

## Tareas sin verificación automatizada (explícitas)

| Ítem | Cómo se verifica en su lugar |
|---|---|
| 0.1 config.yaml apunta a comandos npm | Revisión manual + que `sdd-apply` cite los comandos correctos |
| 6.13 header legacy eliminado en el mismo commit que el navbar nuevo | Revisión del diff de ese commit (criterio de éxito del design, no un assert) |
| 9.4 tabla de registro de bajas en el spec | Revisión editorial; la invariante real la exige `token-ledger.test.ts` |
| Asset del wordmark del sidebar (pregunta abierta del design) | Fuera de alcance de tasks — pendiente de lectura en Figma antes de la Fase 6 |

## Riesgos y huecos a confirmar antes/durante `sdd-apply`

- **`components/organisms/HomeClient.tsx` (tarea 7.8) es inferido**, no aparece en la tabla
  "Cambios de archivos" del design pese a estar en su diagrama de composición de la Decisión 4.
  Confirmar el nombre/ubicación con el implementador antes de aterrizar la Fase 7; no bloquea la
  secuencia porque el contrato (claims → `visibleModules` → contenido puro) ya está fijado.
- **`Property 1=Variant2` de `ModuleCard`** (tarea 7.11) se implementa como hover/focus por
  asunción del design, sin lectura confirmada de fills/efectos en Figma — pendiente en las
  preguntas abiertas del design; si resulta ser "seleccionada" o "compacta" en vez de hover,
  `ModuleCard` gana una prop y la tarea 7.5/7.11 se re-abre.
- **Valores derivados de `--destructive`/`--warning`** (Fase 1) son decisión de producto con
  aprobación de diseño pendiente — no bloqueante para este lote (33 consumidores necesitan un
  valor hoy), pero el registro de bajas de la Fase 9 debe reflejar el estado "pendiente de
  sign-off" si aún no se resolvió.
- **`app/(app)/sources/page.tsx` no tiene suite unitaria dedicada** (Fase 3) — su regresión
  depende de `SourcesPanel.test.tsx` + el smoke E2E de la Fase 9; si esa cobertura resulta
  insuficiente en la práctica, agregar un test dedicado antes de cerrar la Fase 3.
- **`components/molecules/AppNavClient.tsx` (tarea 6.8) no tiene test dedicado** encontrado en
  el repo — su eliminación se confirma por grep de imports, no por una suite que falle.
- Dependencias secuenciales genuinas (no de tamaño): Fase 6 depende de 1 y 4; Fase 7 depende de
  6; Fase 8 depende de 7; Fase 9 depende de 6, 7 y 8 — un bloqueo en Fase 1 o 4 detiene todo el
  shell y, en cascada, todo lo posterior. Fases 2, 3 y 5 son paralelas entre sí y con la 4 (todas
  dependen solo de 1, salvo 4 que no depende de nada).

## Orden de implementación recomendado

`0 → 1 → {2, 3, 4, 5 en paralelo} → 6 → 7 → 8 → 9`. El orden respeta exactamente la tabla de
dependencias de work units del design (`globals.css`/`tailwind.config.ts` antes que cualquier
componente que consuma tokens; el shell antes que `inicio`, que monta dentro de él).

---

## Lote 10 (correctivo): decisiones de producto sobre el menú de usuario

Disparado por comparar la app corriendo contra el frame de Figma con el menú de usuario
ABIERTO — reveló que el menú es una superficie de NAVEGACIÓN (Gestión de fuentes / Usuarios /
Roles y permisos / separador / Cerrar sesión), no solo una tarjeta de identidad, y que el
sidebar de Figma contiene ÚNICAMENTE los 2 módulos (sin Fuentes).

- [x] D1 Mover "Gestión de fuentes" del sidebar al menú de usuario. Eliminado
      `SOURCES_NAV_ITEM` de `AppSidebarClient.tsx` (el sidebar renderiza SOLO
      `visibleModules(...)`). Agregado `Gestión de fuentes` → `/sources` a
      `UserMenuClient.tsx` con icono líder `FileSearch` (lucide-react, ya dependencia).
      La invariante C2 (4R) — "el shell siempre tiene una ruta viva a `/sources`" — NO se
      eliminó junto con el link del sidebar: se RELOCALIZÓ a
      `UserMenuClient.test.tsx::test_user_menu_renders_gestion_de_fuentes_link`.
      Probado con mutación real (no sintética): se removió el bloque del menú, se corrió
      el guard relocalizado → RED exacto (1 failed, los 14 restantes de
      `UserMenuClient.test.tsx` en verde); se restauró → GREEN (21/21 en
      `UserMenuClient AppSidebarClient displayName`). **`Usuarios` y `Roles y permisos`
      están en el Figma pero DELIBERADAMENTE DIFERIDOS al lote #5** (rutas usuarios +
      roles y permisos) — no se agregan acá porque no existen sus rutas todavía.
- [x] D2 `getDisplayName` cae al LOCAL PART del email (antes de `@`), no a la dirección
      completa, cuando `name` está ausente. `name` sigue ganando cuando está presente; el
      fallback a `sub` no cambia. Corrige el defecto de identidad duplicada: la línea
      primaria del menú ahora es `sbenitez` (local part) mientras la secundaria sigue
      siendo `sbenitez@mobeats.io` (email completo) — dos strings distintos, verificado
      con test dedicado (`test_dropdown_shows_email_local_part_as_primary_and_full_email_as_secondary_when_no_name`).
      `getInitials` no necesitó cambios: sobre un local part de una sola "palabra" sigue
      tomando sus primeros 2 caracteres, mismo resultado que antes (verificado, no
      asumido).
- [x] D3 (decisión, sin tarea de código): el menú NO se scopea por rol en este lote.
      Todo usuario autenticado ve "Gestión de fuentes" sin importar su rol — decisión de
      producto explícita y temporal, no un descuido. Se scopeará cuando los lotes #4/#5
      (usuarios, roles y permisos) aterricen.
- [x] D4 "Cerrar sesión" deja de ser `text-destructive`; ahora usa el color neutro del
      popover (`text-popover-foreground`) + icono `LogOut` (lucide-react) al final del
      texto (trailing). Cerrar sesión no es una acción destructiva.
- [x] D5 El avatar del menú reutiliza el MISMO par de contenedor M3 que ya usa el chip de
      icono de `ModuleCard` — `bg-secondary` (Secondary Container `#0d3750`) +
      `text-secondary-foreground` (Secondary `#9fcbf2`) — en vez de su fill claro previo
      (`bg-accent`/`text-accent-foreground`). El par YA estaba cubierto en
      `token-contrast.test.ts` (`secondary-foreground / secondary`, `onColorPairs`); no
      hizo falta agregar cobertura nueva. Ratio real medido: **7.45:1** (≥4.5:1 exigido).

Verificar (comando final, corrido una sola vez, en orden): `npm run typecheck`;
`npm run lint`; `npm run test` (suite completa); `npm run build`.

Ver `sdd/figma-shell-home-migration/apply-progress` (lote 10) para la evidencia TDD
completa (RED→GREEN por archivo), la Work Unit Evidence, y los números exactos de gate.

---

## Lote 12 (correctivo): transacción de corrección del sweep `review-reliability`

Disparado por un sweep `review-reliability` sobre `373e3ab..HEAD` (0 BLOCKER, 0
CRITICAL, 4 filas no bloqueantes). Las cuatro comparten el mismo tema — un guard que
se puede sortear no es un guard — y se corrigen aunque son no bloqueantes.

- [x] F1 El menú de usuario ya cierra al hacer click en "Gestión de fuentes"
      (`UserMenuClient.tsx`): `onClick={() => setOpen(false)}` en el `<Link>`. Antes,
      las únicas rutas de auto-cierre eran click-afuera y Escape; como `/sources`
      comparte el grupo de rutas `(app)` con el resto del shell, la transición
      cliente-a-cliente NO remonta `AppTopBarClient`/`UserMenuClient`, así que
      `open === true` sobrevivía a la navegación y el panel quedaba superpuesto sobre
      `/sources`. Test nuevo `test_user_menu_closes_after_clicking_gestion_de_fuentes`
      en `UserMenuClient.test.tsx`.
- [x] F2 `hasThemedBackground` (helper de
      `tests/unit/native-control-themed-background.test.ts`) ahora rechaza CUALQUIER
      `bg-*` con prefijo de variante Tailwind (`hover:`, `disabled:`, `dark:`, `file:`,
      etc.), no solo `file:`. Antes, un control cuyo ÚNICO `bg-*` fuera condicional
      pasaba el guard mientras su estado de reposo seguía cayendo al blanco del
      user-agent — exactamente el defecto que este guard existe para atrapar.
- [x] F3 El sweep de offenders ahora exige un piso de controles nativos escaneados
      (`totalControlsScanned >= 5`, hoy el conteo real es 9) para que una regresión de
      alcance (p.ej. excluir `components/` del escaneo) no pueda esconderse detrás de
      un `expect([]).toEqual([])` vacío.
- [x] F4 `test_sidebar_no_longer_renders_sources_link` (D1) ahora TAMBIÉN afirma que
      ambos links de módulo SÍ están presentes, para que la sesión de la fixture sea
      load-bearing en vez de un check de ausencia puro.

Los 4 hallazgos se verificaron con mutaciones reales de producción (RED→GREEN, no
sintéticas) — ver `sdd/figma-shell-home-migration/apply-progress` (lote 12) para la
evidencia TDD completa por hallazgo y los números exactos de gate.

---

## Lote 13 (correctivo): cierre de los 16 hallazgos de legibilidad diferidos del 4R

Diferidos bajo la regla estándar "corregir lo severo, diferir lo informativo" (0
BLOCKER, 0 CRITICAL, 16 filas `info`). Se cierran ahora porque 4 lotes de migración más
van a heredar este código, y el patrón dominante es comentarios que afirman cosas
falsas — la forma en que un mantenedor termina escribiendo un bug. Cada hallazgo se
re-verificó contra el código actual antes de actuar (batches 7-12 aterrizaron después
del review); dos ya estaban resueltos.

- [x] #1 `lib/auth/displayName.ts:4-8` y `tests/unit/lib/auth/displayName.test.ts:4-9`
      — ambos encabezados afirmaban que `UserMenuClient.tsx` "keeps its own inline
      implementation until task 6.12". Falso: `UserMenuClient.tsx:59` ya importa este
      módulo. Comentarios corregidos a tiempo pasado.
- [x] #2 `lib/auth/roleLabel.ts:22` — decía "Consumed by `UserIdentityBlock`". Falso:
      `UserIdentityBlock` recibe el string ya resuelto como PROP y es puro; el único
      importer de la función es `AppTopBarClient.tsx`. Seguir el comentario original
      habría llevado a llamar `roleLabel()` dentro del molecule puro, rompiendo la
      frontera que el propio lote establece. Corregido.
- [x] #3 `AppSidebarClient.tsx:4,7,9`, `AppSidebar.tsx:12`, `AppTopBar.tsx:8`,
      `UserIdentityBlock.tsx:7` — los cuatro apuntaban a `AppNavClient` (BORRADO en
      este mismo cambio) como ejemplo canónico del split Server/Client. Reemplazados
      por referencias a `AppSidebar`/`AppSidebarClient` y `AppTopBar`/`AppTopBarClient`
      — pares que SÍ siguen abiertos en el repo — evitando auto-referencia circular.
      La nota histórica sobre C2 en `AppSidebarClient.tsx:9` y en
      `AppSidebarClient.test.tsx` se aclaró como "git history only".
- [x] #4 y #6 `tests/unit/no-hardcoded-colors.test.ts` (excepción de allowlist para
      `AppNav.tsx:53-54` + `TARGET_FILES` muerto) — **YA RESUELTOS**, verificado por
      lectura completa del archivo: el header actual ya documenta `TARGET_FILES`
      removido y `ALLOWLIST = {}`; ninguna mención de `AppNav.tsx:53-54` sobrevive. Sin
      acción — probablemente cerrados en el lote 8. Reportado, no re-trabajado.
- [x] #5 `app/globals.css:19` vs `:60-61` — el índice de tokens agrupaba `--muted` con
      `--border` bajo "Outline Variant … decorative only, <3:1"; `--muted` se usa como
      fondo real (`bg-muted`/`hover:bg-muted` en `ConfidenceBadge`, dialogs,
      `ChatComposer`, `skeleton`), no decorativo. Separado en dos líneas: Outline
      Variant (`--border`) vs. Surface Variant (`--muted`), con la lista real de
      consumidores.
- [x] #7 `lib/auth/useCan.ts` — `useCanAnywhere` (hook) tenía CERO call sites y cero
      referencias de test; solo la función pura `canDoAnywhere` tiene consumidores.
      DECISIÓN: eliminado (default más seguro para código muerto en un módulo de
      permisos, en vez de inventarle un consumidor especulativo). RED primero (test
      `test_use_can_anywhere_hook_is_not_exported` en `useCan.test.ts` — falló con
      `true` porque el export SÍ existía) → eliminado el hook → GREEN (12/12).
- [x] #8 `tailwind.config.ts:78-85` (`body-lg`/`label-lg`/`label-md` sin consumidores)
      — DECISIÓN: **mantenidos**, a diferencia de `useCanAnywhere`. `design.md`
      Decisión 6 documenta explícitamente que la escala M3 completa de 8 tokens se
      agrega de una sola vez como "costura anti-deriva…verificable por el test
      estático de config" — pero ese test estático NUNCA se escribió (verificado:
      `tokens.test.ts` no mencionaba ningún `fontSize` key). En vez de borrar
      scaffolding que 4 lotes futuros van a necesitar, se agregó el test que faltaba
      (`test_font_size_scale_defines_all_eight_m3_typography_tokens`), haciendo
      verdadera la afirmación de `design.md` en lugar de aspiracional. Mutación real
      (`body-lg` 1rem→1.125rem) → RED exacto (16 passed/1 failed); restaurado → GREEN
      (17/17).
- [x] #9 `tests/unit/tokens.test.ts:107` — `test_radius_scale_includes_large_increased_and_full`
      afirmaba en el nombre lo OPUESTO de lo que el cuerpo verifica (`full` NO debe
      existir). Renombrado a `test_radius_scale_adds_large_increased_and_excludes_full`;
      cita `_Verificacion vitest:_` en
      `specs/frontend-design-system/spec.md:105` actualizada en sincronía.
- [x] #10 `tests/unit/components/UserMenuClient.test.tsx` — 3 tests llamados
      `test_avatar_initial_from_*` (singular) afirmaban en el cuerpo iniciales de DOS
      caracteres ("AG", "ZE", "MY"), inconsistente con el correctamente nombrado
      `test_avatar_initials_from_two_word_name`. Renombrados a plural.
- [x] #11 `tests/unit/AppTopBar.test.tsx` nunca importaba ni renderizaba `AppTopBar`
      (solo `AppTopBarClient`); `AppSidebar.test.tsx` tenía el problema inverso (solo
      `AppSidebar`, nunca `AppSidebarClient`) — dos pares Server/Client con
      convenciones opuestas y ninguna regla descubrible. Convención unificada y
      documentada en ambos archivos: el organismo puro vive en
      `tests/unit/{Name}.test.tsx`, su adapter cliente en
      `tests/unit/components/{Name}Client.test.tsx` (igual que
      `AppSidebarClient.test.tsx` ya vivía). Movido el contenido viejo a
      `tests/unit/components/AppTopBarClient.test.tsx`; creado
      `tests/unit/AppTopBar.test.tsx` NUEVO con 2 tests reales sobre el organismo
      puro. Mutación real (props swap en `AppTopBar.tsx`) → RED exacto (2/2 failed);
      restaurado → GREEN (2/2).
- [x] #12 El fixture `makeJwt` (9 líneas, base64url) estaba copy-pasteado en 12
      archivos de test (no 11 — recontado por grep). Extraído a
      `tests/unit/helpers/jwt.ts`, con el tipo `JwtTestClaims` SIN campo `roles` (solo
      `roles_json`) y SIN index signature — pasar `{ roles: {...} }` como objeto
      literal ahora es un ERROR de excess-property-check de TypeScript
      (`npm run typecheck` falla), no un no-op silencioso. 8 archivos migrados al
      import compartido (los otros 4 — `AuthGuard.test.tsx`, `oidc.test.ts`,
      `client.test.ts`, `useAuth.test.tsx` — NO se tocaron, tal como pidió el prompt;
      un lote separado es dueño de corregir su `roles` bare).
- [x] #13 `EXCLUDED_DIRS`/`collectTsxFiles`/`ROOT`/`relPath` duplicados verbatim en
      `no-hardcoded-colors.test.ts`, `token-ledger.test.ts`, y
      `native-control-themed-background.test.ts` (el hallazgo original solo nombraba
      dos; el tercero se confirmó por grep y se incluyó, tal como pidió el prompt).
      Extraídos a `tests/unit/helpers/tsxScan.ts`; los tres archivos ahora importan el
      helper compartido.
- [x] #14 `components/atoms/ModuleCard.tsx` (link + chip de icono + label +
      description + icono inyectado + flecha) vs. `components/molecules/UserIdentityBlock.tsx`
      (2 spans de texto) — regla de capa atómica aplicada inconsistentemente.
      `ModuleCard` es claramente el más compuesto de los dos (más compuesto incluso
      que `AppNav`, que sí es molecule) y ademas es la pieza que, mal clasificada,
      volvía a `ModuleCardList` un "molecule compuesto de un atom". Movido
      `ModuleCard.tsx` de `atoms/` a `molecules/`; actualizado el import en
      `ModuleCardList.tsx` y en `ModuleCard.test.tsx`. `UserIdentityBlock` no se tocó.
- [x] #15 `tests/unit/token-ledger.test.ts` — `extractAliases` solo matchea
      `--x: var(--y);`, así que `--cta-hover` (un literal derivado dentro del bloque
      "Transitional aliases") era invisible al ledger, mientras el header de
      `globals.css` prometía que TODOS los alias "resolve via var() indirection …
      never a duplicated triplet" (falso para `--cta-hover`) y el test
      `all_tokens_have_live_consumer_or_ledger_entry` implicaba cobertura total.
      Agregado `test_cta_hover_derived_literal_has_live_consumer` dedicado; corregido
      el comentario de `globals.css` para nombrar la excepción explícitamente.
      Mutación real (nombre de token inexistente) → RED exacto (2 passed/1 failed);
      restaurado → GREEN (3/3).
- [x] #16 `tests/unit/no-hardcoded-colors.test.ts:117-133` —
      `test_allowlist_entries_stay_accurate` itera `Object.entries(ALLOWLIST)` sobre
      un objeto vacío, así que el loop nunca corre y el test se reduce a
      `expect([]).toEqual([])` — no puede fallar hoy. Reutilizado el patrón de ancla
      de `native-control-themed-background.test.ts` (`totalControlsScanned >= 5`):
      agregado `expect(allTsxFiles.length).toBeGreaterThan(0)` al mismo test. Mutación
      real (`allTsxFiles = []`) → RED exacto (1 passed/1 failed); restaurado → GREEN
      (2/2).

Ninguno de los 16 hallazgos tenía superficie de comportamiento excepto los 3 con
evidencia TDD explícita arriba (#7, #8 vía guard nuevo, #11, #15, #16 vía anclas de
guard) — el resto son comentarios/nombres/estructura puros, verificados por lectura, no
por test, tal como pidió el prompt.

Verificar (comando final, corrido una sola vez, en orden): `npm run typecheck`;
`npm run lint`; `npm run test` (suite completa); `npm run build`.

Ver `sdd/figma-shell-home-migration/apply-progress` (lote 13) para la evidencia TDD
completa (RED→GREEN por archivo), la Work Unit Evidence, y los números exactos de gate.

---

## Lote 14 (correctivo): últimos dos diferidos — fixtures JWT bare `roles` (RISK-002) +
## literales `red`/`green` (T3)

- [x] G1 Migrados los 4 fixtures JWT restantes (`AuthGuard.test.tsx`, `oidc.test.ts`,
      `client.test.ts`, `useAuth.test.tsx`) al helper compartido
      `tests/unit/helpers/jwt.ts` (import `@/tests/unit/helpers/jwt`), eliminando sus
      copias locales de `makeJwt`. Cada `roles: { "p-1": "analyst" }` bare se convirtió a
      `roles_json: JSON.stringify({ "p-1": "analyst" })`, preservando la misma intención
      (mismo par proyecto→rol). **Ninguno de los 4 archivos asertaba nada sobre
      `claims.roles`** — confirmado leyendo los 4 archivos completos antes de tocarlos —
      así que el fixture roto (silenciosamente `{}`) nunca produjo un falso verde: la
      suite focalizada de los 4 archivos (76 tests) y la suite completa (593
      passed + 2 skipped) dan el MISMO resultado antes y después del fix. El
      comportamiento de ningún test cambió porque ninguno dependía de la premisa "sin
      roles" — RISK-002 queda cerrado sin sorpresas de comportamiento.
- [x] G2 Tokenizados los literales `red`/`green` de Tailwind restantes:
      - `app/(auth)/login/page.tsx:97` (banner de error de login) →
        `border-destructive/30 bg-destructive/10 text-destructive` (único cambio
        permitido en esa sección, literal→token, sin reestructurar).
      - `components/organisms/ChatPanel.tsx:167` (toast de error) →
        `bg-destructive/10 border-destructive/30 text-destructive`.
      - `components/organisms/CreateSourceForm.tsx:618-687` (banner de éxito al crear
        fuente + 3 mensajes de validación `role="alert"`) → contenedor a
        `border-success/30 bg-success/10`, los 4 textos internos (`text-green-800/700/600`,
        una sola escala) a `text-success`; los 3 `text-red-600` de validación a
        `text-destructive`.
      - Mapeo por significado: mensajes de error → `destructive` (NO `danger`,
        el alias transicional que el propio lote #9 ya marcó para baja — usar `danger`
        en consumidores nuevos habría ido en contra de esa migración); confirmaciones de
        éxito → `success`. `CreateSourceForm.tsx:706-710` ya usaba `danger` de un lote
        previo — no se tocó (no es un literal).
      - Sin necesidad de allowlist: los 4 tokens (`destructive`/`success` +
        `-foreground`) cubren los 10 literales encontrados.
- [x] G3 `tests/unit/no-hardcoded-colors.test.ts` ampliado: `TOKEN_BACKED_PALETTE_FAMILIES`
      pasa de `["indigo", "blue"]` a `["indigo", "blue", "red", "green"]`. Mutación real
      (no sintética): con el regex ya ampliado, se reintrodujo el literal original en
      `components/organisms/ChatPanel.tsx:167` → RED exacto (`offenders` = exactamente
      `["components/organisms/ChatPanel.tsx:167"]`, 1 failed/1 passed) → se restauró el
      token → GREEN (2/2). Antes de tocar los 3 componentes, el regex ya ampliado
      también se corrió contra el código sin migrar y devolvió exactamente los 10
      offenders esperados (los mismos 10 `file:line` de G2), confirmando que el guard
      caza literales de producción reales, no un caso sintético.

Verificar (comando final, corrido una sola vez, en orden): `npm run typecheck`;
`npm run lint`; `npm run test` (suite completa); `npm run build`.

Ver `sdd/figma-shell-home-migration/apply-progress` (lote 14) para la evidencia TDD
completa, la Work Unit Evidence, y los números exactos de gate.

---

## Lote 15 (correctivo): transacción de corrección del review `review-reliability`
## final (F1-F4) + registro de RELI3-005

Disparado por un sweep `review-reliability` final sobre el delta completo sin cubrir
(0 BLOCKER, 0 CRITICAL, 5 filas `info`). Confirmó limpio el ítem de mayor riesgo — el
`makeJwt` compartido es byte-equivalente a las 12 copias eliminadas, y `tsxScan` escanea
el mismo set de archivos —, refutó una afirmación del orquestador (ver F1), y encontró
un defecto preexistente fuera de alcance (RELI3-005, registrado, no reparado).

- [x] F1 `tests/unit/helpers/jwt.ts::JwtTestClaims` — el guard de compilación era más
      débil que su propia documentación: el excess-property-check de TypeScript solo
      rechaza un `roles` bare en un objeto literal FRESCO; un payload `const`-bound (la
      convención de `tests/unit/stores/authStore.test.ts`) lo sorteaba sin error.
      Agregado `roles?: never;` — cierra ambas formas (`TS2345`, "Types of property
      'roles' are incompatible"). Test de regresión de tipos nuevo,
      `tests/unit/helpers/jwt.test.ts::test_jwt_test_claims_rejects_roles_even_when_const_bound`,
      con `@ts-expect-error` sobre la llamada `const`-bound: `npm run typecheck` es el
      mecanismo de enforcement. Verificado quitando `roles?: never` temporalmente →
      `npm run typecheck` falla exacto en esa línea (`TS2578: Unused '@ts-expect-error'
      directive`); restaurado → limpio. Cabecera del archivo corregida para describir lo
      que realmente se aplica y por qué mecanismo.
- [x] F2 `lib/auth/displayName.ts` — la firma priority-chain usa checks de TRUTHINESS
      (`if (name)`, `if (email)`), no `?? `/`!== undefined`; esa distinción solo importa
      para un input presente-pero-VACÍO (`name === ""`, el shape real de un IdP
      Keycloak/Cognito sin given/family name). El comportamiento nuevo ya estaba
      implementado pero SIN test propio — las 3 pruebas existentes solo pasaban
      `undefined`. Agregados 3 tests nuevos en `displayName.test.ts` para los casos de
      string vacío. Mutación real: restaurado `if (name !== undefined)`/
      `if (email !== undefined)` → RED exacto (3/6 failed, razón correcta); restaurado
      el truthiness check → GREEN (6/6). Cabeceras de `displayName.ts` y
      `displayName.test.ts` corregidas (ya no afirman "`name` still wins when present
      (unchanged)").
- [x] F3 `tests/unit/helpers/jwt.ts` — la cabecera afirmaba que 4 fixtures seguían
      "DELIBERATELY NOT migrated" con sus propias copias locales de `makeJwt` y que "a
      separate batch owns correcting those four". El lote 14 ya migró las 4; un grep
      completo del repo no encuentra ningún fixture `makeJwt` con `roles` bare.
      Reescrita para describir el HEAD real (12/12 call sites migrados, cero copias
      locales) — corregida en la misma edición que cierra F1 (mismo archivo, misma
      sección de cabecera).
- [x] F4 `tests/unit/lib/auth/useCan.test.ts:243-247` —
      `test_use_can_anywhere_hook_is_not_exported` afirmaba `"useCanAnywhere" in
      useCanModule === false`, pero no distingue "no usado" de "usado": reintroducir el
      hook CON consumidores de producción reales también pone el test en rojo, por la
      misma razón que una reintroducción sin consumidores. Bloquea trabajo futuro
      legítimo sin probar nada sobre una decisión de autorización — un test de
      permisos que afirma forma de módulo, no una decisión de acceso. **Eliminado**
      (no reemplazado): un chequeo de export no usado es territorio de lint/análisis
      estático (`next lint`, `ts-prune`), no de test unitario; este archivo prueba
      decisiones de acceso (`canDo`/`canDoAnywhere`), no la forma del módulo.

**Registrado, NO reparado — RELI3-005** (defecto preexistente, fuera de alcance de
este cambio): `stores/authStore.ts:163` hace
`project_ids: decoded.project_ids as string[]` sin ningún chequeo `Array.isArray`, y
`isClaimAbsent` (línea 72) trata cualquier string no vacío como presente. Un claim
Cognito `custom:project_ids` entregado como el string CSV `"p-1,p-2"` (en vez de un
array real) llega a `authed` con `claims.project_ids` siendo un STRING, y
`lib/auth/useCan.ts::canDoAnywhere` (línea 99, `claims.project_ids.some(...)`) lanza
`TypeError: claims.project_ids.some is not a function` — los strings no tienen
`.some`. Reproducción exacta: un JWT con `project_ids: "p-1,p-2"` (string, no array)
pasa la validación de campos requeridos de `setSession` sin error, y la primera
llamada a `canDoAnywhere` desde `inicio` (Fase 7) explota. Es un problema de
robustez de contrato con el backend/IdP, no de este cambio — merece su propia
decisión sobre dónde vive la validación de forma del claim (¿`setSession`? ¿un
schema de validación compartido?). El builder compartido (`JwtTestClaims`) SIGUE sin
poder expresar un fixture deliberadamente mal formado para reproducir esto en un test
— sus campos son tipados (`project_ids?: string[]`), así que asignarle un string
también sería un error de tipos. Si se quisiera reproducir esto vía el builder
compartido sin debilitar la garantía de F1, la opción sería un segundo builder de
fixtures explícitamente "malformado" (tipo `unknown` a propósito) en un archivo
aparte — NO relajar `JwtTestClaims`. No implementado aquí; queda para el cambio
dueño de esta reparación.

Verificar (comando final, corrido una sola vez, en orden): `npm run typecheck`;
`npm run lint`; `npm run test` (suite completa); `npm run build`.

Ver `sdd/figma-shell-home-migration/apply-progress` (lote 15) para la evidencia TDD
completa, la Work Unit Evidence, y los números exactos de gate.
