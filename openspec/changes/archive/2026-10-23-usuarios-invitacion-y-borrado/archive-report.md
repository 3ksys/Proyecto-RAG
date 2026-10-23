# Archive report — `usuarios-invitacion-y-borrado`

- Fecha: 2026-10-23. Carril **Grande** (migración de `users`, ruta destructiva nueva, corte de
  sesiones, permiso IAM), ciclo completo + 4R. Origen: **UAT-54779** (OpenProject work package 54779)
  parte **U-02b** (envío real de la invitación por AWS SES y reenvío para `pending`) y **P-11** (borrar y
  desactivar usuarios), agrupados en un mismo ciclo por decisión del usuario.
- Rama `feat/usuarios-invitacion-y-borrado`, base del archivado HEAD `5fe4ac3f` (commit del verify),
  árbol limpio al empezar.
- Store híbrido: archivos en este directorio + Engram `sdd/usuarios-invitacion-y-borrado/archive-report`.
- Movido con `git mv` desde `openspec/changes/usuarios-invitacion-y-borrado/`; el origen ya no existe
  (`test ! -e` → OK). Los artefactos movidos (`proposal.md`, `design.md`, `explore.md`, `tasks.md`,
  `apply-progress.md`, `verify-report.md`, `reviews/ledger.md` y los 6 deltas de `specs/`) son renames
  al 100%, sin modificaciones. Este `archive-report.md` es el único archivo nuevo del directorio.

## Gates de archivado

| gate | resultado |
|---|---|
| Tareas | Fases 1-8 marcadas (7.5, el verify, se marcó en `5fe4ac3f`). Quedan `- [ ]` solo **9.1** y **9.2**, "Pasos manuales (usuario, fuera del ciclo)": responder el checklist SES y seguir el runbook en dev, y probar la UI en dev con el flag apagado. No son tareas de implementación: el cambio se embarca inerte por diseño y encender el envío es **U-03**. No se reconcilió ningún checkbox |
| Verify | **PASS WITH WARNINGS** (0 CRITICAL; W1 sin receipt nativo, W2 sin coverage por archivo, W3 pasos manuales abiertos; S1 nombres históricos en el control de citas). 23/23 requirements, 136/136 escenarios |
| Receipt nativo de review | **No existe** (W1): los lineages de este repo no pasan de la génesis. La aprobación descansa en el espejo `reviews/ledger.md` (4R completo, 0 severos, 9 filas WARNING/SUGGESTION; una transacción de corrección; validador acotado `approve`; estado `approved`), que no es un receipt |
| Suites completas | Backend una vez en los gates (3867 passed + 1 skip = 3868 colectados); frontend re-corrida en la corrección (213/213 archivos, 2330 passed, 2 skipped). Después solo cambiaron 2 archivos de test, corridos en el dirigido del verify |
| Mutación | Final sobre el código que se embarca: 60 mutantes, 54 muertos, 3 sobrevivientes muertos con 2 tests nuevos, 3 equivalentes razonados (M5, M6, M20), 0 inválidos |

## Escenarios agregados en el verify

Antes de fusionar, el verify agregó dos escenarios a los deltas para que los specs nombren a los dos
tests que agregó la mutación final (134 → 136):

- `user-invitations` §`los-registros-de-invitacion-nunca-contienen-emails`: "un fallo que no se pudo
  registrar tampoco filtra el email" → `test_unrecorded_invitation_failure_logs_never_contain_the_email`.
- `frontend-app-shell` §`el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado`: "una
  asignación de acceso tardía no toca el modal reabierto" →
  `test_edit_user_modal_late_subject_assignment_after_close_does_not_touch_the_reopened_modal`.

## Specs fusionados

