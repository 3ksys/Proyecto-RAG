# Archive report — `matriz-acceso-retrieval`

- Fecha: 2026-10-27. Carril **Chico**, un lente (reliability). Rama `test/matriz-acceso-retrieval`.
- Store híbrido: archivos en este directorio + Engram `sdd/matriz-acceso-retrieval/archive-report`.
- Movido con `git mv` desde `openspec/changes/matriz-acceso-retrieval/`; el origen ya no existe
  (`test ! -e` → OK). `tasks.md`, `reviews/ledger.md` y el delta son renames sin modificar;
  `verify-report.md` y este informe se agregaron después del movimiento.

## Gates de archivado

| gate | resultado |
|---|---|
| Tareas | `tasks.md` sin `- [ ]` (1-6 marcadas) |
| Verify | **PASS WITH WARNINGS** (0 CRITICAL; W1 sin receipt nativo; RELIABILITY-001 info) |
| Receipt nativo | No existe (W1); aprobación en el espejo `reviews/ledger.md` |
| Gate de citas | antes rc=0 (2269 citas, 27 no resueltas); después rc=0 (2272 citas, 27 no resueltas, baseline) |

## Specs fusionados

| capability | requirement | acción |
|---|---|---|
| `level-access-grants` | `la-matriz-de-accesos-se-cumple-en-el-retrieval-de-punta-a-punta` | ADDED al final de `openspec/specs/level-access-grants/spec.md`, copia literal del delta (tres escenarios, ocho verificadores); nota de trazabilidad en el encabezado |

EOL preservado (CRLF, `io.open(newline="")`; el delta era LF y se convirtió al fusionarlo);
`git diff --stat` del spec principal: 54 inserciones y 1 borrado (la última línea, que no terminaba en
salto de línea).

## Seguimiento

- `docs/planning/pendientes.md`: S-01 queda con el mecanismo verificado y solo la parte B (listado de
  solo lectura de quién alcanza qué); S-06 abre la brecha de integridad chunk-fuente (H2, **Grande**,
  agrupar con P-01 + P-02); T-07 abre RELIABILITY-001 (**Chico**).
