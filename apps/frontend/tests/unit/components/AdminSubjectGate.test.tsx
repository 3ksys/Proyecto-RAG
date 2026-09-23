/**
 * AdminSubjectGate.test.tsx — Strict TDD (RED first).
 *
 * `frontend-app-shell §las-pantallas-de-administracion-son-solo-del-admin` (design D10):
 * the single route gate of the eight admin pages. Three states, keyed on the SUBJECT
 * SHAPE resolved by `/me` (`claims.is_admin`), never on a named permission:
 *
 *   | claims            | render              |
 *   |-------------------|---------------------|
 *   | null              | nothing             |
 *   | resolved, member  | AccessDeniedNotice  |
 *   | resolved, Admin   | children            |
 *
 * The child is a component that RECORDS ITS MOUNT. Asserting only the visible text
 * would pass with a gate that mounts the child hidden — and a mounted child is exactly
 * what fires the page's queries.
 *
 * The store is REAL (`authStore.setState`), the same instrument `AuthGuard` writes to:
 * the gate reads the claims through `useAuth`, so mocking the hook would test the mock.
 */

import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { useEffect } from "react";

import { AdminSubjectGate } from "@/components/organisms/AdminSubjectGate";
import { authStore } from "@/stores/authStore";
import type { Claims } from "@/types/api";

const EVERY_PLATFORM_PERMISSION = [
  "crear_proyectos",
  "compartir_conversaciones",
  "gestionar_fuentes_propias",
  "marcar_no_relevante",
  "ver_consumo",
];

function claims(overrides: Partial<Claims>): Claims {
  return { sub: "u-1", org_id: "org-1", jti: "jti-1", exp: 9999999999, ...overrides };
}

let mounts = 0;

function RecordsMount() {
  useEffect(() => {
    mounts += 1;
  }, []);
  return <p>contenido de administración</p>;
}

beforeEach(() => {
  mounts = 0;
  authStore.setState({ accessToken: null, claims: null, status: "anon" });
});

describe("AdminSubjectGate — three states keyed on the subject shape", () => {
  it("test_admin_subject_gate_renders_nothing_while_claims_are_unresolved", () => {
    authStore.setState({ claims: null, status: "resolving" });

    const { container } = render(
      <AdminSubjectGate>
        <RecordsMount />
      </AdminSubjectGate>
    );

    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(mounts).toBe(0);
  });

  it("test_admin_subject_gate_denies_a_member_with_every_platform_permission", () => {
    // Every platform permission granted: a gate keyed on `gestionar_fuentes_propias`
    // (or any other named permission) would let this subject through.
    authStore.setState({
      status: "authed",
      claims: claims({ is_admin: false, platform_permissions: EVERY_PLATFORM_PERMISSION }),
    });

    render(
      <AdminSubjectGate>
        <RecordsMount />
      </AdminSubjectGate>
    );

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(
      "No tenés permisos para ver esta sección. Pedile a un administrador que te otorgue acceso."
    );
    expect(screen.queryByText("contenido de administración")).not.toBeInTheDocument();
    expect(mounts).toBe(0);
  });

  it("test_admin_subject_gate_renders_children_for_the_admin_subject", () => {
    // The Admin WITHOUT any platform permission: the Admin never holds them
    // (`access_resolution.py`), so a named-permission gate would lock it out.
    authStore.setState({
      status: "authed",
      claims: claims({ is_admin: true, platform_permissions: [], admin_permissions: [] }),
    });

    render(
      <AdminSubjectGate>
        <RecordsMount />
      </AdminSubjectGate>
    );

    expect(screen.getByText("contenido de administración")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(mounts).toBe(1);
  });
});

describe("AccessDeniedNotice — the exact copy and classes of the roles-permissions pages", () => {
  it("test_access_denied_notice_keeps_the_roles_permissions_copy_and_classes", async () => {
    const { AccessDeniedNotice } = await import("@/components/molecules/AccessDeniedNotice");
    const { container } = render(<AccessDeniedNotice />);

    const main = container.querySelector("main");
    expect(main).not.toBeNull();
    expect(main?.className).toBe("flex min-h-full flex-col gap-4 py-8");

    const alert = screen.getByRole("alert");
    expect(alert.className).toBe(
      "rounded-md bg-destructive/10 border border-destructive/30 p-3 text-sm text-destructive"
    );
    expect(alert.textContent?.replace(/\s+/g, " ").trim()).toBe(
      "No tenés permisos para ver esta sección. Pedile a un administrador que te otorgue acceso."
    );
  });
});
