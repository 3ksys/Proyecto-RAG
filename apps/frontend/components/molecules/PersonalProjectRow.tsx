/**
 * PersonalProjectRow.tsx — one project on the "Proyectos" screen.
 *
 * PURE. No hooks, no store reads, no HTTP: the panel owns the mutations and
 * hands down two callbacks.
 *
 * IT IS NOT A LINK, AND THAT IS DELIBERATE
 * ------------------------------------------
 * There is no project DETAIL surface to link to, because no API today can
 * populate one: `ConversationSummaryOut` has exactly four fields (`id`,
 * `title`, `updated_at`, `message_count`) and carries no `project_id`, and
 * `GET /conversations` filters only by `collection_id`. So "the conversations
 * of this project" is not derivable client-side, and a card linking to a
 * screen that cannot show its own content would be a dead route. This is
 * recorded as a declared gap, not solved by inventing one.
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
