/**
 * AppSidebarClient.test.tsx — 4R correction transaction (findings C2, T2); RELOCATED
 * in the lote-10 corrective batch (D1).
 *
 * History: the deleted `AppNavClient.tsx` carried the only unconditional
 * `{ href: "/sources", label: "Fuentes" }` nav entry in the repo. The shell rewrite
 * (Fase 6) replaced it with `MODULE_REGISTRY`-driven items, which has exactly two
 * entries, both pointing at `/chat` — `/sources` lost every inbound link. The 4R
 * correction (finding C2) restored it as an unconditional sidebar entry.
 *
 * Lote 10 (product decision D1): the Figma user-menu frame shows "Gestión de fuentes"
 * as a MENU entry, not a sidebar entry — the sidebar renders ONLY `visibleModules(...)`.
 * The C2 invariant ("the shell always has a live route to `/sources`") is NOT deleted
 * with the sidebar entry; it is RELOCATED to `UserMenuClient.test.tsx`
 * (`test_user_menu_renders_gestion_de_fuentes_link (D1, relocated C2)`). This file keeps
 * only a regression guard proving the sidebar no longer duplicates that affordance.
 *
 * T2: every existing test/E2E scenario that mounts the sidebar uses a session with a
 * recognized role, for which `visibleModules(MODULE_REGISTRY, claims)` and the raw
 * `MODULE_REGISTRY` produce an IDENTICAL set of items — so a fail-open regression
 * (rendering the unfiltered registry) was undetectable. Mutation proving this before
 * the fix: replacing `visibleModules(MODULE_REGISTRY, claims).map(...)` with
 * `MODULE_REGISTRY.map(...)` in `AppSidebarClient.tsx` left the full suite green.
 * `test_sidebar_module_links_fail_closed_for_unrecognized_role` below closes that gap.
 *
 * Sessions are built through `authStore.setSession(jwt)` with `roles_json` (a JSON
 * STRING), never a bare `roles` field — see `HomeClient.test.tsx`'s header for why
 * that distinction matters in this codebase.
 *
 * Lote 12 (review-reliability finding F4): `test_sidebar_no_longer_renders_sources_link`
 * was a pure absence check — a silently no-op fixture (session never applied, or the
 * `roles_json` field regressing to `roles`) looked identical to a correct one. It now
 * ALSO asserts both module links ARE present, proven load-bearing with two real
 * mutations (`roles_json:` -> `roles:`, and dropping the `setSession(jwt)` call): both
 * turned the new assertions RED before being reverted.
 *
 * Spec requirement: sidebar-consultas-shell, module-visibility-role-scoped
 */

import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { AppSidebarClient } from "@/components/organisms/AppSidebarClient";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
}));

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

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
});

describe("AppSidebarClient", () => {
  it("test_sidebar_no_longer_renders_sources_link (D1): 'Gestión de fuentes' moved out of the sidebar into the user menu — see UserMenuClient.test.tsx for the relocated C2 guard", () => {
    const jwt = makeJwt({
      sub: "u-1",
      org_id: "org-1",
      project_ids: ["p-1"],
      roles_json: JSON.stringify({ "p-1": "analyst" }),
      jti: "jti-1",
      exp: 9999999999,
    });
    authStore.getState().setSession(jwt);

    render(<AppSidebarClient />);

    expect(
      screen.queryByRole("link", { name: /Fuentes/i })
    ).not.toBeInTheDocument();

    // Positive anchor (review lote 12, finding F4): this is a pure absence check, so a
    // silently no-op fixture (a malformed session that never actually authenticates,
    // or a role field the store doesn't read) would look identical to a correct one —
    // both render nothing named "Fuentes". Asserting BOTH module links ARE present
    // makes the fixture load-bearing: it fails loudly if `setSession` above stops
    // applying, or if the `roles_json` field name (the exact defect behind six earlier
    // false-greens in this suite) regresses back to a bare `roles` field.
    expect(
      screen.getByRole("link", { name: /Agente de Soporte/i })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Asistente de Proyecto/i })
    ).toBeInTheDocument();
  });

  it("test_sidebar_module_links_fail_closed_for_unrecognized_role (T2): hides both module links when the session has memberships but no recognized role", () => {
    const jwt = makeJwt({
      sub: "u-3",
      org_id: "org-1",
      project_ids: ["p-1", "p-2"],
      roles_json: JSON.stringify({}),
      jti: "jti-3",
      exp: 9999999999,
    });
    authStore.getState().setSession(jwt);

    render(<AppSidebarClient />);

    expect(
      screen.queryByRole("link", { name: /Agente de Soporte/i })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: /Asistente de Proyecto/i })
    ).not.toBeInTheDocument();
  });

  it("test_sidebar_module_links_render_for_recognized_role: both module links render, and ONLY the two modules (D1: no /sources entry)", () => {
    const jwt = makeJwt({
      sub: "u-4",
      org_id: "org-1",
      project_ids: ["p-1"],
      roles_json: JSON.stringify({ "p-1": "viewer" }),
      jti: "jti-4",
      exp: 9999999999,
    });
    authStore.getState().setSession(jwt);

    render(<AppSidebarClient />);

    expect(
      screen.getByRole("link", { name: /Agente de Soporte/i })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Asistente de Proyecto/i })
    ).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(2);
  });
});
