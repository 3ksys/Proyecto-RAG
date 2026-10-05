/**
 * logout-page.test.tsx — the standalone /logout route MUST own its own redirect.
 *
 * Unlike the "Cerrar sesión" menu item (rendered inside the AuthGuard-wrapped app
 * shell, where AuthGuard's own effect redirects once status flips to 'anon'), this
 * page is in the `(auth)` route group — no AuthGuard wraps it — so nothing else will
 * navigate away after logout() clears the session.
 *
 * logout() (lib/auth/oidc.ts::logout) starts the server-side revoke without waiting,
 * clears the store and notifies the other tabs; for every IdP except local Keycloak it
 * then returns without navigating anywhere on its own. If this page didn't redirect, a
 * visit to /logout would clear the session and then sit forever on "Logging out...".
 * (That the notice also leaves on a full-page load is `logout-page-broadcast.test.tsx`.)
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, waitFor } from "@testing-library/react";

const replaceMock = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock }),
}));

const logoutMock = vi.fn().mockResolvedValue(undefined);

vi.mock("@/lib/auth/oidc", () => ({
  logout: () => logoutMock(),
}));

beforeEach(() => {
  vi.clearAllMocks();
});

describe("LogoutPage", () => {
  it("calls logout() and then replaces to /login", async () => {
    const { default: LogoutPage } = await import("@/app/(auth)/logout/page");
    render(<LogoutPage />);

    await waitFor(() => {
      expect(replaceMock).toHaveBeenCalledWith("/login");
    });
    expect(logoutMock).toHaveBeenCalledOnce();

    const logoutOrder = logoutMock.mock.invocationCallOrder[0];
    const replaceOrder = replaceMock.mock.invocationCallOrder[0];
    expect(logoutOrder).toBeLessThan(replaceOrder);
  });
});
