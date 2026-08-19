# Verify Report: figma-shell-home-migration

> Espejo de Engram sdd/figma-shell-home-migration/verify-report.
> Ejecutado sobre feat/figma-shell-home-migration (11 commits sobre dev, working tree limpio).
> Modo: Strict TDD activo. Runner: npm run test (Vitest) desde apps/frontend.

## Veredicto

FAIL (1 CRITICAL, 3 WARNING, 0 SUGGESTION).

Los cuatro gates automatizados corren en verde con numeros reproducidos de forma independiente
(no copiados de apply-progress.md). El bloqueo es de fidelidad de escenario: la verificacion
nombrada por el spec para module-visibility-role-scoped (frontend-home) existe como test literal
y pasa, pero no ejercita ningun rol -- es el mismo patron de "test que pasa por una razon
distinta a la que dice el escenario" que este cambio ya encontro y reparo dos veces (Task A, Task C).

## Gates re-ejecutados (evidencia propia, no copiada)

| Gate | Comando | Resultado |
|---|---|---|
| Typecheck | npm run typecheck | Limpio, 0 errores |
| Lint | npm run lint | 0 errores, 1 warning preexistente sin relacion (app/(app)/chat/page.tsx:50, react-hooks/exhaustive-deps -- archivo con diff cero vs dev, confirmado por git diff dev...HEAD) |
| Unit tests | npm run test | 61 archivos, 559 passed + 2 skipped (561), 0 failed -- coincide exactamente con lo declarado en apply-progress.md |
| Build | npm run build | Compilo, 11/11 paginas estaticas, / listada como dynamic sin colision de ruta |
| E2E -- archivos de este lote | playwright test shell-and-home.spec.ts unauthenticated.spec.ts | 6/6 passed |
| E2E -- control de regresion | playwright test analyst-flow.spec.ts token-storage.spec.ts viewer-flow.spec.ts | 6 passed, 4 failed (10 tests reales en estos 3 archivos, confirmado con --list) |

Nota sobre el 12 passed, 4 failed de apply-progress.md: el propio texto etiqueta esa cifra como
perteneciente solo a los 3 archivos de regresion, pero esos 3 archivos tienen exactamente 10 tests
(4+4+2, confirmado con playwright test --list), no 16. La aritmetica solo cierra si 12 passed,
4 failed es el TOTAL del suite completo de 5 archivos (16 tests): 6 (shell-and-home mas
unauthenticated) + 6 (de los 10 de regresion) = 12 passed, 4 failed. Confirmado por mi propia
ejecucion independiente, que reproduce exactamente ese 6+4 en el segundo grupo. La cifra final es
correcta; el rotulo que la acompana en apply-progress.md es ambiguo/impreciso (WARNING menor, no
bloqueante).

Los 4 fallos de E2E (analyst-flow.spec.ts x3, viewer-flow.spec.ts::viewer_puede_preguntar_y_ver_respuesta)
se confirmaron, por inspeccion directa de codigo, causados por
app/(app)/chat/page.tsx:75 (projectIds.length > 1, gate del combobox de proyecto).
git diff dev...HEAD -- "apps/frontend/app/(app)/chat/page.tsx" da 0 lineas -- archivo
genuinamente no tocado por ningun commit de este cambio. Confirmado no relacionado con ningun
requirement de este cambio.

## Matriz de cobertura de requirements (16/16 mapeados, 15 conformes, 1 CRITICAL)

### frontend-design-system (7)

| Requirement | Implementado | Verificacion nombrada existe | Fidelidad de escenario |
|---|---|---|---|
| m3-dark-root-tokens | Si (globals.css, tailwind.config.ts) | test_root_tokens_use_correct_on_primary_value (tokens.test.ts:47) | OK |
| m3-error-warning-scheme-defined | Si | test_error_warning_tokens_have_defined_dark_values (tokens.test.ts:70), test_error_warning_tokens_meet_contrast_ratio (token-contrast.test.ts:91) | OK |
| radius-typography-and-elevation-foundation | Si -- sin clave full propia, 2xl=20px, Wix_Madefor_Text cableada | test_radius_scale_includes_large_increased_and_full, test_layout_applies_wix_madefor_text_to_body, test_elevation_1_utility_combines_both_shadow_layers | OK |
| transitional-token-aliasing | Si, var() indirection | test_transitional_tokens_alias_to_m3_successors | OK -- recuento re-verificado por grep propio (ver abajo) |
| no-hardcoded-color-literals | Si -- grep propio sobre los 8 archivos: 0 coincidencias | test_no_hardcoded_color_literals_remain | OK |
| no-dead-css-ledger | Si, gate ejecutable real (token-ledger.test.ts) | test sin nombre unico fijado por el spec, presente | OK |
| textfield-primitive-lands-adoption-deferred | Si | test_text_field_primitive_renders_label_and_trailing_icon | OK |

