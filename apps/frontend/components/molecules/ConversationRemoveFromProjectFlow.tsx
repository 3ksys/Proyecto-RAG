/**
 * ConversationRemoveFromProjectFlow.tsx — UC-P3's wiring.
 *
 * Wires `useRemoveConversationFromProject` + `usePersonalProjects` (for the
 * project's NAME only) + `toastStore` to
 * `RemoveConversationFromProjectDialog`. Mounted ONLY while the row's dialog is
 * open, for the reason its three sibling flows document: it keeps
 * `useQueryClient()` and a list query out of a row's default render path, so a
 * row nobody ungroups needs neither a `QueryClientProvider` ancestor nor a new
 * mock in the sidebar's test files.
 *
 * `projectId` IS A PROP, READ FROM THE ROW — NEVER FROM A STORE
 * -------------------------------------------------------------
 * This is the requirement, not a preference: *"La UI MUST NOT derivar el
 * proyecto de una conversación del 'proyecto activo' del cliente."* The row now
 * carries its own `project_id` (`personal-projects`
 * §el-par-que-uc-p3-necesita-viaja-en-la-respuesta), so the pair is read from
 * data the API returned rather than fabricated from client context. Note the
 * type is `string`, not `string | null`: this component only ever mounts for a
 * grouped row, and the caller is what enforces that — a nullable prop here
 * would push the "is it grouped?" decision into two places.
 *
 * `usePersonalProjects()` IS USED FOR THE NAME AND FOR NOTHING ELSE
 * -----------------------------------------------------------------
 * The dialog names the project because a sidebar shows several similar titles
 * and "¿Quitar del proyecto?" over a list of them invites ungrouping the wrong
 * row — the same argument `DeleteConfirmDialog` makes about source names. It is
 * `null` when the list has not resolved, and the dialog has copy for that: an
 * unresolved name MUST NOT block or delay the confirmation, because the ACTION
 * only needs the two ids, which the row already has. It shares the cache key
 * with the sidebar's own projects section, so this costs no extra request.
 *
 * THE TOAST IS IN THE PER-CALL `onSuccess`, NEVER IN THE HOOK'S — AND NOT
 * AFTER AN `await mutateAsync` EITHER
 * ---------------------------------------------------------------------------
 * MEASURED in this repo, on the sibling picker: awaiting `mutateAsync` and
 * toasting after the `await` FIRES FROM AN UNMOUNTED COMPONENT. The
 * continuation is held by the promise chain, not by React. Only the per-call
 * callbacks of `mutate()` die with the observer, so that is where the toast
 * lives. The hook's own `onSuccess` keeps just `invalidateQueries`, which
 * SHOULD outlive this component — the server state changed regardless of who
 * is still watching.
 *
 * `.status` is read off the rejected error via a STRUCTURAL cast, never by
 * importing `ApiError`: `components/` MUST NOT import `lib/api/client.ts`, not
 * even type-only.
 *
 * Spec: personal-projects §quitar-o-eliminar-no-destruye-conversaciones,
 * §el-par-que-uc-p3-necesita-viaja-en-la-respuesta.
 */

"use client";

import { usePersonalProjects } from "@/lib/api/usePersonalProjects";
import { useRemoveConversationFromProject } from "@/lib/api/useRemoveConversationFromProject";
import { toastStore } from "@/stores/toastStore";
import { RemoveConversationFromProjectDialog } from "@/components/molecules/RemoveConversationFromProjectDialog";

export interface ConversationRemoveFromProjectFlowProps {
  /** The project the row is grouped in. Non-nullable — see the file header. */
  projectId: string;
  conversationId: string;
  conversationTitle: string;
  /** Called on cancel and after a confirmed success. */
  onClose: () => void;
}

export function ConversationRemoveFromProjectFlow({
  projectId,
  conversationId,
  conversationTitle,
  onClose,
}: ConversationRemoveFromProjectFlowProps) {
  const projectsQuery = usePersonalProjects();
  const removeMutation = useRemoveConversationFromProject();

  const projectName =
    (projectsQuery.data ?? []).find((p) => p.id === projectId)?.name ?? null;

  function handleConfirm() {
    removeMutation.mutate(
      { projectId, conversationId },
      {
        onSuccess: () => {
          toastStore
            .getState()
            .show(
              projectName
                ? `Conversación quitada de ${projectName}. Sigue en tu historial.`
                : "Conversación quitada del proyecto. Sigue en tu historial."
            );
          onClose();
        },
        // No `onError` here: the dialog STAYS OPEN and renders its own copy
        // from the mutation's error state below, which is what lets the person
        // retry without re-opening the menu. Closing on failure would leave the
        // row still grouped with nothing on screen saying so.
      }
    );
  }

  const error = removeMutation.error as { timeout?: boolean } | null;

  return (
    <RemoveConversationFromProjectDialog
      open
      conversationTitle={conversationTitle}
      projectName={projectName}
      onConfirm={handleConfirm}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) onClose();
      }}
      isPending={removeMutation.isPending}
      hasError={removeMutation.isError}
      isTimeout={error?.timeout === true}
    />
  );
}
