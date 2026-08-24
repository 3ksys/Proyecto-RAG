/**
 * useAuth.test.tsx — tests for lib/auth/useAuth hook.
 *
 * Verifies that the hook exposes claims, isAuthed, status, login, logout from the store.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { useAuth } from "@/lib/auth/useAuth";
import type { Claims } from "@/types/api";

// Mock oidc.ts to prevent real OIDC calls
vi.mock("@/lib/auth/oidc", () => ({
  login: vi.fn().mockResolvedValue(undefined),
  logout: vi.fn().mockResolvedValue(undefined),
  handleCallback: vi.fn(),
  silentRenew: vi.fn().mockResolvedValue(undefined),
}));

// identity-authz-and-areas: seeded directly, not via `setSession` (now async,
// resolves permissions from GET /me) — this file tests the hook's read-through of
// the store, not the resolution flow itself.
const VALID_CLAIMS: Claims = {
  sub: "u-1",
  org_id: "org-1",
  project_ids: ["p-1"],
  roles: { "p-1": "analyst" },
  jti: "jti-xyz",
  exp: 9999999999,
};

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
  vi.clearAllMocks();
});

describe("useAuth", () => {
  it("returns isAuthed=false when status is anon", () => {
    const { result } = renderHook(() => useAuth());
    expect(result.current.isAuthed).toBe(false);
    expect(result.current.status).toBe("anon");
    expect(result.current.claims).toBeNull();
  });

  it("returns isAuthed=true and claims when status is authed", () => {
    authStore.setState({ accessToken: "test-token", status: "authed", claims: VALID_CLAIMS });

    const { result } = renderHook(() => useAuth());

    expect(result.current.isAuthed).toBe(true);
    expect(result.current.status).toBe("authed");
    expect(result.current.claims?.sub).toBe("u-1");
  });

  it("exposes login and logout functions", () => {
    const { result } = renderHook(() => useAuth());
    expect(typeof result.current.login).toBe("function");
    expect(typeof result.current.logout).toBe("function");
  });
});
