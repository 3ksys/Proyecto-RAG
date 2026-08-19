# Verify Report: figma-shell-home-migration

> Espejo de Engram sdd/figma-shell-home-migration/verify-report.
> Ejecutado sobre feat/figma-shell-home-migration (14 commits sobre dev, working tree limpio).
> Re-verificacion de cierre sobre el lote 5 correctivo (commits 49a1777, 20b7c93, c6f69f2).
> Modo: Strict TDD activo. Runner: npm run test (Vitest) desde apps/frontend.

```yaml
schema: gentle-ai.verify-result/v1
evidence_revision: sha256:93f18c1adf39b7febfccb72f56e4754195f1ddd7d52f91c9423f823b64bef0ff
verdict: pass
blockers: 0
critical_findings: 0
requirements: 16/16
scenarios: 28/28
test_command: npm run test (apps/frontend, vitest run)
test_exit_code: 0
test_output_hash: sha256:93f18c1adf39b7febfccb72f56e4754195f1ddd7d52f91c9423f823b64bef0ff
build_command: npm run build (apps/frontend, next build)
build_exit_code: 0
build_output_hash: sha256:8723632045c71301b61252b1cb6eb7eafb14a7f7c58e63f624aaae404360f59a
```

## Veredicto

PASS. 0 CRITICAL, 0 WARNING, 0 SUGGESTION. El unico CRITICAL de la corrida anterior
(module-visibility-role-scoped, frontend-home) esta cerrado por el lote 5 correctivo, y los 3
WARNING quedan cerrados. Gates re-ejecutados de forma independiente en esta corrida (no copiados
de apply-progress.md ni del reporte anterior).

## Correccion aceptada al reporte anterior

