/**
 * ConversationProjectPickerMenu.tsx — Pure molecule: submenu of personal
 * projects hanging off a conversation's kebab menu.
 *
 * D.6 (Figma `2408:32656`, "Opciones agregar proyectos", 232px). REPLACES
 * `AssignConversationToProjectModal`'s Dialog + `role="radiogroup"` +
 * Cancelar/Confirmar footer with a MENU — clicking a project name commits
 * immediately, the same interaction model `ConversationRowMenu`'s own items
 * already use. This is a change of INTERACTION PATTERN only:
 * `ConversationProjectPickerFlow` still wires the same
 * `usePersonalProjects()` + `useAssignConversationToProject()` pair, and the
 * picker still offers EVERY project the caller owns — never a set derived
 * from the conversations already loaded (see the flow's own header for why
 * that derivation is the wrong one).
 *
 * ARIA: `role="menu"` + one `role="menuitem"` button per project, NOT
 * `role="radiogroup"` + `role="radio"` — a submenu commits per click, it does
 * not hold a pending selection to confirm later.
 *
 * PURE: no hooks beyond none, no store reads, no HTTP calls. Whether the caller
 * may create a project arrives as the REQUIRED `canCreate` prop, so a call site
 * that forgets it is a typecheck error rather than a copy that silently invites
 * a user who has no "Nuevo proyecto" button.
 *
 * Spec: personal-projects §el-proyecto-es-estrictamente-personal-y-no-compartible,
 * §crear-proyecto-nace-personal-y-esta-gateado-por-permiso (empty-state copy).
 */

import { Loader2 } from "lucide-react";
import type { PersonalProject } from "@/types/api";

export interface ConversationProjectPickerMenuProps {
  conversationTitle: string;
  /** EVERY project the caller owns. See the header for why not a derived set. */
  projects: PersonalProject[];
  isLoadingProjects?: boolean;
  /**
   * `canCreatePersonalProject` of the caller. Picks the empty-state copy: without
   * it the menu MUST NOT invite creating a project. REQUIRED on purpose.
   */
  canCreate: boolean;
  /**
   * The project id currently being assigned, or `null` when idle. Disables
   * every item while a request is in flight, so a second click cannot fire a
   * second request for the same conversation.
   */
  pendingProjectId: string | null;
  /** Rendered as an inline `role="alert"` row when non-null. */
  error: string | null;
  onSelect: (projectId: string) => void;
}

const MENU_ITEM_CLASSES =
  "flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-popover-foreground " +
  "hover:bg-accent hover:text-accent-foreground " +
  "focus-visible:outline-none focus-visible:bg-accent focus-visible:text-accent-foreground " +
  "disabled:pointer-events-none disabled:opacity-60";

export function ConversationProjectPickerMenu({
  conversationTitle,
  projects,
  isLoadingProjects = false,
  canCreate,
  pendingProjectId,
  error,
  onSelect,
}: ConversationProjectPickerMenuProps) {
  return (
    <div
      role="menu"
      aria-label={`Agregar "${conversationTitle}" a un proyecto`}
      className="absolute right-0 top-full z-20 mt-1 w-[232px] rounded-md border border-border bg-popover py-1 text-popover-foreground shadow-md"
    >
      {isLoadingProjects && (
        <div className="flex items-center gap-2 px-3 py-2 text-xs text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          Cargando…
        </div>
      )}

      {!isLoadingProjects && projects.length === 0 && (
        <p className="px-3 py-2 text-xs text-muted-foreground">
          {canCreate
            ? "Todavía no tenés proyectos. Creá uno desde la pantalla de Proyectos para poder agrupar esta conversación."
            : "Todavía no tenés proyectos para agrupar esta conversación."}
        </p>
      )}

      {!isLoadingProjects &&
        projects.map((project) => (
          <button
            key={project.id}
            type="button"
            role="menuitem"
            onClick={() => onSelect(project.id)}
            disabled={pendingProjectId !== null}
            aria-busy={pendingProjectId === project.id}
            className={MENU_ITEM_CLASSES}
          >
            <span className="truncate">{project.name}</span>
          </button>
        ))}

      {error && (
        <p role="alert" className="px-3 py-2 text-xs text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
