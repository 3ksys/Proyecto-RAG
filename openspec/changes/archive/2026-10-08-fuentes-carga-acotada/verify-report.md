# Verify report — fuentes-carga-acotada

**Veredicto: PASS WITH PENDING** (0 CRITICAL, 1 WARNING, 2 SUGGESTION). Verificación final
independiente sobre `HEAD d5930e3a`, rama `fix/fuentes-carga-acotada`, 2026-10-08. Modo TDD
estricto (vitest). No arranca review, corrección ni mutación.

## Completitud de tareas

| Clúster | Estado |
|---|---|
| 1 Apply (1.1-1.5) | [x] con commits `6e092306`, `2a15d822` |
| 2 Gates y suite (2.1-2.3) | [x]; desvío declarado: MODIFIED aplicados al canónico en `a1f3106c` |
| 2b Corrección (2b.1-2b.4) | [x] `e95a0fe4`, `2b97eeda`, `b418e7f5` |
| 3.1 Review + validador | [x] validador acotado `approve`, 0 SCOPED |
| 3.2 Mutación | [x] M1-M5 killed, M6 equivalente con razonamiento, M6b killed, M7 killed por el test nuevo (`61ded9e2`) |
| 3.3 Verify / archive | en curso (este reporte); archive pendiente |
| 4.1-4.2 Manual post-deploy | abiertas, por diseño (SigNoz y pantalla en dev) |

## Evidencia actual

- `git diff --stat dev..HEAD -- apps/backend`: **vacío**.
- Suite frontend COMPLETA, una vez, `npm run test:coverage` (verbatim de `.gitlab/ci/test.yml`),
  background, cwd `C:/…` en mayúscula: **exit 0**, 862 s. **203/203 archivos reportaron** (JSON
  reporter: 203 con ≥1 aserción; en disco, `**/*.test.{ts,tsx}` sin e2e: 203). **2187 passed |
  2 skipped (2189)**, 0 failed. Coverage: statements 94,05%, branches 88,79%, functions 93,79%,
  lines 95,52% (umbral 80 en las cuatro). Log sha256 `e8e5ab8fef71c0dd…`.
- Gates verbatim de `.gitlab/ci/lint.yml`: `npm run lint` 0, `npm run typecheck` 0,
  `npm run typecheck:e2e` 0.
- `task ci:validate`: 0 (citas: 1801 tipadas, 41 no resueltas, ninguna nueva).

## Spec — matriz de cumplimiento

Las 23 citas de test del delta (más el test de M7) resuelven a `it(...)` en `apps/frontend/tests` y
**las 23 pasaron en esta corrida** (cruce por título contra el JSON).

| Requirement | Tipo | Escenarios | Estado |
|---|---|---|---|
| `union-de-fuentes-por-coleccion-con-fallo-parcial-visible` | MODIFIED | 8 | COMPLIANT; ya en el canónico, **idéntico al delta** (único diff: separador `---` final) |
| `orden-y-filtro-son-cliente-sobre-el-dataset-completo` | MODIFIED | 2 | COMPLIANT; ya en el canónico, idéntico al delta |
| `pedidos-de-fuentes-por-coleccion-con-concurrencia-acotada` | ADDED | 5 | COMPLIANT; **pendiente de archive** (ausente del canónico) |

Grep de residuos (`sources-partial-loading`, `Cargando las fuentes`, `partial_loading_status`) en
código: 0; en specs solo las dos menciones que lo **prohíben**.

## Review / receipt

`reviews/ledger.md`: 3 filas WARNING (`info`) `fixed` con sha (`e95a0fe4`, `2b97eeda`,
`b418e7f5`), validador acotado `approve`. Coherente con tasks y apply-progress.

## Issues

**CRITICAL**: ninguno.

**WARNING**
- W1: **No hay receipt nativo.** Sin lineage en `<git-common-dir>/gentle-ai/review-transactions/v1/`
  ni topics `sdd/fuentes-carga-acotada/review/*`; el ledger es un espejo no autoritativo y lo declara.
  Ningún gate pre-PR puede validar contra él. Limitación conocida del repo; no se escribe uno a mano.

**SUGGESTION**
- S1: `test_a_sources_fetch_aborted_during_the_slot_hand_over_never_sends_its_request` no está
  citado por ningún escenario del delta. Cubre el MUST "encolado abortado … sin emitir la request"
  en la ventana del traspaso; conviene citarlo (escenario o verificación adicional) al archivar el
  ADDED.
- S2: **Acoplamiento del test de M7.** Engancha la ventana espiando
  `AbortSignal.prototype.removeEventListener`, o sea depende de dos detalles: que `grant` desenganche
  el listener de `abort` sincrónicamente antes de `resolve()`, y que `cancelQueries` de TanStack
  aborte sincrónicamente. Ante un refactor de `grant` (p. ej. sin `removeEventListener`, o con un
  flag en `onAbort`) el spy no dispara y falla `expect(abortsInHandOver).toBe(1)`: **falso RED
  ruidoso, no pase silencioso**. Si el primer `removeEventListener("abort")` fuera de otra señal, c4
  seguiría encolado, lo atraparía `onAbort` y la lista de paths pasaría, pero
  `expect(handedOverSignalAborted).toBe(true)` falla: también RED. Las dos aserciones centinela
  evitan el pase en vacío. Es un acoplamiento aceptable para una ventana de un microtask que no tiene
  otra costura observable; si se refactoriza `grant`, reescribir el test en el mismo commit.

## Pendientes (no bloquean archive)

- Archive: mergear el ADDED al canónico (los MODIFIED reaplican de forma idempotente).
- 4.1 / 4.2 verificación manual post-deploy.
