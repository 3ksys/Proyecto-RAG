/**
 * modules.test.ts — WU-4 (Fase 4)
 *
 * Pure logic, no React render. `visibleModules` is the single selector consumed by BOTH
 * the sidebar and the home cards (design.md Decision 4) — one permission table, one
 * selector, so the two surfaces can never disagree.
 *
 * Spec requirement: module-visibility-role-scoped
 */

import { describe, it, expect } from "vitest";
import { MODULE_REGISTRY, visibleModules } from "@/lib/navigation/modules";
import type { Claims } from "@/types/api";

function makeClaims(overrides: Partial<Claims> = {}): Claims {
  return {
    sub: "u-1",
    org_id: "org-1",
    project_ids: [],
    roles: {},
    jti: "jti-xyz",
    exp: 9999999999,
    ...overrides,
  };
}

describe("MODULE_REGISTRY", () => {
  it("declares exactly the two batch #1 modules, both requiring READ and pointing to /chat", () => {
    expect(MODULE_REGISTRY).toHaveLength(2);
    for (const mod of MODULE_REGISTRY) {
      expect(mod.requires).toBe("READ");
      expect(mod.href).toBe("/chat");
    }
    expect(MODULE_REGISTRY.map((m) => m.id).sort()).toEqual([
      "project-assistant",
      "support-agent",
    ]);
  });
});

describe("visibleModules", () => {
  it("test_visible_modules_filters_by_can_do_anywhere_for_zero_one_and_many_memberships", () => {
    // Zero memberships (unauthenticated) -> no modules, fail closed.
    expect(visibleModules(MODULE_REGISTRY, null)).toEqual([]);

    // Zero memberships (authenticated but no project_ids) -> no modules.
    const zeroMemberships = makeClaims({ project_ids: [], roles: {} });
    expect(visibleModules(MODULE_REGISTRY, zeroMemberships)).toEqual([]);

    // Exactly one membership with a recognized role -> both modules (all 5 PRD roles
    // grant READ per rbac.py; "viewer" is the least-privileged role and still qualifies).
    const oneMembership = makeClaims({
      project_ids: ["p-1"],
      roles: { "p-1": "viewer" },
    });
    expect(visibleModules(MODULE_REGISTRY, oneMembership)).toEqual(MODULE_REGISTRY);

    // Many memberships, only one carrying a recognized role -> canDoAnywhere still finds
    // it, so both modules stay visible (this is the "inicio has no active project yet"
    // case design.md Decision 4 rejects useCan(action, activeProjectId) for).
    const manyMemberships = makeClaims({
      project_ids: ["p-1", "p-2", "p-3"],
      roles: { "p-2": "analyst" },
    });
    expect(visibleModules(MODULE_REGISTRY, manyMemberships)).toEqual(MODULE_REGISTRY);

    // Many memberships, none carrying a recognized role -> fail closed, zero modules.
    const noRecognizedRole = makeClaims({
      project_ids: ["p-1", "p-2"],
      roles: {},
    });
    expect(visibleModules(MODULE_REGISTRY, noRecognizedRole)).toEqual([]);
  });
});
