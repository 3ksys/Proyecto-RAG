/**
 * SourcesTable.tsx — Pure presentation molecule.
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page",
 * openspec/metrics/figma-migration-ledger.json batch C), NORMALIZED to one
 * fact per column and then given per-column sort and filter controls by
 * `sources-table-column-normalization-and-sorting`. Wraps the header
 * (Documento/Formato/Colección/Fragmentos/Tipo/Estado/Sincronizacion) around
 * one `SourceTableRow` per source, using the `components/ui/table` primitive.
 *
 * This component owns the CONTROLS, never the ordering: it renders exactly the
 * rows it is handed and reports a new view state upward. The
 * filter -> sort -> paginate pipeline those controls drive lives in
 * `SourcesTableSection`, which is the only place that sees the unpaginated
 * set — the split exists so the header can never be the thing that decides
 * what a page contains.
 *
 * COLUMNS ARE A TABLE, NOT HAND-WRITTEN JSX (`COLUMNS` below). The header has
 * TWO rows now — labels plus filter controls — and writing 8 cells twice by
 * hand is how the two rows end up with different lengths, which silently
 * misaligns every filter under the wrong column. Deriving both rows from one
 * list makes that impossible rather than merely unlikely.
 *
 * Widths mirror `SourceTableRow.tsx`'s own `<td>` widths exactly (flex-1 /
 * auto / 300px / 150px / 150px / 150px / 150px / 72px). Header border uses
 * `border-border` (Outline Variant role) — the Figma header cells use that
 * role, while the DATA rows use Surface Variant (`border-muted`, already
 * implemented in `SourceTableRow.tsx`); the two are deliberately different
 * colours in the source design, not an inconsistency to "fix".
 *
 * DEVIATION FROM THE FIGMA DESIGN — now LARGER and DELIBERATE. The frame
 * (932:22366) has exactly 5 columns and no sort or filter affordance at all;
 * this header renders 7 columns (8 with "Acciones") plus controls. The full
 * rationale for both column additions ("Formato" as a product addition, and
 * the "Tipo"/"Estado" split that retired the old two-chip "Sincronización"
 * cell) lives in `SourceTableRow.tsx`'s module docstring and is not
 * re-litigated here. None of it is a fidelity debt waiting to be closed.
 *
 * drive-shared-drive-sync widened the gap again: "Sincronización" now carries
 * a real backend field (`SourceSummary.sync_status`, a closed set of seven
 * values) rendered as a READ-ONLY indicator, where the frame had a Switch.
 * That is deliberate too, and for a product reason rather than a technical
 * one: the unit of synchronisation is the linked FOLDER, so a per-row toggle
 * would offer a per-document opt-out nothing asks for.
 *
 * ANTI-REGRESSION "Acciones" column: see `SourceTableRow.tsx`'s module
 * docstring. Rendered ONLY when `onRequestDelete` or `onRequestRetry`
 * (reintentar-fuentes-fallidas) is supplied — absent otherwise, so the common
 * (not the Admin subject) case renders 7 columns. Widened to fit the retry and
 * delete icon buttons on one line.
 *
 * Empty-after-filter state: renders the table SHELL (headers and controls)
 * with a single full-width message row rather than an empty `<tbody>` — this
 * is DIFFERENT from `SourcesPanel`'s "zero sources fetched at all"
 * placeholder (which replaces the whole panel, including headers, and is
 * unchanged/inherited here); this one is specifically "the fetched list is
 * non-empty but the current filters match nothing". Keeping the controls
 * mounted matters: they are the only way back out of a filter that matched
 * nothing.
 *
 * PURE: no hooks, no store reads, no HTTP calls — mirrors SourceList.tsx's
 * own documented contract.
 *
 * Spec requirements: tabla-de-fuentes-una-columna-un-hecho,
 * orden-de-columna-solo-donde-ordenar-significa-algo,
 * filtro-por-columna-conjuntos-cerrados-con-dropdown
 */

