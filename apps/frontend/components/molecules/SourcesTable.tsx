/**
 * SourcesTable.tsx — Pure presentation molecule.
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page",
 * openspec/metrics/figma-migration-ledger.json batch C). Wraps the Figma
 * table's header row (Documento/Proyecto/Fragmentos/Sincronizacion/Estado —
 * the verified column mapping recorded in `SourceTableRow.tsx`, not
 * re-litigated here) around one `SourceTableRow` per source, using the new
 * `components/ui/table` primitive (this batch's first real `<table>`).
 *
 * Widths mirror `SourceTableRow.tsx`'s own `<td>` widths exactly (flex-1 /
 * auto / 300px / 150px / 250px / 150px), verified against the Figma header
 * cells (`939:22432`..`939:22434`) at those same widths. Header border uses
 * `border-border` (Outline Variant role) — the Figma header cells use that
 * role, while the DATA rows use Surface Variant (`border-muted`, already
 * implemented in `SourceTableRow.tsx`); the two are deliberately different
 * colours in the source design, not an inconsistency to "fix".
 *
 * DEVIATION FROM THE FIGMA DESIGN — "Formato" header (product addition):
 * see `SourceTableRow.tsx`'s module docstring for the full rationale. The
 * Figma frame (932:22366) has exactly 5 columns; this header is a 6th,
 * requested by the user during the dev smoke test, placed right after
 * "Documento" to mirror the cell placement in `SourceTableRow.tsx`.
 *
 * ANTI-REGRESSION "Acciones" column: see `SourceTableRow.tsx`'s module
 * docstring. Rendered ONLY when `onRequestDelete` is supplied — absent
 * otherwise, so the common (no DELETE permission) case renders the
 * Figma-5-columns-plus-Formato 6 columns.
 *
 * Empty-after-filter state: renders the table SHELL (headers) with a single
 * full-width message row rather than an empty `<tbody>` — this is DIFFERENT
 * from `SourcesPanel`'s "zero sources fetched at all" placeholder (which
 * replaces the whole panel, including headers, and is unchanged/inherited
 * here); this one is specifically "the fetched list is non-empty but the
 * current search/status filter matches nothing".
 *
 * PURE: no hooks, no store reads, no HTTP calls — mirrors SourceList.tsx's
 * own documented contract.
 */

import { Table, TableHeader, TableBody, TableRow, TableHead } from "@/components/ui/table";
import { SourceTableRow } from "@/components/molecules/SourceTableRow";
import type { SourceSummary } from "@/types/api";

export interface SourcesTableProps {
  /** Already filtered + paginated — this component renders exactly what it is given. */
  sources: SourceSummary[];
  /** The display name of the ONE project every row belongs to — see SourceTableRow.tsx. */
  projectName: string;
  /**
   * Optional. When supplied, every row gets a delete button wired to it (see
   * `SourceTableRow.tsx`'s ANTI-REGRESSION note) and the header grows an
   * "Acciones" column. Omit it to render the Figma-exact 5 columns.
   */
  onRequestDelete?: (sourceId: string) => void;
}

export function SourcesTable({ sources, projectName, onRequestDelete }: SourcesTableProps) {
  const columnCount = onRequestDelete ? 7 : 6;

  return (
    <div className="w-full overflow-hidden rounded-lg shadow-m3-1">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead scope="col" className="border-b border-border px-4 py-[18px] text-left text-sm">
              Documento
            </TableHead>
            {/* Formato — product addition, NOT a Figma column. See module
                docstring's DEVIATION note. */}
            <TableHead scope="col" className="border-b border-border px-4 py-[18px] text-left text-sm">
              Formato
            </TableHead>
            <TableHead
              scope="col"
              className="w-[300px] border-b border-border px-4 py-[18px] text-center text-sm"
            >
              Proyecto
            </TableHead>
            <TableHead
              scope="col"
              className="w-[150px] border-b border-border px-4 py-[18px] text-center text-sm"
            >
              Fragmentos
            </TableHead>
            <TableHead
              scope="col"
              className="w-[250px] border-b border-border px-4 py-[18px] text-center text-sm"
            >
              Sincronización
            </TableHead>
            <TableHead
              scope="col"
              className="w-[150px] border-b border-border px-4 py-[18px] text-center text-sm"
            >
              Estado
            </TableHead>
            {onRequestDelete && (
              <TableHead
                scope="col"
                className="w-[72px] border-b border-border px-4 py-[18px] text-center text-sm"
              >
                Acciones
              </TableHead>
            )}
          </TableRow>
        </TableHeader>
        <TableBody>
          {sources.length === 0 ? (
            <TableRow data-testid="sources-table-empty-row">
              <td
                colSpan={columnCount}
                className="p-8 text-center text-sm text-muted-foreground"
              >
                No se encontraron fuentes con los filtros aplicados.
              </td>
            </TableRow>
          ) : (
            sources.map((source) => (
              <SourceTableRow
                key={source.id}
                source={source}
                projectName={projectName}
                onRequestDelete={onRequestDelete}
              />
            ))
          )}
        </TableBody>
      </Table>
    </div>
  );
}
