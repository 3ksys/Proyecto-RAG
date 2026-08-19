/**
 * roleLabel.test.ts — WU-4 (Fase 4)
 *
 * Maps the five RBAC roles delivered by the backend (enums.py / PRD §3.1) to Spanish
 * display labels. Figma's `Rol: Soporte técnico` is mock copy, not a sixth role — this
 * module renders the REAL role from claims, never an invented one (design.md Decision 4,
 * open question "Rol: Soporte técnico").
 *
 * Priority: role in the active project -> the user's single membership (when they belong
 * to exactly one project) -> omitted (null) when ambiguous or unrecognized.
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

  it("falls back to the single membership when the active project has no role entry", () => {
    const claims = makeClaims({ project_ids: ["p-1"], roles: { "p-1": "qa" } });
    expect(roleLabel(claims, "p-9")).toBe("QA");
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

  it("returns null for an unrecognized role instead of inventing a sixth role (fail closed)", () => {
    // Figma's "Rol: Soporte técnico" is mock copy — an unknown role string MUST NOT render.
    const claims = makeClaims({ project_ids: ["p-1"], roles: { "p-1": "soporte_tecnico" } });
    expect(roleLabel(claims, "p-1")).toBeNull();
  });
});
