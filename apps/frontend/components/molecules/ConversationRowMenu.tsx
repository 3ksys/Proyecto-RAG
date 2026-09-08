/**
 * ConversationRowMenu.tsx — Pure presentational dropdown panel for the sidebar
 * conversation row's chevron/kebab menu (F.25/F.30).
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
 * CORRECTION (identity-authz-and-areas, task 5.9, F.30): the ledger's own
 * major correction (`figma-migration-ledger.json:151`) found the real Figma
 * design for THIS menu shows "Renombrar" + "Compartir" — it was mislabeled
 * as "Opciones proyecto" (the same component name carries at least three
 * unrelated menus in that file). "Eliminar" stays: the user explicitly asked
 * for hard delete, and the endpoint already shipped with its own
 * authorization and tests. "Compartir" is added as the SECOND item, ahead of
 * the destructive "Eliminar" — `text-popover-foreground` at rest (NOT
 * `text-destructive`: sharing successfully is not an error, same reasoning
 * `Toast.tsx` uses `role="status"` rather than `role="alert"`).
 *
 * Spec: F.25/F.30 conversation chevron/kebab menu.
 */

import { FolderMinus, FolderPlus, Pencil, Share2, Trash2 } from "lucide-react";

export interface ConversationRowMenuProps {
  /** The conversation's title — used ONLY to label the menu for assistive tech,
   *  so multiple rows' menus are distinguishable in the accessibility tree. */
  title: string;
  /**
   * The personal project this conversation is grouped in, `null` when it is not
   * grouped. It is what decides whether "Quitar del proyecto" is OFFERED at
   * all (UC-P3).
   *
   * `string | null` AND REQUIRED, never optional. An optional prop would make a
   * caller that FORGOT to pass it indistinguishable from a row that genuinely
   * is not grouped, and the offer would then silently disappear for every
   * grouped row — a capability loss that compiles. The contract behind it is
   * required for exactly the same reason (`types/api.ts`, `Conversation`).
   *
   * NOT an area, and MUST NOT be rendered or used to derive an area label: a
   * personal project is the owner's grouper and it spans areas.
   */
  projectId: string | null;
  /** Called when "Renombrar" is activated. Does not close the menu itself —
   *  the caller (which owns open/closed state) decides that. */
  onRename: () => void;
  /**
   * Called when "Agregar a proyecto" is activated (UC-P2). Same closing
   * contract as onRename.
   *
   * Sits between "Renombrar" and "Compartir" on purpose: the first two are
   * PERSONAL operations on the caller's own row, "Compartir" is the only one
   * that leaves the caller, and "Eliminar" stays last as the destructive one.
   * It is an ADDITION to a Figma-designed menu whose frame predates personal
   * projects — declared here rather than left as an unexplained fourth item.
   */
  onAddToProject: () => void;
  /**
   * Called when "Quitar del proyecto" is activated (UC-P3). Same closing
   * contract as onRename.
   *
   * Sits immediately after "Agregar a proyecto" because they are the SAME axis
   * — grouping — and both stay ahead of "Compartir", the only item that leaves
   * the caller, and of the destructive "Eliminar". It is rendered ONLY for a
   * grouped row, so this callback is unreachable for an ungrouped one; it is
   * still required rather than optional, so a caller cannot mount the grouped
   * variant with no handler and produce a dead menu item.
   */
  onRemoveFromProject: () => void;
  /** Called when "Compartir" is activated. Same closing contract as onRename. */
  onShare: () => void;
  /** Called when "Eliminar" is activated. Same closing contract as onRename. */
  onDelete: () => void;
  /**
   * Whether the caller's subject holds the named permission
   * `compartir_conversaciones` (level-access-grants
   * §gating-de-controles-por-permiso-en-dos-capas, UC-R5).
   *
   * `false` MUST NOT render "Compartir" AT ALL -- not disabled, not
   * CSS-hidden, per the requirement's own wording ("no debe estar disponible
   * en la UI"). REQUIRED and not optional, same reasoning as `projectId`
   * above: an optional prop a caller forgot to pass would default to
   * `undefined`, which is falsy and would silently hide the action for every
   * row rather than fail loud. The caller resolves the permission itself
   * (`useCan("compartir_conversaciones")`) and passes the boolean down, so
   * this component keeps its "no hooks" contract.
   */
  canShare: boolean;
}

const MENU_ITEM_BASE_CLASSES =
  "flex w-full items-center gap-2 px-3 py-2 text-left text-sm " +
  "hover:bg-accent hover:text-accent-foreground " +
  "focus-visible:outline-none focus-visible:bg-accent focus-visible:text-accent-foreground";

export function ConversationRowMenu({
  title,
  projectId,
  onRename,
  onAddToProject,
  onRemoveFromProject,
  onShare,
  onDelete,
  canShare,
}: ConversationRowMenuProps) {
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
        onClick={onAddToProject}
        className={`${MENU_ITEM_BASE_CLASSES} text-popover-foreground`}
      >
        <FolderPlus className="h-4 w-4" aria-hidden="true" />
        Agregar a proyecto
      </button>
      {/*
        UC-P3. Rendered only for a GROUPED row, and that condition is the
        requirement: *"La UI MUST ofrecer 'quitar' SOLO sobre una conversacion
        agrupada, y MUST NOT ofrecerla sobre una que no lo esta."* Offering it
        unconditionally would put an action on screen whose request the server
        answers with a 404, and the person would have no way to tell that from a
        broken feature.

        `projectId !== null` and not a truthiness check: the empty string is not
        a state this field can hold, and a truthy test would quietly treat a
        future `""` as ungrouped instead of failing.

        `text-popover-foreground`, NOT `text-destructive`: ungrouping destroys
        nothing — the conversation stays in the general history — and the
        destructive token would teach the user the opposite of what the
        confirmation dialog says.
      */}
      {projectId !== null && (
        <button
          type="button"
          role="menuitem"
          onClick={onRemoveFromProject}
          className={`${MENU_ITEM_BASE_CLASSES} text-popover-foreground`}
        >
          <FolderMinus className="h-4 w-4" aria-hidden="true" />
          Quitar del proyecto
        </button>
      )}
      {/*
        level-access-grants §gating-de-controles-por-permiso-en-dos-capas
        (UC-R5): `compartir_conversaciones` off MUST NOT render this control
        at all -- not disabled, not CSS-hidden. `canShare` is REQUIRED so a
        caller cannot forget to resolve the permission and get a silently
        hidden action instead of a type error.
      */}
      {canShare && (
        <button
          type="button"
          role="menuitem"
          onClick={onShare}
          className={`${MENU_ITEM_BASE_CLASSES} text-popover-foreground`}
        >
          <Share2 className="h-4 w-4" aria-hidden="true" />
          Compartir
        </button>
      )}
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