| capability | operación | detalle |
|---|---|---|
| `user-invitations` | **creada** | `openspec/specs/user-invitations/spec.md`: encabezado con el formato de `query-streaming` (capacidad nueva, alcance, modo testing, "Producido al archivar"), `## Purpose` derivado del preámbulo del delta, y `## Requirements` con la copia literal de los **9** requirements (37 escenarios); `## ADDED Requirements` pasa a `## Requirements` |
| `api-endpoints` | 5 ADDED, 2 MODIFIED | ADDED: `los-errores-de-gestion-de-usuarios-llevan-un-code-cerrado`, `delete-users-elimina-solo-un-usuario-pending`, `put-users-deactivation-desactiva-y-reactiva`, `post-users-invitation-reenvia-la-invitacion-de-un-pending`, `las-acciones-de-ciclo-de-vida-se-auditan-solo-con-ids`. MODIFIED: `get-users-gestion-de-org-admin`, `post-users-crea-usuario-pending-con-area-y-nivel-o-admin` |
| `conversation-endpoints` | 1 MODIFIED | `radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` |
| `frontend-app-shell` | 2 ADDED, 1 MODIFIED | ADDED: `el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado` (15 escenarios), `la-fila-de-un-pending-muestra-el-estado-de-su-invitacion` (3). MODIFIED: `el-alta-de-usuario-no-promete-un-mail-que-no-se-envia` |
| `identity-provisioning` | 1 ADDED, 1 MODIFIED | ADDED: `borrar-un-pending-no-bloquea-su-login-con-self-service`. MODIFIED: `revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist` |
| `secrets-config` | 1 ADDED | `la-configuracion-de-invitaciones-viaja-por-el-configmap-y-se-embarca-inerte` |

Ningún REMOVED ni RENAMED. Los ADDED se agregaron al final de cada archivo sin separador `---` (mismo
criterio que el archivado del 2026-10-22; en `api-endpoints` el último requirement ya estaba después de
"Observaciones y huecos registrados al archivar"). Los MODIFIED reemplazan el bloque del principal, desde
su `### Requirement:` hasta el siguiente encabezado o separador `---`.

**Comprobación literal**: los 23 bloques de requirement de los deltas aparecen byte a byte (con EOL
normalizado) en los principales, y cada nombre aparece una sola vez.

### Diff de cada bloque MODIFIED contra el principal (antes de reemplazar)

| requirement | principal → delta | diferencias |
|---|---|---|
| `get-users-gestion-de-org-admin` | 23 → 43 líneas | + párrafo de `invitation` por usuario e `invitations_enabled`; la nota `(Previously: …)` se extiende con "Luego: no exponía estado de invitación ni el flag de envío."; + 2 escenarios. Nada más |
| `post-users-crea-usuario-pending-con-area-y-nivel-o-admin` | 184 → 235 | + párrafos "Dominio del email" e "Invitación"; la nota `(Previously: …)` se extiende; + 5 escenarios (dominio ×4, estado de invitación). Los 15 escenarios previos quedan iguales |
| `radio-de-destruccion-acotado-y-declarado-en-toda-ruta-destructiva` | 224 → 234 | + fila `DELETE /users/{user_id}` en la tabla del inventario; la nota `(Previously: …)` se extiende; + 1 escenario. Nada más |
| `el-alta-de-usuario-no-promete-un-mail-que-no-se-envia` | 75 → 111 | primer párrafo reescrito (no afirmar un mail salvo `invitation.status="sent"`); el texto de éxito único pasa a tabla de 3 estados (el de `disabled` es el texto previo, literal); + rechazo por dominio; + nota `(Previously: …)`; en dos escenarios previos cambia una palabra ("modal" → "formulario") y el GIVEN/THEN del éxito nombra `disabled`; la cita de `NewUserModal.test.tsx` gana "test EXISTENTE, sin cambios"; + 3 escenarios. Todo es el cambio declarado |
| `revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist` | 44 → 87 | + tres párrafos (desactivación por ruta con el piso compartido, un `inactive` no se re-aprovisiona, reactivar no rehabilita tokens) con su `(Previously: …)`; + 4 escenarios. Los 3 escenarios previos quedan iguales |

**Ninguna diferencia más allá del cambio declarado.** Ningún bloque MODIFIED perdió texto normativo del
principal que el delta no reemplazara a propósito.

### Notas de procedencia

