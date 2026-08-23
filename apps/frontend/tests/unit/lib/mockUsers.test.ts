/**
 * mockUsers.test.ts — Strict TDD (RED first).
 *
 * Figma migration ledger D.1. `MOCK_USERS` is fixed mock data (no fetch, no
 * mutation — mirrors `ProjectAssistantPanel.tsx`'s own `MOCK_SOURCES` contract),
 * standing in for the 7 rows the design frame shows (943:23503) until a real
 * users backend exists. This test anchors its shape so a future edit cannot
 * silently drop the status-variant coverage ledger D.2 depends on.
 */

import { describe, it, expect } from "vitest";
import { MOCK_USERS, MOCK_RESPONSIBLE_OPTIONS } from "@/lib/users/mockUsers";

describe("MOCK_USERS", () => {
  it("test_mock_users_has_seven_rows_matching_the_figma_frames_row_count", () => {
    expect(MOCK_USERS).toHaveLength(7);
  });

  it("test_mock_users_every_row_has_a_unique_id", () => {
    const ids = MOCK_USERS.map((u) => u.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("test_mock_users_covers_every_implemented_role_at_least_once", () => {
    const roles = new Set(MOCK_USERS.map((u) => u.role));
    expect(roles).toEqual(
      new Set(["org_admin", "project_manager", "analyst", "qa", "viewer"])
    );
  });

  it("test_mock_users_covers_all_three_status_variants_in_the_verified_design_distribution: 4 active, 2 inactive, 1 pending", () => {
    const counts = { active: 0, inactive: 0, pending: 0 };
    for (const user of MOCK_USERS) counts[user.status] += 1;
    expect(counts).toEqual({ active: 4, inactive: 2, pending: 1 });
  });

  it("test_mock_users_no_row_has_an_empty_name_email_or_responsible", () => {
    for (const user of MOCK_USERS) {
      expect(user.name.trim().length).toBeGreaterThan(0);
      expect(user.email.trim().length).toBeGreaterThan(0);
      expect(user.responsible.trim().length).toBeGreaterThan(0);
    }
  });
});

describe("MOCK_RESPONSIBLE_OPTIONS", () => {
  it("test_mock_responsible_options_is_the_deduplicated_sorted_set_of_every_mock_users_responsible", () => {
    const expected = Array.from(new Set(MOCK_USERS.map((u) => u.responsible))).sort();
    expect(MOCK_RESPONSIBLE_OPTIONS).toEqual(expected);
  });
});
