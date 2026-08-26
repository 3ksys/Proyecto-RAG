/**
 * lib/auth/roleLabel.ts — Spanish display label for the user's RBAC role.
 *
 * Maps EXACTLY the five roles the backend issues (mirrors `enums.py` /
 * `application/services/rbac.py`, PRD §3.1) to a display string. Figma's
 * "Rol: Soporte técnico" is mock copy, not a sixth role — the real role from claims
 * renders through this map; an unrecognized role never falls through to that string
 * (design.md Decision 4, open question "Rol: Soporte técnico").
 *
 * PROJECT-SCOPED SEMANTICS (product decision, 4R follow-up correction — finding F1):
 * "Rol: X" is the user's role IN THE PROJECT THEY ARE CURRENTLY VIEWING, not a global
 * identity attribute. Concretely:
 *   - `activeProjectId` set -> the role for THAT project only, after a membership
 *     check identical to `canDo`'s (`useCan.ts`, AD-B6-4 defense in depth — a JWT can
 *     carry `roles[pid]` for a project the user is not a member of; the backend denies
 *     it with 403). NEVER falls back to another project's role: if the user has no
 *     verified role in the project being viewed, the label is omitted.
 *   - `activeProjectId` null (the `inicio` screen has no active project by design) ->
 *     falls back to the user's single VERIFIED membership (same membership check).
 *     Zero or more than one verified membership omits the label.
 *
 * Consumed by `AppTopBarClient` (Fase 6) with `claims` + `activeProjectId`; the result
 * (a plain `string | null`) is then passed down to the pure `UserIdentityBlock` as a
 * PROP named `roleLabel` — that molecule never imports or calls this function itself
 * (it stays free of hooks/store reads, the purity boundary `AppSidebar`/
 * `AppSidebarClient` also follow).
 *
 * `"none"` (identity-authz-and-areas, task 5.9): the "Usuarios" admin listing's
 * `GET /users` returns this value for a user with no org-scoped grant at all
 * (`_role_for_grants`, `api/routers/users.py`) — a real, reachable value this map
 * needs a label for now that `UserTableRow.tsx` renders REAL rows instead of mock
 * ones (every mock fixture always had a real 5-role value, so this case never came
 * up before).
 */

import type { Claims } from "@/types/api";

/**
 * Exported (additive — was module-private) so the "Usuarios" mock module
 * (ledger batch D, `lib/users/mockUsers.ts`) can reuse the EXACT SAME role-key
 * -> Spanish-label mapping instead of re-declaring a second copy that could
 * drift — the same additive-export idiom `SourceList.tsx` already established
 * for `getStatusConfig`. Zero behavior change for `roleLabel()` below, which
 * reads the same const it always did.
 */
export const ROLE_LABELS: Record<string, string> = {
  org_admin: "Administrador",
  project_manager: "Gerente de proyecto",
  analyst: "Analista",
  qa: "QA",
  viewer: "Lector",
  none: "Sin rol",
};

/**
 * Resolve the Spanish display label for the user's role in the project they are
 * CURRENTLY VIEWING.
 *
 * `activeProjectId` set: a membership-checked role lookup for that project only — never
 * a cross-project fallback. `activeProjectId` null (e.g. `inicio`): the user's single
 * verified membership, membership-checked the same way. Anything else (an active
 * project with no verified role, or zero/multiple verified memberships when none is
 * selected, or an unrecognized role) resolves to `null`. Never invents a role the
 * backend didn't issue.
 */
export function roleLabel(claims: Claims | null, activeProjectId: string | null): string | null {
  if (!claims) return null;

  if (activeProjectId) {
    // Mirror `canDo`'s membership-before-role check (useCan.ts): never trust a role
    // entry for a project the user isn't a member of.
    if (!claims.project_ids.includes(activeProjectId)) return null;

    const role = claims.roles[activeProjectId];
    return role ? ROLE_LABELS[role] ?? null : null;
  }

  // No active project selected: fall back to the single membership the user actually
  // holds, membership-checked the same way — never a role for a project they don't
  // belong to.
  const verifiedRoles = claims.project_ids
    .filter((projectId) => claims.roles[projectId])
    .map((projectId) => claims.roles[projectId]);

  if (verifiedRoles.length === 1) {
    return ROLE_LABELS[verifiedRoles[0]] ?? null;
  }

  return null;
}
