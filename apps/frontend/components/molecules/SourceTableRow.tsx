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
 *   Sincronización(w-150) read-only sync state indicator     SourceSummary.sync_status
 *   Acciones   (w-104)    retry + delete buttons, role-gated  — (optional props, see below)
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
 * filtered) and "Sincronización" labels the sync state.
 *
 * AND THE SECOND HALF OF THAT FIX LANDED IN drive-shared-drive-sync. Until
 * that cycle "Sincronización" labelled a Switch that was ALWAYS disabled,
 * because no backend field existed for it to read or write. There is one now
 * (`SourceSummary.sync_status`, a closed set of seven values), so the cell
 * renders the STATE instead of a dead control — see `SyncIndicator` below for
 * why it is read-only rather than a live toggle.
 *
 * DEVIATION FROM THE FIGMA DESIGN — now LARGER and DELIBERATE. The Figma
 * frame for this page ("Gestion de fuentes - page", frame 932:22366,
 * openspec/metrics/figma-migration-ledger.json batch C) has EXACTLY 5
 * columns. This row renders 7 (8 with "Acciones", which since
 * reintentar-fuentes-fallidas holds the retry AND the delete control). Two
 * independent, both intentional, additions:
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
 * "Colección" — `GET /collections/{collection_id}/sources` is scoped to ONE
 * collection by path and `SourceSummary` carries no collection field at all.
 * The caller supplies `collectionName`: since selector-multiple-de-colecciones
 * `SourcesTable` passes each row's OWN client-side label
 * (`CollectionSourceSummary.collection_name`, `lib/collectionSources.ts`),
 * because `/sources` unions several collections. This component stays PURE (no
 * hooks, no store reads, no HTTP) and simply renders whatever name it is given.
 *
 * NO SYNC/RESYNC ROUTE EXISTS, and that is still true after
 * drive-shared-drive-sync: the engine runs on a cron and the cycle added no
 * manual trigger endpoint (pinned by
 * `test_openapi_exposes_no_manual_sync_trigger_endpoint`). But that is no
 * longer WHY this cell is not actionable — see `SyncIndicator`.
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
 * FAILED ROW (resiliencia-throttling-embeddings, spec
 * `fila-fallida-de-la-tabla-expone-motivo-y-codigo`): the «Fallido» chip is the
 * trigger of a popover that shows the failure reason and the correlation id.
 * The popover (and its open/closed state) lives in `FailureReasonDisclosure`, a
 * child mounted ONLY for `status === "failed"`, so this row stays hook-free and
 * every other row renders exactly as before. Still no new column: the trigger
 * lives in the Estado cell (`tabla-de-fuentes-una-columna-un-hecho`), and the
 * panel floats through a portal instead of stretching the row.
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
 *
 * RETRY (reintentar-fuentes-fallidas, spec
 * `fila-fallida-reintentable-ofrece-reintentar`): a SIBLING optional prop,
 * `onRequestRetry`, plus `isRetrying`. The "Acciones" cell renders when EITHER
 * callback is supplied (the header grows the column for the whole table), and
 * the retry icon button renders inside it ONLY for a `failed` row whose
 * `failure_code` is in `RETRYABLE_FAILURE_CODES` (`SourceList.tsx`, the one
 * frontend copy of the backend allowlist). Its accessible name is
 * `Reintentar {document}` — never a bare `Reintentar`, which already names the
 * panel's collection-reload button. The mutation and the per-row pending state
 * live in `SourcesPanel` (`useRetrySource`); this row only renders `isRetrying`,
 * so it stays hook-free.
 */

