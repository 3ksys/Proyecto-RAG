/**
 * UsersFilterBar.tsx — Pure presentation molecule.
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503,
 * openspec/metrics/figma-migration-ledger.json batch D). The "Rol" filter
 * plus the "Nuevo usuario" button.
 *
 * CORRECTION (identity-authz-and-areas, task 5.9): the "Responsable" dropdown
 * is REMOVED. It filtered a mock-only field invented for this component (no
 * concept named `responsible` exists anywhere) — verified against the real
 * `GET /users` response (`UserManagementRow`, `types/api.ts`): id, email,
 * display_name, status, role, grants. Nothing maps to "Responsable". Keeping
 * a dropdown whose options come from an invented field, now sitting next to
 * a REAL "Rol" filter over REAL data, would be exactly the "mock next to
 * real, indistinguishable" failure mode this task's brief warns about — so it
 * is dropped rather than kept fed by dead data.
 *
 * "Rol": the 5 IMPLEMENTED roles (`ROLE_LABELS`, `lib/auth/roleLabel.ts`) —
 * see `types/users.ts` for why this diverges from the design's 7 role names.
 * A user with no org-scoped grant (`role: "none"`) is not offered as a
 * filterable option here (matches "Rol" always being 5 grantable roles);
 * such a user still appears under "Todos".
 *
 * "Nuevo usuario": disabled ONLY when no `onNewUser` callback is supplied —
 * same contract as before task 5.9's wiring (`UsersPage` now supplies a real
 * handler backed by `useCreateUser`).
 *
 * PURE: no hooks, no store reads, no HTTP calls. `onRoleFilterChange` is a
 * caller-supplied callback — this component owns no state.
 */

import { Plus } from "lucide-react";
import { ROLE_LABELS } from "@/lib/auth/roleLabel";
import type { UserRole } from "@/types/users";

const ALL_ROLES: UserRole[] = ["org_admin", "project_manager", "analyst", "qa", "viewer"];

export interface UsersFilterBarProps {
  roleFilter: UserRole | "all";
  onRoleFilterChange: (value: UserRole | "all") => void;
  /** Omit to keep the "Nuevo usuario" button disabled -- see the header note. */
  onNewUser?: () => void;
}

export function UsersFilterBar({
  roleFilter,
  onRoleFilterChange,
  onNewUser,
}: UsersFilterBarProps) {
  return (
    <div className="flex items-center justify-between gap-6">
      <div className="flex flex-wrap items-end gap-6">
        {/* Rol — client-side role filter over the real GET /users list. */}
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
