/**
 * AuthGuard.test.tsx — RED first, then GREEN.
 *
 * Tests: renders children when authed; redirects to /login when status==='anon';
 * shows spinner while authenticating/resolving (no redirect, no content flash).
 *
 * identity-authz-and-areas (frontend-auth delta): 'resolving' means the JWT is valid
 * but GET /me is still in flight — AuthGuard MUST NOT redirect or show "no access"
 * during it, exactly like 'authenticating'.
 *
 * Spec requirement: auth-guard-redirige-no-autenticados
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, act } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import AuthGuard from "@/components/organisms/AuthGuard";
import { makeJwt } from "@/tests/unit/helpers/jwt";
import type { MeResponse } from "@/types/api";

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

const VALID_JWT = makeJwt({ sub: "u-1", jti: "jti-xyz", exp: 9999999999 });

const ME_ACTIVE: MeResponse = {
  org_id: "org-1",
  status: "active",
  // PR2b: el gate de sesion perdio el disyunto `project_ids`, asi que un
  // `/me` sin `area_access` y sin `is_admin` ahora es NO-ACCESO. Estas
  // fixtures miden otra cosa (el flujo OIDC, el guard de ruta), asi que
  // declaran acceso para no fallar por una razon que no es la suya.
  area_access: [{ area_id: "a-1", area_name: "Tecnología", sensitivities: ["restringido"] , is_own_area: false }],
};

/** Stubs global fetch to answer GET /me (setSession calls it via raw fetch). */
function stubMe(body: MeResponse = ME_ACTIVE, ok = true): void {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({ ok, status: ok ? 200 : 401, json: async () => body })
  );
}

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
  vi.unstubAllGlobals();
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
  it("test_auth_guard_renders_children_when_authed", async () => {
    stubMe();
    await authStore.getState().setSession(VALID_JWT);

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

  // identity-authz-and-areas (frontend-auth delta): the JWT is valid, GET /me is
  // still in flight. NEITHER a redirect NOR "no access" NOR protected content may
  // show — the whole point of the 'resolving' state existing.
  it("test_auth_guard_does_not_redirect_or_show_no_access_while_resolving", async () => {
    authStore.setState({ accessToken: VALID_JWT, claims: null, status: "resolving" });

    render(
      <AuthGuard>
        <ProtectedPage />
      </AuthGuard>
    );

    await act(async () => {
      vi.runAllTimers();
    });

    expect(mockReplace).not.toHaveBeenCalled();
    expect(screen.queryByTestId("protected-content")).toBeNull();
    expect(screen.getByTestId("auth-spinner")).toBeInTheDocument();
  });
});
