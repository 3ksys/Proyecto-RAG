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
import { screen, within, act } from "@testing-library/react";
// rebrand-tekiio-ui B8: rows/cards below read their copy through next-intl.
import { renderWithIntl as render } from "@/tests/unit/helpers/intl";
import { authStore } from "@/stores/authStore";
import { makeJwt } from "@/tests/unit/helpers/jwt";

// 4R correction transaction, finding T1: a fresh `vi.fn()` per render made `replace`
// unobservable — every assertion below could only ever see "nothing rendered", which
// `AuthGuard` already guarantees via `return null` regardless of whether the redirect
// actually fires. Hoisted, like `tests/unit/lib/auth/AuthGuard.test.tsx`, so the same
// spy instance is visible to both the mock and the assertion.
const mockReplace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mockReplace, push: vi.fn() }),
  usePathname: () => "/",
  // See app-layout.test.tsx: the shell reads the `?new=1` intent.
  useSearchParams: () => new URLSearchParams(),
}));

// The sidebar's conversation list is a real `useQuery`; stub it so mounting the
// shell from the inicio route does not require a QueryClient provider.
vi.mock("@/lib/api/useConversations", () => ({
  useConversations: () => ({ data: [], isLoading: false, isError: false }),
}));

// The navbar's conversation title resolves the active conversation through a second
// real query, so the shell needs BOTH stubbed. Found by running the full suite: the
// targeted runs never mounted the layout, which is exactly the blind spot a
// per-slice targeted set has.
vi.mock("@/lib/api/useLatestConversation", () => ({
  useLatestConversation: () => ({ data: null, isLoading: false, isError: false }),
}));

// And a third: the inline-rename mutation calls `useQueryClient` internally, so it
// throws on mount too. Three stubs rather than a real provider keeps this a
// composition test that never touches the network — but note the fragility: a fourth
// query in the shell breaks this file again. If that happens, wrap in a provider
// instead of adding a fourth stub.
vi.mock("@/lib/api/useRenameConversation", () => ({
  useRenameConversation: () => ({ mutate: () => {}, isPending: false }),
}));

// PR4 adds the fourth: the sidebar's "PROYECTOS" section reads
// `usePersonalProjects`. The note above says to wrap in a provider instead —
// that advice is INCOMPLETE here: a provider satisfies `useQueryClient` but
// then the query RUNS, and `usePersonalProjects` is `enabled` on the token
// this file seeds, so a composition test would start issuing a real `fetch`.
// The stub is what keeps it off the network.
//
// Found by the FULL suite, not by the targeted set — `app-layout.test.tsx` was
// the file the change looked like it touched, and this one mounts the same
// shell. Exactly the blind spot `CLAUDE.md` records.
vi.mock("@/lib/api/usePersonalProjects", () => ({
  PERSONAL_PROJECTS_QUERY_KEY: ["personal-projects"],
  usePersonalProjects: () => ({ data: [], isLoading: false, isError: false }),
}));

// Import AFTER the mock is set up
import AppLayout from "@/app/(app)/layout";
import HomePage from "@/app/(app)/page";

// Identity-only — org_id/project_ids/roles now come from GET /me (resolved inside
// setSession), not the JWT. Only used below to seed `accessToken` directly.
const VALID_JWT = makeJwt({ sub: "u-1", name: "Mara", jti: "jti-xyz", exp: 9999999999 });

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
    // Seeded directly (not via setSession, now async/GET-/me-backed) — this test
    // exercises rendering once 'authed', not the auth resolution flow.
    authStore.setState({
      accessToken: VALID_JWT,
      status: "authed",
      claims: {
        sub: "u-1",
        org_id: "org-1",
        jti: "jti-xyz",
        exp: 9999999999,
        name: "Mara",
      },
    });

    render(
      <AppLayout>
        <HomePage />
      </AppLayout>
    );

    // Greeting + the scope cards render — this IS inicio, not a bounce to /chat.
    //
    // RE-POINTED after PR6-C (`3777188`) redesigned this screen. These assertions
    // looked for `Agente de Soporte` and `Asistente de Proyecto` links, and the V2
    // home has neither: the row is exactly one `General` card plus one per granted
    // area (`frontend-home §home-cards-son-general-y-una-por-area`). The PROPERTY
    // this test owns — the root route renders inicio instead of redirecting — never
    // changed; only the instrument proving it did. This seed carries no
    // `area_access`, so `General` is the only card, which is what makes it the right
    // anchor: it renders for every subject, including one with no areas at all.
    //
    // Still scoped to <main>, but for a NEW reason: the V2 sidebar no longer mirrors
    // the home cards (PR6-C retired `ModuleCardList`), so the old "shared registry"
    // rationale is gone. Scoping stays because the sidebar renders its own
    // `Nueva consulta`/`Proyectos` links and an unscoped query has no business
    // reaching them.
    expect(screen.getByText("¡Hola, Mara!")).toBeInTheDocument();
    const main = within(screen.getByRole("main"));
    expect(main.getByRole("link", { name: /General/i })).toBeInTheDocument();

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
    // greeting, no scope cards, no chrome leak while status !== 'authed'.
    //
    // RE-POINTED, and this one had gone VACUOUS. It looked for `Agente de Soporte`,
    // a link PR6-C removed from the design entirely, so it asserted the absence of
    // something absent for every subject: it would have passed with AuthGuard fully
    // broken. Anchored on `General` it discriminates again — a leaking guard WOULD
    // render that card. Note the test's real discriminator is the `mockReplace`
    // assertion above, added by the 4R correction described in this test's header;
    // these three are the secondary "no chrome leak" checks, and this is the second
    // time one of them decayed.
    expect(screen.queryByText(/¡Hola,/)).not.toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: /General/i })
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "Tekiio" })).not.toBeInTheDocument();
  });
});
