# Archive report — `git-sha-en-la-imagen`

- Fecha: 2026-10-21. Carril **Chico** (sin `proposal` ni `design`: spec delta + tasks inline).
- Rama `feat/evaluacion-de-respuestas`, base del archivado HEAD `a5bea3af` (commit del verify), árbol
  limpio al empezar.
- Store híbrido: archivos en este directorio + Engram `sdd/git-sha-en-la-imagen/archive-report`.
- Movido con `git mv` desde `openspec/changes/git-sha-en-la-imagen/`; el origen ya no existe
  (`test ! -e` → OK). Los 4 artefactos movidos (`tasks.md`, `verify-report.md`, `reviews/ledger.md`,
  `specs/rag-evaluation/spec.md`) son renames al 100%, sin modificaciones.

## Gates de archivado

| gate | resultado |
|---|---|
| Tareas | `tasks.md` sin `- [ ]` (5/5 marcadas) |
| Verify | **PASS WITH WARNINGS** (0 CRITICAL; W1 sin receipt nativo, W2 sin coverage por archivo; S1 aplicada acá) |
| Receipt nativo de review | **No existe** (W1): los lineages de este repo no pasan de la génesis. La aprobación descansa en el espejo `reviews/ledger.md` (un lente, ledger vacío, `approved`), que no es un receipt |
| Suite completa | No aplica: `git diff e4a0b68e..HEAD -- apps/backend/src` vacío |

## Specs fusionados

| capability | operación | detalle |
|---|---|---|
| `rag-evaluation` | 1 MODIFIED | `reporte-json-comparable-fuera-del-repo` reemplazado entero por el bloque del delta. 10 requirements vigentes (sin cambio de conteo) |

**Diff del bloque** (delta contra el bloque principal, antes del merge): exactamente las diferencias
intencionales —
1. el párrafo nuevo de `GIT_SHA` (4 líneas + separador) después del primer párrafo del requirement;
2. los dos escenarios nuevos (`la imagen del api hornea el commit en GIT_SHA sin romper el caché`,
   `el build de CI del api pasa el commit completo`), insertados después del primer escenario.

Ninguna otra línea difiere; la única diferencia restante de `diff` es el separador `---` que en el
spec principal cierra el requirement y que el delta no lleva (se conservó). Tras el merge, el bloque
del spec principal es idéntico al del delta salvo ese separador.

**Ajustes de archivado** (además del bloque):
- Nota **"Modificado por `git-sha-en-la-imagen`"** en el encabezado, con el formato de los
  precedentes (delta de origen, espejo del ledger, topic de Engram).
- **S1** del verify: la fila "Archivos afectados" nombra ahora `apps/backend/Dockerfile`,
  `.gitlab/ci/build.yml` y `apps/backend/tests/unit/test_image_git_sha.py`.

EOL: el spec principal sigue CRLF puro (517/517 saltos), escrito con `io.open(newline="")`.
`git diff --stat`: 25 inserciones, 1 borrado (5 de la nota, 5 del párrafo, 14 de los escenarios, 1 fila
reemplazada): proporcional.

## Gate de citas

`python scripts/check-spec-citations.py` (desde la raíz): rc 0, **1843 tipadas, 27 no resueltas**,
"ninguna cita nueva sin resolver". Sin cambios respecto del verify.

**Ojo: el gate no ve las citas de este requirement.** `CITATION_RE` exige
`_Verificación pytest:_`, y este spec escribe `_Verificación pytest (unit):_`; el `(unit)` impide el
match. Medido: `CITATION_RE` matchea **0** líneas de este spec, que tiene **34** líneas
`_Verificación pytest (unit):_`; ninguna cita de `rag-evaluation` entra al conteo, incluidas las 7 del
bloque. Es preexistente y es la misma familia que "el checker de citas matchea por línea". Por eso el
control que vale acá es el barrido manual de abajo.

## Citas de tests en el spec fusionado (barrido sin truncar)

`openspec/specs/rag-evaluation/spec.md`: **34 nombres** `test_...` únicos citados; los **34 resuelven a
exactamente un `def test_`** en `apps/backend/tests`. 0 no resueltos.

## Referencias a la ruta vieja

`git grep "openspec/changes/git-sha-en-la-imagen"` fuera de `openspec/changes/archive/` y de
`openspec/metrics/`: **0**. Las menciones dentro de los artefactos archivados son historia y no se
reescriben.

## Trazabilidad (Engram, proyecto `ai-knowledgebase`)

| artefacto | observación |
|---|---|
| apply-progress | #3276 |
| verify-report | #3277 |
| spec / tasks | solo en archivos (carril Chico): `specs/rag-evaluation/spec.md`, `tasks.md` de este directorio |
| proposal / design | no existen (carril Chico) |
| review transaction / receipt / gate-context | no existen (W1); espejo en `reviews/ledger.md` |

## Trabajo abierto

- Cierra la **S4** de `evaluacion-de-respuestas` (`git_sha` siempre `null` en el pod).
- La primera imagen del api con `GIT_SHA` horneado sale del próximo push a `dev` (la única regla de
  `build:api`). Hasta entonces el pod desplegado sigue escribiendo `null`.
- El formato `_Verificación pytest (unit):_` deja las 34 citas de `rag-evaluation` invisibles al gate
  de citas (ver arriba): o se amplía `CITATION_RE` para aceptar un calificador entre paréntesis, o se
  normaliza el formato del spec. Fuera del alcance de este cambio.
