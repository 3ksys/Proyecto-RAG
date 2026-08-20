# Política de review — `figma-support-agent-migration` (#2a)

Lineage autoritativo: **`figma-support-agent-migration-3`**
Target: **working tree sin commitear** sobre `feat/figma-shell-home-migration` @ `e973a9e`.
50 paths (34 trackeados + 16 untracked declarados), **0 commits**.

## Por qué el target es el árbol sucio

Corrección de proceso heredada de la tanda #1, documentada en
`../../archive/figma-shell-home-migration/reviews/README.md`: `gentle-ai review-start`
modela su target como `current-changes`, el diff del working tree. La tanda #1 commiteó
a medida que avanzaba y corrió el review después, así que la herramienta vio
`base_tree == candidate_tree` y `paths: []` — un target vacío, y por eso ese lote no
tiene receipt. Este lote acumuló las 9 fases sin commitear **a propósito**, para que el
receipt quede ligado a contenido real.

## Historia de lineages: dos abandonados antes del autoritativo

El store CAS es append-only y `review-start` es una operación génesis: exige predecesor
vacío. Eso hace **imposible** re-apuntar un lineage existente, y está bien que lo sea.
La consecuencia práctica es que un error en el target o en la política obliga a un
lineage nuevo, y los intentos quedan en el store para auditoría.

| Lineage | Estado | Por qué se abandonó |
|---|---|---|
| `figma-support-agent-migration` | `reviewing` gen 1, **abandonado** | Target incompleto |
| `figma-support-agent-migration-2` | `reviewing` gen 1, **abandonado** | `policy_hash` ligado a una política corrompida |
| `figma-support-agent-migration-3` | **autoritativo** | Target completo y política íntegra |

### Lineage 1 — target incompleto

Se corrió sin declarar los archivos untracked. El target construido tenía 34 paths
trackeados e `intended_untracked` vacío. Faltaban los **16 archivos NUEVOS** del lote:
`SourcesDrawer.tsx`, `tooltip.tsx`, `AnswerFeedbackControls.tsx`, `IconTooltipButton.tsx`,
`EmptyQueryState.tsx`, `FeedbackConfirmation.tsx`, `lib/chat/queryPhase.ts` y 8 tests.
Es decir, toda la superficie nueva del lote, incluido su organismo más grande.

Un receipt ligado a ese snapshot habría pasado el gate sin objeción y afirmado que el
lote fue revisado, cuando el drawer nunca entró al target. Es el mismo tipo de afirmación
falsa que la tanda #1 evitó al no fabricar un receipt sobre un diff vacío — parcial en
vez de vacía, que es más peligroso porque no se nota.

El intento de re-apuntar el mismo lineage con el manifest falló, como corresponde: el
error fue predecesor esperado vacío contra un HEAD ya existente.

### Lineage 2 — política corrompida

El target salió correcto (50 paths, 16 untracked declarados), pero la política que quedó
ligada estaba corrompida. Al editar el archivo, el orquestador dejó backticks sin escapar
dentro de un string de shell, así que el shell los sustituyó por comandos: se perdió el
bloque de código con el mensaje de error y unos once spans de identificadores quedaron en
blanco, dejando frases sin sujeto.

No es reparable en el lugar. La suma sha256 del archivo corrompido es exactamente el
`policy_hash` que quedó en el transaction de ese lineage. El hash liga los bytes
corrompidos, así que arreglar el archivo solo produciría un desajuste.

Registrado acá porque una política de review que se corrompió a sí misma y se publicó
igual sería peor que el defecto original.

## Lo que queda fuera del target, a propósito

Los 11 archivos untracked bajo `openspec/changes/figma-support-agent-migration/`
(proposal, design, specs, tasks, exploration, referencia de Figma, este `policy.md`) NO
entran al target.

Razón: `reviews/` y `apply-progress.md` son la **salida** del review. Ligarlos al snapshot
previo garantizaría un `scope-changed` en el gate del PR en el momento exacto en que se
escriba el ledger o el receipt dentro de ese mismo árbol.

Excluirlos no baja el tier ni esconde riesgo: un cambio solo-docs es tier Low y no
ejecuta lente. El reviewer los lee como contexto, no como target.

## Clasificación de riesgo y selección de lentes

La clasificación es determinista y se deriva del diff, no del criterio del orquestador.
Este proyecto **no usa umbral de líneas**: el tamaño del diff nunca escala el tier. Solo
lo hacen las categorías de riesgo. Modelo, proveedor y nivel de razonamiento no son
entradas del clasificador.

### Tier: Medium, entonces exactamente UNA lente

Cada disparador de tier High se evaluó contra evidencia, no por impresión:

