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
 * identity-authz-and-areas (frontend-auth delta): sessions are now seeded directly via
 * `authStore.setState({ ..., claims })` — `setSession` is async now (it resolves
 * `org_id`/`project_ids`/`roles` from `GET /me`, not the JWT payload), and this file
 * tests `HomeClient`'s wiring given a resolved session, not the resolution flow
 * itself (see `authStore.test.ts` / `oidc.test.ts` for that). `claims.roles` is a
 * plain object here — it always was the store's internal shape; only the removed
 * JWT claim `roles_json` was ever a JSON string.
 *
 * Spec requirement: module-visibility-role-scoped (frontend-home)
 */

import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { authStore } from "@/stores/authStore";
import { HomeClient } from "@/components/organisms/HomeClient";
import type { Claims } from "@/types/api";

beforeEach(() => {
  sessionStorage.clear();
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
});

/** Seeds an 'authed' session directly — see file header for why not `setSession`. */
function authenticate(claims: Claims): void {
  authStore.setState({ accessToken: `test-token-${claims.sub}`, status: "authed", claims });
}

describe("HomeClient — claims -> visibleModules -> ModuleCardList integration", () => {
  // Scenario: viewer y org_admin ven las mismas dos cards de módulo
  // (specs/frontend-home/spec.md, module-visibility-role-scoped) — exercised here with
  // a recognized role (`analyst`) via a REAL authStore session, not a hand-built Claims
  // object. `viewer` is the least-privileged PRD role and every PRD role grants READ
  // (rbac.py), so any single recognized role is the binding case for "both cards show".
  it("renders both module cards for an authenticated session with a recognized role", () => {
    authenticate({
      sub: "u-1",
      org_id: "org-1",
      name: "Ana",
      jti: "jti-1",
      exp: 9999999999,
    });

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
  it("renders BOTH module cards for a session with no named permissions", () => {
    // INVERTIDO en PR2b (2b.5), y la inversion es la unidad.
    //
    // Se llamaba "renders zero module cards when the session has memberships
    // but no recognized role" y afirmaba lo contrario. Su sujeto era la
    // escalera `rol x accion`: sin un rol RECONOCIDO no habia READ, y sin
    // READ los modulos desaparecian. Los dos modulos declaran ahora
    // `requires: null` —leer contenido no es una capacidad, es la ausencia de
    // una— asi que lo que los habilita es tener sesion, y eso lo garantiza el
    // gate de `authStore`.
    //
    // NO es un aflojamiento del gate: quien llega aca ya paso el gate de
    // sesion, o sea que tiene acceso por Admin o por `area_access`. Lo que se
    // retiro es una segunda decision de autorizacion en el frontend que
    // dependia de un eje inexistente.
    authenticate({
      sub: "u-2",
      org_id: "org-1",
      name: "Beto",
      jti: "jti-2",
      exp: 9999999999,
      is_admin: false,
      platform_permissions: [],
      admin_permissions: [],
    });

    render(<HomeClient />);

    // Los dos modulos, con el sujeto MAS pobre que puede existir: cero
    // permisos nombrados. Es exactamente el caso que la version vieja
    // ocultaba.
    expect(screen.queryAllByRole("link")).toHaveLength(2);
  });

  // 4R correction transaction, finding C3: before this fix, the roleless case above
  // rendered a greeting telling the user to "pick a module" next to zero cards and no
  // explanation — a silent dead end with logout as the only visible action. This wires
  // the empty-state message through the real claims -> visibleModules integration.
  it("test_roleless_session_shows_empty_state_not_silent_dead_end (C3): el vacio sigue explicandose, y su unico camino ahora es la sesion sin resolver", () => {
    // REAPUNTADO en PR2b. La propiedad del hallazgo C3 NO se toca: si no hay
    // ninguna tarjeta, la pantalla MUST decir por que en vez de dejar un saludo
    // que invita a elegir un modulo al lado de la nada.
    //
    // Lo que cambio es COMO se llega a cero tarjetas. Antes se llegaba con un
    // rol no reconocido; ese camino desaparecio (`requires: null`). El que
    // queda es `claims === null`, que es real y reachable: es la ventana entre
    // que hay token y que `GET /me` contesta (`status: resolving`).
    //
    // Se construye SIN sesion en vez de con un sujeto pobre porque con un
    // sujeto pobre ahora se renderizan las dos tarjetas — un test escrito asi
    // pasaria por la razon equivocada y dejaria de poder fallar.
    render(<HomeClient />);

    expect(screen.queryAllByRole("link")).toHaveLength(0);
    expect(
      screen.getByText(
        /todavía no tiene módulos asignados/i
      )
    ).toBeInTheDocument();
  });
});
