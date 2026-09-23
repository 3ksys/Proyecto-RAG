/**
 * SourcesPanel.tsx — Organism component (uses useSources hook).
 *
 * Tasks: T2-11 (implementation for T2-10 RED tests), T2-13 (Skeleton polish);
 * Phase 19 (web-source-upload-and-delete) adds the delete flow.
 * Spec: R-DP-01 through R-DP-06, delete-affordance-gated-by-delete-tier
 *
 * Renders the Documents panel for the /sources page.
 * Four fetch states:
 *   - no collectionId    → "Seleccioná una colección" prompt (R-DP-04) — does NOT call API
 *   - loading            → Skeleton rows (R-DP-05) [T2-13: shadcn Skeleton]
 *   - error              → "Error al cargar las fuentes" (R-DP-06)
 *   - empty []           → "No hay fuentes ingresadas aún" (R-DP-03)
 *   - data               → <SourceList /> (R-DP-01)
 *
 * Delete affordance (web-source-upload-and-delete, MF-10): gated by
 * `useIsAdminSubject()` — el borrado exige el sujeto Admin (hueco declarado de
 * PR2b); ver `RbacService.authorize_admin_subject`.
 * The control is ABSENT (not disabled) for every role without the DELETE
 * tier (org_admin/project_manager only) — create and delete are
 * intentionally asymmetric (an analyst can create a source they cannot
 * remove). On a delete error the dialog stays OPEN; the list query is
 * invalidated ONLY on a timeout (design.md D5 — sources-debt-paydown — the
 * outcome is genuinely unknown, so a targeted refetch tells the truth either
 * way) and left untouched for any other failure (design.md D13/CF-2) — a 409
 * means a concurrent ingest holds the row lock and is retryable. (R2-003/
 * R2-004 review correction: this used to claim the list is NEVER
 * invalidated on error, which went stale the moment the timeout
 * invalidation was added to useDeleteSource.)
 *
 * ORGANISM: reads useSources/useDeleteSource/useIsAdminSubject. SourceList and
 * DeleteConfirmDialog stay pure molecules.
 */

"use client";

import { useState } from "react";
import { useSources } from "@/lib/api/useSources";
import { useDeleteSource } from "@/lib/api/useDeleteSource";
import { useIsAdminSubject } from "@/lib/auth/useCan";
import { SourceList } from "@/components/molecules/SourceList";
import { DeleteConfirmDialog } from "@/components/molecules/DeleteConfirmDialog";
import { Skeleton } from "@/components/ui/skeleton";
import type { SourceSummary } from "@/types/api";

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

interface SourcesPanelProps {
  collectionId: string | null | undefined;
  /**
   * Overrides the default `<SourceList>` rendering with caller-supplied
   * markup for the SAME sources + delete-permission wiring this organism
   * already owns (fetch, RBAC gate, delete mutation, confirmation dialog).
   * Additive/optional — default `undefined` renders `<SourceList>` exactly
   * as before, so every existing caller/test is unaffected.
   *
   * Used by the Figma "Gestion de fuentes" table page (ledger C.1,
   * openspec/metrics/figma-migration-ledger.json batch C) to swap the
   * flat-list presentation for the Figma table (`SourcesTableSection`)
   * WITHOUT duplicating this organism's already-hardened fetch/RBAC/delete
   * state machine (see the handlers below — RISK-001, READABILITY-005,
   * design.md D13 all live here and stay exactly as they are). Mirrors the
   * SAME additive-render-prop idiom `CreateSourceForm.tsx`'s
   * `renderActions` already established.
   */
  renderList?: (props: {
    sources: SourceSummary[];
    onRequestDelete?: (sourceId: string) => void;
  }) => React.ReactNode;
}

// ---------------------------------------------------------------------------
// SourcesPanel
// ---------------------------------------------------------------------------

/**
 * SourcesPanel — organism.
 * Fetches sources for the active project and renders the appropriate state.
 */
