# Archive report — `gate-de-citas-con-calificador`

- Fecha: 2026-10-21. Carril **Chico** (sin `proposal` ni `design`: spec delta + tasks inline).
- Rama `feat/evaluacion-de-respuestas`, base del archivado HEAD `8f52b404` (commit del verify), árbol
  limpio al empezar.
- Store híbrido: archivos en este directorio + Engram `sdd/gate-de-citas-con-calificador/archive-report`.
- Movido con `git mv` desde `openspec/changes/gate-de-citas-con-calificador/`; el origen ya no existe
  (`test ! -e` → OK). Los 4 artefactos movidos (`tasks.md`, `verify-report.md`, `reviews/ledger.md`,
  `specs/ci-cd-scaffold/spec.md`) son renames al 100%, sin modificaciones.

## Gates de archivado

| gate | resultado |
|---|---|
| Tareas | `tasks.md` sin `- [ ]` (5/5 marcadas) |
| Verify | **PASS WITH WARNINGS** (0 CRITICAL; W1 sin receipt nativo, W2 sin coverage por archivo; S1 registrada abajo como trabajo abierto) |
| Receipt nativo de review | **No existe** (W1): los lineages de este repo no pasan de la génesis. La aprobación descansa en el espejo `reviews/ledger.md` (un lente `review-reliability`, ledger vacío, `approved`), que no es un receipt |
| Suite completa | No aplica: `git diff 94f09cb9..HEAD -- apps/backend/src` vacío |

## Specs fusionados

| capability | operación | detalle |
|---|---|---|
| `ci-cd-scaffold` | 1 ADDED | `gate-de-citas-ve-lineas-de-verificacion-calificadas` agregado al final de `## Requirements`, después de `variables-globales-ci` y de un separador `---`. 8 requirements vigentes (antes 7); ninguno existente cambió |

El bloque del requirement (párrafos y 4 escenarios) es copia literal del delta, desde
`### Requirement:` hasta el final. Las secciones de contexto del delta ("Por qué esta capability",
"Problema", "Fuera de alcance") no son normativas y quedan solo en el delta archivado.

**Ajuste de archivado**: nota **"Modificado por `gate-de-citas-con-calificador`"** en el encabezado,
con el formato de los precedentes (delta de origen, espejo del ledger, topic de Engram). La nota cita
`_Verificación <herramienta> (calificador):_`, que `CITATION_RE` no extrae (`<herramienta>` no es
`pytest|vitest|playwright`); confirmado por la corrida del gate.

EOL: el spec principal sigue CRLF puro (132/132 saltos), escrito con `io.open(newline="")`; el delta
se normalizó a LF al leerlo. `git diff --stat`: **46 inserciones, 0 borrados** (3 de la nota, 2 del
separador, 41 del bloque): proporcional.

## Gate de citas

`python scripts/check-spec-citations.py` (desde la raíz): rc 0, **2008 tipadas, 27 no resueltas**,
"ninguna cita nueva sin resolver". Respecto del verify (2004): **+4**, exactamente las cuatro líneas
`_Verificación pytest (unit):_` de los escenarios fusionados (líneas 111, 118, 125 y 132 del spec),
que este mismo cambio vuelve visibles. Las 27 no resueltas son las mismas del baseline.

## Citas de tests en el spec fusionado (barrido sin truncar)

`openspec/specs/ci-cd-scaffold/spec.md`: **5 nombres** `test_...` únicos citados (los 4 de los
escenarios y `test_report_contains_config_models_dataset_hash_and_per_turn_metrics`, nombrado en el
GIVEN del cuarto); los **5 resuelven a exactamente un `def test_`** en `apps/backend/tests`. El único
otro match de `test_` es el marcador de prosa `test_…` del GIVEN del primer escenario, que no es una
cita (el gate no lo extrae: `…` no es carácter de nombre). Sin citas vitest/playwright en este spec.

## Referencias a la ruta vieja

`git grep "openspec/changes/gate-de-citas-con-calificador"` fuera de `openspec/changes/archive/` y de
`openspec/metrics/`: **0**. Las menciones dentro de los artefactos archivados son historia y no se
reescriben.

## Trazabilidad (Engram, proyecto `ai-knowledgebase`)

| artefacto | observación |
|---|---|
| apply-progress | #3280 |
| verify-report | #3282 |
| spec / tasks | solo en archivos (carril Chico): `specs/ci-cd-scaffold/spec.md`, `tasks.md` de este directorio |
| proposal / design | no existen (carril Chico) |
| review transaction / receipt / gate-context | no existen (W1); espejo en `reviews/ledger.md` |

## Trabajo abierto

- Cierra el punto abierto de `git-sha-en-la-imagen` ("el formato `_Verificación pytest (unit):_` deja
  las citas de `rag-evaluation` invisibles al gate"): el regex ahora acepta el calificador.
- **Residuo fuera de alcance (S1 del verify, reportado por apply)**, misma clase "el checker lee por
  línea", documentada en el docstring de `scripts/check-spec-citations.py`:
  - de 235 líneas calificadas, **74 no producen cita**: 73 llevan el marcador solo en su línea y los
    nombres en la siguiente (el grupo del cuerpo queda vacío), y 1 cita un archivo
    (`token-ledger.test.ts` en `frontend-design-system`), que el filtro por extensión descarta a
    propósito;
  - **14 líneas parten el calificador en dos líneas** (el `)` cae en la siguiente) y siguen sin
    matchear.

  Cerrarlo exige que el checker lea por bloque y no por línea, o normalizar esas líneas en los specs.
  Ninguna de las dos cosas es de este cambio.
