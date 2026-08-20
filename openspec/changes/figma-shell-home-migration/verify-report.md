# Verify Report: figma-shell-home-migration

> Espejo de Engram sdd/figma-shell-home-migration/verify-report.
> Ejecutado sobre feat/figma-shell-home-migration (HEAD 134945183f629e562bf27c7eb76a03abbe8fed7b,
> 35 commits sobre dev, working tree limpio, rama pusheada).
> Re-verificacion COMPLETA post-reconciliacion de specs (lotes 8-11: fondo de controles
> nativos, fidelidad visual, decisiones de producto sobre el menu de usuario, cierre de
> deuda de documentacion). La corrida de verify anterior aprobo tras el lote 7; esta es la
> primera corrida donde contrato (specs) y codigo estan supuestamente reconciliados.
> Modo de persistencia: hybrid (Engram + archivo openspec). Modo de desarrollo: Strict TDD.
> Runner: npm run test (Vitest) / npm run build (Next.js) desde apps/frontend.

```yaml
schema: gentle-ai.verify-result/v1
verdict: pass-with-warnings
blockers: 0
critical_findings: 0
warning_findings: 1
suggestion_findings: 1
requirements: 22/22
scenarios: "46/46 (38 con verificacion vitest/playwright citada explicitamente; 8 sin cita explicita, de las cuales 3 son declaradas sin verificacion automatizada posible por limite de jsdom y 5 SI tienen cobertura real sin cita nombrada)"
typecheck_command: npm run typecheck (apps/frontend)
typecheck_exit_code: 0
lint_command: npm run lint (apps/frontend)
lint_exit_code: 0
lint_result: "0 errors, 1 pre-existing warning at app/(app)/chat/page.tsx:50 (react-hooks/exhaustive-deps)"
test_command: npm run test (apps/frontend, vitest run, FULL suite sin filtro)
test_exit_code: 0
test_result: "64 archivos de test passed (64), 587 passed, 2 skipped (589 total), 0 failed"
test_output_hash: sha256:90951d4b094736a9a4b2ab519b978630948cd85af3c5ce365d933f9b13154d1a
build_command: npm run build (apps/frontend, next build)
build_exit_code: 0
build_result: "compilo exitosamente, 8 rutas: /, /_not-found, /api/health, /auth/callback, /chat, /login, /logout, /sources"
build_output_hash: sha256:8d1292442cbc8daa93ccff1cf3ffda89e87f0472caefec7c250b375a8788bbfc
npm_deps_diff_vs_dev: "vacio, confirmado por git diff dev...HEAD -- apps/frontend/package.json"
```

## Veredicto

**PASS WITH WARNINGS.** 0 CRITICAL, 1 WARNING, 1 SUGGESTION. Los 4 gates fueron corridos de
forma independiente por este agente (no copiados de apply-progress.md) y coinciden
EXACTAMENTE con los numeros esperados: typecheck limpio, lint 0 errores mas 1 warning
preexistente, suite completa 587 passed mas 2 skipped y 0 failed en 64 archivos, build con 8
rutas. Los 6 puntos load-bearing senalados para esta corrida fueron verificados por lectura
directa de codigo fuente y de tests reales, no por narrativa de apply-progress, y los 6
pasan.

## Gates (corridos por este agente, apps/frontend, en orden)

| Gate | Comando | Exit | Resultado |
|---|---|---|---|
| Typecheck | npm run typecheck | 0 | Limpio, 0 errores |
| Lint | npm run lint | 0 | 0 errores; 1 warning preexistente (chat/page.tsx:50, react-hooks/exhaustive-deps, archivo con diff cero contra dev) |
| Test (suite completa) | npm run test | 0 | 64 archivos, 587 passed, 2 skipped (589), 0 failed |
| Build | npm run build | 0 | Compilo, 8 rutas: /, /_not-found, /api/health, /auth/callback, /chat, /login, /logout, /sources |

Los cuatro numeros coinciden exactamente con lo esperado. No se corrio npm run dev en ningun
momento (instruccion explicita de esta corrida, por el riesgo conocido de corrupcion de
.next).

## Los 6 puntos load-bearing, verificados uno por uno

