/**
 * usersFilter.ts — pure client-side filtering for the "Usuarios" table (Figma
 * migration ledger D.1).
 *
 * There is no backend at all for this module (no `users.py` router anywhere in
 * `apps/backend/src/mobeats_kb/api/routers/`), so both the "Rol" and
 * "Responsable" dropdowns filter the mock, already-in-memory list in the same
 * spirit `lib/sourcesFilter.ts` filters the real fetched list: pure and total
 * — no input (including an empty array) throws or returns `undefined`.
 */

import type { UserRecord, UserRole } from "@/types/users";

export function filterUsersByRoleAndResponsible(
  users: UserRecord[],
  roleFilter: UserRole | "all",
  responsibleFilter: string | "all"
): UserRecord[] {
  return users.filter((user) => {
    const matchesRole = roleFilter === "all" || user.role === roleFilter;
    const matchesResponsible =
      responsibleFilter === "all" || user.responsible === responsibleFilter;
    return matchesRole && matchesResponsible;
  });
}
