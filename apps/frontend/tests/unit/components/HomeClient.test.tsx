/**
 * HomeClient.test.tsx — sdd-verify corrective batch (Task E, apply-progress.md).
 *
 * `HomeClient` is the only place `authStore.claims -> visibleModules ->
 * ModuleCardList` are wired together (see `HomeClient.tsx`'s own header). The unit
 * pieces were already covered in isolation:
 *   - `tests/unit/lib/navigation/modules.test.ts` covers the pure `visibleModules`
 *     selector against real `Claims` objects.
 *   - `tests/unit/components/ModuleCardList.test.tsx` covers pure rendering of a
 *     `modules` array the caller supplies.
 * Nothing exercised the two wired together through a REAL `authStore` session — this
 * file closes that integration gap.
 *
 * Sessions are built through `authStore.setSession(jwt)`, exactly the way the app
 * really builds them (see `tests/unit/app/home-page.test.tsx`) — never a hand-built
 * `Claims` object. `setSession` reads ONLY `decoded.roles_json` (a JSON STRING);
 * a bare `roles` object is silently ignored and leaves `claims.roles = {}`, which
 * would make a role-scoped test like this pass for the wrong reason. This exact
 * defect has already been found and repaired three times in this codebase
 * (`useCan.test.ts` Task A, `tests/e2e/helpers/auth.ts` Task C — see
 * apply-progress.md), so this file uses `roles_json` deliberately, never `roles`.
 *
 * Spec requirement: module-visibility-role-scoped (frontend-home)
 */

import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { HomeClient } from "@/components/organisms/HomeClient";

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

describe("HomeClient — claims -> visibleModules -> ModuleCardList integration", () => {
  // Scenario: viewer y org_admin ven las mismas dos cards de módulo
  // (specs/frontend-home/spec.md, module-visibility-role-scoped) — exercised here with
  // a recognized role (`analyst`) via a REAL authStore session, not a hand-built Claims
  // object. `viewer` is the least-privileged PRD role and every PRD role grants READ
  // (rbac.py), so any single recognized role is the binding case for "both cards show".
  it("renders both module cards for an authenticated session with a recognized role", () => {
    const jwt = makeJwt({
      sub: "u-1",
      org_id: "org-1",
      project_ids: ["p-1"],
      roles_json: JSON.stringify({ "p-1": "analyst" }),
      name: "Ana",
      jti: "jti-1",
      exp: 9999999999,
    });
    authStore.getState().setSession(jwt);

    render(<HomeClient />);

    expect(
      screen.getByRole("link", { name: /Agente de Soporte/i })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Asistente de Proyecto/i })
    ).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(2);
  });

  // Scenario: un rol ausente no ve ninguna card de módulo
  // (specs/frontend-home/spec.md, module-visibility-role-scoped) — exercised here with
  // memberships present (`project_ids` non-empty) but no recognized role in any of
  // them, via a REAL authStore session. Fail-closed: zero cards, never visible by
  // default.
  it("renders zero module cards when the session has memberships but no recognized role", () => {
    const jwt = makeJwt({
      sub: "u-2",
      org_id: "org-1",
      project_ids: ["p-1", "p-2"],
      roles_json: JSON.stringify({}),
      name: "Beto",
      jti: "jti-2",
      exp: 9999999999,
    });
    authStore.getState().setSession(jwt);

    render(<HomeClient />);

    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });

  // 4R correction transaction, finding C3: before this fix, the roleless case above
  // rendered a greeting telling the user to "pick a module" next to zero cards and no
  // explanation — a silent dead end with logout as the only visible action. This wires
  // the empty-state message through the real claims -> visibleModules integration.
  it("test_roleless_session_shows_empty_state_not_silent_dead_end (C3): shows an explicit empty-state message and drops the misleading call-to-action", () => {
    const jwt = makeJwt({
      sub: "u-3",
      org_id: "org-1",
      project_ids: ["p-1", "p-2"],
      roles_json: JSON.stringify({}),
      name: "Cami",
      jti: "jti-3",
      exp: 9999999999,
    });
    authStore.getState().setSession(jwt);

    render(<HomeClient />);

    expect(screen.queryByText("Elegí un módulo para empezar")).not.toBeInTheDocument();
    expect(screen.getByText(/no tiene módulos asignados/i)).toBeInTheDocument();
    expect(screen.getByRole("status")).toBeInTheDocument();
  });
});
