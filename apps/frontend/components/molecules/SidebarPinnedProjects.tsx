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
 * WHY THE ROWS ARE NOT LINKS — A DECLARED GAP, AND ITS REASON HAS CHANGED
 * ------------------------------------------------------------------------
 * There is nowhere for a project row to go YET, but no longer for the reason
 * this comment used to give. It said no API could answer "that project's
 * conversations" because the listing projection had four fields and no
 * `project_id`, and `GET /conversations` filtered only by `collection_id`. That
 * is now FALSE on both counts: the projection carries the grouper and the
 * listing accepts `?project_id=` as an independent filter.
 *
 * What is still missing is the SCREEN. Until it exists the rows stay text: the
 * requirement asks that a pinned project APPEAR in the sidebar and says nothing
 * about it being navigable. And linking every row to `/projects` instead would
 * make each one a no-op the moment the user is already on that screen — the
 * "Nueva consulta" defect this repo reported twice.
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
