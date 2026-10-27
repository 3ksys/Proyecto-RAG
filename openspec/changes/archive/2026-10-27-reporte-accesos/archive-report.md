# Archive report — `reporte-accesos`

- Fecha: 2026-10-27. Carril **Medio**, un lente (risk). Rama `test/matriz-acceso-retrieval`.
- Store híbrido: archivos en este directorio + Engram `sdd/reporte-accesos/archive-report`.
- Movido con `git mv` desde `openspec/changes/reporte-accesos/`; el origen ya no existe
  (`test ! -e` → OK). `tasks.md`, `reviews/ledger.md` y el delta son renames sin modificar;
  `verify-report.md` y este informe se agregaron después del movimiento.

## Gates de archivado

| gate | resultado |
|---|---|
| Tareas | `tasks.md` sin `- [ ]` (1-8 marcadas) |
| Verify | **PASS WITH WARNINGS** (0 CRITICAL; W1 sin receipt nativo) |
| Receipt nativo | No existe (W1); aprobación en el espejo `reviews/ledger.md` (ledger vacío explícito) |
| Gate de citas | antes rc=0 (2272 citas, 27 no resueltas); después rc=0 (2301 citas, 27 no resueltas, baseline) |

## Specs fusionados

| capability | requirements | acción |
|---|---|---|
| `access-report` | `reporte-de-solo-lectura-por-org-explicita`, `la-resolucion-es-la-de-produccion`, `secciones-salida-y-observaciones-objetivas`, `sin-emails-en-el-reporte` | capability NUEVA: `openspec/specs/access-report/spec.md` creado con encabezado de origen y copia literal del delta desde `## Purpose` (cuatro requirements, catorce escenarios, 29 verificadores) |

EOL preservado: el delta era LF y el spec principal nuevo queda en LF (`io.open(newline="")`).

## Seguimiento

- `docs/planning/pendientes.md`: S-01 queda con la parte A (mecanismo) verificada y la parte B
  (herramienta) existente; lo único abierto es compartir con Tekiio el reporte corrido sobre dev el
  2026-10-27, con sus cinco observaciones, para que valide la configuración.
