/**
 * useCan.hook.test.tsx — tests for the React hook wrapper in useCan.ts
 *
 * Tests the useCan(action, projectId) hook using renderHook.
 */

import { describe, it, expect, beforeEach } from "vitest";
import { renderHook } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { useCan } from "@/lib/auth/useCan";

function makeJwt(payload: Record<string, unknown>): string {
  const header = btoa(JSON.stringify({ alg: "RS256", typ: "JWT" }))
    .replace(/=/g, "").replace(/\+/g, "-").replace(/\//g, "_");
  const body = btoa(JSON.stringify(payload))
    .replace(/=/g, "").replace(/\+/g, "-").replace(/\//g, "_");
  return `${header}.${body}.fake-signature`;
}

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

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
});

describe("useCan hook", () => {
  it("returns false when not authenticated", () => {
    const { result } = renderHook(() => useCan("READ", "p-1"));
    expect(result.current).toBe(false);
  });

  it("returns true for viewer READ", () => {
    authStore.getState().setSession(makeJwtWithRole("p-1", "viewer"));
    const { result } = renderHook(() => useCan("READ", "p-1"));
    expect(result.current).toBe(true);
  });

  it("returns false for viewer WRITE", () => {
    authStore.getState().setSession(makeJwtWithRole("p-1", "viewer"));
    const { result } = renderHook(() => useCan("WRITE", "p-1"));
    expect(result.current).toBe(false);
  });

  it("returns true for org_admin ADMIN", () => {
    authStore.getState().setSession(makeJwtWithRole("p-1", "org_admin"));
    const { result } = renderHook(() => useCan("ADMIN", "p-1"));
    expect(result.current).toBe(true);
  });
});
