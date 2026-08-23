/**
 * UsersFilterBar.tsx — Pure presentation molecule.
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503,
 * openspec/metrics/figma-migration-ledger.json batch D). The filter group
 * ("Rol" + "Responsable") plus the "Nuevo usuario" button.
 *
 * VERIFIED against the design context dump directly (not assumed from the
 * briefing, which named "Todos / Rol / Responsable" as if there were a
 * standalone "Todos" chip): there is NO standalone "Todos" filter chip. The
 * frame has exactly 2 dropdown "Text field" controls — "Rol"
 * (node I943:23517;...) and "Responsable" (node I943:23518;...) — each
 * independently showing "Todos" as ITS OWN current value. Same shape as the
 * sibling `SourcesFilterBar.tsx` ("Proyecto"/"Estado"), and rendered the same
 * simplified way: a plain `<label>` + `<select>` rather than the Material
 * text-field box, which is the exact simplification that component already
 * applied to the analogous Figma markup.
 *
 * "Rol": the 5 IMPLEMENTED roles (`ROLE_LABELS`, `lib/auth/roleLabel.ts`) —
 * see `types/users.ts` for why this diverges from the design's 7 role names.
 *
 * "Responsable": `responsibleOptions` is caller-supplied (mirrors
 * `SourcesFilterBar.tsx`'s `projectIds`/`projectNames` props) so this
 * component stays pure — it does not import mock data itself.
 *
 * "Nuevo usuario": disabled ONLY when no `onNewUser` callback is supplied.
 * The original version was unconditionally disabled because no create-user modal
 * existed; that reason expired when `NewUserModal` (ledger D.3) landed, so leaving
 * it hard-disabled would have kept a built modal unreachable and called it correct.
 *
 * The contract stays honest rather than merely enabled: a control with nothing real
 * to do must still LOOK and BEHAVE disabled, so the disabled state now tracks the
 * ABSENCE OF A HANDLER instead of a hardcoded flag. Same principle as before — same rationale as
 * `SourceTableRow.tsx`'s `SyncToggle`/`UserTableRow.tsx`'s arrow_forward
 * action: a control with nothing real to do must also LOOK and BEHAVE
 * disabled, not fire a silent no-op. Styling reuses "Nueva fuente"'s exact
 * recipe: `bg-accent`/`text-accent-foreground` — this repo labels `--accent`
 * as M3 "Secondary" and `--secondary` as M3 "Secondary Container" (see
 * `app/globals.css`'s header; the Figma button here uses the same
 * Secondary/On-Secondary role pair as "Nueva fuente").
 *
 * PURE: no hooks, no store reads, no HTTP calls. `onRoleFilterChange` /
 * `onResponsibleFilterChange` are caller-supplied callbacks — this component
 * owns no state.
 */

import { Plus } from "lucide-react";
import { ROLE_LABELS } from "@/lib/auth/roleLabel";
import type { UserRole } from "@/types/users";

const ALL_ROLES: UserRole[] = ["org_admin", "project_manager", "analyst", "qa", "viewer"];

export interface UsersFilterBarProps {
  roleFilter: UserRole | "all";
  onRoleFilterChange: (value: UserRole | "all") => void;
  responsibleFilter: string | "all";
  onResponsibleFilterChange: (value: string | "all") => void;
  responsibleOptions: string[];
  /** Omit to keep the "Nuevo usuario" button disabled -- see the header note. */
  onNewUser?: () => void;
}

export function UsersFilterBar({
  roleFilter,
  onRoleFilterChange,
  responsibleFilter,
  onResponsibleFilterChange,
  responsibleOptions,
  onNewUser,
}: UsersFilterBarProps) {
  return (
    <div className="flex items-center justify-between gap-6">
      <div className="flex flex-wrap items-end gap-6">
        {/* Rol — client-side role filter over the mock list. */}
        <div className="flex flex-col gap-1">
          <label htmlFor="users-filter-role" className="text-xs text-muted-foreground">
            Rol
          </label>
          <select
            id="users-filter-role"
            aria-label="Rol"
            value={roleFilter}
            onChange={(e) =>
              onRoleFilterChange(
                e.target.value === "all" ? "all" : (e.target.value as UserRole)
              )
            }
            className="rounded-md border border-input bg-background px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          >
            <option value="all">Todos</option>
            {ALL_ROLES.map((role) => (
              <option key={role} value={role}>
                {ROLE_LABELS[role]}
              </option>
            ))}
          </select>
        </div>

        {/* Responsable — client-side filter over a mock-only field (see module docstring). */}
        <div className="flex flex-col gap-1">
          <label htmlFor="users-filter-responsible" className="text-xs text-muted-foreground">
            Responsable
          </label>
          <select
            id="users-filter-responsible"
            aria-label="Responsable"
            value={responsibleFilter}
            onChange={(e) => onResponsibleFilterChange(e.target.value)}
            className="rounded-md border border-input bg-background px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          >
            <option value="all">Todos</option>
            {responsibleOptions.map((responsible) => (
              <option key={responsible} value={responsible}>
                {responsible}
              </option>
            ))}
          </select>
        </div>
      </div>

      <button
        type="button"
        onClick={onNewUser}
        disabled={!onNewUser}
        title={
          onNewUser ? undefined : "Disponible cuando el alta de usuarios esté implementada."
        }
        className="flex items-center gap-2 rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-accent-foreground disabled:cursor-not-allowed disabled:opacity-60"
      >
        <Plus className="size-5" aria-hidden="true" />
        Nuevo usuario
      </button>
    </div>
  );
}
