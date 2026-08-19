/**
 * roleLabel.test.ts — WU-4 (Fase 4), project-scoped semantics added in the 4R
 * follow-up correction (finding F1).
 *
 * Maps the five RBAC roles delivered by the backend (enums.py / PRD §3.1) to Spanish
 * display labels. Figma's `Rol: Soporte técnico` is mock copy, not a sixth role — this
 * module renders the REAL role from claims, never an invented one (design.md Decision 4,
 * open question "Rol: Soporte técnico").
 *
 * Project-scoped semantics (product decision now made): "Rol: X" is the user's role IN
 * THE PROJECT THEY ARE CURRENTLY VIEWING. `activeProjectId` set -> a membership-checked
 * role lookup for that project only, NEVER a fallback to another project's role.
 * `activeProjectId` null (e.g. `inicio`) -> the user's single verified membership,
 * membership-checked the same way. Omitted (null) otherwise.
 */

import { describe, it, expect } from "vitest";
import { roleLabel } from "@/lib/auth/roleLabel";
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

describe("roleLabel", () => {
  it("test_role_label_maps_all_five_prd_roles_to_spanish_display", () => {
    const cases: Array<[string, string]> = [
      ["org_admin", "Administrador"],
      ["project_manager", "Gerente de proyecto"],
      ["analyst", "Analista"],
      ["qa", "QA"],
      ["viewer", "Lector"],
    ];

    for (const [role, expected] of cases) {
      const claims = makeClaims({ project_ids: ["p-1"], roles: { "p-1": role } });
      expect(roleLabel(claims, "p-1")).toBe(expected);
    }
  });

  it("falls back to the user's single membership when no active project is selected", () => {
    const claims = makeClaims({ project_ids: ["p-1"], roles: { "p-1": "analyst" } });
    expect(roleLabel(claims, null)).toBe("Analista");
  });

  it("never falls back to another project's role when the active project has no role entry (project-scoped)", () => {
    // Active project is p-9; the user's only role is in p-1. Under project-scoped
    // semantics, "Rol: QA" would be a lie about the project actually being viewed.
    const claims = makeClaims({ project_ids: ["p-1"], roles: { "p-1": "qa" } });
    expect(roleLabel(claims, "p-9")).toBeNull();
  });

  it("returns null when the active project's role exists in the JWT but the user is not a member of it (RBAC parity with useCan/canDo)", () => {
    // Mirrors useCan.ts's canDo: a JWT can carry roles[pid] for a project the user is
    // not a member of; the backend denies that with 403 (AD-B6-4), so this must too.
    const claims = makeClaims({
      project_ids: ["p-1"],
      roles: { "p-1": "qa", "p-9": "org_admin" },
    });
    expect(roleLabel(claims, "p-9")).toBeNull();
  });

  it("omits the label (null) when the user has more than one membership and no active-project match", () => {
    const claims = makeClaims({
      project_ids: ["p-1", "p-2"],
      roles: { "p-1": "analyst", "p-2": "viewer" },
    });
    expect(roleLabel(claims, null)).toBeNull();
    expect(roleLabel(claims, "p-9")).toBeNull();
  });

  it("returns null when claims is null", () => {
    expect(roleLabel(null, "p-1")).toBeNull();
  });

  it("omits the label when the sole role entry belongs to a project the user is not a member of and no active project is selected", () => {
    // Same membership check as above, but on the no-active-project fallback path: a
    // single role entry is not the same as a single VERIFIED membership.
    const claims = makeClaims({ project_ids: ["p-1"], roles: { "p-9": "org_admin" } });
    expect(roleLabel(claims, null)).toBeNull();
  });

  it("returns null for an unrecognized role instead of inventing a sixth role (fail closed)", () => {
    // Figma's "Rol: Soporte técnico" is mock copy — an unknown role string MUST NOT render.
    const claims = makeClaims({ project_ids: ["p-1"], roles: { "p-1": "soporte_tecnico" } });
    expect(roleLabel(claims, "p-1")).toBeNull();
  });
});
