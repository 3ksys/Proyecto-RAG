/**
 * useCan.test.ts — RED first, then GREEN.
 *
 * Tests RBAC mapping: roles[projectId] -> READ/WRITE/DELETE/ADMIN exactly per rbac.py
 * Pure logic — no component render needed.
 *
 * Spec requirement: use-can-mapea-rol-a-permisos-espejando-el-backend
 */

import { describe, it, expect, beforeEach } from "vitest";
import { createAuthStore, type AuthStore } from "@/stores/authStore";
import { canDo, canDoAnywhere } from "@/lib/auth/useCan";
import { makeJwt } from "@/tests/unit/helpers/jwt";
import type { StoreApi } from "zustand";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeJwtWithRole(projectId: string, role: string): string {
  return makeJwt({
    sub: "u-1",
    org_id: "org-1",
    project_ids: [projectId],
    // El token real (Cognito/Keycloak) trae roles_json (STRING JSON), NO un objeto roles.
    roles_json: JSON.stringify({ [projectId]: role }),
    jti: "jti-xyz",
    exp: 9999999999,
  });
}

let store: StoreApi<AuthStore>;

beforeEach(() => {
  sessionStorage.clear();
  store = createAuthStore();
});

// ---------------------------------------------------------------------------
// Scenario: viewer solo puede READ, no puede WRITE ni ADMIN
// ---------------------------------------------------------------------------

describe("useCan — viewer", () => {
  it("test_use_can_viewer_can_only_read", () => {
    store.getState().setSession(makeJwtWithRole("p-1", "viewer"));
    const claims = store.getState().claims;

    expect(canDo("READ", "p-1", claims)).toBe(true);
    expect(canDo("WRITE", "p-1", claims)).toBe(false);
    expect(canDo("ADMIN", "p-1", claims)).toBe(false);
    expect(canDo("DELETE", "p-1", claims)).toBe(false);
  });
});

// ---------------------------------------------------------------------------
// Scenario: analyst puede READ y WRITE pero no ADMIN ni DELETE
// ---------------------------------------------------------------------------

describe("useCan — analyst", () => {
  it("test_use_can_analyst_can_read_and_write_not_admin", () => {
    store.getState().setSession(makeJwtWithRole("p-1", "analyst"));
    const claims = store.getState().claims;

    expect(canDo("READ", "p-1", claims)).toBe(true);
    expect(canDo("WRITE", "p-1", claims)).toBe(true);
    expect(canDo("ADMIN", "p-1", claims)).toBe(false);
    expect(canDo("DELETE", "p-1", claims)).toBe(false);
  });
});

// ---------------------------------------------------------------------------
// qa has same permissions as analyst (READ + WRITE, no ADMIN, no DELETE)
// ---------------------------------------------------------------------------

describe("useCan — qa", () => {
  it("test_use_can_qa_can_read_and_write_not_admin", () => {
    store.getState().setSession(makeJwtWithRole("p-1", "qa"));
    const claims = store.getState().claims;

    expect(canDo("READ", "p-1", claims)).toBe(true);
    expect(canDo("WRITE", "p-1", claims)).toBe(true);
    expect(canDo("ADMIN", "p-1", claims)).toBe(false);
    expect(canDo("DELETE", "p-1", claims)).toBe(false);
  });
});

// ---------------------------------------------------------------------------
// project_manager: READ + WRITE + DELETE (no ADMIN)
// ---------------------------------------------------------------------------

describe("useCan — project_manager", () => {
  it("test_use_can_project_manager_can_read_write_delete_not_admin", () => {
    store.getState().setSession(makeJwtWithRole("p-1", "project_manager"));
    const claims = store.getState().claims;

    expect(canDo("READ", "p-1", claims)).toBe(true);
    expect(canDo("WRITE", "p-1", claims)).toBe(true);
    expect(canDo("DELETE", "p-1", claims)).toBe(true);
    expect(canDo("ADMIN", "p-1", claims)).toBe(false);
  });
});

// ---------------------------------------------------------------------------
// Scenario: org_admin puede todas las acciones
// ---------------------------------------------------------------------------

describe("useCan — org_admin", () => {
  it("test_use_can_org_admin_can_all_actions", () => {
    store.getState().setSession(makeJwtWithRole("p-1", "org_admin"));
    const claims = store.getState().claims;

    expect(canDo("READ", "p-1", claims)).toBe(true);
    expect(canDo("WRITE", "p-1", claims)).toBe(true);
    expect(canDo("DELETE", "p-1", claims)).toBe(true);
    expect(canDo("ADMIN", "p-1", claims)).toBe(true);
  });
});

// ---------------------------------------------------------------------------
// Scenario: useCan retorna false para claims null
// ---------------------------------------------------------------------------

describe("useCan — no claims", () => {
  it("test_use_can_returns_false_when_no_claims", () => {
    // claims is null — user not authenticated
    expect(canDo("READ", "p-1", null)).toBe(false);
    expect(canDo("WRITE", "p-1", null)).toBe(false);
    expect(canDo("ADMIN", "p-1", null)).toBe(false);
    expect(canDo("DELETE", "p-1", null)).toBe(false);
  });
});