Cada principal tocado lleva al final de su encabezado la nota **"Modificado por
`usuarios-invitacion-y-borrado`"** (con el formato de las de `streaming-e-hilo-de-conversacion` y
`usuarios-buscador-orden-y-alta-honesta`): qué agregó y qué modificó, delta de origen, espejo del
ledger, topic de Engram y "sin ajustes de archivado". El spec nuevo lleva "Producido al archivar". Las
marcas "a crear" de los verificadores se conservan como en el delta (copia literal; los tests existen y
el verify los corrió).

EOL: los cinco principales siguen **CRLF puro** (`api-endpoints` 3968/3968, `conversation-endpoints`
1990/1990, `frontend-app-shell` 1720/1720, `identity-provisioning` 967/967, `secrets-config` 173/173)
escritos con `io.open(newline="")`; `user-invitations` se creó CRLF como `query-streaming`; los deltas
LF se normalizaron al leerlos. `frontend-app-shell` no terminaba en salto de línea; ahora sí.

## Gate de citas antes y después de fusionar

| momento | tipadas | no resueltas | rc |
|---|---|---|---|
| verify (HEAD `4a43db91`, deltas sin fusionar) | 2169 | 27 | 0 |
| árbol fusionado | **2268** | **27** | 0 — "ninguna cita nueva sin resolver" |

**+99**, exactamente las 99 líneas `_Verificación …:_` con un `test_…` que agrega el merge (el checker
toma el primer nombre de cada línea de verificación; el merge no quita ninguna). La lista de las 27 no
resueltas es idéntica antes y después.

## Referencias a la ruta vieja

`git grep "openspec/changes/usuarios-invitacion-y-borrado"` fuera de `openspec/changes/archive/` y de
`openspec/metrics/` encontró **2**, las dos vivas y apuntando al checklist SES de `explore.md`:
`docs/planning/pendientes.md` (U-03) y `docs/setup/invitaciones-ses-runbook.md`. Se reapuntaron a
`openspec/changes/archive/2026-10-23-usuarios-invitacion-y-borrado/explore.md` en este mismo commit
(una línea cada una, EOL de cada archivo preservado). Después: **0**. Las menciones dentro de los
artefactos archivados son historia y no se reescriben.

## Pendientes

- **U-02** (UAT-54779): `- [x]` bajo `## Cerrados`. U-02a cerrado el 2026-10-22
  (`usuarios-buscador-orden-y-alta-honesta`); **U-02b cerrado el 2026-10-23** por este cambio.
- **P-11**: `- [x]` bajo `## Cerrados`, cerrado el 2026-10-23 por este cambio.
- **U-03** "Encender el envío de invitaciones en dev": `- [ ]` en `## UAT`, **abierto**, bloqueado por
  las respuestas del checklist SES y con el procedimiento en `docs/setup/invitaciones-ses-runbook.md`.

## Riesgos registrados

- **RISK-002, aceptado por el usuario el 2026-10-23** (`design.md` §Riesgos aceptados): borrar y volver
  a crear un `pending` reinicia el cupo de 5 reenvíos por 24 h. Sin código: las dos rutas exigen un
  Admin, todo queda auditado por id, y mitigarlo exigiría guardar emails fuera de `users`.
- **`ses:FromAddress` contra el remitente con nombre visible, a verificar al encender**: con
  `invitationSenderName` no vacío el backend manda `"Nombre visible" <direccion>`, y la condición IAM
  acota por `ses:FromAddress`. No se probó contra SES (el envío se embarca apagado); es lo primero que
  pide verificar U-03.

## Trazabilidad (Engram, proyecto `ai-knowledgebase`)

| artefacto | observación |
|---|---|
| explore | #3308 |
| decisiones de producto | #3309 |
| proposal | #3310 |
| design | #3311 |
| spec (índice de los deltas) | #3312 |
| tasks | #3313 |
| apply-progress (apply, gates, corrección, mutación final) | #3314 |
| verify-report | #3321 |
| review transaction / receipt / gate-context | no existen (W1); espejo en `reviews/ledger.md` |

## Trabajo abierto

- **U-03**: encender el envío de invitaciones en dev (checklist SES, runbook, verificar
  `ses:FromAddress` con nombre visible). Tareas 9.1 y 9.2 de `tasks.md`.
- Push, PR (único, `size:exception`) y merge son del usuario. No hay receipt nativo que validar (W1).
