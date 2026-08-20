/**
 * app-layout.test.tsx — Strict TDD (RED first). Fase 6 (WU-6), task 6.6/6.13.
 *
 * Threat-matrix scenario from design.md ("Frontera de ruta/guard"): `AuthGuard` MUST
 * wrap the ENTIRE shell (sidebar + topbar + main), not just `<main>` — otherwise an
 * anonymous visitor would see a flash of chrome that renders the (nonexistent) user's
 * module list and identity before the redirect fires. Same singleton-store convention
 * as `AuthGuard.test.tsx` (direct `authStore.setState`, mocked `next/navigation`).
 *
 * Spec requirement: navbar-replaces-legacy-header (threat matrix, "Frontera de ruta/guard")
 */

import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { authStore } from "@/stores/authStore";

// ---------------------------------------------------------------------------
// Mock next/navigation — AuthGuard needs useRouter, AppSidebarClient needs usePathname
// ---------------------------------------------------------------------------

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/chat",
}));

// Import AFTER the mock is set up
import AppLayout from "@/app/(app)/layout";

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
  roles_json: JSON.stringify({ "p-1": "analyst" }),
  name: "Ana García",
  jti: "jti-xyz",
  exp: 9999999999,
});

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
});

describe("app/(app)/layout — shell", () => {
  // Scenario: el shell no renderiza nada (ni chrome ni contenido) cuando no está autenticado
  // _Verificacion vitest:_ test_shell_renders_nothing_when_not_authed
  it("test_shell_renders_nothing_when_not_authed", () => {
    render(
      <AppLayout>
        <div data-testid="protected-content">secret</div>
      </AppLayout>
    );

    // No sidebar wordmark, no topbar identity, no page content — AuthGuard wraps
    // the WHOLE shell, so status !== 'authed' renders null/spinner for everything.
    expect(screen.queryByRole("img", { name: "Tekiio" })).not.toBeInTheDocument();
    expect(screen.queryByText("TUS MÓDULOS")).not.toBeInTheDocument();
    expect(screen.queryByTestId("protected-content")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /abrir menú de usuario/i })
    ).not.toBeInTheDocument();
  });

  it("renders the shell chrome and children once authenticated", () => {
    authStore.getState().setSession(VALID_JWT);

    render(
      <AppLayout>
        <div data-testid="protected-content">secret</div>
      </AppLayout>
    );

    expect(screen.getByRole("img", { name: "Tekiio" })).toBeInTheDocument();
    expect(screen.getByText("TUS MÓDULOS")).toBeInTheDocument();
    expect(screen.getByTestId("protected-content")).toBeInTheDocument();
  });
});