// ---------------------------------------------------------------------------
// Scenario: useCan retorna false para rol desconocido o ausente
// ---------------------------------------------------------------------------

describe("useCan — missing role", () => {
  it("test_use_can_returns_false_for_missing_role", () => {
    store.getState().setSession(
      makeJwt({
        sub: "u-1",
        org_id: "org-1",
        project_ids: ["p-1"],
        roles_json: JSON.stringify({}), // no role for p-1
        jti: "jti-xyz",
        exp: 9999999999,
      })
    );
    const claims = store.getState().claims;

    expect(canDo("READ", "p-1", claims)).toBe(false);
    expect(canDo("WRITE", "p-1", claims)).toBe(false);
  });
});

// ---------------------------------------------------------------------------
// Scenario: rol presente pero el proyecto NO está en project_ids (no es miembro)
// → false, espejando rbac.py (membership ANTES que el rol). Defense-in-depth (AD-B6-4):
// el backend deniega con 403; la UI no debe mostrar controles para ese proyecto.
// ---------------------------------------------------------------------------

describe("useCan — role present but not a project member", () => {
  it("test_use_can_returns_false_when_role_present_but_not_member", () => {
    store.getState().setSession(
      makeJwt({
        sub: "u-1",
        org_id: "org-1",
        project_ids: ["p-1"], // miembro SOLO de p-1
        roles_json: JSON.stringify({ "p-9": "org_admin" }), // pero el JWT trae org_admin para p-9
        jti: "jti-xyz",
        exp: 9999999999,
      })
    );
    const claims = store.getState().claims;

    // Aunque roles diga org_admin en p-9, NO es miembro de p-9 -> todo false.
    expect(canDo("READ", "p-9", claims)).toBe(false);
    expect(canDo("WRITE", "p-9", claims)).toBe(false);
    expect(canDo("ADMIN", "p-9", claims)).toBe(false);
    // Sanity: sí es miembro de p-1 (pero sin rol ahí) -> también false, por el rol.
    expect(canDo("READ", "p-1", claims)).toBe(false);
  });
});

// ---------------------------------------------------------------------------
// canDoAnywhere — used by `inicio` (design.md Decision 4), which has no active
// project selected. Reuses `canDo` over every project in `claims.project_ids`
// instead of forking a parallel permission table (AD-B6-4).
// ---------------------------------------------------------------------------

describe("canDoAnywhere", () => {
  it("test_can_do_anywhere_true_when_user_has_permission_in_any_project", () => {
    store.getState().setSession(
      makeJwt({
        sub: "u-1",
        org_id: "org-1",
        project_ids: ["p-1", "p-2", "p-3"],
        // No role at all in p-1/p-3; only p-2 grants WRITE (analyst). canDoAnywhere
        // must find that ONE project, without the caller naming it up front.
        roles_json: JSON.stringify({ "p-2": "analyst" }),
        jti: "jti-xyz",
        exp: 9999999999,
      })
    );
    const claims = store.getState().claims;

    expect(canDoAnywhere("READ", claims)).toBe(true);
    expect(canDoAnywhere("WRITE", claims)).toBe(true);
    // No project grants ADMIN (analyst tops out at WRITE) -> false everywhere.
    expect(canDoAnywhere("ADMIN", claims)).toBe(false);
  });

  it("returns false when claims is null", () => {
    expect(canDoAnywhere("READ", null)).toBe(false);
  });

  it("returns false when no project grants the action (fail closed)", () => {
    store.getState().setSession(
      makeJwt({
        sub: "u-1",
        org_id: "org-1",
        project_ids: ["p-1", "p-2"],
        roles_json: JSON.stringify({}), // member of both, role in neither
        jti: "jti-xyz",
        exp: 9999999999,
      })
    );
    const claims = store.getState().claims;

    expect(canDoAnywhere("READ", claims)).toBe(false);
  });
});

// ---------------------------------------------------------------------------
// Lote 13 (finding #7 of the 4R readability follow-up) removed `useCanAnywhere`, an
// unused React-hook wrapper around `canDoAnywhere`, and added a module-shape guard
// here to pin that decision.
//
// Lote 15 (correction, finding F4) removed that guard again. It asserted
// `"useCanAnywhere" in useCanModule === false`, which cannot distinguish "unused" from
// "used": re-adding the hook WITH real production consumers turns this test red too,
// for exactly the same reason as a legitimate re-introduction with zero consumers. A
// permissions-suite test that fails on legitimate future work while proving nothing
// about an authorization decision is worse than no test — an unused-export check is a
// lint/dead-code-analysis concern (`next lint`, `ts-prune`, etc.), not a unit-test
// concern. No replacement guard was added: this file's job is testing access
// decisions (`canDo`/`canDoAnywhere`), not module shape.
// ---------------------------------------------------------------------------
