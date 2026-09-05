/**
 * PersonalProjectsPanel.tsx — the "Proyectos" screen's client container.
 *
 * Wires `usePersonalProjects` + the three write hooks + `useCan` to the pure
 * row/modal/dialog components. Lives in `components/organisms` rather than in
 * the route file so the route stays a thin page, matching the shape the rest
 * of this app uses for screens with real state.
 *
 * THE "NUEVO PROYECTO" GATE IS `useCan("crear_proyectos")` AND NOTHING ELSE
 * ---------------------------------------------------------------------------
 * Not "does the user already have projects", which would hide the control
 * precisely in the empty state — where it is the only thing to do — and the
 * bug would read as an empty screen rather than as a missing button. Not a
 * role either: the model has no hierarchy, the five platform permissions are
 * independent booleans (`useCan.ts`).
 *
 * `"crear_proyectos"` is a literal of the `PlatformPermission` union, so a typo
 * is a typecheck error rather than a control that silently disappears forever.
 * This is the UI half of a DOUBLE gate — the API half is `require_scope(
 * "crear_proyectos")` on `POST /personal-projects` — and hiding the button is
 * never the security boundary.
 *
 * NO NAVIGATION IN ANY MUTATION CALLBACK, AND NOT BY OMISSION
 * -------------------------------------------------------------
 * Create and delete both stay on this screen. There is nowhere to navigate TO
 * because the per-project detail SCREEN does not exist yet — no longer because
 * the data is unreachable: `GET /conversations?project_id=` now answers exactly
 * that question in one bounded request, and the conversation payload carries
 * its grouper (see `PersonalProjectRow.tsx` for the full correction).
 * Component-scoped effects that DO exist — closing the modal, clearing the
 * pending row — go in the PER-CALL `onSuccess` of `mutate()`, which dies with
 * this component, never in the hooks' own `onSuccess`, which outlives it.
 *
 * Spec: personal-projects (list, create, pin, delete).
 */

"use client";

import { useState } from "react";
import { Spinner } from "@/components/atoms/Spinner";
import { PersonalProjectRow } from "@/components/molecules/PersonalProjectRow";
import { DeletePersonalProjectDialog } from "@/components/molecules/DeletePersonalProjectDialog";
import { NewPersonalProjectModal } from "@/components/organisms/NewPersonalProjectModal";
import { usePersonalProjects } from "@/lib/api/usePersonalProjects";
import { useCreatePersonalProject } from "@/lib/api/useCreatePersonalProject";
import { useUpdatePersonalProject } from "@/lib/api/useUpdatePersonalProject";
import { useDeletePersonalProject } from "@/lib/api/useDeletePersonalProject";
import { useCan } from "@/lib/auth/useCan";
import type { PersonalProject } from "@/types/api";

export function PersonalProjectsPanel() {
  const canCreate = useCan("crear_proyectos");
  const projectsQuery = usePersonalProjects();
  const createMutation = useCreatePersonalProject();
  const updateMutation = useUpdatePersonalProject();
  const deleteMutation = useDeletePersonalProject();

  const [isNewProjectOpen, setIsNewProjectOpen] = useState(false);
  // The project pending deletion, not a boolean: the dialog names it, so there
  // is no valid "open without a project" state to represent.
  const [projectPendingDelete, setProjectPendingDelete] =
    useState<PersonalProject | null>(null);

  const projects = projectsQuery.data ?? [];

  /**
   * Maps the endpoint's status codes to copy the modal renders verbatim, so
   * the modal never learns about HTTP. `.status` is read via a STRUCTURAL cast
   * — `components/` MUST NOT import `lib/api/client.ts`, including type-only
   * imports (the boundary `ConversationDeleteFlow.tsx` documents).
   */
  async function handleCreate(name: string) {
    try {
      await createMutation.mutateAsync({ name });
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      if (status === 403) {
        throw new Error("No tenés permiso para crear proyectos.");
      }
      throw new Error("No se pudo crear el proyecto. Intentá de nuevo.");
    }
  }

  function handleTogglePin(project: PersonalProject, pinned: boolean) {
    updateMutation.mutate({ projectId: project.id, pinned });
  }

  function handleConfirmDelete() {
    if (!projectPendingDelete) return;
    deleteMutation.mutate(
      { projectId: projectPendingDelete.id },
      {
        // PER-CALL `onSuccess`: it dies with this component. The hook's own
        // `onSuccess` (invalidation) must stay component-independent.
        onSuccess: () => setProjectPendingDelete(null),
      }
    );
  }

  const isTimeout =
    (deleteMutation.error as { timeout?: boolean } | null)?.timeout === true;

  return (
    <section className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-4">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
          Tus proyectos
        </h2>
        {canCreate && (
          <button
            type="button"
            onClick={() => setIsNewProjectOpen(true)}
            className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-accent-foreground shadow-sm hover:bg-accent/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Nuevo proyecto
          </button>
        )}
      </div>

      {projectsQuery.isLoading && (
        <div className="flex items-center gap-2 rounded-lg border border-border bg-card p-4">
          <Spinner label="Cargando proyectos..." />
          <span className="text-xs text-muted-foreground">Cargando…</span>
        </div>
      )}

      {!projectsQuery.isLoading && projectsQuery.isError && (
        <p
          role="alert"
          className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive"
        >
          No pudimos cargar tus proyectos. Intentá de nuevo más tarde.
        </p>
      )}

      {!projectsQuery.isLoading && !projectsQuery.isError && projects.length === 0 && (
        <p className="rounded-lg border border-border bg-card p-4 text-sm text-muted-foreground">
          Todavía no tenés proyectos. Creá uno para agrupar tus conversaciones.
        </p>
      )}

      {projects.length > 0 && (
        <ul className="flex flex-col gap-2">
          {projects.map((project) => (
            <PersonalProjectRow
              key={project.id}
              project={project}
              onTogglePin={(pinned) => handleTogglePin(project, pinned)}
              onRequestDelete={() => setProjectPendingDelete(project)}
              isBusy={
                updateMutation.isPending &&
                updateMutation.variables?.projectId === project.id
              }
            />
          ))}
        </ul>
      )}

      <NewPersonalProjectModal
        open={isNewProjectOpen}
        onOpenChange={setIsNewProjectOpen}
        onCreate={handleCreate}
      />

      {projectPendingDelete && (
        <DeletePersonalProjectDialog
          open
          projectName={projectPendingDelete.name}
          onConfirm={handleConfirmDelete}
          onOpenChange={(nextOpen) => {
            if (!nextOpen) setProjectPendingDelete(null);
          }}
          isPending={deleteMutation.isPending}
          hasError={deleteMutation.isError}
          isTimeout={isTimeout}
        />
      )}
    </section>
  );
}
