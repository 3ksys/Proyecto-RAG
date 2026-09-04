/**
 * AssignConversationToProjectModal.tsx — UC-P2's picker, PURE.
 *
 * The caller supplies the options and the write; this component only chooses.
 * Same split `ShareConversationModal`/`ShareConversationFlow` already follow.
 *
 * THE OPTIONS ARE A PROP, AND THE CALLER MUST NOT DERIVE THEM FROM THE LOADED
 * CONVERSATIONS
 * ---------------------------------------------------------------------------
 * A picker derived from the projects that appear in the already-loaded rows is
 * EMPTY for every user who has not grouped anything yet — the exact population
 * this control exists for — and the emptiness looks like a working picker with
 * nothing to offer. (It is not even expressible today: the conversation payload
 * carries no project.) The distinction is asserted in
 * `ConversationProjectPickerFlow.test.tsx`.
 *
 * A RADIO GROUP AND NOT A LIST OF BUTTONS: choosing is separate from
 * committing, so the user can change their mind before the write, and a
 * one-click-per-row list would issue the request on a mis-click. It also gives
 * the picker a real accessible group name.
 *
 * There is deliberately NO "quitar del proyecto" here. Removing a conversation
 * from a project (UC-P3) needs to know which project it is IN, and no endpoint
 * or payload carries that today — see this batch's report.
 *
 * PURE: no hooks beyond React's own, no store reads, no HTTP calls.
 *
 * Spec: personal-projects §el-proyecto-es-estrictamente-personal-y-no-compartible.
 */

import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Spinner } from "@/components/atoms/Spinner";
import type { PersonalProject } from "@/types/api";

export interface AssignConversationToProjectModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  conversationTitle: string;
  /** EVERY project the caller owns. See the header for why not a derived set. */
  projects: PersonalProject[];
  isLoadingProjects?: boolean;
  /**
   * Performs the grouping. Resolves on success (the modal closes); rejects with
   * an `Error` whose message is rendered verbatim. The caller maps HTTP status
   * codes — this component never learns them.
   */
  onAssign: (projectId: string) => Promise<void>;
}

export function AssignConversationToProjectModal({
  open,
  onOpenChange,
  conversationTitle,
  projects,
  isLoadingProjects = false,
  onAssign,
}: AssignConversationToProjectModalProps) {
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const canSubmit = selectedProjectId !== null && !isSubmitting;

  function handleOpenChange(nextOpen: boolean) {
    if (isSubmitting && !nextOpen) return;
    onOpenChange(nextOpen);
  }

  async function handleSubmit() {
    if (!canSubmit || selectedProjectId === null) return;
    setIsSubmitting(true);
    setError(null);
    try {
      await onAssign(selectedProjectId);
      onOpenChange(false);
    } catch (err) {
      setError(
        err instanceof Error && err.message
          ? err.message
          : "No se pudo agregar la conversación al proyecto."
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent closeDisabled={isSubmitting}>
        <DialogHeader>
          <DialogTitle>Agregar a un proyecto</DialogTitle>
          <DialogDescription>
            {`"${conversationTitle}" se agrupa en el proyecto que elijas. Seguí viéndola en tu historial general.`}
          </DialogDescription>
        </DialogHeader>

        {isLoadingProjects && (
          <div className="flex items-center gap-2">
            <Spinner label="Cargando proyectos..." />
            <span className="text-xs text-muted-foreground">Cargando…</span>
          </div>
        )}

        {!isLoadingProjects && projects.length === 0 && (
          <p className="text-sm text-muted-foreground">
            Todavía no tenés proyectos. Creá uno desde la pantalla de Proyectos
            para poder agrupar esta conversación.
          </p>
        )}

        {!isLoadingProjects && projects.length > 0 && (
          <div
            role="radiogroup"
            aria-label="Proyectos"
            className="flex max-h-64 flex-col gap-1 overflow-y-auto"
          >
            {projects.map((project) => (
              <label
                key={project.id}
                className="flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 text-sm text-foreground hover:bg-muted"
              >
                <input
                  type="radio"
                  name="personal-project"
                  value={project.id}
                  checked={selectedProjectId === project.id}
                  onChange={() => setSelectedProjectId(project.id)}
                  disabled={isSubmitting}
                  // `bg-background` is not decoration: `native-control-themed-
                  // background.test.ts` requires every native control to declare
                  // an UNCONDITIONAL themed background, or it falls back to the
                  // user-agent default — a white box on this dark theme.
                  // `accent-accent` paints the checked mark, not the box.
                  className="bg-background accent-accent"
                />
                <span className="truncate">{project.name}</span>
              </label>
            ))}
          </div>
        )}

        {error && (
          <p
            data-testid="assign-conversation-error-message"
            role="alert"
            className="text-sm text-destructive"
          >
            {error}
          </p>
        )}

        <DialogFooter>
          <button
            type="button"
            onClick={() => handleOpenChange(false)}
            disabled={isSubmitting}
            className="rounded-md border border-input px-4 py-2 text-sm font-medium text-foreground shadow-sm hover:bg-muted focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
          >
            Cancelar
          </button>
          <button
            type="button"
            onClick={handleSubmit}
            disabled={!canSubmit}
            aria-busy={isSubmitting}
            className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-accent-foreground shadow-sm hover:bg-accent/90 focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
          >
            {isSubmitting ? "Agregando..." : "Agregar"}
          </button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
