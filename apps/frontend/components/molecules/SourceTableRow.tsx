/**
 * SourceTableRow.tsx — Pure presentation molecule.
 *
 * Figma migration ledger C.2 ("fuentes - row", frame 939:22683, file
 * 7325bmdNoMfqj4s4vtkvyV) — see openspec/metrics/figma-migration-ledger.json.
 * Renders ONE row of the "Gestión de fuentes" data table. Written standalone
 * ahead of its consumer (the C-i/C-ii split of ledger batch C); ledger C.1
 * has since landed `SourcesTable`/`SourcesTableSection` and the `/sources`
 * page, so this component is live rather than pending a consumer.
 *
 * DELIBERATELY DISTINCT from the existing (private) `SourceRow` inside
 * `SourceList.tsx`: that one renders the pre-Figma `/sources` page's
 * flex-list-item layout (name + 2 badges + chunk count + delete button) and
 * MUST NOT be touched. This component renders the table layout instead.
 * `SourceList` is kept because `delete-affordance-gated-by-delete-tier` and
 * `source-list-keyed-by-source-id` name it normatively — see the note inside
 * the former in `openspec/specs/sources-management/spec.md`.
 *
 * COLUMN MAPPING — NORMALIZED to one fact per column by
 * `sources-table-column-normalization-and-sorting`. Spec requirement:
 * `tabla-de-fuentes-una-columna-un-hecho`.
 *
 *   Header cell           Row cell content                    Backend source
 *   --------------------  ----------------------------------  --------------------------
 *   Documento  (flex-1)   source name                         SourceSummary.name
 *   Formato    (auto)     format label, "Sin formato" if null SourceSummary.format_label
 *   Proyecto   (w-300)    the ONE project this source lives in caller-supplied (see below)
 *   Fragmentos (w-150)    chunk_count, "—" when 0             SourceSummary.chunk_count
 *   Tipo       (w-150)    ONE chip: the source type           SourceSummary.type
 *   Estado     (w-150)    ONE chip: the ingestion status      SourceSummary.status
 *   Sincronización(w-150) a Switch control                    NOTHING (no backend field)
 *   Acciones   (w-72)     delete button, role-gated           — (optional prop, see below)
 *
 * WHAT THIS REPLACED, and why the replacement is not cosmetic. The previous
 * mapping was Figma-exact and is recorded here so the change is auditable:
 * "Sincronización" (w-250) packed TWO chips — source type AND ingestion
 * status — into one cell, and the "Estado" header labelled the SWITCH, not a
 * status chip. That shape had a real defect attached to it: the toolbar's
 * "Estado" dropdown filtered `.status`, which was DISPLAYED under the
 * "Sincronización" header, so the control's name and the column it visibly
 * affected disagreed. Splitting the cell fixes the names in both directions —
 * "Estado" now labels the ingestion status (the field the filter has always
 * filtered) and "Sincronización" now labels the Switch, which genuinely IS
 * "whether sync is active".
 *
 * DEVIATION FROM THE FIGMA DESIGN — now LARGER and DELIBERATE. The Figma
 * frame for this page ("Gestion de fuentes - page", frame 932:22366,
 * openspec/metrics/figma-migration-ledger.json batch C) has EXACTLY 5
 * columns. This row renders 7 (8 with "Acciones"). Two independent, both
 * intentional, additions:
 *
 *   1. "Formato" (product addition, requested during the dev smoke test) —
 *      the ingested file's format (docx/pdf/json/csv/...). A real product
 *      need beyond the design, not a fidelity gap. Placed right after
 *      "Documento" because the format describes the document itself. Backed
 *      by `SourceSummary.format_label` (already labelled by the backend — see
 *      `types/api.ts`'s docstring for why labelling happens there, not here).
 *      A `null` `format_label` (a connector-ingested source has no
 *      `content_type` at all) renders an explicit "Sin formato" with an
 *      explanatory `title`, never a blank cell or the literal "undefined".
 *   2. The "Tipo"/"Estado" split described above — chosen explicitly over
 *      keeping the Figma shape, because a header that does not name its own
 *      cell's content is a naming bug the design cannot excuse.
 *
 * Neither is a TODO. Nothing here is waiting to be reconciled back to the
 * frame; a future reader who "fixes" this back to 5 columns would be
 * re-introducing the naming defect on purpose.
 *
 * "Proyecto" — BLOCKED the same way as `CreateSourceModal`'s "Proyecto/s"
 * field (see that file): `GET /collections/{collection_id}/sources` is scoped to
 * ONE project by path and `SourceSummary` carries no project field at all,
 * so there is no per-row project to read. The caller supplies `collectionName`
 * — in practice the ACTIVE project's name for every row, which is TRUE under
 * the real endpoint (every row in a `GET .../sources` response belongs to
 * that one project) rather than invented. This component stays PURE (no
 * hooks, no store reads, no HTTP) and simply renders whatever name it is
 * given — it does not know or care that every row happens to share one.
 *
 * The Switch — verified against `apps/backend/.../api/routers/sources.py`:
 * exactly 5 routes exist (create, upload, list, formats, delete); none
 * toggle or resync anything. Rendered ALWAYS disabled/unchecked — see
 * `SyncToggle` below — never wired to an `onClick` that would look live.
 *
 * Renders as a `<tr>`/`<td>` set (no `<table>` wrapper — ledger C.1's
 * `SourcesTable` molecule supplies it via `components/ui/table`); tests wrap
 * it in a minimal `<table><tbody>`.
 *
 * PURE: no hooks, no store reads, no HTTP calls — mirrors SourceList.tsx's
 * own documented contract. A pure component with an optional callback prop
 * (below) still satisfies that contract exactly the way `SourceList`'s own
 * `SourceRow` already does with `onRequestDelete`.
 *
 * ANTI-REGRESSION (ledger C.1): the `/sources` page can delete a source
 * (RBAC-gated, `SourcesPanel`/`SourceList`'s established `onRequestDelete`
 * contract) but the Figma frame's row has NO delete affordance at all —
 * exactly 5 cells. Migrating to this component verbatim would silently drop a
 * real, shipped capability. Fixed the SAME way `SourceList`'s `SourceRow`
 * already does it: `onRequestDelete` is ADDITIVE and optional (default
 * `undefined`, so the 7-cell base row above is UNCHANGED). When supplied, an
 * 8th `<td>` renders a delete button — ABSENT (not disabled) when omitted,
 * mirroring `SourcesPanel`'s own "delete control is asymmetric with create,
 * absent for every role without the DELETE tier" decision.
 */

import { Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { getStatusConfig } from "@/components/molecules/SourceList";
import { SOURCE_TYPE_LABELS } from "@/components/atoms/SourceTypeSelector";
import { NO_FORMAT_LABEL } from "@/lib/sourcesFilter";
import { cn } from "@/lib/utils";
import type { SourceSummary } from "@/types/api";

// ---------------------------------------------------------------------------
// SyncToggle — the "Sincronización" column's Switch, always disabled
// ---------------------------------------------------------------------------

interface SyncToggleProps {
  sourceName: string;
}

/**
 * SyncToggle — always disabled/unchecked. There is no sync/resync endpoint
 * anywhere in the backend (verified above), so there is no real value this
 * control could read or write. A disabled control must also LOOK and BEHAVE
 * disabled: native `disabled` blocks every activation path (pointer, Enter/
 * Space, and screen-reader "activate" commands), not just a dimmed style
 * sitting on top of a handler that still fires.
 */
function SyncToggle({ sourceName }: SyncToggleProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked="false"
      aria-label={`Sincronización automática de "${sourceName}" (no disponible)`}
      disabled
      data-testid="sync-toggle"
      className="relative inline-flex h-8 w-[52px] shrink-0 items-center rounded-full border-2 border-input bg-muted px-1.5 disabled:cursor-not-allowed"
    >
      <span className="block size-3.5 rounded-full bg-input" />
    </button>
  );
}

// ---------------------------------------------------------------------------
// SourceTableRow — exported pure molecule
// ---------------------------------------------------------------------------

export interface SourceTableRowProps {
  source: SourceSummary;
  /**
   * The display name of the ONE project this source belongs to. See the
   * module docstring's "Proyecto" note — this is a plain prop, not a hook
   * read, so the component stays pure and testable without mocking
   * `useCollections`/the collection store.
   */
  collectionName: string;
  /**
   * Optional. When supplied, renders an 8th "Acciones" `<td>` with a delete
   * button that calls this with the row's `source.id` — mirrors
   * `SourceList`'s own `onRequestDelete` contract exactly. Omit it to keep
   * the 7-cell base rendering (every existing caller/test that omits this
   * prop is unaffected). See the module docstring's "ANTI-REGRESSION" note.
   */
  onRequestDelete?: (sourceId: string) => void;
}