import { Table, TableHeader, TableBody, TableRow, TableHead } from "@/components/ui/table";
import { SourceTableRow } from "@/components/molecules/SourceTableRow";
import { SortHeaderButton, ariaSortFor } from "@/components/molecules/SortHeaderButton";
import { toggleSourcesSort, type SourcesViewState } from "@/lib/sourcesView";
import type { SourceSortKey } from "@/lib/sourcesSort";
import type { SourceFilterOptions } from "@/lib/sourcesFilter";
import type { CollectionSourceSummary } from "@/lib/collectionSources";
import type { SourceStatus, SourceType } from "@/types/api";

// ---------------------------------------------------------------------------
// Column table — the single source of truth for BOTH header rows
// ---------------------------------------------------------------------------

/**
 * Which control, if any, the column's filter cell renders. `"none"` is spelled
 * out rather than left implicit so every column has to state its answer.
 */
type ColumnFilterKind = "none" | "name" | "format" | "type" | "status";

interface SourceColumnDef {
  label: string;
  /** `null` = no sort control at all. See each entry's comment for why. */
  sortKey: SourceSortKey | null;
  filter: ColumnFilterKind;
  /** Width + alignment, mirroring `SourceTableRow.tsx`'s matching `<td>`. */
  className: string;
}

const LEFT_ALIGNED = "px-4 py-[18px] text-left text-sm";
const CENTERED = "px-4 py-[18px] text-center text-sm";

const COLUMNS: SourceColumnDef[] = [
  // The only genuinely open-ended column, so the only one with a text box.
  { label: "Documento", sortKey: "name", filter: "name", className: LEFT_ALIGNED },
  // Closed set: a text box would invite typing "PDF" and matching nothing,
  // because the value is the label "PDF Document".
  { label: "Formato", sortKey: "format_label", filter: "format", className: LEFT_ALIGNED },
  // Sortable since selector-multiple-de-colecciones: `/sources` unions several
  // collections, so each row names ITS collection and the values differ. It
  // used to be neither sortable nor filterable because the endpoint is per
  // collection by path and every row held the same value. Still NOT
  // filterable: the toolbar's collection selector already filters this field,
  // and two controls on one field are two sources of truth.
  { label: "Colección", sortKey: "collection", filter: "none", className: `w-[300px] ${CENTERED}` },
  // Sortable, but deliberately NOT filterable: a numeric range is two more
  // inputs for a need nobody stated, and sorting already answers "which are
  // the biggest".
  { label: "Fragmentos", sortKey: "chunk_count", filter: "none", className: `w-[150px] ${CENTERED}` },
  { label: "Tipo", sortKey: "type", filter: "type", className: `w-[150px] ${CENTERED}` },
  // This is the field the status filter has always filtered — it just used to
  // be displayed under the "Sincronización" header and controlled from the
  // toolbar. Both halves now live here.
  { label: "Estado", sortKey: "status", filter: "status", className: `w-[150px] ${CENTERED}` },
  // NOT sortable and NOT filterable — BY SCOPE, NOT FOR LACK OF A FIELD.
  //
  // The previous reason written here (a Switch with no backing field anywhere
  // in the backend) stopped being true in drive-shared-drive-sync: the column
  // renders `SourceSummary.sync_status`, a closed set of seven values. Sorting
  // by it would now be perfectly possible; it is left out because NO
  // requirement asks to order sources by sync state, and adding it would be
  // inventing behaviour. Filtering is left out for the same reason, and that
  // one is an inconsistency DECLARED in the spec delta rather than an
  // oversight: `filtro-por-columna-conjuntos-cerrados-con-dropdown` says closed
  // sets get a dropdown, and this one now qualifies.
  { label: "Sincronización", sortKey: null, filter: "none", className: `w-[150px] ${CENTERED}` },
];

/** NOT sortable and NOT filterable: not data. Appended only when the role allows delete or retry. */
const ACTIONS_COLUMN: SourceColumnDef = {
  label: "Acciones",
  sortKey: null,
  filter: "none",
  className: `w-[104px] ${CENTERED}`,
};

