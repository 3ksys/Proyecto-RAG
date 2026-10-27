# Archive report — `encender-invitaciones-dev`

- Fecha: 2026-10-27. Carril **Chico** con 4R (permiso IAM). Origen: **U-03**.
- Rama de archivado `fix/texto-invitacion` (el cambio ya estaba mergeado a `dev` en `72103e54`).
- Store híbrido: archivos en este directorio + Engram `sdd/encender-invitaciones-dev/archive-report`.
- Movido con `git mv` desde `openspec/changes/encender-invitaciones-dev/`; el origen ya no existe
  (`test ! -e` → OK). Los artefactos movidos (`tasks.md`, `reviews/ledger.md`, 2 deltas) son renames
  al 100%, sin modificar. `verify-report.md` y este informe se agregaron después del movimiento.

## Gates de archivado

| gate | resultado |
|---|---|
| Tareas | `tasks.md` sin `- [ ]` (1-7 y C1-C5 marcadas) |
| Verify | **PASS WITH WARNINGS** (0 CRITICAL; W1 sin receipt nativo, W2 sin coverage por archivo) |
| Receipt nativo | No existe (W1); aprobación en el espejo `reviews/ledger.md` |
| Evidencia en dev | `plan:dev`, `apply:dev`, `deploy:dev` y envío real verificados el 2026-10-26/27 (ver verify) |

## Specs: NO se fusionó nada (ya estaban aplicados)

El delta se aplicó **directamente a `openspec/specs/`** durante el cambio (renombra un verificador
citado y el gate de citas solo escanea `openspec/specs/`). Se comparó, requirement por requirement, el
bloque del delta contra el principal: son idénticos salvo la anotación "Modificado por …" del
`(Previously: …)`, que solo existe en el principal.

| capability | requirement | decisión |
|---|---|---|
| `user-invitations` | `el-permiso-ses-existe-solo-si-se-configura-y-solo-para-el-remitente` | ya aplicado; sin doble aplicación. El párrafo `## Purpose` (no normativo) también ya estaba ajustado |
| `secrets-config` | `la-configuracion-de-invitaciones-viaja-por-el-configmap-y-se-embarca-inerte` | ya aplicado; sin doble aplicación |

Ajuste de archivado: las cuatro referencias de los specs principales (notas de encabezado y
`(Previously: …)`) apuntaban a `openspec/changes/encender-invitaciones-dev/…`; ahora apuntan a
`openspec/changes/archive/2026-10-27-encender-invitaciones-dev/…`. EOL preservado (CRLF en los dos
specs, `io.open(newline="")`); `git diff --stat`: 4 inserciones y 4 borrados.

### Compatibilidad con el delta abierto de `texto-invitacion`

Ese delta modifica solo `el-contenido-de-la-invitacion-es-fijo-y-escapa-los-nombres`, que este cambio
no toca (el principal conserva el texto previo, que es el que ese delta declara en su
`(Previously: …)`). Sin solape de requirements: **aplica limpio**.

## Documentación operativa

- `docs/planning/pendientes.md`: **U-03 cerrado** y movido a `## Cerrados` con resumen de evidencia.
- `docs/setup/invitaciones-ses-runbook.md`, "Estado en dev": envío real verificado el 2026-10-27 y
  chequeo del nombre visible superado; los pasos de operador figuran como ejecutados.
