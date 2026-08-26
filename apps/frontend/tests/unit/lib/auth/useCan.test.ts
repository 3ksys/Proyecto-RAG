/**
 * useCan.test.ts — RED first, then GREEN.
 *
 * Tests RBAC mapping: roles[projectId] -> READ/WRITE/DELETE/ADMIN exactly per rbac.py
 * Pure logic — no component render needed.
 *
 * identity-authz-and-areas (frontend-auth delta): `project_ids`/`roles` now come from
 * GET /me, resolved inside `authStore.setSession` — not from the JWT payload. Tests
 * seed the store via `setSession` + a stubbed `fetch("/me")`.
 *
 * Spec requirement: use-can-mapea-rol-a-permisos-espejando-el-backend
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { createAuthStore, type AuthStore } from "@/stores/authStore";
import { canDo, canDoAnywhere } from "@/lib/auth/useCan";
import { makeJwt } from "@/tests/unit/helpers/jwt";
import type { StoreApi } from "zustand";
import type { MeResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const IDENTITY_JWT = makeJwt({ sub: "u-1", jti: "jti-xyz", exp: 9999999999 });

/** Stubs GET /me and seeds the store via setSession with the given project/role map. */
async function seedStore(
  store: StoreApi<AuthStore>,
  projectRoles: Record<string, string>
): Promise<void> {
  const me: MeResponse = {
    org_id: "org-1",
    status: "active",
    project_ids: Object.keys(projectRoles),
    roles: projectRoles,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => me })
  );
  await store.getState().setSession(IDENTITY_JWT);
}

let store: StoreApi<AuthStore>;

beforeEach(() => {
  sessionStorage.clear();
  store = createAuthStore();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

// ---------------------------------------------------------------------------
// Scenario: viewer solo puede READ, no puede WRITE ni ADMIN
// ---------------------------------------------------------------------------

describe("useCan — viewer", () => {
  it("test_use_can_viewer_can_only_read", async () => {
    await seedStore(store, { "p-1": "viewer" });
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
  it("test_use_can_analyst_can_read_and_write_not_admin", async () => {
    await seedStore(store, { "p-1": "analyst" });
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
  it("test_use_can_qa_can_read_and_write_not_admin", async () => {
    await seedStore(store, { "p-1": "qa" });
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
  it("test_use_can_project_manager_can_read_write_delete_not_admin", async () => {
    await seedStore(store, { "p-1": "project_manager" });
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
  it("test_use_can_org_admin_can_all_actions", async () => {
    await seedStore(store, { "p-1": "org_admin" });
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
// Requirement: useCan MUST fail closed while claims are unresolved ('resolving').
// A caller that only ever reads `claims` (never `status` directly) must still get
// `false`, not a stale/optimistic `true`, before GET /me has answered.
// ---------------------------------------------------------------------------

describe("useCan — 'resolving' (permissions not yet known)", () => {
  it("test_use_can_returns_false_while_resolving_fail_closed", () => {
    // Simulates the mid-flight state directly (no fetch resolution needed): claims
    // null, status resolving — exactly what setSession sets before GET /me answers.
    store.setState({ accessToken: "tok", claims: null, status: "resolving" });
    const claims = store.getState().claims;

    expect(canDo("READ", "p-1", claims)).toBe(false);
    expect(canDoAnywhere("READ", claims)).toBe(false);
  });
});

// ---------------------------------------------------------------------------
// Scenario: useCan retorna false para rol desconocido o ausente
// ---------------------------------------------------------------------------

describe("useCan — missing role", () => {
  it("test_use_can_returns_false_for_missing_role", async () => {
    // /me requires a non-empty project_ids for an active user — seed with a
    // placeholder role, then override to isolate "member, but no role for p-1".
    await seedStore(store, { seed: "viewer" });
    store.setState({
      claims: { ...store.getState().claims!, project_ids: ["p-1"], roles: {} },
    });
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
  it("test_use_can_returns_false_when_role_present_but_not_member", async () => {
    await seedStore(store, { "p-9": "org_admin" });
    // Miembro SOLO de p-1 aunque el rol map (del backend) diga org_admin para p-9.
    store.setState({
      claims: { ...store.getState().claims!, project_ids: ["p-1"] },
    });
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
  it("test_can_do_anywhere_true_when_user_has_permission_in_any_project", async () => {
    // No role at all in p-1/p-3; only p-2 grants WRITE (analyst). canDoAnywhere
    // must find that ONE project, without the caller naming it up front.
    await seedStore(store, { "p-2": "analyst" });
    store.setState({
      claims: { ...store.getState().claims!, project_ids: ["p-1", "p-2", "p-3"] },
    });
    const claims = store.getState().claims;

    expect(canDoAnywhere("READ", claims)).toBe(true);
    expect(canDoAnywhere("WRITE", claims)).toBe(true);
    // No project grants ADMIN (analyst tops out at WRITE) -> false everywhere.
    expect(canDoAnywhere("ADMIN", claims)).toBe(false);
  });

  it("returns false when claims is null", () => {
    expect(canDoAnywhere("READ", null)).toBe(false);
  });

  it("returns false when no project grants the action (fail closed)", async () => {
    await seedStore(store, { seed: "viewer" }); // placeholder — overridden below
    store.setState({
      claims: { ...store.getState().claims!, project_ids: ["p-1", "p-2"], roles: {} },
    });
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
