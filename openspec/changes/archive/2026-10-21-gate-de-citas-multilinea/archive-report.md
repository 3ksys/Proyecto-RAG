# Archive report — `gate-de-citas-multilinea`

- Fecha: 2026-10-21. Carril **Chico** (sin `proposal` ni `design`: spec delta + tasks inline).
- Rama `feat/evaluacion-de-respuestas`, base del archivado HEAD `920adf45` (commit del verify), árbol
  limpio al empezar.
- Store híbrido: archivos en este directorio + Engram `sdd/gate-de-citas-multilinea/archive-report`.
- Movido con `git mv` desde `openspec/changes/gate-de-citas-multilinea/`; el origen ya no existe
  (`test ! -e` → OK). Los 4 artefactos movidos (`tasks.md`, `verify-report.md`, `reviews/ledger.md`,
  `specs/ci-cd-scaffold/spec.md`) son renames al 100%, sin modificaciones.

## Gates de archivado

| gate | resultado |
|---|---|
| Tareas | `tasks.md` sin `- [ ]` (1.1-1.7 y las dos de la corrección, marcadas) |
| Verify | **PASS WITH WARNINGS** (0 CRITICAL; W1 sin receipt nativo, W2 sin coverage por archivo; S1 triangulación de cortes, S2 registrada abajo como trabajo abierto) |
| Receipt nativo de review | **No existe** (W1): los lineages de este repo no pasan de la génesis. La aprobación descansa en el espejo `reviews/ledger.md` (un lente `review-reliability`, dos WARNING corregidos en una transacción, validador acotado `approve`, estado `approved`), que no es un receipt |
| Suite completa | No aplica: `git diff c0047c1a..HEAD -- apps/backend/src` vacío |

## Specs fusionados

| capability | operación | detalle |
|---|---|---|
| `ci-cd-scaffold` | 1 ADDED | `gate-de-citas-lee-citas-multilinea` agregado al final de `## Requirements`, después de `gate-de-citas-ve-lineas-de-verificacion-calificadas` y de un separador `---`. 9 requirements vigentes (antes 8); ninguno existente cambió |

El bloque del requirement (párrafos y 15 escenarios) es copia literal del delta, desde
`### Requirement:` hasta el final. Las secciones de contexto del delta ("Problema", "Fuera de
alcance") no son normativas y quedan solo en el delta archivado.

**Ajuste de archivado**: nota **"Modificado por `gate-de-citas-multilinea`"** en el encabezado, debajo
de la del precedente y con su mismo formato (delta de origen, espejo del ledger, topic de Engram). La
nota no contiene ningún marcador de verificación.

EOL: el spec principal sigue CRLF puro (265/265 saltos), escrito con `io.open(newline="")`; el delta
se normalizó a LF al leerlo. `git diff --stat`: **133 inserciones, 0 borrados** (3 de la nota, 3 del
separador, 127 del bloque): proporcional.

## Gate de citas antes y después de fusionar

| momento | tipadas | no resueltas | rc |
|---|---|---|---|
| verify (HEAD `134d60a1`) | 2110 | 27 | 0 |
| árbol fusionado | **2126** | **27** | 0 — "ninguna cita nueva sin resolver" |

**+16**, exactamente las 16 citas `_Verificación pytest (unit):_` de los 15 escenarios fusionados
(líneas 166 a 265 del spec; el escenario del marcador entre backticks lleva dos). Volcado de
`collect_citations()` filtrado a `ci-cd-scaffold`: 20 citas = las 4 del precedente (líneas 114-135,
sin cambios) + las 16 nuevas. Ningún GIVEN produce cita: las menciones del marcador entre backticks
(incluido el de la línea que el review marcó en RELIABILITY-001) quedan como menciones, que es lo que
la corrección afirmaba y la simulación de archivado había medido (16/16). Las 27 no resueltas son las
mismas del baseline.

Los dos archivos de tests del checker (que leen el árbol real) se re-corrieron sobre el árbol
fusionado: 31 passed, rc 0.

## Referencias a la ruta vieja

`git grep "openspec/changes/gate-de-citas-multilinea"` fuera de `openspec/changes/archive/` y de
`openspec/metrics/`: **0**. Las menciones dentro de los artefactos archivados son historia y no se
reescriben.

## Trazabilidad (Engram, proyecto `ai-knowledgebase`)

| artefacto | observación |
|---|---|
| apply-progress (apply + corrección) | #3284 |
| verify-report | #3286 |
| spec / tasks | solo en archivos (carril Chico): `specs/ci-cd-scaffold/spec.md`, `tasks.md` de este directorio |
| proposal / design | no existen (carril Chico) |
| review transaction / receipt / gate-context | no existen (W1); espejo en `reviews/ledger.md` |

## Trabajo abierto

- Cierra el residuo S1 de `gate-de-citas-con-calificador` ("73 líneas con los nombres en la línea
  siguiente, 14 calificadores partidos"): el checker ahora lee la continuación y une el calificador.
- **Puntos ciegos residuales declarados (S2 del verify)**, fuera de alcance:
  - **154 marcadores tipados sin cita**, clasificados en `tasks.md` en formas que el requirement
    excluye a propósito (cuerpo propio con un nombre que no es test, primer nombre de la continuación
    que no es test, marcador mencionado en prosa o tabla, los cinco `citaba` de clase (a)). El remedio
    es de escritura: nombre del test primero, en la línea del marcador.
  - **"citaba `a`; ahora" con el nombre vivo recién en la línea siguiente** no se ve, porque la línea
    que resuelve la historia termina la continuación; quitarla fabrica una cita colgada
    (`auto-instrumentation:223`) y una verificación falsa (`:180`).
- **S1 del verify**: `test_each_stop_condition_ends_the_continuation` no parametriza `+ ` ni
  `**GIVEN**`/`**WHEN**`; el código los cubre en la misma alternativa de `CONTINUATION_STOP_RE`.
