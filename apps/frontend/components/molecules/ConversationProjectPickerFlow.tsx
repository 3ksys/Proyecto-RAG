/**
 * ConversationProjectPickerFlow.tsx — UC-P2's wiring.
 *
 * Wires `usePersonalProjects` + `useAssignConversationToProject` + `toastStore`
 * to `ConversationProjectPickerMenu`. Mounted ONLY while the row's picker is
 * open — the same reasoning `ConversationDeleteFlow` and `ShareConversationFlow`
 * document: it keeps `useQueryClient()` and the list query out of a row's
 * default render path, so a row that is never grouped needs neither a
 * `QueryClientProvider` ancestor nor a new mock in the sidebar's test files.
 *
 * D.6 (Figma `2408:32656`): the picker is a MENU hanging off the kebab, not a
 * Dialog — this component therefore owns its own click-outside/Escape-to-close
 * (verbatim shape from `UserMenuClient.tsx`/`ConversationListItemClient.tsx`'s
 * own kebab menu), unlike its Dialog-based predecessor which got that for free
 * from the overlay.
 *
 * THE OPTIONS ARE `usePersonalProjects()` — EVERY project the caller owns
 * ------------------------------------------------------------------------
 * Not the projects appearing in the conversations already loaded. That
 * derivation yields an EMPTY picker for every user who has not grouped anything
 * yet, with the exact signature of working.
 *
 * THE TOAST FIRES FROM THE PER-CALL `onSuccess`, NEVER FROM THE HOOK'S
 * ---------------------------------------------------------------------
 * MEASURED, not assumed (see the guard test): the per-call callbacks of
 * `mutate()` die with the component — TanStack drops them when the observer
 * unmounts — while the hook's own `onSuccess` (invalidation) SHOULD outlive it.
 * The toast and the `onClose()` navigation both live in the per-call callback
 * for that reason; only `invalidateQueries` lives in the hook.
 *
 * `canCreate` comes from `useCanCreatePersonalProject()` and only picks the
 * menu's empty-state copy: a user without it is never invited to create.
 *
 * `.status` is read off the rejected error via a STRUCTURAL cast, never by
 * importing `ApiError` — `components/` MUST NOT import `lib/api/client.ts`,
 * including type-only imports.
 *
 * Spec: personal-projects §el-proyecto-es-estrictamente-personal-y-no-compartible.
 */

"use client";

import { useEffect, useRef, useState } from "react";
import { usePersonalProjects } from "@/lib/api/usePersonalProjects";
import { useAssignConversationToProject } from "@/lib/api/useAssignConversationToProject";
import { useCanCreatePersonalProject } from "@/lib/auth/canCreatePersonalProject";
import { toastStore } from "@/stores/toastStore";
import { ConversationProjectPickerMenu } from "@/components/molecules/ConversationProjectPickerMenu";

export interface ConversationProjectPickerFlowProps {
  conversationId: string;
  conversationTitle: string;
  /** Called on click-outside/Escape and after a successful assign. NOT called
   *  on a failed assign — the menu stays open with an inline error so the
   *  user can retry without reopening it. */
  onClose: () => void;
}

export function ConversationProjectPickerFlow({
  conversationId,
  conversationTitle,
  onClose,
}: ConversationProjectPickerFlowProps) {
  const projectsQuery = usePersonalProjects();
  const assignMutation = useAssignConversationToProject();
  const canCreate = useCanCreatePersonalProject();
  const [pendingProjectId, setPendingProjectId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  // Click-outside handler — verbatim shape from UserMenuClient.tsx.
  useEffect(() => {
    function handleMouseDown(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        onClose();
      }
    }

    document.addEventListener("mousedown", handleMouseDown);
    return () => document.removeEventListener("mousedown", handleMouseDown);
  }, [onClose]);

  // Escape-to-close — verbatim shape from UserMenuClient.tsx.
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  function handleSelect(projectId: string) {
    setPendingProjectId(projectId);
    setError(null);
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
          onClose();
        },
        onError: (err) => {
          const status = (err as { status?: number } | null)?.status;
          setPendingProjectId(null);
          setError(
            status === 404
              ? "Ese proyecto ya no existe. Actualizá la lista y probá de nuevo."
              : "No se pudo agregar la conversación al proyecto."
          );
        },
      }
    );
  }

  return (
    <div ref={containerRef} className="relative">
      <ConversationProjectPickerMenu
        conversationTitle={conversationTitle}
        projects={projectsQuery.data ?? []}
        isLoadingProjects={projectsQuery.isLoading}
        canCreate={canCreate}
        pendingProjectId={pendingProjectId}
        error={error}
        onSelect={handleSelect}
      />
    </div>
  );
}