/**
 * SourceTableRow — pure molecule. Renders one row of the "Gestión de fuentes"
 * table. See module docstring for the normalized column mapping and the
 * Switch's always-disabled contract.
 */
export function SourceTableRow({ source, collectionName, onRequestDelete }: SourceTableRowProps) {
  const statusConfig = getStatusConfig(source.status);
  const chunkDisplay = source.chunk_count > 0 ? String(source.chunk_count) : "—";

  return (
    <tr data-testid="source-table-row" data-source-id={source.id}>
      {/* Documento */}
      <td className="border-b border-muted p-4 align-top text-sm text-foreground [word-break:break-word]">
        {source.name}
      </td>

      {/* Formato — product addition, NOT a Figma column (see module
          docstring's DEVIATION note). `format_label == null` covers both
          `null` (a connector source with no content_type) and `undefined`
          (an omitted key) identically — both get the SAME explained empty
          state, never a blank cell or the literal "undefined". */}
      <td
        className="whitespace-nowrap border-b border-muted p-4 align-top text-sm text-muted-foreground"
        data-testid="format-cell"
        title={
          source.format_label == null
            ? "Esta fuente no tiene un formato de archivo registrado."
            : undefined
        }
      >
        {source.format_label ?? NO_FORMAT_LABEL}
      </td>

      {/* Proyecto — see module docstring: BLOCKED beyond "the one project
          every row of a per-project response belongs to". */}
      <td
        className="w-[300px] whitespace-nowrap border-b border-muted p-4 align-top text-center text-sm text-foreground"
        title={collectionName}
      >
        {collectionName}
      </td>

      {/* Fragmentos */}
      <td
        className="w-[150px] whitespace-nowrap border-b border-muted p-4 align-top text-center text-sm tabular-nums text-foreground"
        data-testid="chunk-count"
      >
        {chunkDisplay}
      </td>

      {/* Tipo — ONE chip: the source type. Split out of the old two-chip
          "Sincronización" cell (see module docstring). */}
      <td
        className="w-[150px] border-b border-muted px-4 py-[18px] align-middle"
        data-testid="tipo-cell"
      >
        <div className="flex h-8 items-center justify-center">
          <Badge
            variant="secondary"
            className="rounded-full border-transparent px-3 py-1.5 text-sm font-medium"
            data-testid={`type-badge-${source.type}`}
          >
            {SOURCE_TYPE_LABELS[source.type]}
          </Badge>
        </div>
      </td>

      {/* Estado — ONE chip: the ingestion status. This is the field the
          status filter has always filtered; now the header names it. */}
      <td
        className="w-[150px] border-b border-muted px-4 py-[18px] align-middle"
        data-testid="estado-cell"
      >
        <div className="flex h-8 items-center justify-center">
          <Badge
            variant="outline"
            className={cn(
              "rounded-full border-transparent px-3 py-1.5 text-sm font-medium",
              statusConfig.classes
            )}
            data-testid={`status-badge-${source.status}`}
          >
            {statusConfig.label}
          </Badge>
        </div>
      </td>

      {/* Sincronización — the Switch, which IS "whether sync is active", so
          this header is now true. Still ALWAYS disabled: renaming a header
          adds no backend field or endpoint (see module docstring). */}
      <td
        className="w-[150px] border-b border-muted px-4 py-[18px] align-middle"
        data-testid="sincronizacion-cell"
      >
        <div className="flex items-center justify-center">
          <SyncToggle sourceName={source.name} />
        </div>
      </td>

      {/* Acciones — NOT a Figma column (see module docstring's
          ANTI-REGRESSION note). Renders ONLY when the caller supplies
          onRequestDelete; absent otherwise, keeping the 7-cell base row
          exactly as documented above. */}
      {onRequestDelete && (
        <td className="w-[72px] border-b border-muted px-4 py-[18px] align-middle">
          <div className="flex items-center justify-center">
            <button
              type="button"
              aria-label={`Eliminar ${source.name}`}
              onClick={() => onRequestDelete(source.id)}
              className="rounded-md p-1.5 text-muted-foreground hover:bg-danger/10 hover:text-danger focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <Trash2 className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </td>
      )}
    </tr>
  );
}