### frontend-app-shell (2)

| Requirement | Estado |
|---|---|
| navbar-replaces-legacy-header | OK -- test_navbar_renders_existing_role_literal deriva el rol real de authStore/projectStore (no vacuo). Header legacy eliminado en el mismo commit (3620d1e), sin vitest dedicado tal como el propio spec anticipa. |
| sidebar-consultas-shell | OK -- test_sidebar_consultas_renders_inicio_variant. El escenario del spec no menciona rol/sesion, asi que probar el componente puro con items fijos es fiel al texto del escenario. |

### frontend-home (4)

| Requirement | Estado |
|---|---|
| root-route-renders-inicio | OK -- app/page.tsx eliminado, app/(app)/page.tsx creado (confirmado por filesystem + build). test_root_route_renders_inicio_not_redirect y test_unauthenticated_root_visit_redirects_to_login (home-page.test.tsx) renderizan AppLayout real con AuthGuard, no un mock -- frontera de seguridad genuinamente ejercitada. |
| home-greeting-and-module-grid | OK -- test_home_greeting_interpolates_authenticated_user_name prueba el componente puro con name fijo, pero a diferencia del hallazgo de abajo, la integracion con una sesion real SI esta cubierta en otro test (home-page.test.tsx usa un JWT con name: Mara y afirma el saludo correspondiente). Cobertura completa entre los dos archivos. |
| module-visibility-role-scoped | CRITICAL -- ver detalle abajo. |
| module-card-navigates-to-chat | OK -- test_module_card_navigates_to_chat afirma href=/chat sobre un next/link real. |

### frontend-auth (delta, 1)

| Requirement | Estado |
|---|---|
| auth-callback-intercambia-code-por-token (MODIFIED) | OK para la parte load-bearing: router.push a / confirmado en lib/auth/oidc.ts; test_handle_callback_redirects_to_home_on_success existe renombrado in situ (mismo archivo, misma posicion -- confirmado, NO fue borrado y recreado) asertando router.push a /. test_handle_callback_clears_store_and_redirects_on_error intacto. WARNING sobre el tercer escenario -- ver detalle abajo. |

### frontend-e2e (delta, 2)

| Requirement | Estado |
|---|---|
| shell-and-home-smoke | OK -- authenticated_user_sees_shell_and_home_on_root_route, module_card_activation_navigates_to_chat, ambos pasan en Chromium real (re-ejecutado, 6/6). |
| unauthenticated-root-redirects-to-login | OK -- unauthenticated_root_visit_redirects_to_login, pasa en Chromium real. |

## CRITICAL

### 1. module-visibility-role-scoped -- las verificaciones nombradas no ejercitan ningun rol

El escenario del spec dice literalmente:

  GIVEN una sesion autenticada como viewer y otra como org_admin
  WHEN cada una renderiza la pantalla de inicio
  THEN ambas ven exactamente las mismas dos cards de modulo
  Verificacion vitest: test_all_prd_roles_see_both_batch_one_module_cards

tests/unit/components/ModuleCardList.test.tsx si tiene un test llamado
test_all_prd_roles_see_both_batch_one_module_cards -- y pasa -- pero el cuerpo del test es:

  it("test_all_prd_roles_see_both_batch_one_module_cards", () => {
    render(<ModuleCardList modules={BOTH_MODULES} />);   // array hardcodeado, sin claims
    ...
  });

No hay ninguna sesion, ningun JWT, ningun claim de rol, ni una sola invocacion a visibleModules
con viewer u org_admin. El mismo patron se repite en test_missing_role_renders_zero_module_cards
(pasa modules=[] directo). El propio encabezado del archivo lo admite: "Module-visibility
filtering... is HomeClient's job -- this component only renders whatever list it is given" -- pero
la spec asigno estos dos nombres de verificacion exactamente a este archivo, y esos dos tests no
prueban lo que el escenario describe. Esto es precisamente el patron que el propio cambio ya
encontro y reparo dos veces (Task A en useCan.test.ts, Task C en tests/e2e/helpers/auth.ts):
un test con el nombre correcto que pasa por una razon distinta a la enunciada por el escenario.

