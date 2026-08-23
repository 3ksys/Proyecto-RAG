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
 * Renders as a `<tr>`/`<td>` set (no `<table>` wrapper — that belongs to the
 * future C.1 page); tests wrap it in a minimal `<table><tbody>`.
 *
 * PURE: no hooks, no store reads, no HTTP calls — mirrors SourceList.tsx's
 * own documented contract.
 */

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
}

/**
 * SourceTableRow — pure molecule. Renders one Figma-table row for the
 * future "Gestión de fuentes" page (ledger C.1). See module docstring for
 * the verified column mapping and the Switch's always-disabled contract.
 */
export function SourceTableRow({ source, projectName }: SourceTableRowProps) {
  const statusConfig = getStatusConfig(source.status);
  const chunkDisplay = source.chunk_count > 0 ? String(source.chunk_count) : "—";

  return (
    <tr data-testid="source-table-row" data-source-id={source.id}>
      {/* Documento */}
      <td className="border-b border-muted p-4 align-top text-sm text-foreground [word-break:break-word]">
        {source.name}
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
    </tr>
  );
}
