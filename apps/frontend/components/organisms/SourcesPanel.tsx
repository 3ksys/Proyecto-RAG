/**
 * SourcesPanel.tsx — Organism component (uses useSources hook).
 *
 * Tasks: T2-11 (implementation for T2-10 RED tests);
 * Phase 19 (web-source-upload-and-delete) adds the delete flow.
 * Spec: R-DP-01 through R-DP-06, delete-affordance-gated-by-delete-tier
 *
 * Renders the Documents panel for the /sources page.
 *
 * selector-multiple-de-colecciones: the panel receives the SELECTED collections and
 * fans out one query per collection (`useSourcesOfCollections`, same
 * `['sources', id]` key as `useSources`), then unions the answers client-side
 * (`lib/collectionSources.ts`). States:
 *   - `collections` undefined → nothing (`null`): the resolved set is still loading
 *   - empty selection         → "Seleccioná una colección" prompt (R-DP-04) — no request
 *   - nothing answered yet    → nothing (`null`) (R-DP-05)
 *   While loading the panel renders NOTHING — no skeleton, no spinner, no copy
 *   (fuentes-sin-skeleton, user decision). In particular NOT the empty-state copy
 *   nor the "Seleccioná" prompt: either would state something not yet known.
 *   - every collection failed → "Error al cargar las fuentes" (R-DP-06), NAMING them,
 *                               with "Reintentar"
 *   - otherwise               → the rows that arrived, plus an `alert` naming every
 *                               failed collection (with "Reintentar"); or the empty
 *                               message (R-DP-03) when nothing is left to wait for.
 *                               Collections still loading are NOT announced
 *                               (fuentes-carga-acotada, user decision 2026-10-08).
 * A failed collection is NEVER dropped in silence: a table missing one collection
 * reads exactly like a collection with no sources
 * (sources-management §union-de-fuentes-por-coleccion-con-fallo-parcial-visible).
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
 * The DELETE carries the collection OF THE ROW, snapshotted with its name when the
 * dialog opens (sources-management §borrado-con-la-coleccion-de-la-fila): with
 * several collections in the table there is no "page collection". `source_id`
 * identifies the row unambiguously across the union (`sources.id` is a global
 * `uuid PRIMARY KEY`).
 *
 * Retry affordance (reintentar-fuentes-fallidas, spec
 * `reintento-desde-el-panel-refresca-por-invalidacion`): the SAME gate as delete
 * (`useIsAdminSubject()`, the backend's `require_admin_subject()`) and
 * `useRetrySource`. The panel hands `onRequestRetry` and the per-row pending set
 * to `renderList` (the `/sources` table); the legacy `<SourceList>` default
 * offers no retry. Per-row pending comes from the mutation cache
 * (`useRetryingSourceIds`), never from the observer's `isPending`, so two rows
 * retried at once each show their own. The list refresh is the hook's own
 * `onSettled` invalidation — no per-call `mutate` callbacks, no polling, no
 * optimistic status. A failed retry shows in a panel alert of its own
 * (`sources-retry-error`, NOT `DeleteConfirmDialog`), naming the document of the
 * LAST retry requested, with distinct copy for 409, 503 and anything else.
 * What the user loses, accepted by the spec: the previous failure reason is
 * replaced once the row is requeued, and with the "Fallido" filter on, the
 * retried row leaves the view after the refetch — the filters are not changed
 * to keep it.
 *
 * ORGANISM: reads useSourcesOfCollections/useDeleteSource/useRetrySource/
 * useIsAdminSubject. SourceList and DeleteConfirmDialog stay pure molecules.
 */

"use client";

import { useState } from "react";
import { useSourcesOfCollections } from "@/lib/api/useSources";
import { useDeleteSource } from "@/lib/api/useDeleteSource";
import { useRetrySource, useRetryingSourceIds } from "@/lib/api/useRetrySource";
import { useIsAdminSubject } from "@/lib/auth/useCan";
import { SourceList } from "@/components/molecules/SourceList";
import { DeleteConfirmDialog } from "@/components/molecules/DeleteConfirmDialog";
import {
  unionCollectionSources,
  type CollectionRef,
  type CollectionSourceSummary,
} from "@/lib/collectionSources";

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

