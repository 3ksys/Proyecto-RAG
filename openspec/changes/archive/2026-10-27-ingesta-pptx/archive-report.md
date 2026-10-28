# Archive report — `ingesta-pptx`

- Fecha: 2026-10-27. Carril **Medio**, un lente (`risk`) y dos transacciones de corrección (la segunda
  autorizada por el usuario). Rama `feat/ingesta-pptx`.
- Store híbrido: archivos en este directorio + Engram `sdd/ingesta-pptx/archive-report`
  (apply-progress: Engram #3374; sin `proposal` ni `design` por carril).
- Movido con `git mv` desde `openspec/changes/ingesta-pptx/`; el origen ya no existe
  (`test ! -e` → OK). `tasks.md`, `reviews/ledger.md` y los tres deltas son renames sin modificar;
  `verify-report.md` y este informe se agregaron después del movimiento.

## Gates de archivado

| gate | resultado |
|---|---|
| Tareas | `tasks.md` sin `- [ ]` (13 marcadas: 1.1-1.9, 2.1-2.3, 3.1) |
| Verify | **PASS WITH WARNINGS** (0 CRITICAL abiertos; W1 sin receipt nativo, W2 agente de gates caído) |
| Receipt nativo | No existe (W1); aprobación en el espejo `reviews/ledger.md`, terminal `approved` |
| Gate de citas | antes rc=0, 2269 citas tipadas, 27 no resueltas; después rc=0, 2327 citas tipadas, 27 no resueltas (baseline) |

## Specs fusionados

| capability | requirement | acción |
|---|---|---|
| `text-parsers` | `pptx-parser`, `pptx-projection-bounds`, `pptx-format-registration` | ADDED: transcriptos verbatim al final de `## Requirements` de `openspec/specs/text-parsers/spec.md` |
| `archive-decompression-bound` | `governed-read-cumulative-cap` | MODIFIED: bloque entero reemplazado (reutilización ejecutable, etiqueta opcional del tope de miembros, dos escenarios nuevos) |
| `sources-management` | `alta-por-area-valida-contra-los-formatos-del-backend` | MODIFIED: bloque entero reemplazado (`.pptx` sale de los no registrados, `.mp4` como ejemplo) |

Cada spec principal recibió una nota "Modificado por `ingesta-pptx`" en su encabezado con la ruta del
delta archivado. EOL preservado (los tres specs son CRLF; `io.open(newline="")`).

### Notas de archivo aplicadas (prosa no normativa)

- `archive-decompression-bound`, `## Purpose`: "DOCX today, XLSX/PPTX intended reuse" → "DOCX, XLSX and PPTX".
- `aggregate-query-guard` (~L214): el "Follow-on" agrega que CSV y PPTX ya se embarcaron (PPTX
  registrado como NO tabular por `ingesta-pptx`) y que queda OCR.

### Otros archivos

- `docs/planning/pendientes.md`: I-01 dice que la mitad PPTX está embarcada y archivada; el punto sigue
  abierto solo por OCR. I-07, I-08 y S-07 sin cambios.

## Seguimiento

- S-07 (XLSX, amplificación por forma de nombres XML) e I-08 (tablas de DOCX) quedan en pendientes.
