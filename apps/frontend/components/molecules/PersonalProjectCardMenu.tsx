/**
 * PersonalProjectCardMenu.tsx — Pure molecule: the project card's kebab
 * dropdown. E.9/E.11/E.12.
 *
 * Figma `2395:20143` (unpinned) / `2395:20546` (pinned) — the same
 * component's two states, "Desfijar"/"Fijar" · "Renombrar" · "Eliminar".
 * Same visual recipe as `ConversationRowMenu.tsx` (the one M3 menu surface
 * already designed in this app): `bg-popover`/`shadow-md`/`rounded-md`,
 * `text-destructive` at rest for "Eliminar" only.
 *
 * Visibility (open/closed) is the CALLER's job — mirrors
 * `ConversationRowMenu.tsx`'s own contract: no `open` prop, no hooks, PURE.
 *
 * Spec: personal-projects
 *   §fijar-proyecto-es-personal-y-observable
 *   §quitar-o-eliminar-no-destruye-conversaciones
 */

import { Pencil, Pin, PinOff, Trash2 } from "lucide-react";

export interface PersonalProjectCardMenuProps {
  /** The project's name — labels the menu for assistive tech, so multiple
   *  cards' menus are distinguishable in the accessibility tree. */
  projectName: string;
  pinned: boolean;
  /** Called with the pin state the user asked for — `false` is a real value. */
  onTogglePin: (pinned: boolean) => void;
  onRename: () => void;
  onDelete: () => void;
}

const MENU_ITEM_CLASSES =
  "flex w-full items-center gap-2 px-3 py-2 text-left text-sm " +
  "hover:bg-accent hover:text-accent-foreground " +
  "focus-visible:outline-none focus-visible:bg-accent focus-visible:text-accent-foreground";

export function PersonalProjectCardMenu({
  projectName,
  pinned,
  onTogglePin,
  onRename,
  onDelete,
}: PersonalProjectCardMenuProps) {
  const PinIcon = pinned ? PinOff : Pin;

  return (
    <div
      role="menu"
      aria-label={`Opciones de "${projectName}"`}
      className="absolute right-0 top-full z-20 mt-1 w-40 rounded-md border border-border bg-popover py-1 text-popover-foreground shadow-md"
    >
      <button
        type="button"
        role="menuitem"
        onClick={() => onTogglePin(!pinned)}
        className={`${MENU_ITEM_CLASSES} text-popover-foreground`}
      >
        <PinIcon className="h-4 w-4" aria-hidden="true" />
        {pinned ? "Desfijar" : "Fijar"}
      </button>
      <button
        type="button"
        role="menuitem"
        onClick={onRename}
        className={`${MENU_ITEM_CLASSES} text-popover-foreground`}
      >
        <Pencil className="h-4 w-4" aria-hidden="true" />
        Renombrar
      </button>
      <button
        type="button"
        role="menuitem"
        onClick={onDelete}
        className={`${MENU_ITEM_CLASSES} text-destructive`}
      >
        <Trash2 className="h-4 w-4" aria-hidden="true" />
        Eliminar
      </button>
    </div>
  );
}
