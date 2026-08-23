/**
 * usersFilter.test.ts — Strict TDD (RED first).
 *
 * Figma migration ledger D.1 ("usuarios - page"). Pure client-side filtering for
 * the "Usuarios" table: a "Rol" filter and a "Responsable" filter, both applied to
 * the mock, already-in-memory `UserRecord[]` list — there is no backend at all to
 * push either filter down to (verified: no `users.py` router exists).
 */

import { describe, it, expect } from "vitest";
import { filterUsersByRoleAndResponsible } from "@/lib/users/usersFilter";
import type { UserRecord } from "@/types/users";

function buildUser(overrides: Partial<UserRecord> = {}): UserRecord {
  return {
    id: "user-1",
    name: "Sofía Ramírez",
    email: "sofia.ramirez@tekiio.com",
    role: "org_admin",
    status: "active",
    responsible: "Equipo Fundador",
    ...overrides,
  };
}

describe("filterUsersByRoleAndResponsible", () => {
  it("test_filter_returns_every_user_when_role_is_all_and_responsible_is_all", () => {
    const users = [buildUser({ id: "1" }), buildUser({ id: "2", role: "analyst" })];
    expect(filterUsersByRoleAndResponsible(users, "all", "all")).toEqual(users);
  });

  it("test_filter_by_role_returns_only_matching_rows", () => {
    const users = [
      buildUser({ id: "1", role: "org_admin" }),
      buildUser({ id: "2", role: "qa" }),
    ];
    expect(filterUsersByRoleAndResponsible(users, "qa", "all")).toEqual([users[1]]);
  });

  it("test_filter_by_responsible_returns_only_matching_rows", () => {
    const users = [
      buildUser({ id: "1", responsible: "Equipo Fundador" }),
      buildUser({ id: "2", responsible: "Martín Gómez" }),
    ];
    expect(filterUsersByRoleAndResponsible(users, "all", "Martín Gómez")).toEqual([
      users[1],
    ]);
  });

  it("test_filter_combines_role_and_responsible_with_and_not_or", () => {
    const users = [
      buildUser({ id: "1", role: "qa", responsible: "Martín Gómez" }),
      buildUser({ id: "2", role: "qa", responsible: "Equipo Fundador" }),
      buildUser({ id: "3", role: "analyst", responsible: "Martín Gómez" }),
    ];
    expect(filterUsersByRoleAndResponsible(users, "qa", "Martín Gómez")).toEqual([
      users[0],
    ]);
  });

  it("test_filter_returns_an_empty_array_when_nothing_matches: never throws, never returns undefined", () => {
    const users = [buildUser()];
    expect(filterUsersByRoleAndResponsible(users, "viewer", "all")).toEqual([]);
  });

  it("test_filter_returns_an_empty_array_for_an_empty_input_list", () => {
    expect(filterUsersByRoleAndResponsible([], "all", "all")).toEqual([]);
  });
});
