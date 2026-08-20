# Estado del ciclo de vida de review — `figma-support-agent-migration` (#2a)

**Resumen:** el review se ejecutó sobre un target completo y verificable, con corrección y
validación acotada. Lo que NO existe es la transición a estado terminal ni un
`receipt.json` nativo, y la razón es una limitación del CLI, no una decisión de omitirlo.

## Lo que sí quedó, y es progreso real sobre la tanda #1

| Artefacto | Estado |
|---|---|
| `policy.md` | Clasificación de riesgo determinista con rastro de auditoría, ligada por `policy_hash` |
| `transaction.json` | Espejo no autoritativo del transaction en `reviewing`, generation 1 |
| `ledger.json` | 8 hallazgos congelados con proof refs, evidencia TDD y veredicto del validador |
| Store CAS | `<git-common-dir>/gentle-ai/review-transactions/v1/figma-support-agent-migration-3/` |

El target de la tanda #1 salió **vacío** (`base_tree == candidate_tree`, `paths: []`)
porque se corrió `review-start` con el árbol limpio después de commitear. Acá el target es
real y completo: `base_tree 335847c8`, `candidate_tree 34cd8bf3`, 50 paths con los 16
untracked declarados, identity `sha256:212dc6a6…`. Eso es exactamente lo que la corrección
de proceso buscaba.

## Lo que se ejecutó

| Operación | Resultado |
|---|---|
| Clasificación de riesgo | Medium (los 8 disparadores High evaluados contra evidencia y descartados) |
| Lente | `review-reliability`, una barrida exhaustiva |
| Hallazgos | 0 BLOCKER, 0 CRITICAL, 4 WARNING, 2 SUGGESTION |
| Refuter | No invocado — no existen hallazgos severos inferenciales que refutar |
| Transacción de corrección | 1, cuatro unidades de trabajo, cada una cerrada con mutación |
| Validador acotado del fix delta | 1, veredicto **`approve`**, 2 SUGGESTION fix-caused registrados |

Detalle completo en `ledger.json`. El hallazgo de mayor valor fue RELI-003: el guard del
ledger de tokens contaba menciones en comentarios como consumidores vivos, y al corregirlo
apareció un segundo defecto latente —`globals.css:33` documenta la forma
`--x: var(--y);` DENTRO de un comentario, así que `extractAliases` extraía un alias
fantasma— que pasaba porque otro comentario en `HomeClient.tsx` lo satisfacía. Dos bugs de
escaneo de comentarios cancelándose entre sí: el guard estaba verde por coincidencia.

## Por qué no hay receipt

El transaction quedó en `reviewing` con `counters.full_reviews: 1` y todo lo demás en
cero. Para llevarlo a terminal hace falta registrar el ledger, el fix y la validación
acotada mediante `gentle-ai review-step --operation <op> --input <path>`, y **el
vocabulario de operaciones no es descubrible desde el CLI**:

- `gentle-ai <subcomando> --help` no está implementado: devuelve `flag: help requested`.
- El error de un flag inválido no imprime uso.
- Se probaron los nombres con prefijo (`review/ledger`, `review/fix`, `review/audit`,
  `review/receipt`, `review/policy`, `review/refuter`) y los bare (`ledger`, `fix`,
  `audit`, `receipt`, `finalize`, `approve`, `freeze`, `refuter`, `scoped-validate`,
  `gate-context`, `chain-bundle`, `bind-release-evidence`). Todos devuelven
  `unsupported review lifecycle operation`.
- El único nombre que el binario acepta es `record-judge-proofs`, que falla por estado y
  es **exclusivo de Judgment Day**, no del flujo 4R ordinario.

Ninguno de los probes movió el HEAD del lineage: se verificó antes y después.

**Se decidió no adivinar nombres de operación.** Escribir un evento semánticamente
inválido en un store append-only autoritativo es peor que no escribirlo: la cadena falla
cerrada en el gate, el lineage queda inservible, y habría que crear un cuarto. La lectura
más probable es que el flujo 4R ordinario no pase por `review-step` —cuya descripción en
el `--help` es la misma que la de `review-resume`— y que los artefactos de openspec SEAN
el entregable, con el CLI aportando solo `start`, `resume`, `validate` y `bundle`.

## Qué esperar en el gate del PR

`review-validate` va a reportar **missing**. Según la tabla del contrato, `missing`
significa "iniciar explícitamente después de implementación/post-apply". La lectura
correcta acá es: el review se hizo con target completo, política ligada por hash,
corrección acotada y validación aprobada; el receipt nativo no se pudo emitir por el
límite de CLI descrito arriba, y la evidencia vive en `ledger.json` y `policy.md`.

## Deuda que se lleva la Fase 0 del próximo lote

`FIXVAL-001` y `FIXVAL-002` son fix-caused, ambos SUGGESTION, ambos de dos o tres líneas.
No se corrigen acá porque la transacción de corrección es única y el validador acotado ya
emitió su veredicto sobre ESTE delta: agregar líneas ahora dejaría el `approve` cubriendo
un delta distinto del aprobado.

`FIXVAL-002` merece decirse en voz alta: es el MISMO bug de escaneo de comentarios que
RELI-003 corrigió, reintroducido por el guard compañero que se escribió para cerrar
RELI-006. El arreglo es reusar `stripComments`.

Se corrigen en la Fase 0 del próximo lote, que es exactamente el patrón con el que la
Fase 0 de este lote corrigió los guards que la tanda #1 dejó rotos.

## Decisiones que quedan para el usuario

- **RELI-001** — la condición `!onOpenSources` que cerró las fuentes duplicadas dejó tres
  ramas de `MessageBubble` inalcanzables en producción, con tests verdes sobre
  configuración muerta. Cerrarlo exige volver requeridas las props y borrar esas ramas,
  lo cual contradice `design.md` Decisión 3.
- **RELI-002** — el lote retiró búsqueda de fuentes por nombre y filtrado por tipo
  justificando que eso vive en `/sources`. Verificado: es falso. `/sources` lista fuentes
  y muestra un badge de tipo; no tiene input de búsqueda ni control de filtro.