Verificado por busqueda exhaustiva: no existe en todo el repositorio ningun test que renderice el
flujo de inicio (o cualquier componente que consuma visibleModules) con una sesion org_admin.
HomeClient.tsx -- el unico punto de integracion real claims -> visibleModules -> ModuleCardList --
no tiene ningun archivo de test dedicado. La cobertura mas cercana es
modules.test.ts::test_visible_modules_filters_by_can_do_anywhere_for_zero_one_and_many_memberships,
que prueba la funcion pura visibleModules con roles viewer y analyst (nunca org_admin
explicitamente, ni una comparacion directa viewer===org_admin) -- bajo un nombre de test
distinto al que el spec cita. Hay defensa en profundidad parcial (la tabla ROLE_PERMISSIONS de
useCan.ts si tiene un test dedicado por cada uno de los 5 roles, preexistente, sin tocar por este
cambio), pero la verificacion nombrada por el spec, especificamente, no cubre el escenario al que
esta atada.

Accion recomendada: o (a) agregar un caso a modules.test.ts que compare explicitamente
visibleModules para viewer y org_admin bajo ese nombre de test, o (b) crear
HomeClient.test.tsx que monte HomeClient con dos sesiones (viewer, org_admin) y afirme que
ambas ven las mismas 2 cards -- y renombrar/reescribir los dos tests de ModuleCardList.test.tsx
para que dejen de reclamar nombres de escenario que no cubren.

## WARNING

### 2. globals.css no es internamente consistente sobre la cifra de contraste On Primary

El comentario de cabecera del archivo (linea 13) todavia dice:
"On Primary -> --primary-foreground (#11646c -- never white; 5.13:1, the tightest pair)" --
sin la salvedad "shipped". El comentario detallado inmediatamente encima de la variable
(lineas 44-51) si documenta correctamente "4.92:1 shipped ... token-contrast.test.ts asserts the
shipped HSL, not the hex". design.md y el test estan alineados en 4.92:1; el resumen de cabecera
del propio globals.css no lo esta. No es un problema funcional (ningun test ni CSS depende de esa
linea de comentario), pero es exactamente el tipo de inconsistencia que el prompt pidio confirmar
que NO existiera ("verify all three agree") -- y dentro de un mismo archivo, no lo hace.

### 3. El tercer escenario de frontend-auth hereda un nombre de verificacion que no coincide con el test ni con el comportamiento real (preexistente, no introducido por este cambio)

La spec (delta, restableciendo el requirement completo) dice:

  Verificacion vitest: test_handle_callback_calls_set_session_with_access_token

El test real en tests/unit/lib/auth/oidc.test.ts se llama
test_handle_callback_calls_set_session_with_id_token, y la implementacion
(lib/auth/oidc.ts::handleCallback) efectivamente llama setSession(user.id_token), no
access_token -- con un comentario explicito en el codigo explicando por que (el backend valida
aud + custom claims que solo trae el ID token de Cognito). Confirmado con
git show dev:.../oidc.test.ts que este nombre YA existia asi en dev, antes de esta rama --
no es un defecto introducido por figma-shell-home-migration. tasks.md (8.1) instruyo
explicitamente no tocar este escenario ("quedan sin cambios"), asi que el apply-progress hizo
exactamente lo pedido. El hallazgo es que la nueva spec delta restablece la prosa completa del
requirement (incluida esta cita textual desactualizada) sin corregirla, perpetuando una deriva
spec-test preexistente en un documento que este mismo cambio reescribio. No bloquea este cambio --
esta fuera de su alcance declarado -- pero queda documentado para que un lote futuro lo corrija.

### 4. Discrepancia decimal cosmetica en el comentario de token-contrast.test.ts

El comentario en la linea ~131 dice "~4.93:1"; globals.css/design.md dicen "4.92:1". Ninguno de
los dos valores se afirma como assert exacto (el test solo verifica el piso normativo >=4.5:1), asi
que no hay impacto funcional -- solo imprecision de redondeo manual entre comentarios.

## Confirmacion de "known items" (no relitigados, solo confirmados como registrados)

- Login fuera de alcance: confirmado -- unico cambio en login/page.tsx es el parche de
  literal->token de la linea 82, sin rediseno.
