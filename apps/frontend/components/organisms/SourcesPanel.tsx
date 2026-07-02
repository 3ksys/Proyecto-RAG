/**
 * SourcesPanel.tsx — Organism component (uses useSources hook).
 *
 * Tasks: T2-11 (implementation for T2-10 RED tests), T2-13 (Skeleton polish)
 * Spec: R-DP-01 through R-DP-06
 *
 * Renders the read-only Documents panel for the /sources page.
 * Four states:
 *   - no projectId       → "Seleccioná un proyecto" prompt (R-DP-04) — does NOT call API
 *   - loading            → Skeleton rows (R-DP-05) [T2-13: shadcn Skeleton]
 *   - error              → "Error al cargar las fuentes" (R-DP-06)
 *   - empty []           → "No hay fuentes ingresadas aún" (R-DP-03)
 *   - data               → <SourceList /> (R-DP-01)
 *
 * ORGANISM: reads useSources hook. SourceList sub-component is a pure molecule.
 * NO delete/edit/re-ingest controls — read-only.
 */

"use client";

import { useSources } from "@/lib/api/useSources";
import { SourceList } from "@/components/molecules/SourceList";
import { Skeleton } from "@/components/ui/skeleton";

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

interface SourcesPanelProps {
  projectId: string | null | undefined;
}

// ---------------------------------------------------------------------------
// SourcesPanel
// ---------------------------------------------------------------------------

/**
 * SourcesPanel — organism.
 * Fetches sources for the active project and renders the appropriate state.
 */
export function SourcesPanel({ projectId }: SourcesPanelProps) {
  const { data, isLoading, isError, isSuccess } = useSources(projectId);

  // R-DP-04 — no project selected
  if (!projectId) {
    return (
      <div className="flex items-center justify-center rounded-lg border border-dashed border-border py-12 text-sm text-muted-foreground">
        Seleccioná un proyecto para ver sus fuentes.
      </div>
    );
  }

  // R-DP-05 — loading state (T2-13: shadcn Skeleton rows)
  if (isLoading) {
    return (
      <div
        data-testid="sources-loading"
        className="space-y-3 rounded-lg border border-border p-4"
      >
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-3/4" />
      </div>
    );
  }

  // R-DP-06 — error state
  if (isError) {
    return (
      <div
        data-testid="sources-error"
        className="flex items-center justify-center rounded-lg border border-danger/30 bg-danger/5 py-8 text-sm text-danger"
      >
        Error al cargar las fuentes. Intentá de nuevo más tarde.
      </div>
    );
  }

  // R-DP-03 — empty state (success but no sources)
  if (isSuccess && data !== undefined && data.length === 0) {
    return (
      <div
        data-testid="sources-empty"
        className="flex items-center justify-center rounded-lg border border-dashed border-border py-12 text-sm text-muted-foreground"
      >
        No hay fuentes ingresadas aún para este proyecto.
      </div>
    );
  }

  // R-DP-01 — render source list
  return (
    <div data-testid="sources-list-container">
      <SourceList sources={data ?? []} />
    </div>
  );
}
