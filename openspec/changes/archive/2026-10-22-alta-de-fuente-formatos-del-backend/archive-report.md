# Archive report — `alta-de-fuente-formatos-del-backend`

- Fecha: 2026-10-22. Carril **Chico** (sin `proposal` ni `design`: spec delta + tasks inline). Origen:
  **UAT-54777** (OpenProject work package 54777).
- Rama `fix/uat-formatos-de-carga`, base del archivado HEAD `6e58757a` (commit del verify), árbol
  limpio al empezar.
- Store híbrido: archivos en este directorio + Engram `sdd/alta-de-fuente-formatos-del-backend/archive-report`.
- Movido con `git mv` desde `openspec/changes/alta-de-fuente-formatos-del-backend/`; el origen ya no
  existe (`test ! -e` → OK). Los 4 artefactos movidos (`tasks.md`, `verify-report.md`,
  `reviews/ledger.md`, `specs/sources-management/spec.md`) son renames al 100%, sin modificaciones.

## Gates de archivado

| gate | resultado |
|---|---|
| Tareas | `tasks.md` sin `- [ ]` (1.1-1.6 y C.1-C.2, marcadas) |
| Verify | **PASS WITH WARNINGS** (0 CRITICAL; W1 sin receipt nativo, W2 sin coverage por archivo; S1 registrada abajo como trabajo abierto) |
| Receipt nativo de review | **No existe** (W1): los lineages de este repo no pasan de la génesis. La aprobación descansa en el espejo `reviews/ledger.md` (un lente `review-reliability`, dos WARNING corregidos en una transacción, validador acotado `approve`, estado `approved`), que no es un receipt |
| Suite completa | Corrida una vez a `53d09da1` (207/207 archivos, 2247 passed, 2 skipped); lo cambiado después corrió dirigido en el verify |
| Backend | `git diff origin/dev...HEAD -- apps/backend` vacío |

## Specs fusionados

| capability | operación | detalle |
|---|---|---|
| `sources-management` | 1 MODIFIED | `alta-por-conector-retenida-sin-punto-de-entrada`: reemplazo del bloque entero. Antes de reemplazar se comparó el bloque del delta contra el canónico (EOL normalizado): **misma cantidad de líneas (61) y una sola línea distinta**, la esperada: el THEN del escenario del botón pasa de "dropzone de `.csv`" a "zona de carga de archivo". Ninguna otra diferencia |
| `sources-management` | 1 ADDED | `alta-por-area-valida-contra-los-formatos-del-backend` (8 escenarios) agregado al final del archivo, después de `pedidos-de-fuentes-por-coleccion-con-concurrencia-acotada` y de un separador `---` |

El bloque ADDED es copia literal del delta, desde `### Requirement:` hasta el final. Las secciones de
contexto del delta ("Problema", "Decisión", "MUST colgado corregido") no son normativas y quedan solo
en el delta archivado.

**Ajuste de archivado**: nota **"Modificado por `alta-de-fuente-formatos-del-backend`"** en el
encabezado, debajo de la de `fuentes-carga-acotada` y con su mismo formato (delta de origen, espejo del
ledger, topic de Engram). La nota no contiene ningún marcador de verificación.

EOL: el spec principal sigue CRLF puro (2171/2171 saltos), escrito con `io.open(newline="")`; el delta
se normalizó a LF al leerlo. `git diff --stat`: **91 inserciones, 1 borrado** (2 de la nota, 1 línea
modificada, 3 del separador, 85 del bloque ADDED): proporcional.

## Gate de citas antes y después de fusionar

| momento | tipadas | no resueltas | rc |
|---|---|---|---|
| verify (HEAD `2a9c4d02`) | 2126 | 27 | 0 |
| árbol fusionado | **2134** | **27** | 0 — "ninguna cita nueva sin resolver" |

**+8**, exactamente las 8 citas `_Verificación vitest:_` de los escenarios ADDED (líneas 2118 a 2171
del spec). La cita del escenario MODIFIED (`test_sources_page_nueva_fuente_button_opens_the_new_area_source_modal`,
ahora en la línea 1435) ya estaba en el canónico y no cambia el conteo. Las 27 no resueltas son las
mismas del baseline.

## Referencias a la ruta vieja

`git grep "openspec/changes/alta-de-fuente-formatos-del-backend"` fuera de `openspec/changes/archive/`
y de `openspec/metrics/`: **0**. Las menciones dentro de los artefactos archivados son historia y no se
reescriben.

## Pendientes

`U-01` de `docs/planning/pendientes.md` (UAT-54777) ya figura `- [x]` bajo `## Cerrados`: lo cerró el
commit del apply `53d09da1`. El archivado no toca ese archivo.

## Trazabilidad (Engram, proyecto `ai-knowledgebase`)

| artefacto | observación |
|---|---|
| apply-progress (apply + corrección) | #3296 |
| verify-report | #3298 |
| spec / tasks | solo en archivos (carril Chico): `specs/sources-management/spec.md`, `tasks.md` de este directorio |
| proposal / design | no existen (carril Chico) |
| review transaction / receipt / gate-context | no existen (W1); espejo en `reviews/ledger.md` |

## Trabajo abierto

- **S1 del verify**: `test_sources_page_nueva_fuente_button_opens_the_new_area_source_modal` no afirma
  la "zona de carga de archivo" ni el select de Tipo de carpeta que nombra el THEN modificado, y la
  ausencia de `SourceTypeSelector` la aproxima por la ausencia del título "Cargar nueva fuente".
  Preexistente; la zona de carga la cubre el test del modal.
- `.doc`, `.xls` y `.pptx` siguen sin soporte en el backend (pendientes I-07 e I-01), fuera de alcance.