- 4 frames diferidos (1873:18817, 1873:18821/18841, 1873:18802): confirmado documentado
  en specs/frontend-app-shell/spec.md ("Alcance diferido"). Cero dependencias npm nuevas
  confirmado por git diff dev...HEAD -- apps/frontend/package.json apps/frontend/package-lock.json
  -> 0 lineas.
- Sin clave full en la escala de radios: confirmado -- tailwind.config.ts no declara full;
  spec, test y ModuleCard.tsx (que usa rounded-full nativo) estan de acuerdo.
- On Primary 4.92:1 shipped: confirmado en globals.css (comentario detallado),
  token-contrast.test.ts (assert del piso normativo sobre el HSL real) y design.md -- de acuerdo
  entre si, salvo el WARNING #2 sobre el comentario de cabecera residual.
- HomeClient.tsx inferido: confirmado registrado como tal en su propio encabezado y en
  apply-progress.md; no se oculto.
- ModuleCard's Property 1=Variant2 sin verificar en Figma: confirmado documentado como
  asuncion explicita en components/atoms/ModuleCard.tsx (comentario de archivo) y en
  ModuleCard.test.tsx -- no promovido a hecho confirmado.
- 4 fallos E2E preexistentes por app/(app)/chat/page.tsx: confirmado con git diff (0 lineas
  de diferencia vs dev) y por inspeccion directa de la linea 75 (projectIds.length > 1) -- causa
  genuinamente ajena a los requirements de este cambio.

## Re-verificacion especifica solicitada (load-bearing)

- Redirect post-callback a / con test actualizado in situ: confirmado. Mismo archivo, misma
  posicion relativa de bloque, test renombrado de
  test_handle_callback_redirects_to_chat_on_success (en dev) a
  test_handle_callback_redirects_to_home_on_success, no borrado y recreado.
- / detras de AuthGuard: confirmado. app/page.tsx no existe en el filesystem;
  app/(app)/page.tsx existe; AuthGuard.tsx (sin diff vs dev) envuelve TODO el shell en
  app/(app)/layout.tsx, no solo main. home-page.test.tsx::test_unauthenticated_root_visit_redirects_to_login
  y el E2E unauthenticated_root_visit_redirects_to_login confirman la frontera de seguridad de
  extremo a extremo.
- No-dead-CSS, recuento propio: grep independiente sobre .tsx (excluyendo tests/) confirma
  exactamente lo documentado -- nav/nav-foreground: 4 sitios en 3 archivos
  (AppNav.tsx:79, UserMenuClient.tsx:106, ChatPanel.tsx:125,149); cta/cta-foreground/
  cta-hover: 5 ocurrencias en 4 archivos (login/page.tsx:102, DuplicateNameDialog.tsx:193,
  ChatComposer.tsx:74-75, CreateSourceForm.tsx:731). Ningun token cayo a cero consumidores; el
  alias sigue siendo la decision correcta, no CSS muerto.

## Cumplimiento de tareas

tasks.md reclama 52/52 marcadas como completas. Spot-check de archivos citados (globals.css,
tailwind.config.ts, oidc.ts, ModuleCard.tsx, app/(app)/page.tsx, app/(app)/layout.tsx,
AuthGuard.tsx, HomeClient.tsx, token-ledger.test.ts, home-page.test.tsx, AppSidebar.test.tsx,
AppTopBar.test.tsx, GreetingHeader.test.tsx, ModuleCard.test.tsx, ModuleCardList.test.tsx,
openspec/config.yaml) contra lo que cada tarea declara: coincide en todos los casos. La unica
discrepancia encontrada no es de existencia de archivo sino de calidad del contenido del test
(CRITICAL #1 arriba).

## Cumplimiento con Strict TDD

Evidencia TDD Cycle en apply-progress.md presente y detallada para las 9 fases mas Tasks A/B/C.
Cross-referenciada contra ejecucion real: la suite completa (559/561, 0 failed) confirma que el
estado GREEN reportado es real hoy, no solo en el momento del commit. No se encontraron tautologias,
ni ghost loops, ni asserts sin llamada a codigo de produccion. El unico defecto de calidad de test
encontrado (CRITICAL #1) no es una tautologia ni un smoke-test vacio en el sentido estricto del
checklist -- es un desajuste entre el nombre de verificacion que el spec exige y lo que el test
realmente ejercita.
