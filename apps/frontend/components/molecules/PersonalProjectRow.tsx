/**
 * PersonalProjectRow.tsx — one project on the "Proyectos" screen.
 *
 * PURE. No hooks, no store reads, no HTTP: the panel owns the mutations and
 * hands down two callbacks.
 *
 * THE NAME IS A LINK TO `/projects/{id}` — AND THIS FILE'S HEADER USED TO
 * ARGUE THE OPPOSITE
 * ---------------------------------------------------------------------------
 * Two premises died in order, and both are worth keeping written down because
 * each was a good reason at the time. FIRST it was that no API could populate a
 * project detail: the listing projection had four fields and carried no
 * `project_id`, and `GET /conversations` filtered only by `collection_id`. That
 * fell with `el-par-que-uc-p3-necesita-viaja-en-la-respuesta` — the projection
 * carries the grouper and the listing accepts `?project_id=` as a second,
 * independent filter. THEN it was that the SCREEN did not exist, so linking
 * would produce a dead route. That falls here: `app/(app)/projects/[projectId]`
 * is that screen, and it fetches the project-scoped list rather than filtering
 * the whole history client-side, exactly as this header demanded of it.
 *
 * `/projects/{id}` in the FRONT is a personal project. In the API the same path
 * means a COLLECTION (`_resolve_project_id` hands that segment to
 * `rbac.authorize(collection_id=...)`). The two route spaces are disjoint, a
 * decision `app/(app)/projects/page.tsx` already took and documented.
 *
 * THE TWO ICON BUTTONS STAY OUTSIDE THE LINK. Nesting them would make "Fijar"
 * and "Eliminar" navigate as well as act, so pinning would leave the screen on
 * every click. They are siblings of the link inside the row, not children of it.
 *
 * ACCESSIBLE NAMES CARRY THE PROJECT NAME. Three rows on one screen each have
 * a "pin" and a "delete" control, and controls named only "Fijar"/"Eliminar"
 * are indistinguishable to a screen-reader user AND to a test — which is how a
 * test ends up asserting against whichever row happens to be first.
 *
 * Spec: personal-projects
 *   §fijar-proyecto-es-personal-y-observable
 *   §quitar-o-eliminar-no-destruye-conversaciones
 */

import Link from "next/link";
import { Pin, PinOff, Trash2 } from "lucide-react";
import type { PersonalProject } from "@/types/api";

export interface PersonalProjectRowProps {
  project: PersonalProject;
  /** Called with the pin state the user asked for — `false` is a real value. */
  onTogglePin: (pinned: boolean) => void;
  onRequestDelete: () => void;
  /** Disables both controls while a write for THIS row is in flight. */
  isBusy?: boolean;
}

const ICON_BUTTON_CLASSES =
  "rounded-md p-2 text-muted-foreground hover:bg-muted hover:text-foreground " +
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring " +
  "disabled:opacity-60";

export function PersonalProjectRow({
  project,
  onTogglePin,
  onRequestDelete,
  isBusy = false,
}: PersonalProjectRowProps) {
  const PinIcon = project.pinned ? PinOff : Pin;
  const pinLabel = project.pinned
    ? `Dejar de fijar "${project.name}"`
    : `Fijar "${project.name}"`;

  return (
    <li className="flex items-center justify-between gap-4 rounded-lg border border-border bg-card px-4 py-3">
      <Link
        href={`/projects/${project.id}`}
        data-testid="personal-project-name"
        className="min-w-0 truncate rounded-sm text-sm font-medium text-card-foreground hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {project.name}
      </Link>

      <div className="flex shrink-0 items-center gap-1">
        <button
          type="button"
          onClick={() => onTogglePin(!project.pinned)}
          disabled={isBusy}
          aria-label={pinLabel}
          aria-pressed={project.pinned}
          className={ICON_BUTTON_CLASSES}
        >
          <PinIcon className="h-4 w-4" aria-hidden="true" />
        </button>
        <button
          type="button"
          onClick={onRequestDelete}
          disabled={isBusy}
          aria-label={`Eliminar "${project.name}"`}
          className={`${ICON_BUTTON_CLASSES} hover:text-destructive`}
        >
          <Trash2 className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
    </li>
  );
}
