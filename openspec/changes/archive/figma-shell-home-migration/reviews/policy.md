# Política de review — `figma-shell-home-migration`

Lineage: `figma-shell-home-migration`
Target: branch `feat/figma-shell-home-migration`, 51 commits sobre `dev`.

## Clasificación de riesgo y selección de lentes

La clasificación es determinista y se deriva del diff, no del criterio del
orquestador. Este proyecto **no usa umbral de líneas**: el tamaño del diff nunca
escala el tier. Solo lo hacen las categorías de riesgo.

### Operación 1 — review inicial post-apply (tier High → 4R)

Contenido: commits 1..22 (`dev..373e3ab`).

Disparadores de la categoría High, todos presentes:

| Categoría | Evidencia |
|---|---|
| Cambio de frontera de auth | `app/page.tsx` (fuera del grupo `(app)`, sin `AuthGuard`) borrado; `app/(app)/page.tsx` creado dentro del guard |
| Cambio de destino post-login | `lib/auth/oidc.ts` — `push("/chat")` → `push("/")` |
| Superficie de permisos extendida | `lib/auth/useCan.ts` — `canDoAnywhere` nuevo, y la visibilidad de módulos del inicio se cuelga de él |

Lentes ejecutadas: `review-risk`, `review-reliability`, `review-resilience`,
`review-readability` — una barrida exhaustiva cada una.

Resultado: 3 CRITICAL (C1 legibilidad del nav activo a 1.48:1; C2 `/sources` sin
link entrante; C3 sesión sin rol en callejón mudo), más hallazgos informativos.
C1 y C2 fueron **corroborados de forma independiente por dos lentes ciegas entre
sí** (reliability y resilience). Los tres eran deterministas con prueba, así que
se marcaron `corroborated` sin invocar refuter, conforme al contrato.

Una transacción de corrección. Un validador de fix-delta acotado → `APPROVE`.

### Operación 2 — delta posterior al validador (tier Medium → 1 lente)

Contenido: commits 23..36, luego re-barrido sobre 23..51 al crecer el delta.

Clasificación Medium, con el rastro de auditoría:

- `lib/navigation/modules.ts`, `stores/authStore.ts`,
  `components/organisms/AuthGuard.tsx`, `lib/auth/oidc.ts` — **sin tocar**.
- `lib/auth/useCan.ts` — el diff es ÚNICAMENTE el borrado de `useCanAnywhere`, un
  wrapper de hook. El hunk arranca después del cierre de `canDoAnywhere`; `canDo` y
  `canDoAnywhere` quedan byte-idénticos.
- `lib/auth/roleLabel.ts` — el diff completo está dentro de un bloque `/** */`.
- Prueba de que nada importaba el export borrado: `npm run typecheck` limpio. Un
  import colgado rompería la compilación — evidencia más fuerte que un grep.

Ninguna decisión de permisos cambió, así que la categoría "permission changes" no
dispara. Borrar un export que nadie importa no puede alterar quién puede hacer qué.

Lente ejecutada: `review-reliability` (riesgo dominante: comportamiento, estado,
tests, determinismo). Dos barridas, una por incremento del delta.

Resultado: 0 BLOCKER, 0 CRITICAL en ambas. Nueve hallazgos informativos, todos
corregidos en transacciones acotadas.

## Hallazgo de la segunda barrida que refutó al orquestador

La lente refutó una afirmación que el orquestador había dado por probada: que el
tipo del helper de JWT hacía imposible expresar el defecto `roles` pelado. El
excess-property-check de TypeScript solo aplica a literales frescos; la forma
`const`-bound —ya en uso en `authStore.test.ts`— compilaba limpio. El orquestador
verificó la refutación de forma independiente y cerró el agujero con `roles?: never`
más un test a nivel de tipos.

Se registra porque una política de review cuya única función es confirmar al
orquestador no es una política de review.

## Estado de evidencia

Gates re-ejecutados de forma independiente por el orquestador, no copiados:

- `npm run typecheck` → limpio
- `npm run lint` → 0 errores (1 warning preexistente, `chat/page.tsx:50`, archivo
  con diff cero en esta branch)
- `npm run test` → 66 archivos, 596 passed + 2 skipped, 0 failed
- `npm run build` → 8 rutas

## Alcance no cubierto, declarado

- **Fidelidad visual pixel a pixel**: `jsdom` no tiene motor de layout. Dos
  scenarios lo declaran en vez de nombrar un test falso. Verificación hecha a mano
  en navegador, con capturas comparadas contra el Figma.
- **`Property 1=Variant2`** de `ModuleCard`: supuesto sin confirmar, cuota de Figma
  MCP agotada.
- **Copy de los estados vacíos**: pendiente de revisión de diseño.
- **4 fallos E2E preexistentes** en `app/(app)/chat/page.tsx`, archivo con diff cero
  contra `dev`. Surgieron al reparar el fixture E2E; no fueron causados por este
  cambio. Requieren una decisión de producto: si el test está mal o si esconder el
  selector de proyecto con un solo proyecto es la UX correcta.
- **RELI3-005** — `authStore.ts:163` hace `decoded.project_ids as string[]` sin
  `Array.isArray`; un claim entregado como CSV llega a `authed` y `canDoAnywhere`
  explota. Preexistente, fuera de alcance, registrado como follow-up con
  reproducción.
