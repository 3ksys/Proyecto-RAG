/**
 * usersFilter.test.ts — Strict TDD (RED first).
 *
 * Figma migration ledger D.1 ("usuarios - page"). Pure client-side "Rol" filter
 * over the REAL, already-fetched `UserRecord[]` list (`useUsers`, task 5.9).
 *
 * CORRECTION (task 5.9): the "Responsable" filter is REMOVED along with the
 * `responsible` field it filtered on — verified against the real `GET /users`
 * response (`UserManagementRow`, `types/api.ts`): no such concept exists on the
 * backend. `filterUsersByRoleAndResponsible` is renamed to `filterUsersByRole`.
 */

import { describe, it, expect } from "vitest";
import { filterUsersByRole } from "@/lib/users/usersFilter";
import type { UserRecord } from "@/types/users";

function buildUser(overrides: Partial<UserRecord> = {}): UserRecord {
  return {
    id: "user-1",
    display_name: "Sofía Ramírez",
    email: "sofia.ramirez@tekiio.com",
    role: "org_admin",
    status: "active",
    ...overrides,
  };
}

describe("filterUsersByRole", () => {
  it("test_filter_returns_every_user_when_role_is_all", () => {
    const users = [buildUser({ id: "1" }), buildUser({ id: "2", role: "analyst" })];
    expect(filterUsersByRole(users, "all")).toEqual(users);
  });

  it("test_filter_by_role_returns_only_matching_rows", () => {
    const users = [
      buildUser({ id: "1", role: "org_admin" }),
      buildUser({ id: "2", role: "qa" }),
    ];
    expect(filterUsersByRole(users, "qa")).toEqual([users[1]]);
  });

  it("test_filter_returns_an_empty_array_when_nothing_matches: never throws, never returns undefined", () => {
    const users = [buildUser()];
    expect(filterUsersByRole(users, "viewer")).toEqual([]);
  });

  it("test_filter_returns_an_empty_array_for_an_empty_input_list", () => {
    expect(filterUsersByRole([], "all")).toEqual([]);
  });

  it("test_filter_never_matches_a_user_with_no_org_role_against_a_specific_role_filter: role 'none' only shows under 'all'", () => {
    const users = [buildUser({ id: "1", role: "none" })];
    expect(filterUsersByRole(users, "all")).toEqual(users);
    expect(filterUsersByRole(users, "viewer")).toEqual([]);
  });
});
