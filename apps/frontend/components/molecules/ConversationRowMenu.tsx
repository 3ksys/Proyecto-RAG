/**
 * ConversationRowMenu.tsx — Pure presentational dropdown panel for the sidebar
 * conversation row's chevron/kebab menu (F.25).
 *
 * The chevron/kebab affordance is UNDESIGNED in Figma
 * (openspec/changes/archive/figma-conversation-chrome/proposal.md's D1 — "the
 * chevron is not rendered at all", omitted precisely because its dropdown
 * contents were never designed). Visual language is derived instead from the one
 * M3 menu surface that IS designed (a project switcher, "Opciones proyecto"),
 * translated through this repo's existing dark-mode semantic tokens rather than
 * the light-mode hex values Figma exports for it:
 *
 *   surface-container-low -> bg-popover      elevation-3    -> shadow-md
 *   on-surface            -> text-popover-foreground
 *   corner/large           -> rounded-md      label/large 14px -> text-sm
 *   destructive action     -> text-destructive
 *
 * The reference frame's "active row" (tertiary-container background) becomes
 * this menu's hover/focus highlight: solid `bg-accent` + `text-accent-foreground`
 * — an ALREADY-verified >=4.5:1 pair (`token-contrast.test.ts`'s `onColorPairs`,
 * "accent-foreground / accent"), not the subtler `hover:bg-accent/10` tint
 * `UserMenuClient.tsx` uses for its own (non-M3-labelled) dropdown. "Eliminar"
 * keeps `text-destructive` at rest (mirrors `DeleteConfirmDialog.tsx`'s own
 * `text-danger` error copy sitting on the same dark popover surface) and switches
 * to `text-accent-foreground` only while hovered/focused, together with the rest
 * of the row's highlight — never a THIRD, uncovered contrast pair.
 *
 * Visibility (open/closed) is the CALLER's job: the caller conditionally mounts
 * this component, mirroring `UserMenuClient.tsx`'s own
 * `{open && (<div role="menu">...)}` pattern (explicitly required: "reuse
 * UserMenuClient.tsx's dropdown pattern... do not invent a second interaction
 * model for the same affordance"). No `open` prop, no hooks — PURE.
 *
 * Spec: F.25 conversation chevron/kebab menu.
 */

import { Pencil, Trash2 } from "lucide-react";

export interface ConversationRowMenuProps {
  /** The conversation's title — used ONLY to label the menu for assistive tech,
   *  so multiple rows' menus are distinguishable in the accessibility tree. */
  title: string;
  /** Called when "Renombrar" is activated. Does not close the menu itself —
   *  the caller (which owns open/closed state) decides that. */
  onRename: () => void;
  /** Called when "Eliminar" is activated. Same closing contract as onRename. */
  onDelete: () => void;
}

const MENU_ITEM_BASE_CLASSES =
  "flex w-full items-center gap-2 px-3 py-2 text-left text-sm " +
  "hover:bg-accent hover:text-accent-foreground " +
  "focus-visible:outline-none focus-visible:bg-accent focus-visible:text-accent-foreground";

export function ConversationRowMenu({ title, onRename, onDelete }: ConversationRowMenuProps) {
  return (
    <div
      role="menu"
      aria-label={`Opciones de "${title}"`}
      className="absolute right-0 top-full z-20 mt-1 w-40 rounded-md border border-border bg-popover py-1 text-popover-foreground shadow-md"
    >
      <button
        type="button"
        role="menuitem"
        onClick={onRename}
        className={`${MENU_ITEM_BASE_CLASSES} text-popover-foreground`}
      >
        <Pencil className="h-4 w-4" aria-hidden="true" />
        Renombrar
      </button>
      <button
        type="button"
        role="menuitem"
        onClick={onDelete}
        className={`${MENU_ITEM_BASE_CLASSES} text-destructive`}
      >
        <Trash2 className="h-4 w-4" aria-hidden="true" />
        Eliminar
      </button>
    </div>
  );
}
