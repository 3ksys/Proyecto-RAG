/**
 * SourceTableRow.tsx — Pure presentation molecule.
 *
 * Figma migration ledger C.2 ("fuentes - row", frame 939:22683, file
 * 7325bmdNoMfqj4s4vtkvyV) — see openspec/metrics/figma-migration-ledger.json.
 * Renders ONE row of the future "Gestión de fuentes" data table (ledger C.1,
 * NOT part of this sub-batch — this component has no page consumer yet and
 * is built standalone, per the C-i/C-ii split the orchestrator chose for
 * this batch).
 *
 * DELIBERATELY DISTINCT from the existing (private) `SourceRow` inside
 * `SourceList.tsx`: that one renders the CURRENT working `/sources` page's
 * flex-list-item layout (name + 2 badges + chunk count + delete button) and
 * MUST NOT be touched by this batch (8 pinned tests depend on it). This
 * component renders the Figma table's 5-COLUMN layout instead. The two will
 * likely converge when ledger C.1 replaces the current page — that
 * consolidation is out of scope here.
 *
 * COLUMN MAPPING — verified against the actual Figma-generated markup, not
 * assumed from the header labels alone. The generated header row
 * ("Question header", node 939:22431) and the row's own cells align by
 * POSITION + WIDTH like this:
 *
 *   Header cell         Row cell content                          Backend source
 *   ------------------  ----------------------------------------  --------------------------
 *   Documento (flex-1)  source name                               SourceSummary.name
 *   Proyecto  (w-300)   the ONE project this source lives in      caller-supplied (see below)
 *   Fragmentos(w-150)   chunk_count, "—" when 0                    SourceSummary.chunk_count
 *   Sincronización(w-250) TWO chips: source type + ingestion status SourceSummary.type + .status
 *   Estado    (w-150)   a Switch control                          NOTHING (no backend field)
 *
 * The "Estado" header therefore does NOT label a status chip — the row's
 * ingestion-status chip ("Completado"/"Fallido"/...) is packed into the
 * "Sincronización" cell ALONGSIDE the type chip, and "Estado" instead labels
 * the per-row Switch. This directly contradicts a plausible reading of the
 * header names in isolation (Estado → status); it is called out explicitly
 * here because it is easy to get backwards, and getting it backwards would
 * put the Switch under the wrong header and drop the status chip's home.
 *
 * DEVIATION FROM THE FIGMA DESIGN — "Formato" column (product addition):
 * the Figma frame for this page ("Gestion de fuentes - page", frame
 * 932:22366, openspec/metrics/figma-migration-ledger.json batch C) has
 * EXACTLY the 5 columns verified above and no format column at all. The
 * user explicitly asked for a 6th column, requested during the dev smoke
 * test, showing the ingested file's format (docx/pdf/json/csv/etc.) — this
 * is a real product need beyond the design, not a design-fidelity gap, so
 * it is recorded here as a deliberate deviation rather than silently
 * matched to the frame. Placed right after "Documento" (position 2 of 6,
 * before "Proyecto") because the format describes the document itself.
 * Backed by `SourceSummary.format_label` (already labelled by the backend —
 * see `types/api.ts`'s docstring for why labelling happens there, not
 * here). A `null` `format_label` (a connector-ingested source has no
 * `content_type` at all) renders an explicit "Sin formato" with an
 * explanatory `title`, never a blank cell or the literal "undefined".
 *
 * "Proyecto" — BLOCKED the same way as `CreateSourceModal`'s "Proyecto/s"
 * field (see that file): `GET /projects/{project_id}/sources` is scoped to
 * ONE project by path and `SourceSummary` carries no project field at all,
 * so there is no per-row project to read. The caller supplies `projectName`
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
 * ANTI-REGRESSION (ledger C.1): the working `/sources` page can delete a
 * source (RBAC-gated, `SourcesPanel`/`SourceList`'s established
 * `onRequestDelete` contract) but the Figma frame's row has NO delete
 * affordance at all — verified above, exactly 5 cells. Migrating to this
 * component verbatim would silently drop a real, shipped capability. Fixed
 * the SAME way `SourceList`'s `SourceRow` already does it: `onRequestDelete`
 * is ADDITIVE and optional (default `undefined`, every existing render and
 * the 5-cell contract above are UNCHANGED). When supplied, a 6th `<td>`
 * renders a delete button — ABSENT (not disabled) when omitted, mirroring
 * `SourcesPanel`'s own "delete control is asymmetric with create, absent
 * for every role without the DELETE tier" decision.
 */

import { Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { getStatusConfig } from "@/components/molecules/SourceList";
import { SOURCE_TYPE_LABELS } from "@/components/atoms/SourceTypeSelector";
import { cn } from "@/lib/utils";
import type { SourceSummary } from "@/types/api";

// ---------------------------------------------------------------------------
// SyncToggle — the "Estado" column's Switch, always disabled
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
   * `useProjects`/the project store.
   */
  projectName: string;
  /**
   * Optional. When supplied, renders a 6th "Acciones" `<td>` with a delete
   * button that calls this with the row's `source.id` — mirrors
   * `SourceList`'s own `onRequestDelete` contract exactly. Omit it to keep
   * the EXACT 5-cell Figma-verified rendering (every existing caller/test
   * that omits this prop is unaffected). See the module docstring's
   * "ANTI-REGRESSION" note.
   */
  onRequestDelete?: (sourceId: string) => void;
}

/**
 * SourceTableRow — pure molecule. Renders one Figma-table row for the
 * future "Gestión de fuentes" page (ledger C.1). See module docstring for
 * the verified column mapping and the Switch's always-disabled contract.
 */
export function SourceTableRow({ source, projectName, onRequestDelete }: SourceTableRowProps) {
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
        {source.format_label ?? "Sin formato"}
      </td>

      {/* Proyecto — see module docstring: BLOCKED beyond "the one project
          every row of a per-project response belongs to". */}
      <td
        className="w-[300px] whitespace-nowrap border-b border-muted p-4 align-top text-center text-sm text-foreground"
        title={projectName}
      >
        {projectName}
      </td>

      {/* Fragmentos */}
      <td
        className="w-[150px] whitespace-nowrap border-b border-muted p-4 align-top text-center text-sm tabular-nums text-foreground"
        data-testid="chunk-count"
      >
        {chunkDisplay}
      </td>

      {/* Sincronización — type chip + ingestion-status chip, see module
          docstring's column-mapping note for why BOTH live here. */}
      <td className="w-[250px] border-b border-muted px-4 py-[18px] align-middle">
        <div className="flex h-8 flex-wrap items-center gap-2.5">
          <Badge
            variant="secondary"
            className="rounded-full border-transparent px-3 py-1.5 text-sm font-medium"
            data-testid={`type-badge-${source.type}`}
          >
            {SOURCE_TYPE_LABELS[source.type]}
          </Badge>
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

      {/* Estado — the Switch. See module docstring: NOT the ingestion
          status, and always disabled (no backend field or endpoint backs
          it). */}
      <td className="w-[150px] border-b border-muted px-4 py-[18px] align-middle">
        <div className="flex items-center justify-center">
          <SyncToggle sourceName={source.name} />
        </div>
      </td>

      {/* Acciones — NOT a Figma column (see module docstring's
          ANTI-REGRESSION note). Renders ONLY when the caller supplies
          onRequestDelete; absent otherwise, keeping the Figma-verified
          5-cell row exactly as documented above. */}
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