interface SourcesPanelProps {
  /**
   * The SELECTED collections, in the order of the resolved set. `undefined` while
   * that set is still loading (nothing rendered, not the "Seleccioná" prompt); `[]` for an
   * empty selection (the prompt, and no request).
   */
  collections: CollectionRef[] | undefined;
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
    sources: CollectionSourceSummary[];
    onRequestDelete?: (sourceId: string) => void;
    /** Admin subject only; `undefined` hides every row's retry control. */
    onRequestRetry?: (sourceId: string) => void;
    /** The ids whose retry is in flight right now (from the mutation cache). */
    retryingSourceIds?: ReadonlySet<string>;
  }) => React.ReactNode;
}

/**
 * The alert copy for a failed retry, by HTTP status. `status` is read
 * structurally (see the note on `deleteErrorStatus` below for why this file
 * never imports `ApiError`).
 */
function retryErrorMessageFor(sourceName: string, status: number | null): string {
  if (status === 409) {
    return `No se pudo reintentar «${sourceName}»: la fuente cambió de estado o su fallo no admite reintento.`;
  }
  if (status === 503) {
    return `No se pudo poner «${sourceName}» en la cola de procesamiento. Probá de nuevo en un rato.`;
  }
  return `No se pudo reintentar «${sourceName}» por un error inesperado.`;
}

// ---------------------------------------------------------------------------
// SourcesPanel
// ---------------------------------------------------------------------------

