/**
 * DeleteConversationDialog.tsx — Pure presentation molecule over
 * components/ui/dialog.tsx.
 *
 * A NEW sibling of DeleteConfirmDialog.tsx rather than a generalization of it
 * (F.25 briefing left this choice open, "your call, but justify it in a
 * comment"). Reasoning: DeleteConfirmDialog's title/description/error copy is
 * written specifically for sources ("la fuente y sus fragmentos indexados",
 * three source-specific strings) and its own JSDoc bakes in that specificity
 * ("MUST name the SOURCE being deleted"). Generalizing it would mean either (a)
 * threading 4+ new copy-override props through an already-tested, shipped
 * component and its test file, or (b) branching internally on a "kind" prop —
 * both add indirection for a net-zero reduction in actual duplicated code (the
 * only genuinely shared logic, `errorMessageFor`'s status/timeout selection, is
 * ~10 lines). Duplicating that small pure selector with different copy, each
 * self-contained and readable, matches this exact codebase's own precedent for
 * small logic with a documented reason to stay separate (e.g.
 * `conversationIdFromPathname`, deliberately duplicated across
 * AppSidebarClient.tsx and ConversationTitleClient.tsx "for different reasons,
 * neither depends on the other's signature").
 *
 * PURELY controlled: the caller (ConversationDeleteFlow) owns `open` state and
 * the useDeleteConversation mutation. On a delete error the caller MUST keep
 * `open=true` and pass `hasError`, `errorStatus`, and `isTimeout` — same
 * contract as DeleteConfirmDialog. Renders distinct copy for a timeout
 * (non-committal), a 409 (retryable — a lock timeout, or a turn committed
 * mid-delete; `api/routers/conversations.py`'s delete_conversation), or any
 * other failure. Never invalidates queries or calls the mutation itself.
 *
 * PURE: no hooks beyond React's own, no store reads, no HTTP calls.
 *
 * Spec: F.25 conversation chevron/kebab menu — delete capability wiring.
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

export interface DeleteConversationDialogProps {
  /** Controlled open state — the caller decides when to close it. */
  open: boolean;
  /** The exact title of the conversation about to be deleted. */
  conversationTitle: string;
  /** Called when the user confirms the deletion. */
  onConfirm: () => void;
  /** Called with `false` on cancel/dismiss; the caller applies it to `open`. */
  onOpenChange: (open: boolean) => void;
  /** True while the delete mutation is in flight — disables the confirm button
   *  AND the header's X, mirroring DeleteConfirmDialog's own FCD-1 guard: a
   *  control that looks enabled must BE enabled. */
  isPending?: boolean;
  /** True when the delete mutation failed. Drives WHETHER error copy renders;
   *  `errorStatus`/`isTimeout` only refine WHICH copy (mirrors
   *  DeleteConfirmDialog's RESIL-102 — a statusless network failure must still
   *  render something). */
  hasError?: boolean;
  /** The failed mutation's HTTP status, if any. 409 = retryable (a lock
   *  timeout, or a turn committed mid-delete — both map to 409 in the router);
   *  anything else (including no status) = a generic failure. */
  errorStatus?: number | null;
  /** True when the failure was a client-side timeout, not a confirmed server
   *  rejection — the outcome is UNKNOWN (the delete may have already
   *  committed), so the copy must never claim it did not happen. Takes
   *  precedence over `errorStatus`. */
  isTimeout?: boolean;
}

// ---------------------------------------------------------------------------
// Error copy — distinct wording per case, same shape as DeleteConfirmDialog
// ---------------------------------------------------------------------------

const TIMEOUT_COPY =
  "No pudimos confirmar si la conversación se eliminó. Puede que la operación ya se haya " +
  "completado. Actualizá la lista para verificar antes de volver a intentar.";

function errorMessageFor(
  hasError: boolean,
  status: number | null | undefined,
  isTimeout: boolean
): string | null {
  if (!hasError) return null;
  if (isTimeout) return TIMEOUT_COPY;
  if (status === 409) {
    return "Esta conversación está siendo modificada en este momento. Esperá un momento y probá de nuevo.";
  }
  return "No se pudo eliminar la conversación. Intentá de nuevo más tarde.";
}

// ---------------------------------------------------------------------------
// DeleteConversationDialog
// ---------------------------------------------------------------------------

export function DeleteConversationDialog({
  open,
  conversationTitle,
  onConfirm,
  onOpenChange,
  isPending = false,
  hasError = false,
  errorStatus = null,
  isTimeout = false,
}: DeleteConversationDialogProps) {
  const errorMessage = errorMessageFor(hasError, errorStatus, isTimeout);

  // The delete-confirmation guard: routes EVERY dismissal path (overlay click,
  // Escape, the header's X) through the same pending check, so a control that
  // visually disables while pending cannot still discard the in-flight,
  // irreversible delete's outcome (mirrors DeleteConfirmDialog's RESIL-106).
  function handleOpenChange(nextOpen: boolean) {
    if (isPending && !nextOpen) return;
    onOpenChange(nextOpen);
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent closeDisabled={isPending}>
        <DialogHeader>
          <DialogTitle>{`¿Eliminar "${conversationTitle}"?`}</DialogTitle>
          <DialogDescription>
            Esta acción no se puede deshacer. Se eliminarán todos los mensajes de esta
            conversación.
          </DialogDescription>
        </DialogHeader>

        {errorMessage && (
          <p
            data-testid="delete-conversation-error-message"
            role="alert"
            className="text-sm text-destructive"
          >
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
            className="rounded-md bg-destructive px-4 py-2 text-sm font-medium text-destructive-foreground shadow-sm hover:bg-destructive/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
          >
            {isPending ? "Eliminando..." : "Eliminar"}
          </button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