import { Loader2, RotateCcw, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { getStatusConfig, isRetryableFailure } from "@/components/molecules/SourceList";
import { FailureReasonDisclosure } from "@/components/molecules/FailureReasonDisclosure";
import { SOURCE_TYPE_LABELS } from "@/components/atoms/SourceTypeSelector";
import { NO_FORMAT_LABEL } from "@/lib/sourcesFilter";
import { syncStatusLabel } from "@/lib/syncStatus";
import { cn } from "@/lib/utils";
import type { SourceSummary, SyncStatus } from "@/types/api";

// ---------------------------------------------------------------------------
// SyncIndicator — the "Sincronización" column, READ-ONLY
// ---------------------------------------------------------------------------

interface SyncIndicatorProps {
  status: SyncStatus | undefined;
}

/**
 * SyncIndicator — shows the state, offers no way to change it.
 *
 * REPLACED the always-disabled `SyncToggle` (drive-shared-drive-sync 3.9).
 * The old control's stated reason was that no backend field existed; one
 * exists now, and the control STILL must not be actionable — for a different
 * and more durable reason:
 *
 *   THE UNIT OF SYNCHRONISATION IS THE LINKED FOLDER, NOT THE DOCUMENT.
 *
 * A per-row control would imply a per-document opt-out that no requirement
 * asks for, and any real "sincronizar ahora" belongs at folder level, on the
 * Area screen. So this renders no `switch`, no `button` and no `checkbox` at
 * all: a DISABLED control still advertises a capability, while plain text
 * advertises nothing.
 *
 * THE VALUE COMES FROM THE SERVER, and the component being pure is what makes
 * that enforceable — it has no way to read a mutation callback even by
 * accident. That matters here specifically: TanStack's hook-level `onSuccess`
 * SURVIVES UNMOUNT (a measured CRITICAL in this repo) and the sync is
 * deferred, so the row that was showing when the job was queued is very often
 * not the row that is showing when it resolves. Refresh comes from query
 * invalidation or polling — never from navigating to the same URL either: a
 * `<Link>` to the current route produces no state change at all.
 *
 * An ABSENT value renders "Sin estado de sincronización" and deliberately not
 * "No sincronizada" — see `lib/syncStatus.ts`.
 */
function SyncIndicator({ status }: SyncIndicatorProps) {
  return (
    <span
      data-testid="sync-indicator"
      data-sync-status={status ?? "unknown"}
      className="inline-flex items-center rounded-full bg-muted px-3 py-1.5 text-sm font-medium text-muted-foreground"
    >
      {syncStatusLabel(status)}
    </span>
  );
}

// ---------------------------------------------------------------------------
// SourceTableRow — exported pure molecule
// ---------------------------------------------------------------------------

export interface SourceTableRowProps {
  source: SourceSummary;
  /**
   * The display name of the collection this source belongs to. See the
   * module docstring's "Colección" note — this is a plain prop, not a hook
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
  /**
   * Optional (reintentar-fuentes-fallidas). When supplied, a `failed` row with a
   * retryable `failure_code` gets a «Reintentar» icon button in "Acciones" that
   * calls this with the row's `source.id`. Supplying it alone is enough to
   * render the "Acciones" cell (see the module docstring's RETRY note).
   */
  onRequestRetry?: (sourceId: string) => void;
  /**
   * Whether a retry of THIS row is in flight. Owned by the caller (derived from
   * TanStack's mutation state in `SourcesPanel`), so the row stays hook-free.
   * While true the retry button is disabled and shows a spinner.
   */
  isRetrying?: boolean;
}

/**
 * SourceTableRow — pure molecule. Renders one row of the "Gestión de fuentes"
 * table. See module docstring for the normalized column mapping, and
 * `SyncIndicator` for why the sync cell shows state without offering control.
 */
export function SourceTableRow({
  source,
  collectionName,
  onRequestDelete,
  onRequestRetry,
  isRetrying = false,
}: SourceTableRowProps) {
  const statusConfig = getStatusConfig(source.status);
  const showActions = onRequestDelete !== undefined || onRequestRetry !== undefined;
  const showRetry = onRequestRetry !== undefined && isRetryableFailure(source);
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
          status filter has always filtered; now the header names it. On a
          FAILED row the chip opens a popover with the reason and the
          correlation id (see `FailureReasonDisclosure`); on every other row it
          stays a plain, non-interactive chip. */}
      <td
        className="w-[150px] border-b border-muted px-4 py-[18px] align-middle"
        data-testid="estado-cell"
      >
        {source.status === "failed" ? (
          <FailureReasonDisclosure source={source} />
        ) : (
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
        )}
      </td>

      {/* Sincronización — the sync state, read-only. The header finally names
          a real backend field, and the cell offers nothing that could change
          it: the unit of sync is the folder, not the document. */}
      <td
        className="w-[150px] border-b border-muted px-4 py-[18px] align-middle"
        data-testid="sincronizacion-cell"
      >
        <div className="flex items-center justify-center">
          <SyncIndicator status={source.sync_status} />
        </div>
      </td>

      {/* Acciones — NOT a Figma column (see module docstring's
          ANTI-REGRESSION and RETRY notes). Renders ONLY when the caller
          supplies onRequestDelete or onRequestRetry; absent otherwise, keeping
          the 7-cell base row exactly as documented above. Both controls share
          one non-wrapping line, so the row never grows. */}
      {showActions && (
        <td className="w-[104px] border-b border-muted px-4 py-[18px] align-middle">
          <div className="flex flex-nowrap items-center justify-center gap-1">
            {showRetry && (
              <button
                type="button"
                aria-label={`Reintentar ${source.name}`}
                title="Reintentar"
                aria-busy={isRetrying}
                disabled={isRetrying}
                onClick={() => onRequestRetry?.(source.id)}
                className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isRetrying ? (
                  <Loader2
                    className="h-4 w-4 animate-spin"
                    aria-hidden="true"
                    data-testid="retry-spinner"
                  />
                ) : (
                  <RotateCcw className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
            )}
            {onRequestDelete && (
              <button
                type="button"
                aria-label={`Eliminar ${source.name}`}
                onClick={() => onRequestDelete(source.id)}
                className="rounded-md p-1.5 text-muted-foreground hover:bg-danger/10 hover:text-danger focus:outline-none focus:ring-2 focus:ring-ring"
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
              </button>
            )}
          </div>
        </td>
      )}
    </tr>
  );
}