### 1. Invariante C2 (el shell siempre tiene una ruta viva a /sources)

CONFIRMADO: el test existe y fallaria si la ruta desapareciera. La invariante vive hoy en
tests/unit/components/UserMenuClient.test.tsx, test test_user_menu_renders_gestion_de_fuentes_link,
que renderiza el menu real, abre el dropdown y afirma que el menuitem "Gestion de fuentes"
tiene href="/sources". Es una asercion de DOM real sobre un componente montado, no un
string estatico. apply-progress.md (lote 10) registra la prueba de mutacion real: se
removio el bloque JSX de "Gestion de fuentes" de UserMenuClient.tsx, se corrio el archivo,
resultado 1 failed (exactamente este test) mas 14 passed; se restauro y volvio a 21/21
verde. Confirma que el test depende del contenido real, no es vacuo.
AppSidebarClient.test.tsx complementa con un test negativo
(test_sidebar_no_longer_renders_sources_link) que documenta la ausencia deliberada en el
sidebar, sin fingir que la invariante vive ahi tambien.
Veredicto: PASS. La invariante fue relocalizada correctamente por segunda vez (sidebar,
luego AppSidebarClient incondicional, luego menu de usuario) y el guard real la sigue.

### 2. Requirement de contraste alfa-compuesto

CONFIRMADO: el gate lee el codigo fuente real, no hardcodea el par. El segundo describe de
tests/unit/token-contrast.test.ts (test_appnav_active_state_composited_pair_meets_contrast_ratio)
lee literalmente components/molecules/AppNav.tsx y components/organisms/AppSidebar.tsx con
readFileSync, extrae por regex el ternario isActive real, el token bg alfa que ese ternario
aplica y el token de texto que aplica HOY, compone el fondo sobre --card al alfa extraido, y
exige >=4.5:1 contra el token de texto -- nada de esto esta hardcodeado como string literal
a comparar. El test ademas lanza un error explicito si AppSidebar.tsx deja de usar bg-card,
protegiendo contra que el backdrop asumido quede obsoleto en silencio.
La inspeccion del AppNav.tsx actual confirma que el estado activo usa
"bg-accent/20 text-foreground font-semibold" -- el token de texto activo hoy es
text-foreground (fix del hallazgo 4R C1), no text-accent-foreground. Si alguien revirtiera
a text-accent-foreground, el regex extraeria ese token dinamicamente y recalcularia el
contraste real (~1.48:1, el mismo numero documentado en el hallazgo C1 original), y el test
fallaria solo, sin edicion manual.
Veredicto: PASS.

### 3. Guard de fondo de controles nativos

CONFIRMADO en ambos aspectos. tests/unit/native-control-themed-background.test.ts acumula
offenders con el formato relPath:lineNumber (por ejemplo
components/organisms/ChatComposer.tsx:56) y los reporta via expect(offenders).toEqual([])
-- el mensaje de fallo de Vitest muestra el array completo de archivo:linea, cumpliendo el
requisito de nombrar la ubicacion exacta.
El segundo test, test_allowlist_entries_stay_accurate, no es el patron vacuo
expect([]).toEqual([]): re-parsea la etiqueta real en la linea allowlisted
(SourceConfigFields.tsx:227) y falla si ya no hay tag ahi, si el control ahora si resuelve a
un bg tematico, o si ya no es type=file. La mutacion registrada en apply-progress.md (lote
8) lo confirma empiricamente: cambiar type=file a type=text en esa linea, sin tocar su
falta de fondo, produjo RED exacto en test_allowlist_entries_stay_accurate con el mensaje
que indica que la razon ya no aplica -- prueba directa de que la entrada del allowlist no
es un cheque trivial.
Veredicto: PASS.

### 4. root-route-renders-inicio: la ubicacion como frontera de seguridad

CONFIRMADOS los tres hechos:
- app/(app)/page.tsx existe (leido directamente) y renderiza HomeClient como server
  component dentro del grupo (app).
- app/page.tsx no existe en el filesystem (confirmado por busqueda directa sobre app/) y
  ademas hay una asercion runtime dedicada en tests/unit/root-layout.test.tsx que usa
  existsSync sobre esa ruta y exige false.
