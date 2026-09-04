/**
 * SidebarPinnedProjects.tsx — the sidebar's "PROYECTOS" section.
 *
 * PURE. The caller (`AppSidebarClient`) reads the hook and filters; this
 * component renders exactly what it is handed, in the order it is handed.
 *
 * A SECTION, NOT A THIRD MODULE. §6.3.5 of the requirement describes the
 * sidebar listing projects under a "PROYECTOS" heading; `MODULE_REGISTRY`
 * keeps its two entries, and turning this into a module would change the icon
 * rail on every route.
 *
 * WHY THE ROWS ARE NOT LINKS — A DECLARED GAP, NOT AN OVERSIGHT
 * ---------------------------------------------------------------
 * There is nowhere for a project row to go today. A project view would list
 * that project's conversations, and no API can answer that:
 * `ConversationSummaryOut` has exactly four fields (`id`, `title`,
 * `updated_at`, `message_count`) and carries no `project_id`, while
 * `GET /conversations` filters only by `collection_id` (the COLLECTION axis,
 * a different thing). Linking every row to `/projects` instead would make each
 * one a no-op the moment the user is already on that screen — the "Nueva
 * consulta" defect this repo reported twice. So the rows are text: the
 * requirement asks that a pinned project APPEAR in the sidebar, and it says
 * nothing about it being navigable.
 *
 * IT DOES NOT RE-ORDER. §7.4 puts the ordering criterion BETWEEN pinned
 * projects out of scope and forbids inventing one in apply.
 *
 * Spec: personal-projects §fijar-proyecto-es-personal-y-observable.
 */

import type { PersonalProject } from "@/types/api";

export interface SidebarPinnedProjectsProps {
  /** Already filtered to the pinned ones, already ordered. */
  projects: PersonalProject[];
  className?: string;
}

export function SidebarPinnedProjects({
  projects,
  className,
}: SidebarPinnedProjectsProps) {
  return (
    <section
      aria-labelledby="sidebar-projects-heading"
      className={className}
    >
      <h2
        id="sidebar-projects-heading"
        className="px-6 pb-2 pt-5 text-xs font-semibold uppercase tracking-wide text-muted-foreground"
      >
        PROYECTOS
      </h2>

      {projects.length === 0 ? (
        <p className="px-6 pb-2 text-sm text-muted-foreground">
          Fijá un proyecto para verlo acá.
        </p>
      ) : (
        <ul className="flex flex-col px-3">
          {projects.map((project) => (
            <li
              key={project.id}
              data-testid="sidebar-pinned-project"
              className="truncate rounded-md px-3 py-2 text-sm text-nav-foreground"
            >
              {project.name}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