// ---------------------------------------------------------------------------
// Header controls
// ---------------------------------------------------------------------------

/**
 * Shared geometry/typography for the four filter controls. The BACKGROUND is
 * deliberately NOT in here: `tests/unit/native-control-themed-background.test.ts`
 * is a TEXTUAL scan of each opening tag, so a `bg-*` hidden behind a constant
 * is invisible to it and the control reads as having no resting-state
 * background at all. That guard exists because a native control with no
 * background falls back to the browser's white UA box on a dark screen, so it
 * is right to insist the class be visible on the tag itself — `bg-background`
 * is written inline on all four below.
 */
const CONTROL_CLASSES =
  "rounded-md border border-input px-2 py-1 text-sm font-normal text-foreground focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring";

interface SortControlProps {
  column: SourceColumnDef & { sortKey: SourceSortKey };
  view: SourcesViewState;
  onViewChange: (next: SourcesViewState) => void;
}

/**
 * SortControl — adapts one column to the shared `SortHeaderButton`
 * (areas-eliminar-y-ordenar G2). The button, its stable accessible name and
 * its `aria-hidden` chevron live there; the THREE-STATE toggle stays here,
 * because it is this table's rule, not the header's.
 */
function SortControl({ column, view, onViewChange }: SortControlProps) {
  return (
    <SortHeaderButton
      label={column.label}
      direction={columnDirection(column, view)}
      onToggle={() => onViewChange(toggleSourcesSort(view, column.sortKey))}
    />
  );
}

interface ColumnFilterProps {
  column: SourceColumnDef;
  view: SourcesViewState;
  onViewChange: (next: SourcesViewState) => void;
  filterOptions: SourceFilterOptions;
}

/**
 * ColumnFilter — one control per column that has one, `null` for the rest.
 *
 * Closed sets get a `<select>`; only "Documento" gets a text box. Every option
 * list is DERIVED (by `SourcesTableSection`) from the unfiltered rows, so no
 * option here can ever match zero rows — except the status value currently in
 * force, which stays listed after its last row changes status (e.g. a retried
 * «Fallido» row comes back «En cola»); see `SourcesTableSection.tsx`.
 *
 * Every native control carries an unconditional `bg-background`: a form
 * control with no resting-state background falls back to the browser's
 * user-agent white box, which is a white box on a dark screen here. Guarded by
 * `tests/unit/native-control-themed-background.test.ts`.
 */
