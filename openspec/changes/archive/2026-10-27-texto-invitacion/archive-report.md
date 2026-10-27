# Archive report — `texto-invitacion`

- Fecha: 2026-10-27. Carril **Chico**, un lente (reliability). Rama `fix/texto-invitacion`.
- Store híbrido: archivos en este directorio + Engram `sdd/texto-invitacion/archive-report`.
- Movido con `git mv` desde `openspec/changes/texto-invitacion/`; el origen ya no existe
  (`test ! -e` → OK). `tasks.md`, `reviews/ledger.md` y el delta son renames sin modificar;
  `verify-report.md` y este informe se agregaron después del movimiento.

## Gates de archivado

| gate | resultado |
|---|---|
| Tareas | `tasks.md` sin `- [ ]` (1-5 marcadas) |
| Verify | **PASS WITH WARNINGS** (0 CRITICAL; W1 sin receipt nativo) |
| Receipt nativo | No existe (W1); aprobación en el espejo `reviews/ledger.md` |
| Gate de citas | antes rc=1 (3 nuevas sin resolver); después rc=0 (27 no resueltas, baseline) |

## Specs fusionados

| capability | requirement | acción |
|---|---|---|
| `user-invitations` | `el-contenido-de-la-invitacion-es-fijo-y-escapa-los-nombres` | MODIFIED aplicado en `openspec/specs/user-invitations/spec.md`: tabla de asunto y cuerpo nuevos, saludo `Hola:`, sin nombre de quien da de alta, escape de nombre y link, cinco escenarios con verificadores renombrados |

El `(Previously: …)` del delta se conservó y se le agregó la ruta del archivo. EOL preservado (CRLF,
`io.open(newline="")`); `git diff --stat` del spec principal: 40 inserciones y 23 borrados.

## Seguimiento

- Verificar con un envío real post-deploy el copy nuevo en una bandeja real (no bloquea).
