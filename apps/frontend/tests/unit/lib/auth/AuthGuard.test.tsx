/**
 * AuthGuard.test.tsx — RED first, then GREEN.
 *
 * Tests: renders children when authed; redirects to /login when status!=='authed';
 * shows spinner while authenticating.
 *
 * Spec requirement: auth-guard-redirige-no-autenticados
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, act } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import AuthGuard from "@/components/organisms/AuthGuard";

// ---------------------------------------------------------------------------
// Mock next/navigation
// ---------------------------------------------------------------------------

const mockReplace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    replace: mockReplace,
    push: vi.fn(),
  }),
}));

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeJwt(payload: Record<string, unknown>): string {
  const header = btoa(JSON.stringify({ alg: "RS256", typ: "JWT" }))
    .replace(/=/g, "")
    .replace(/\+/g, "-")
    .replace(/\//g, "_");
  const body = btoa(JSON.stringify(payload))
    .replace(/=/g, "")
    .replace(/\+/g, "-")
    .replace(/\//g, "_");
  return `${header}.${body}.fake-signature`;
}

const VALID_JWT = makeJwt({
  sub: "u-1",
  org_id: "org-1",
  project_ids: ["p-1"],
  roles: { "p-1": "analyst" },
  jti: "jti-xyz",
  exp: 9999999999,
});

function ProtectedPage() {
  return <div data-testid="protected-content">Protected Content</div>;
}

beforeEach(() => {
  vi.useFakeTimers();
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
  mockReplace.mockClear();
  vi.clearAllMocks();
});

afterEach(() => {
  vi.useRealTimers();
});

// ---------------------------------------------------------------------------
// Scenario: AuthGuard redirige a /login si el usuario no esta autenticado
// ---------------------------------------------------------------------------

describe("AuthGuard", () => {
  it("test_auth_guard_redirects_to_login_when_anon", async () => {
    // status: 'anon' — user not authenticated
    authStore.setState({ accessToken: null, claims: null, status: "anon" });

    render(
      <AuthGuard>
        <ProtectedPage />
      </AuthGuard>
    );

    // The redirect is deferred via setTimeout(0) to allow eager rehydration
    // to propagate. Run all pending timers to trigger the redirect.
    await act(async () => {
      vi.runAllTimers();
    });

    expect(mockReplace).toHaveBeenCalledWith("/login");
    expect(screen.queryByTestId("protected-content")).toBeNull();
  });

  // Scenario: AuthGuard renderiza el children si el usuario esta autenticado
  it("test_auth_guard_renders_children_when_authed", () => {
    authStore.getState().setSession(VALID_JWT);

    render(
      <AuthGuard>
        <ProtectedPage />
      </AuthGuard>
    );

    expect(screen.getByTestId("protected-content")).toBeInTheDocument();
    expect(mockReplace).not.toHaveBeenCalled();
  });

  // Scenario: AuthGuard muestra spinner mientras status es authenticating
  it("test_auth_guard_shows_spinner_while_authenticating", () => {
    authStore.setState({ accessToken: null, claims: null, status: "authenticating" });

    render(
      <AuthGuard>
        <ProtectedPage />
      </AuthGuard>
    );

    // Must NOT redirect to /login while authenticating
    expect(mockReplace).not.toHaveBeenCalled();
    // Protected content must NOT be shown during authenticating
    expect(screen.queryByTestId("protected-content")).toBeNull();
  });
});
