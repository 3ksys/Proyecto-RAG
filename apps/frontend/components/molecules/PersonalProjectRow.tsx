/**
 * PersonalProjectRow.tsx — one project on the "Proyectos" screen.
 *
 * PURE. No hooks, no store reads, no HTTP: the panel owns the mutations and
 * hands down two callbacks.
 *
 * IT IS NOT A LINK, AND THE REASON HAS CHANGED — READ THIS BEFORE RE-DERIVING
 * THE OLD ONE
 * ---------------------------------------------------------------------------
 * It USED to be that no API could populate a project detail: the listing
 * projection had four fields and carried no `project_id`, and
 * `GET /conversations` filtered only by `collection_id`. THAT PREMISE IS NOW
 * FALSE. The projection carries `project_id`, and `GET /conversations` accepts
 * `?project_id=` as a second, independent filter (`conversation-endpoints`
 * §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad), so
 * "the conversations of this project" IS answerable in one bounded request.
 *
 * The row stays text because the DETAIL SCREEN does not exist yet, not because
 * the data is unreachable. Linking to a route that has no page is still a dead
 * route. When that screen lands it MUST fetch the project-scoped list rather
 * than filter the whole history client-side: `limit` has a hard maximum of 100
 * and there is no cursor pagination, so client filtering would start omitting
 * conversations in silence.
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
      <span
        data-testid="personal-project-name"
        className="min-w-0 truncate text-sm font-medium text-card-foreground"
      >
        {project.name}
      </span>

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
