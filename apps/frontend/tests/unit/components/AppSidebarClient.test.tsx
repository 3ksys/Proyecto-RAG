/**
 * AppSidebarClient.test.tsx — 4R correction transaction (findings C2, T2).
 *
 * C2: the deleted `AppNavClient.tsx` carried the only unconditional
 * `{ href: "/sources", label: "Fuentes" }` nav entry in the repo. The shell rewrite
 * (Fase 6) replaced it with `MODULE_REGISTRY`-driven items, which has exactly two
 * entries, both pointing at `/chat` — `/sources` lost every inbound link. "Gestión de
 * fuentes" is a LATER batch's module (not part of `MODULE_REGISTRY` yet), so this does
 * NOT add a fake module card; it restores the pre-existing sidebar affordance
 * `AppSidebarClient` is the one remaining nav surface for. This test fails if no route
 * in the shell points at `/sources`.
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
  it("test_sidebar_renders_sources_link_for_recognized_role (C2): restores the /sources affordance the shell rewrite dropped", () => {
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

    expect(screen.getByRole("link", { name: /Fuentes/i })).toHaveAttribute(
      "href",
      "/sources"
    );
  });

  it("test_sidebar_renders_sources_link_even_without_a_recognized_role (C2): the affordance is not gated by module visibility", () => {
    const jwt = makeJwt({
      sub: "u-2",
      org_id: "org-1",
      project_ids: ["p-1"],
      roles_json: JSON.stringify({}),
      jti: "jti-2",
      exp: 9999999999,
    });
    authStore.getState().setSession(jwt);

    render(<AppSidebarClient />);

    expect(screen.getByRole("link", { name: /Fuentes/i })).toHaveAttribute(
      "href",
      "/sources"
    );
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

  it("test_sidebar_module_links_render_for_recognized_role: both module links render alongside /sources", () => {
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
    expect(screen.getByRole("link", { name: /Fuentes/i })).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(3);
  });
});
