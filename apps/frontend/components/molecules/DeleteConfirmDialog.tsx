/**
 * DeleteConfirmDialog.tsx — Pure presentation molecule over components/ui/dialog.tsx.
 *
 * MUST name the source being deleted — real project data has near-identical
 * names repeated across rows (e.g. the same document uploaded to multiple
 * source types), so a generic "¿Estás seguro?" over a list of similar rows
 * invites deleting the wrong one.
 *
 * Purely controlled: the caller (SourcesPanel, organism) owns `open` state
 * and the useDeleteSource mutation. On a delete error (design.md D13, CF-2)
 * the caller MUST keep `open=true` and pass the error's HTTP status through
 * `errorStatus` — this component renders distinct copy for a 409 (a
 * concurrent ingest holds the row lock; retryable) vs. any other failure
 * (purge failure, generic 500). It never invalidates queries or calls the
 * mutation itself.
 *
 * PURE: no hooks beyond React's own, no store reads, no HTTP calls.
 *
 * Spec requirement: delete-affordance-gated-by-delete-tier
 */

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";

// ---------------------------------------------------------------------------
// Props
// ---------------------------------------------------------------------------

export interface DeleteConfirmDialogProps {
  /** Controlled open state — the caller decides when to close it. */
  open: boolean;
  /** The exact name of the source about to be deleted (never a generic label). */
  sourceName: string;
  /** Called when the user confirms the deletion. */
  onConfirm: () => void;
  /** Called with `false` on cancel/dismiss; the caller applies it to `open`. */
  onOpenChange: (open: boolean) => void;
  /** True while the delete mutation is in flight — disables the confirm button. */
  isPending?: boolean;
  /**
   * True when the delete mutation failed. RESIL-102: a network failure
   * (offline, DNS, CORS/preflight rejection) rejects `fetch` itself BEFORE a
   * response ever exists, so the thrown error is a statusless `TypeError`,
   * not an `ApiError` — `errorStatus` alone would be null/undefined in that
   * case. `hasError` drives WHETHER error copy renders at all; `errorStatus`
   * only refines WHICH copy. Without `hasError`, a statusless failure
   * rendered NOTHING — the user saw zero feedback for a real failure.
   */
  hasError?: boolean;
  /**
   * The failed mutation's HTTP status, if any (ApiError.status). `null`/`undefined`
   * means no status was parseable (see `hasError` above). 409 = a concurrent
   * ingest holds the row lock (retryable); anything else (including no
   * status) = a generic failure (e.g. a purge failure, 500, or a network
   * error).
   */
  errorStatus?: number | null;
}

// ---------------------------------------------------------------------------
// Error copy — distinct wording per design.md D13 / CF-2
// ---------------------------------------------------------------------------

function errorMessageFor(
  hasError: boolean,
  status: number | null | undefined
): string | null {
  // `status != null` keeps backward compatibility for callers that pass
  // `errorStatus` without an explicit `hasError` (e.g. existing 409/500
  // fixtures) — either signal is enough to indicate a real failure.
  if (!hasError && status == null) return null;
  if (status === 409) {
    return "Esta fuente está siendo procesada en este momento. Esperá un momento y probá de nuevo.";
  }
  return "No se pudo eliminar la fuente. Intentá de nuevo más tarde.";
}

// ---------------------------------------------------------------------------
// DeleteConfirmDialog
// ---------------------------------------------------------------------------

export function DeleteConfirmDialog({
  open,
  sourceName,
  onConfirm,
  onOpenChange,
  isPending = false,
  hasError = false,
  errorStatus = null,
}: DeleteConfirmDialogProps) {
  const errorMessage = errorMessageFor(hasError, errorStatus);

  // RESIL-106: the footer buttons are disabled while `isPending` — signalling
  // "you cannot cancel now" — but Radix Dialog still fires `onOpenChange`
  // (and thus closes) on overlay click, Escape, and the header's X button.
  // Route every dismiss request through this guard so the signal and the
  // behaviour agree: the irreversible delete's outcome is never discarded.
  function handleOpenChange(nextOpen: boolean) {
    if (isPending && !nextOpen) return;
    onOpenChange(nextOpen);
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{`¿Eliminar "${sourceName}"?`}</DialogTitle>
          <DialogDescription>
            Esta acción no se puede deshacer. La fuente y sus fragmentos indexados
            dejarán de estar disponibles.
          </DialogDescription>
        </DialogHeader>

        {errorMessage && (
          <p data-testid="delete-error-message" role="alert" className="text-sm text-danger">
            {errorMessage}
          </p>
        )}

        <DialogFooter>
          <button
            type="button"
            onClick={() => handleOpenChange(false)}
            disabled={isPending}
            className="rounded-md border border-input px-4 py-2 text-sm font-medium text-foreground shadow-sm hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={isPending}
            aria-busy={isPending}
            className="rounded-md bg-danger px-4 py-2 text-sm font-medium text-danger-foreground shadow-sm hover:bg-danger/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
          >
            {isPending ? "Eliminando..." : "Eliminar"}
          </button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
