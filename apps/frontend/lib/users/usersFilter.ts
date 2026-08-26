/**
 * usersFilter.ts — pure client-side "Rol" filtering for the "Usuarios" table
 * (Figma migration ledger D.1; real backend wiring in identity-authz-and-areas,
 * task 5.9).
 *
 * `GET /users` has no `?role=` query param, so filtering stays client-side over
 * the already-fetched list (`useUsers`), same shape `lib/sourcesFilter.ts`
 * already established for its own client-side filters: pure and total — no
 * input (including an empty array) throws or returns `undefined`.
 *
 * CORRECTION (task 5.9): the "Responsable" filter is REMOVED along with the
 * `responsible` field — verified against the real `GET /users` response
 * (`UserManagementRow`, `types/api.ts`): no such concept exists on the backend.
 * `filterUsersByRoleAndResponsible` is renamed to `filterUsersByRole`.
 */

import type { UserRecord, UserRole } from "@/types/users";

export function filterUsersByRole(
  users: UserRecord[],
  roleFilter: UserRole | "all"
): UserRecord[] {
  if (roleFilter === "all") return users;
  return users.filter((user) => user.role === roleFilter);
}
