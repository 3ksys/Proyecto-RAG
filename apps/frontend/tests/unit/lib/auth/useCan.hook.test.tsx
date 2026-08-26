/**
 * useCan.hook.test.tsx — tests for the React hook wrapper in useCan.ts
 *
 * Tests the useCan(action, projectId) hook using renderHook.
 *
 * identity-authz-and-areas (frontend-auth delta): permissions come from GET /me
 * (resolved inside authStore.setSession), not the JWT payload.
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { renderHook } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { useCan } from "@/lib/auth/useCan";
import { makeJwt } from "@/tests/unit/helpers/jwt";
import type { MeResponse } from "@/types/api";

const IDENTITY_JWT = makeJwt({ sub: "u-1", jti: "jti-xyz", exp: 9999999999 });

async function seedRole(projectId: string, role: string): Promise<void> {
  const me: MeResponse = {
    org_id: "org-1",
    status: "active",
    project_ids: [projectId],
    roles: { [projectId]: role },
  };
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => me })
  );
  await authStore.getState().setSession(IDENTITY_JWT);
}

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useCan hook", () => {
  it("returns false when not authenticated", () => {
    const { result } = renderHook(() => useCan("READ", "p-1"));
    expect(result.current).toBe(false);
  });

  it("returns false while 'resolving' (permissions not yet known) — fail closed", () => {
    authStore.setState({ accessToken: "tok", claims: null, status: "resolving" });
    const { result } = renderHook(() => useCan("READ", "p-1"));
    expect(result.current).toBe(false);
  });

  it("returns true for viewer READ", async () => {
    await seedRole("p-1", "viewer");
    const { result } = renderHook(() => useCan("READ", "p-1"));
    expect(result.current).toBe(true);
  });

  it("returns false for viewer WRITE", async () => {
    await seedRole("p-1", "viewer");
    const { result } = renderHook(() => useCan("WRITE", "p-1"));
    expect(result.current).toBe(false);
  });

  it("returns true for org_admin ADMIN", async () => {
    await seedRole("p-1", "org_admin");
    const { result } = renderHook(() => useCan("ADMIN", "p-1"));
    expect(result.current).toBe(true);
  });
});