El reporte de verify previo (sdd/figma-shell-home-migration/verify-report, observation #2076)
afirmo que ningun test en el repo renderiza el flujo de inicio con una sesion org_admin y que
visibleModules nunca se invocaba con roles reales. Esa afirmacion era incorrecta:
tests/unit/lib/navigation/modules.test.ts (sin modificar por el lote 5) SI invoca
visibleModules con objetos Claims reales construidos a mano via makeClaims -- cubre cero
memberships, una membresia con viewer y muchas memberships con analyst/sin rol reconocido.
Verificado en este pase: types/api.ts:178 declara roles: Record<string, string> como el campo
de la interfaz Claims; ese archivo de test construye un objeto Claims directamente, sin pasar
por JWT ni por authStore.setSession -- por lo tanto roles: (bare) es el campo correcto ahi, y
NO es una instancia del defecto roles_json que Task A/Task C repararon en otras partes del
cambio. Confirmado tambien que authStore.ts:127-135 decodifica el JWT leyendo unicamente
decoded.roles_json (nunca decoded.roles), lo que explica por que ese defecto especifico solo
aplica a caminos que pasan por authStore, no a modules.test.ts. viewer es el rol PRD de
menor privilegio y los cinco roles otorgan READ por igual, asi que es el caso vinculante; la
ausencia de un caso literal org_admin no era un hueco de cobertura. Esta correccion se acepta
sin relitigar.

## Gates re-ejecutados de forma independiente en este pase

| Gate | Comando | Resultado |
|---|---|---|
| Typecheck | `npm run typecheck` | Limpio, 0 errores |
| Lint | `npm run lint` | 0 errores, 1 warning preexistente sin relacion (`app/(app)/chat/page.tsx:50`, `react-hooks/exhaustive-deps`) |
| Unit tests | `npm run test` | 62 archivos, 561 passed + 2 skipped (563 total), 0 failed -- coincide exactamente con lo declarado en apply-progress.md (lote 5) y con la cifra que reporto el orquestador |
| Build | `npm run build` | Compilo, `/` listada como dynamic, 11 rutas generadas, sin colision |
| Mutacion (Task E, reproducida) | `visibleModules` mutado a `return registry;` sin filtrar, luego `npm run test -- HomeClient` | RED por la razon correcta: `renders zero module cards...` -> `AssertionError: expected [...] to have a length of +0 but got 2`. El otro test del archivo siguio en verde (no depende del filtro) |
| Restauracion | `git diff -- apps/frontend/lib/navigation/modules.ts` tras revertir la mutacion | 0 lineas de diferencia -- implementacion restaurada verbatim |
| Re-confirmacion GREEN | `npm run test -- HomeClient modules.test.ts` | 4/4 passed (2 archivos) |
| Working tree | `git status --porcelain` (antes y despues de la mutacion de prueba) | Limpio en ambos casos |
| Alcance de los 3 commits nuevos (49a1777, 20b7c93, c6f69f2) | `git log --stat` | Solo tocan ModuleCardList.test.tsx, HomeClient.test.tsx (nuevo), globals.css, token-contrast.test.ts, specs/frontend-home/spec.md, specs/frontend-auth/spec.md, apply-progress.md, verify-report.md -- cero produccion (HomeClient.tsx y modules.ts no aparecen en ningun diff de estos 3 commits) |

No se re-corrio `npm run test:e2e` en este pase: ninguno de los 3 commits del lote 5 toca
produccion ni wiring E2E (confirmado por `git log --stat` arriba), y los 4 fallos preexistentes de
analyst-flow/viewer-flow (causados por `app/(app)/chat/page.tsx:75`, archivo con diff cero vs
dev) ya fueron confirmados ajenos a este cambio en el pase anterior -- no se relitigan.

## Matriz de cobertura de requirements (16/16 requirements, 28/28 scenarios, todos conformes)

Conteo exacto por archivo de spec (grep sobre encabezados "### Requirement" / "#### Scenario"):
frontend-design-system 7 req / 13 scenarios; frontend-app-shell 2 req / 3 scenarios;
frontend-home 4 req / 6 scenarios; frontend-auth (delta) 1 req / 3 scenarios; frontend-e2e
(delta) 2 req / 3 scenarios. Total: 16 requirements / 28 scenarios.

### frontend-home -- module-visibility-role-scoped (el requirement que estaba CRITICAL)

| Scenario | Verificacion citada por el spec (post lote 5) | Fidelidad |
|---|---|---|
| viewer y org_admin ven las mismas dos cards | `test_visible_modules_filters_by_can_do_anywhere_for_zero_one_and_many_memberships` (modules.test.ts) + `renders both module cards for an authenticated session with a recognized role` (HomeClient.test.tsx) | COMPLIANT -- modules.test.ts ejercita visibleModules con Claims reales (rol viewer, caso vinculante); HomeClient.test.tsx ejercita la integracion real authStore.setSession(jwt con roles_json) -> visibleModules -> ModuleCardList con rol analyst |
| un rol ausente no ve ninguna card | misma prueba de modules.test.ts (caso multiples memberships sin rol reconocido) + `renders zero module cards when the session has memberships but no recognized role` (HomeClient.test.tsx) | COMPLIANT -- confirmado ademas por mutacion: forzar visibleModules a no filtrar hace que el segundo test de HomeClient.test.tsx falle por la razon correcta |

ModuleCardList.test.tsx ya no reclama cubrir este requirement -- su encabezado y los nombres de
sus 2 tests (renders a link card for each module in the given list / renders zero link cards
when given an empty modules array) describen honestamente rendering puro sin claims, consistente
con el resto del archivo (que expone modules como prop y delega el filtrado por rol a HomeClient).

### Resto de requirements (15, ya conformes en el pase anterior, sin cambios de codigo de produccion en este lote)

Sin cambios de produccion en los 3 commits del lote 5 sobre ningun archivo fuente de estos 15
requirements; las conclusiones OK del pase anterior (frontend-design-system x7,
frontend-app-shell x2, frontend-home x3 restantes, frontend-auth delta x1, frontend-e2e delta x2)
se confirman sin relitigar, dado que no hay diff de produccion que las pudiera invalidar.

## WARNING (los 3 del pase anterior -- CERRADOS, verificados en disco en este pase)

1. app/globals.css:13 -- el comentario de cabecera ahora dice: On Primary -> --primary-foreground
   (#11646c -- never white; 4.92:1 shipped, the tightest pair -- 5.13:1 in exact hex, see note
   below). Confirmado leyendo el archivo en este pase: ya no dice "5.13:1, the tightest pair" sin
   la salvedad "shipped". CERRADO.
2. tests/unit/token-contrast.test.ts (linea ~131) -- el comentario ahora dice: rounds that down
   to 4.92:1 (4.924 unrounded). Confirmado leyendo el archivo en este pase: ya no dice "~4.93:1".
   El assert real del test (piso normativo >= 4.5:1) no cambio de comportamiento. CERRADO.
3. specs/frontend-auth/spec.md, tercer escenario -- ahora dice GIVEN con id_token y cita
   `_Verificacion vitest:_ test_handle_callback_calls_set_session_with_id_token`, con nota de que
   el test es preexistente en dev y tasks.md 8.1 instruyo no tocarlo. Confirmado leyendo el
   archivo en este pase. CERRADO.

Observacion residual no bloqueante (ya documentada, no relitigada): la prosa normativa (MUST) del
mismo requirement en specs/frontend-auth/spec.md sigue mencionando "access_token" al describir
el intercambio OIDC en general -- esa redaccion es heredada verbatim de la spec base
(openspec/specs/frontend-auth/spec.md:148-155, confirmado por lectura directa), no fue tocada
por ningun lote de este cambio, y tasks.md 8.1 excluyo explicitamente este requirement de
cambios de fondo. El lote 5 solo corrigio la cita de verificacion y el GIVEN del escenario
especifico (que si citaba un nombre de test incorrecto), no la prosa general heredada. No se
convierte en WARNING nuevo porque no es un defecto introducido ni una cita de verificacion
incorrecta -- es terminologia generica preexistente fuera del alcance declarado.

## SUGGESTION

Ninguna.

## Confirmacion de "known items" (no relitigados)

Login fuera de alcance; 4 frames diferidos en frontend-app-shell/spec.md; cero dependencias npm
nuevas; sin clave full en radios; On Primary 4.92:1 shipped coherente entre globals.css,
token-contrast.test.ts y design.md; HomeClient.tsx inferido y registrado como tal;
ModuleCard Property1=Variant2 documentado como asuncion no confirmada en Figma; los 4 fallos E2E
preexistentes por app/(app)/chat/page.tsx (diff cero vs dev), ajenos a este cambio.

## Cumplimiento de tareas

tasks.md: 52/52 marcadas [x], 0 pendientes (confirmado con conteo directo en este pase:
grep -c de lineas "- [x]" = 52, de lineas "- [ ]" = 0). El lote 5 es correctivo sobre hallazgos de
verify y no reabre tareas numeradas -- consistente con lo declarado en apply-progress.md.

## TDD Compliance (lote 5, corrective batch)

| Check | Resultado | Detalle |
|---|---|---|
| Evidencia de Work Unit reportada | OK | apply-progress.md, seccion "Work Unit Evidence -- Lote 5": comando de test enfocado + resultado exacto (50/50 passed, 7 archivos) |
| RED confirmado (mutacion, no test nuevo sin implementar) | OK | Reproducido en este pase: mutar visibleModules a `return registry` produce RED en HomeClient.test.tsx por la razon correcta |
| GREEN confirmado | OK | Reproducido en este pase: 4/4 passed tras restaurar (HomeClient + modules.test.ts); 561/561 (mas 2 skipped) en la suite completa |
| Triangulacion adecuada | OK | HomeClient.test.tsx: 2 casos (rol reconocido -> 2 cards; sin rol reconocido -> 0 cards). modules.test.ts (sin modificar): 4 asserts con valores distintos (vacio, MODULE_REGISTRY, MODULE_REGISTRY, vacio) para 0/1/muchas memberships |
| Safety net para archivos modificados | OK | ModuleCardList.test.tsx (modificado, solo renombrado): comportamiento identico verificado -- mismos asserts, mismos props, solo cambio el string del nombre del test |
| Cero cambios de produccion | OK | Confirmado por git log --stat de los 3 commits del lote 5: ningun archivo de lib/, components/organisms/ ni stores/ aparece en el diff |

TDD Compliance: 6/6 checks pasados.

### Assertion Quality (archivos tocados por el lote 5)

Ninguna tautologia, ningun ghost loop, ninguna asercion sin llamada a codigo de produccion.
ModuleCardList.test.tsx y HomeClient.test.tsx asertan contenido real (getByRole con nombre
accesible, longitud de lista) en vez de solo toBeInTheDocument() tras un render vacio.

Assertion quality: todas las aserciones verifican comportamiento real.

## Verdict

PASS. Suite completa 561/561 (+2 skipped) sin fallos, typecheck y build limpios, 0 cambios de
produccion en el lote correctivo, mutacion reproducida de forma independiente confirma que el
filtro por rol funciona, y los 16 requirements / 28 scenarios de las 5 specs quedan mapeados a
verificaciones que genuinamente los ejercitan. No hay bloqueo para archivar.