| Categoría High | Veredicto | Evidencia |
|---|---|---|
| Auth, security, update, payments | **No dispara** | `git status --porcelain -- lib/auth stores components/organisms/AuthGuard.tsx lib/navigation` devuelve **0 entradas**. Ningún archivo de auth o permisos está en el delta. |
| Cambio de permisos | **No dispara** | Ídem. `roleLabel.ts`, `useCan.ts`, `authStore.ts` y `AuthGuard.tsx` tienen diff cero en este lote — su reescritura fue de la tanda #1, ya mergeada a `dev`. |
| Pérdida o exposición de datos | **No dispara** | El delta no agrega ni modifica ninguna llamada HTTP. `SourcesDrawer` reusa `msg.response.sources` ya en memoria; el scenario `answer-sources-drawer-opens-without-new-fetch` lo afirma. |
| Integración con shell o procesos | **No dispara** | Sin `child_process`, sin scripts nuevos, sin cambios de CI. |
| Chokepoint por el que pasa todo request | **No dispara** | El único candidato era `app/globals.css`, que sí lo carga toda página. Su diff es `9 0` en `git diff --numstat`: nueve líneas agregadas, cero borradas. Ningún token existente se redefine, así que ningún par de contraste ya renderizado puede cambiar. |
| Modo de falla nuevo e invisible al dispararse | **No dispara** | La única lógica nueva no-presentacional es `lib/chat/queryPhase.ts`: función pura y total sobre dos campos, tres ramas exhaustivas, sin fallback, sin `catch`, sin I/O. No hay rama silenciosa que ocultar. |
| Despierta código que ningún caller de producción alcanzaba | **No dispara** | Lo contrario: el delta **borra** código muerto (`SourceCitation.tsx`, sin consumidores de producción desde antes de este lote). No revive nada. |
| Dependencia de red en build o runtime | **No dispara** | La única dependencia nueva es `@radix-ui/react-tooltip` en `^1.2.16`, hermana de `@radix-ui/react-dialog`, `react-hover-card` y `react-slot` ya instaladas. Mismo vendor ya confiado, sin superficie de supply chain nueva, sin acceso a red. |

Ningún disparador High presente, entonces Medium. Medium ejecuta **exactamente una**
lente, la del riesgo dominante. Un delta Medium nunca hace fan-out a varias lentes.

### Lente elegida: `review-reliability`

Riesgo dominante: **comportamiento, estado, tests, determinismo y regresiones.**

Lo que sostiene la elección, en orden de peso:

1. **El delta borra 5 componentes de producción y 5 tests.** `ChatTwoPaneLayout`,
   `DocumentsSidebar`, `DocSearchInput`, `SourceFilterChips`, `SourceCitation`. La
   pregunta que domina el riesgo es si algo que funcionaba dejó de funcionar.
2. **Reescribe la ruta `/chat`** para renderizar `ChatPanel` directo, retirando
   `contextSourceUrls` y `onContextChange`.
3. **Agrega estado nuevo**: fase de query derivada, apertura del drawer por mensaje,
   estado de feedback, chips de follow-up.
4. **Modifica los detectores mismos.** El delta toca `tests/unit/helpers/tsxScan.ts`
   —helper compartido por los guards de análisis estático— y cuatro guards
   (`token-ledger`, `token-contrast`, `tokens`, `text-field`). Un guard debilitado es un
   detector de regresiones retirado, y eso es precisamente el dominio de esta lente.

`review-risk` fue el otro candidato, por arquitectura o dependencias. Se descarta como
dominante: la dependencia es hermana de paquetes ya presentes y ninguna decisión de
seguridad o permisos cambia. Ante empate se toma la fila de mayor impacto, y acá el
impacto está en la regresión de comportamiento, no en la superficie de seguridad.

## Estado de evidencia previo al review

Gates re-ejecutados por el orquestador de forma independiente, no copiados del reporte
del agente de aplicación:

- `npm run typecheck` da limpio
- `npm run lint` da 0 errores y 1 warning preexistente (`chat/page.tsx:51`,
  `react-hooks/exhaustive-deps`)
- `npm run test` da 70 archivos, 627 passed y 2 skipped, **0 failed**
- `npm run test:e2e` da 12 passed y 4 failed, idéntico al control de Fase 0 por test y por
  causa (todos por el timeout del combobox cuando hay más de un proyecto, preexistente).
  Reportado por Fase 8. El orquestador no lo re-ejecutó, pero probó que su propio fix no
  puede moverlo: la única aserción E2E sobre fuentes pasa por el dialog del drawer
  (`analyst-flow.spec.ts:80`), camino que el fix deja intacto.

## Defecto corregido antes de abrir el review

El gap que Fase 7 declaró y Fase 8 dejó abierto —`MessageBubble` renderizando su lista
inline de `SourceGroupList` ADEMÁS del drawer, mostrando las mismas fuentes dos veces— se
cerró **antes** de este `review-start`, no durante la transacción de corrección.

Razón: el spec lo exige por su propia premisa. El scenario sobre la aserción inalcanzable
de `analyst-flow` dice textualmente que este lote **reubica** los datos de fuentes y
confianza dentro del drawer y del tooltip. Reubica, no duplica. Gastar el único ciclo de
corrección acotado de la revisión en un defecto ya conocido y documentado sería
desperdiciarlo.

Detalle y evidencia TDD en `../apply-progress.md`, sección sobre el gap declarado resuelto
al cierre de Fase 8.

## Alcance no cubierto, declarado

- **Fidelidad visual pixel a pixel**: `jsdom` no tiene motor de layout. Verificación a
  mano en navegador contra el Figma, no por test.
- **Supuestos abiertos que necesitan a la diseñadora**: copy duplicado en `1873:18805` y
  `1873:18809`; semántica de `Property 1=Variant2`; color del badge de la source card.
- **4 fallos E2E preexistentes** en `/chat` por el combobox de proyecto, heredados de la
  tanda #1. Requieren decisión de producto, no de este lote.
- **Follow-up con reproducción, fuera de alcance**: `stores/authStore.ts:163` hace un cast
  de `project_ids` a arreglo sin `Array.isArray`; un claim entregado como CSV llega a
  `authed` y el recorrido de `canDoAnywhere` explota. Diff cero en este lote.
- **`canDoAnywhere`** sigue siendo seguro SOLO mientras todo módulo requiera `READ`.
