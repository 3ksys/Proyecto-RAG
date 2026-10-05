/**
 * PersonalProjectsPanel.tsx — the "Proyectos" screen's client container.
 *
 * Wires `usePersonalProjects` + the three write hooks + `useCanCreatePersonalProject` to the pure
 * row/modal/dialog components. Lives in `components/organisms` rather than in
 * the route file so the route stays a thin page, matching the shape the rest
 * of this app uses for screens with real state.
 *
 * THE "NUEVO PROYECTO" GATE IS `canCreatePersonalProject` AND NOTHING ELSE
 * ---------------------------------------------------------------------------
 * `crear_proyectos` OR the Admin subject — a predicate of THIS action, not a
 * permission the Admin holds (`canDo` still denies it every platform key; see
 * `lib/auth/canCreatePersonalProject.ts`). Not "does the user already have
 * projects", which would hide the control precisely in the empty state — where
 * it is the only thing to do — and the bug would read as an empty screen rather
 * than as a missing button. Not a role either: the model has no hierarchy, the
 * five platform permissions are independent booleans (`useCan.ts`).
 *
 * The same `canCreate` picks the empty-state copy: without it the screen MUST
 * NOT invite creating, because this user has no button to create with.
 * This is the UI half of a DOUBLE gate — the API half is the same OR in
 * `_can_create_personal_project` on `POST /personal-projects` — and hiding the
 * button is never the security boundary.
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
import { ChevronDown, Plus } from "lucide-react";
import { Spinner } from "@/components/atoms/Spinner";
import { PersonalProjectRow } from "@/components/molecules/PersonalProjectRow";
import { DeletePersonalProjectDialog } from "@/components/molecules/DeletePersonalProjectDialog";
import { NewPersonalProjectModal } from "@/components/organisms/NewPersonalProjectModal";
import { RenamePersonalProjectModal } from "@/components/organisms/RenamePersonalProjectModal";
import { usePersonalProjects } from "@/lib/api/usePersonalProjects";
import { useCreatePersonalProject } from "@/lib/api/useCreatePersonalProject";
import { useUpdatePersonalProject } from "@/lib/api/useUpdatePersonalProject";
import { useDeletePersonalProject } from "@/lib/api/useDeletePersonalProject";
import { useCanCreatePersonalProject } from "@/lib/auth/canCreatePersonalProject";
import type { PersonalProject } from "@/types/api";

export function PersonalProjectsPanel() {
  const canCreate = useCanCreatePersonalProject();
  const projectsQuery = usePersonalProjects();
  const createMutation = useCreatePersonalProject();
  const updateMutation = useUpdatePersonalProject();
  const deleteMutation = useDeletePersonalProject();

  const [isNewProjectOpen, setIsNewProjectOpen] = useState(false);
  // The project pending deletion, not a boolean: the dialog names it, so there
  // is no valid "open without a project" state to represent.
  const [projectPendingDelete, setProjectPendingDelete] =
    useState<PersonalProject | null>(null);
  // Same reasoning for rename (E.14): the modal needs the CURRENT name to
  // pre-fill the field, not just an open/closed flag.
  const [projectPendingRename, setProjectPendingRename] =
    useState<PersonalProject | null>(null);

  // E.1 (`2392:16824`): the "Ordenar por" select is CLIENT-side. `GET
  // /personal-projects` returns a fixed `updated_at DESC` and accepts no
  // ordering parameter (`personal_projects.py:264`) — but `updated_at` DOES
  // travel on every element, precisely the field this repo already learned
  // (the hard way) it must not omit for a client-reproducible order. Only one
  // criterion is designed today (Figma shows a single option), so this is a
  // 1-item select rather than an invented second one.
  const sortedProjects = [...(projectsQuery.data ?? [])].sort(
    (a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
  );
  const projects = sortedProjects;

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

  async function handleRename(name: string) {
    if (!projectPendingRename) return;
    try {
      await updateMutation.mutateAsync({
        projectId: projectPendingRename.id,
        name,
      });
      setProjectPendingRename(null);
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      if (status === 403) {
        throw new Error("No tenés permiso para renombrar este proyecto.");
      }
      throw new Error("No se pudo renombrar el proyecto. Intentá de nuevo.");
    }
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
        <div className="flex items-center gap-2">
          <label
            htmlFor="personal-projects-sort"
            className="text-sm text-muted-foreground"
          >
            Ordenar por:
          </label>
          <div className="relative flex items-center">
            <select
              id="personal-projects-sort"
              value="updated_at_desc"
              onChange={() => {
                /* single criterion today — see the comment above `sortedProjects` */
              }}
              className="block appearance-none rounded-m3-xl border border-input bg-background py-2 pl-3 pr-8 text-sm text-foreground focus:border-ring focus:outline-none focus:ring-1 focus:ring-ring"
            >
              <option value="updated_at_desc">Última actualización</option>
            </select>
            <span className="pointer-events-none absolute right-2 flex items-center text-muted-foreground">
              <ChevronDown className="h-4 w-4" aria-hidden="true" />
            </span>
          </div>
        </div>
        {canCreate && (
          <button
            type="button"
            onClick={() => setIsNewProjectOpen(true)}
            // rebrand-tekiio-ui: the Secondary pair (--accent carries M3 Secondary), not
            // the outlined button E.1 shipped.
            className="flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-label-lg text-accent-foreground hover:bg-accent/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Plus className="h-5 w-5" aria-hidden="true" />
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
          {canCreate
            ? "Todavía no tenés proyectos. Creá uno para agrupar tus conversaciones."
            : "Todavía no tenés proyectos."}
        </p>
      )}

      {projects.length > 0 && (
        // 4 columns on desktop, gap 24 (Figma 2392:16824); fewer below.
        <ul className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {projects.map((project) => (
            <li key={project.id}>
              <PersonalProjectRow
                project={project}
                onTogglePin={(pinned) => handleTogglePin(project, pinned)}
                onRequestDelete={() => setProjectPendingDelete(project)}
                onRequestRename={() => setProjectPendingRename(project)}
                isBusy={
                  updateMutation.isPending &&
                  updateMutation.variables?.projectId === project.id
                }
              />
            </li>
          ))}
        </ul>
      )}

      <NewPersonalProjectModal
        open={isNewProjectOpen}
        onOpenChange={setIsNewProjectOpen}
        onCreate={handleCreate}
      />

      {projectPendingRename && (
        <RenamePersonalProjectModal
          open
          onOpenChange={(nextOpen) => {
            if (!nextOpen) setProjectPendingRename(null);
          }}
          currentName={projectPendingRename.name}
          onRename={handleRename}
        />
      )}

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