/** "A, B y C" — how the notices name collections. */
function joinNames(collections: CollectionRef[]): string {
  const names = collections.map((collection) => collection.name);
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} y ${names[names.length - 1]}`;
}

/**
 * SourcesPanel — organism.
 * Fetches the sources of every selected collection and renders the appropriate state.
 */
export function SourcesPanel({ collections, renderList }: SourcesPanelProps) {
  // Called unconditionally (rules of hooks); an empty list builds zero queries.
  const results = useSourcesOfCollections(collections ?? []);
  const union = unionCollectionSources(results);
  // PR2b: el borrado de una fuente ajena no lo cubre NINGUNO de los 11
  // `permission_key` del requerimiento, asi que el backend lo gatea con
  // `require_admin_subject()` — el hueco declarado y reversible. El gate del
  // frontend espeja eso: sujeto Admin, no un permiso que no existe.
  const canDelete = useIsAdminSubject();
  const deleteMutation = useDeleteSource();
  // reintentar-fuentes-fallidas: same gate as delete (the backend route is
  // `require_admin_subject()` too). The observer's state is the LATEST retry
  // requested — exactly what the error alert must describe — while the per-row
  // pending set comes from the whole mutation cache.
  const retryMutation = useRetrySource();
  const retryingSourceIds = useRetryingSourceIds();
  // Snapshot of the name of the LAST retry requested, taken when it is
  // requested: after the invalidation the row may be gone from `union.rows`
  // (e.g. with the "Fallido" filter), and the alert must still name it.
  const [lastRetryName, setLastRetryName] = useState<string | null>(null);

  // RISK-001 + READABILITY-005: SNAPSHOT {id, name} when the dialog opens
  // instead of re-deriving the name from live query data on every render.
  // Deriving it live (`data?.find(...)`) degrades to `¿Eliminar ""?` the
  // moment the row leaves `data` while the dialog is deliberately held open
  // after an error (design.md D13) — losing the naming guarantee
  // DeleteConfirmDialog documents as mandatory exactly when it matters most.
  //
  // The row's COLLECTION is snapshotted with it (§borrado-con-la-coleccion-de-la-fila),
  // for the same reason: it must stay right while the dialog outlives the row.
  const [pendingDelete, setPendingDelete] = useState<{
    id: string;
    name: string;
    collectionId: string;
  } | null>(null);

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
    const source = union.rows.find((s) => s.id === sourceId);
    // A delete request always comes from a rendered row, so it is in the union;
    // without its collection there is no route to call.
    if (!source) return;
    deleteMutation.reset();
    setPendingDelete({ id: sourceId, name: source.name, collectionId: source.collection_id });
  }

  function handleRequestRetry(sourceId: string) {
    const source = union.rows.find((s) => s.id === sourceId);
    // A retry request always comes from a rendered row, so it is in the union;
    // without its collection there is no route to call.
    if (!source) return;
    setLastRetryName(source.name);
    // No per-call callbacks on purpose: the refresh is the hook-level
    // `onSettled` invalidation, which survives unmount and the next `mutate`.
    retryMutation.mutate({ collection_id: source.collection_id, source_id: sourceId });
  }

  const retryErrorStatus = retryMutation.isError
    ? (retryMutation.error as { status?: number } | null)?.status ?? null
    : null;

  function handleDialogOpenChange(open: boolean) {
    if (!open) {
      setPendingDelete(null);
      deleteMutation.reset();
    }
  }

  function handleConfirmDelete() {
    if (!pendingDelete) return;
    deleteMutation.mutate(
      { collection_id: pendingDelete.collectionId, source_id: pendingDelete.id },
      {
        onSuccess: () => {
          setPendingDelete(null);
        },
        // onError: deliberately do nothing here — the dialog stays open and
        // the error is surfaced via deleteErrorStatus/hasError (design.md D13).
      }
    );
  }

  // The resolved set itself is still loading: nothing to prompt for yet, and
  // nothing is rendered (no skeleton, no copy) until there is something true to say.
  if (collections === undefined) return null;

  // R-DP-04 — no collection selected
  if (collections.length === 0) {
    return (
      <div className="flex items-center justify-center rounded-lg border border-dashed border-border py-12 text-sm text-muted-foreground">
        Seleccioná una colección para ver sus fuentes.
      </div>
    );
  }

  // "Reintentar" re-requests exactly the collections that failed.
  function retryFailed() {
    const failedIds = new Set(union.failed.map((collection) => collection.id));
    for (const result of results) {
      if (failedIds.has(result.collection.id)) result.refetch();
    }
  }

  const retryButton = (
    <button
      type="button"
      onClick={retryFailed}
      className="rounded-md border border-danger/40 px-3 py-1 text-sm font-medium text-danger hover:bg-danger/10 focus:outline-none focus:ring-2 focus:ring-ring"
    >
      Reintentar
    </button>
  );

  // R-DP-05 — nothing has answered yet: render nothing. NOT the empty-state copy:
  // "no hay fuentes" before any answer arrived would be a lie.
  if (union.succeeded.length === 0 && union.failed.length === 0) return null;

  // R-DP-06 — every selected collection failed: the error NAMES them.
  if (union.succeeded.length === 0 && union.pending.length === 0) {
    return (
      <div
        data-testid="sources-error"
        className="flex flex-col items-center justify-center gap-3 rounded-lg border border-danger/30 bg-danger/5 py-8 text-sm text-danger"
      >
        <p>Error al cargar las fuentes. Intentá de nuevo más tarde.</p>
        <p>No se pudieron cargar: {joinNames(union.failed)}.</p>
        {retryButton}
      </div>
    );
  }

  // Partial failure: DECLARED, by name, above what did arrive. A partial LOAD is
  // not announced (fuentes-carga-acotada, user decision): the rows that arrived
  // and nothing else about the collections still pending.
  const notices = union.failed.length > 0 && (
    <div
      role="alert"
      data-testid="sources-partial-error"
      className="flex items-center justify-between gap-4 rounded-lg border border-danger/30 bg-danger/5 px-4 py-3 text-sm text-danger"
    >
      <span>No se pudieron cargar las fuentes de {joinNames(union.failed)}.</span>
      {retryButton}
    </div>
  );

  // R-DP-03 — empty state: every answer arrived and none has sources. While some
  // collection is still pending, "no hay fuentes" would be a lie: nothing is said.
  if (union.rows.length === 0) {
    return (
      <div className="flex flex-col gap-4">
        {notices}
        {union.pending.length === 0 && (
          <div
            data-testid="sources-empty"
            className="flex items-center justify-center rounded-lg border border-dashed border-border py-12 text-sm text-muted-foreground"
          >
            {collections.length === 1
              ? "No hay fuentes ingresadas aún para esta colección."
              : "No hay fuentes ingresadas aún en las colecciones elegidas."}
          </div>
        )}
      </div>
    );
  }

  // R-DP-01 — render source list
  const onRequestDelete = canDelete ? handleRequestDelete : undefined;
  const onRequestRetry = canDelete ? handleRequestRetry : undefined;
  return (
    <div data-testid="sources-list-container" className="flex flex-col gap-4">
      {notices}
      {retryMutation.isError && lastRetryName !== null && (
        <p
          role="alert"
          data-testid="sources-retry-error"
          className="rounded-lg border border-danger/30 bg-danger/5 px-4 py-3 text-sm text-danger"
        >
          {retryErrorMessageFor(lastRetryName, retryErrorStatus)}
        </p>
      )}
      {renderList ? (
        renderList({ sources: union.rows, onRequestDelete, onRequestRetry, retryingSourceIds })
      ) : (
        <SourceList sources={union.rows} onRequestDelete={onRequestDelete} />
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
