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
 * THE ROWS ARE LINKS TO `/projects/{id}` — THE DECLARED GAP IS CLOSED
 * ---------------------------------------------------------------------
 * This block used to explain why they were plain text, and the explanation
 * changed twice before it expired. First it said no API could answer "that
 * project's conversations"; that became false when the projection grew
 * `project_id` and the listing gained `?project_id=`. Then it said the SCREEN
 * did not exist, which was true until `app/(app)/projects/[projectId]` landed.
 * Both premises are now dead, and pinning exists precisely so a project is
 * reachable from anywhere.
 *
 * A same-URL navigation here is a NO-OP, and that is FINE — it is not the
 * "Nueva consulta" defect this repo reported twice. That one was an ACTION
 * whose entire job was resetting panel state, which a `<Link>` to the current
 * URL never triggers. The detail screen derives everything it shows from its
 * route segment and its two queries, so arriving at the page you are already on
 * leaves it in exactly the state it should be in. The old comment's own
 * counter-example was different again: linking every row to the SHARED
 * `/projects` list, which would make all of them the same dead target.
 *
 * No active-route treatment is passed in, deliberately. Adding one would mean
 * threading `usePathname()` through `AppSidebarClient` and `AppSidebar` for a
 * highlight §7.4 does not ask for, and this component's contract is to render
 * exactly what it is handed.
 *
 * IT DOES NOT RE-ORDER. §7.4 puts the ordering criterion BETWEEN pinned
 * projects out of scope and forbids inventing one in apply.
 *
 * Spec: personal-projects §fijar-proyecto-es-personal-y-observable.
 */

import Link from "next/link";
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
        className="px-6 pb-2 pt-5 text-label-md font-semibold uppercase text-input"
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
            <li key={project.id} data-testid="sidebar-pinned-project">
              <Link
                href={`/projects/${project.id}`}
                className="flex min-h-9 items-center truncate rounded-md px-3 py-2 text-label-lg text-muted-foreground hover:bg-accent/10 hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {project.name}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
