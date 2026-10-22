# Archive report — `usuarios-buscador-orden-y-alta-honesta`

- Fecha: 2026-10-22. Carril **Chico** (sin `proposal` ni `design`: spec delta + tasks inline). Origen:
  **P-10** (pedido del usuario) y **UAT-54779** (OpenProject work package 54779), parte **U-02a**.
- Rama `fix/uat-usuarios-tabla-y-alta`, base del archivado HEAD `621a5846` (commit del verify), árbol
  limpio al empezar.
- Store híbrido: archivos en este directorio + Engram `sdd/usuarios-buscador-orden-y-alta-honesta/archive-report`.
- Movido con `git mv` desde `openspec/changes/usuarios-buscador-orden-y-alta-honesta/`; el origen ya no
  existe (`test ! -e` → OK). Los 4 artefactos movidos (`tasks.md`, `verify-report.md`,
  `reviews/ledger.md`, `specs/frontend-app-shell/spec.md`) son renames al 100%, sin modificaciones.

## Gates de archivado

| gate | resultado |
|---|---|
| Tareas | `tasks.md` sin `- [ ]` (1.1-1.4, 2.1-2.4, 3.1-3.3, marcadas; corrección registrada con RED/GREEN) |
| Verify | **PASS WITH WARNINGS** (0 CRITICAL; W1 sin receipt nativo, W2 sin coverage por archivo; 0 SUGGESTION) |
| Receipt nativo de review | **No existe** (W1): los lineages de este repo no pasan de la génesis. La aprobación descansa en el espejo `reviews/ledger.md` (un lente `review-reliability`, dos WARNING corregidos en una transacción, validador acotado `approve`, estado `approved`), que no es un receipt |
| Suite completa | Corrida una vez en el apply (209/209 archivos, 2282 passed, 2 skipped); lo cambiado después corrió dirigido en el verify (16/16 archivos, 197 passed) |
| Backend | `git diff origin/dev...HEAD -- apps/backend` vacío |

## Specs fusionados

| capability | operación | detalle |
|---|---|---|
| `frontend-app-shell` | 2 ADDED | `la-tabla-de-usuarios-se-busca-y-se-ordena-sobre-el-dataset-completo` (9 escenarios) y `el-alta-de-usuario-no-promete-un-mail-que-no-se-envia` (6 escenarios), agregados al final del archivo después de `el-documento-nunca-desborda-en-horizontal`, sin separador `---` (los últimos requirements de este spec se agregaron así) |

Ningún MODIFIED ni REMOVED: el delta declara que ningún requirement previo describía el alta de
usuario ni la tabla de `/users` más allá del gate de administración y del modal de edición, y ninguno
prometía un mail.

El bloque ADDED es copia literal del delta, desde `### Requirement:` hasta el final (230 líneas). El
encabezado y la sección "Origen" / "Texto normativo previo" del delta no son normativos y quedan solo
en el delta archivado.

**Ajuste de archivado**: nota **"Modificado por `usuarios-buscador-orden-y-alta-honesta`"** en el
encabezado, debajo de la de `areas-niveles-proyectos-mvp1` y con el formato de la nota equivalente
de `sources-management` (delta de origen, espejo del ledger, topic de Engram). La nota no contiene
ningún marcador de verificación.

EOL: el spec principal sigue CRLF puro (1501/1501 saltos), escrito con `io.open(newline="")`; el delta
se normalizó a LF al leerlo. `git diff --stat`: **235 inserciones, 1 borrado** (3 de la nota, 1 línea
en blanco, 230 del bloque ADDED, y la última línea previa que gana su salto de línea): proporcional.

## Gate de citas antes y después de fusionar

| momento | tipadas | no resueltas | rc |
|---|---|---|---|
| verify (HEAD `88e84ebf`) | 2134 | 27 | 0 |
| árbol fusionado | **2169** | **27** | 0 — "ninguna cita nueva sin resolver" |

**+35**, exactamente las 35 citas `_Verificación vitest:_` de los escenarios ADDED. Las 27 no
resueltas son las mismas del baseline.

## Referencias a la ruta vieja

`git grep "openspec/changes/usuarios-buscador-orden-y-alta-honesta"` fuera de `openspec/changes/archive/`
y de `openspec/metrics/`: **0**. Las menciones dentro de los artefactos archivados son historia y no se
reescriben.

## Pendientes

- **P-10** de `docs/planning/pendientes.md` ya figura `- [x]` bajo `## Cerrados`, cerrado por este
  cambio.
- **U-02** (UAT-54779) sigue `- [ ]` en `## UAT`: **U-02a cerrado** por este cambio (el botón dice
  "Crear usuario" y el éxito muestra el link de la app para pasárselo a la persona); **U-02b sigue
  abierto**.

El archivado no toca ese archivo.

## Trazabilidad (Engram, proyecto `ai-knowledgebase`)

| artefacto | observación |
|---|---|
| apply-progress (apply + corrección) | #3305 |
| verify-report | #3306 |
| spec / tasks | solo en archivos (carril Chico): `specs/frontend-app-shell/spec.md`, `tasks.md` de este directorio |
| proposal / design | no existen (carril Chico) |
| review transaction / receipt / gate-context | no existen (W1); espejo en `reviews/ledger.md` |

## Trabajo abierto

- **U-02b** (UAT-54779): envío real de la invitación por AWS SES (ya habilitado en la cuenta de
  Tekiio) y botón de reenvío para usuarios `pending`. Carril **Grande**; agrupar en un mismo ciclo con
  P-01/P-02. Hasta entonces, el alta muestra el link de la app en vez de prometer un mail.