- El acceso anonimo a / redirige a /login: tests/unit/app/home-page.test.tsx, test
  test_unauthenticated_root_visit_redirects_to_login, monta AppLayout mas HomePage reales
  con authStore en estado anon, usa timers falsos para vaciar el setTimeout(0) de
  AuthGuard, y afirma que el mock de router.replace fue llamado con "/login" -- una
  asercion sobre la llamada real al router, no solo "no renderizo nada" (ese era
  exactamente el defecto T1 del review 4R, ya reparado: antes el test solo verificaba
  ausencia de render, que AuthGuard garantiza via return null sin importar si el redirect
  realmente dispara).
Veredicto: PASS, los tres hechos estan probados, no solo narrados.

### 5. Fix de identidad duplicada (getDisplayName)

CONFIRMADO con el test real, no con la narrativa. lib/auth/displayName.ts devuelve
email.split("@")[0] cuando name esta ausente. El test
test_dropdown_shows_email_local_part_as_primary_and_full_email_as_secondary_when_no_name en
UserMenuClient.test.tsx monta el menu real con email sbenitez@mobeats.io sin name, abre el
dropdown, y afirma que existen dos nodos de texto distintos: "sbenitez" (linea primaria) y
"sbenitez@mobeats.io" (linea secundaria) -- si ambas lineas mostraran la misma cadena, la
primera asercion fallaria, porque no habria ningun nodo cuyo texto fuera exactamente
"sbenitez" si la linea primaria mostrara el email completo. displayName.test.ts complementa
con el test puro de la funcion.
Veredicto: PASS.

### 6. Cobertura requirement-test en las 5 specs (muestreo representativo, no solo existencia)

Se leyeron las 5 specs completas (22 requirements, 46 scenarios, 38 con cita de
verificacion explicita) y se inspeccionaron directamente los cuerpos de test -- no solo sus
nombres -- para una muestra representativa que cubre cada dominio y las clases de defecto
ya conocidas en este cambio (test vacuo, capa incorrecta, fixture obsoleto, orden falso):
token-contrast.test.ts (ambos describes), native-control-themed-background.test.ts,
no-hardcoded-colors.test.ts (ambos tests, confirma allowlist real no vacia),
token-ledger.test.ts, UserMenuClient.test.tsx (los 5 tests D1/D2/D4/D5 mas la ausencia de
Usuarios/Roles), AppSidebarClient.test.tsx (los 3 tests), displayName.test.ts,
AppSidebar.test.tsx (los 3 tests, incluida la exclusividad de aria-current),
ModuleCard.test.tsx y ModuleCardList.test.tsx (flecha y estado vacio),
GreetingHeader.test.tsx (estado vacio), UserIdentityBlock.test.tsx (orden
nombre-antes-que-rol), modules.test.ts (selector puro visibleModules), oidc.test.ts
(test_handle_callback_redirects_to_home_on_success, y se verifico ademas que
test_handle_callback_calls_set_session_with_id_token corresponde efectivamente a
user.id_token en oidc.ts linea 240 -- la spec de frontend-auth senala una correccion de
nomenclatura respecto de tasks.md, y se confirmo que la spec, no tasks.md, describe la
implementacion real), home-page.test.tsx, root-layout.test.tsx, tokens.test.ts (on-primary,
no-light-literal).

Resultado: en la muestra inspeccionada, cada test citado afirma exactamente lo que su
escenario describe. No se encontro ningun caso de la clase de defecto ya vista varias veces
en este cambio (test que existe pero verifica otra cosa). No se re-verificaron los 46
escenarios uno por uno con el mismo nivel de detalle por costo/beneficio, pero la muestra
cubre los 5 dominios y las areas de mayor riesgo historico (C1/C2/C3/T1/T2/T3/F1/F2/G1/G2/D1-D5).

## Puntos conocidos y aceptados -- confirmados como registrados, no relitigados

