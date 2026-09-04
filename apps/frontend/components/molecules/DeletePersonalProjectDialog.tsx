/**
 * DeletePersonalProjectDialog.tsx — UC-P4's explicit confirmation.
 *
 * A NEW sibling of `DeleteConversationDialog` rather than a generalization of
 * it, for the same reason that one is a sibling of `DeleteConfirmDialog`: the
 * COPY is the point, and the copy here says the OPPOSITE of the other two.
 * Deleting a conversation destroys its messages; deleting a project destroys
 * nothing —
 *
 *   *"Eliminar un proyecto MUST eliminar solo el agrupamiento: todas sus
 *   conversaciones MUST volver al historial general, intactas."*
 *
 * — and a shared component parameterized on "is this destructive?" would put
 * the two contradictory sentences one boolean apart. The scenario requires the
 * modal to SAY the scope (*"aparece un modal que aclara que solo se elimina el
 * agrupamiento"*), so the wording is the behavior under test.
 *
 * PURELY controlled: the caller owns `open` and the mutation. Nothing here
 * issues a request — which is the other half of the scenario: *"sin confirmar,
 * no se emite ninguna petición de borrado"*.
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 *
 * Spec: personal-projects §quitar-o-eliminar-no-destruye-conversaciones.
 */

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";

export interface DeletePersonalProjectDialogProps {
  open: boolean;
  /** The exact name of the project about to be deleted. */
  projectName: string;
  onConfirm: () => void;
  /** Called with `false` on cancel/dismiss; the caller applies it to `open`. */
  onOpenChange: (open: boolean) => void;
  /** True while the delete is in flight — disables confirm, cancel AND the X. */
  isPending?: boolean;
  /** True when the delete failed. Drives WHETHER error copy renders. */
  hasError?: boolean;
  /**
   * True when the failure was a client-side timeout rather than a confirmed
   * server rejection: the outcome is UNKNOWN (the delete may have committed),
   * so the copy must never claim it did not happen.
   */
  isTimeout?: boolean;
}

const TIMEOUT_COPY =
  "No pudimos confirmar si el proyecto se eliminó. Puede que la operación ya se haya " +
  "completado. Actualizá la lista para verificar antes de volver a intentar.";

function errorMessageFor(hasError: boolean, isTimeout: boolean): string | null {
  if (!hasError) return null;
  if (isTimeout) return TIMEOUT_COPY;
  return "No se pudo eliminar el proyecto. Intentá de nuevo más tarde.";
}

export function DeletePersonalProjectDialog({
  open,
  projectName,
  onConfirm,
  onOpenChange,
  isPending = false,
  hasError = false,
  isTimeout = false,
}: DeletePersonalProjectDialogProps) {
  const errorMessage = errorMessageFor(hasError, isTimeout);

  function handleOpenChange(nextOpen: boolean) {
    if (isPending && !nextOpen) return;
    onOpenChange(nextOpen);
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent closeDisabled={isPending}>
        <DialogHeader>
          <DialogTitle>{`¿Eliminar "${projectName}"?`}</DialogTitle>
          <DialogDescription>
            Se elimina solo el agrupamiento. Las conversaciones de este proyecto
            vuelven a tu historial general y no se borra ninguna.
          </DialogDescription>
        </DialogHeader>

        {errorMessage && (
          <p
            data-testid="delete-personal-project-error-message"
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
