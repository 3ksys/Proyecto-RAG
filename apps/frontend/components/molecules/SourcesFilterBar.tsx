/**
 * SourcesFilterBar.tsx — Pure presentation molecule.
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page",
 * openspec/metrics/figma-migration-ledger.json batch C). The left-hand
 * filter group (search + Proyecto + Estado) plus the "Nueva fuente" button,
 * mirroring the Figma row (node `1882:20425`, `justify-between`).
 *
 * CORRECTION to the original briefing, verified directly against the design
 * context dump (not re-guessed): there is NO standalone "Todos" filter chip.
 * The frame has exactly 2 dropdown "Text field" controls — "Proyecto"
 * (node 939:22932) and "Estado" (node 939:22948) — each independently
 * showing "Todos" as ITS OWN current value (i.e. "no filter" for that one
 * dimension), plus a THIRD control the briefing never mentioned: a
 * "Buscar por nombre" search box (node 939:22428, leading icon, a
 * `Placeholder text container` at `opacity-50` — placeholder text, not a
 * floating label). Implemented here because it is real, visible design
 * content and, like the Estado filter, purely client-side over data already
 * fetched — omitting it would silently drop a rendered control.
 *
 * "Proyecto" dropdown: reuses `ProjectSelector` UNCHANGED (pure, already
 * tested, `ProjectSelector.test.tsx` is one of the 8 pinned files). Renders
 * it as a real, working PROJECT SWITCHER rather than a decorative disabled
 * field: `GET /projects/{project_id}/sources` is per-project by path, so
 * there is no cross-project list a "filter" could narrow — but switching
 * the active project is real, already-shipped capability (the OLD page's
 * own selector), and reusing it here is strictly more honest than a control
 * that looks like a filter but does nothing.
 *
 * "Estado" dropdown: a plain `<select>` (no equivalent primitive exists
 * yet) with "Todos" + the 5 real `SourceStatus` values, labelled via
 * `getStatusConfig` (SourceList.tsx's single source of truth for that
 * mapping — not duplicated a third time).
 *
 * "Nueva fuente" button: `bg-accent text-accent-foreground` — this repo
 * labels `--accent` as M3 "Secondary" and `--secondary` as M3 "Secondary
 * Container" (see app/globals.css's header); the Figma frame's button uses
 * the "Secondary"/"On Secondary" ROLE pair, which maps to `--accent`/
 * `--accent-foreground` here, NOT `--secondary` despite the token's name.
 *
 * PURE: no hooks, no store reads, no HTTP calls. `onProjectSelect` /
 * `onStatusFilterChange` / `onSearchChange` / `onNewSourceClick` are all
 * caller-supplied callbacks — this component owns no state.
 */

import { Plus, Search } from "lucide-react";
import { ProjectSelector } from "@/components/molecules/ProjectSelector";
import { getStatusConfig } from "@/components/molecules/SourceList";
import type { SourceStatus } from "@/types/api";

const ALL_STATUSES: SourceStatus[] = [
  "completed",
  "failed",
  "processing",
  "queued",
  "pending_transcription",
];

export interface SourcesFilterBarProps {
  searchValue: string;
  onSearchChange: (value: string) => void;
  statusFilter: SourceStatus | "all";
  onStatusFilterChange: (value: SourceStatus | "all") => void;
  projectIds: string[];
  activeProjectId: string | null;
  projectNames?: Record<string, string>;
  onProjectSelect: (id: string) => void;
  onNewSourceClick: () => void;
}

export function SourcesFilterBar({
  searchValue,
  onSearchChange,
  statusFilter,
  onStatusFilterChange,
  projectIds,
  activeProjectId,
  projectNames,
  onProjectSelect,
  onNewSourceClick,
}: SourcesFilterBarProps) {
  return (
    <div className="flex items-center justify-between gap-6">
      <div className="flex flex-wrap items-end gap-6">
        {/* Buscar por nombre — client-side name search, not in the original briefing
            (see module docstring's CORRECTION note). */}
        <div className="relative flex h-[50px] w-[280px] items-center">
          <Search
            className="pointer-events-none absolute left-3 size-5 text-muted-foreground"
            aria-hidden="true"
          />
          <input
            type="text"
            value={searchValue}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Buscar por nombre"
            aria-label="Buscar por nombre"
            className="h-full w-full rounded-md border border-input bg-background pl-10 pr-3 text-sm text-foreground focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring"
          />
        </div>

        {/* Proyecto — real project switcher, see module docstring. */}
        <div className="flex flex-col gap-1">
          <span className="text-xs text-muted-foreground">Proyecto</span>
          <ProjectSelector
            projectIds={projectIds}
            activeProjectId={activeProjectId}
            onSelect={onProjectSelect}
            projectNames={projectNames}
          />
        </div>

        {/* Estado — client-side status filter over the already-fetched list. */}
        <div className="flex flex-col gap-1">
          <label htmlFor="sources-filter-status" className="text-xs text-muted-foreground">
            Estado
          </label>
          <select
            id="sources-filter-status"
            aria-label="Estado"
            value={statusFilter}
            onChange={(e) =>
              onStatusFilterChange(
                e.target.value === "all" ? "all" : (e.target.value as SourceStatus)
              )
            }
            className="rounded-md border border-input bg-background px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          >
            <option value="all">Todos</option>
            {ALL_STATUSES.map((status) => (
              <option key={status} value={status}>
                {getStatusConfig(status).label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <button
        type="button"
        onClick={onNewSourceClick}
        className="flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-accent-foreground hover:bg-accent/90 focus:outline-none focus:ring-2 focus:ring-ring"
      >
        <Plus className="size-5" aria-hidden="true" />
        Nueva fuente
      </button>
    </div>
  );
}