function ColumnFilter({ column, view, onViewChange, filterOptions }: ColumnFilterProps) {
  if (column.filter === "none") return null;

  if (column.filter === "name") {
    return (
      <input
        type="text"
        value={view.name}
        onChange={(e) => onViewChange({ ...view, name: e.target.value })}
        aria-label={`Filtrar por ${column.label}`}
        placeholder="Filtrar"
        className={`w-full bg-background ${CONTROL_CLASSES}`}
      />
    );
  }

  if (column.filter === "format") {
    return (
      <select
        value={view.format}
        onChange={(e) => onViewChange({ ...view, format: e.target.value })}
        aria-label={`Filtrar por ${column.label}`}
        className={`w-full bg-background ${CONTROL_CLASSES}`}
      >
        <option value="all">Todos</option>
        {filterOptions.formats.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    );
  }

  if (column.filter === "type") {
    return (
      <select
        value={view.type}
        onChange={(e) =>
          onViewChange({
            ...view,
            type: e.target.value === "all" ? "all" : (e.target.value as SourceType),
          })
        }
        aria-label={`Filtrar por ${column.label}`}
        className={`w-full bg-background ${CONTROL_CLASSES}`}
      >
        <option value="all">Todos</option>
        {filterOptions.types.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    );
  }

  return (
    <select
      value={view.status}
      onChange={(e) =>
        onViewChange({
          ...view,
          status: e.target.value === "all" ? "all" : (e.target.value as SourceStatus),
        })
      }
      aria-label={`Filtrar por ${column.label}`}
      className={`w-full bg-background ${CONTROL_CLASSES}`}
    >
      <option value="all">Todos</option>
      {filterOptions.statuses.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

/**
 * The direction of THIS column, or `null` when another column (or none) is
 * active. `aria-sort` belongs ONLY on a sortable column — see `ariaSortFor` in
 * `SortHeaderButton.tsx`.
 */
function columnDirection(column: SourceColumnDef, view: SourcesViewState) {
  if (column.sortKey === null || view.sortKey !== column.sortKey) return null;
  return view.sortDirection;
}

// ---------------------------------------------------------------------------
// SourcesTable
// ---------------------------------------------------------------------------

export interface SourcesTableProps {
  /**
   * Already filtered + sorted + paginated — this component renders exactly what
   * it is given. Each row carries the collection that returned it
   * (`lib/collectionSources.ts`), which is what the "Colección" cell shows.
   */
  sources: CollectionSourceSummary[];
  /** Filters + sort as one object, so this never grows a prop per control. */
  view: SourcesViewState;
  /** Called with the COMPLETE next view state; the caller also resets the page. */
  onViewChange: (next: SourcesViewState) => void;
  /** Derived from the UNFILTERED rows by the caller — see `deriveSourceFilterOptions`. */
  filterOptions: SourceFilterOptions;
  /**
   * Optional. When supplied, every row gets a delete button wired to it (see
   * `SourceTableRow.tsx`'s ANTI-REGRESSION note) and the header grows an
   * "Acciones" column. Omit it to render the 7 base columns.
   */
  onRequestDelete?: (sourceId: string) => void;
  /**
   * Optional (reintentar-fuentes-fallidas). When supplied, every failed row with
   * a retryable code gets a «Reintentar» button, and the header grows "Acciones"
   * even without `onRequestDelete`.
   */
  onRequestRetry?: (sourceId: string) => void;
  /** The ids whose retry is in flight; each such row shows its own pending state. */
  retryingSourceIds?: ReadonlySet<string>;
}

export function SourcesTable({
  sources,
  view,
  onViewChange,
  filterOptions,
  onRequestDelete,
  onRequestRetry,
  retryingSourceIds,
}: SourcesTableProps) {
  const columns =
    onRequestDelete || onRequestRetry ? [...COLUMNS, ACTIONS_COLUMN] : COLUMNS;

  return (
    <div className="w-full overflow-hidden rounded-lg shadow-m3-1">
      <Table>
        <TableHeader>
          <TableRow>
            {columns.map((column) => (
              <TableHead
                key={column.label}
                scope="col"
                aria-sort={ariaSortFor(column.sortKey !== null, columnDirection(column, view))}
                className={`border-b border-border ${column.className}`}
              >
                {column.sortKey === null ? (
                  column.label
                ) : (
                  <SortControl
                    column={{ ...column, sortKey: column.sortKey }}
                    view={view}
                    onViewChange={onViewChange}
                  />
                )}
              </TableHead>
            ))}
          </TableRow>
          {/*
            The filter row uses `<td>`, not `<th>`: a second row of column
            headers would double every `columnheader` in the accessibility
            tree and in `getAllByRole("columnheader")`, making "the 8 headers"
            read as 16 to a screen reader walking the table.
          */}
          <TableRow>
            {columns.map((column) => (
              <td key={column.label} className="border-b border-border px-4 pb-3 align-top">
                <ColumnFilter
                  column={column}
                  view={view}
                  onViewChange={onViewChange}
                  filterOptions={filterOptions}
                />
              </td>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {sources.length === 0 ? (
            <TableRow data-testid="sources-table-empty-row">
              <td
                colSpan={columns.length}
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
                collectionName={source.collection_name}
                onRequestDelete={onRequestDelete}
                onRequestRetry={onRequestRetry}
                isRetrying={retryingSourceIds?.has(source.id) ?? false}
              />
            ))
          )}
        </TableBody>
      </Table>
    </div>
  );
}