export function SourcesPanel({ collectionId, renderList }: SourcesPanelProps) {
  const { data, isLoading, isError, isSuccess } = useSources(collectionId);
  // PR2b: el borrado de una fuente ajena no lo cubre NINGUNO de los 11
  // `permission_key` del requerimiento, asi que el backend lo gatea con
  // `require_admin_subject()` — el hueco declarado y reversible. El gate del
  // frontend espeja eso: sujeto Admin, no un permiso que no existe.
  const canDelete = useIsAdminSubject();
  const deleteMutation = useDeleteSource();

  // RISK-001 + READABILITY-005: SNAPSHOT {id, name} when the dialog opens
  // instead of re-deriving the name from live query data on every render.
  // Deriving it live (`data?.find(...)`) degrades to `¿Eliminar ""?` the
  // moment the row leaves `data` while the dialog is deliberately held open
  // after an error (design.md D13) — losing the naming guarantee
  // DeleteConfirmDialog documents as mandatory exactly when it matters most.
  const [pendingDelete, setPendingDelete] = useState<{ id: string; name: string } | null>(
    null
  );

  // Read `.status`/`.timeout` without importing lib/api/client.ts's ApiError
  // / ApiTimeoutError classes directly — components MUST NOT import that
  // module, INCLUDING type-only imports. The boundary check
  // (tests/unit/ChatPanel.test.tsx and useQueryKnowledge.test.ts) is a
  // regex — `/^import\s+.*from\s+['"][@./]*lib\/api\/client['"]/m` — that
  // matches ANY import line from this path, `import type { X } from "..."`
  // included. Do NOT "clean up" these casts into real type imports; it would
  // fail that check. The shape is the same either way (design.md D3).
  const deleteErrorStatus = deleteMutation.isError
    ? (deleteMutation.error as { status?: number } | null)?.status ?? null
    : null;
  const deleteTimedOut =
    (deleteMutation.error as { timeout?: boolean } | null)?.timeout === true;

  function handleRequestDelete(sourceId: string) {
    deleteMutation.reset();
    const source = data?.find((s) => s.id === sourceId);
    setPendingDelete({ id: sourceId, name: source?.name ?? "" });
  }

  function handleDialogOpenChange(open: boolean) {
    if (!open) {
      setPendingDelete(null);
      deleteMutation.reset();
    }
  }

  function handleConfirmDelete() {
    if (!pendingDelete || !collectionId) return;
    deleteMutation.mutate(
      { collection_id: collectionId, source_id: pendingDelete.id },
      {
        onSuccess: () => {
          setPendingDelete(null);
        },
        // onError: deliberately do nothing here — the dialog stays open and
        // the error is surfaced via deleteErrorStatus/hasError (design.md D13).
      }
    );
  }

  // R-DP-04 — no collection selected
  if (!collectionId) {
    return (
      <div className="flex items-center justify-center rounded-lg border border-dashed border-border py-12 text-sm text-muted-foreground">
        Seleccioná una colección para ver sus fuentes.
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
        No hay fuentes ingresadas aún para esta colección.
      </div>
    );
  }

  // R-DP-01 — render source list
  const onRequestDelete = canDelete ? handleRequestDelete : undefined;
  return (
    <div data-testid="sources-list-container">
      {renderList ? (
        renderList({ sources: data ?? [], onRequestDelete })
      ) : (
        <SourceList sources={data ?? []} onRequestDelete={onRequestDelete} />
      )}
      <DeleteConfirmDialog
        open={pendingDelete !== null}
        sourceName={pendingDelete?.name ?? ""}
        onConfirm={handleConfirmDelete}
        onOpenChange={handleDialogOpenChange}
        isPending={deleteMutation.isPending}
        hasError={deleteMutation.isError}
        errorStatus={deleteErrorStatus}
        isTimeout={deleteTimedOut}
      />
    </div>
  );
}
