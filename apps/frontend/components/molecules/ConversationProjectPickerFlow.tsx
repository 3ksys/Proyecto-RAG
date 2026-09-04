/**
 * ConversationProjectPickerFlow.tsx — UC-P2's wiring.
 *
 * Wires `usePersonalProjects` + `useAssignConversationToProject` + `toastStore`
 * to `AssignConversationToProjectModal`. Mounted ONLY while the row's picker is
 * open — the same reasoning `ConversationDeleteFlow` and `ShareConversationFlow`
 * document: it keeps `useQueryClient()` and the list query out of a row's
 * default render path, so a row that is never grouped needs neither a
 * `QueryClientProvider` ancestor nor a new mock in the sidebar's test files.
 *
 * THE OPTIONS ARE `usePersonalProjects()` — EVERY project the caller owns
 * ------------------------------------------------------------------------
 * Not the projects appearing in the conversations already loaded. That
 * derivation yields an EMPTY picker for every user who has not grouped anything
 * yet, with the exact signature of working.
 *
 * It USED to also be inexpressible — the listing projection had four fields and
 * none was the project — and that half of the argument is now FALSE:
 * `Conversation` carries `project_id`. The argument that survives is the one
 * that always did the work: a FILTER over the history can legitimately be
 * derived from loaded rows, an ASSIGNABLE picker cannot, because the set of
 * projects you may assign TO is not a function of the projects you have
 * already used. `users/page.tsx` carries the same distinction for areas.
 *
 * THE TOAST IS IN THE PER-CALL `onSuccess`, NEVER IN THE HOOK'S — AND NOT IN
 * AN `await mutateAsync` EITHER
 * ---------------------------------------------------------------------------
 * MEASURED, not assumed. The first version of this file awaited
 * `mutateAsync` and put the toast after the `await`, on the belief that "code
 * inside the component's handler dies with the component". It does NOT: the
 * continuation is held by the promise chain, not by React, so the toast fired
 * from an unmounted picker and
 * `test_the_per_call_onsuccess_does_not_run_after_unmount` caught it.
 *
 * The per-call callbacks of `mutate()` DO die with the component — TanStack
 * drops them when the observer unmounts — so the toast lives there, and the
 * promise this handler returns (which only feeds the modal's own error copy)
 * is settled from those same callbacks. If the component is gone, nothing
 * settles it and nothing is waiting.
 *
 * The hook's own `onSuccess` keeps only `invalidateQueries`, which SHOULD
 * outlive the component: the server state changed regardless of who is still
 * watching. The test asserts both halves, and they must disagree.
 *
 * `.status` is read off the rejected error via a STRUCTURAL cast, never by
 * importing `ApiError` — `components/` MUST NOT import `lib/api/client.ts`,
 * including type-only imports.
 *
 * Spec: personal-projects §el-proyecto-es-estrictamente-personal-y-no-compartible.
 */

"use client";

import { usePersonalProjects } from "@/lib/api/usePersonalProjects";
import { useAssignConversationToProject } from "@/lib/api/useAssignConversationToProject";
import { toastStore } from "@/stores/toastStore";
import { AssignConversationToProjectModal } from "@/components/organisms/AssignConversationToProjectModal";

export interface ConversationProjectPickerFlowProps {
  conversationId: string;
  conversationTitle: string;
  /** Called on cancel and after a confirmed success. */
  onClose: () => void;
}

export function ConversationProjectPickerFlow({
  conversationId,
  conversationTitle,
  onClose,
}: ConversationProjectPickerFlowProps) {
  const projectsQuery = usePersonalProjects();
  const assignMutation = useAssignConversationToProject();

  function handleAssign(projectId: string): Promise<void> {
    return new Promise<void>((resolve, reject) => {
      assignMutation.mutate(
        { projectId, conversationId },
        {
          onSuccess: () => {
            const project = (projectsQuery.data ?? []).find(
              (p) => p.id === projectId
            );
            toastStore
              .getState()
              .show(
                project
                  ? `Conversación agregada a ${project.name}.`
                  : "Conversación agregada al proyecto."
              );
            resolve();
          },
          onError: (err) => {
            const status = (err as { status?: number } | null)?.status;
            reject(
              new Error(
                status === 404
                  ? "Ese proyecto ya no existe. Actualizá la lista y probá de nuevo."
                  : "No se pudo agregar la conversación al proyecto."
              )
            );
          },
        }
      );
    });
  }

  return (
    <AssignConversationToProjectModal
      open
      onOpenChange={(nextOpen) => {
        if (!nextOpen) onClose();
      }}
      conversationTitle={conversationTitle}
      projects={projectsQuery.data ?? []}
      isLoadingProjects={projectsQuery.isLoading}
      onAssign={handleAssign}
    />
  );
}
