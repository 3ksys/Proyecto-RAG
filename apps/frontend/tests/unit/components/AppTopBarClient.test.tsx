/**
 * AppTopBarClient.test.tsx — Strict TDD (RED first). Fase 6 (WU-6).
 *
 * MOVED here from `tests/unit/AppTopBar.test.tsx` (lote 13, finding #11 of the 4R
 * readability follow-up): this file exercises `AppTopBarClient` — the layer that
 * actually reads `authStore.claims.roles` / `projectStore.activeProjectId` and derives
 * the identity block — but used to live at `tests/unit/AppTopBar.test.tsx`, never
 * importing or rendering the PURE `AppTopBar` organism it was named after.
 * `AppSidebar.test.tsx` had the inverse problem (only ever rendered the pure
 * organism). Convention now applied to BOTH pairs, documented in both files: the pure
 * organism's test lives at `tests/unit/{Name}.test.tsx`; its client adapter's test
 * lives at `tests/unit/components/{Name}Client.test.tsx` (matching where
 * `AppSidebarClient.test.tsx` already lived). See `tests/unit/AppTopBar.test.tsx` for
 * the pure-organism half of this pair.
 *
 * Same singleton-store convention as `tests/unit/lib/auth/AuthGuard.test.tsx` /
 * `useCan.hook.test.tsx` (direct `authStore.setState`/`setSession`, no mock).
 *
 * Spec requirement: navbar-replaces-legacy-header
 */

import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { projectStore } from "@/stores/projectStore";
import { AppTopBarClient } from "@/components/organisms/AppTopBarClient";
import { makeJwt } from "@/tests/unit/helpers/jwt";

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
  projectStore.setState({ activeProjectId: null });
});

// Scenario: el navbar renderiza el literal de rol existente del usuario autenticado
// _Verificacion vitest:_ test_navbar_renders_existing_role_literal
describe("AppTopBarClient", () => {
  it("test_navbar_renders_existing_role_literal", () => {
    authStore.getState().setSession(
      makeJwt({
        sub: "u-1",
        org_id: "org-1",
        project_ids: ["p-1"],
        roles_json: JSON.stringify({ "p-1": "analyst" }),
        name: "Ana García",
        jti: "jti-xyz",
        exp: 9999999999,
      })
    );
    projectStore.getState().setActiveProjectId("p-1");

    render(<AppTopBarClient />);

    // The real role ("analyst" -> "Analista"), never an invented one
    // (e.g. Figma's mock "Soporte técnico" copy).
    expect(screen.getByText(/Rol: Analista/)).toBeInTheDocument();
    expect(screen.queryByText(/Soporte técnico/i)).not.toBeInTheDocument();
    expect(screen.getByText("Ana García")).toBeInTheDocument();
  });

  it("omits the role line when the role is ambiguous (no active project, multiple memberships)", () => {
    authStore.getState().setSession(
      makeJwt({
        sub: "u-1",
        org_id: "org-1",
        project_ids: ["p-1", "p-2"],
        roles_json: JSON.stringify({ "p-1": "analyst", "p-2": "viewer" }),
        name: "Zeus",
        jti: "jti-xyz",
        exp: 9999999999,
      })
    );
    // No active project selected -> ambiguous, roleLabel omits the line.

    render(<AppTopBarClient />);

    expect(screen.getByText("Zeus")).toBeInTheDocument();
    expect(screen.queryByText(/^Rol:/)).not.toBeInTheDocument();
  });
});