| Punto | Confirmacion |
|---|---|
| Login de Figma fuera de alcance; 4 frames diferidos al batch #2; cero dependencias npm nuevas | git diff dev...HEAD sobre package.json esta vacio |
| Usuarios/Roles y permisos deliberadamente ausentes del menu | Leido UserMenuClient.tsx: no existen esas entradas; test_user_menu_does_not_render_usuarios_or_roles_entries_yet lo confirma |
| Menu no gateado por rol (decision D3 temporal) | Confirmado: UserMenuClient.tsx renderiza "Gestion de fuentes" para cualquier claims autenticado, sin chequeo de rol |
| Copy de estados vacios pendiente de revision de diseno | Confirmado marcado como tal en comentarios de ModuleCardList.tsx y GreetingHeader.tsx |
| Radio de 12px del chip de icono es eleccion razonada, no medida Figma | Confirmado en la prosa de frontend-home/spec.md (module-card-navigates-to-chat) |
| Property 1=Variant2 sigue sin verificar en Figma | Confirmado como riesgo abierto en apply-progress.md (lotes 7 a 10) |
| Escenarios sin verificacion automatizada por diseno (geometria del navbar, centrado de inicio) | Confirmado: declarados explicitamente en el propio texto del scenario, sin asercion de vitest posible, documentado asi explicitamente -- no ocultos, no reportados como brecha |
| 4 fallos E2E preexistentes en chat/page.tsx, cero diff en esta rama | git diff dev...HEAD --stat sobre app/(app)/chat/page.tsx esta vacio, confirma cero diferencia |
| 16 hallazgos de legibilidad del 4R, diferidos | Referenciados de forma consistente en los riesgos de los lotes 7 a 10, sin resolver, deliberadamente fuera de alcance |

## Hallazgos

### WARNING -- design.md linea 163 quedo desactualizada tras el lote 10

design.md (tabla "Cambios de archivos", corregida en el lote 6 tras el hallazgo 4R C2)
todavia afirma que AppSidebarClient.tsx "restaura esa entrada de forma incondicional"
(Fuentes) en el sidebar. Eso describe el estado posterior al lote 6, pero el lote 10
(decision D1) movio esa entrada del sidebar al menu de usuario -- el propio
apply-progress.md lo documenta con evidencia RED-GREEN, y el spec
frontend-app-shell/spec.md (requirement sidebar-consultas-shell) si refleja correctamente
el estado actual (ningun destino de backoffice vive en el sidebar). Es decir: specs y
codigo estan consistentes entre si; solo design.md quedo desalineado en esa linea
especifica. No bloquea el archive porque design.md es, segun la propia convencion de este
cambio, un artefacto de planificacion congelado (ver la nota de apply-progress.md sobre
HomeClient.tsx no listado en esa misma tabla) -- pero conviene una pasada de
reconciliacion antes de archivar para que un futuro lector de design.md no re-derive una
version obsoleta de la ubicacion de "Gestion de fuentes".

### SUGGESTION -- algunos escenarios de spec no citan un nombre de test explicito aunque si estan cubiertos

8 de los 46 escenarios (frontend-app-shell: 2; frontend-design-system: 4; frontend-home: 2)
no llevan una linea de verificacion vitest explicita. De estos, 3 son los casos
legitimamente sin test posible por el limite de jsdom (declarados como tales). Los 5
restantes (por ejemplo "no queda ningun literal de la paleta clara", "el grep confirma
cero tokens huerfanos") si tienen cobertura real (confirmado por lectura directa de
tokens.test.ts y token-ledger.test.ts), solo que la prosa del escenario no cita el nombre
del test que lo cubre. Cosmetico, no bloqueante -- mejora la trazabilidad futura si se
agrega la cita explicita.

## Conteo de requirements/scenarios

22 requirements y 46 scenarios en las 5 specs de este cambio (frontend-app-shell 4/10,
frontend-auth 1/3, frontend-design-system 10/18, frontend-e2e 2/3, frontend-home 5/12).
38 scenarios citan un nombre de test explicito; los 8 restantes se dividen entre
"cubiertos pero sin cita explicita" (5, ver SUGGESTION) y "declarados sin verificacion
automatizada posible" (3, aceptado por diseno).

## tasks.md -- estado de tareas

52/52 tareas numeradas (Fases 0 a 9) en estado completo, mas el Lote 10 correctivo (D1 a
D5, 5/5 completas). Ningun checkbox pendiente. El estado del archivo coincide con el
estado real del codigo en todos los puntos verificados arriba.
