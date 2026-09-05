/**
 * RemoveConversationFromProjectDialog.tsx — UC-P3's explicit confirmation.
 *
 * A NEW sibling of `DeletePersonalProjectDialog` rather than a generalization,
 * for the reason that one already documents about `DeleteConversationDialog`:
 * THE COPY IS THE POINT, and the copy here says something none of the others
 * says. Removing a conversation from a project destroys nothing at all — the
 * conversation stays in the general history, intact:
 *
 *   *"Quitar una conversación de un proyecto (UC-P3) MUST deshacer solo el
 *   agrupamiento: la conversación MUST persistir intacta en el historial
 *   general del usuario."*
 *
 * A shared component parameterized on "is this destructive?" would put three
 * contradictory sentences one boolean apart.
 *
 * WHY THIS DIALOG EXISTS AT ALL, GIVEN THE ACTION IS TRIVIALLY REVERSIBLE
 * -----------------------------------------------------------------------
 * Because the requirement says so, in one sentence covering both project
 * operations: *"Las dos acciones MUST pedir confirmación explícita en la UI."*
 * The confirmation is not there to protect data — it is there because the row's
 * kebab menu puts this item one click away from "Eliminar", which DOES destroy,
 * and a mis-click that silently reorganizes the sidebar is indistinguishable
 * from a bug.
 *
 * The confirm action is NOT styled `bg-destructive`. It is the neutral primary,
 * because this operation is not destructive and dressing it in the destructive
 * token would teach the user the opposite of what the copy says — the same
 * reasoning `ConversationRowMenu` uses to keep "Compartir" out of
 * `text-destructive`.
 *
 * PURELY controlled: the caller owns `open` and the mutation. Nothing here
 * issues a request, which is the other half of the scenario — before
 * confirming, no request may exist.
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 *
 * Spec: personal-projects §quitar-o-eliminar-no-destruye-conversaciones,
 * §el-par-que-uc-p3-necesita-viaja-en-la-respuesta.
 */

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";

export interface RemoveConversationFromProjectDialogProps {
  open: boolean;
  /** The exact title of the conversation being ungrouped. */
  conversationTitle: string;
  /**
   * The project's name when the client already knows it, `null` when it does
   * not. NOT optional, and not defaulted to a generic string: the copy below
   * branches on it, and an `undefined` would make "we do not know the name"
   * indistinguishable from "the caller forgot to pass it".
   */
  projectName: string | null;
  onConfirm: () => void;
  /** Called with `false` on cancel/dismiss; the caller applies it to `open`. */
  onOpenChange: (open: boolean) => void;
  /** True while the request is in flight — disables confirm, cancel AND the X. */
  isPending?: boolean;
  /** True when it failed. Drives WHETHER error copy renders. */
  hasError?: boolean;
  /**
   * True when the failure was a client-side timeout rather than a confirmed
   * server rejection: the outcome is UNKNOWN (the removal may have committed),
   * so the copy must never claim it did not happen.
   */
  isTimeout?: boolean;
}

const TIMEOUT_COPY =
  "No pudimos confirmar si la conversación salió del proyecto. Puede que la operación ya " +
  "se haya completado. Actualizá el historial para verificar antes de volver a intentar.";

function errorMessageFor(hasError: boolean, isTimeout: boolean): string | null {
  if (!hasError) return null;
  if (isTimeout) return TIMEOUT_COPY;
  return "No se pudo quitar la conversación del proyecto. Intentá de nuevo más tarde.";
}

export function RemoveConversationFromProjectDialog({
  open,
  conversationTitle,
  projectName,
  onConfirm,
  onOpenChange,
  isPending = false,
  hasError = false,
  isTimeout = false,
}: RemoveConversationFromProjectDialogProps) {
  const errorMessage = errorMessageFor(hasError, isTimeout);

  function handleOpenChange(nextOpen: boolean) {
    if (isPending && !nextOpen) return;
    onOpenChange(nextOpen);
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent closeDisabled={isPending}>
        <DialogHeader>
          <DialogTitle>
            {projectName
              ? `¿Quitar "${conversationTitle}" de ${projectName}?`
              : `¿Quitar "${conversationTitle}" del proyecto?`}
          </DialogTitle>
          <DialogDescription>
            Se deshace solo el agrupamiento. La conversación sigue en tu
            historial general, con sus mensajes intactos, y podés volver a
            agregarla a un proyecto cuando quieras.
          </DialogDescription>
        </DialogHeader>

        {errorMessage && (
          <p
            data-testid="remove-conversation-from-project-error-message"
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
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground shadow-sm hover:bg-primary/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
          >
            {isPending ? "Quitando..." : "Quitar"}
          </button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
