/**
 * home-page.test.tsx — Strict TDD (RED first). Fase 7 (WU-7), task 7.2.
 *
 * `app/(app)/page.tsx` serves "/" now that `app/page.tsx` (the old `redirect("/chat")`)
 * is deleted (task 7.6 — design.md "Movimiento de ruta", Correcciones verificadas: "/"
 * was UNPROTECTED because the old file lived outside `(app)/`). Rendered inside
 * `AppLayout` (same convention as `tests/unit/app/app-layout.test.tsx`) so the
 * threat-matrix scenario ("Frontera de ruta/guard") is exercised end-to-end for the
 * actual root route, not just the generic shell.
 *
 * Spec requirement: root-route-renders-inicio
 */

import { readFileSync } from "fs";
import { resolve } from "path";
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, screen, within, act } from "@testing-library/react";
import { authStore } from "@/stores/authStore";

// 4R correction transaction, finding T1: a fresh `vi.fn()` per render made `replace`
// unobservable — every assertion below could only ever see "nothing rendered", which
// `AuthGuard` already guarantees via `return null` regardless of whether the redirect
// actually fires. Hoisted, like `tests/unit/lib/auth/AuthGuard.test.tsx`, so the same
// spy instance is visible to both the mock and the assertion.
const mockReplace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mockReplace, push: vi.fn() }),
  usePathname: () => "/",
}));

// Import AFTER the mock is set up
import AppLayout from "@/app/(app)/layout";
import HomePage from "@/app/(app)/page";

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
  name: "Mara",
  jti: "jti-xyz",
  exp: 9999999999,
});

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
  mockReplace.mockClear();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("app/(app)/page — inicio at /", () => {
  // Scenario: la visita autenticada a / renderiza la pantalla de inicio
  // _Verificacion vitest:_ test_root_route_renders_inicio_not_redirect
  it("test_root_route_renders_inicio_not_redirect", () => {
    authStore.getState().setSession(VALID_JWT);

    render(
      <AppLayout>
        <HomePage />
      </AppLayout>
    );

    // Greeting + module cards render — this IS inicio, not a bounce to /chat.
    // Scoped to <main>: the sidebar ALSO renders links with the same module labels
    // (design.md Decision 4 — sidebar + home cards share the same registry), so an
    // unscoped query would match both.
    expect(screen.getByText("¡Hola, Mara!")).toBeInTheDocument();
    const main = within(screen.getByRole("main"));
    expect(
      main.getByRole("link", { name: /Agente de Soporte/i })
    ).toBeInTheDocument();
    expect(
      main.getByRole("link", { name: /Asistente de Proyecto/i })
    ).toBeInTheDocument();

    // Static half of the scenario: no redirect("/chat") survives in the new file.
    const source = readFileSync(
      resolve(__dirname, "../../..", "app/(app)/page.tsx"),
      "utf-8"
    );
    expect(source).not.toMatch(/redirect\(\s*["']\/chat["']\s*\)/);
  });

  // Scenario: la visita no autenticada a / sigue redirigiendo a /login
  // _Verificacion vitest:_ test_unauthenticated_root_visit_redirects_to_login
  //
  // 4R correction transaction, finding T1: this test's three assertions previously
  // only checked that nothing rendered, which AuthGuard.tsx:64 guarantees via
  // `return null` regardless of whether `router.replace("/login")` actually fires —
  // this is the FIFTH test in this change found passing for a reason other than its
  // name. Now asserts the redirect call itself via the hoisted `mockReplace` spy,
  // flushing AuthGuard's deferred `setTimeout(0)` the same way
  // `AuthGuard.test.tsx::test_auth_guard_redirects_to_login_when_anon` does.
  it("test_unauthenticated_root_visit_redirects_to_login", async () => {
    vi.useFakeTimers();

    render(
      <AppLayout>
        <HomePage />
      </AppLayout>
    );

    await act(async () => {
      vi.runAllTimers();
    });

    expect(mockReplace).toHaveBeenCalledWith("/login");

    // AuthGuard wraps the whole shell (design.md "Frontera de ruta/guard") — no
    // greeting, no module cards, no chrome leak while status !== 'authed'.
    expect(screen.queryByText(/¡Hola,/)).not.toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: /Agente de Soporte/i })
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Tekiio" })).not.toBeInTheDocument();
  });
});
